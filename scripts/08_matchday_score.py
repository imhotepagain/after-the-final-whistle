"""Match-day score of every shuttle candidate: what it costs fans, buses and stadium load.

Reads   data/processed/routes.parquet   from 07_routes.py: rows of type "shuttle" only
        data/processed/detour_paths_by_rule.parquet   from 07b_detour_paths.py: the fastest
                                        streets of each detour under each main-road timing rule
        config/tangier.yaml             stadium capacity, the pick-up points and their groups
        config/assumptions.yaml         the match-day entries named below
Writes  data/processed/matchday_scores.parquet
        one row per shuttle route and per combination of the match-day assumptions. The key is
        route_id + shuttle_share, origin_split (its name), bus_speed_matchday_kmh,
        bus_speed_main_road_kmh (a number; 0 = one speed on every street, the "null" of the
        settings), matches_in_tangier, postmatch_exit_minutes. Then, per fan, bus and stadium:
        fans_on_route, extra_min_in, extra_min_out, fan_minutes_lost, buses_pre_match,
        buses_post_match, stadium_buses_per_hour, fans_per_hour_capacity, clearance_minutes,
        extra_bus_km_per_match. There is no set_id: one column per assumption the script reads.
        path_rule says which streets the route drives in the case: "stored" (the path of
        routes.parquet) or the rule of the path of detour_paths_by_rule.parquet.

How each number is worked out (docs/plan.md section 6, ticket 11 and the rulings of 8 Dec 2026,
route_amendments.md section C, including the addition of 20:52)

* Fans starting at a pick-up point = stadium capacity x share filled x shuttle share x the
  origin_split share of the pick-up point's origin_group, divided equally among the pick-up
  points of that group. The equal division is an ASSUMPTION: no source gives the split inside
  a group.
* Minutes are re-timed from the kilometres stored with each path: the way in from
  km_by_road_type, the way out from km_by_road_type_out. When bus_speed_main_road_kmh is
  above 0, km on motorway, trunk, primary and secondary roads (and their links) run at that
  speed and every other km at bus_speed_matchday_kmh; when it is 0 every km runs at
  bus_speed_matchday_kmh.
* The streets of a detour in a case (change of 14 Dec 2026, after the audits of ticket 11,
  finding 5, and of the route text, finding 9): a detour keeps its pick-up point and its
  via-points, in their order. Its streets are the fastest of the paths we hold through them:
  the path of routes.parquet (fastest at one speed on every street) and the paths of
  detour_paths_by_rule.parquet (fastest with main roads timed faster, one per match-day speed).
  The one with the shortest trip as the pattern runs it (way in for "in_only", way in + way out
  for "both_ways") under the case's speeds is driven; ties go to the path of routes.parquet.
  This is how the direct route of a case is already picked. Before this change a detour kept
  the path of routes.parquet in every case, so with main roads timed faster its extra minutes
  were an upper bound. A path whose way in, or own way out, drives a street piece twice in the
  same direction is not used (the rule of 07_routes.py); that detour drives the fastest of the
  other paths held and its extra minutes stay an upper bound. With one speed on every street nothing changes.
* The direct route of a pick-up point in a case: ticket 10 stores one `direct` row per timing
  rule (direct_rule uniform, main_road_11, main_road_15, the last two only when they differ).
  In each case the direct route is the direct row with the shortest round trip (way in + way
  out) re-timed under the case's speeds; ties go to uniform, then main_road_11, then
  main_road_15, then route_id. Ticket 13 picks it the same way. Every route's extra minutes are
  measured against it, so a detour is never compared with a slower direct path than the city
  would run. The other direct rows of the pick-up point are scored like any path: their extra
  minutes against that direct route are kept as they are.
* Round trip = way in + way out as the pattern runs them + a layover at each end. A shuttle run
  "in_only" comes back on the direct route of the case.
* Peak flow before the match = fans / arrival window; after = fans / exit window. Buses needed =
  peak flow x round trip in hours / bus capacity, for each peak. Buses stay fractional.
* Extra minutes per fan: way in = route - direct route; way out = the same for a route that
  runs its own path back ("both_ways", and the direct rows), 0 for "in_only". Nothing is
  clipped: a negative value stops the script (merge test 6).
* Fans' minutes lost = matches x fans x (extra in + extra out). The direct route = 0.
* Buses per hour at the stadium = the larger of the two peak flows / bus capacity.
* Hourly capacity = buses after the match x bus capacity / round trip in hours. Time to clear =
  fans / hourly capacity. By construction this equals the exit window for every route, which is
  why it cannot tell a detour from a direct route (audit, finding 9). It is kept because the
  ticket asks for it.
* Extra bus-km per match = (route km - direct route km) x trips, for each direction the route
  runs its own path: a trip is a full bus of fans, so trips = fans / bus capacity. With main
  roads timed faster the direct route of the case is the fastest, not the shortest, path, and
  a detour can be shorter than it; such a km difference is counted as 0, never credited (the
  cautious side: it never makes a detour cheaper). The rows concerned are printed. Buses
  running empty back to the pick-up point are not counted: the figure is reported, it never
  enters the programme.
"""

import json
import time

import numpy as np
import pandas as pd

from common import PROCESSED, load_config

started = time.time()
tangier = load_config("tangier")
assumptions = load_config("assumptions")

# Road types that run at the main-road speed (ruling of 8 Dec 2026: motorway, trunk, primary,
# secondary and their links).
MAIN_ROAD_TYPES = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
}
# Tie order of the direct rows of one pick-up point (route_amendments.md section C, 20:52).
DIRECT_RULE_ORDER = {"uniform": 0, "main_road_11": 1, "main_road_15": 2}
KEY = [
    "shuttle_share",
    "origin_split",
    "bus_speed_matchday_kmh",
    "bus_speed_main_road_kmh",
    "matches_in_tangier",
    "postmatch_exit_minutes",
]
OUTPUT_COLUMNS = [
    "fans_on_route",
    "extra_min_in",
    "extra_min_out",
    "fan_minutes_lost",
    "buses_pre_match",
    "buses_post_match",
    "stadium_buses_per_hour",
    "fans_per_hour_capacity",
    "clearance_minutes",
    "extra_bus_km_per_match",
]
TOLERANCE_PCT = 1.0  # ticket 11: the hand-worked route must agree to within 1%
EPS = 1e-9  # floating-point zero


