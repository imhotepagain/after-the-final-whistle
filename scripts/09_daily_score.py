"""Daily score (ticket 12): for every line that would run after the tournament, the minutes it
saves residents each day, what it brings within reach, what it costs to run and, for a reroute,
what today's passengers lose. It also measures the uptake on today's lines.

    uv run python scripts/09_daily_score.py

Reads   data/processed: routes, route_stops (ticket 10), population_cells with walk_min
        (tickets 02, 06), bus_lines_repaired, bus_stops_2030, rapid_bus_corridor (ticket 19),
        hcp_zones, zones, walk_network.graphml
        data/raw: trackbest_lines.csv (the line study, committed), osm_industrial_land.json,
        osm_places.json (downloaded once here)
Writes  data/processed: journey_times_today.parquet, savings_by_cell.parquet,
        daily_scores.parquet, uptake_measured.csv

How a journey is timed (door to destination, formal buses only, at most one change):
  walk to a stop + half the minutes between buses + ride + walk, or the same with one change,
  or on foot all the way when that is quicker. "Today" is the 2030 reference network on both
  sides of every subtraction: today's mapped lines plus the planned rapid-bus line.
A candidate line is added to that network. A square's time with the line is the smallest, over
the stops where one can board and leave it, of walk + wait + ride + the time from the stop
where one leaves it onward (which may use one of today's lines: the one allowed change).
A journey that rides one of today's lines first and the candidate second is not counted, so
savings are understated.
"""

import io
import itertools
import json
import re
import sys
import time

import geopandas as gpd
import numpy as np
import osmnx as ox
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point
from shapely.ops import polygonize, substring, unary_union

from common import CONFIG, PROCESSED, RAW, load_config, osm_download

started = time.time()


class Recorder(io.TextIOBase):
    """Passes everything printed through, and keeps a copy for the check of the words used."""

    def __init__(self, stream):
        self.stream, self.kept = stream, []

    def write(self, text):
        self.kept.append(text)
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()


recorder = Recorder(sys.stdout)
sys.stdout = recorder


def stop(message: str):
    raise SystemExit(f"09_daily_score.py stopped: {message}")


# ------------------------------------------------------------------ 0. settings

DAYS_PER_MONTH = 30  # ticket 12, steps 8 and 9: monthly figures / 30
YEARS_TO_2030 = 6  # ticket 12, step 5: 2024 -> 2030
TINY = 1e-9  # minutes; below this a journey counts as unchanged
SCORED_TYPES = ["everyday", "separate", "extension", "reroute"]
BANNED_WORDS = r"\b(served|riders|wins|best|optimal|worst)\b"

tangier = load_config("tangier")
assumptions = load_config("assumptions")
sources = load_config("sources")
METRIC = tangier["crs"]["metric"]
STORAGE = tangier["crs"]["storage"]

needed = [
    "walking_speed_kmh", "walk_threshold_minutes", "growth_pace", "bus_speed_everyday_kmh",
    "trips_per_day", "uptake", "saving_cap_minutes", "everyday_headway_minutes",
    "existing_headway_factor", "destinations", "job_zone_land_share", "operating_days_per_year",
    "access_threshold_minutes", "layover_minutes",
]  # fmt: skip
missing = [name for name in needed if name not in assumptions]
if missing:
    stop(f"config/assumptions.yaml has no entry called {missing}")


def one(name):
    return assumptions[name]["values"][0]


WALK_KMH = one("walking_speed_kmh")
NEAR_MINUTES = max(assumptions["walk_threshold_minutes"]["values"])
SPEEDS = assumptions["bus_speed_everyday_kmh"]["values"]
FACTORS = assumptions["existing_headway_factor"]["values"]
DEST_SETS = assumptions["destinations"]["values"]
CAPS = assumptions["saving_cap_minutes"]["values"]
PACES = assumptions["growth_pace"]["values"]
TRIPS = one("trips_per_day")
LAND_SHARE = one("job_zone_land_share")
OPERATING_DAYS = one("operating_days_per_year")
REACH_MINUTES = one("access_threshold_minutes")
REACH_ALSO = assumptions["access_threshold_minutes"].get("alternatives", [])
LAYOVER = one("layover_minutes")
STOP_DEFINITIONS = ["all", "urban"]  # ticket 06, step 1
if one("everyday_headway_minutes") != "median_of_urban_lines":
    stop("everyday_headway_minutes is expected to be the rule 'median_of_urban_lines'")
UPTAKE_PERCENTILES = [int(n) for n in re.findall(r"(\d+)(?:st|nd|rd|th)", one("uptake")["rule"])]
if len(UPTAKE_PERCENTILES) != 3:
    stop("the uptake rule in config/assumptions.yaml must name three percentiles")
for entry in DEST_SETS:
    if abs(entry["centre"] + entry["station"] + entry["job_zones"] - 1) > 0.001:
        stop(f"destination weights '{entry['name']}' do not add up to 1")
if "city_centre" not in tangier:
    stop("config/tangier.yaml has no city_centre (ticket 07 adds it)")
try:
    station = tangier["anchors"]["pickup_points"]["tanger_ville_station"]
except (KeyError, TypeError):
    stop("config/tangier.yaml has no anchors.pickup_points.tanger_ville_station (ticket 03)")

SETTINGS = [
    {"stop_definition": d, "bus_speed_everyday_kmh": s, "existing_headway_factor": f}
    for d in STOP_DEFINITIONS
    for s in SPEEDS
    for f in FACTORS
]
print(
    f"Journey times are computed for {len(SETTINGS)} cases: stop definitions {STOP_DEFINITIONS} "
    f"x bus_speed_everyday_kmh {SPEEDS} (from config/assumptions.yaml) "
    f"x existing_headway_factor {FACTORS}."
)

# ------------------------------------------------------------------ 1. the line study

STUDY_FILE = RAW / "trackbest_lines.csv"
if not STUDY_FILE.exists():
    stop(f"{STUDY_FILE} is missing; it is committed with this script")
study = pd.read_csv(STUDY_FILE, dtype=str, keep_default_na=False, encoding="utf-8")

NUMBER = r"\d[\d   ]*(?:,\d+)?"


def printed_number(text: str) -> float:
    """A figure as printed in French: '10,90' -> 10.9, '86 700' -> 86700.

    Rules: a decimal comma becomes a point; spaces inside a number are thousands separators;
    'un peu plus de 86 700' and 'près de 400 000' give the number printed, with nothing added
    or taken away; a range 'a-b' gives its midpoint; an empty cell gives no value.
    """
    text = text.strip()
    if not text:
        return np.nan
    found = [float(re.sub(r"\s", "", n).replace(",", ".")) for n in re.findall(NUMBER, text)]
    if re.fullmatch(rf"{NUMBER}\s*[-–]\s*{NUMBER}", text):
        return (found[0] + found[1]) / 2
    if len(found) != 1:
        stop(f"cannot read one number in the line study cell '{text}'")
    return found[0]


def printed_hour(text: str) -> float:
    """'6h45' -> 6.75 hours."""
    match = re.fullmatch(r"(\d{1,2})h(\d{2})", text.strip())
    if not match:
        stop(f"cannot read the time '{text}' in the line study")
    return int(match[1]) + int(match[2]) / 60


study["length_km"] = study["length_km"].map(printed_number)
study["boardings_month"] = study["passengers_per_month"].map(printed_number)
study["headway"] = study["headway_minutes"].map(printed_number)
study["service_hours"] = study["service_end"].map(printed_hour) - study["service_start"].map(
    printed_hour
)
study["map_line"] = "L" + study["line"]  # the map writes line 1 as L1 and line I1 as LI1
if len(study) != 44 or study["line"].duplicated().any():
    stop(f"the line study table should hold 44 different lines, found {len(study)}")
if not study["kind"].isin(["urban", "regional"]).all() or study["headway"].isna().any():
    stop("the line study table has a line with no kind or no minutes between buses")
if (study["headway"] <= 0).any() or (study["service_hours"] <= 0).any():
    stop("the line study table has a non-positive headway or service span")
