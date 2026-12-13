"""Bus network for 2030: repair the mapped lines, add line 19 and the planned rapid-bus line.

Ticket 19 (#26). Named 03b so that run_all runs it after 03_population_grid.py: it counts the
residents near the new rapid-bus stations, which needs population_cells.parquet.

Reads   data/raw/osm_bus.json                    routes, their ordered stops and ways (from 02)
        data/processed/bus_stops.parquet         today's stops (02)
        data/processed/bus_lines.parquet         today's routes (02): the same 99 rows are kept
        data/processed/zones.parquet             study area (00)
        data/processed/population_cells.parquet  residents (03), for one printed figure only
        config/tangier.yaml                      anchors: stadium, airport, rapid-bus ends (#5)
        config/assumptions.yaml                  rapid_bus_station_spacing_m, rapid_bus_in_2030
Writes  data/raw/drive_network.graphml           drivable streets, study area + 1 km (cached)
        data/processed/bus_lines_repaired.parquet  every route as one unbroken path, or incomplete
        data/processed/bus_terminals.parquet     first and last stops, grouped into places
        data/processed/bus_stops_2030.parquet    today's stops plus the added ones, with `source`
        data/processed/rapid_bus_corridor.parquet  the drawn path of the planned rapid-bus line
        figures/bus_network_2030.png             today's network, line 19 and the corridor

The first run downloads the drivable network from OpenStreetMap and keeps it in data/raw, so
later runs work offline. Ticket 10 (07_routes.py) reuses the same file.
"""

import itertools
import json
from collections import Counter

import geopandas as gpd
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely.geometry import LineString, MultiLineString, Point

from common import FIGURES, PROCESSED, RAW, load_config, osm_download

tangier = load_config()
assumptions = load_config("assumptions")
METRIC = tangier["crs"]["metric"]
STORAGE = tangier["crs"]["storage"]
ox.settings.cache_folder = RAW / "osm_cache"
to_metric = Transformer.from_crs(STORAGE, METRIC, always_xy=True)


def single_value(name: str):
    """The one value of a fixed assumption (its alternatives are documented in the file)."""
    entry = assumptions[name]
    if entry["role"] != "fixed" or len(entry["values"]) != 1:
        raise SystemExit(f"config/assumptions.yaml: '{name}' should be fixed with one value")
    return entry["values"][0]


STATION_SPACING_M = single_value("rapid_bus_station_spacing_m")
RAPID_BUS_IN_2030 = single_value("rapid_bus_in_2030")

# Values written in ticket 19 itself (tickets 19 steps and merge tests); not judgement calls.
LINE_19_STOP_SPACING_M = 400  # step 4: "place stops about every 400 m"
TERMINAL_GROUP_M = 150  # step 2: "same name or within 150 m"
INCOMPLETE_BY_TICKET = ("L9", "11A", "L4")  # step 1: cannot be repaired from their own stops
GAP_LIST_KM = 3  # merge test: longer filled gaps are listed in the pull request
CORRIDOR_KM = (20, 24)  # merge test: published length 22 km
ANCHOR_M = 300  # merge test: each corridor end within 300 m of its anchor
LINE_19_KM = 21.1  # study, table 6 (page 21)
LINE_19_TOLERANCE = 0.15  # merge test: within 15% of 21.1 km
LINE_19_NEAR_M = 500  # merge test: passes within 500 m of the stadium
# Change to the ticket's test (team leader's ruling, 8 Dec 2026): the ticket also asked for
# 500 m from the airport, a figure guessed before the study's map was read. The study's map
# (figure 101, page 73) draws line 19 along the road at the airport's south-east corner, about
# 1 to 1.3 km from the terminal, and the waypoints follow it (measured: 1,034 m). The airport
# distance is now a recorded measurement: printed, and the script stops only above 1,500 m,
# the upper end of what our reading of the study's map gives. The limit was set after the
# 1,034 m had been measured, so this test can no longer fail unless the waypoints change.
LINE_19_AIRPORT_MAX_M = 1500
CATCHMENT_M = 500  # merge test: residents within 500 m of a rapid-bus station, straight line

# Step 3: the four streets the corridor follows (docs/bus-data-check.md, section 4), in order
# from the hospital to Tanja Balia. Left: the ticket's words; right: the OpenStreetMap name.
CORRIDOR_STREETS = [
    ("Avenue des Forces Armées Royales", "Avenue des Forces Armées Royales"),
    ("Moulay Ismail", "Avenue Moulay Ismail"),
    ("Idriss I", "Avenue Idriss Premier"),
    ("the Malabata road", "Route de Malabata"),
]