def need(condition: bool, message: str) -> None:
    """Merge-test helper: stop the script with a clear message when a test fails."""
    if not condition:
        raise SystemExit(f"STOP: {message}")


def entry(name: str) -> dict:
    need(name in assumptions, f"config/assumptions.yaml has no entry called {name}")
    return assumptions[name]


def single(name: str) -> float:
    """The one value of a fixed entry."""
    values = entry(name)["values"]
    need(len(values) == 1, f"{name} must have exactly one value here, it has {values}")
    return values[0]


def all_values(name: str) -> list:
    """The main values of an entry, then its `alternatives` (entries of ticket 03)."""
    found = list(entry(name)["values"])
    for other in entry(name).get("alternatives", []):
        if other not in found:
            found.append(other)
    return found


# ---------------------------------------------------------------- 1. settings
capacity = float(tangier["stadium_capacity"]["value"])
filled = float(single("fans_share_of_capacity"))
arrival_hours = float(single("arrival_window_hours"))
bus_capacity = float(single("bus_capacity"))
layover = float(single("layover_minutes"))
dropoff_per_hour = float(single("stadium_dropoff_buses_per_hour"))
fleet_matchday = float(single("fleet_available_matchday"))
max_clearance = float(single("max_clearance_minutes"))
max_speed = max(entry("bus_speed_matchday_kmh")["values"])

pickups = tangier["anchors"]["pickup_points"]
group_of = {key: point["origin_group"] for key, point in pickups.items()}
points_in_group = pd.Series(group_of).value_counts().to_dict()

splits = {}
for option in entry("origin_split")["values"]:
    shares = {g: float(s) for g, s in option.items() if g != "name"}
    need(
        abs(sum(shares.values()) - 1) < 1e-9, f"origin_split {option['name']} does not add up to 1"
    )
    need(
        set(shares) == set(points_in_group),
        f"origin_split {option['name']} has groups {sorted(shares)}, but the pick-up points "
        f"have {sorted(points_in_group)}",
    )
    splits[option["name"]] = shares
splits_long = pd.DataFrame(
    [
        {"origin_split": name, "origin_group": group, "split_share": share}
        for name, shares in splits.items()
        for group, share in shares.items()
    ]
)

# One row per combination of the assumptions this script reads; the two entries of ticket 03
# also carry `alternatives`, which are combined like the other values.
cases = pd.DataFrame(
    [
        {
            "shuttle_share": float(s),
            "origin_split": split,
            "bus_speed_matchday_kmh": float(speed),
            "bus_speed_main_road_kmh": float(main or 0),  # null in the settings = 0 here
            "matches_in_tangier": int(matches),
            "postmatch_exit_minutes": float(exit_minutes),
        }
        for s in entry("shuttle_share")["values"]
        for split in splits
        for speed in entry("bus_speed_matchday_kmh")["values"]
        for main in entry("bus_speed_main_road_kmh")["values"]
        for matches in all_values("matches_in_tangier")
        for exit_minutes in all_values("postmatch_exit_minutes")
    ]
)
cases.insert(0, "case_id", np.arange(len(cases)))
print(f"{len(cases)} combinations of the match-day assumptions:")
for name in KEY:
    print(f"  {name}: {sorted(cases[name].unique().tolist(), key=str)}")
print("Assumption: fans at a pick-up point = capacity x share filled x shuttle share x the")
print("  origin_split share of its group / the number of pick-up points of that group.")

# ---------------------------------------------------------------- 2. the shuttle routes
route_columns = [
    "route_id",
    "type",
    "pickup",
    "pattern",
    "path_id",
    "direct_rule",
    "length_km",
    "minutes_in",
    "minutes_out",
    "extra_minutes_in",
    "extra_minutes_out",
    "km_by_road_type",
    "km_by_road_type_out",
    "wider_only",
    "speed_kmh",
]
all_routes = pd.read_parquet(PROCESSED / "routes.parquet", columns=route_columns)
routes = all_routes[all_routes["type"] == "shuttle"].reset_index(drop=True)
print(f"routes.parquet: {len(all_routes)} rows, {len(routes)} of type shuttle")
need(len(routes) > 0, "routes.parquet has no row of type 'shuttle'")
need(routes["route_id"].is_unique, "route_id repeats in routes.parquet")
need(
    set(routes["pattern"]) <= {"direct", "in_only", "both_ways"},
    f"unknown pattern values {sorted(set(routes['pattern']))}",
)
need(set(routes["pickup"]) <= set(pickups), "a shuttle has a pick-up point not in tangier.yaml")
need(
    routes["speed_kmh"].eq(max_speed).all(),
    f"routes.parquet minutes are timed at {sorted(routes['speed_kmh'].unique())} km/h; the rulings "
    f"say the largest bus_speed_matchday_kmh, {max_speed}",
)
is_direct_row = routes["pattern"] == "direct"
need(
    routes.loc[is_direct_row, "direct_rule"].isin(list(DIRECT_RULE_ORDER)).all(),
    "a direct row has a direct_rule outside uniform / main_road_11 / main_road_15",
)
need(
    routes.loc[~is_direct_row, "direct_rule"].isna().all(),
    "a detour row carries a direct_rule",
)
uniform_rows = routes[is_direct_row & (routes["direct_rule"] == "uniform")]
need(
    sorted(uniform_rows["pickup"]) == sorted(pickups),
    "every pick-up point needs exactly one direct row with direct_rule 'uniform'; found "
    f"{uniform_rows['pickup'].value_counts().to_dict()} for {sorted(pickups)}",
)
need(
    not routes[is_direct_row].duplicated(["pickup", "direct_rule"]).any(),
    "a pick-up point has two direct rows with the same direct_rule",
)
detours = routes[~is_direct_row]
rules_count = routes.loc[is_direct_row, "direct_rule"].value_counts().to_dict()
print(
    f"{int(is_direct_row.sum())} direct rows ({rules_count}), "
    f"{(routes['pattern'] == 'in_only').sum()} in_only and "
    f"{(routes['pattern'] == 'both_ways').sum()} both_ways detours, "
    f"{int(routes['wider_only'].sum())} only in the wider set"
)
paths = detours.groupby("path_id")["pattern"].agg(lambda s: tuple(sorted(s)))
need(
    paths.isin([("in_only",), ("both_ways",), ("both_ways", "in_only")]).all(),
    "a path_id has the same pattern twice",
)