urban = study[study["kind"] == "urban"]
HEADWAY_NEW = float(urban["headway"].median())
HEADWAY_RAPID = float(urban["headway"].min())
SERVICE_HOURS = float(urban["service_hours"].median())
BOARDINGS_FALLBACK = float(urban["boardings_month"].median())
print(
    f"\nLine study: {len(study)} lines ({len(urban)} urban), "
    f"{int(study['boardings_month'].notna().sum())} with monthly passengers. The study does not "
    "say what its passengers count; they are taken as boardings (an assumption)."
)
print(
    f"  minutes between buses, urban lines: median {HEADWAY_NEW:g} (used for every new line and "
    f"for mapped lines absent from the study), shortest {HEADWAY_RAPID:g} (given to the rapid-bus "
    f"line); service span, median {SERVICE_HOURS:.2f} hours a day."
)
stated_headway = dict(zip(study["map_line"], study["headway"], strict=True))
stated_boardings = dict(zip(study["map_line"], study["boardings_month"], strict=True))

# ------------------------------------------------------------------ 2. tables


def read(name, columns):
    path = PROCESSED / name
    if not path.exists():
        stop(f"{path} is missing; run the script that writes it first")
    table = gpd.read_parquet(path)
    lacking = [c for c in columns if c not in table.columns]
    if lacking:
        stop(f"{name} has no column {lacking}")
    return table


cells = read("population_cells.parquet", ["cell_id", "zone", "population", "walk_min"])
cells = cells.reset_index(drop=True)
stops = read("bus_stops_2030.parquet", ["stop_id", "lines", "n_lines", "source"])
lines = read("bus_lines_repaired.parquet", ["osm_route_id", "line", "stop_ids", "repair"])
corridor = read("rapid_bus_corridor.parquet", ["name", "length_km"])
routes = read(
    "routes.parquet",
    ["route_id", "type", "existing_line", "existing_route_id", "length_km", "pattern", "path_id",
     "shuttle_path_id", "pickup", "direct_rule", "geometry"],
)  # fmt: skip
route_stops = read("route_stops.parquet", ["route_id", "stop_seq", "km_from_a"])
zones = read("zones.parquet", ["zone"])
growth = read("hcp_zones.parquet", ["zone", "annual_growth_pct"]).set_index("zone")
if routes["route_id"].duplicated().any():
    stop("routes.parquet has a route_id twice")

# ------------------------------------------------------------------ 3. the walking network

print("\nLoading the walking network...", flush=True)
walk_graph = ox.load_graphml(PROCESSED / "walk_network.graphml")
node_ids = np.array(list(walk_graph.nodes))
node_index = {node: i for i, node in enumerate(node_ids)}
N = len(node_ids)
edges = pd.DataFrame(
    [(node_index[a], node_index[b], float(d["length"])) for a, b, d in walk_graph.edges(data=True)],
    columns=["a", "b", "m"],
)
edges = pd.concat([edges, edges.rename(columns={"a": "b", "b": "a"})])  # walk both ways
edges = edges[edges["a"] != edges["b"]].groupby(["a", "b"], as_index=False)["m"].min()
edges["minutes"] = edges["m"].clip(lower=0.01) / (WALK_KMH * 1000 / 60)
WALK_A, WALK_B = edges["a"].to_numpy(), edges["b"].to_numpy()
WALK_MIN = edges["minutes"].to_numpy()
walk = csr_matrix((WALK_MIN, (WALK_A, WALK_B)), shape=(N, N))
node_points = gpd.GeoSeries(
    gpd.points_from_xy(
        [walk_graph.nodes[n]["x"] for n in node_ids], [walk_graph.nodes[n]["y"] for n in node_ids]
    ),
    crs=STORAGE,
).to_crs(METRIC)
tree = cKDTree(np.c_[node_points.x, node_points.y])
del walk_graph
print(f"  {N:,} junctions, {len(edges) // 2:,} links, walking at {WALK_KMH} km/h.")


def nearest_node(geometry: gpd.GeoSeries) -> np.ndarray:
    """Index of the junction nearest each point (points in the storage CRS)."""
    metric = geometry.to_crs(METRIC)
    return tree.query(np.c_[metric.x, metric.y])[1]


# Squares and stops are attached to their nearest junction, as in ticket 06. The few metres
# between a square's centre and that junction are the same today and with a new line, so they
# cancel out of every saving.
cells["node"] = nearest_node(cells.geometry)
stops = stops[stops["n_lines"] >= 1].reset_index(drop=True)  # stops on no line are left out
stops["node"] = nearest_node(stops.geometry)
stops["urban"] = [
    not all(ref.startswith(("LI", "I")) for ref in refs.split(",")) for refs in stops["lines"]
]
stop_node = dict(zip(stops["stop_id"], stops["node"], strict=True))
stop_urban = dict(zip(stops["stop_id"], stops["urban"], strict=True))
stop_point = dict(zip(stops["stop_id"], stops.geometry.to_crs(METRIC), strict=True))
print(
    f"  stops on at least one line: {len(stops):,} ('all'); without stops of regional or "
    f"industrial lines only: {int(stops['urban'].sum()):,} ('urban')."
)

# ------------------------------------------------------------------ 4. today's lines


def forward_km(path: LineString, points: list) -> np.ndarray:
    """Km along the path of each stop, in running order, never going backwards.

    A stop is placed at the point of the path nearest to it; when that point lies before the
    stop just passed (a path that crosses itself), the nearest point further on is used.
    """
    total, last, out = path.length, 0.0, []
    for point in points:
        here = path.project(point)
        if here < last:
            rest = substring(path, last, total)
            here = last + (rest.project(point) if rest.geom_type == "LineString" else 0.0)
        out.append(here)
        last = here
    return np.array(out) / 1000


services = []  # one per line and direction: the stops in running order and the km between them
skipped, straight = [], []
lines_metric = lines.to_crs(METRIC)
for row in lines_metric.itertuples():
    ids = [s for s in row.stop_ids if s in stop_node]
    if len(ids) < 2:
        skipped.append(f"{row.line} ({len(ids)} stops)")
        continue
    points = [stop_point[s] for s in ids]
    whole = row.geometry is not None and row.geometry.geom_type == "LineString"
    if row.repair != "incomplete" and whole and row.geometry.length > 0:
        km = forward_km(row.geometry, points)
    else:
        # no unbroken path: the stops are joined by straight lines, the shortest ride possible
        steps = [a.distance(b) for a, b in itertools.pairwise(points)]
        km = np.concatenate([[0.0], np.cumsum(steps)]) / 1000
        straight.append(row.line)
    services.append(
        {
            "line": row.line,
            "nodes": np.array([stop_node[s] for s in ids]),
            "urban": np.array([stop_urban[s] for s in ids]),
            "km": km,
            "headway": float(stated_headway.get(row.line, HEADWAY_NEW)),
            "today": True,
        }
    )
rapid = stops[stops["source"] == "rapid_bus_planned"]
if len(corridor) != 1 or len(rapid) < 2:
    stop("the rapid-bus corridor or its stations are missing (ticket 19)")
rapid_path = corridor.to_crs(METRIC).geometry.iloc[0]
rapid_km = np.array([rapid_path.project(p) for p in rapid.geometry.to_crs(METRIC)]) / 1000
order = np.argsort(rapid_km)
for direction in (order, order[::-1]):
    services.append(
        {
            "line": "BHNS",
            "nodes": rapid["node"].to_numpy()[direction],
            "urban": rapid["urban"].to_numpy()[direction],
            "km": np.abs(rapid_km[direction] - rapid_km[direction][0]),
            "headway": HEADWAY_RAPID,
            "today": False,
        }
    )