# Step 4: waypoints of line 19 read off the study's map (TrackBest-3S L4.1, figure 101, page 73,
# "Nouvelle Ville Ibn Batouta - Castilla"). The map was rendered at 400 dpi and its pixels turned
# into coordinates with two points that appear on it: the Grand Stade and the line's end at
# Castilla (OSM stops "Castilla ..."); a third, the Gzenaya roundabout, falls within 100 m of
# the OSM stop "R.Point Gzenaya". About 7 m per pixel, so each point is good to roughly 50 m.
LINE_19_WAYPOINTS = [  # (what the map shows there, lon, lat)
    ("start, Nouvelle Ville Ibn Batouta", -5.93158, 35.70375),
    ("loop south-west", -5.94099, 35.70253),
    ("loop west, near the coast", -5.95041, 35.71256),
    ("loop north-west", -5.94739, 35.72077),
    ("loop north, south of the lagoon", -5.93535, 35.71834),
    ("west edge of the free zone", -5.92593, 35.71165),
    ("south edge of the free zone", -5.91727, 35.70922),
    ("Gzenaya roundabout on the Rabat road", -5.90937, 35.70588),
    ("roundabout south-east of the airport", -5.89619, 35.72442),
    ("south of the Grand Stade", -5.85402, 35.73749),
    ("Avenue des FAR, Ahlan", -5.83896, 35.74904),
    ("Avenue des FAR, Bni Makada", -5.82880, 35.75847),
    ("turn west", -5.83256, 35.76000),
    ("turn north", -5.83181, 35.76242),
    ("towards Castilla", -5.82616, 35.76576),
    ("end, Castilla", -5.81449, 35.76698),
]

zones = gpd.read_parquet(PROCESSED / "zones.parquet")
# The study area plus 1 km around it, as in 02_bus_network.py.
area_metric = zones.to_crs(METRIC).union_all().buffer(1000)
area = gpd.GeoSeries([area_metric], crs=METRIC).to_crs(STORAGE).iloc[0]


def metric_xy(lon, lat):
    x, y = to_metric.transform(lon, lat)
    return float(x), float(y)


# 1. The drivable network (ticket 19 and ticket 10 share this file and this code).
DRIVE_FILE = RAW / "drive_network.graphml"
if DRIVE_FILE.exists():
    drive = ox.load_graphml(DRIVE_FILE)
else:
    print("Downloading the drivable network from OpenStreetMap (a few minutes)...")

    def download_drive(server):
        ox.settings.overpass_url = server
        return ox.graph_from_polygon(area, network_type="drive")

    drive = osm_download(download_drive)
    ox.save_graphml(drive, DRIVE_FILE)

drive_ids = np.array(list(drive.nodes))
drive_x, drive_y = to_metric.transform(
    [drive.nodes[n]["x"] for n in drive_ids], [drive.nodes[n]["y"] for n in drive_ids]
)
drive_xy = np.column_stack([drive_x, drive_y])
drive_tree = cKDTree(drive_xy)
drive_pos = {node: i for i, node in enumerate(drive_ids)}


def nearest_drive_node(xy):
    """Nearest junction of the drivable network, and how far it is (m)."""
    distance, i = drive_tree.query(xy)
    return drive_ids[i], float(distance)


def road_path(source, target):
    """Shortest drivable path (Dijkstra on length, one-way streets respected).

    Returns the metric coordinates of the path, its length in metres and the edges used.
    """
    return node_path(nx.shortest_path(drive, source, target, weight="length"))


def node_path(nodes):
    """Coordinates, length (m) and edges of a path given as a list of junctions."""
    coords = [tuple(drive_xy[drive_pos[nodes[0]]])]
    length = 0.0
    used = []
    for u, v in itertools.pairwise(nodes):
        edge = min(drive[u][v].values(), key=lambda data: data["length"])
        used.append(edge)
        length += edge["length"]
        if "geometry" in edge:
            xs, ys = to_metric.transform(*edge["geometry"].xy)
            part = list(zip(xs, ys, strict=True))
            start, end = drive_xy[drive_pos[u]], drive_xy[drive_pos[v]]
            if np.hypot(*(np.array(part[0]) - end)) < np.hypot(*(np.array(part[0]) - start)):
                part = part[::-1]
            coords.extend(part[1:])
        else:
            coords.append(tuple(drive_xy[drive_pos[v]]))
    return coords, length, used


