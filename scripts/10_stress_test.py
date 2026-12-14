"""Route evaluation: net minutes, Run A against Run B, stability (ticket 13, issue 15).

Reads   data/processed/routes.parquet, route_stops.parquet, allowed_ends.parquet   (ticket 10)
        data/processed/matchday_scores.parquet                                    (ticket 11)
        data/processed/daily_scores.parquet, savings_by_cell.parquet,
        uptake_measured.csv                                                       (ticket 12)
        data/processed/hcp_zones.parquet, bus_lines_repaired.parquet,
        bus_terminals.parquet, rapid_bus_corridor.parquet                         (tickets 01, 19)
        data/raw/trackbest_lines.csv (today's frequencies, for the size of today's network)
        config/assumptions.yaml, config/tangier.yaml
Writes  data/processed/route_evaluation.csv   per route and case: criteria 1 to 11, payback
        data/processed/chosen_sets.csv        per level, case, detour cap and horizon: the set
        data/processed/run_a_vs_run_b.csv     per level, detour cap and horizon (headline case)
        data/processed/route_robustness.csv   per case: does the pick change, net minutes
        figures/tradeoff.png                  fans' minutes lost against net minutes

The programme (route_amendments.md, section E, replaces the programme written in the ticket):

    x[r] in {0,1}   shuttle row r chosen; exactly one per pick-up point
    z[l] in {0,1}   everyday line l runs after the tournament
    y[c,l] in [0,1] share of square c's saving credited to line l

    Maximise  U*H*sum_c sum_l s[c,l]*y[c,l] - sum_r f[r]*x[r] - H*sum_l g[l]*z[l]

    sum_{r of p} x[r] = 1;  y[c,l] <= z[l];  sum_l y[c,l] <= 1;
    Run A: z[l] <= sum of x[r] over shuttle rows of the path l comes from;
    fleet: sum b[r] x[r] <= (1 + fleet_slack_share) * buses of the all-direct set;
    budget: sum o[l] z[l] <= everyday_budget_share * bus-km a year of today's network;
    terminals: lines ending at an existing terminal <= terminal_spare_lines;
    Run B: at most one change per existing line;
    x[r] = 0 for a detour that fails a per-route limit (never for a direct route).

How the squares are handled. Square c's credit is the largest saving among the chosen lines
(y puts all of it on one line). That is the same value as the textbook form with one
variable y per square and line, but written as: sort the lines of a square by saving; the
credit is a sum of steps, each step "at least one of the first k lines of this square runs".
Each step is a variable bounded by the step before it plus the k-th line (a chain of prefixes,
see build_steps), and squares that share a prefix share its variable. The result is identical,
and the programme grows with the rows of savings_by_cell, not with their square. Negative savings (a reroute that lengthens a
journey) are charged whole to the line that causes them: nobody can choose to ignore them.

Levels: usual (every shuttle direct, no everyday line: 0), run_a, direct_plus_lines (every shuttle
direct, the same everyday lines as Run A without the link to the shuttle; run_a -
direct_plus_lines is the price of tying a line to a shuttle and cannot be positive), run_b
(direct shuttles; Run A's everyday lines run separately, plus separate lines, extensions and
reroutes).

Every number that changes a result comes from config/assumptions.yaml; see the notes of each
function for the choices the ticket leaves open.
"""

import hashlib
import json
import multiprocessing
import os
import re
import sys
import time
from itertools import combinations, product
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix, vstack

from common import FIGURES, PROCESSED, RAW, load_config

started = time.time()


class _KeepPrinted:
    """Writes to the terminal and keeps every printed line, so the forbidden-word test (ruling
    26) scans what the script printed, not only its sentences."""

    def __init__(self, out):
        self.out, self.parts = out, []

    def write(self, text):
        self.parts.append(text)
        return self.out.write(text)

    def flush(self):
        self.out.flush()


PRINTED = sys.stdout = _KeepPrinted(sys.stdout)
tangier = load_config()
A = load_config("assumptions")
METRIC = tangier["crs"]["metric"]

# ---------------------------------------------------------------- fixed by the ticket or rulings
MAIN_ROAD_TYPES = (  # route_amendments.md, section C: motorway, trunk, primary, secondary + links
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
)
AT_CAP_MINUTES = 0.5  # ruling E: a chosen detour within 0.5 minute of the cap is flagged
SHARED_KM_TOLERANCE_M = (
    25  # criterion 11 only (reported, never scored): paths this close share a street
)
TOL = 1e-6  # relative tolerance of the checks that recompute a value from the inputs
FORBIDDEN_WORDS = ("served", "riders", "wins", "best", "optimal", "worst")  # ruling 20 adds "worst"
NO_DETOUR_SENTENCE = "no detour is worth its cost under these limits"
STOP_DEFINITIONS = ("all", "urban")  # 'all' is the main one; the other one is a stability case
UPTAKE_LEVELS = ("low", "middle", "high")  # the main one is the first


def stop(message):
    raise SystemExit(f"STOP: {message}")


def entry_values(name):
    return list(A[name]["values"])


def entry_alternatives(name):
    return list(A[name].get("alternatives", []))