map_lines = sorted({s["line"] for s in services if s["today"]})
not_in_study = [ref for ref in map_lines if ref not in stated_headway]
drawn_19 = stops[stops["source"] == "line_19_drawn"]
print(
    f"\nToday's network: {len(services) - 2} line directions with at least 2 stops in the stop "
    f"table ({len(map_lines)} lines), plus the rapid-bus line both ways ({len(rapid)} stations, "
    f"{float(corridor['length_km'].iloc[0]):.1f} km, a bus every {HEADWAY_RAPID:g} minutes "
    "before the factor, at the everyday bus speed)."
)
print(f"  mapped lines absent from the study, given the urban median: {not_in_study}")
print(f"  line directions without a usable path, stops joined by straight lines: {straight}")
print(f"  line directions left out (fewer than 2 stops): {skipped}")
print(
    f"  LIMIT: line 19 exists as {len(drawn_19)} stops only (ticket 19 stores no path for it): "
    "it gives no ride here."
)
STOP_NODES = np.unique(np.concatenate([s["nodes"] for s in services]))
STOP_POS = {node: i for i, node in enumerate(STOP_NODES)}
for service in services:
    service["pos"] = np.array([STOP_POS[n] for n in service["nodes"]])


def spread(board: np.ndarray, base: np.ndarray) -> np.ndarray:
    """Minutes from every junction to each destination when one may walk to a stop and board.

    board[s, d] = minutes from boarding at stop junction s to destination d (wait included);
    base[n, d] = the minutes already known without that boarding. One shortest-path search per
    destination, from a made-up start joined to every stop by a link costing board[s, d].
    """
    count = board.shape[1]
    s, d = np.nonzero(np.isfinite(board))
    graph = csr_matrix(
        (
            np.concatenate([WALK_MIN, board[s, d]]),
            (np.concatenate([WALK_A, N + d]), np.concatenate([WALK_B, STOP_NODES[s]])),
        ),
        shape=(N + count, N + count),
    )
    reached = dijkstra(graph, directed=True, indices=N + np.arange(count))[:, :N].T
    return np.minimum(base, reached)


def boarding(onward: np.ndarray, setting: dict, without: str | None = None) -> np.ndarray:
    """board[s, d]: wait + ride on one of today's lines + onward[junction where one gets off]."""
    board = np.full((len(STOP_NODES), onward.shape[1]), np.inf)
    for service in services:
        if service["line"] == without:
            continue
        use = service["urban"] if setting["stop_definition"] == "urban" else slice(None)
        nodes, pos = service["nodes"][use], service["pos"][use]
        if len(nodes) < 2:
            continue
        ride = service["km"][use] / setting["bus_speed_everyday_kmh"] * 60
        wait = service["headway"] * setting["existing_headway_factor"] / 2
        arrive = onward[nodes] + ride[:, None]
        later = np.minimum.accumulate(arrive[::-1], axis=0)[::-1]  # smallest from this stop on
        np.minimum.at(board, pos[:-1], wait + later[1:] - ride[:-1, None])
    return board


def network_times(on_foot: np.ndarray, setting: dict, without: str | None = None):
    """(one_ride, one_change): minutes from every junction with at most 1 and at most 2 buses."""
    one_ride = spread(boarding(on_foot, setting, without), on_foot)
    one_change = spread(boarding(one_ride, setting, without), one_ride)
    return one_ride, one_change


# ------------------------------------------------------------------ 5. destinations

zones_metric = zones.to_crs(METRIC)
study_area = unary_union(list(zones_metric.geometry))
land_json = json.loads((RAW / "osm_industrial_land.json").read_text(encoding="utf-8"))
outlines = []
for item in land_json["elements"]:
    ring = [(p["lon"], p["lat"]) for p in item.get("geometry", [])]
    if item["type"] == "way" and len(ring) >= 4:
        outlines.append(unary_union(list(polygonize(LineString(ring)))))
land = gpd.GeoSeries(outlines, crs=STORAGE).to_crs(METRIC).intersection(study_area)
merged = unary_union([shape for shape in land if not shape.is_empty])  # touching ones merge
job_zones = gpd.GeoDataFrame(geometry=list(getattr(merged, "geoms", [merged])), crs=METRIC)
job_zones = job_zones[job_zones.geom_type == "Polygon"]
job_zones["area_ha"] = job_zones.area / 10_000
job_zones = job_zones.sort_values("area_ha", ascending=False).reset_index(drop=True)
job_zones["land_pct"] = 100 * job_zones["area_ha"] / job_zones["area_ha"].sum()
job_zones["centre"] = job_zones.centroid
job_zones["node"] = nearest_node(gpd.GeoSeries(job_zones["centre"], crs=METRIC).to_crs(STORAGE))
job_zones["zone"] = (
    gpd.sjoin(
        gpd.GeoDataFrame(geometry=job_zones["centre"], crs=METRIC),
        zones_metric[["zone", "geometry"]],
    )
    .groupby(level=0)["zone"]
    .first()
    .reindex(job_zones.index)
)
before = job_zones["land_pct"].cumsum().shift(fill_value=0)
chosen = job_zones[before < 100 * LAND_SHARE - 1e-9].copy()  # largest first, until they hold it
chosen["name"] = [f"job_zone_{i + 1}" for i in range(len(chosen))]
chosen["share_of_job_weight"] = chosen["area_ha"] / chosen["area_ha"].sum()
if abs(job_zones["land_pct"].sum() - 100) > 1e-6 or (job_zones["area_ha"] <= 0).any():
    stop("the industrial and commercial land does not add up to 100%")
if chosen["land_pct"].sum() < 100 * LAND_SHARE:
    stop("the job zones chosen hold less land than job_zone_land_share")
print(
    f"\nJobs: HCP publishes the business census for the prefecture only, so NO job count is "
    f"placed (the ticket's test 'jobs placed add up to each unit's total' has nothing to check). "
    f"jobs_before and jobs_after hold the % of the study area's industrial and commercial land "
    f"(OpenStreetMap outlines, by area) within {REACH_MINUTES} minutes, door to the outline's "
    f"centre. {len(outlines)} outlines, {len(job_zones)} after merging the touching ones and "
    f"cutting at the study area, {job_zones['area_ha'].sum():,.0f} ha (= 100%)."
)
print(
    f"Job zones used as destinations: the {len(chosen)} largest, holding "
    f"{chosen['land_pct'].sum():.1f}% of that land (rule: at least {100 * LAND_SHARE:g}%):"
)
for row in chosen.itertuples():
    weights = ", ".join(
        f"{s['name']} {s['job_zones'] * row.share_of_job_weight:.4f}" for s in DEST_SETS
    )
    print(
        f"  {row.name}: {row.area_ha:,.1f} ha, {row.land_pct:.1f}% of the land, in {row.zone}; "
        f"{100 * row.share_of_job_weight:.1f}% of the job-zone weight; weight: {weights}"
    )

anchor_points = gpd.GeoSeries(
    [
        Point(tangier["city_centre"]["lon"], tangier["city_centre"]["lat"]),
        Point(station["lon"], station["lat"]),
    ],
    crs=STORAGE,
)
DEST_NAMES = ["centre", "station", *chosen["name"]]
DEST_NODES = np.concatenate([nearest_node(anchor_points), chosen["node"].to_numpy()])
DW = len(DEST_NAMES)
DEST_WEIGHTS = np.array(
    [
        [s["centre"], s["station"], *(s["job_zones"] * chosen["share_of_job_weight"])]
        for s in DEST_SETS
    ]
)  # one row per destination set
if not np.allclose(DEST_WEIGHTS.sum(axis=1), 1, atol=0.001):
    stop("the destination weights do not add up to 1")
print(
    f"Destinations: {DEST_NAMES[:2]} and the job zones; weights "
    + "; ".join(
        f"'{s['name']}': centre {s['centre']}, station {s['station']}, job zones {s['job_zones']}"
        for s in DEST_SETS
    )
)

# ------------------------------------------------------------------ 6. places (services)

PLACES_FILE = RAW / "osm_places.json"
PLACE_TYPES = {
    "school": "school",
    "kindergarten": "school",
    "hospital": "hospital",
    "clinic": "health_centre",
    "doctors": "health_centre",
    "marketplace": "market",
}
HOSPITAL_WORDS = ["hôpital", "hopital", "chu", "مستشفى"]  # ticket 12, step 6