def join(parts):
    """Join lists of coordinates into one list, dropping repeated points."""
    coords = []
    for part in parts:
        for xy in part:
            if not coords or np.hypot(xy[0] - coords[-1][0], xy[1] - coords[-1][1]) > 0.01:
                coords.append(tuple(xy))
    return coords


def path_through(points_xy):
    """Shortest drivable path through points in order (each snapped to its nearest junction)."""
    snapped = [nearest_drive_node(xy) for xy in points_xy]
    parts, length, used = [], 0.0, []
    for (a, _), (b, _) in itertools.pairwise(snapped):
        coords, metres, edges = road_path(a, b)
        parts.append(coords)
        length += metres
        used += edges
    return LineString(join(parts)), length, snapped, used


def edge_names(edge) -> list[str]:
    names = edge.get("name", [])
    return [n for n in (names if isinstance(names, list) else [names]) if isinstance(n, str)]


def stops_along(line: LineString, spacing_m: float) -> list[Point]:
    """Points at equal intervals of about spacing_m along the line, both ends included."""
    n = max(1, round(line.length / spacing_m))
    return [line.interpolate(d) for d in np.linspace(0, line.length, n + 1)]


# 2. Routes, ordered stops and ways, from the file 02_bus_network.py downloaded.
osm = json.loads((RAW / "osm_bus.json").read_text(encoding="utf-8"))
nodes, ways, routes = {}, {}, []
for item in osm["elements"]:
    if item["type"] == "node":
        if item["id"] not in nodes or "tags" in item:
            nodes[item["id"]] = item
    elif item["type"] == "way":
        ways[item["id"]] = item
    elif item["type"] == "relation":
        routes.append(item)
node_ids = list(nodes)
node_x, node_y = to_metric.transform(
    [nodes[n]["lon"] for n in node_ids], [nodes[n]["lat"] for n in node_ids]
)
node_xy = {n: (x, y) for n, x, y in zip(node_ids, node_x, node_y, strict=True)}


def inside_area(node_id) -> bool:
    return area_metric.contains(Point(node_xy[node_id]))


# 3. Repair each route (step 1). Walk its stops in order. Between two consecutive stops, the
#    route follows its own mapped ways; where those ways do not connect the two stops (the
#    mapped path breaks), the gap is filled with the shortest road path between them.
route_rows, gap_rows = [], []
for route in routes:
    tags = route["tags"]
    way_ids = [m["ref"] for m in route["members"] if m["type"] == "way" and m["ref"] in ways]
    # Every node member is a stop (platform or stop position), in running order. Stops of
    # regional lines outside the study area + 1 km are kept although bus_stops.parquet does not
    # have them.
    stop_ids = [m["ref"] for m in route["members"] if m["type"] == "node"]
    mapped = []
    for way_id in way_ids:
        points = [(nodes[n]["lon"], nodes[n]["lat"]) for n in ways[way_id]["nodes"]]
        if len(points) >= 2:
            mapped.append(LineString(points))
    row = {
        "osm_route_id": route["id"],
        "line": tags["ref"],
        "name": tags.get("name", ""),
        "from": tags.get("from", ""),
        "to": tags.get("to", ""),
        "operator": tags.get("operator", "").title(),
        "n_stops": len(stop_ids),
        "stop_ids": stop_ids,
        "repair": "incomplete",
        "filled_km": 0.0,
        "longest_gap_km": 0.0,
        "reason": "",
        "geometry": MultiLineString(mapped),  # metric path replaces it once repaired
    }
    route_rows.append(row)
    if tags["ref"] in INCOMPLETE_BY_TICKET:
        row["reason"] = "named in ticket 19 as not repairable from its own stops"
        continue
    if not way_ids or len(stop_ids) < 2:
        row["reason"] = "no mapped path or fewer than 2 stops"
        continue

    own = nx.Graph()  # the route's own ways, joined where they share an OSM node
    for way_id in way_ids:
        chain = ways[way_id]["nodes"]
        for a, b in itertools.pairwise(chain):
            own.add_edge(a, b, w=float(np.hypot(*np.subtract(node_xy[a], node_xy[b]))))
    piece = {n: i for i, part in enumerate(nx.connected_components(own)) for n in part}
    own_nodes = list(own.nodes)
    own_tree = cKDTree([node_xy[n] for n in own_nodes])
    on_way = {s: own_nodes[own_tree.query(node_xy[s])[1]] for s in stop_ids}

    parts, gaps, failed = [], [], ""
    for a, b in itertools.pairwise(stop_ids):
        na, nb = on_way[a], on_way[b]
        if piece[na] == piece[nb]:
            chain = nx.shortest_path(own, na, nb, weight="w")
            parts.append([node_xy[n] for n in chain])
            continue
        if not (inside_area(a) and inside_area(b)):
            failed = f"gap between stops {a} and {b} lies outside the drivable network"
            break
        (da, ca), (db, cb) = nearest_drive_node(node_xy[na]), nearest_drive_node(node_xy[nb])
        try:
            coords, metres, _ = road_path(da, db)
        except nx.NetworkXNoPath:
            failed = f"no drivable path between stops {a} and {b}"
            break
        parts.append([node_xy[na], *coords, node_xy[nb]])
        gaps.append(metres)
        gap_rows.append(
            {
                "line": tags["ref"],
                "osm_route_id": route["id"],
                "from_stop": a,
                "to_stop": b,
                "from_name": nodes[a].get("tags", {}).get("name", ""),
                "to_name": nodes[b].get("tags", {}).get("name", ""),
                "road_km": metres / 1000,
                "connector_m": max(ca, cb),
            }
        )
    if failed:
        row["reason"] = failed
        continue
    row["geometry"] = LineString(join(parts))
    row["repair"] = "gaps_filled" if gaps else "none"
    row["filled_km"] = round(sum(gaps) / 1000, 3)
    row["longest_gap_km"] = round(max(gaps, default=0) / 1000, 3)