# Road-type mix of the way in and of the way out.
for leg, column in (("in", "km_by_road_type"), ("out", "km_by_road_type_out")):
    mix = [json.loads(text) for text in routes[column]]
    routes[f"km_{leg}"] = [sum(m.values()) for m in mix]
    routes[f"km_{leg}_main"] = [sum(v for k, v in m.items() if k in MAIN_ROAD_TYPES) for m in mix]
need(
    ((routes["km_in"] - routes["length_km"]).abs() <= 0.01 * routes["length_km"] + 1e-9).all(),
    "km_by_road_type does not add up to length_km (to within 1%) for some route",
)
stored_km_out = routes["minutes_out"] * routes["speed_kmh"] / 60
need(
    ((routes["km_out"] - stored_km_out).abs() <= 0.01 * stored_km_out + 1e-9).all(),
    "km_by_road_type_out does not add up to minutes_out x speed_kmh / 60 (to within 1%)",
)
# Input check: no detour is shorter than the direct path at one speed (the shortest path).
uniform_km = routes[is_direct_row & (routes["direct_rule"] == "uniform")].set_index("pickup")
shortest_in = routes["pickup"].map(uniform_km["km_in"])
need(
    (routes["km_in"] - shortest_in > -1e-6).all(),
    "a route is shorter on the way in than the direct path at one speed, which is the shortest",
)
# The paths of 07b_detour_paths.py: the fastest streets of each detour under each main-road rule.
ALT_FILE = PROCESSED / "detour_paths_by_rule.parquet"
if not ALT_FILE.exists():
    raise SystemExit(f"{ALT_FILE} is missing: run scripts/07b_detour_paths.py first")
alt_paths = pd.read_parquet(ALT_FILE)
need(
    set(alt_paths["route_id"]) == set(detours["route_id"]),
    "detour_paths_by_rule.parquet does not hold exactly the detours of routes.parquet",
)
ALT_RULES = sorted(alt_paths["timing_rule"].unique(), key=lambda r: DIRECT_RULE_ORDER.get(r, 9))
need(
    set(ALT_RULES) <= set(DIRECT_RULE_ORDER) - {"uniform"},
    f"detour_paths_by_rule.parquet has timing rules {ALT_RULES} outside ticket 10's names",
)
ALT_COLUMNS = []
for rule in ALT_RULES:
    part = alt_paths[(alt_paths["timing_rule"] == rule) & ~alt_paths["drives_street_twice"]]
    part = part.set_index("route_id")
    for leg, column in (("in", "km_by_road_type"), ("out", "km_by_road_type_out")):
        mix = part[column].map(json.loads)
        routes[f"km_{leg}_{rule}"] = routes["route_id"].map(mix.map(lambda m: sum(m.values())))
        routes[f"km_{leg}_main_{rule}"] = routes["route_id"].map(
            mix.map(lambda m: sum(v for k, v in m.items() if k in MAIN_ROAD_TYPES))
        )
        ALT_COLUMNS += [f"km_{leg}_{rule}", f"km_{leg}_main_{rule}"]
print(
    f"detour_paths_by_rule.parquet: {len(alt_paths)} rows; "
    + "; ".join(
        f"{rule}: {int(routes[f'km_in_{rule}'].notna().sum())} of {len(detours)} detours have a "
        "path to use"
        for rule in ALT_RULES
    )
)
routes["rule_order"] = routes["direct_rule"].map(DIRECT_RULE_ORDER).fillna(9)
routes["origin_group"] = routes["pickup"].map(group_of)
routes["group_points"] = routes["origin_group"].map(points_in_group)

# ---------------------------------------------------------------- 3. the scores


def retime(km_main, km_total, speed, main_speed):
    """Minutes for km_total, of which km_main run at main_speed when it is above 0."""
    fast = np.where(main_speed > 0, main_speed, speed)
    return 60 * (km_main / fast + (km_total - km_main) / speed)


def score(routes: pd.DataFrame, cases: pd.DataFrame, bus_capacity: float) -> pd.DataFrame:
    """One row per route and case. `bus_capacity` is a parameter so the tests can change it."""
    t = routes.merge(cases, how="cross").merge(splits_long, on=["origin_split", "origin_group"])
    speed, fast = t["bus_speed_matchday_kmh"], t["bus_speed_main_road_kmh"]
    t["min_in"] = retime(t["km_in_main"], t["km_in"], speed, fast)
    t["min_out"] = retime(t["km_out_main"], t["km_out"], speed, fast)
    # The streets a detour drives in the case: the fastest of the paths we hold through its
    # via-points (see the docstring); ties stay on the path of routes.parquet.
    t["path_rule"] = "stored"
    both = (t["pattern"] == "both_ways").to_numpy()
    for rule in [r for r in ALT_RULES if f"km_in_{r}" in t.columns]:
        alt_in = retime(t[f"km_in_main_{rule}"], t[f"km_in_{rule}"], speed, fast)
        alt_out = retime(t[f"km_out_main_{rule}"], t[f"km_out_{rule}"], speed, fast)
        now = t["min_in"] + np.where(both, t["min_out"], 0.0)
        new = alt_in + np.where(both, alt_out, 0.0)
        better = (t[f"km_in_{rule}"].notna() & (new < now - EPS)).to_numpy()
        for column, value in (
            ("min_in", alt_in),
            ("min_out", alt_out),
            ("km_in", t[f"km_in_{rule}"]),
            ("km_out", t[f"km_out_{rule}"]),
        ):
            t[column] = np.where(better, value, t[column])
        t["path_rule"] = np.where(better, rule, t["path_rule"])

    # The direct route of each pick-up point in each case: the fastest direct round trip.
    d = t[t["pattern"] == "direct"].assign(round_trip=lambda x: x["min_in"] + x["min_out"])
    d = d.sort_values(["case_id", "pickup", "round_trip", "rule_order", "route_id"])
    ref = d.drop_duplicates(["case_id", "pickup"])[
        ["case_id", "pickup", "route_id", "min_in", "min_out", "km_in", "km_out"]
    ].rename(
        columns={
            "route_id": "ref_route_id",
            "min_in": "ref_min_in",
            "min_out": "ref_min_out",
            "km_in": "ref_km_in",
            "km_out": "ref_km_out",
        }
    )
    t = t.merge(ref, on=["case_id", "pickup"], how="left")
    t["is_reference"] = t["route_id"] == t["ref_route_id"]

    own_way_back = t["pattern"] != "in_only"  # both_ways and the direct rows run their own path
    # An in_only shuttle comes back on the direct route of the case.
    t["min_out"] = np.where(own_way_back, t["min_out"], t["ref_min_out"])
    t["extra_min_in"] = t["min_in"] - t["ref_min_in"]
    t["extra_min_out"] = np.where(own_way_back, t["min_out"] - t["ref_min_out"], 0.0)
    t["fans_on_route"] = (
        capacity * filled * t["shuttle_share"] * t["split_share"] / t["group_points"]
    )
    t["fan_minutes_lost"] = (
        t["matches_in_tangier"] * t["fans_on_route"] * (t["extra_min_in"] + t["extra_min_out"])
    )
    round_trip_hours = (t["min_in"] + t["min_out"] + 2 * layover) / 60
    flow_before = t["fans_on_route"] / arrival_hours
    flow_after = t["fans_on_route"] / (t["postmatch_exit_minutes"] / 60)
    t["round_trip_hours"] = round_trip_hours
    t["buses_pre_match"] = flow_before * round_trip_hours / bus_capacity
    t["buses_post_match"] = flow_after * round_trip_hours / bus_capacity
    t["stadium_buses_per_hour"] = np.maximum(flow_before, flow_after) / bus_capacity
    t["fans_per_hour_capacity"] = t["buses_post_match"] * bus_capacity / round_trip_hours
    t["clearance_minutes"] = 60 * t["fans_on_route"] / t["fans_per_hour_capacity"]
    t["raw_extra_km"] = (t["km_in"] - t["ref_km_in"]) + np.where(
        own_way_back, t["km_out"] - t["ref_km_out"], 0.0
    )
    t["extra_km_in"] = (t["km_in"] - t["ref_km_in"]).clip(lower=0)
    t["extra_km_out"] = np.where(own_way_back, (t["km_out"] - t["ref_km_out"]).clip(lower=0), 0.0)
    t["extra_bus_km_per_match"] = (
        (t["extra_km_in"] + t["extra_km_out"]) * t["fans_on_route"] / bus_capacity
    )
    return t


