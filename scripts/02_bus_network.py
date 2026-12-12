"""Bus stops, bus lines and the walking network, from OpenStreetMap.

Reads   data/processed/zones.parquet        from 00_boundaries.py
        config/tangier.yaml anchors         only to check each is within 300 m of a street (ticket #5)
        data/processed/hcp_zones.parquet    from 01_hcp_tables.py (only for the summary)
Writes  data/processed/bus_stops.parquet    one row per stop: name, lines that call there, zone
        data/processed/bus_lines.parquet    one row per line and direction, with its path
        data/processed/walk_network.graphml streets and footpaths people can walk on
        figures/bus_network.png             quick map to check the result by eye

The first run downloads from OpenStreetMap and keeps the answers in data/raw, so later
runs work offline and give the same result. Delete data/raw/osm_bus.json to refresh.
"""

import json

import geopandas as gpd
import matplotlib.pyplot as plt
import osmnx as ox
import pandas as pd
import requests
from shapely.geometry import LineString, MultiLineString, Point

from common import FIGURES, PROCESSED, RAW, load_config, osm_download

tangier = load_config()
METRIC = tangier["crs"]["metric"]
ox.settings.cache_folder = RAW / "osm_cache"

BUS_FILE = RAW / "osm_bus.json"

zones = gpd.read_parquet(PROCESSED / "zones.parquet")
# The study area plus 1 km around it: a stop just across the edge still serves residents.
area_metric = zones.to_crs(METRIC).union_all().buffer(1000)
area = gpd.GeoSeries([area_metric], crs=METRIC).to_crs(zones.crs).iloc[0]


# 1. Download every bus route that touches the area, with its stops and its path.
def download_bus_data() -> dict:
    west, south, east, north = area.bounds
    box = f"{south},{west},{north},{east}"
    query = f"""[out:json][timeout:120];
        (relation["route"="bus"]({box}); node["highway"="bus_stop"]({box}););
        out body; >; out body qt;"""

    def ask(server):
        answer = requests.post(
            f"{server}/interpreter",
            data={"data": query},
            headers={"User-Agent": "tangier-bus-network-script"},
            timeout=180,
        )
        answer.raise_for_status()
        return answer.json()

    return osm_download(ask)


if BUS_FILE.exists():
    osm = json.loads(BUS_FILE.read_text(encoding="utf-8"))
else:
    print("Downloading bus routes from OpenStreetMap...")
    osm = download_bus_data()
    BUS_FILE.write_text(json.dumps(osm), encoding="utf-8")

# 2. Sort what came back. OSM has three kinds of object:
#    node = a point, way = a line through nodes, relation = a group (here: one bus route).
nodes, ways, routes = {}, {}, []
for item in osm["elements"]:
    if item["type"] == "node":
        # the same node can come twice, once with its tags and once without: keep the tags
        if item["id"] not in nodes or "tags" in item:
            nodes[item["id"]] = item
    elif item["type"] == "way":
        ways[item["id"]] = item
    elif item["type"] == "relation":
        routes.append(item)

# 3. Lines: one row per route, which in OSM is one line in one direction.
line_rows = []
lines_at_stop = {}  # stop id -> set of line numbers that call there
for route in routes:
    tags = route["tags"]
    paths = []
    n_stops = 0
    for member in route["members"]:
        if member["type"] == "way" and member["ref"] in ways:
            points = [(nodes[n]["lon"], nodes[n]["lat"]) for n in ways[member["ref"]]["nodes"]]
            if len(points) >= 2:
                paths.append(LineString(points))
        elif member["type"] == "node":
            n_stops += 1
            lines_at_stop.setdefault(member["ref"], set()).add(tags["ref"])
    line_rows.append(
        {
            "line": tags["ref"],
            "name": tags.get("name", ""),
            "from": tags.get("from", ""),
            "to": tags.get("to", ""),
            "operator": tags.get("operator", "").title(),
            "n_stops": n_stops,
            "geometry": MultiLineString(paths),
        }
    )

lines = gpd.GeoDataFrame(line_rows, crs="EPSG:4326").sort_values(["line", "name"])
lines["length_km"] = (lines.to_crs(METRIC).length / 1000).round(1)
lines = lines.reset_index(drop=True)

# 4. Stops: every point a route calls at, plus bus stops mapped on their own.
stop_rows = []
for node_id, node in nodes.items():
    tags = node.get("tags", {})
    if node_id in lines_at_stop or tags.get("highway") == "bus_stop":
        served_by = sorted(lines_at_stop.get(node_id, []))
        stop_rows.append(
            {
                "stop_id": node_id,
                "name": tags.get("name", ""),
                "lines": ",".join(served_by),
                "n_lines": len(served_by),
                "geometry": Point(node["lon"], node["lat"]),
            }
        )