# Repaired paths were built in metres; mapped (incomplete) ones are still in lon/lat.
repaired_rows = [r for r in route_rows if r["repair"] != "incomplete"]
incomplete_rows = [r for r in route_rows if r["repair"] == "incomplete"]
lines = pd.concat(
    [
        gpd.GeoDataFrame(repaired_rows, crs=METRIC).to_crs(STORAGE),
        gpd.GeoDataFrame(incomplete_rows, crs=STORAGE),
    ]
)
lines["length_km"] = (lines.to_crs(METRIC).length / 1000).round(2)
lines = gpd.GeoDataFrame(lines, crs=STORAGE).sort_values(["line", "name", "osm_route_id"])
lines = lines.reset_index(drop=True)
gaps = pd.DataFrame(gap_rows)

# 4. Terminals (step 2): the first and last stop of each route, grouped into places that share
#    a name or lie within 150 m of each other.
ends = []
for r in route_rows:
    if r["stop_ids"]:
        ends += [(r["stop_ids"][0], r["line"]), (r["stop_ids"][-1], r["line"])]
end_stops = sorted({stop for stop, _ in ends})
end_names = [nodes[s].get("tags", {}).get("name", "").strip() for s in end_stops]
end_xy = np.array([node_xy[s] for s in end_stops])
links = nx.Graph()
links.add_nodes_from(range(len(end_stops)))
links.add_edges_from(cKDTree(end_xy).query_pairs(TERMINAL_GROUP_M))
by_name = {}
for i, name in enumerate(end_names):
    if name:
        by_name.setdefault(name.casefold(), []).append(i)
for group in by_name.values():
    links.add_edges_from(itertools.pairwise(group))

terminal_rows = []
ends_at = Counter(stop for stop, _ in ends)
for group in nx.connected_components(links):
    members = sorted(group)
    stops_here = [end_stops[i] for i in members]
    name_weight = Counter()
    for i in members:
        if end_names[i]:
            name_weight[end_names[i]] += ends_at[end_stops[i]]
    ranked = sorted(name_weight.items(), key=lambda kv: (-kv[1], kv[0]))
    x, y = end_xy[members].mean(axis=0)
    spread = max(np.hypot(*(end_xy[i] - end_xy[j])) for i in members for j in members)
    terminal_rows.append(
        {
            "name": ranked[0][0] if ranked else "",
            "line_ends": sum(ends_at[s] for s in stops_here),
            "lines": ",".join(sorted({line for stop, line in ends if stop in stops_here})),
            "stop_ids": stops_here,
            "spread_m": spread,
            "geometry": Point(x, y),
        }
    )