def download_places() -> dict:
    west, south, east, north = tangier["bbox"]
    query = f"""[out:json][timeout:120];
        nwr["amenity"~"^({"|".join(PLACE_TYPES)})$"]({south},{west},{north},{east});
        out center tags;"""

    def ask(server):
        answer = requests.post(
            f"{server}/interpreter",
            data={"data": query},
            headers={"User-Agent": "daily-score-script"},
            timeout=180,
        )
        answer.raise_for_status()
        result = answer.json()
        if "error" in result.get("remark", ""):
            raise RuntimeError(result["remark"])
        return result

    return osm_download(ask)


if PLACES_FILE.exists():
    places_json = json.loads(PLACES_FILE.read_text(encoding="utf-8"))
else:
    print("Downloading schools, health places and markets from OpenStreetMap...", flush=True)
    places_json = download_places()
    PLACES_FILE.write_text(json.dumps(places_json), encoding="utf-8")


def is_hospital(names: str) -> bool:
    """The rule, written before counting: the name holds hôpital, hopital, CHU or مستشفى."""
    lower = names.lower()
    return any(
        re.search(r"\bchu\b", lower) if word == "chu" else word in lower for word in HOSPITAL_WORDS
    )


place_rows = []
for item in places_json["elements"]:
    where = item if item["type"] == "node" else item.get("center")
    tags = item.get("tags", {})
    if not where or tags.get("amenity") not in PLACE_TYPES:
        continue
    names = " | ".join(
        dict.fromkeys(tags[k] for k in ("name", "name:fr", "name:ar", "official_name") if k in tags)
    )
    place_rows.append(
        {
            "amenity": tags["amenity"],
            "kind": PLACE_TYPES[tags["amenity"]],
            "names": names,
            "geometry": Point(where["lon"], where["lat"]),
        }
    )
places = gpd.GeoDataFrame(place_rows, geometry="geometry", crs=STORAGE)
in_box = places["amenity"].value_counts().to_dict()
print(f"\nOpenStreetMap places in the study box, by tag: {dict(sorted(in_box.items()))}")
entry = sources.get("osm_places")
if not entry or not entry.get("pulled") or not entry.get("counts"):
    stop("config/sources.yaml needs an osm_places entry with the date pulled and the counts")
if dict(entry["counts"]) != in_box:
    stop(
        f"config/sources.yaml says osm_places holds {dict(entry['counts'])} but the file "
        f"data/raw/osm_places.json holds {in_box}: update the entry (count and date pulled)"
    )
print(f"  config/sources.yaml, osm_places: pulled {entry['pulled']}, same counts per type: yes")
tagged_hospital = places[places["kind"] == "hospital"]
keep = tagged_hospital["names"].map(is_hospital)
print(
    f"Hospital rule (name holds hôpital, hopital, CHU or مستشفى): {int(keep.sum())} kept, "
    f"{int((~keep).sum())} dropped of {len(tagged_hospital)} places tagged hospital."
)
print("  kept: " + "; ".join(sorted(tagged_hospital.loc[keep, "names"])))
print(
    "  dropped: " + "; ".join(sorted(n or "(no name)" for n in tagged_hospital.loc[~keep, "names"]))
)
places = places.drop(index=tagged_hospital.index[~keep])
places = gpd.sjoin(places, zones[["zone", "geometry"]], how="inner").drop(columns="index_right")
places = places.reset_index(drop=True)  # destinations are inside the study area only
places["node"] = nearest_node(places.geometry)
KINDS = ["school", "health_centre", "hospital", "market"]
print("Places kept as destinations, inside the study area, per zone and type:")
print(
    pd.crosstab(places["zone"], places["kind"], margins=True, margins_name="total")
    .reindex(columns=[*KINDS, "total"], fill_value=0)
    .to_string()
)
# One column per junction that holds a place or the centre of a piece of industrial land:
# its % of the land, and its schools, health centres, hospitals and markets.
REACH_NODES = np.unique(np.concatenate([job_zones["node"], places["node"]]))
reach_pos = {node: i for i, node in enumerate(REACH_NODES)}
MEASURES = ["land_pct", *KINDS]
measure = np.zeros((len(REACH_NODES), len(MEASURES)))
np.add.at(measure[:, 0], [reach_pos[n] for n in job_zones["node"]], job_zones["land_pct"])
for k, kind in enumerate(KINDS, 1):
    np.add.at(measure[:, k], [reach_pos[n] for n in places.loc[places["kind"] == kind, "node"]], 1)

# ------------------------------------------------------------------ 7. squares and residents

lived = cells[cells["population"] > 0].reset_index(drop=True)
unknown_zone = sorted(set(lived["zone"]) - set(growth.index))
if unknown_zone:
    stop(f"hcp_zones has no growth rate for {unknown_zone}")
POP_NODES, lived_pos = np.unique(lived["node"], return_inverse=True)
PN = len(POP_NODES)
rate = lived["zone"].map(growth["annual_growth_pct"]).to_numpy() / 100
residents_2030 = np.stack(
    [lived["population"].to_numpy() * (1 + pace * rate) ** YEARS_TO_2030 for pace in PACES], axis=1
)  # one column per growth pace
node_residents_2030 = np.zeros((PN, len(PACES)))
np.add.at(node_residents_2030, lived_pos, residents_2030)
node_residents = np.bincount(lived_pos, weights=lived["population"], minlength=PN)
by_node = np.argsort(lived_pos, kind="stable")  # the squares of each junction, side by side
node_count = np.bincount(lived_pos, minlength=PN)
node_start = np.concatenate([[0], np.cumsum(node_count)[:-1]])
TOTAL_2024 = float(cells["population"].sum())
print(
    f"\nSquares: {len(cells):,}, of which {len(lived):,} with residents ({TOTAL_2024:,.0f} "
    f"residents in 2024), attached to {PN:,} junctions."
)


def squares_of(nodes_at: np.ndarray):
    """Rows of `lived` attached to these junctions, and for each the position in nodes_at."""
    count = node_count[nodes_at]
    which = np.repeat(np.arange(len(nodes_at)), count)
    inside = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    return by_node[np.repeat(node_start[nodes_at], count) + inside], which


# ------------------------------------------------------------------ 8. candidate lines

scored = routes[routes["type"].isin(SCORED_TYPES)].reset_index(drop=True)
other_types = sorted(set(routes["type"]) - set(SCORED_TYPES) - {"shuttle"})
if other_types:
    stop(f"routes.parquet has a type this script does not know: {other_types}")
if scored.empty:
    stop("routes.parquet holds no line that runs after the tournament")
route_stops = route_stops[route_stops["route_id"].isin(scored["route_id"])].copy()
route_stops["node"] = nearest_node(route_stops.geometry)
route_stops = route_stops.sort_values(["route_id", "stop_seq"])
stops_of = {rid: part for rid, part in route_stops.groupby("route_id", sort=False)}
few = [rid for rid in scored["route_id"] if rid not in stops_of or len(stops_of[rid]) < 2]
if few:
    stop(f"{len(few)} lines have fewer than 2 stops in route_stops.parquet, e.g. {few[:5]}")
existing_km = dict(zip(lines["osm_route_id"], lines["length_km"], strict=True))
changed = scored[scored["type"].isin(["extension", "reroute"])]
bad = [
    r.route_id
    for r in changed.itertuples()
    if pd.isna(r.existing_route_id)
    or int(r.existing_route_id) not in existing_km
    or r.existing_line not in map_lines
]
if bad:
    stop(f"extensions or reroutes point to a line that is not on the map: {bad[:5]}")