table = score(routes, cases, bus_capacity)
rows = len(routes) * len(cases)
print(f"{len(routes)} shuttle routes x {len(cases)} combinations = {rows} rows")

refs = table[table["is_reference"]].drop_duplicates(
    ["pickup", "bus_speed_matchday_kmh", "bus_speed_main_road_kmh"]
)
print("Direct route of each pick-up point (fastest re-timed round trip), by timing rule:")
for (v, main), part in refs.groupby(["bus_speed_matchday_kmh", "bus_speed_main_road_kmh"]):
    rules = part.set_index("pickup")["route_id"].map(routes.set_index("route_id")["direct_rule"])
    print(f"  {v:g} km/h, main roads {main:g}: {rules.value_counts().to_dict()}")

shorter = table[(table["pattern"] != "direct") & (table["raw_extra_km"] < -1e-9)]
print(
    f"Detours shorter than the direct route of their case (extra km counted as 0): "
    f"{shorter['route_id'].nunique()} routes in {len(shorter)} rows"
    + (
        f", {sorted(shorter['route_id'].unique())}, at main-road speeds "
        f"{sorted(float(v) for v in shorter['bus_speed_main_road_kmh'].unique())} km/h, the lowest "
        f"{shorter['raw_extra_km'].min():.2f} km per bus trip"
        if len(shorter)
        else ""
    )
)

scores = table[["route_id"] + KEY + OUTPUT_COLUMNS + ["path_rule"]].sort_values(["route_id"] + KEY)
scores = scores.reset_index(drop=True)

# ---------------------------------------------------------------- 4. merge tests
print("\nMERGE TESTS")

# Stored table against re-timing at the speed the table was timed with (a check of the input).
uniform = score(
    routes,
    cases.assign(bus_speed_matchday_kmh=max_speed, bus_speed_main_road_kmh=0.0)
    .drop_duplicates("origin_split")
    .head(1),
    bus_capacity,
)
gap_in = (uniform["min_in"] - uniform["minutes_in"]).abs() / uniform["minutes_in"] * 100
gap_out = (uniform["min_out"] - uniform["minutes_out"]).abs() / uniform["minutes_out"] * 100
need(
    max(gap_in.max(), gap_out.max()) <= TOLERANCE_PCT,
    f"re-timing at {max_speed} km/h differs from routes.parquet by {gap_in.max():.2f}% (in), "
    f"{gap_out.max():.2f}% (out)",
)
gap_extra = (uniform["extra_min_in"] - uniform["extra_minutes_in"]).abs()
own = uniform["pattern"] != "in_only"
gap_extra_out = (uniform.loc[own, "extra_min_out"] - uniform.loc[own, "extra_minutes_out"]).abs()
need(
    max(gap_extra.max(), gap_extra_out.max()) <= 0.1,
    f"extra minutes differ from routes.parquet at {max_speed} km/h: in {gap_extra.max():.2f}, "
    f"out {gap_extra_out.max():.2f} min",
)
print(
    f"[ok] input check: re-timed at {max_speed} km/h vs routes.parquet, largest gap "
    f"{gap_in.max():.3f}% in, {gap_out.max():.3f}% out; extra minutes in "
    f"{gap_extra.max():.3f} min, out {gap_extra_out.max():.3f} min"
)

# 1. One route worked out by hand with the middle assumptions, the script agrees within 1%.