terminals = gpd.GeoDataFrame(terminal_rows, crs=METRIC).to_crs(STORAGE)
terminals = terminals.sort_values(["line_ends", "name"], ascending=[False, True])
terminals = terminals.reset_index(drop=True)
terminals.insert(0, "terminal_id", [f"t{i + 1:02d}" for i in range(len(terminals))])

# 5. The rapid-bus corridor (step 3): shortest road path from the hospital to Tanja Balia,
#    forced along the four named streets, in the order the article gives them.
anchors = tangier["anchors"]
end_a = anchors["rapid_bus_ends"]["chu_mohammed_vi"]
end_b = anchors["rapid_bus_ends"]["tanja_balia"]
street_nodes = {osm_name: set() for _, osm_name in CORRIDOR_STREETS}
street_edges = {osm_name: [] for _, osm_name in CORRIDOR_STREETS}
for u, v, data in drive.edges(data=True):
    for osm_name in street_nodes:
        if any(name.startswith(osm_name) for name in edge_names(data)):
            street_nodes[osm_name] |= {u, v}
            street_edges[osm_name].append((u, v))
for ticket_name, osm_name in CORRIDOR_STREETS:
    if not street_nodes[osm_name]:
        raise SystemExit(f"No street named '{osm_name}' ({ticket_name}) in the drivable network")


def nearest_of(candidates, xy):
    """The junction among candidates nearest a point."""
    candidates = list(candidates)
    distances = np.hypot(*(drive_xy[[drive_pos[n] for n in candidates]] - np.array(xy)).T)
    return candidates[int(distances.argmin())]


def nearest_to_set(own, other):
    """The junction of `own` nearest any junction of `other`."""
    own, other = list(own), list(other)
    a = drive_xy[[drive_pos[n] for n in own]]
    b = drive_xy[[drive_pos[n] for n in other]]
    apart = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])
    return own[int(np.unravel_index(apart.argmin(), apart.shape)[0])]


def entry_and_exit(candidates, previous, following):
    """Where the path joins a street (nearest the previous junction) and leaves it (nearest
    the next street, or Tanja Balia for the last street)."""
    entry = nearest_of(candidates, drive_xy[drive_pos[previous]])
    if following:
        return entry, nearest_to_set(candidates, following)
    return entry, nearest_of(candidates, finish_xy)


# In OpenStreetMap each named street is a dual carriageway of one-way links, broken at unnamed
# roundabouts. The path keeps to the carriageway that runs in the direction of travel: it enters
# the street at its junction nearest the previous point, passes through every junction of that
# carriageway in order along the street, and leaves at the junction nearest the next street
# (for the last street: nearest Tanja Balia). Between two junctions it takes the shortest road
# path, which is the street's own link wherever one joins them.
start_xy = metric_xy(end_a["lon"], end_a["lat"])
finish_xy = metric_xy(end_b["lon"], end_b["lat"])
waypoints = [nearest_drive_node(start_xy)[0]]
for k, (_, osm_name) in enumerate(CORRIDOR_STREETS):
    following = None
    if k + 1 < len(CORRIDOR_STREETS):
        following = street_nodes[CORRIDOR_STREETS[k + 1][1]]
    entry, leave = entry_and_exit(street_nodes[osm_name], waypoints[-1], following)
    chord = drive_xy[drive_pos[leave]] - drive_xy[drive_pos[entry]]
    forward = set()
    for u, v in street_edges[osm_name]:
        if np.dot(drive_xy[drive_pos[v]] - drive_xy[drive_pos[u]], chord) > 0:
            forward |= {u, v}
    entry, leave = entry_and_exit(forward, waypoints[-1], following)
    origin = drive_xy[drive_pos[entry]]
    chord = drive_xy[drive_pos[leave]] - origin
    along = {n: np.dot(drive_xy[drive_pos[n]] - origin, chord) / chord.dot(chord) for n in forward}
    waypoints += [entry, *sorted((n for n in forward if 0 < along[n] < 1), key=along.get), leave]
waypoints.append(nearest_drive_node(finish_xy)[0])
legs, corridor_edges = [], []
for a, b in itertools.pairwise(waypoints):
    if a != b:
        coords, _, edges = road_path(a, b)
        legs.append(coords)
        corridor_edges += edges