old_stops = {
    int(r.osm_route_id): {s for s in r.stop_ids}
    for r in lines.itertuples()
    if r.stop_ids is not None
}
kept_stops = route_stops.groupby("route_id")["existing_stop_id"].agg(lambda s: set(s.dropna()))
extensions = scored[scored["type"] == "extension"]
dropping = [
    r.route_id
    for r in extensions.itertuples()
    if old_stops.get(int(r.existing_route_id), set()) - kept_stops.get(r.route_id, set())
]
print(
    f"  Extensions that leave out a stop of the line they extend: {len(dropping)} of "
    f"{len(extensions)}. The extended line is ADDED to today's network and the old line stays "
    "in this script, so no square loses a stop here (LIMIT: if an extension replaced its line, "
    "squares near a left-out stop could lose time)."
)
CANDIDATE_NODES = np.unique(route_stops["node"])
candidate_pos = {node: i for i, node in enumerate(CANDIDATE_NODES)}
print(
    f"\nLines to score: {len(scored):,} "
    f"({scored['type'].value_counts().reindex(SCORED_TYPES, fill_value=0).to_dict()}), "
    f"{len(route_stops):,} stops on {len(CANDIDATE_NODES):,} junctions. Each runs both ways "
    "along its stored path; a reroute replaces both directions of the line it changes."
)

# ------------------------------------------------------------------ 9. journey times today

print("\nJourney times today...", flush=True)
ALL_DEST = np.concatenate([DEST_NODES, REACH_NODES])
on_foot = dijkstra(walk, directed=True, indices=ALL_DEST).T  # junction x destination
today = []  # per setting: what the scoring below needs
journey_parts = []
CHUNK = 120
for setting in SETTINGS:
    one_ride = np.empty((N, len(ALL_DEST)), dtype=np.float32)
    one_change = np.empty((N, len(ALL_DEST)), dtype=np.float32)
    exact_ride, exact_change = network_times(on_foot[:, :DW], setting)
    one_ride[:, :DW], one_change[:, :DW] = exact_ride, exact_change
    for a in range(DW, len(ALL_DEST), CHUNK):
        one_ride[:, a : a + CHUNK], one_change[:, a : a + CHUNK] = network_times(
            on_foot[:, a : a + CHUNK], setting
        )
    if (exact_change > exact_ride + TINY).any() or (exact_ride > on_foot[:, :DW] + TINY).any():
        stop("a change of bus made a journey longer: the network times are wrong")
    today.append(
        {
            "one_ride": exact_ride,  # junction x weighted destination
            "one_change": exact_change[POP_NODES],  # junction with residents x destination
            "one_ride_reach": one_ride[CANDIDATE_NODES, DW:],  # candidate stop x place
            "reach": one_change[POP_NODES, DW:],  # junction with residents x place, minutes
            "removed": {},
        }
    )
    journey_parts.append(
        pd.DataFrame(
            {
                "cell_id": np.tile(cells["cell_id"].to_numpy(), DW),
                "destination": np.repeat(DEST_NAMES, len(cells)),
                **{k: v for k, v in setting.items() if k != "existing_headway_factor"},
                "existing_headway_factor": setting["existing_headway_factor"],
                "minutes": exact_change[cells["node"].to_numpy()].T.ravel(),
            }
        )
    )
    mean = (exact_change[lived["node"]] * lived[["population"]].to_numpy()).sum(0) / TOTAL_2024
    print(
        f"  {setting}: residents' average minutes to the centre {mean[0]:.1f}, "
        f"to the station {mean[1]:.1f}, to {DEST_NAMES[2]} {mean[2]:.1f}",
        flush=True,
    )
journey_times = pd.concat(journey_parts, ignore_index=True)
journey_times["bus_speed_everyday_kmh"] = journey_times["bus_speed_everyday_kmh"].astype(float)
if journey_times["minutes"].isna().any() or not np.isfinite(journey_times["minutes"]).all():
    stop("a square has no journey time today")
if set(journey_times["bus_speed_everyday_kmh"]) != {float(s) for s in SPEEDS}:
    stop("journey times are not computed for every value of bus_speed_everyday_kmh")
for definition in STOP_DEFINITIONS:
    for factor in FACTORS:
        slow, fast = (
            next(
                t["one_change"]
                for t, s in zip(today, SETTINGS, strict=True)
                if s
                == {
                    "stop_definition": definition,
                    "bus_speed_everyday_kmh": speed,
                    "existing_headway_factor": factor,
                }
            )
            for speed in (min(SPEEDS), max(SPEEDS))
        )
        if (fast > slow + 1e-6).any():
            stop("a faster bus gave a longer journey: bus speed is not applied as it should")
print(
    f"  checked: journey times exist for each bus_speed_everyday_kmh in {SPEEDS}, read from "
    "config/assumptions.yaml, and no journey is longer at the higher speed."
)
journey_times.to_parquet(PROCESSED / "journey_times_today.parquet", index=False)
print(f"  wrote journey_times_today.parquet: {len(journey_times):,} rows.")
head_setting = assumptions["headline_case"]["values"][0]
HEAD = next(
    i
    for i, s in enumerate(SETTINGS)
    if s["stop_definition"] == "all"
    and s["bus_speed_everyday_kmh"] == head_setting["bus_speed_everyday_kmh"]
    and s["existing_headway_factor"] == head_setting["existing_headway_factor"]
)
HEAD_SET = next(i for i, s in enumerate(DEST_SETS) if s["name"] == head_setting["destinations"])
within = today[HEAD]["reach"]
for minutes in sorted({REACH_MINUTES, *REACH_ALSO}):
    share = ((within <= minutes) @ measure) * node_residents[:, None]
    share = share.sum(0) / TOTAL_2024
    print(
        f"  today, headline case, within {minutes} min: the average resident reaches "
        f"{share[0]:.1f}% of the industrial and commercial land, {share[1]:.1f} schools, "
        f"{share[2]:.1f} health centres, {share[3]:.2f} hospitals, {share[4]:.2f} markets"
        + (" (the value used)" if minutes == REACH_MINUTES else " (given beside it)")
    )

# ------------------------------------------------------------------ 10. uptake on today's lines

print(f"\nMeasured uptake (residents within {NEAR_MINUTES} minutes' walk of a line's stops):")
print(
    "  Rule for the printed figures of the study: a decimal comma is a point, spaces separate "
    "thousands, 'un peu plus de 86 700' and 'près de 400 000' give the number printed (86,700 "
    "and 400,000), a range gives its midpoint. The study does not say whether its passengers are "
    "boardings; they are taken as boardings (an assumption)."
)
complete = set(lines.loc[lines["repair"] != "incomplete", "line"])
on_map = set(lines["line"])
uptake_rows = []
for row in urban.itertuples():
    if np.isnan(row.boardings_month):
        continue
    if row.map_line == "L19":
        ids = list(drawn_19["stop_id"])  # drawn from the study by ticket 19, not in OSM
        status = "stops drawn by ticket 19"
    elif row.map_line in on_map:
        ids = {s for part in lines.loc[lines["line"] == row.map_line, "stop_ids"] for s in part}
        ids = [s for s in ids if s in stop_node]
        status = "on the map" if row.map_line in complete else "fragment"
    else:
        continue  # not on the map
    if not ids:
        continue
    nodes = np.unique([stop_node[s] for s in ids])
    minutes = dijkstra(walk, directed=True, indices=nodes, min_only=True, limit=NEAR_MINUTES)
    residents = float(node_residents[minutes[POP_NODES] <= NEAR_MINUTES].sum())
    daily = row.boardings_month / DAYS_PER_MONTH
    uptake_rows.append(
        {
            "kind": "line",
            "line": row.map_line,
            "walk_threshold_minutes": float(NEAR_MINUTES),
            "daily_passengers": daily,
            "residents_near_stops": residents,
            "ratio": daily / TRIPS / residents if residents > 0 else np.nan,
            "minutes_between_buses": row.headway,
            "stops_on_map": len(ids),
            "status": status,
        }
    )
measured = pd.DataFrame(uptake_rows)
for row in measured.itertuples():
    flag = "" if 0 <= row.ratio <= 1 else "  <-- outside 0 to 1, flagged and kept"
    used = "" if row.status != "fragment" else "  (mapped as a fragment: kept, ruling D.4)"
    print(
        f"  {row.line:>4}: {row.daily_passengers:>8,.0f} boardings a day, "
        f"{row.residents_near_stops:>9,.0f} residents near its {row.stops_on_map} stops "
        f"({row.status}), uptake {row.ratio:.4f}{flag}{used}"
    )