def middle(values):
    return values[(len(values) - 1) // 2]


mid = {
    "shuttle_share": middle(entry("shuttle_share")["values"]),
    "origin_split": middle(list(splits)),
    "bus_speed_matchday_kmh": middle(entry("bus_speed_matchday_kmh")["values"]),
    "matches_in_tangier": entry("matches_in_tangier")["values"][0],
    "postmatch_exit_minutes": entry("postmatch_exit_minutes")["values"][0],
}
both_ways = routes[routes["pattern"] == "both_ways"].sort_values("length_km")
hand_route = both_ways.iloc[len(both_ways) // 2] if len(both_ways) else routes.iloc[0]
hand_directs = routes[(routes["pattern"] == "direct") & (routes["pickup"] == hand_route["pickup"])]


def minutes_by_hand(mix_json, v, main):
    """Minutes of one leg, written out step by step (v = speed, main = main-road speed)."""
    km = json.loads(mix_json)
    total = sum(km.values())
    fast_km = sum(x for k, x in km.items() if k in MAIN_ROAD_TYPES)
    if main > 0:
        return 60 * fast_km / main + 60 * (total - fast_km) / v
    return 60 * total / v


print(f"\nBy hand: {hand_route['route_id']} ({hand_route['pattern']}), middle assumptions {mid}")
worst_overall = 0.0
for main in entry("bus_speed_main_road_kmh")["values"]:
    main = float(main or 0)
    v = mid["bus_speed_matchday_kmh"]

    # the direct route: the direct row of the pick-up point with the shortest round trip
    best = None
    for _, row in hand_directs.iterrows():
        d_in = minutes_by_hand(row["km_by_road_type"], v, main)
        d_out = minutes_by_hand(row["km_by_road_type_out"], v, main)
        rank = (d_in + d_out, DIRECT_RULE_ORDER[row["direct_rule"]], row["route_id"])
        if best is None or rank < best[0]:
            best = (rank, d_in, d_out, row)
    _, dmi, dmo, drow = best
    # the streets of the detour: the path of routes.parquet or one of 07b_detour_paths.py,
    # whichever gives the shortest trip as the pattern runs it; ties stay on the first
    options = [("stored", hand_route["km_by_road_type"], hand_route["km_by_road_type_out"])]
    for _, alt in alt_paths[alt_paths["route_id"] == hand_route["route_id"]].iterrows():
        if not alt["drives_street_twice"]:
            options.append((alt["timing_rule"], alt["km_by_road_type"], alt["km_by_road_type_out"]))
    options.sort(key=lambda o: DIRECT_RULE_ORDER.get(o[0], -1))
    hand_path, hand_trip = None, None
    for name, mix_in, mix_out in options:
        trip = minutes_by_hand(mix_in, v, main)
        if hand_route["pattern"] == "both_ways":
            trip += minutes_by_hand(mix_out, v, main)
        if hand_trip is None or trip < hand_trip - EPS:
            hand_path, hand_trip = (name, mix_in, mix_out), trip
    mi = minutes_by_hand(hand_path[1], v, main)
    mo = minutes_by_hand(hand_path[2], v, main)
    extra_in = mi - dmi
    extra_out = mo - dmo
    group = group_of[hand_route["pickup"]]
    fans = capacity * filled * mid["shuttle_share"] * splits[mid["origin_split"]][group]
    fans /= points_in_group[group]
    lost = mid["matches_in_tangier"] * fans * (extra_in + extra_out)
    trip_h = (mi + mo + 2 * layover) / 60
    pre = fans / arrival_hours * trip_h / bus_capacity
    post = fans / (mid["postmatch_exit_minutes"] / 60) * trip_h / bus_capacity
    km_in = sum(json.loads(hand_path[1]).values())
    km_out = sum(json.loads(hand_path[2]).values())
    d_km_in = sum(json.loads(drow["km_by_road_type"]).values())
    d_km_out = sum(json.loads(drow["km_by_road_type_out"]).values())
    km_extra = max(km_in - d_km_in, 0) + max(km_out - d_km_out, 0)
    hand = {
        "fans_on_route": fans,
        "extra_min_in": extra_in,
        "extra_min_out": extra_out,
        "fan_minutes_lost": lost,
        "buses_pre_match": pre,
        "buses_post_match": post,
        "stadium_buses_per_hour": max(
            fans / arrival_hours, fans / (mid["postmatch_exit_minutes"] / 60)
        )
        / bus_capacity,
        "fans_per_hour_capacity": post * bus_capacity / trip_h,
        "clearance_minutes": 60 * fans / (post * bus_capacity / trip_h),
        "extra_bus_km_per_match": km_extra * fans / bus_capacity,
    }
    selected = scores[
        (scores["route_id"] == hand_route["route_id"])
        & (scores["bus_speed_main_road_kmh"] == main)
        & (scores[[k for k in mid]].eq(pd.Series(mid)).all(axis=1))
    ]
    need(len(selected) == 1, "the by-hand route was not found once in the table")
    got = selected.iloc[0]
    worst = 0.0
    print(
        f"  main-road speed {main:g}: direct route {drow['route_id']} ({drow['direct_rule']}); "
        f"the detour drives the path '{hand_path[0]}'"
    )
    need(got["path_rule"] == hand_path[0], "by hand and script do not pick the same path")
    for name, value in hand.items():
        gap = (
            0.0 if abs(value) < 1e-9 and abs(got[name]) < 1e-9 else abs(got[name] / value - 1) * 100
        )
        worst = max(worst, gap)
        print(
            f"  main-road speed {main:g}: {name:24s} by hand {value:14.4f}  script {got[name]:14.4f}"
        )
    worst_overall = max(worst_overall, worst)
    need(worst <= TOLERANCE_PCT, f"by hand and script differ by {worst:.3f}% (limit 1%)")
print(f"[ok] by hand = script: largest gap {worst_overall:.6f}% (limit {TOLERANCE_PCT}%)")

# 1b. The paths of 07b_detour_paths.py against the scores without them (every detour on the path
#     of routes.parquet, as before 14 Dec): nothing changes with one speed on every street, no
#     route gets slower, and the direct routes do not move.
before = score(routes.drop(columns=ALT_COLUMNS), cases, bus_capacity)
need(
    (before[["route_id", "case_id"]].to_numpy() == table[["route_id", "case_id"]].to_numpy()).all(),
    "the scores with and without the paths of 07b_detour_paths.py are not in the same order",
)
extra_now = (table["extra_min_in"] + table["extra_min_out"]).to_numpy()
extra_before = (before["extra_min_in"] + before["extra_min_out"]).to_numpy()
one_speed = (table["bus_speed_main_road_kmh"] == 0).to_numpy()
is_detour = (table["pattern"] != "direct").to_numpy()
need(
    (table.loc[one_speed, "path_rule"] == "stored").all()
    and np.abs(extra_now[one_speed] - extra_before[one_speed]).max() <= EPS,
    "with one speed on every street a route left the path of routes.parquet",
)
need((extra_now <= extra_before + EPS).all(), "a route has more extra minutes with the new paths")
need(
    np.abs(extra_now[~is_detour] - extra_before[~is_detour]).max() <= EPS
    and (table.loc[~is_detour, "path_rule"] == "stored").all(),
    "a direct row changed with the paths of 07b_detour_paths.py",
)
print(
    f"[ok] paths of 07b_detour_paths.py: with one speed on every street all "
    f"{int(one_speed.sum())} rows stay on the path of routes.parquet; no route gets slower; the "
    f"direct rows do not change"
)
in_only_rows = (table["pattern"] == "in_only").to_numpy()
for (v, main), part in table[in_only_rows & ~one_speed].groupby(
    ["bus_speed_matchday_kmh", "bus_speed_main_road_kmh"]
):
    one = part.drop_duplicates("route_id")
    old = pd.Series(extra_before[one.index], index=one.index)
    new = one["extra_min_in"] + one["extra_min_out"]
    limits = entry("detour_limit_minutes")["values"]
    print(
        f"     {v:g} km/h, main roads {main:g}: {int((one['path_rule'] != 'stored').sum())} of "
        f"{len(one)} in_only detours drive a path of 07b_detour_paths.py; extra minutes per fan "
        f"fall by {(old - new).max():.1f} at most (median {(old - new).median():.1f}); "
        + "; ".join(
            f"within {lim:g} minutes: {int((old <= lim).sum())} before, {int((new <= lim).sum())} now"
            for lim in limits
        )
    )
# 2. Buses needed rises with the shuttle share and falls when bus capacity rises.
others = [k for k in KEY if k != "shuttle_share"]
ordered = scores.sort_values(["route_id"] + others + ["shuttle_share"])
smallest_step = {}
for column in ["buses_pre_match", "buses_post_match"]:
    steps = ordered.groupby(["route_id"] + others)[column].diff().dropna()
    need(len(steps) > 0, f"{column}: no two shuttle shares to compare")
    need((steps > 0).all(), f"{column} does not rise with the shuttle share")
    smallest_step[column] = steps.min()
double = score(routes, cases, bus_capacity * 2)
ratio = (double["buses_post_match"] / table["buses_post_match"]).to_numpy()
need(
    np.allclose(ratio, 0.5) and (double["buses_pre_match"] < table["buses_pre_match"]).all(),
    "buses needed do not fall when bus capacity rises",
)
print(
    f"[ok] buses rise with the shuttle share (smallest step "
    f"{smallest_step['buses_pre_match']:.2f} buses before the match, "
    f"{smallest_step['buses_post_match']:.2f} after) and fall when bus capacity doubles "
    f"(ratio {ratio.min():.4f} to {ratio.max():.4f})"
)

# 3. With an exit window shorter than the arrival window, post-match buses >= pre-match buses.
short = scores["postmatch_exit_minutes"] < arrival_hours * 60
need(short.any(), "no exit window is shorter than the arrival window: the test has nothing to read")
gap = (scores.loc[short, "buses_post_match"] - scores.loc[short, "buses_pre_match"]).min()
need(gap >= 0, "with a shorter exit window some route needs fewer buses after the match")
print(
    f"[ok] exit window shorter than the {arrival_hours * 60:g}-minute arrival window in "
    f"{int(short.sum())} rows: post-match minus pre-match buses is never negative (smallest {gap:.3f})"
)

# 4. Direct routes have zero extra minutes and zero fans' minutes lost: the direct route of each
#    case, and every direct row in every case of its own timing rule.
zero_cols = ["extra_min_in", "extra_min_out", "fan_minutes_lost", "extra_bus_km_per_match"]
ref_rows = table[table["is_reference"]]
need(
    len(ref_rows) == len(cases) * len(pickups),
    f"{len(ref_rows)} direct-route rows, expected one per case and pick-up point "
    f"({len(cases) * len(pickups)})",
)
need(
    (ref_rows[zero_cols].abs() <= EPS).all().all(),
    "the direct route of a case has extra minutes or fans' minutes lost",
)
# The rule names come from the settings: "uniform" with no main-road speed, else
# "main_road_<bus_speed_matchday_kmh>" (ticket 10's names), for every speed in the settings.
speed_values = [float(v) for v in entry("bus_speed_matchday_kmh")["values"]]
rule_names = ["uniform"] + [f"main_road_{v:g}" for v in speed_values]
need(
    set(rule_names) == set(DIRECT_RULE_ORDER),
    f"the timing rules built from the settings {rule_names} are not ticket 10's direct_rule "
    f"values {sorted(DIRECT_RULE_ORDER)}",
)
own_rule = np.select(
    [table["bus_speed_main_road_kmh"] == 0]
    + [table["bus_speed_matchday_kmh"] == v for v in speed_values],
    rule_names,
    default="",
)
own_rows = table[(table["pattern"] == "direct") & (table["direct_rule"] == own_rule)]
need(len(own_rows) > 0, "no direct row is scored under its own timing rule: the test reads nothing")
need(
    (own_rows[["extra_min_in", "extra_min_out", "fan_minutes_lost"]].abs() <= 1e-6).all().all(),
    "a direct row has extra minutes under its own timing rule: it is not the fastest direct row",
)
other_direct = table[(table["pattern"] == "direct") & ~table["is_reference"]]
other_extra = other_direct["extra_min_in"] + other_direct["extra_min_out"]
print(
    f"[ok] {len(ref_rows)} direct-route rows (one per case and pick-up point): extra minutes, "
    f"fans' minutes lost and extra bus-km are all 0; {len(own_rows)} rows of direct rows under "
    f"their own timing rule are 0 too. The {len(other_direct)} rows of the other direct rows "
    f"are scored as paths: extra minutes per fan {other_extra.min():.2f} to {other_extra.max():.2f}"
)

# 5. A detour run on the way in only has extra_min_out = 0 and fewer fans' minutes lost than the
#    same detour run both ways.
in_only = scores.merge(routes[["route_id", "path_id", "pattern"]], on="route_id")
need(
    (in_only.loc[in_only["pattern"] == "in_only", "extra_min_out"] == 0).all(),
    "an in_only detour has extra minutes on the way out",
)
pair = in_only[in_only["pattern"] == "in_only"].merge(
    in_only[in_only["pattern"] == "both_ways"], on=["path_id"] + KEY, suffixes=("_in", "_both")
)
need(len(pair) > 0, "no path_id has both an in_only and a both_ways row")
need(
    (pair["fan_minutes_lost_in"] <= pair["fan_minutes_lost_both"] + 1e-9).all(),
    "an in_only detour loses more fans' minutes than the same detour run both ways",
)
# The ticket says "fewer": the comparison is strict on every pair, ties included.
fewer = pair["fan_minutes_lost_in"] < pair["fan_minutes_lost_both"]
ties = pair[~fewer]
need(
    fewer.all(),
    f"an in_only detour does not lose fewer fans' minutes than its both_ways twin in "
    f"{len(ties)} of {len(pair)} pairs: paths {sorted(ties['path_id'].unique())} at "
    f"(bus_speed_matchday_kmh, bus_speed_main_road_kmh) "
    f"{sorted(set(zip(ties['bus_speed_matchday_kmh'], ties['bus_speed_main_road_kmh'])))}; "
    f"there the both_ways way back adds {ties['extra_min_out_both'].max() if len(ties) else 0:.3f}"
    f" minutes at most, its way back is the direct route's way back",
)
in_only_paths = routes[routes["pattern"] == "in_only"]
unpaired = in_only_paths[
    ~in_only_paths["path_id"].isin(routes.loc[routes["pattern"] == "both_ways", "path_id"])
]
print(
    f"[ok] in_only: extra_min_out is 0 in {int((in_only['pattern'] == 'in_only').sum())} rows; "
    f"fewer fans' minutes lost than the both_ways twin in all {len(pair)} pairs "
    f"({pair['path_id'].nunique()} paths x {len(cases)} combinations)"
)
print(
    f"     {len(unpaired)} of {len(in_only_paths)} in_only paths have no both_ways row in "
    f"routes.parquet and are not compared: "
    + ", ".join(
        f"{r.route_id} ({r.path_id}{', wider set only' if r.wider_only else ''})"
        for r in unpaired.sort_values("route_id").itertuples()
    )
)

# 6. No value negative or empty.
values = scores[OUTPUT_COLUMNS + [k for k in KEY if k != "origin_split"]]
need(not values.isna().any().any(), "a value is empty")
negative = values.columns[(values < -EPS).any()].tolist()
need(
    not negative,
    f"negative values in {negative}: lowest {values[negative].min().to_dict() if negative else ''}",
)
need(not scores["origin_split"].isna().any(), "an origin_split name is empty")
print(f"[ok] no value empty or negative in {len(scores)} rows x {len(OUTPUT_COLUMNS)} columns")

# 7. Row count = shuttle routes x combinations of the assumptions, and the key is unique.
need(len(scores) == len(routes) * len(cases), "the row count is not routes x combinations")
need(not scores.duplicated(["route_id"] + KEY).any(), "the key route_id + assumptions repeats")
print(f"[ok] rows = {len(routes)} shuttle routes x {len(cases)} combinations = {len(scores)}")

# Extra check: the fans of the 7 pick-up points add up to capacity x share filled x shuttle share.
per_case = ref_rows.groupby("case_id")["fans_on_route"].sum()
expected = capacity * filled * cases.set_index("case_id")["shuttle_share"]
need(
    np.allclose(per_case, expected.loc[per_case.index]),
    "the fans of the pick-up points do not add up to capacity x share filled x shuttle share",
)
print(
    f"[ok] fans of the {len(pickups)} pick-up points add up to capacity x filled x shuttle share "
    f"in all {len(cases)} cases (e.g. {per_case.iloc[0]:,.0f} fans in case 0)"
)

# ---------------------------------------------------------------- 5. the whole plan, direct only
# Not a limit of the programme: as computed here these are the same for every choice of routes.
# Ruling 15 of 9 Dec 2026 (ticket 11 part, audit of the second run): the bus figure is printed as
# conditional on the shuttle share and the layover, by shuttle share and exit window, next to the
# bus-loads; buses per hour at the stadium and time to clear are printed as what they are, values
# that follow from the settings alone.
ref_rows = ref_rows.assign(
    # buses after the match with a shorter layover, for the sentence on the layover only
    buses_after_half_layover=lambda x: (
        x["buses_post_match"] * (x["round_trip_hours"] - layover / 60) / x["round_trip_hours"]
    ),
    buses_after_no_layover=lambda x: (
        x["buses_post_match"] * (x["round_trip_hours"] - 2 * layover / 60) / x["round_trip_hours"]
    ),
)
direct_set = ref_rows.groupby("case_id").agg(
    fans=("fans_on_route", "sum"),
    buses_after=("buses_post_match", "sum"),
    buses_before=("buses_pre_match", "sum"),
    buses_per_hour=("stadium_buses_per_hour", "sum"),
    clearance=("clearance_minutes", "max"),
    clearance_low=("clearance_minutes", "min"),
    buses_after_half_layover=("buses_after_half_layover", "sum"),
    buses_after_no_layover=("buses_after_no_layover", "sum"),
)
direct_set = cases.merge(direct_set, left_on="case_id", right_index=True)
direct_set["bus_loads"] = direct_set["fans"] / bus_capacity
need(
    np.allclose(direct_set["clearance"], direct_set["postmatch_exit_minutes"])
    and np.allclose(direct_set["clearance_low"], direct_set["postmatch_exit_minutes"]),
    "time to clear is not the exit window for every direct route",
)
# The bus columns do not depend on matches_in_tangier: one bus case per other combination.
bus_key = [k for k in KEY if k != "matches_in_tangier"]
bus_columns = ["buses_after", "buses_before", "buses_per_hour", "bus_loads"]
spread = direct_set.groupby(bus_key)[bus_columns].agg(lambda s: s.max() - s.min())
need((spread.abs() <= 1e-9).all().all(), "the buses of the direct shuttles change with the matches")
bus_cases = direct_set.drop_duplicates(bus_key).reset_index(drop=True)
print("\nWHOLE MATCH-DAY PLAN, every shuttle on its direct route (a check, not a limit)")
print(
    f"  {len(bus_cases)} distinct bus cases: matches_in_tangier changes no bus figure, so each "
    f"of the {len(direct_set)} combinations repeats one of them "
    f"{len(direct_set) // len(bus_cases)} times."
)
print(
    f"  Buses needed after the match by the ticket's formula (peak flow x round trip / bus "
    f"capacity), next to the bus-loads (fans / bus capacity of {bus_capacity:g}); "
    f"fleet_available_matchday = {fleet_matchday:g} (bought in 2025; how many are free on a "
    f"match day is not known):"
)
per_window = bus_cases.groupby(["shuttle_share", "postmatch_exit_minutes"])
print(
    f"    {'shuttle share':>13s}  {'exit (min)':>10s}  {'bus-loads':>9s}  {'buses min':>9s}  "
    f"{'buses max':>9s}  {'above ' + format(fleet_matchday, 'g'):>9s}  {'above the loads':>15s}"
)
for (share, exit_minutes), part in per_window:
    loads = part["bus_loads"]
    need(np.allclose(loads, loads.iloc[0]), "the bus-loads differ within one shuttle share")
    print(
        f"    {share:>13g}  {exit_minutes:>10g}  {loads.iloc[0]:>9.1f}  "
        f"{part['buses_after'].min():>9.1f}  {part['buses_after'].max():>9.1f}  "
        f"{int((part['buses_after'] > fleet_matchday).sum()):>4d} of {len(part):<2d}  "
        f"{int((part['buses_after'] > loads + 1e-9).sum()):>7d} of {len(part):<2d}"
    )
over_loads = bus_cases[bus_cases["buses_after"] > bus_cases["bus_loads"] + 1e-9]
print(
    f"  The formula gives more buses than there are bus-loads in {len(over_loads)} of "
    f"{len(bus_cases)} bus cases"
    + (
        f" (largest: {over_loads['buses_after'].max():,.1f} buses for "
        f"{over_loads.loc[over_loads['buses_after'].idxmax(), 'bus_loads']:,.1f} loads)"
        if len(over_loads)
        else ""
    )
    + ". Where a round trip is longer than the exit window, the formula counts more buses than "
    f"there are bus-loads; the real need is then one bus per load, "
    f"{bus_cases['bus_loads'].min():,.0f} to {bus_cases['bus_loads'].max():,.0f} depending on "
    f"the shuttle share. The column buses_post_match stays as the ticket defines it."
)
before_rate = direct_set["fans"] / arrival_hours / bus_capacity
after_rate = direct_set["fans"] / (direct_set["postmatch_exit_minutes"] / 60) / bus_capacity
need(
    np.allclose(direct_set["buses_per_hour"], np.maximum(before_rate, after_rate)),
    "buses per hour at the stadium do not follow from the settings alone",
)
print(
    f"  Buses per hour at the stadium follow from the settings alone (seats x share filled x "
    f"shuttle share / window / {bus_capacity:g}) and are the same for every choice of routes: "
    f"{after_rate.min():,.0f} to {after_rate.max():,.0f} after the match, "
    f"{before_rate.min():,.0f} to {before_rate.max():,.0f} before. We found no published figure "
    f"for what the stadium can handle. The {dropoff_per_hour:g} in our settings "
    f"(stadium_dropoff_buses_per_hour) is our own number, worked back from our own largest "
    f"scenario, so it tests nothing here."
)
print(
    f"  Time to clear equals the exit window by construction "
    f"({' or '.join(f'{v:g}' for v in sorted(direct_set['postmatch_exit_minutes'].unique()))} "
    f"minutes) for every route, so comparing it with max_clearance_minutes = "
    f"{max_clearance:g} tests nothing."
)

headline = entry("headline_case")["values"][0]
main_exit = float(entry("postmatch_exit_minutes")["values"][0])
head_share = float(headline["shuttle_share"])
head = bus_cases
for name in bus_key[:4]:
    head = head[
        head[name] == (float(headline[name] or 0) if name != "origin_split" else headline[name])
    ]
need(len(head) > 0, "the headline case was not found among the combinations")
head = head.sort_values("postmatch_exit_minutes", ascending=False)
print(
    f"  Headline case ({', '.join(f'{k} {headline[k]}' for k in bus_key[:4])}), by exit window "
    f"({main_exit:g} min is the headline case, the others are reported beside it):"
)
for _, r in head.iterrows():
    label = " (headline)" if r["postmatch_exit_minutes"] == main_exit else ""
    print(
        f"    exit {r['postmatch_exit_minutes']:g} min{label}: {r['buses_after']:,.1f} buses after "
        f"the match for {r['bus_loads']:,.1f} bus-loads, {r['buses_before']:,.1f} before"
    )
h_main = head[head["postmatch_exit_minutes"] == main_exit].iloc[0]
h_others = head[head["postmatch_exit_minutes"] != main_exit]
comparison = "more" if h_main["buses_after"] > fleet_matchday else "fewer"
other_shares = []
for share in sorted(bus_cases["shuttle_share"].unique(), reverse=True):
    if share == head_share:
        continue
    part = bus_cases[
        (bus_cases["shuttle_share"] == share) & (bus_cases["postmatch_exit_minutes"] == main_exit)
    ]
    other_shares.append(
        f"at {share:.0%} {part['buses_after'].min():,.0f} to {part['buses_after'].max():,.0f}"
    )
print("\nHEADLINE (conditional on two settings without a source, never a fact):")
print(
    f"  If {head_share:.0%} of a sold-out stadium ({h_main['fans']:,.0f} fans) leaves by shuttle "
    f"over {main_exit:g} minutes, the direct shuttles alone need about "
    f"{h_main['buses_after']:,.0f} buses after the match in the headline case, {comparison} than "
    f"the {fleet_matchday:g} buses bought in 2025"
    + "".join(
        f"; over {r['postmatch_exit_minutes']:g} minutes they need about "
        f"{r['buses_after']:,.0f} ({r['bus_loads']:,.0f} bus-loads)"
        for _, r in h_others.iterrows()
    )
    + f". Over {main_exit:g} minutes, with the other shares, they need "
    + " and ".join(other_shares)
    + " buses depending on bus speed and where fans start. These figures include a "
    f"{layover:g}-minute wait at each end of every run, which is our own choice: with "
    f"{layover / 2:g} minutes the {h_main['buses_after']:,.0f} becomes "
    f"{h_main['buses_after_half_layover']:,.0f}, with none "
    f"{h_main['buses_after_no_layover']:,.0f}. No figure exists for the shuttle share."
)

# ---------------------------------------------------------------- 6. write
PROCESSED.mkdir(parents=True, exist_ok=True)
scores.to_parquet(PROCESSED / "matchday_scores.parquet", index=False)
print(
    f"\nWrote data/processed/matchday_scores.parquet: {len(scores)} rows, "
    f"{time.time() - started:.1f} s"
)