corridor_line = LineString(join(legs))
corridor_m = sum(e["length"] for e in corridor_edges)
on_named_m = sum(
    e["length"]
    for e in corridor_edges
    if any(n.startswith(osm_name) for n in edge_names(e) for _, osm_name in CORRIDOR_STREETS)
)
stations = stops_along(corridor_line, STATION_SPACING_M)
corridor_end_m = [
    float(Point(corridor_line.coords[0]).distance(Point(start_xy))),
    float(Point(corridor_line.coords[-1]).distance(Point(finish_xy))),
]

# 6. Line 19 (step 4): the waypoints read off the study's map, joined by the shortest road path.
line_19, line_19_m, _, _ = path_through([metric_xy(lon, lat) for _, lon, lat in LINE_19_WAYPOINTS])
line_19_stops = stops_along(line_19, LINE_19_STOP_SPACING_M)
stadium = anchors["stadium"]
airport = anchors["pickup_points"]["ibn_battouta_airport"]
line_19_to_stadium_m = line_19.distance(Point(metric_xy(stadium["lon"], stadium["lat"])))
line_19_to_airport_m = line_19.distance(Point(metric_xy(airport["lon"], airport["lat"])))

# 7. The 2030 stops table (step 5): today's stops unchanged, then the added ones with
#    negative ids so they never collide with an OpenStreetMap node id.
today = gpd.read_parquet(PROCESSED / "bus_stops.parquet")
added_rows = []
for k, point in enumerate(stations, start=1):
    added_rows.append(
        {"name": f"BHNS station {k:02d}", "lines": "BHNS", "source": "rapid_bus_planned"}
        | {"geometry": point}
    )
for k, point in enumerate(line_19_stops, start=1):
    added_rows.append(
        {"name": f"Line 19 stop {k:02d} (drawn)", "lines": "19", "source": "line_19_drawn"}
        | {"geometry": point}
    )
added = gpd.GeoDataFrame(added_rows, crs=METRIC).to_crs(STORAGE)
added.insert(0, "stop_id", -np.arange(1, len(added) + 1, dtype="int64"))
added["n_lines"] = 1
added = added.sjoin(zones[["zone", "geometry"]], how="left", predicate="within")
added = added.drop(columns="index_right")
stops_2030 = pd.concat([today.assign(source="osm"), added], ignore_index=True)
stops_2030 = gpd.GeoDataFrame(stops_2030[[*today.columns, "source"]], crs=STORAGE)
stops_2030["n_lines"] = stops_2030["n_lines"].astype("int64")
stops_2030["stop_id"] = stops_2030["stop_id"].astype("int64")

corridor = gpd.GeoDataFrame(
    {
        "name": ["BHNS"],
        "end_a": ["chu_mohammed_vi"],
        "end_b": ["tanja_balia"],
        "length_km": [round(corridor_line.length / 1000, 2)],
        "stations": [len(stations)],
    },
    geometry=[corridor_line],
    crs=METRIC,
).to_crs(STORAGE)

# 8. Residents near the new stops (straight line, rough): the size of the effect.
cells = gpd.read_parquet(PROCESSED / "population_cells.parquet").to_crs(METRIC)
on_a_line = today[today.n_lines > 0].to_crs(METRIC)


def residents_near(points) -> pd.Series:
    """Per cell: True if the cell centre is within CATCHMENT_M of one of the points."""
    reach = gpd.GeoSeries(points, crs=METRIC).buffer(CATCHMENT_M).union_all()
    return cells.within(reach)


near_station = residents_near(stations)
near_line_19 = residents_near(line_19_stops)
near_today = residents_near(list(on_a_line.geometry))
residents_station = cells.population[near_station].sum()
residents_station_new = cells.population[near_station & ~near_today].sum()
residents_line_19 = cells.population[near_line_19].sum()
residents_line_19_new = cells.population[near_line_19 & ~near_today].sum()

# 9. What the script found.
print("Routes per repair value:")
print(lines.repair.value_counts().to_string())
print(
    f"Filled gaps: {len(gaps)}, {gaps.road_km.sum() if len(gaps) else 0:.1f} km of road in all; "
    f"longest {gaps.road_km.max() if len(gaps) else 0:.2f} km; largest straight link between a "
    f"mapped way and the drivable network {gaps.connector_m.max() if len(gaps) else 0:.0f} m"
)
if len(gaps):
    print(gaps.drop(columns=["from_stop", "to_stop"]).round(2).to_string(index=False))