# Ruling D.4: every urban line of the study that is on the map is used, values outside 0 to 1
# flagged and kept. A line mapped as a fragment is on the map, so it is kept (its few mapped
# stops make its ratio high; the figure without fragments is printed beside it, not used).
# Line 19's stops were drawn from the study by ticket 19; it is kept (open question: is a line
# with stops only 'on the map'? the figure without it is printed beside it, not used).
uptake = measured.reset_index(drop=True)
if len(uptake) < 5 or uptake["ratio"].isna().any():
    stop(f"uptake could be measured on {len(uptake)} lines only, or a line has nobody near it")
levels = np.percentile(uptake["ratio"], UPTAKE_PERCENTILES)
left_out = sorted(set(urban["map_line"]) - set(uptake["line"]))
outside = int((~uptake["ratio"].between(0, 1)).sum())
print(
    f"  {len(uptake)} urban lines used ({int((uptake['status'] == 'fragment').sum())} of them "
    f"mapped as fragments); {outside} outside 0 to 1. Not used (no passengers in the study or "
    f"not on the map): {left_out}"
)
for label, part in [
    ("without the lines mapped as fragments", measured[measured["status"] != "fragment"]),
    ("without line 19 (stops drawn by ticket 19)",
     measured[measured["status"] != "stops drawn by ticket 19"]),
]:  # fmt: skip
    if len(part):
        other = np.percentile(part["ratio"], UPTAKE_PERCENTILES)
        print(
            f"  For comparison, {label} ({len(part)} lines): low {other[0]:.4f}, "
            f"middle {other[1]:.4f}, high {other[2]:.4f}. Not used."
        )
print(
    f"  uptake = (monthly boardings / {DAYS_PER_MONTH} / {TRIPS}) / residents near the stops; "
    + ", ".join(
        f"{name} (percentile {p}) = {v:.4f}"
        for name, p, v in zip(["low", "middle", "high"], UPTAKE_PERCENTILES, levels, strict=True)
    )
)
print(
    "  rank correlation, residents near stops and boardings: "
    f"{uptake['residents_near_stops'].corr(uptake['daily_passengers'], method='spearman'):+.2f}; "
    "boardings and minutes between buses: "
    f"{uptake['daily_passengers'].corr(uptake['minutes_between_buses'], method='spearman'):+.2f}"
)
summary = pd.DataFrame(
    {
        "kind": "summary",
        "line": ["low", "middle", "high"],
        "walk_threshold_minutes": float(NEAR_MINUTES),
        "ratio": levels,
    }
)
UPTAKE_COLUMNS = ["kind", "line", "walk_threshold_minutes", "daily_passengers",
                  "residents_near_stops", "ratio"]  # fmt: skip
uptake = pd.concat([uptake[UPTAKE_COLUMNS], summary], ignore_index=True)[UPTAKE_COLUMNS]
uptake.to_csv(PROCESSED / "uptake_measured.csv", index=False, encoding="utf-8")

# ------------------------------------------------------------------ 11. score every line

print(f"\nScoring {len(scored):,} lines...", flush=True)
caps = np.array(CAPS, dtype=float)
saving_chunks = {(s, j): [] for s in range(len(SETTINGS)) for j in range(len(DEST_SETS))}
score_rows = []
tally = {
    "longer_new": 0, "negative_reroute": 0, "max_capped": -np.inf, "max_residents": 0.0,
    "reach_down": 0, "rows": 0,
}  # fmt: skip
hand = None  # the square worked out by hand
BATCH = 30  # lines per progress line; 20 batches of stop junctions are walked from at once


def removed_line(line: str, s: int):
    """Network times without one of today's lines (both directions), for a reroute."""
    cache = today[s]["removed"]
    if line not in cache:
        ride, change = network_times(on_foot[:, :DW], SETTINGS[s], without=line)
        if (change[POP_NODES] < today[s]["one_change"] - 1e-6).any():
            stop(f"taking line {line} away made a journey shorter: the network times are wrong")
        cache[line] = (ride, change[POP_NODES])
    return cache[line]


# Walking minutes from every junction holding a stop of a candidate line to every junction with
# residents, computed once for all lines (stops shared by several lines are walked once).
walk_to = np.empty((len(CANDIDATE_NODES), PN), dtype=np.float32)
for a in range(0, len(CANDIDATE_NODES), BATCH * 20):
    part = CANDIDATE_NODES[a : a + BATCH * 20]
    walk_to[a : a + len(part)] = dijkstra(walk, directed=True, indices=part)[:, POP_NODES]
print(
    f"  walking minutes from the {len(CANDIDATE_NODES):,} stop junctions to the {PN:,} junctions "
    f"with residents: done, {time.time() - started:.0f} s since the start",
    flush=True,
)
batch_pos = candidate_pos
for start in range(0, len(scored), BATCH):
    batch = scored.iloc[start : start + BATCH]
    for code, route in zip(range(start, start + len(batch)), batch.itertuples(), strict=True):
        its = stops_of[route.route_id]
        nodes = its["node"].to_numpy()
        km = its["km_from_a"].to_numpy(dtype=float)
        walk_c = walk_to[[batch_pos[n] for n in nodes]]  # stop x junction
        nearest_walk = walk_c.min(axis=0)
        nearest_stop = walk_c.argmin(axis=0)
        close = np.nonzero(nearest_walk <= NEAR_MINUTES)[0]  # junctions near the line
        ride_km = np.abs(km[:, None] - km[None, :])
        is_reroute = route.type == "reroute"
        keeps_line = route.type in ("extension", "reroute")
        if keeps_line:
            added_km = max(route.length_km - existing_km[int(route.existing_route_id)], 0.0)
            own_headway = float(stated_headway.get(route.existing_line, HEADWAY_NEW))
            boardings = stated_boardings.get(route.existing_line, np.nan)
            boardings = BOARDINGS_FALLBACK if np.isnan(boardings) else boardings
        for s, setting in enumerate(SETTINGS):
            speed = setting["bus_speed_everyday_kmh"]
            base = today[s]
            ride = ride_km / speed * 60
            if keeps_line:  # the line's own minutes between buses, as today
                headway = own_headway * setting["existing_headway_factor"]
                cost_km, layovers = added_km, 0.0  # only what the change adds; no new layover
            else:
                headway = HEADWAY_NEW
                cost_km, layovers = route.length_km, 2 * LAYOVER
            buses = (2 * cost_km / speed * 60 + layovers) / headway
            bus_km_year = 2 * cost_km * (SERVICE_HOURS * 60 / headway) * OPERATING_DAYS
            lost = boardings / DAYS_PER_MONTH * added_km / speed * 60 if is_reroute else 0.0
            if is_reroute:
                onward_all, without = removed_line(route.existing_line, s)
            else:
                onward_all, without = base["one_ride"], base["one_change"]
            # b[i, d]: wait, ride to the stop where one gets off, then onward (one change allowed)
            via = headway / 2 + (ride[:, :, None] + onward_all[nodes][None, :, :]).min(axis=1)
            # junctions whose journey can change: the line can beat the time without it (lower
            # bound: the nearest stop on foot + the quickest boarding), or, for a reroute, the
            # line's old path mattered to them
            could = (nearest_walk[:, None] + via.min(axis=0)[None, :]) < without
            if is_reroute:
                could |= without != base["one_change"]
            pick = np.nonzero(could.any(axis=1))[0]
            with_line = (walk_c[:, pick].T[:, :, None] + via[None, :, :]).min(axis=1)
            after = np.minimum(without[pick], with_line)
            saving = base["one_change"][pick] - after  # junction x destination, minutes per trip
            if not is_reroute and (saving < -1e-6).any():
                tally["longer_new"] += int((saving < -1e-6).sum())

            # what comes within reach, for the residents near the line's stops; each boards at
            # the stop nearest on foot (an upper bound on their time)
            if len(close):
                slack = REACH_MINUTES - (
                    headway / 2
                    + (
                        ride[:, :, None]
                        + base["one_ride_reach"][[candidate_pos[n] for n in nodes]][None]
                    ).min(axis=1)
                )
                was = base["reach"][close] <= REACH_MINUTES
                now = was | (nearest_walk[close][:, None] <= slack[nearest_stop[close]])
                people = node_residents[close]
                reach_before = (was @ measure).T @ people / people.sum()
                reach_after = (now @ measure).T @ people / people.sum()
                # the land share is a percentage: float rounding can put a full 100 at
                # 100.00000000000001, which is held at 100 (no result changes)
                reach_before[0] = min(reach_before[0], 100.0)
                reach_after[0] = min(reach_after[0], 100.0)
            else:
                reach_before = reach_after = np.zeros(len(MEASURES))
            if (reach_after < reach_before - 1e-9).any():
                tally["reach_down"] += 1

            for j, dest_set in enumerate(DEST_SETS):
                per_trip = saving @ DEST_WEIGHTS[j]
                moved = np.abs(per_trip) > TINY
                at, value = pick[moved], per_trip[moved]
                capped = np.minimum(value[:, None], caps[None, :])  # negative savings kept whole
                if len(value):
                    tally["max_capped"] = max(tally["max_capped"], float((capped - caps).max()))
                    tally["max_residents"] = max(
                        tally["max_residents"], float(node_residents[at].sum())
                    )
                    if is_reroute:
                        tally["negative_reroute"] += int(node_count[at[value < 0]].sum())
                per_day = TRIPS * capped.T @ node_residents_2030[at]  # cap x growth pace
                rows, which = squares_of(at)
                saving_chunks[(s, j)].append(
                    (np.full(len(rows), code, dtype=np.int32), rows.astype(np.int32), value[which])
                )
                for c, cap in enumerate(CAPS):
                    for g, pace in enumerate(PACES):
                        score_rows.append(
                            (
                                route.route_id, setting["stop_definition"], float(speed),
                                float(setting["existing_headway_factor"]), dest_set["name"],
                                float(cap), float(pace), per_day[c, g], reach_before[0],
                                reach_after[0], reach_before[1:].sum(), reach_after[1:].sum(),
                                buses, bus_km_year, lost,
                            )
                        )  # fmt: skip
                if hand is None and s == HEAD and j == HEAD_SET and route.type == "everyday":
                    good = np.nonzero(moved & (per_trip > 1))[0]
                    if len(good):
                        k = good[np.argmax(node_residents[pick[good]])]
                        hand = {
                            "route": route, "node": pick[k], "per_trip": per_trip[k],
                            "saving": saving[k], "nodes": nodes, "km": km, "headway": headway,
                        }  # fmt: skip
    print(
        f"  {min(start + BATCH, len(scored)):,} of {len(scored):,} lines, "
        f"{time.time() - started:.0f} s since the start",
        flush=True,
    )