stops = gpd.GeoDataFrame(stop_rows, crs="EPSG:4326")
stops = stops[stops.within(area)]
# Which zone each stop is in (empty for the stops in the 1 km band outside).
stops = stops.sjoin(zones[["zone", "geometry"]], how="left", predicate="within")
stops = stops.drop(columns="index_right").reset_index(drop=True)

# 5. The walking network: every street and path open to pedestrians.
WALK_FILE = PROCESSED / "walk_network.graphml"
if WALK_FILE.exists():
    walk = ox.load_graphml(WALK_FILE)
else:
    print("Downloading the walking network from OpenStreetMap (a few minutes)...")

    def download_walk(server):
        ox.settings.overpass_url = server
        return ox.graph_from_polygon(area, network_type="walk")

    walk = osm_download(download_walk)
    ox.save_graphml(walk, WALK_FILE)

# 6. Merge tests (ticket #3): stop here, with the reason, if the data is not what we expect.
problems = []
if len(stops) < 900:
    problems.append(f"only {len(stops)} stops, expected at least 900")
if lines.line.nunique() != 50:
    problems.append(f"{lines.line.nunique()} line numbers, expected 50")
if lines.geometry.is_empty.sum() > 2:
    problems.append(f"{lines.geometry.is_empty.sum()} lines have no path, expected at most 2")
if walk.number_of_nodes() <= 30_000:
    problems.append(f"walking network has only {walk.number_of_nodes()} junctions")
zones_without_stops = set(zones.zone) - set(stops.zone.dropna())
if zones_without_stops:
    problems.append(f"no stop found in: {sorted(zones_without_stops)}")

# Merge test of ticket #5, here and not in 00_boundaries.py because it needs the walking network:
# each of the 12 anchors is within 300 m of a street in it.
ANCHOR_MAX_STREET_M = 300
anchors = tangier["anchors"]
anchor_list = [("stadium", anchors["stadium"])]
for group in ("pickup_points", "fan_zones", "rapid_bus_ends"):
    anchor_list += list(anchors[group].items())
anchor_points = gpd.GeoSeries(
    [Point(item["lon"], item["lat"]) for _, item in anchor_list], crs="EPSG:4326"
).to_crs(METRIC)
walk_streets = ox.graph_to_gdfs(walk, nodes=False).to_crs(METRIC)
_, street_distance = walk_streets.sindex.nearest(
    anchor_points.values, return_all=False, return_distance=True
)
for (anchor_name, _), metres in zip(anchor_list, street_distance, strict=True):
    if metres > ANCHOR_MAX_STREET_M:
        problems.append(
            f"anchor {anchor_name} is {metres:.0f} m from the nearest street of the walking "
            f"network, more than {ANCHOR_MAX_STREET_M} m"
        )
print(
    f"Anchors: {len(anchor_list)}, the farthest {street_distance.max():.0f} m from a street "
    f"({anchor_list[int(street_distance.argmax())][0]}); limit {ANCHOR_MAX_STREET_M} m"
)
if problems:
    raise SystemExit("Bus network checks failed:\n- " + "\n- ".join(problems))

# 7. Save the tables and a map.
stops.to_parquet(PROCESSED / "bus_stops.parquet")
lines.to_parquet(PROCESSED / "bus_lines.parquet")

ax = zones.plot(color="whitesmoke", edgecolor="grey", linewidth=0.6, figsize=(10, 8))
lines.plot(ax=ax, color="tab:blue", linewidth=0.5, alpha=0.5)
stops.plot(ax=ax, color="tab:red", markersize=2)
west, south, east, north = area.bounds
ax.set_xlim(west, east)
ax.set_ylim(south, north)
ax.set_title(
    f"Bus network: {lines.line.nunique()} lines, {len(stops)} stops (© OpenStreetMap contributors)"
)
ax.set_axis_off()
plt.savefig(FIGURES / "bus_network.png", dpi=150, bbox_inches="tight")

# 8. A first look: how many stops each zone has for its population.
hcp = pd.DataFrame(gpd.read_parquet(PROCESSED / "hcp_zones.parquet").drop(columns="geometry"))
summary = hcp[["zone", "population", "area_km2"]].merge(
    stops.groupby("zone").size().rename("stops").reset_index(), on="zone", how="left"
)
summary["stops"] = summary["stops"].fillna(0).astype(int)
summary["stops_per_10k_residents"] = (summary.stops / summary.population * 10_000).round(1)
summary["stops_per_km2"] = (summary.stops / summary.area_km2).round(1)
print(summary.drop(columns="area_km2").to_string(index=False))
print(
    f"{lines.line.nunique()} lines ({len(lines)} with both directions), {len(stops)} stops, "
    f"walking network: {walk.number_of_nodes():,} junctions and {walk.number_of_edges():,} links"
)