long_gaps = gaps[gaps.road_km > GAP_LIST_KM] if len(gaps) else gaps
print(f"Filled gaps longer than {GAP_LIST_KM} km of road (to list in the pull request):")
print(long_gaps.round(2).to_string(index=False) if len(long_gaps) else "  none")
mapped_km = (
    gpd.read_parquet(PROCESSED / "bus_lines.parquet")
    .set_index(["line", "name"])
    .length_km.rename("mapped_km")
)
longer = lines.join(mapped_km, on=["line", "name"])
longer = longer[(longer.repair != "incomplete") & (longer.length_km > longer.mapped_km)]
longer = longer.assign(times=longer.length_km / longer.mapped_km).sort_values("times")
print(
    "Repaired paths longer than the mapped ways (they run over part of them twice, e.g. a stop "
    "member out of order in OpenStreetMap; check by eye):"
)
print(
    longer[["line", "name", "repair", "mapped_km", "length_km", "times"]]
    .tail(5)
    .round(2)
    .to_string(index=False)
)
print("Incomplete routes (kept out of extensions and reroutes):")
for r in lines[lines.repair == "incomplete"].itertuples():
    print(f"  {r.line} ({r.osm_route_id}, {r.name}): {r.reason}")
print(f"Terminals: {len(terminals)} places, {terminals.line_ends.sum()} line ends. Busiest:")
print(terminals[["terminal_id", "name", "line_ends", "lines"]].head(10).to_string(index=False))
print(f"Widest terminal group: {terminals.spread_m.max():.0f} m across")
print(
    f"Rapid-bus corridor: {corridor_line.length / 1000:.1f} km, "
    f"{on_named_m / corridor_m:.0%} of it on the four named streets; "
    f"ends {corridor_end_m[0]:.0f} m and {corridor_end_m[1]:.0f} m from their anchors; "
    f"{len(stations)} stations about every {STATION_SPACING_M} m"
)
print(
    f"Line 19 (drawn): {line_19.length / 1000:.1f} km (study: {LINE_19_KM} km), "
    f"{len(line_19_stops)} stops; passes {line_19_to_stadium_m:.0f} m from the stadium and "
    f"{line_19_to_airport_m:.0f} m from the airport anchor"
)
print("Stops per source:")
print(stops_2030.source.value_counts().to_string())
print(
    f"Residents within {CATCHMENT_M} m of a rapid-bus station (straight line): "
    f"{residents_station:,.0f}, of whom {residents_station_new:,.0f} are not within "
    f"{CATCHMENT_M} m of any of today's stops on a line"
)
print(
    f"Residents within {CATCHMENT_M} m of a drawn line 19 stop: {residents_line_19:,.0f}, "
    f"of whom {residents_line_19_new:,.0f} are not near any of today's stops on a line"
)
print(
    f"Main case (config rapid_bus_in_2030): the rapid-bus line "
    f"{'runs' if RAPID_BUS_IN_2030 else 'does not run'} in 2030. Readers of "
    "bus_stops_2030.parquet drop source 'rapid_bus_planned' for the other case."
)

# 10. Merge tests (ticket 19): stop here, with the reason, if one fails.
problems = []
bus_lines = gpd.read_parquet(PROCESSED / "bus_lines.parquet")
keys = ["line", "name", "from", "to", "n_stops"]
if sorted(map(tuple, bus_lines[keys].values)) != sorted(map(tuple, lines[keys].values)):
    problems.append("the routes differ from bus_lines.parquet; re-run 02_bus_network.py")
broken = lines[(lines.repair != "incomplete") & (lines.geom_type != "LineString")]
if len(broken):
    problems.append(f"{len(broken)} repaired routes are not one unbroken path")
missing = set(INCOMPLETE_BY_TICKET) - set(lines.line[lines.repair == "incomplete"])
if missing:
    problems.append(f"routes the ticket names as incomplete are not marked: {sorted(missing)}")
if not CORRIDOR_KM[0] <= corridor_line.length / 1000 <= CORRIDOR_KM[1]:
    problems.append(
        f"corridor is {corridor_line.length / 1000:.1f} km, expected {CORRIDOR_KM[0]} to "
        f"{CORRIDOR_KM[1]} km"
    )
if max(corridor_end_m) > ANCHOR_M:
    problems.append(f"a corridor end is {max(corridor_end_m):.0f} m from its anchor")
if abs(line_19.length / 1000 - LINE_19_KM) > LINE_19_TOLERANCE * LINE_19_KM:
    problems.append(
        f"line 19 is {line_19.length / 1000:.1f} km, more than "
        f"{LINE_19_TOLERANCE:.0%} away from {LINE_19_KM} km"
    )