# ------------------------------------------------------------------ 12. tables

KEY = ["route_id", "stop_definition", "bus_speed_everyday_kmh", "existing_headway_factor",
       "destinations", "saving_cap_minutes", "growth_pace"]  # fmt: skip
daily = pd.DataFrame(
    score_rows,
    columns=[
        *KEY, "minutes_saved_per_day", "jobs_before", "jobs_after", "services_before",
        "services_after", "everyday_buses", "everyday_bus_km_year",
        "passenger_minutes_lost_per_day",
    ],
)  # fmt: skip
daily.to_parquet(PROCESSED / "daily_scores.parquet", index=False)

route_names = pa.array(scored["route_id"].astype(str))
cell_names = pa.array(lived["cell_id"].astype(str))
zone_names = pa.array(lived["zone"].astype(str))
lived_residents = lived["population"].to_numpy()
schema = pa.schema(
    [
        ("route_id", pa.string()), ("cell_id", pa.string()), ("stop_definition", pa.string()),
        ("bus_speed_everyday_kmh", pa.float64()), ("existing_headway_factor", pa.float64()),
        ("destinations", pa.string()), ("minutes_saved_per_trip", pa.float64()),
        ("residents_2024", pa.float64()), ("zone", pa.string()),
    ]
)  # fmt: skip
saving_rows = 0
negative_written = 0
with pq.ParquetWriter(PROCESSED / "savings_by_cell.parquet", schema) as writer:
    for (s, j), parts in saving_chunks.items():
        code = np.concatenate([p[0] for p in parts])
        rows = np.concatenate([p[1] for p in parts])
        value = np.concatenate([p[2] for p in parts])
        if not len(code):
            continue
        setting = SETTINGS[s]
        size = len(code)
        writer.write_table(
            pa.table(
                [
                    pc.take(route_names, pa.array(code)),
                    pc.take(cell_names, pa.array(rows)),
                    pa.array([setting["stop_definition"]] * size),
                    pa.array(np.full(size, float(setting["bus_speed_everyday_kmh"]))),
                    pa.array(np.full(size, float(setting["existing_headway_factor"]))),
                    pa.array([DEST_SETS[j]["name"]] * size),
                    pa.array(value),
                    pa.array(lived_residents[rows]),
                    pc.take(zone_names, pa.array(rows)),
                ],
                schema=schema,
            )
        )
        saving_rows += size
        negative_written += int((value[scored["type"].to_numpy()[code] == "reroute"] < 0).sum())
print(
    f"\nWrote savings_by_cell.parquet: {saving_rows:,} rows (squares with residents whose "
    f"weighted journey time changes), daily_scores.parquet: {len(daily):,} rows, "
    f"uptake_measured.csv: {len(uptake)} rows."
)

# ------------------------------------------------------------------ 13. merge tests

print("\nMerge tests")

# One square worked out by hand: the same numbers again, by a separate, slower route.
if hand is None:
    stop(
        "no everyday line saves any square more than a minute in the headline case: nothing to work out by hand"
    )
setting, base = SETTINGS[HEAD], today[HEAD]
node = POP_NODES[hand["node"]]
from_square = dijkstra(walk, directed=True, indices=[node])[0]
speed = setting["bus_speed_everyday_kmh"]
square = lived[lived["node"] == node].iloc[0]
print(
    f"- One square by hand: {square.cell_id} ({square.zone}, {square.population:.1f} residents), "
    f"line {hand['route'].route_id}, case {setting}, destinations '{DEST_SETS[HEAD_SET]['name']}', "
    f"a bus every {hand['headway']:g} min (wait {hand['headway'] / 2:g}), {speed} km/h."
)
recomputed = 0.0
for d, name in enumerate(DEST_NAMES):
    # today, by trying every line, every stop to board and every stop to get off
    slow_today = from_square[DEST_NODES[d]]
    for service in services:
        use = service["urban"] if setting["stop_definition"] == "urban" else slice(None)
        s_nodes, s_km = service["nodes"][use], service["km"][use]
        wait = service["headway"] * setting["existing_headway_factor"] / 2
        for i in range(len(s_nodes) - 1):
            off = (s_km[i + 1 :] - s_km[i]) / speed * 60 + base["one_ride"][s_nodes[i + 1 :], d]
            slow_today = min(slow_today, from_square[s_nodes[i]] + wait + off.min())
    options = [
        (
            from_square[a] + hand["headway"] / 2 + abs(kb - ka) / speed * 60 + base["one_ride"][b, d],
            i, k, from_square[a], abs(kb - ka) / speed * 60, base["one_ride"][b, d],
        )
        for i, (a, ka) in enumerate(zip(hand["nodes"], hand["km"], strict=True), 1)
        for k, (b, kb) in enumerate(zip(hand["nodes"], hand["km"], strict=True), 1)
    ]  # fmt: skip
    total, i, k, on_foot_min, ride_min, onward_min = min(options)
    gain = slow_today - min(slow_today, total)
    recomputed += DEST_WEIGHTS[HEAD_SET, d] * gain
    print(
        f"    {name}: today {slow_today:.2f} min; with the line, board at stop {i}, leave at stop "
        f"{k}: walk {on_foot_min:.2f} + wait {hand['headway'] / 2:.2f} + ride {ride_min:.2f} + onward "
        f"{onward_min:.2f} = {total:.2f} min; saving {gain:.2f} x weight "
        f"{DEST_WEIGHTS[HEAD_SET, d]:.4f}"
    )