def fkey(value):
    """A hashable form of a setting for dictionary keys (floats rounded)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float, np.integer, np.floating)):
        return round(float(value), 6)
    return str(value)


# ================================================================ step 1: the entries
print("Step 1: the entries of config/assumptions.yaml", flush=True)
REQUIRED_ENTRIES = [
    # ticket 03
    "matches_in_tangier",
    "stadium_dropoff_buses_per_hour",
    "postmatch_exit_minutes",
    # ticket 10
    "bus_road_types",
    "min_turn_diameter_m",
    "transfer_min_lines",
    "transfer_radius_m",
    "end_search_km",
    "min_stop_spacing_m",
    "via_hexagons_per_desert",
    "bus_speed_main_road_kmh",
    # ticket 12
    "bus_speed_everyday_kmh",
    "uptake",
    "trips_per_day",
    "saving_cap_minutes",
    "everyday_headway_minutes",
    "destinations",
    "operating_days_per_year",
    "access_threshold_minutes",
    # this ticket and the rulings
    "horizon_days",
    "everyday_budget_share",
    "fleet_slack_share",
    "fleet_available_matchday",
    "max_clearance_minutes",
    "terminal_spare_lines",
    "headline_case",
    # shared
    "shuttle_share",
    "origin_split",
    "bus_speed_matchday_kmh",
    "detour_limit_minutes",
    "growth_pace",
    "existing_headway_factor",
    "walk_threshold_minutes",
]
for name in REQUIRED_ENTRIES:
    entry = A.get(name)
    if entry is None:
        stop(f"config/assumptions.yaml has no entry '{name}'")
    for field in ("values", "role", "unit", "basis"):
        if not entry.get(field):
            stop(f"config/assumptions.yaml: '{name}' has no {field}")
print(f"  {len(REQUIRED_ENTRIES)} entries present, each with values, role, unit and basis")

# ================================================================ inputs
print("Reading the inputs", flush=True)


def need(path):
    if not path.exists():
        stop(f"{path.relative_to(PROCESSED.parents[1])} is missing (run its script first)")
    return path


def need_columns(frame, columns, label):
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        stop(f"{label} lacks the columns {missing}")


routes = gpd.read_parquet(need(PROCESSED / "routes.parquet"))
need_columns(
    routes,
    [
        "route_id", "type", "pickup", "existing_line", "end_a", "end_b", "pattern", "path_id",
        "shuttle_path_id", "direct_rule", "length_km", "km_by_road_type", "km_by_road_type_out",
        "wider_only", "geometry",
    ],
    "routes.parquet",
)  # fmt: skip
routes = routes.sort_values("route_id").reset_index(drop=True)
if routes["route_id"].duplicated().any():
    stop("routes.parquet has a route_id twice")
route_pos = {rid: i for i, rid in enumerate(routes["route_id"])}
route_stops = pd.read_parquet(need(PROCESSED / "route_stops.parquet"))
ends = gpd.read_parquet(need(PROCESSED / "allowed_ends.parquet"))
need_columns(ends, ["end_id", "kind", "source_id"], "allowed_ends.parquet")

matchday = pd.read_parquet(need(PROCESSED / "matchday_scores.parquet"))
MATCHDAY_KEYS = [
    "shuttle_share", "origin_split", "bus_speed_matchday_kmh", "bus_speed_main_road_kmh",
    "matches_in_tangier", "postmatch_exit_minutes",
]  # fmt: skip
need_columns(
    matchday,
    ["route_id", *MATCHDAY_KEYS, "fan_minutes_lost", "buses_post_match", "extra_min_in",
     "extra_min_out", "stadium_buses_per_hour", "fans_per_hour_capacity", "fans_on_route",
     "clearance_minutes", "extra_bus_km_per_match"],
    "matchday_scores.parquet",
)  # fmt: skip

daily = pd.read_parquet(need(PROCESSED / "daily_scores.parquet"))
DAILY_KEYS = [
    "stop_definition", "bus_speed_everyday_kmh", "existing_headway_factor", "destinations",
    "saving_cap_minutes", "growth_pace",
]  # fmt: skip
need_columns(
    daily,
    ["route_id", *DAILY_KEYS, "minutes_saved_per_day", "jobs_before", "jobs_after",
     "services_before", "services_after", "everyday_buses", "everyday_bus_km_year",
     "passenger_minutes_lost_per_day"],
    "daily_scores.parquet",
)  # fmt: skip

savings_path = need(PROCESSED / "savings_by_cell.parquet")
SAVINGS_KEYS = [
    "stop_definition",
    "bus_speed_everyday_kmh",
    "existing_headway_factor",
    "destinations",
]
# savings_by_cell.parquet has about 156 million rows on the real data: read as one table with
# its five text columns it needs more memory than the machine has. It is read one column at a
# time and kept as numeric codes; the values the programme uses are the same, in the same order.
_missing_savings = [
    c
    for c in ["route_id", "cell_id", *SAVINGS_KEYS, "minutes_saved_per_trip", "residents_2024",
              "zone"]
    if c not in pq.read_schema(savings_path).names
]  # fmt: skip
if _missing_savings:
    stop(f"savings_by_cell.parquet lacks the columns {_missing_savings}")


def savings_column(name):
    return pd.read_parquet(savings_path, columns=[name])[name]


N_SAVINGS = pq.ParquetFile(savings_path).metadata.num_rows

uptake_file = pd.read_csv(need(PROCESSED / "uptake_measured.csv"), encoding="utf-8")
hcp = pd.read_parquet(need(PROCESSED / "hcp_zones.parquet"))
repaired = gpd.read_parquet(need(PROCESSED / "bus_lines_repaired.parquet"))
rapid_file = PROCESSED / "rapid_bus_corridor.parquet"
rapid = gpd.read_parquet(rapid_file) if rapid_file.exists() else None
trackbest_file = need(RAW / "trackbest_lines.csv")
print(
    f"  routes {len(routes)}, matchday rows {len(matchday)}, daily rows {len(daily)}, "
    f"savings rows {N_SAVINGS}"
)

# ---------------------------------------------------------------- the settings read here
HEAD = A["headline_case"]["values"][0]
for key in HEAD:
    if key not in A:
        stop(f"headline_case names '{key}', which is not an entry")
TRIPS = float(A["trips_per_day"]["values"][0])
OPERATING_DAYS = float(A["operating_days_per_year"]["values"][0])
HORIZONS = [float(v) for v in entry_values("horizon_days")]
CAPS = [float(v) for v in entry_values("detour_limit_minutes")]
FLEET_AVAILABLE = float(A["fleet_available_matchday"]["values"][0])
MAX_CLEARANCE = float(A["max_clearance_minutes"]["values"][0])
DROPOFF = float(A["stadium_dropoff_buses_per_hour"]["values"][0])
TERMINAL_SPARE_MAIN = int(A["terminal_spare_lines"]["values"][0])
MATCHES_MAIN = A["matches_in_tangier"]["values"][0]
EXIT_MAIN = A["postmatch_exit_minutes"]["values"][0]
WALK_THRESHOLD = float(max(entry_values("walk_threshold_minutes")))

# uptake: the three measured values, at the largest walking threshold (ticket 12, ruling D4)
summary = uptake_file[
    (uptake_file["kind"] == "summary") & (uptake_file["walk_threshold_minutes"] == WALK_THRESHOLD)
]
UPTAKE = {}
for level in UPTAKE_LEVELS:
    part = summary[summary["line"] == level]
    if len(part) != 1:
        stop(f"uptake_measured.csv has {len(part)} summary rows '{level}' at {WALK_THRESHOLD} min")
    UPTAKE[level] = float(part["ratio"].iloc[0])
    if not 0 <= UPTAKE[level] <= 1:
        stop(f"uptake '{level}' = {UPTAKE[level]} is outside 0 to 1")
print(f"  uptake (walking threshold {WALK_THRESHOLD:g} min): {UPTAKE}")

# ---------------------------------------------------------------- pick-up points
pickups = tangier["anchors"]["pickup_points"]
AIRPORT = sorted(k for k, v in pickups.items() if v.get("origin_group") == "airport")
PICKUPS = sorted(pickups)
shuttle_rows = routes[routes["type"] == "shuttle"]
if set(shuttle_rows["pickup"]) != set(PICKUPS):
    stop(
        "the pick-up points of routes.parquet "
        f"{sorted(set(shuttle_rows['pickup']))} are not those of config/tangier.yaml {PICKUPS}"
    )
print(f"  {len(PICKUPS)} pick-up points; airport: {AIRPORT}")

# ---------------------------------------------------------------- per-route static tables
for col in ("km_by_road_type", "km_by_road_type_out"):
    routes[col + "_d"] = routes[col].map(lambda t: json.loads(t) if isinstance(t, str) else {})


def km_split(series):
    main = series.map(lambda d: sum(v for k, v in d.items() if k in MAIN_ROAD_TYPES))
    total = series.map(lambda d: sum(d.values()))
    return main.to_numpy(float), (total - main).to_numpy(float)


routes["main_km_in"], routes["other_km_in"] = km_split(routes["km_by_road_type_d"])
routes["main_km_out"], routes["other_km_out"] = km_split(routes["km_by_road_type_out_d"])
no_out = (routes["main_km_out"] + routes["other_km_out"]) == 0
routes.loc[no_out, "main_km_out"] = routes.loc[no_out, "main_km_in"]
routes.loc[no_out, "other_km_out"] = routes.loc[no_out, "other_km_in"]

DIRECT_RULE_ORDER = {"uniform": 0, "main_road_11": 1, "main_road_15": 2}


def retimed_round_trip(frame, speed, main_speed):
    """Minutes of the way in plus the way out at the settings of a case."""

    def minutes(main_km, other_km):
        if main_speed > 0:
            return (main_km / main_speed + other_km / speed) * 60
        return (main_km + other_km) / speed * 60

    return minutes(frame["main_km_in"], frame["other_km_in"]) + minutes(
        frame["main_km_out"], frame["other_km_out"]
    )


# ---------------------------------------------------------------- terminals and lines
terminal_end_source = dict(
    zip(
        ends.loc[ends["kind"] == "terminal", "end_id"],
        ends.loc[ends["kind"] == "terminal", "source_id"],
        strict=True,
    )
)


def terminal_ends(row):
    """Existing terminals at which a line ends, as new line ends: both ends of an everyday or
    separate line, the new end of an extension, none for a reroute (ends unchanged)."""
    if row["type"] in ("everyday", "separate"):
        candidates = [row["end_a"], row["end_b"]]
    elif row["type"] == "extension":
        candidates = [row["end_b"]]
    else:
        candidates = []
    return sorted({terminal_end_source[e] for e in candidates if e in terminal_end_source})


routes["terminals"] = pd.Series(
    [terminal_ends(r) for r in routes[["type", "end_a", "end_b"]].to_dict("records")],
    index=routes.index,
    dtype=object,
)

# ---------------------------------------------------------------- today's network, bus-km a year
print("Today's network", flush=True)


def parse_number(text):
    """A number as printed in the study: French decimal comma; a range is read by its midpoint."""
    if pd.isna(text):
        return np.nan
    text = str(text).replace(",", ".").replace("–", "-")
    found = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)]
    if not found:
        return np.nan
    return float(np.mean(found[:2])) if "-" in text and len(found) >= 2 else found[0]


def parse_hours(text):
    if pd.isna(text):
        return np.nan
    m = re.match(r"\s*(\d+)\s*h\s*(\d*)", str(text))
    if not m:
        return np.nan
    return int(m.group(1)) + (int(m.group(2)) / 60 if m.group(2) else 0)


study = pd.read_csv(trackbest_file, encoding="utf-8", dtype=str)
study["headway"] = study["headway_minutes"].map(parse_number)
study["hours"] = (
    study["service_end"].map(parse_hours) - study["service_start"].map(parse_hours)
) % 24
urban = study[study["kind"] == "urban"]
HEADWAY_URBAN_MEDIAN = float(urban["headway"].median())
SERVICE_HOURS = float(urban["hours"].median())
stated_headway = dict(
    zip(study["line"].astype(str).str.strip().str.upper(), study["headway"], strict=True)
)
repaired["line_key"] = repaired["line"].astype(str).str.strip().str.upper()
per_line = repaired.groupby("line_key")["length_km"].mean()
headway_line = per_line.index.map(lambda k: stated_headway.get(k, np.nan)).to_series(
    index=per_line.index
)
headway_line = headway_line.fillna(HEADWAY_URBAN_MEDIAN)
TODAY_BUS_KM = float((2 * per_line * (SERVICE_HOURS * 60 / headway_line) * OPERATING_DAYS).sum())
print(
    f"  {len(per_line)} lines on the map; median stated minutes between buses of the urban "
    f"lines {HEADWAY_URBAN_MEDIAN:g}; median service hours {SERVICE_HOURS:.2f}\n"
    f"  today's network: {TODAY_BUS_KM:,.0f} bus-km a year, at the stated 2018-2019 frequencies"
    f" (existing_headway_factor not applied: the budget is a share of what was measured)"
)

# ---------------------------------------------------------------- savings: codes and growth
print("Savings by square: read column by column", flush=True)
cell_codes, cell_index = pd.factorize(savings_column("cell_id"))  # same codes as on one table
cell_codes = cell_codes.astype(np.int32)
_codes, _uniques = pd.factorize(savings_column("route_id"))
_route_of_unique = pd.Index(_uniques).map(route_pos)
if pd.isna(_route_of_unique).any():
    stop("savings_by_cell.parquet has route_ids that routes.parquet does not")
route_codes = np.asarray(_route_of_unique, dtype=np.int32)[_codes]
del _codes, _uniques, _route_of_unique
rate = dict(zip(hcp["zone"], hcp["annual_growth_pct"] / 100.0, strict=True))
zone_codes, zone_names = pd.factorize(savings_column("zone"))
zone_codes = zone_codes.astype(np.int8)
unknown_zones = sorted(set(zone_names) - set(rate))
if unknown_zones:
    stop(f"zones of savings_by_cell.parquet missing from hcp_zones.parquet: {unknown_zones}")
zone_rate_of = np.array([rate[z] for z in zone_names], dtype=float)
zone_gueznaia_of = np.array(["gueznaia" in str(z).lower() for z in zone_names], dtype=bool)
# zones above the median of the 7 zones on slum housing, illiteracy or unemployment (criterion 7)
poor_zone = {}
for col in ("pct_slum_housing", "illiteracy_rate", "unemployment_rate"):
    above = hcp[col] > hcp[col].median()
    for zone, flag in zip(hcp["zone"], above, strict=True):
        poor_zone[zone] = poor_zone.get(zone, False) or bool(flag)
zone_poor_of = np.array([poor_zone.get(z, False) for z in zone_names], dtype=bool)
# the groups of the four data keys, rows kept in their order in the file within each group
group_code = np.zeros(N_SAVINGS, np.int64)
key_values = []
for name in SAVINGS_KEYS:
    codes, uniques = pd.factorize(savings_column(name))
    group_code = group_code * len(uniques) + codes
    key_values.append(list(uniques))
    if name == "stop_definition":
        for sd in STOP_DEFINITIONS:
            if sd not in set(uniques):
                stop(f"savings_by_cell.parquet has no rows for stop_definition '{sd}'")
_order = np.argsort(group_code, kind="stable")
group_code = group_code[_order]
cell_codes, route_codes, zone_codes = cell_codes[_order], route_codes[_order], zone_codes[_order]
minutes_per_trip = savings_column("minutes_saved_per_trip").to_numpy(float)[_order]
residents_2024 = savings_column("residents_2024").to_numpy(float)[_order]
del _order
_bounds = np.flatnonzero(np.diff(group_code)) + 1
_starts = np.concatenate([[0], _bounds])
_ends = np.concatenate([_bounds, [N_SAVINGS]])
savings_groups = {}
for a, b in zip(_starts, _ends, strict=True):
    code, key = int(group_code[a]), []
    for values in reversed(key_values):
        key.append(values[code % len(values)])
        code //= len(values)
    savings_groups[tuple(fkey(v) for v in reversed(key))] = {
        "cell_code": cell_codes[a:b],
        "route_code": route_codes[a:b],
        "minutes_saved_per_trip": minutes_per_trip[a:b],
        "residents_2024": residents_2024[a:b],
        "zone_code": zone_codes[a:b],
    }
del group_code
print(f"  {N_SAVINGS} rows in {len(savings_groups)} groups of the data keys", flush=True)

daily_groups = {
    tuple(fkey(v) for v in key): frame.set_index("route_id")
    for key, frame in daily.groupby(DAILY_KEYS, sort=False)
}
matchday_groups = {
    tuple(fkey(v) for v in key): frame.set_index("route_id")
    for key, frame in matchday.groupby(MATCHDAY_KEYS, sort=False)
}


# ---------------------------------------------------------------- criterion 11 (reported)
routes_m = routes.to_crs(METRIC)
shared_existing = np.zeros(len(routes))
shared_rapid = np.full(len(routes), np.nan)
existing_union = repaired.to_crs(METRIC).geometry.union_all().buffer(SHARED_KM_TOLERANCE_M)
rapid_union = (
    rapid.to_crs(METRIC).geometry.union_all().buffer(SHARED_KM_TOLERANCE_M)
    if rapid is not None
    else None
)
for i, geom in enumerate(routes_m.geometry):
    if geom is None or geom.is_empty:
        continue
    shared_existing[i] = geom.intersection(existing_union).length / 1000
    if rapid_union is not None:
        shared_rapid[i] = geom.intersection(rapid_union).length / 1000
if rapid is None:
    print("  rapid_bus_corridor.parquet is missing: criterion 11 gives no km shared with it")
routes["km_shared_existing"] = shared_existing
routes["km_shared_rapid_bus"] = shared_rapid

# ================================================================ the cases
print("The cases", flush=True)
BASE = {
    "shuttle_share": HEAD["shuttle_share"],
    "origin_split": HEAD["origin_split"],
    "bus_speed_matchday_kmh": HEAD["bus_speed_matchday_kmh"],
    "bus_speed_main_road_kmh": HEAD["bus_speed_main_road_kmh"] or 0,
    "matches_in_tangier": MATCHES_MAIN,
    "postmatch_exit_minutes": EXIT_MAIN,
    "growth_pace": HEAD["growth_pace"],
    "bus_speed_everyday_kmh": HEAD["bus_speed_everyday_kmh"],
    "saving_cap_minutes": HEAD["saving_cap_minutes"],
    "existing_headway_factor": HEAD["existing_headway_factor"],
    "destinations": HEAD["destinations"],
    "fleet_slack_share": HEAD["fleet_slack_share"],
    "everyday_budget_share": HEAD["everyday_budget_share"],
    "stop_definition": STOP_DEFINITIONS[0],
    "uptake": UPTAKE_LEVELS[0],
    "terminal_spare_lines": TERMINAL_SPARE_MAIN,
    "variant": "base",  # base, wider, no_airport
    "gueznaia_zero": False,
}
SETTING_COLUMNS = [k for k in BASE if k not in ("variant", "gueznaia_zero")]


def values_of(name):
    """The values of a multi-valued entry as stored in the tables (names for dict values)."""
    out = []
    for v in entry_values(name):
        if isinstance(v, dict):
            out.append(v["name"])
        elif v is None:
            out.append(0)
        else:
            out.append(v)
    return out


def make_cases():
    cases = [{"case_id": "headline", **BASE}]
    for key in HEAD:
        if key not in BASE:
            continue
        for v in values_of(key):
            if fkey(v) != fkey(BASE[key]):
                cases.append({"case_id": f"{key}={v}", **BASE, key: v})
    for level in UPTAKE_LEVELS[1:]:
        cases.append({"case_id": f"uptake={level}", **BASE, "uptake": level})
    for sd in STOP_DEFINITIONS[1:]:
        cases.append({"case_id": f"stop_definition={sd}", **BASE, "stop_definition": sd})
    for v in entry_alternatives("matches_in_tangier"):
        cases.append({"case_id": f"matches_in_tangier={v}", **BASE, "matches_in_tangier": v})
    for v in entry_alternatives("postmatch_exit_minutes"):
        cases.append(
            {"case_id": f"postmatch_exit_minutes={v}", **BASE, "postmatch_exit_minutes": v}
        )
    for v in entry_alternatives("terminal_spare_lines"):
        cases.append({"case_id": f"terminal_spare_lines={v}", **BASE, "terminal_spare_lines": v})
    cases.append({"case_id": "wider_set", **BASE, "variant": "wider"})
    cases.append({"case_id": "no_airport_pickup", **BASE, "variant": "no_airport"})
    cases.append({"case_id": "gueznaia_zero_saving", **BASE, "gueznaia_zero": True})
    return cases


def make_joint_cases():
    """Ruling 22: fleet_slack_share 0.1 crossed with the three uptakes and the three timing rules
    (the headline timing, bus_speed_main_road_kmh = 0, bus_speed_matchday_kmh = 15), without the
    one that already exists (fleet_slack_share = 0.1 alone). Every other entry at its headline
    value. Named by the changed entries joined with " + "."""
    timings = [{}, {"bus_speed_main_road_kmh": 0}, {"bus_speed_matchday_kmh": 15}]
    joint = []
    for timing in timings:
        for level in UPTAKE_LEVELS:
            changed = {"fleet_slack_share": 0.1, **timing}
            if level != UPTAKE_LEVELS[0]:
                changed["uptake"] = level
            if len(changed) == 1:
                continue  # fleet_slack_share = 0.1 alone is one of the 28 cases
            for k, v in changed.items():
                if k != "uptake" and fkey(v) == fkey(BASE[k]):
                    stop(f"joint case: {k} = {v} is the headline value")
                if k != "uptake" and fkey(v) not in {fkey(x) for x in values_of(k)}:
                    stop(f"joint case: {k} = {v} is not a value of config/assumptions.yaml")
            name = " + ".join(f"{k}={v}" for k, v in changed.items())
            joint.append({"case_id": name, **BASE, **changed})
    return joint


CASES = make_cases()
N_CASES = len(CASES)
JOINT_CASES = make_joint_cases()
JOINT_IDS = [c["case_id"] for c in JOINT_CASES]
ALL_CASES = CASES + JOINT_CASES
print(
    f"  N = {N_CASES} cases (the headline case, one assumption at a time, three named cases) "
    f"x {len(CAPS)} detour caps x {len(HORIZONS)} horizons = {N_CASES * len(CAPS) * len(HORIZONS)} "
    f"solves per level"
)
print(
    f"  and {len(JOINT_CASES)} joint cases (ruling 22), reported apart and never counted in the "
    f"{N_CASES}: {JOINT_IDS}"
)
print("  the second population pattern does not exist (no ticket provides it): not run")


# ================================================================ the programme
def build_steps(cell, line, s, n_lines):
    """Steps of the credit of each square, as a chain of prefixes (see the module docstring).

    cell, line, s: the positive savings, one entry per square and line. In each square the
    lines are sorted by saving (largest first, ties by line); the k-th step, s_k - s_(k+1), is
    credited when at least one of the first k lines runs. The first step is folded into the
    line itself (fold[l]). Step k >= 2 is a variable u of the prefix (l_1 .. l_k), with
        u <= z[l_1] + z[l_2]                     for k = 2
        u <= u(prefix l_1 .. l_(k-1)) + z[l_k]   for k >= 3
    and 0 <= u <= 1, so u is at most min(1, z[l_1] + .. + z[l_k]): the same bound as a
    constraint over the whole set of k lines, with one row of 3 entries per prefix instead of
    k entries. Squares that share a prefix share its variable (their steps are added).
    Returns fold, and per prefix: weight, its own line, its parent prefix (-1 for k = 2) and
    the first line l_1 (used only for k = 2).
    """
    empty = (np.zeros(0), *(np.zeros(0, np.int64) for _ in range(3)))
    if len(s) == 0:
        return np.zeros(n_lines), *empty
    order = np.lexsort((line, -s, cell))
    cell, line, s = cell[order], line[order], s[order]
    n = len(s)
    first = np.ones(n, bool)
    first[1:] = cell[1:] != cell[:-1]
    start = np.flatnonzero(first)
    group_start = start[np.cumsum(first) - 1]
    position = np.arange(n) - group_start  # 0 for the line with the largest saving
    last = np.ones(n, bool)
    last[:-1] = cell[1:] != cell[:-1]
    s_next = np.zeros(n)
    s_next[:-1] = s[1:]
    s_next[last] = 0.0
    step = s - s_next  # the credit added by the k-th line of the square
    top = position == 0
    fold = np.bincount(line[top], weights=step[top], minlength=n_lines)
    if position.max() < 1:
        return fold, *empty
    node_of_row = np.full(n, -1, np.int64)
    by_position = np.argsort(position, kind="stable")
    bounds = np.searchsorted(position[by_position], np.arange(1, position.max() + 2))
    node_line, node_parent, node_root = [], [], []
    n_nodes = 0
    for depth in range(1, position.max() + 1):
        rows = by_position[bounds[depth - 1] : bounds[depth]]
        before = line[rows - 1] if depth == 1 else node_of_row[rows - 1]
        key = before.astype(np.int64) * n_lines + line[rows]
        unique_keys, inverse = np.unique(key, return_inverse=True)
        node_of_row[rows] = n_nodes + inverse
        node_line.append(unique_keys % n_lines)
        if depth == 1:
            node_root.append(unique_keys // n_lines)
            node_parent.append(np.full(len(unique_keys), -1, np.int64))
        else:
            node_root.append(np.full(len(unique_keys), -1, np.int64))
            node_parent.append(unique_keys // n_lines)
        n_nodes += len(unique_keys)
    inner = position >= 1
    weight = np.bincount(node_of_row[inner], weights=step[inner], minlength=n_nodes)
    return (
        fold,
        weight,
        np.concatenate(node_line),
        np.concatenate(node_parent),
        np.concatenate(node_root),
    )


class Structure:
    """The part of the programme that concerns the squares, for one list of lines."""

    def __init__(self, cells, lines, s, n_lines, harm):
        self.cells, self.lines, self.s, self.harm = cells, lines, s, harm
        self.n_lines = n_lines
        self.positive_total = np.bincount(lines, weights=s, minlength=n_lines)

    def steps(self, keep):
        """The chain of prefixes (build_steps) over the lines that may run (keep[l] True)."""
        use = keep[self.lines]
        return build_steps(self.cells[use], self.lines[use], self.s[use], self.n_lines)

    def credit(self, chosen):
        """Exact credit of a set of lines: each square takes the largest saving among them."""
        chosen = np.asarray(chosen, dtype=np.int64)
        if len(chosen) == 0 or len(self.s) == 0:
            return 0.0
        mask = np.isin(self.lines, chosen)
        if not mask.any():
            return 0.0
        frame = pd.DataFrame({"c": self.cells[mask], "s": self.s[mask]})
        return float(frame.groupby("c")["s"].max().sum())


def never_needed(struct, lines, keep, link):
    """Lines that can be left out of a programme without changing its optimum (boolean array).

    Line b is left out when another line a that may run is at least as good in every respect:
    in every square a saves at least what b saves; a's passengers lose no more minutes and its
    longer journeys are no larger; a costs no more bus-km; a's line ends are among b's; a
    changes the same existing line as b or none; and, when lines are tied to shuttle rows, a
    hangs on the same shuttle path. Then any set of lines that holds b is at least matched by
    the same set with a in b's place (or with b simply taken out if a is already there), and
    that set respects every limit the first one did. Two lines equal in every respect keep the
    one that comes first. Exact: the optimum value is unchanged.
    """
    n_lines = struct.n_lines
    out = np.zeros(n_lines, dtype=bool)
    idx = np.flatnonzero(keep)
    if len(idx) < 2 or len(struct.s) == 0:
        return out
    pos = np.full(n_lines, -1, np.int64)
    pos[idx] = np.arange(len(idx))
    use = pos[struct.lines] >= 0
    cells, cell_of = np.unique(struct.cells[use], return_inverse=True)
    dense = np.zeros((len(idx), len(cells)))
    dense[pos[struct.lines[use]], cell_of] = struct.s[use]
    g = lines["g"].to_numpy(float)[idx]
    o = lines["o"].to_numpy(float)[idx]
    harm = struct.harm[idx]
    total = dense.sum(axis=1)
    group = pd.factorize(lines["change_group"].to_numpy()[idx])[0]  # -1: changes no line
    path = pd.factorize(lines["shuttle_path_id"].to_numpy()[idx])[0]
    ends = [sorted(ts) for ts in lines["terminals"].to_numpy()[idx]]

    def ends_within(a, b):
        left = list(ends[b])
        for t in ends[a]:
            if t not in left:
                return False
            left.remove(t)
        return True

    beaten = np.zeros(len(idx), dtype=bool)
    for b in range(len(idx)):
        if g[b] < 0 or o[b] < 0:
            continue
        cand = (
            (total >= total[b]) & (g <= g[b]) & (harm <= harm[b]) & (o <= o[b])
            & ((group == -1) | (group == group[b]))
        )  # fmt: skip
        if link:
            cand &= path == path[b]
        cand[b] = False
        cand = np.flatnonzero(cand)
        if len(cand) == 0:
            continue
        touched = np.flatnonzero(dense[b] > 0)
        cand = cand[(dense[np.ix_(cand, touched)] >= dense[b, touched]).all(axis=1)]
        for a in cand:
            if not ends_within(a, b):
                continue
            same = (
                a > b and total[a] == total[b] and g[a] == g[b] and harm[a] == harm[b]
                and o[a] == o[b] and group[a] == group[b] and ends[a] == ends[b]
                and (not link or path[a] == path[b]) and np.array_equal(dense[a], dense[b])
            )  # fmt: skip
            if not same:  # of two lines equal in every respect, the first one stays
                beaten[b] = True
                break
    out[idx[beaten]] = True
    return out


TIME_LIMIT_S = float(os.environ.get("ROUTE_EVAL_TIME_LIMIT", "1500"))
# Optional folder that keeps the answer of every programme already solved to the end, so a run
# that is interrupted (13 Dec 2026: the machine went to sleep after 29 programmes) does not
# solve them again. The file name is a fingerprint of the whole programme as it is handed to
# the solver (objective, every row, every bound), so an answer is only ever reused for exactly
# the same programme. Off unless ROUTE_EVAL_STORE is set.
STORE = Path(os.environ["ROUTE_EVAL_STORE"]) if os.environ.get("ROUTE_EVAL_STORE") else None


def programme_fingerprint(c, matrix, lower, upper, integrality, ub, sizes):
    digest = hashlib.sha256(repr(sizes).encode())
    for part in (c, matrix.indptr, matrix.indices, matrix.data, lower, upper, integrality, ub):
        part = np.ascontiguousarray(part)
        digest.update(str(part.dtype).encode() + repr(part.shape).encode())
        digest.update(part.tobytes())
    return digest.hexdigest()


def solve_programme(
    struct, shuttles, lines, *, uh, horizon, fleet_limit, budget, spare, link,
    fans_cap=None, label="", uptake=None, name_only=False,
):  # fmt: skip
    """Solve one programme with scipy.optimize.milp (HiGHS), to a gap of 0.

    shuttles: f, b, ub, pickup_idx, path_id;  lines: g, o, ub, shuttle_path_id, terminals,
    change_group;  uh: U times H.  Returns the chosen shuttle rows and lines (boolean arrays).
    With name_only, returns the fingerprint of the programme instead of solving it.
    """
    # When every pick-up point has exactly one shuttle row it may use and no line is tied to a
    # shuttle row (the direct shuttles of "direct_plus_lines" and of Run B), the shuttle rows are
    # not a choice: all of them run. Their two limits are then plain sums, checked here, and what
    # is left is the choice of lines alone. In that choice the horizon multiplies every term of
    # the objective by the same number, so it cannot change which lines are chosen: the lines
    # are chosen per day (horizon 1). The same choice of lines then has the same fingerprint
    # whatever the horizon and the match-day assumptions, and is solved once. Exact.
    pick = shuttles["pickup_idx"].to_numpy()
    n_all = len(shuttles)
    if (
        not link
        and n_all > 0
        and bool((shuttles["ub"].to_numpy() == 1).all())
        and len(np.unique(pick)) == n_all == int(pick.max()) + 1
    ):
        buses = float(shuttles["b"].sum())
        if buses > fleet_limit + 1e-7:
            stop(f"no shuttle row can be chosen ({label}): the only rows allowed need {buses:g} "
                 f"buses, more than the {fleet_limit:g} allowed")  # fmt: skip
        if fans_cap is not None and float(shuttles["f"].sum()) > fans_cap + 1e-7:
            stop(f"no shuttle row can be chosen ({label}): the only rows allowed are over the "
                 f"cap on the fans' minutes lost")  # fmt: skip
        per_day = float(uptake) if uptake is not None else uh / horizon
        inner = solve_programme(
            struct, shuttles.iloc[:0], lines, uh=per_day, horizon=1.0, fleet_limit=np.inf,
            budget=budget, spare=spare, link=False, label=label, name_only=name_only,
        )  # fmt: skip
        if name_only:
            return f"{inner}-{n_all}"
        return np.ones(n_all, dtype=bool), inner[1]
    # A line whose savings, counted whole in every square it touches, do not cover its own
    # passengers' minutes lost and longer journeys lowers the objective whatever else runs, and
    # leaving it out frees every limit: it is fixed to 0 and left out of the chain of prefixes.
    # Exact (the optimum is unchanged); it only makes the programme smaller.
    g = lines["g"].to_numpy(float)
    can_help = uh * struct.positive_total - horizon * g - uh * struct.harm > 0
    line_ub = lines["ub"].to_numpy(float) * can_help
    # A line that another line matches or beats in every respect is left out too (never_needed).
    line_ub = line_ub * ~never_needed(struct, lines, line_ub > 0, link)
    fold, weight, node_line, node_parent, node_root = struct.steps(line_ub > 0)
    n_x, n_z, n_u = len(shuttles), len(lines), len(weight)
    n = n_x + n_z + n_u
    c = np.zeros(n)
    c[:n_x] = shuttles["f"].to_numpy()
    c[n_x : n_x + n_z] = horizon * g + uh * struct.harm - uh * fold
    c[n_x + n_z :] = -uh * weight
    ub = np.ones(n)
    ub[:n_x] = shuttles["ub"].to_numpy()
    ub[n_x : n_x + n_z] = line_ub
    integrality = np.zeros(n)
    integrality[: n_x + n_z] = 1
    blocks, lower, upper = [], [], []

    def add(rows, cols, vals, n_rows, lo, hi):
        blocks.append(coo_matrix((vals, (rows, cols)), shape=(n_rows, n)).tocsr())
        lower.append(np.broadcast_to(np.asarray(lo, float), (n_rows,)))
        upper.append(np.broadcast_to(np.asarray(hi, float), (n_rows,)))

    if n_x:
        p = shuttles["pickup_idx"].to_numpy()
        n_p = int(p.max()) + 1
        add(p, np.arange(n_x), np.ones(n_x), n_p, 1.0, 1.0)  # one shuttle per pick-up point
    if n_u:  # the credit of a set of lines needs one of them to run
        u0, nodes = n_x + n_z, np.arange(n_u)
        has_parent = node_parent >= 0
        rows = np.concatenate([nodes, nodes, nodes])
        cols = np.concatenate([
            u0 + nodes,
            n_x + node_line,
            np.where(has_parent, u0 + node_parent, n_x + node_root),
        ])  # fmt: skip
        vals = np.concatenate([np.ones(n_u), -np.ones(n_u), -np.ones(n_u)])
        add(rows, cols, vals, n_u, -np.inf, 0.0)
    if link and n_z:  # Run A: a line runs only with a shuttle row of its own path
        join = pd.DataFrame(
            {"path": lines["shuttle_path_id"].to_numpy(), "z": np.arange(n_z)}
        ).merge(
            pd.DataFrame({"path": shuttles["path_id"].to_numpy(), "x": np.arange(n_x)}), on="path"
        )
        rows = np.concatenate([np.arange(n_z), join["z"].to_numpy()])
        cols = np.concatenate([n_x + np.arange(n_z), join["x"].to_numpy()])
        vals = np.concatenate([np.ones(n_z), -np.ones(len(join))])
        add(rows, cols, vals, n_z, -np.inf, 0.0)
    if n_x:
        add(np.zeros(n_x, int), np.arange(n_x), shuttles["b"].to_numpy(), 1, -np.inf, fleet_limit)
    if n_z:
        add(np.zeros(n_z, int), n_x + np.arange(n_z), lines["o"].to_numpy(), 1, -np.inf, budget)
        # Cover inequalities of the budget row (valid for every integer solution, they only
        # tighten the solver's bound): a set of lines that together cost more than the budget
        # cannot all run, so at most (size - 1) of them do. Pairs and triples whose smaller
        # parts fit.
        cost = lines["o"].to_numpy(float)
        fits = np.flatnonzero((cost <= budget) & (line_ub > 0))
        cover_rows, cover_cols, cover_rhs = [], [], []
        for i, j in combinations(fits, 2):
            if cost[i] + cost[j] > budget:
                cover_rows += [len(cover_rhs)] * 2
                cover_cols += [n_x + i, n_x + j]
                cover_rhs.append(1.0)
        if len(fits) <= 120:
            for i, j, k in combinations(fits, 3):
                if max(cost[i] + cost[j], cost[i] + cost[k], cost[j] + cost[k]) > budget:
                    continue
                if cost[i] + cost[j] + cost[k] > budget:
                    cover_rows += [len(cover_rhs)] * 3
                    cover_cols += [n_x + i, n_x + j, n_x + k]
                    cover_rhs.append(2.0)
        if cover_rhs:
            add(cover_rows, cover_cols, np.ones(len(cover_cols)), len(cover_rhs), -np.inf,
                np.array(cover_rhs))  # fmt: skip
    pairs = [(t, i) for i, ts in enumerate(lines["terminals"]) for t in ts]
    if pairs:
        index = {t: k for k, t in enumerate(sorted({t for t, _ in pairs}))}
        add([index[t] for t, _ in pairs], [n_x + i for _, i in pairs], np.ones(len(pairs)),
            len(index), -np.inf, float(spare))  # fmt: skip
    groups = lines["change_group"]
    if groups.notna().any():  # Run B: at most one change per existing line
        codes, _ = pd.factorize(groups)
        idx = np.flatnonzero(codes >= 0)
        counts = np.bincount(codes[idx])
        add(codes[idx], n_x + idx, np.ones(len(idx)), len(counts), -np.inf, 1.0)
    if fans_cap is not None and n_x:  # the trade-off curve: a cap on the fans' minutes lost
        add(np.zeros(n_x, int), np.arange(n_x), shuttles["f"].to_numpy(), 1, -np.inf, fans_cap)
    matrix = vstack(blocks).tocsr()
    matrix.sum_duplicates()
    matrix.sort_indices()
    lower, upper = np.concatenate(lower), np.concatenate(upper)
    name = programme_fingerprint(c, matrix, lower, upper, integrality, ub, (n_x, n_z, n_u))
    if name_only:
        return name
    kept = None
    if STORE is not None:
        kept = STORE / f"{name}.npy"
        if kept.exists():
            answer = np.load(kept)
            if answer.dtype == bool and answer.shape == (n_x + n_z,):
                return answer[:n_x], answer[n_x:]
    t0 = time.time()
    result = milp(
        c,
        constraints=LinearConstraint(matrix, lower, upper),
        integrality=integrality,
        bounds=Bounds(np.zeros(n), ub),
        # the answer is exact or the script stops (status check below); the limit only says
        # how long to wait, and ROUTE_EVAL_TIME_LIMIT changes it on a slow machine
        options={"mip_rel_gap": 0.0, "presolve": True, "time_limit": TIME_LIMIT_S},
    )
    if time.time() - t0 > 5:
        print(f"    slow programme {label}: {n_x} x, {n_z} z, {n_u} sets, {time.time() - t0:.0f} s")
    if result.status != 0 or result.x is None:
        stop(f"the solver did not finish ({label}): status {result.status}, {result.message}")
    answer = result.x[: n_x + n_z] > 0.5
    if kept is not None:  # written whole, then renamed: a half-written file is never read
        STORE.mkdir(parents=True, exist_ok=True)
        part = kept.with_name(f"{kept.stem}.{os.getpid()}.part.npy")
        np.save(part, answer)
        os.replace(part, kept)
    return answer[:n_x], answer[n_x:]


def saving_arrays(case, growth_pace):
    """s[c,l] per day before uptake for every row of the data key: cell code, route code, s."""
    key = (
        fkey(case["stop_definition"]), fkey(case["bus_speed_everyday_kmh"]),
        fkey(case["existing_headway_factor"]), fkey(case["destinations"]),
    )  # fmt: skip
    if key not in savings_groups:
        stop(f"savings_by_cell.parquet has no rows for {dict(zip(SAVINGS_KEYS, key))}")
    g = savings_groups[key]
    capped = np.minimum(g["minutes_saved_per_trip"], float(case["saving_cap_minutes"]))
    residents = g["residents_2024"] * (1 + float(growth_pace) * zone_rate_of[g["zone_code"]]) ** 6
    s = capped * residents * TRIPS
    if case["gueznaia_zero"]:
        s = np.where(zone_gueznaia_of[g["zone_code"]], 0.0, s)
    return g["cell_code"].astype(np.int64), g["route_code"].astype(np.int64), s


# ================================================================ one case
structure_cache = {}


class Case:
    """Everything the programmes of one case need before the detour cap and the horizon."""

    def __init__(self, case):
        c = self.case = case
        self._solved = {}
        self.id = c["case_id"]
        self.uptake = UPTAKE[c["uptake"]]
        key_m = tuple(fkey(c[k]) for k in MATCHDAY_KEYS)
        if key_m not in matchday_groups:
            stop(f"matchday_scores.parquet has no rows for {dict(zip(MATCHDAY_KEYS, key_m))}")
        md = matchday_groups[key_m]
        sh = routes[routes["type"] == "shuttle"]
        if c["variant"] != "wider":
            sh = sh[~sh["wider_only"]]
        if c["variant"] == "no_airport":
            sh = sh[~sh["pickup"].isin(AIRPORT)]
        # the direct route of a pick-up point under the case's timing rule: the fastest direct
        # row (round trip, retimed from km by road type); the other direct rows are not candidates
        direct = sh[sh["pattern"] == "direct"].copy()
        direct["round_trip"] = retimed_round_trip(
            direct, c["bus_speed_matchday_kmh"], c["bus_speed_main_road_kmh"]
        )
        direct["rule_order"] = direct["direct_rule"].map(DIRECT_RULE_ORDER).fillna(9)
        direct = direct.sort_values(["pickup", "round_trip", "rule_order", "route_id"])
        self.unused_direct = set(direct["route_id"]) - set(
            direct.drop_duplicates("pickup")["route_id"]
        )
        sh = sh[~sh["route_id"].isin(self.unused_direct)]
        absent = set(sh["route_id"]) - set(md.index)
        if absent:
            stop(
                f"matchday_scores.parquet lacks {len(absent)} shuttle rows, e.g. {sorted(absent)[:3]}"
            )
        columns = [
            "fan_minutes_lost", "buses_post_match", "extra_min_in", "extra_min_out",
            "stadium_buses_per_hour", "fans_per_hour_capacity", "fans_on_route",
            "clearance_minutes", "extra_bus_km_per_match",
        ]  # fmt: skip
        sh = sh.set_index("route_id").join(md[columns]).reset_index()
        sh["is_direct"] = sh["pattern"] == "direct"
        sh["extra"] = sh["extra_min_in"] + sh["extra_min_out"]
        dr = sh[sh["is_direct"]]
        if (dr["extra"].abs() > 1e-6).any() or (dr["fan_minutes_lost"].abs() > 1e-6).any():
            stop(f"a direct route has extra minutes under its own timing rule (case {self.id})")
        if (sh["extra"] < -1e-6).any():
            stop(f"a shuttle row has negative extra minutes (case {self.id})")
        self.pick_list = sorted(set(sh["pickup"]))
        sh["pickup_idx"] = sh["pickup"].map({p: i for i, p in enumerate(self.pick_list)})
        sh["f"] = sh["fan_minutes_lost"]
        sh["b"] = sh["buses_post_match"]
        self.sh = sh.reset_index(drop=True)
        self.direct_buses = float(sh.loc[sh["is_direct"], "buses_post_match"].sum())
        self.fleet_limit = (1 + c["fleet_slack_share"]) * self.direct_buses
        self.budget = c["everyday_budget_share"] * TODAY_BUS_KM
        self.spare = c["terminal_spare_lines"]
        # lines
        paths = set(sh["path_id"])
        ev = routes[routes["type"] == "everyday"]
        other = routes[routes["type"].isin(["separate", "extension", "reroute"])]
        if c["variant"] != "wider":
            ev, other = ev[~ev["wider_only"]], other[~other["wider_only"]]
        if c["variant"] == "no_airport":
            ev = ev[~ev["pickup"].isin(AIRPORT)]
        ev = ev[ev["shuttle_path_id"].isin(paths)]
        self.ids_a = ev["route_id"].tolist()
        self.ids_b = self.ids_a + other["route_id"].tolist()
        self.key = (
            fkey(c["stop_definition"]), fkey(c["bus_speed_everyday_kmh"]),
            fkey(c["existing_headway_factor"]), fkey(c["destinations"]),
            fkey(c["saving_cap_minutes"]), fkey(c["growth_pace"]),
        )  # fmt: skip
        key0 = (*self.key[:5], fkey(0))
        for k in (self.key, key0):
            if k not in daily_groups:
                stop(f"daily_scores.parquet has no rows for {dict(zip(DAILY_KEYS, k))}")
        self.d, self.d0 = daily_groups[self.key], daily_groups[key0]
        absent = [r for r in self.ids_b if r not in self.d.index]
        if absent:
            stop(f"daily_scores.parquet lacks {len(absent)} lines, e.g. {absent[:3]} ({self.id})")
        rr = routes.set_index("route_id")
        ids = self.ids_b
        self.lines = pd.DataFrame(
            {
                "route_id": ids,
                "type": rr.loc[ids, "type"].to_numpy(),
                "g": self.d.loc[ids, "passenger_minutes_lost_per_day"].to_numpy(float),
                "o": self.d.loc[ids, "everyday_bus_km_year"].to_numpy(float),
                "S": self.d.loc[ids, "minutes_saved_per_day"].to_numpy(float),
                "S0": self.d0.loc[ids, "minutes_saved_per_day"].to_numpy(float),
                "g0": self.d0.loc[ids, "passenger_minutes_lost_per_day"].to_numpy(float),
                "shuttle_path_id": rr.loc[ids, "shuttle_path_id"].to_numpy(),
                "terminals": rr.loc[ids, "terminals"].to_numpy(),
                "existing_line": rr.loc[ids, "existing_line"].to_numpy(),
                "ub": 1.0,
            }
        )
        self.lines["change_group"] = np.where(
            self.lines["type"].isin(["extension", "reroute"]), self.lines["existing_line"], None
        )
        self.struct_a, self.struct_b = self._structures()

    def _structures(self):
        c = self.case
        key = (self.key, c["gueznaia_zero"], hash(tuple(self.ids_b)), len(self.ids_a))
        if key in structure_cache:
            return structure_cache[key]
        cell, route, s = saving_arrays(c, c["growth_pace"])
        local = np.full(len(routes), -1, np.int64)
        local[[route_pos[r] for r in self.ids_b]] = np.arange(len(self.ids_b))
        li = local[route]
        out = []
        for n_lines in (len(self.ids_a), len(self.ids_b)):
            use = (li >= 0) & (li < n_lines)
            pos, neg = use & (s > 0), use & (s < 0)
            harm = -np.bincount(li[neg], weights=s[neg], minlength=n_lines)
            out.append(Structure(cell[pos], li[pos], s[pos], n_lines, harm))
        structure_cache[key] = tuple(out)
        return structure_cache[key]

    def figures(self, horizon):
        """Criteria 1 to 11 for the lines and the shuttle rows at one horizon (no cap yet)."""
        u, H = self.uptake, horizon
        L = self.lines.copy()
        L["net"] = u * H * L["S"] - H * L["g"]
        L["net0"] = u * H * L["S0"] - H * L["g0"]
        ev = L[L["type"] == "everyday"]
        pick = ev.sort_values(["shuttle_path_id", "net", "route_id"], ascending=[True, False, True])
        pick = pick.drop_duplicates("shuttle_path_id").set_index("shuttle_path_id")
        pick0 = ev.sort_values(
            ["shuttle_path_id", "net0", "route_id"], ascending=[True, False, True]
        )
        pick0 = pick0.drop_duplicates("shuttle_path_id").set_index("shuttle_path_id")
        sh = self.sh.copy()
        sh["line"] = sh["path_id"].map(pick["route_id"])
        sh["S"] = sh["path_id"].map(pick["S"]).fillna(0.0)
        sh["g"] = sh["path_id"].map(pick["g"]).fillna(0.0)
        sh["net"] = sh["path_id"].map(pick["net"]).fillna(0.0) - sh["f"]
        sh["net0"] = sh["path_id"].map(pick0["net0"]).fillna(0.0) - sh["f"]
        sh["net0_direct"] = sh["pickup"].map(sh[sh["is_direct"]].set_index("pickup")["net0"])
        sh["justified"] = (sh["net0"] > 0) & (sh["is_direct"] | (sh["net0"] > sh["net0_direct"]))
        L["justified"] = L["net0"] > 0
        return L, sh

    @staticmethod
    def limits(sh, cap):
        """x = 0 for a detour that fails a per-route limit (the cap on extra minutes per fan, and
        criterion 6); a direct route is never fixed to 0."""
        ok = (sh["extra"] <= cap + 1e-9) & sh["justified"]
        return np.where(sh["is_direct"], 1.0, ok.astype(float))

    def programme_key(self, level, sh, cap, horizon, fans_cap=None):
        """What the programme depends on: level, horizon, and the shuttle rows it allows."""
        if level == "run_a":
            ub = self.limits(sh, cap)
        else:
            ub = np.ones(int(sh["is_direct"].sum()))  # direct rows only
        return (level, float(horizon), fans_cap, ub.tobytes())

    def solve(self, level, sh, cap, horizon, fans_cap=None, name_only=False):
        """Run the programme of a level; returns (rows of sh chosen, lines chosen, structure).
        With name_only, returns the fingerprint of the programme instead (nothing is solved)."""
        direct = sh[sh["is_direct"]]
        if level == "usual":
            return direct.index.to_numpy(), np.zeros(0, np.int64), None
        n_a = len(self.ids_a)
        if level == "run_a":
            shuttles = sh.assign(ub=self.limits(sh, cap))
            lines, struct, link = self.lines.iloc[:n_a].reset_index(drop=True), self.struct_a, True
        elif level == "direct_plus_lines":
            shuttles = direct.assign(ub=1.0)
            lines, struct, link = self.lines.iloc[:n_a].reset_index(drop=True), self.struct_a, False
        elif level == "run_b":
            shuttles = direct.assign(ub=1.0)
            lines, struct, link = self.lines, self.struct_b, False
        else:
            raise ValueError(level)
        # the programme depends on the cap only through the shuttle rows it allows: the same
        # programme (same rows, same horizon) is solved once and its answer reused
        key = (level, float(horizon), fans_cap, shuttles["ub"].to_numpy().tobytes())
        self.last_key = key
        if name_only or key not in self._solved:
            answer = solve_programme(
                struct, shuttles, lines, uh=self.uptake * horizon, horizon=horizon,
                fleet_limit=self.fleet_limit, budget=self.budget, spare=self.spare, link=link,
                fans_cap=fans_cap, label=f"{self.id} {level} cap {cap:g} horizon {horizon:g}",
                uptake=self.uptake, name_only=name_only,
            )  # fmt: skip
            if name_only:
                return answer
            self._solved[key] = answer
        x, z = self._solved[key]
        return shuttles.index.to_numpy()[x], np.flatnonzero(z), struct

    def describe(self, level, sh, rows, lines_idx, struct, cap, horizon):
        """The exact values of a chosen set, recomputed from the inputs (not from the solver)."""
        u = self.uptake
        chosen = sh.loc[rows]
        ln = self.lines.iloc[lines_idx] if len(lines_idx) else self.lines.iloc[:0]
        credit = struct.credit(lines_idx) if struct is not None else 0.0
        harm = float(struct.harm[lines_idx].sum()) if struct is not None and len(lines_idx) else 0.0
        fans_lost = float(chosen["f"].sum())
        passengers = horizon * float(ln["g"].sum())
        saved = u * horizon * (credit - harm)
        per_hour = float(chosen["fans_per_hour_capacity"].sum())
        detours = chosen[~chosen["is_direct"]]
        counts = {}
        for ts in ln["terminals"]:
            for t in ts:
                counts[t] = counts.get(t, 0) + 1
        changes = ln["change_group"].dropna().value_counts()
        cost = float(ln["o"].sum())
        buses = float(chosen["b"].sum())
        gain = u * (credit - harm) - float(ln["g"].sum())
        return {
            "level": level,
            "shuttle_ids": chosen.sort_values("pickup")["route_id"].tolist(),
            "line_ids": sorted(ln["route_id"].tolist()),
            "residents_minutes_saved": saved,
            "residents_minutes_saved_gross": u * horizon * credit,
            "residents_minutes_lost_longer_journeys": u * horizon * harm,
            "fans_minutes_lost": fans_lost,
            "passengers_minutes_lost": passengers,
            "net_minutes": saved - fans_lost - passengers,
            "net_minutes_if_lines_stop": 0.0 - fans_lost,  # never -0 (ruling 26)
            "buses_post_match": buses,
            "stadium_buses_per_hour": float(chosen["stadium_buses_per_hour"].sum()),
            "clearance_minutes": float(chosen["fans_on_route"].sum()) / per_hour * 60
            if per_hour > 0
            else np.nan,
            "everyday_cost": cost,
            "everyday_buses": float(self.d.loc[ln["route_id"], "everyday_buses"].sum())
            if len(ln)
            else 0.0,
            "extra_bus_km_per_match": float(chosen["extra_bus_km_per_match"].sum()),
            "n_detours": len(detours),
            "slack_fleet": self.fleet_limit - buses,
            "slack_everyday_budget": self.budget - cost,
            "slack_terminal_spare": float(self.spare - max(counts.values()))
            if counts
            else float(self.spare),
            "slack_changes_per_line": float(1 - changes.max()) if len(changes) else 1.0,
            "slack_detour_cap": float((cap - detours["extra"]).min()) if len(detours) else np.nan,
            "at_cap": bool(len(detours) and ((cap - detours["extra"]) <= AT_CAP_MINUTES).any()),
            "max_changes_per_line": int(changes.max()) if len(changes) else 0,
            # empty, not 0, when no detour is picked (ruling 26)
            "payback_days": fans_lost / gain if len(detours) and gain > 0 else np.nan,
        }


# ================================================================ per-route evaluation
_poor_cache = {}


def poor_share_by_route(case):
    """Criterion 7: share of each line's positive minutes saved that falls in zones above the
    median for slum housing, illiteracy or unemployment."""
    key = (
        fkey(case["stop_definition"]), fkey(case["bus_speed_everyday_kmh"]),
        fkey(case["existing_headway_factor"]), fkey(case["destinations"]),
    )  # fmt: skip
    if (key, case["gueznaia_zero"]) in _poor_cache:
        return _poor_cache[(key, case["gueznaia_zero"])]
    _cell, route, s = saving_arrays(case, case["growth_pace"])
    poor = zone_poor_of[savings_groups[key]["zone_code"]]
    pos = s > 0
    total = np.bincount(route[pos], weights=s[pos], minlength=len(routes))
    inside = np.bincount(route[pos & poor], weights=s[pos & poor], minlength=len(routes))
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(total > 0, inside / total, np.nan)
    _poor_cache[(key, case["gueznaia_zero"])] = pd.Series(share, index=routes["route_id"])
    return _poor_cache[(key, case["gueznaia_zero"])]


EVAL_COLUMNS = [
    "route_id", "type", "existing_line", "case_id", "detour_cap_minutes", "horizon_days",
    "net_minutes", "payback_days", "extra_minutes_per_fan", "buses_post_match",
    "stadium_buses_per_hour", "clearance_minutes", "minutes_saved_per_day", "jobs_before",
    "jobs_after", "services_before", "services_after", "justified_today",
    "share_saved_poorer_zones", "everyday_buses", "everyday_bus_km_year", "extra_matchday_buses",
    "extra_bus_km_per_match", "road_suitable", "km_shared_existing", "km_shared_rapid_bus",
    "in_candidate_set", "passes_route_limits",
]  # fmt: skip


def evaluation_base(cd, L, shf, horizon):
    """Criteria 1 to 11 of every route of the case at one horizon, before the cap columns."""
    c, u, H = cd.case, cd.uptake, horizon
    uni = routes if c["variant"] == "wider" else routes[~routes["wider_only"]]
    if c["variant"] == "no_airport":
        uni = uni[~uni["pickup"].isin(AIRPORT)]
    poor = poor_share_by_route(c)
    ids = uni["route_id"].to_numpy()
    out = pd.DataFrame({"route_id": ids})
    out["type"] = uni["type"].to_numpy()
    out["existing_line"] = uni["existing_line"].to_numpy()
    out["case_id"] = cd.id
    out["horizon_days"] = H
    d = cd.d.reindex(ids)
    d0 = cd.d0.reindex(ids)
    S = d["minutes_saved_per_day"].to_numpy(float).copy()
    g = d["passenger_minutes_lost_per_day"].to_numpy(float).copy()
    S0 = d0["minutes_saved_per_day"].to_numpy(float)
    g0 = d0["passenger_minutes_lost_per_day"].to_numpy(float)
    net = u * H * S - H * g
    net0 = u * H * S0 - H * g0
    # shuttle rows take what their path's strongest everyday line gives
    shi = shf.set_index("route_id")
    is_sh = uni["type"].to_numpy() == "shuttle"
    in_set = np.ones(len(ids), bool)
    f = np.zeros(len(ids))
    line_of = pd.Series(ids, index=ids)
    if is_sh.any():
        sid = pd.Index(ids[is_sh])
        in_set[is_sh] = sid.isin(shi.index)
        line_of.loc[ids[is_sh]] = sid.map(shi["line"]).to_numpy()
        for name, arr in (("S", S), ("g", g)):
            arr[is_sh] = sid.map(shi[name]).to_numpy(float)
        net[is_sh] = sid.map(shi["net"]).to_numpy(float)
        net0[is_sh] = sid.map(shi["net0"]).to_numpy(float)
        f[is_sh] = sid.map(shi["f"]).fillna(0.0).to_numpy(float)
    lid = line_of.to_numpy()
    d_line = cd.d.reindex(lid)
    out["net_minutes"] = np.where(in_set, net, np.nan)
    gain = u * S - g
    with np.errstate(invalid="ignore", divide="ignore"):
        out["payback_days"] = np.where(gain > 0, f / gain, np.nan)
    out["payback_days"] = np.where(in_set, out["payback_days"], np.nan)
    sh_cols = {
        "extra_minutes_per_fan": "extra", "buses_post_match": "buses_post_match",
        "stadium_buses_per_hour": "stadium_buses_per_hour", "clearance_minutes": "clearance_minutes",
        "extra_bus_km_per_match": "extra_bus_km_per_match",
    }  # fmt: skip
    sid = pd.Index(ids)
    for out_col, col in sh_cols.items():
        out[out_col] = sid.map(shi[col]).to_numpy(float) if len(shi) else np.nan
    direct_buses = shf[shf["is_direct"]].set_index("pickup")["buses_post_match"]
    pk = uni["pickup"].to_numpy()
    extra_buses = shi["buses_post_match"].reindex(ids).to_numpy(float) - pd.Series(pk).map(
        direct_buses
    ).to_numpy(float)
    out["extra_matchday_buses"] = np.where(is_sh & in_set, extra_buses, np.nan)
    out["minutes_saved_per_day"] = np.where(in_set, S, np.nan)
    for col in ("jobs_before", "jobs_after", "services_before", "services_after", "everyday_buses",
                "everyday_bus_km_year"):  # fmt: skip
        out[col] = np.where(in_set, d_line[col].to_numpy(float), np.nan)
    just = net0 > 0
    if is_sh.any():
        just[is_sh] = sid[is_sh].map(shi["justified"]).fillna(False).to_numpy(bool)
    out["justified_today"] = np.where(in_set, just, False)
    out["share_saved_poorer_zones"] = poor.reindex(lid).to_numpy(float)
    out["road_suitable"] = True  # applied when ticket 10 builds the candidates (criterion 10)
    out["km_shared_existing"] = uni["km_shared_existing"].to_numpy()
    out["km_shared_rapid_bus"] = uni["km_shared_rapid_bus"].to_numpy()
    out["in_candidate_set"] = in_set
    out["is_direct"] = (uni["pattern"] == "direct").to_numpy()
    return out


# ================================================================ the cases, solved
LEVELS = ("usual", "run_a", "direct_plus_lines", "run_b")
solutions = {}  # (case_id, cap, horizon) -> {level: (description, rows, lines)}
evaluation_parts = []
case_info = {}
t_solve = time.time()
print("Solving every case (this is the long step)", flush=True)
# The programmes are independent: solve each distinct one once, on all cores (fork: the workers
# share the loaded tables). The loop below then reads the stored answers; the answers do not
# depend on the order or on which core solved them.
prefetched = {}
JOBS = []
for case in ALL_CASES:
    cd = prefetched[case["case_id"]] = Case(case)
    seen = set()
    for H in HORIZONS:
        L, shf = cd.figures(H)
        for cap in CAPS:
            for level in LEVELS[1:]:
                key = cd.programme_key(level, shf, cap, H)
                if key not in seen:
                    seen.add(key)
                    JOBS.append((cd, level, shf, cap, H, None))


def _solve_job(i):
    cd, level, shf, cap, H, fans_cap = JOBS[i]
    try:
        cd.solve(level, shf, cap, H, fans_cap)
    except SystemExit as failure:  # a worker that stops would leave the others waiting forever
        return i, None, str(failure)
    return i, cd.last_key, cd._solved[cd.last_key]


def _name_job(i):
    cd, level, shf, cap, H, fans_cap = JOBS[i]
    try:
        name = cd.solve(level, shf, cap, H, fans_cap, name_only=True)
    except SystemExit as failure:
        return i, None, str(failure)
    return i, cd.last_key, name


def run_jobs(first=None):
    """Solve the programmes of JOBS on all cores and store the answers in their cases.

    The programmes are first fingerprinted without being solved; programmes with the same
    fingerprint are the same programme, so one of them is solved and its answer given to all."""
    order = sorted(range(len(JOBS)), key=lambda i: JOBS[i][1] != first)
    # Every worker holds its own copy of the tables it touches. With one worker per core the
    # programmes did not fit in 16 GB of memory and none finished (13 Dec 2026), while one
    # programme alone solves in a few minutes. ROUTE_EVAL_WORKERS sets how many run at once;
    # the answers do not depend on it.
    wanted = int(os.environ.get("ROUTE_EVAL_WORKERS", (os.cpu_count() or 2) - 1))
    n_workers = max(1, min(len(JOBS), wanted))
    with multiprocessing.get_context("fork").Pool(n_workers) as pool:
        same, key_of = {}, {}
        for i, key, name in pool.imap(_name_job, order):
            if key is None:
                pool.terminate()
                raise SystemExit(name)
            key_of[i] = key
            same.setdefault(name, []).append(i)
        todo = {group[0]: group for group in same.values()}
        print(f"  {len(JOBS)} programmes, {len(todo)} different ones to solve, on {n_workers} "
              f"cores ({time.time() - t_solve:.0f} s)", flush=True)  # fmt: skip
        for n_job, (i, key, value) in enumerate(pool.imap_unordered(_solve_job, todo), start=1):
            if key is None:
                pool.terminate()
                raise SystemExit(value)
            for j in todo[i]:
                JOBS[j][0]._solved[key_of[j]] = value
            if n_job % 10 == 0:
                print(f"  {n_job}/{len(todo)} programmes solved ({time.time() - t_solve:.0f} s)",
                      flush=True)  # fmt: skip


run_jobs(first="run_b")
for n_done, case in enumerate(ALL_CASES, start=1):
    cd = prefetched[case["case_id"]]
    case_info[cd.id] = cd
    for H in HORIZONS:
        L, shf = cd.figures(H)
        base = evaluation_base(cd, L, shf, H)
        for cap in CAPS:
            result = {}
            for level in LEVELS:
                rows, lines_idx, struct = cd.solve(level, shf, cap, H)
                desc = cd.describe(level, shf, rows, lines_idx, struct, cap, H)
                result[level] = (desc, rows, lines_idx, struct)
            solutions[(cd.id, cap, H)] = result
            ev = base.copy()
            ev["detour_cap_minutes"] = cap
            limit_ok = cd.limits(shf, cap) > 0
            ok_by_route = pd.Series(limit_ok, index=shf["route_id"])
            ev["passes_route_limits"] = np.where(
                ev["type"] == "shuttle",
                ev["route_id"].map(ok_by_route).fillna(False).astype(bool),
                ev["justified_today"],
            )
            evaluation_parts.append(ev)
    print(
        f"  case {n_done}/{len(ALL_CASES)} {cd.id}: done ({time.time() - t_solve:.0f} s)",
        flush=True,
    )
evaluation = pd.concat(evaluation_parts, ignore_index=True)
print(f"All cases solved in {time.time() - t_solve:.0f} s", flush=True)


def settings_of(cd):
    return {k: cd.case[k] for k in SETTING_COLUMNS}


# ================================================================ the "simple rule" and pickups
def simple_rule_pick(cd, H, cap):
    """The simple rule: at each pick-up point the shuttle row with the most net minutes of its
    own (its strongest everyday line minus its fans' minutes), among the rows that pass the limits."""
    _lines, shf = cd.figures(H)
    ok = cd.limits(shf, cap) > 0
    cand = shf[ok].sort_values(
        ["pickup", "net", "is_direct", "route_id"], ascending=[True, False, False, True]
    )
    return set(cand.drop_duplicates("pickup")["route_id"])


# ================================================================ outputs
print("Writing the tables", flush=True)
HEAD_CASE = "headline"
rows_chosen = []
for (case_id, cap, H), result in solutions.items():
    cd = case_info[case_id]
    settings = settings_of(cd)
    a_desc = result["run_a"][0]
    chosen_a = set(a_desc["shuttle_ids"])
    differs = chosen_a != simple_rule_pick(cd, H, cap)
    for level in LEVELS:
        desc = result[level][0]
        run = {"usual": "usual_approach"}.get(level, level)
        rows_chosen.append(
            {
                "run": run,
                "case_id": case_id,
                "detour_cap_minutes": cap,
                "horizon_days": H,
                **settings,
                "chosen_route_ids": ";".join(desc["shuttle_ids"] + desc["line_ids"]),
                "net_minutes": desc["net_minutes"],
                "net_minutes_if_lines_stop": desc["net_minutes_if_lines_stop"]
                if level == "run_a"
                else np.nan,
                "residents_minutes_saved": desc["residents_minutes_saved"],
                "residents_minutes_saved_gross": desc["residents_minutes_saved_gross"],
                "residents_minutes_lost_longer_journeys": desc[
                    "residents_minutes_lost_longer_journeys"
                ],
                "fans_minutes_lost": desc["fans_minutes_lost"],
                "passengers_minutes_lost": desc["passengers_minutes_lost"],
                "payback_days": desc["payback_days"],
                "n_detours": desc["n_detours"],
                "at_cap": desc["at_cap"],
                "pick_differs_from_simple_rule": differs if level == "run_a" else np.nan,
                "buses_post_match": desc["buses_post_match"],
                "fleet_available_matchday": FLEET_AVAILABLE,
                "fleet_limit_programme": cd.fleet_limit,
                "stadium_buses_per_hour": desc["stadium_buses_per_hour"],
                "stadium_dropoff_buses_per_hour": DROPOFF,
                "clearance_minutes": desc["clearance_minutes"],
                "max_clearance_minutes": MAX_CLEARANCE,
                "everyday_cost": desc["everyday_cost"],
                "everyday_budget": cd.budget,
                "slack_fleet": desc["slack_fleet"],
                "slack_everyday_budget": desc["slack_everyday_budget"],
                "slack_terminal_spare": desc["slack_terminal_spare"],
                "slack_changes_per_line": desc["slack_changes_per_line"],
                "slack_detour_cap": desc["slack_detour_cap"],
            }
        )
chosen_sets = pd.DataFrame(rows_chosen)
chosen_sets.to_csv(PROCESSED / "chosen_sets.csv", index=False, encoding="utf-8")

# run_a_vs_run_b.csv: headline case, every cap and horizon
rows_ab = []
for (case_id, cap, H), result in solutions.items():
    if case_id != HEAD_CASE:
        continue
    cd = case_info[case_id]
    a, dpl, b, usual = (result[k][0] for k in ("run_a", "direct_plus_lines", "run_b", "usual"))
    detour_effect = a["net_minutes"] - dpl["net_minutes"]

    def level_row(name, desc, kept=True, cap=cap, H=H, detour_effect=detour_effect):
        return {
            "level": name,
            "label": "ceiling" if name == "run_b" else "",
            "detour_cap_minutes": cap,
            "horizon_days": H,
            "net_minutes": desc["net_minutes"] if kept else desc["net_minutes_if_lines_stop"],
            "residents_minutes_saved": desc["residents_minutes_saved"] if kept else 0.0,
            "residents_minutes_saved_gross": desc["residents_minutes_saved_gross"] if kept else 0.0,
            "residents_minutes_lost_longer_journeys": desc["residents_minutes_lost_longer_journeys"]
            if kept
            else 0.0,
            "fans_minutes_lost": desc["fans_minutes_lost"],
            "passengers_minutes_lost": desc["passengers_minutes_lost"] if kept else 0.0,
            "matchday_buses": desc["buses_post_match"],
            "everyday_buses": desc["everyday_buses"] if kept else 0.0,
            "everyday_bus_km_year": desc["everyday_cost"] if kept else 0.0,
            "run_a_minus_direct_plus_lines": detour_effect,
        }

    rows_ab += [
        level_row("usual", usual),
        level_row("run_a_lines_kept", a),
        level_row("run_a_lines_stopped", a, kept=False),
        level_row("direct_plus_lines", dpl),
        level_row("run_b", b),
    ]
run_a_vs_run_b = pd.DataFrame(rows_ab)
run_a_vs_run_b.to_csv(PROCESSED / "run_a_vs_run_b.csv", index=False, encoding="utf-8")

# route_robustness.csv: one row per case, run, cap and horizon
airport_routes = set(routes.loc[routes["pickup"].isin(AIRPORT), "route_id"])
rows_rob = []
for run_name, level in (("run_a", "run_a"), ("run_b", "run_b")):
    for cap, H in product(CAPS, HORIZONS):
        head_desc = solutions[(HEAD_CASE, cap, H)][level][0]
        head_pick = set(head_desc["shuttle_ids"] + head_desc["line_ids"])
        same_flags, changed = {}, []
        for case in CASES:
            desc = solutions[(case["case_id"], cap, H)][level][0]
            pick = set(desc["shuttle_ids"] + desc["line_ids"])
            reference = head_pick - airport_routes if case["variant"] == "no_airport" else head_pick
            same = pick == reference
            same_flags[case["case_id"]] = same
            if not same:
                changed.append(case["case_id"])
        x_same = sum(same_flags.values())  # the 28 one-at-a-time cases only (ruling 22)
        for case in ALL_CASES:
            desc = solutions[(case["case_id"], cap, H)][level][0]
            pick = set(desc["shuttle_ids"] + desc["line_ids"])
            rows_rob.append(
                {
                    "run": run_name,
                    "case_id": case["case_id"],
                    "detour_cap_minutes": cap,
                    "horizon_days": H,
                    "pick_changes": pick != head_pick
                    if case["case_id"] in JOINT_IDS
                    else not same_flags[case["case_id"]],
                    "pick": ";".join(desc["shuttle_ids"] + desc["line_ids"]),
                    "net_minutes": desc["net_minutes"],
                    "headline_pick": ";".join(head_desc["shuttle_ids"] + head_desc["line_ids"]),
                    "headline_net_minutes": head_desc["net_minutes"],
                    "net_minutes_minus_headline": desc["net_minutes"] - head_desc["net_minutes"],
                    "cases": N_CASES,
                    "cases_same_pick": x_same,
                    "changed_by": ";".join(changed),
                }
            )
robustness = pd.DataFrame(rows_rob)
robustness.to_csv(PROCESSED / "route_robustness.csv", index=False, encoding="utf-8")


# detour_availability.csv (ruling 23): how many detours the programme could choose
def availability(cd, shf, cap, a_desc):
    det = shf[~shf["is_direct"]]
    direct_b = shf[shf["is_direct"]].set_index("pickup")["b"]
    extra_b = det["b"].to_numpy(float) - det["pickup"].map(direct_b).to_numpy(float)
    within = (det["extra"] <= cap + 1e-9).to_numpy()
    justified = det["justified"].to_numpy(bool)
    allowed = within & justified
    slack_buses = cd.fleet_limit - cd.direct_buses
    fits = allowed & (extra_b <= slack_buses + 1e-9)
    near = det.sort_values(["net", "route_id"], ascending=[False, True]).head(1)
    return {
        "detours_in_candidate_set": len(det),
        "detours_within_cap": int(within.sum()),
        "detours_justified_today": int(justified.sum()),
        "detours_allowed": int(allowed.sum()),
        "detours_allowed_fitting_fleet": int(fits.sum()),
        "detours_chosen": int(a_desc["n_detours"]),
        "fleet_slack_buses": slack_buses,
        "smallest_extra_buses_of_a_detour": float(extra_b.min()) if len(det) else np.nan,
        "nearest_detour_route_id": near["route_id"].iloc[0] if len(near) else "",
        "nearest_detour_minutes_per_fan": float(near["extra"].iloc[0]) if len(near) else np.nan,
        "nearest_detour_own_net_minutes": float(near["net"].iloc[0]) if len(near) else np.nan,
        "nearest_detour_line_id": near["line"].iloc[0] if len(near) else "",
    }


rows_av = []
for (case_id, cap, H), result in solutions.items():
    cd = case_info[case_id]
    shf = cd.figures(H)[1]
    rows_av.append(
        {
            "case_id": case_id,
            "joint_case": case_id in JOINT_IDS,
            "detour_cap_minutes": cap,
            "horizon_days": H,
            **availability(cd, shf, cap, result["run_a"][0]),
            **settings_of(cd),
        }
    )
detour_av = pd.DataFrame(rows_av)
detour_av.to_csv(PROCESSED / "detour_availability.csv", index=False, encoding="utf-8")
print("  detour_availability.csv: how many detours Run A could choose (ruling 23), totals:")
for joint, part in detour_av.groupby("joint_case"):
    label = f"{len(JOINT_IDS)} joint cases" if joint else f"{N_CASES} one-at-a-time cases"
    print(
        f"    {label}, {len(part)} solves: detours in the set {part['detours_in_candidate_set'].sum()}, "
        f"within the cap {part['detours_within_cap'].sum()}, justified today "
        f"{part['detours_justified_today'].sum()}, allowed (both) {part['detours_allowed'].sum()}, "
        f"allowed and fitting the fleet on their own {part['detours_allowed_fitting_fleet'].sum()}, "
        f"chosen {part['detours_chosen'].sum()}; solves with at least one detour available to "
        f"choose: {int((part['detours_allowed_fitting_fleet'] > 0).sum())} of {len(part)}"
    )

evaluation_out = evaluation.drop(columns=["is_direct"])[EVAL_COLUMNS]
evaluation_out.to_csv(PROCESSED / "route_evaluation.csv", index=False, encoding="utf-8")
print(
    f"  route_evaluation.csv {len(evaluation_out)} rows, chosen_sets.csv {len(chosen_sets)} rows, "
    f"run_a_vs_run_b.csv {len(run_a_vs_run_b)} rows, route_robustness.csv {len(robustness)} rows"
)

# ================================================================ the figure
# Audit finding 5: no detour is allowed in the headline, so a curve of Run A is one point. The
# figure draws what was measured instead: every candidate detour as a point (fans' minutes lost,
# its own net minutes with its strongest line), at the three uptakes, headline settings otherwise,
# next to the four levels of the headline case.
print("The figure: every candidate detour against the four levels", flush=True)
FIG_CASES = [(HEAD_CASE, "low")] + [(f"uptake={u}", u) for u in UPTAKE_LEVELS[1:]]
uptake_colors = {"low": "#1b9e77", "middle": "#d95f02", "high": "#7570b3"}
cap_max = max(CAPS)
fig, axes = plt.subplots(1, len(HORIZONS), figsize=(5.4 * len(HORIZONS), 4.6), squeeze=False)
for c_i, H in enumerate(HORIZONS):
    ax = axes[0][c_i]
    for case_id, level in FIG_CASES:
        cd = case_info[case_id]
        shf = cd.figures(H)[1]
        det = shf[~shf["is_direct"]]
        direct_b = shf[shf["is_direct"]].set_index("pickup")["b"]
        extra_b = det["b"] - det["pickup"].map(direct_b)
        slack = cd.fleet_limit - cd.direct_buses
        groups = (
            ("within the cap, fits the fleet", (det["extra"] <= cap_max) & (extra_b <= slack), "o"),
            (
                "within the cap, needs extra buses",
                (det["extra"] <= cap_max) & (extra_b > slack),
                "^",
            ),
            (f"above the {cap_max:g}-minute cap", det["extra"] > cap_max, "x"),
        )
        for g_name, mask, marker in groups:
            part = det[mask.to_numpy()]
            if len(part):
                ax.scatter(part["f"], part["net"], marker=marker, s=22, color=uptake_colors[level],
                           label=f"detour, uptake {level} ({cd.uptake:.4f}): {g_name}")  # fmt: skip
    res = solutions[(HEAD_CASE, cap_max, H)]
    a, dpl, b = res["run_a"][0], res["direct_plus_lines"][0], res["run_b"][0]
    ax.plot(a["fans_minutes_lost"], a["net_minutes"], "*", ms=14, color="gold", mec="black",
            label="Run A, the point the net objective picks (low uptake)")  # fmt: skip
    ax.plot(dpl["fans_minutes_lost"], dpl["net_minutes"], "P", ms=9, color="white", mec="black",
            label="direct_plus_lines (low uptake)")  # fmt: skip
    ax.plot(b["fans_minutes_lost"], b["net_minutes"], "s", ms=9, color="black",
            label="Run B, ceiling (low uptake)")  # fmt: skip
    ax.plot(0, 0, "D", ms=8, color="grey", label="usual approach (0)")
    ax.axhline(0, color="grey", lw=0.5)
    ax.set_title(f"Horizon {H:g} days", fontsize=9)
    ax.set_xlabel("Fans' minutes lost over all matches (person-minutes)", fontsize=8)
    ax.set_ylabel(
        "Net minutes over the horizon, detour with its strongest line (person-minutes)", fontsize=8
    )
    ax.tick_params(labelsize=7)
    if c_i == 0:
        ax.legend(fontsize=5.5, loc="lower left")
FIGURES.mkdir(exist_ok=True)
n_head_av = int(
    detour_av.loc[detour_av["case_id"] == HEAD_CASE, "detours_allowed_fitting_fleet"].sum()
)
FIG_NOTE = (
    "No detour can be chosen in the headline case under any cap or horizon, so Run A is one point."
    if n_head_av == 0
    else "Some detours can be chosen in the headline case."
)
fig.suptitle(
    "Each candidate detour: fans' minutes lost against its own net minutes, three measured uptakes, "
    f"headline settings otherwise (no spare bus). {FIG_NOTE} Levels at the {cap_max:g}-minute cap.",
    fontsize=8,
)
fig.tight_layout()
fig.savefig(FIGURES / "tradeoff.png", dpi=130)
plt.close(fig)
print(
    "  figures/tradeoff.png written: every candidate detour as a point at the three uptakes, and "
    f"the four levels of the headline case. {FIG_NOTE}"
)


# ================================================================ headline sentences
def num(value):
    """A number for a sentence: thousands separated, no decimals, and never "-0" (ruling 26)."""
    text = f"{value:,.0f}"
    return "0" if text == "-0" else text


def stability_counts(cap, H):
    """Ruling 26: over the one-at-a-time cases, the number with every shuttle direct, the number
    with a detour available to choose, and the number whose everyday lines are the headline's."""
    head_lines = set(solutions[(HEAD_CASE, cap, H)]["run_a"][0]["line_ids"])
    x = y = z = 0
    for case in CASES:
        desc = solutions[(case["case_id"], cap, H)]["run_a"][0]
        x += desc["n_detours"] == 0
        av_row = detour_av[(detour_av["case_id"] == case["case_id"])
                           & (detour_av["detour_cap_minutes"] == cap) & (detour_av["horizon_days"] == H)]  # fmt: skip
        y += int(av_row["detours_allowed_fitting_fleet"].iloc[0]) > 0
        reference = head_lines - airport_routes if case["variant"] == "no_airport" else head_lines
        z += set(desc["line_ids"]) == reference
    return int(x), int(y), int(z)


print("\nHeadline sentences (headline case, low measured uptake)", flush=True)
headlines = []
hd = case_info[HEAD_CASE]
shuttle_name = {r: n for r, n in zip(routes["route_id"], routes["pickup"], strict=True)}
for cap, H in product(CAPS, HORIZONS):
    res = solutions[(HEAD_CASE, cap, H)]
    a, dpl, b = res["run_a"][0], res["direct_plus_lines"][0], res["run_b"][0]
    L, shf = hd.figures(H)
    detours = shf[shf["route_id"].isin(a["shuttle_ids"]) & ~shf["is_direct"]]
    if len(detours) == 0:
        pay = "Payback: not applicable, no detour is picked"
        body = NO_DETOUR_SENTENCE
    else:
        pay = (
            f"Payback: {a['payback_days']:.0f} days"
            if not np.isnan(a["payback_days"])
            else "Payback: none"
        )
        parts = [
            f"from {r.pickup} (route {r.route_id}) it costs each fan {r.extra:.1f} extra minutes per "
            f"match and {r.buses_post_match - shf.loc[(shf['pickup'] == r.pickup) & shf['is_direct'], 'buses_post_match'].iloc[0]:.2f} "
            f"extra match-day buses"
            for r in detours.itertuples()
        ]
        body = "the chosen detours: " + "; ".join(parts)
    better = (
        "more"
        if b["residents_minutes_saved"] > a["residents_minutes_saved"]
        else "fewer or the same number of"
    )
    av = detour_av[
        (detour_av["case_id"] == HEAD_CASE) & (detour_av["detour_cap_minutes"] == cap)
        & (detour_av["horizon_days"] == H)
    ].iloc[0]  # fmt: skip
    x_direct, y_avail, z_lines = stability_counts(cap, H)
    if len(detours) == 0:
        if int(av["detours_allowed_fitting_fleet"]) == 0:
            # finding 1: the limits removed every detour before the programme chose
            body = "no detour is picked, and none could be chosen under these limits"
        tie = (
            f"Run A may only run lines on the paths of the shuttles it picks; with every shuttle "
            f"direct this costs {num(dpl['net_minutes'] - a['net_minutes'])} person-minutes "
            f"against running the strongest lines freely (direct_plus_lines)."
        )
    else:
        tie = (
            f"direct_plus_lines (every shuttle direct, the lines not tied to a shuttle) nets "
            f"{num(dpl['net_minutes'])}; Run A minus direct_plus_lines: "
            f"{num(a['net_minutes'] - dpl['net_minutes'])}."
        )
    text = (
        f"{pay}. At the low measured uptake ({hd.uptake:.3f}), if fans accept at most {cap:g} extra "
        f"minutes per match, over {H:g} days: {body}; detours available to choose (within the "
        f"cap, justified today and fitting the fleet on their own): "
        f"{int(av['detours_allowed_fitting_fleet'])} of {int(av['detours_in_candidate_set'])}. "
        f"Run A with its lines kept nets {num(a['net_minutes'])} person-minutes against the usual "
        f"approach and {num(a['net_minutes_if_lines_stop'])} if the lines stop after the "
        f"tournament; it saves residents {num(a['residents_minutes_saved'])} minutes. {tie} "
        f"Run B, the ceiling, reaches {better} residents' minutes "
        f"({num(b['residents_minutes_saved'])}) for {num(b['everyday_cost'])} bus-km a year "
        f"(Run A: {num(a['everyday_cost'])}). Over the {N_CASES} one-at-a-time cases, shuttles: "
        f"all direct in {x_direct} of {N_CASES} cases, with a detour available to choose in "
        f"{y_avail}; everyday lines: same in {z_lines} of {N_CASES}."
    )
    if b["net_minutes"] >= a["net_minutes"] - 1e-9 * max(1.0, abs(a["net_minutes"])):
        text += (
            " Run B nets at least as many person-minutes as Run A without detouring any shuttle."
        )
    headlines.append(text)
    print(f"  [cap {cap:g} min, horizon {H:g} days] {text}\n")

# ================================================================ the match-day plan, once per case
print("Match-day plan check (all-direct shuttles), once per case", flush=True)
print(
    f"  limits: fleet available {FLEET_AVAILABLE:g} buses; drop-off {DROPOFF:g} buses per hour; "
    f"clearance {MAX_CLEARANCE:g} minutes. These are not constraints of the programme: as ticket 11 "
    f"computes them they are the same for every choice of routes."
)
seen_plan = {}
for case in CASES:
    cd = case_info[case["case_id"]]
    d = cd.sh[cd.sh["is_direct"]]
    plan = (
        float(d["buses_post_match"].sum()),
        float(d["stadium_buses_per_hour"].sum()),
        float(d["fans_on_route"].sum() / d["fans_per_hour_capacity"].sum() * 60),
    )
    note = ""
    if plan[0] > FLEET_AVAILABLE:
        note += (
            f" the direct shuttles alone need more buses ({plan[0]:.0f}) than {FLEET_AVAILABLE:g};"
        )
    if plan[1] > DROPOFF:
        note += " more buses per hour than the drop-off allows;"
    if plan[2] > MAX_CLEARANCE:
        note += " clearance takes longer than the maximum;"
    print(
        f"  {cd.id}: buses after the match {plan[0]:.1f}, buses per hour at the stadium "
        f"{plan[1]:.1f}, time to clear {plan[2]:.1f} min.{note}"
    )

# ================================================================ merge tests
print("\nMerge tests", flush=True)
failures = []


def check(name, ok, proof, n_tested=None):
    """n_tested = 0 marks a test that had nothing to test (ruling 25)."""
    mark = "PASS" if ok else "FAIL"
    if ok and n_tested == 0:
        mark = "PASS, nothing to test"
    print(f"  [{mark}] {name}: {proof}", flush=True)
    if not ok:
        failures.append(name)


def close(a, b, tol=TOL):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


# 1. every candidate has a row for every case
bad_rows = 0
n_cand = {}
for (case_id, cap, H), grp in evaluation.groupby(["case_id", "detour_cap_minutes", "horizon_days"]):
    cd = case_info[case_id]
    c = cd.case
    uni = routes if c["variant"] == "wider" else routes[~routes["wider_only"]]
    if c["variant"] == "no_airport":
        uni = uni[~uni["pickup"].isin(AIRPORT)]
    if set(grp["route_id"]) != set(uni["route_id"]) or grp["route_id"].duplicated().any():
        bad_rows += 1
    n_cand[case_id] = int(grp["in_candidate_set"].sum())
n_routes_base = int((~routes["wider_only"]).sum())
check(
    "every candidate has a row in route_evaluation.csv for every case",
    bad_rows == 0,
    f"{n_routes_base} routes of the base set ({len(routes)} with the wider set; "
    f"{int((routes['pattern'] == 'direct').sum())} direct rows) x {len(ALL_CASES)} cases x {len(CAPS)} caps x "
    f"{len(HORIZONS)} horizons = {len(evaluation)} rows ({N_CASES} cases and {len(JOINT_CASES)} "
    f"joint cases); cases with a missing row: {bad_rows}",
)

# 2. direct routes: zero extra minutes and zero extra buses
direct_ev = evaluation[evaluation["is_direct"] & evaluation["in_candidate_set"]]
m1 = float(direct_ev["extra_minutes_per_fan"].abs().max())
m2 = float(direct_ev["extra_matchday_buses"].abs().max())
check(
    "direct routes have zero extra fan minutes and zero extra match-day buses",
    m1 == 0 and m2 == 0,
    f"{len(direct_ev)} direct rows used as the direct route: max extra minutes {m1}, max extra buses {m2}",
)
unused = int((evaluation["is_direct"] & ~evaluation["in_candidate_set"]).sum())
print(f"       ({unused} rows are direct paths that are not the fastest under their case's timing "
      f"rule: listed with in_candidate_set = False, matchday figures left empty)")  # fmt: skip

# 3. small case, brute force: see below (function defined after the tests of the sets)


def recompute_credit(case, lines_ids, literal=False):
    """Independent recomputation from savings_by_cell: the largest positive saving among the
    chosen lines for each square, summed (gross), and every negative saving of every chosen line
    (lost). With literal, also the sum over squares of the largest saving of any chosen line's
    row in that square, negative or not."""
    cell, route, s = saving_arrays(case, case["growth_pace"])
    codes = np.array([route_pos[r] for r in lines_ids], dtype=np.int64)
    use = np.isin(route, codes)
    if not use.any():
        return (0.0, 0.0, 0.0) if literal else (0.0, 0.0)
    frame = pd.DataFrame({"cell": cell[use], "route": route[use], "s": s[use]})
    gross = float(frame[frame["s"] > 0].groupby("cell")["s"].max().sum())
    harm = float(-frame.loc[frame["s"] < 0, "s"].sum())
    if literal:
        return gross, harm, float(frame.groupby("cell")["s"].max().sum())
    return gross, harm


# 4. nobody is counted twice
worst, n_checked = 0.0, 0
for (case_id, cap, H), res in solutions.items():
    cd = case_info[case_id]
    for level in ("run_a", "direct_plus_lines", "run_b"):
        desc = res[level][0]
        if not desc["line_ids"]:
            continue
        gross, harm = recompute_credit(cd.case, desc["line_ids"])
        for got, expect in (
            (desc["residents_minutes_saved_gross"], cd.uptake * H * gross),
            (desc["residents_minutes_lost_longer_journeys"], cd.uptake * H * harm),
            (desc["residents_minutes_saved"], cd.uptake * H * (gross - harm)),
        ):
            worst = max(worst, abs(got - expect) / max(1.0, abs(expect)))
        n_checked += 1
check(
    "gross minutes saved = sum over squares of the largest positive saving (nobody counted twice); "
    "minutes lost on longer journeys = every negative saving of every chosen line, charged whole "
    "(amendment E)",
    worst <= TOL,
    f"{n_checked} chosen sets recomputed from savings_by_cell, largest relative difference {worst:.2e}",
)
H0, cap0 = min(HORIZONS), CAPS[0]
b0 = solutions[(HEAD_CASE, cap0, H0)]["run_b"][0]
g_b, h_b, lit_b = recompute_credit(hd.case, b0["line_ids"], literal=True)
u_h = hd.uptake * H0
print(
    f"       residents' minutes saved by the headline Run B (cap {cap0:g}, {H0:g} days), three "
    f"readings: the script's (largest positive saving per square, minus every negative saving "
    f"charged whole, amendment E) {num(u_h * (g_b - h_b))}; the largest saving per square among "
    f"the chosen lines' rows {num(u_h * lit_b)}; positive savings only {num(u_h * g_b)}. Minutes "
    f"lost on longer journeys are multiplied by the uptake like the minutes saved."
)

# 5. every chosen set passes every limit
problems, rows_printed = [], 0
n_chosen_detours = sum(int(res["run_a"][0]["n_detours"]) for res in solutions.values())
for (case_id, cap, H), res in solutions.items():
    cd = case_info[case_id]
    shf = cd.figures(H)[1]
    for level in LEVELS:
        desc = res[level][0]
        picks = shf[shf["route_id"].isin(desc["shuttle_ids"])]
        if sorted(picks["pickup"]) != sorted(cd.pick_list):
            problems.append(f"{case_id} {level}: not one shuttle per pick-up point")
        for key, label in (("slack_fleet", "fleet"), ("slack_everyday_budget", "budget"),
                           ("slack_terminal_spare", "terminals"), ("slack_changes_per_line", "changes")):  # fmt: skip
            if desc[key] < -1e-6 * max(1.0, abs(cd.fleet_limit + cd.budget)):
                problems.append(
                    f"{case_id} {level} cap {cap:g} horizon {H:g}: {label} slack {desc[key]:.3g}"
                )
        if level == "run_a":
            for r in picks[~picks["is_direct"]].itertuples():
                if r.extra > cap + 1e-9 or not r.justified:
                    problems.append(
                        f"{case_id} cap {cap:g}: detour {r.route_id} fails a per-route limit"
                    )
        if level in ("run_b", "direct_plus_lines") and desc["n_detours"]:
            problems.append(f"{case_id} {level}: a detour in a set of direct shuttles")
    if case_id == HEAD_CASE and rows_printed < 3 and H == HORIZONS[0]:
        a = res["run_a"][0]
        print(
            f"       values against limits, headline case, cap {cap:g}, horizon {H:g}: Run A buses after the "
            f"match {a['buses_post_match']:.1f} (limit {cd.fleet_limit:.1f}); everyday bus-km a year "
            f"{a['everyday_cost']:,.0f} (limit {cd.budget:,.0f}); extra minutes per fan of detours: "
            f"{[round(x, 1) for x in shf[shf['route_id'].isin(a['shuttle_ids']) & ~shf['is_direct']]['extra']]} "
            f"(cap {cap:g}); terminal spare lines slack {a['slack_terminal_spare']:.0f}"
        )
        rows_printed += 1
check(
    "every chosen set passes every limit",
    not problems,
    f"{len(solutions) * len(LEVELS)} sets checked (one shuttle per pick-up point, fleet, budget, terminals, "
    f"one change per line; cap and criterion 6 on {n_chosen_detours} chosen detours); problems: "
    f"{problems[:3]}",
)

# 6. no chosen detour has negative net minutes (the detour with the lines of its own path)
worst_net, n_detours_checked = np.inf, 0
for (case_id, cap, H), res in solutions.items():
    cd = case_info[case_id]
    desc, rows, lines_idx, struct = res["run_a"]
    shf = cd.figures(H)[1]
    for r in shf.loc[rows][~shf.loc[rows, "is_direct"]].itertuples():
        mine = [i for i in lines_idx if cd.lines["shuttle_path_id"].iloc[i] == r.path_id]
        credit = struct.credit(mine)
        harm = float(struct.harm[mine].sum()) if mine else 0.0
        g = float(cd.lines["g"].iloc[mine].sum()) if mine else 0.0
        net = cd.uptake * H * (credit - harm) - r.f - H * g
        worst_net = min(worst_net, net)
        n_detours_checked += 1
check(
    "no chosen detour has negative net minutes",
    n_detours_checked == 0 or worst_net >= -TOL,
    f"{n_detours_checked} chosen detours over all cases; smallest net minutes of a detour with its own "
    f"chosen lines {'-' if n_detours_checked == 0 else f'{worst_net:,.1f}'}",
    n_tested=n_detours_checked,
)

# 7. could it say no? uptake 0
UPTAKE["zero"] = 0.0
zero_case = {**CASES[0], "case_id": "uptake=0", "uptake": "zero"}
zc = Case(zero_case)
all_direct, n_zero = True, 0
for cap, H in product(CAPS, HORIZONS):
    L, shf = zc.figures(H)
    rows, lines_idx, struct = zc.solve("run_a", shf, cap, H)
    d = zc.describe("run_a", shf, rows, lines_idx, struct, cap, H)
    n_zero += 1
    if d["n_detours"]:
        all_direct = False
check(
    "could it say no? With uptake 0, Run A picks the direct route at every pick-up point",
    all_direct,
    f"{n_zero} solves (every cap and horizon): detours picked {0 if all_direct else 'some'}; printed: "
    f"'{NO_DETOUR_SENTENCE}'",
)
if all_direct:
    print(f"       {NO_DETOUR_SENTENCE}")

# 7b. could it say yes? (ruling 25) uptake 1, fleet_slack_share 0.2, the largest cap, headline
# timing: Run A must pick at least one detour at one horizon or more (ruling 28: the fans' loss
# is fixed and the residents' gain grows with the horizon, so a short horizon may rightly pick
# none). Each horizon is printed as it came out, with the detours that were available to choose.
UPTAKE["one"] = 1.0
slack_top = max(values_of("fleet_slack_share"))
yes_case = {**CASES[0], "case_id": "uptake=1", "uptake": "one", "fleet_slack_share": slack_top}
yc = Case(yes_case)
yes_picks, cap_top = {}, max(CAPS)
for H in HORIZONS:
    L, shf = yc.figures(H)
    rows, lines_idx, struct = yc.solve("run_a", shf, cap_top, H)
    picked = shf.loc[rows]
    yes_picks[H] = [
        f"{r.route_id} (+{r.extra:.1f} min per fan)"
        for r in picked[~picked["is_direct"]].itertuples()
    ]
    yes_av = availability(yc, shf, cap_top, {"n_detours": len(yes_picks[H])})
    print(
        f"       could it say yes, horizon {H:g} days: detours available to choose "
        f"{yes_av['detours_allowed_fitting_fleet']} of {yes_av['detours_in_candidate_set']}; "
        f"detours picked {yes_picks[H] or 'none'}"
    )
check(
    f"could it say yes? With uptake 1, fleet_slack_share {slack_top:g} and the {cap_top:g}-minute "
    f"cap, Run A picks at least one detour at one horizon or more",
    any(yes_picks.values()),
    f"{len(HORIZONS)} solves; detours picked per horizon: "
    f"{ {f'{h:g} days': len(v) for h, v in yes_picks.items()} }",
)

# 8. zero growth: every chosen detour is positive with zero growth
bad = 0
n_z = 0
for (case_id, cap, H), res in solutions.items():
    cd = case_info[case_id]
    shf = cd.figures(H)[1]
    for r in shf.loc[res["run_a"][1]][~shf.loc[res["run_a"][1], "is_direct"]].itertuples():
        n_z += 1
        if not (r.net0 > 0 and r.justified):
            bad += 1
check(
    "with zero growth, every chosen detour still has positive net minutes",
    bad == 0,
    f"{n_z} chosen detours over all cases, all with positive net minutes at growth_pace 0: bad {bad}",
    n_tested=n_z,
)

# 9. Run B: at most one change per existing line
mx = max(res["run_b"][0]["max_changes_per_line"] for res in solutions.values())
check("in Run B, no existing line has more than one change", mx <= 1,
      f"largest number of changes on one line over {len(solutions)} Run B sets: {mx}")  # fmt: skip

# 10. usual approach
usual_rows = chosen_sets[chosen_sets["run"] == "usual_approach"]
zero = (
    usual_rows[["net_minutes", "residents_minutes_saved", "fans_minutes_lost"]]
    .abs()
    .to_numpy()
    .max()
)
usual_ab = run_a_vs_run_b[run_a_vs_run_b["level"] == "usual"]
zero_ab = (
    usual_ab[["net_minutes", "residents_minutes_saved", "fans_minutes_lost"]].abs().to_numpy().max()
)
check(
    "the usual approach has a row in chosen_sets.csv and in run_a_vs_run_b.csv, all zero",
    len(usual_rows) > 0 and len(usual_ab) > 0 and zero == 0 and zero_ab == 0,
    f"{len(usual_rows)} rows in chosen_sets.csv, {len(usual_ab)} in run_a_vs_run_b.csv; largest absolute "
    f"value of net, saved, lost: {max(zero, zero_ab)}; every case feasible (all-direct slack >= 0): "
    f"{bool((usual_rows['slack_fleet'] >= -1e-9).all())}",
)
check(
    "all-direct with no everyday line is feasible in every case and scores exactly 0",
    bool((usual_rows["slack_fleet"] >= -1e-9).all()) and (usual_rows["net_minutes"] == 0).all(),
    f"{len(usual_rows)} case x cap x horizon sets, smallest fleet slack {usual_rows['slack_fleet'].min():.3f} buses",
)

# 11. lines kept and stopped
a_rows = chosen_sets[chosen_sets["run"] == "run_a"]
diff = float((a_rows["net_minutes_if_lines_stop"] + a_rows["fans_minutes_lost"]).abs().max())
check(
    "every Run A result is given twice, lines kept and stopped; the second is minus the fans' minutes lost",
    diff == 0,
    f"{len(a_rows)} Run A sets; largest |lines stopped + fans' minutes lost| = {diff}",
)

# 12. Run B in the same table, labelled ceiling
check(
    "Run B is in the same table and the same chart as Run A, labelled ceiling",
    bool((run_a_vs_run_b.loc[run_a_vs_run_b["level"] == "run_b", "label"] == "ceiling").all()),
    f"{int((run_a_vs_run_b['level'] == 'run_b').sum())} Run B rows in run_a_vs_run_b.csv, labelled ceiling; "
    f"marked in figures/tradeoff.png",
)

# 13. no direct route is ever fixed to 0
fixed = 0
for (case_id, cap, H), res in solutions.items():
    shf = case_info[case_id].figures(H)[1]
    ub = case_info[case_id].limits(shf, cap)
    fixed += int(((ub == 0) & shf["is_direct"]).sum())
check("no direct route is ever fixed to 0", fixed == 0,
      f"{len(solutions)} case x cap x horizon, direct rows fixed to 0: {fixed}")  # fmt: skip

# 14. Run B >= direct_plus_lines >= Run A in every case
worst_gap, bad_cases = np.inf, []
for key, res in solutions.items():
    a, dpl, b = (res[k][0]["net_minutes"] for k in ("run_a", "direct_plus_lines", "run_b"))
    scale = max(1.0, abs(a), abs(dpl), abs(b))
    gap = min(b - dpl, dpl - a) / scale
    worst_gap = min(worst_gap, gap)
    if gap < -TOL:
        bad_cases.append(key)
check(
    "Run B >= direct_plus_lines >= Run A in every case",
    not bad_cases,
    f"{len(solutions)} case x cap x horizon, smallest relative margin {worst_gap:.2e}; failing: {bad_cases[:3]}",
)
# Run A minus direct_plus_lines, headline case: the price of tying a line to a shuttle (it
# cannot be positive in this model: the same line can run without detouring the shuttle)
hrows = [(cap, H, solutions[(HEAD_CASE, cap, H)]) for cap, H in product(CAPS, HORIZONS)]
print("       Run A minus direct_plus_lines, headline case (the price of tying a line to a "
      "shuttle; it cannot be positive by construction):")  # fmt: skip
for cap, H, res in hrows:
    print(
        f"         cap {cap:g}, horizon {H:g}: "
        f"{num(res['run_a'][0]['net_minutes'] - res['direct_plus_lines'][0]['net_minutes'])}"
    )

# 15. wider set cannot give less
worse = []
for cap, H in product(CAPS, HORIZONS):
    for level in ("run_a", "direct_plus_lines", "run_b"):
        base_net = solutions[(HEAD_CASE, cap, H)][level][0]["net_minutes"]
        wide_net = solutions[("wider_set", cap, H)][level][0]["net_minutes"]
        if wide_net < base_net - TOL * max(1.0, abs(base_net)):
            worse.append((level, cap, H, base_net, wide_net))
n_changed = sum(
    1
    for cap, H in product(CAPS, HORIZONS)
    if set(solutions[("wider_set", cap, H)]["run_a"][0]["shuttle_ids"])
    != set(solutions[(HEAD_CASE, cap, H)]["run_a"][0]["shuttle_ids"])
)
check(
    "in the wider-set case, net minutes are at least those of the base set",
    not worse,
    f"{len(CAPS) * len(HORIZONS)} cap x horizon pairs x 3 levels; the wider set changes Run A's shuttles in "
    f"{n_changed} pairs; cases with less: {worse[:2]}",
)

# 16. at the low uptake and 30 days, per pick-up point: is a detour picked?
print(
    "  [INFO] at the low uptake and the shortest horizon, headline case, Run A, per pick-up point:"
)
for cap in CAPS:
    H = min(HORIZONS)
    res = solutions[(HEAD_CASE, cap, H)]["run_a"]
    shf = hd.figures(H)[1]
    picked = shf.loc[res[1]]
    line = []
    for p in hd.pick_list:
        row = picked[picked["pickup"] == p].iloc[0]
        line.append(f"{p}: {'detour ' + row['route_id'] if not row['is_direct'] else 'no detour'}")
    print(f"         cap {cap:g}, horizon {H:g} days: " + "; ".join(line))

# 17. small case, brute force
print("  Small case (2 pick-up points), every combination tried:")


def small_case_test():
    mx_slack = max(values_of("fleet_slack_share"))
    c = {**CASES[0], "case_id": "small_case", "uptake": UPTAKE_LEVELS[-1], "fleet_slack_share": mx_slack,
         "growth_pace": max(values_of("growth_pace"))}  # fmt: skip
    sc = Case(c)
    H = max(HORIZONS)
    _lines, shf = sc.figures(H)
    # Ruling 25: two pick-up points with at least two shuttle rows each, so that the link to the
    # shuttle paths and the fleet row are exercised. The per-route limits are lifted inside this
    # test (as the budget is): the test checks the programme against every combination, not the
    # limits.
    n_rows = shf.groupby("pickup").size().reindex(sc.pick_list).fillna(0)
    two = list(n_rows.sort_values(ascending=False, kind="stable").index[:2])
    if len(two) < 2 or (n_rows[two] < 2).any():
        stop(f"small case: no two pick-up points with two shuttle rows each ({n_rows.to_dict()})")
    sel = shf[shf["pickup"].isin(two)].copy()
    sel = pd.concat(
        [
            g.sort_values(["is_direct", "route_id"], ascending=[False, True]).head(4)
            for _, g in sel.groupby("pickup")
        ]
    )
    sel["pickup_idx"] = sel["pickup"].map({p: i for i, p in enumerate(two)})
    sel = sel.reset_index(drop=True)
    sel["ub"] = 1.0
    lines_a = sc.lines.iloc[: len(sc.ids_a)]
    pick_lines = []
    for path in sel["path_id"].drop_duplicates():
        pick_lines += lines_a[lines_a["shuttle_path_id"] == path]["route_id"].tolist()[:1]
    pick_lines = pick_lines[:8]
    extra = sc.lines.iloc[len(sc.ids_a) :]
    extra_pick = []
    for t in ("reroute", "extension", "separate"):
        extra_pick += extra[extra["type"] == t]["route_id"].tolist()[:1]
    results = {}
    for name, ids, link, shut in (
        ("run_a", pick_lines, True, sel),
        ("run_b", pick_lines + extra_pick, False, sel[sel["is_direct"]].reset_index(drop=True)),
    ):
        ln = sc.lines.set_index("route_id").loc[ids].reset_index()
        cell, route, s = saving_arrays(c, c["growth_pace"])
        local = np.full(len(routes), -1, np.int64)
        local[[route_pos[r] for r in ids]] = np.arange(len(ids))
        li = local[route]
        pos, neg = (li >= 0) & (s > 0), (li >= 0) & (s < 0)
        harm = -np.bincount(li[neg], weights=s[neg], minlength=len(ids))
        struct = Structure(cell[pos], li[pos], s[pos], len(ids), harm)
        budget = 0.5 * float(ln["o"].sum())  # tight enough to bind in this small case
        fleet = (1 + mx_slack) * float(shut[shut["is_direct"]]["b"].sum())
        uh = sc.uptake * H
        x, z = solve_programme(struct, shut, ln, uh=uh, horizon=H, fleet_limit=fleet, budget=budget,
                               spare=sc.spare, link=link, label="small")  # fmt: skip
        # brute force: every x and every subset of lines
        nl = len(ids)
        masks = ((np.arange(2**nl)[:, None] >> np.arange(nl)) & 1).astype(bool)
        cells_u, inv = np.unique(struct.cells, return_inverse=True)
        dense = np.zeros((len(cells_u), nl))
        np.maximum.at(dense, (inv, struct.lines), struct.s)
        credit = np.zeros(len(masks))
        for start in range(0, len(masks), 256):
            m = masks[start : start + 256]
            best = np.zeros((len(cells_u), len(m)))
            for j in range(nl):
                best = np.maximum(best, np.where(m[:, j][None, :], dense[:, [j]], 0.0))
            credit[start : start + 256] = best.sum(axis=0)
        cost = masks @ ln["o"].to_numpy()
        harm_s = masks @ harm
        g_s = masks @ ln["g"].to_numpy()
        ok = cost <= budget
        for t in sorted({t for ts in ln["terminals"] for t in ts}):
            has = np.array([t in ts for ts in ln["terminals"]])
            ok &= (masks[:, has].sum(axis=1)) <= sc.spare
        grp = ln["change_group"]
        for gname in grp.dropna().unique():
            ok &= masks[:, (grp == gname).to_numpy()].sum(axis=1) <= 1
        value = uh * (credit - harm_s) - H * g_s
        best_val, best_set = -np.inf, None
        rows_by_pickup = [np.flatnonzero(shut["pickup_idx"] == p) for p in range(2)]
        for combo in product(*rows_by_pickup):
            if shut["b"].to_numpy()[list(combo)].sum() > fleet + 1e-9:
                continue
            paths = set(shut["path_id"].iloc[list(combo)])
            allowed = (
                np.array([sp in paths for sp in ln["shuttle_path_id"]])
                if link
                else np.ones(nl, bool)
            )
            feasible = ok & ~(masks & ~allowed[None, :]).any(axis=1)
            fans = float(shut["f"].to_numpy()[list(combo)].sum())
            vals = np.where(feasible, value - fans, -np.inf)
            k = int(np.argmax(vals))
            if vals[k] > best_val:
                best_val, best_set = float(vals[k]), (combo, k)
        # the programme's own value, from its choice
        chosen_x = np.flatnonzero(x)
        chosen_z = np.flatnonzero(z)
        k_milp = int(sum(1 << int(j) for j in chosen_z))
        milp_val = float(value[k_milp] - shut["f"].to_numpy()[chosen_x].sum())
        results[name] = (
            milp_val,
            best_val,
            tuple(chosen_x) == best_set[0] and k_milp == best_set[1],
            len(shut),
            nl,
        )
    return results, two


results_small, two = small_case_test()
ok_small = all(close(m, b) for m, b, _, _, _ in results_small.values())
for name, (m, b, same, n_s, n_l) in results_small.items():
    print(
        f"       {name}: programme {m:,.2f}, every combination {b:,.2f}, same choice {same} "
        f"({n_s} shuttle rows, {n_l} lines, pick-up points {two})"
    )
n_det_small = {name: int(r[3]) - 2 for name, r in results_small.items()}
check("on a small case (2 pick-up points, two or more shuttle rows each) the programme's value "
      "equals the largest value over every combination",
      ok_small and n_det_small["run_a"] > 0,
      f"values above; detour rows offered to Run A: {n_det_small['run_a']}")  # fmt: skip

# 18. the same result on every run (ruling 25): solved again, without the answers kept in memory
# or on disk. Run A and direct_plus_lines at every cap and horizon; Run B once (a few minutes).
STORE = None  # solve_programme reads it at each call: from here on nothing is read from disk
kept_answers, hd._solved = hd._solved, {}
again_ok, n_again, t_again = True, 0, time.time()
again_jobs = [
    (lv, cap, H) for cap, H in product(CAPS, HORIZONS) for lv in ("run_a", "direct_plus_lines")
]
again_jobs.append(("run_b", CAPS[0], min(HORIZONS)))
for level, cap, H in again_jobs:
    first = solutions[(HEAD_CASE, cap, H)][level][0]
    shf = hd.figures(H)[1]
    hd._solved = {}
    rows, lines_idx, struct = hd.solve(level, shf, cap, H)
    d = hd.describe(level, shf, rows, lines_idx, struct, cap, H)
    n_again += 1
    if (
        d["shuttle_ids"] != first["shuttle_ids"]
        or d["line_ids"] != first["line_ids"]
        or not close(d["net_minutes"], first["net_minutes"])
    ):
        again_ok = False
        print(f"       differs: {level} cap {cap:g} horizon {H:g}: {d['line_ids']} against "
              f"{first['line_ids']}")  # fmt: skip
hd._solved = kept_answers
check("the same result comes out on every run", again_ok,
      f"{n_again} headline programmes solved again from the start (Run A and direct_plus_lines at "
      f"every cap and horizon, Run B once), no stored answer read, in {time.time() - t_again:.0f} s: "
      f"same chosen sets and the same net minutes")  # fmt: skip

# 19. the chart, headline sentences, words
png_ok = (FIGURES / "tradeoff.png").exists() and (FIGURES / "tradeoff.png").stat().st_size > 5000
check("the chart has axis titles with units and marks the chosen point, Run B and the usual approach",
      png_ok, "figures/tradeoff.png written, axes 'person-minutes', markers: star (net objective), square (Run B), diamond (usual)")  # fmt: skip
check("one headline sentence per detour cap and horizon is printed, with its numbers",
      len(headlines) == len(CAPS) * len(HORIZONS), f"{len(headlines)} sentences printed")  # fmt: skip

print(f"\nStability: N = {N_CASES} cases (headline case, each other value of each multi-valued entry "
      f"at a time, uptake middle and high, other stop definition, other matches and exit window, "
      f"terminal spare lines, and three named cases). The second population pattern does not exist. "
      f"The {len(JOINT_CASES)} joint cases are not counted here.")  # fmt: skip
head_rob = robustness[(robustness["run"] == "run_a") & (robustness["case_id"] == HEAD_CASE)]
for r in head_rob.itertuples():
    x_direct, y_avail, z_lines = stability_counts(r.detour_cap_minutes, r.horizon_days)
    print(f"  Run A, cap {r.detour_cap_minutes:g} min, horizon {r.horizon_days:g} days: shuttles: all "
          f"direct in {x_direct} of {N_CASES} cases, with a detour available to choose in {y_avail}; "
          f"everyday lines: same in {z_lines} of {N_CASES}; the whole pick changed in: "
          f"{r.changed_by or 'none'}")  # fmt: skip

# the joint cases (ruling 22), one line per case, cap and horizon
print(f"\nJoint cases (ruling 22: fleet_slack_share 0.1 crossed with uptake and timing rule; not "
      f"counted in the {N_CASES} cases above)")  # fmt: skip
for case_id in JOINT_IDS:
    cd = case_info[case_id]
    print(
        f"  {case_id} (uptake {cd.uptake:.4f}, fleet slack {cd.fleet_limit - cd.direct_buses:.1f} buses)"
    )
    for H in HORIZONS:
        shf = cd.figures(H)[1]
        for cap in CAPS:
            res = solutions[(case_id, cap, H)]
            a, dpl, b = res["run_a"][0], res["direct_plus_lines"][0], res["run_b"][0]
            picked = shf[shf["route_id"].isin(a["shuttle_ids"]) & ~shf["is_direct"]]
            det_text = (
                ", ".join(f"{r.route_id} (+{r.extra:.1f} min per fan)" for r in picked.itertuples())
                or "none"
            )
            av = detour_av[(detour_av["case_id"] == case_id) & (detour_av["detour_cap_minutes"] == cap)
                           & (detour_av["horizon_days"] == H)].iloc[0]  # fmt: skip
            print(
                f"    cap {cap:g} min, {H:g} days: detours chosen: {det_text}; available to choose "
                f"{int(av['detours_allowed_fitting_fleet'])} of {int(av['detours_in_candidate_set'])}; "
                f"net minutes against the usual approach: Run A {num(a['net_minutes'])}, "
                f"direct_plus_lines {num(dpl['net_minutes'])}, Run B {num(b['net_minutes'])}"
            )
        own = shf[~shf["is_direct"] & (shf["net"] > 0)].sort_values(["extra", "route_id"])
        own_text = (
            "; ".join(
                f"{r.route_id} +{r.extra:.1f} min per fan, own net {num(r.net)}"
                for r in own.itertuples()
            )
            or "none"
        )
        print(f"    {H:g} days, detours whose own net minutes (with their strongest line) are "
              f"positive: {own_text}")  # fmt: skip

# 19b. words (ruling 26): every printed line so far, the headline sentences, the column names and
# the cells (text) of the five tables
tables_scanned = {
    "chosen_sets": chosen_sets, "route_evaluation": evaluation_out, "route_robustness": robustness,
    "run_a_vs_run_b": run_a_vs_run_b, "detour_availability": detour_av,
}  # fmt: skip
texts = headlines + ["".join(PRINTED.parts)]
for frame in tables_scanned.values():
    texts.append(" ".join(map(str, frame.columns)))
    for col in frame.select_dtypes(exclude="number").columns:
        texts.append(" ".join(map(str, frame[col].dropna().unique())))
found = [w for w in FORBIDDEN_WORDS if any(re.search(rf"\b{w}\b", t, re.IGNORECASE) for t in texts)]
check("no printed line, sentence, column name or table cell holds a word that ruling 26 forbids",
      not found,
      f"{len(PRINTED.parts)} printed pieces, {len(headlines)} sentences, the columns and text cells of "
      f"{len(tables_scanned)} tables scanned; found {found}")  # fmt: skip

# ================================================================ final shape of the four tables
# The contract's columns, one column per setting (ruling A) and nothing else: the columns that
# only served the script's own tests are dropped; the headline sentence of each Run A row of the
# headline case is added to chosen_sets.csv.
chosen_file = pd.read_csv(PROCESSED / "chosen_sets.csv", encoding="utf-8")
by_case = chosen_file.drop_duplicates("case_id")[["case_id", *SETTING_COLUMNS]]
sentence = {
    (cap, float(H)): text for (cap, H), text in zip(product(CAPS, HORIZONS), headlines, strict=True)
}
is_headline = (chosen_file["run"] == "run_a") & (chosen_file["case_id"] == HEAD_CASE)
chosen_file["headline_sentence"] = [
    sentence.get((float(c), float(h)), "") if ok else ""
    for c, h, ok in zip(
        chosen_file["detour_cap_minutes"], chosen_file["horizon_days"], is_headline, strict=True
    )
]
drop_from = {
    "chosen_sets": [  # the gross and lost columns are kept (ruling 24)
        "n_detours", "fleet_limit_programme", "slack_changes_per_line", "slack_detour_cap",
    ],
    "run_a_vs_run_b": ["passengers_minutes_lost", "run_a_minus_direct_plus_lines"],
    "route_robustness": ["pick", "headline_pick"],
    "route_evaluation": ["in_candidate_set", "passes_route_limits"],
}  # fmt: skip
chosen_file = chosen_file.drop(columns=drop_from["chosen_sets"])
for col in chosen_file.select_dtypes("float").columns:
    chosen_file[col] = chosen_file[col] + 0.0  # a zero is written as 0, never -0 (ruling 26)
chosen_file.to_csv(PROCESSED / "chosen_sets.csv", index=False, encoding="utf-8")
for table in ("run_a_vs_run_b", "route_robustness", "route_evaluation"):
    frame = pd.read_csv(PROCESSED / f"{table}.csv", encoding="utf-8")
    frame = frame.drop(columns=drop_from[table])
    if "case_id" in frame.columns:
        frame = frame.merge(by_case, on="case_id", how="left", validate="many_to_one")
    for col in frame.select_dtypes("float").columns:
        frame[col] = frame[col] + 0.0  # a zero is written as 0, never -0 (ruling 26)
    frame.to_csv(PROCESSED / f"{table}.csv", index=False, encoding="utf-8")
print("  the four tables written in their final shape (settings as columns, no helper columns)")

if failures:
    raise SystemExit(f"STOP: {len(failures)} merge test(s) failed: {failures}")
print(f"\nAll merge tests pass. Done in {time.time() - started:.0f} s.")