if line_19_to_stadium_m > LINE_19_NEAR_M:
    problems.append(f"line 19 passes {line_19_to_stadium_m:.0f} m from the stadium")
# Airport: a recorded measurement, not the ticket's 500 m (see LINE_19_AIRPORT_MAX_M above).
print(
    f"Line 19 to the airport anchor (recorded measurement): {line_19_to_airport_m:.0f} m; "
    f"our reading of the study's map gives about 1,000 to 1,300 m; stop above {LINE_19_AIRPORT_MAX_M} m"
)
if line_19_to_airport_m > LINE_19_AIRPORT_MAX_M:
    problems.append(
        f"line 19 passes {line_19_to_airport_m:.0f} m from the airport anchor, more than "
        f"{LINE_19_AIRPORT_MAX_M} m (the upper end of what our reading of the study's map gives)"
    )
outside = added[~added.within(area)]
if len(outside):
    problems.append(f"{len(outside)} added stops lie outside the study area + 1 km")
if (added.source == "osm").any():
    problems.append("an added stop has source 'osm'")
osm_rows = stops_2030[stops_2030.source == "osm"]
if len(osm_rows) != len(today) or set(osm_rows.stop_id) != set(today.stop_id):
    problems.append(f"today's stops changed: {len(osm_rows)} rows, expected {len(today)}")
if problems:
    raise SystemExit("Bus network 2030 checks failed:\n- " + "\n- ".join(problems))

# 11. Save the tables and the map.
columns = [
    "osm_route_id", "line", "name", "from", "to", "operator", "n_stops", "stop_ids",
    "repair", "filled_km", "longest_gap_km", "length_km", "geometry",
]  # fmt: skip
lines[columns].to_parquet(PROCESSED / "bus_lines_repaired.parquet")
terminals.drop(columns="spread_m").to_parquet(PROCESSED / "bus_terminals.parquet")
stops_2030.to_parquet(PROCESSED / "bus_stops_2030.parquet")
corridor.to_parquet(PROCESSED / "rapid_bus_corridor.parquet")

ax = zones.plot(color="whitesmoke", edgecolor="grey", linewidth=0.6, figsize=(10, 8))
lines[lines.repair != "incomplete"].plot(
    ax=ax, color="tab:blue", linewidth=0.5, alpha=0.5, label="today's lines (OpenStreetMap)"
)
lines[lines.repair == "incomplete"].plot(
    ax=ax, color="grey", linewidth=0.8, linestyle="--", label="incomplete in OpenStreetMap"
)
corridor.plot(
    ax=ax, color="tab:red", linewidth=4, alpha=0.6, zorder=3,
    label="planned rapid-bus line (approx.)",
)  # fmt: skip
added[added.source == "rapid_bus_planned"].plot(ax=ax, color="tab:red", markersize=8, zorder=3)
# Line 19 is drawn above the corridor so it stays visible where both share a road.
gpd.GeoSeries([line_19], crs=METRIC).to_crs(STORAGE).plot(
    ax=ax, color="tab:purple", linewidth=1.6, zorder=4, label="line 19, drawn from the 2019 study"
)
added[added.source == "line_19_drawn"].plot(ax=ax, color="tab:purple", markersize=6, zorder=4)
terminals.plot(
    ax=ax, color="black", markersize=terminals.line_ends * 2, zorder=5, label="terminals"
)
for anchor, marker, label in [
    (stadium, "*", stadium["name"]),
    (airport, "^", f"{airport['name']} (terminal)"),
]:
    ax.scatter(
        anchor["lon"], anchor["lat"], marker=marker, s=160, color="gold",
        edgecolor="black", linewidth=0.8, zorder=6, label=label,
    )  # fmt: skip
west, south, east, north = area.bounds
ax.set_xlim(west, east)
ax.set_ylim(south, north)
ax.legend(loc="lower right", fontsize=8)
ax.set_title(
    "Bus network for 2030: today's lines, line 19 and the rapid-bus corridor\n"
    "(both drawn by hand, approximate; © OpenStreetMap contributors)"
)
ax.set_axis_off()
plt.savefig(FIGURES / "bus_network_2030.png", dpi=150, bbox_inches="tight")
print("Saved bus_lines_repaired, bus_terminals, bus_stops_2030, rapid_bus_corridor and the map.")