gap = abs(recomputed - hand["per_trip"]) / max(abs(hand["per_trip"]), TINY)
print(
    f"    weighted saving per trip: {recomputed:.4f} min by hand, {hand['per_trip']:.4f} in the "
    f"table: {100 * gap:.3f}% apart (limit 1%)."
)
if gap > 0.01:
    stop("the square worked out by hand differs from the table by more than 1%")

print(
    f"- No capped saving per trip exceeds saving_cap_minutes {CAPS}: largest (capped saving - cap) "
    f"= {tally['max_capped']:+.6f} min. savings_by_cell holds the saving before the cap."
)
if tally["max_capped"] > 1e-9:
    stop("a capped saving exceeds saving_cap_minutes")
print(
    f"- Bus speed: bus_speed_everyday_kmh = {SPEEDS} from config/assumptions.yaml; journey times "
    f"computed for each ({journey_times.groupby('bus_speed_everyday_kmh').size().to_dict()} rows)."
)
new_kinds = daily[daily["route_id"].isin(scored.loc[scored["type"] != "reroute", "route_id"])]
fewer = int((new_kinds["jobs_after"] < new_kinds["jobs_before"] - 1e-9).sum())
print(
    f"- New lines and extensions: squares whose journey gets longer: {tally['longer_new']}; "
    f"rows with jobs_after below jobs_before: {fewer} of {len(new_kinds):,}."
)
if tally["longer_new"] or fewer:
    stop("a new line or an extension made a journey longer or took land out of reach")
reroute_ids = set(scored.loc[scored["type"] == "reroute", "route_id"])
print(
    f"- Reroutes: {len(reroute_ids)} lines; squares kept with a negative saving: "
    f"{tally['negative_reroute']:,} computed, {negative_written:,} written to savings_by_cell "
    "(never set to 0; the cap leaves them whole)."
)
if tally["negative_reroute"] != negative_written:
    stop("squares with a negative saving were lost between the computation and the table")
direct = routes[(routes["type"] == "shuttle") & (routes["pattern"] == "direct")]
everyday = routes[routes["type"] == "everyday"]
scored_ids = set(daily["route_id"])
# Ruling 11 (9 Dec 13:40, confirmed 13 Dec): a direct row is scored through the everyday line
# linked to its own path (shuttle_path_id), or, printed by name, (a) through an everyday line on
# exactly the same streets that ticket 10 stored once, or (b) through the line of another direct
# row of the same pick-up point on exactly the same streets. "Same streets" is exact geometric
# equality, no tolerance.
own_line = everyday.groupby("shuttle_path_id")["route_id"].apply(list).to_dict()
unscored, shared = [], []
for r in direct.itertuples():
    lines_of = [e for e in own_line.get(r.path_id, []) if e in scored_ids]
    if lines_of:
        continue
    twin = direct[
        (direct["pickup"] == r.pickup) & (direct["path_id"] != r.path_id)
        & direct.geometry.geom_equals_exact(r.geometry, tolerance=0)
    ]  # fmt: skip
    via = [(t.route_id, e) for t in twin.itertuples() for e in own_line.get(t.path_id, [])
           if e in scored_ids]  # fmt: skip
    if via:
        shared.append((r.route_id, r.path_id, r.direct_rule, "b", via[0]))
        continue
    same = everyday[everyday.geometry.geom_equals_exact(r.geometry, tolerance=0)]
    same = [e for e in same["route_id"] if e in scored_ids]
    if same:
        shared.append((r.route_id, r.path_id, r.direct_rule, "a", (None, same[0])))
        continue
    unscored.append(r.route_id)
print(
    f"- Everyday version of every direct shuttle: {len(direct)} direct shuttles, "
    f"{len(direct) - len(unscored) - len(shared)} through the everyday line of their own path, "
    f"{len(shared)} through a line they share (ruling 11), {len(unscored)} with none."
)
for rid, pid, rule, case, (twin_id, line_id) in shared:
    print(
        f"    {rid} ({pid}, {rule}): case ({case}), "
        + (f"the same streets as {twin_id}" if case == "b" else "the same streets as the line")
        + f"; scored through {line_id}"
    )
if unscored:
    stop(f"direct shuttles with no everyday line to score: {unscored}")
print(
    f"- Growth pace 0: the most residents on any one line is {tally['max_residents']:,.0f}, the "
    f"study area held {TOTAL_2024:,.0f} in 2024."
)
if tally["max_residents"] > TOTAL_2024 + 1e-6:
    stop("a line counts more residents than the study area holds")
print("- OSM places: in config/sources.yaml with date and counts (checked above); per zone above.")
print("- Hospital rule: in the script; names kept and dropped printed above.")
print("- Jobs placed: none (rulings of 8 Dec 2026); the land shares add up to 100% (checked).")
print("- Job zones used as destinations: printed above with area, weights and share of land.")
print("- Measured uptake: printed per line above; values outside 0 to 1 are flagged and kept.")
combos = len(SETTINGS) * len(DEST_SETS) * len(CAPS) * len(PACES)
print(
    f"- Rows of daily_scores: {len(daily):,} = {len(scored):,} lines x {combos} combinations "
    f"({len(STOP_DEFINITIONS)} stop definitions x {len(SPEEDS)} speeds x {len(FACTORS)} headway "
    f"factors x {len(DEST_SETS)} destination sets x {len(CAPS)} caps x {len(PACES)} growth paces)."
)
if len(daily) != len(scored) * combos or daily.duplicated(KEY).any():
    stop("daily_scores does not hold one row per line and combination")
if daily.drop(columns=KEY).isna().any().any():
    stop("daily_scores has an empty value")
if tally["reach_down"]:
    stop("a line took a place out of reach: the reach counts are wrong")

head = daily[
    (daily["stop_definition"] == "all")
    & (daily["bus_speed_everyday_kmh"] == head_setting["bus_speed_everyday_kmh"])
    & (daily["existing_headway_factor"] == head_setting["existing_headway_factor"])
    & (daily["destinations"] == head_setting["destinations"])
    & (daily["saving_cap_minutes"] == head_setting["saving_cap_minutes"])
    & (daily["growth_pace"] == head_setting["growth_pace"])
].merge(scored[["route_id", "type"]], on="route_id")
print("\nHeadline case, before uptake, by type of line (median of the lines):")
print(
    head.groupby("type")[
        ["minutes_saved_per_day", "jobs_before", "jobs_after", "services_before", "services_after",
         "everyday_buses", "everyday_bus_km_year", "passenger_minutes_lost_per_day"]
    ].median().round(2).to_string()
)  # fmt: skip
print(
    "Notes: jobs_* = % of industrial and commercial land within reach, services_* = places within "
    "reach (schools + health centres + hospitals + markets), both averaged over the residents "
    f"within {NEAR_MINUTES} minutes' walk of the line's stops; for a reroute they count what the "
    "new section brings, not what the old section loses (LIMIT). OpenStreetMap places are mapped "
    "unevenly between zones, so services stay a reported number, never part of an objective. "
    "For an extension or a reroute, buses and bus-km are those the change adds."
)
print(
    "LIMIT (reroutes): the old line is taken out of the whole network, and the rerouted line, "
    "like every candidate line (ruling D.8), is only the FIRST bus of a journey, then one change "
    "onto today's lines. A journey that rode the old line as its second bus loses it, and the "
    "rerouted line cannot replace it there. Reroute minutes therefore lean negative by "
    "construction (the cautious side for the project's hypothesis) and are not a finding on their "
    "own; a second build that let the rerouted line be the second bus gave the opposite sign on "
    "stand-in data."
)

names = [*journey_times.columns, *daily.columns, *schema.names, *uptake.columns]
text = "".join(recorder.kept) + " " + " ".join(names).replace("_", " ")
found = sorted(set(re.findall(BANNED_WORDS, text, flags=re.IGNORECASE)))
print(f"- Words not to use in the output or the column names: found {found}.")
if found:
    stop(f"the output or a column name uses {found}")
print(
    f"\nDone in {time.time() - started:.0f} s. Settings read from {CONFIG.name}/assumptions.yaml."
)
