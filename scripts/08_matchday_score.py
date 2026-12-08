"""Match-day score of every shuttle candidate: what it costs fans, buses and stadium load.

Reads   data/processed/routes.parquet   from 07_routes.py: rows of type "shuttle" only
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

How each number is worked out (docs/plan.md section 6, ticket 11 and the rulings of 8 Dec 2026)

* Fans starting at a pick-up point = stadium capacity x share filled x shuttle share x the
  origin_split share of the pick-up point's origin_group, divided equally among the pick-up
  points of that group. The equal division is an ASSUMPTION: no source gives the split inside
  a group.
* Minutes are re-timed from the kilometres stored with each route (km_by_road_type), so no path
  changes. When bus_speed_main_road_kmh is above 0, km on motorway, trunk, primary and secondary
  roads (and their links) run at that speed and every other km at bus_speed_matchday_kmh; when
  it is 0 every km runs at bus_speed_matchday_kmh. Direct routes are re-timed the same way, so
  extra minutes = detour - direct under the same rule.
* Only the way in is stored with a route. The way out is its stored minutes_out (at the speed
  the table was timed with, speed_kmh) turned back into km, with the road-type mix of the way
  in. A shuttle run "in_only" comes back the direct way: its way out is the direct route's.
* Round trip = way in + way out as the pattern runs them + a layover at each end.
* Peak flow before the match = fans / arrival window; after = fans / exit window. Buses needed =
  peak flow x round trip in hours / bus capacity, for each peak. Buses stay fractional.
* Extra minutes per fan: way in = detour - direct; way out = the same when the pattern is
  "both_ways", 0 otherwise. A detour that comes out FASTER than the direct route under a speed
  rule (possible when the direct path is the shortest by length, not by minutes) is counted as 0
  extra minutes, never as a gain: crediting it would favour the detours. The number of such
  rows is printed.
* Fans' minutes lost = matches x fans x (extra in + extra out). Direct routes = 0.
* Buses per hour at the stadium = the larger of the two peak flows / bus capacity.
* Hourly capacity = buses after the match x bus capacity / round trip in hours. Time to clear =
  fans / hourly capacity. By construction this equals the exit window for every route, which is
  why it cannot tell a detour from a direct route (audit, finding 9). It is kept because the
  ticket asks for it.
* Extra bus-km per match = (detour km - direct km) x trips: a trip is a full bus of fans, so
  trips = fans / bus capacity, on the way in with the km added on the way in and on the way
  out with the km added on the way out. Buses running empty back to the pick-up point are not
  counted: the figure is reported, it never enters the programme.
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

# One row per combination of the assumptions this script reads. assumption_sets() is told
# which entries to combine; the two entries of ticket 03 also carry `alternatives`.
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
    "length_km",
    "minutes_in",
    "minutes_out",
    "extra_minutes_in",
    "extra_minutes_out",
    "km_by_road_type",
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
direct = routes[routes["pattern"] == "direct"]
need(
    sorted(direct["pickup"]) == sorted(pickups),
    "every pick-up point needs exactly one direct shuttle; found "
    f"{direct['pickup'].value_counts().to_dict()} for {sorted(pickups)}",
)
detours = routes[routes["pattern"] != "direct"]
print(
    f"{len(direct)} direct routes, {(routes['pattern'] == 'in_only').sum()} in_only and "
    f"{(routes['pattern'] == 'both_ways').sum()} both_ways detours, "
    f"{int(routes['wider_only'].sum())} only in the wider set"
)
paths = detours.groupby("path_id")["pattern"].agg(lambda s: tuple(sorted(s)))
need(
    paths.isin([("in_only",), ("both_ways",), ("both_ways", "in_only")]).all(),
    "a path_id has the same pattern twice",
)

# Road-type mix of the way in, and the way out turned back into km (see the docstring).
mix = [json.loads(text) for text in routes["km_by_road_type"]]
routes["km_in"] = [sum(m.values()) for m in mix]
routes["km_in_main"] = [sum(v for k, v in m.items() if k in MAIN_ROAD_TYPES) for m in mix]
need(
    ((routes["km_in"] - routes["length_km"]).abs() <= 0.01 * routes["length_km"] + 1e-9).all(),
    "km_by_road_type does not add up to length_km (to within 1%) for some route",
)
routes["km_out"] = routes["minutes_out"] * routes["speed_kmh"] / 60
routes["km_out_main"] = routes["km_out"] * routes["km_in_main"] / routes["km_in"]
by_pickup = routes[routes["pattern"] == "direct"].set_index("pickup")
for column in ["km_in", "km_in_main", "km_out", "km_out_main"]:
    routes["d_" + column] = routes["pickup"].map(by_pickup[column])
back_direct = routes["pattern"] == "in_only"  # an in_only shuttle comes back the direct way
routes.loc[back_direct, "km_out"] = routes.loc[back_direct, "d_km_out"]
routes.loc[back_direct, "km_out_main"] = routes.loc[back_direct, "d_km_out_main"]
need(
    (routes["km_in"] - routes["d_km_in"] > -1e-6).all(),
    "a detour is shorter than the direct route on the way in, which is the shortest path",
)
extra_km_in = routes["km_in"] - routes["d_km_in"]
extra_km_out = np.where(routes["pattern"] == "both_ways", routes["km_out"] - routes["d_km_out"], 0)
need(
    (extra_km_out > -1e-6).all(),
    "a both_ways detour is shorter than the direct route on the way out, which is the shortest",
)
routes["extra_km_in"] = extra_km_in.clip(lower=0)
routes["extra_km_out"] = np.clip(extra_km_out, 0, None)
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
    t["d_min_in"] = retime(t["d_km_in_main"], t["d_km_in"], speed, fast)
    t["d_min_out"] = retime(t["d_km_out_main"], t["d_km_out"], speed, fast)
    t["raw_extra_in"] = t["min_in"] - t["d_min_in"]
    t["raw_extra_out"] = np.where(t["pattern"] == "both_ways", t["min_out"] - t["d_min_out"], 0.0)
    t["extra_min_in"] = t["raw_extra_in"].clip(lower=0)
    t["extra_min_out"] = t["raw_extra_out"].clip(lower=0)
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
    t["extra_bus_km_per_match"] = (
        (t["extra_km_in"] + t["extra_km_out"]) * t["fans_on_route"] / bus_capacity
    )
    return t


table = score(routes, cases, bus_capacity)
rows = len(routes) * len(cases)
print(f"{len(routes)} shuttle routes x {len(cases)} combinations = {rows} rows")

raw_cuts = (table["raw_extra_in"] < -1e-9).sum() + (table["raw_extra_out"] < -1e-9).sum()
print(
    f"extra minutes below 0 before being set to 0: {raw_cuts} of {2 * len(table)} values"
    + (
        f", the lowest {min(table['raw_extra_in'].min(), table['raw_extra_out'].min()):.2f} min"
        if raw_cuts
        else ""
    )
)

scores = table[["route_id"] + KEY + OUTPUT_COLUMNS].sort_values(["route_id"] + KEY)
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
need(
    gap_in.max() <= TOLERANCE_PCT,
    f"re-timing the way in at {max_speed} km/h differs from routes.parquet by {gap_in.max():.2f}%",
)
gap_extra = (uniform["extra_min_in"] - uniform["extra_minutes_in"]).abs()
need(
    gap_extra.max() <= 0.1,
    f"extra minutes in differ from routes.parquet by {gap_extra.max():.2f} min at {max_speed} km/h",
)
both = uniform["pattern"] == "both_ways"
gap_out = (uniform.loc[both, "extra_min_out"] - uniform.loc[both, "extra_minutes_out"]).abs()
need(
    gap_out.max() <= 0.1 if both.any() else True,
    f"extra minutes out differ from routes.parquet by {gap_out.max():.2f} min at {max_speed} km/h",
)
print(
    f"[ok] input check: re-timed way in vs routes.parquet at {max_speed} km/h, largest gap "
    f"{gap_in.max():.3f}% ; extra minutes in {gap_extra.max():.3f} min, out "
    f"{gap_out.max() if both.any() else 0:.3f} min"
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
hand_direct = direct.set_index("pickup").loc[hand_route["pickup"]]


def minutes_by_hand(mix_json, v, main, km_total_out=None):
    """Minutes of one leg, written out step by step (v = speed, main = main-road speed)."""
    km = json.loads(mix_json)
    total = sum(km.values())
    fast_km = sum(x for k, x in km.items() if k in MAIN_ROAD_TYPES)
    if km_total_out is not None:  # the way out: stored minutes at speed_kmh, same mix
        fast_km, total = fast_km / total * km_total_out, km_total_out
    if main > 0:
        return 60 * fast_km / main + 60 * (total - fast_km) / v
    return 60 * total / v


print(f"\nBy hand: {hand_route['route_id']} ({hand_route['pattern']}), middle assumptions {mid}")
worst_overall = 0.0
for main in entry("bus_speed_main_road_kmh")["values"]:
    main = float(main or 0)
    v = mid["bus_speed_matchday_kmh"]

    out_km = hand_route["minutes_out"] * hand_route["speed_kmh"] / 60
    d_out_km = hand_direct["minutes_out"] * hand_direct["speed_kmh"] / 60
    mi = minutes_by_hand(hand_route["km_by_road_type"], v, main)
    mo = minutes_by_hand(hand_route["km_by_road_type"], v, main, out_km)
    dmi = minutes_by_hand(hand_direct["km_by_road_type"], v, main)
    dmo = minutes_by_hand(hand_direct["km_by_road_type"], v, main, d_out_km)
    extra_in = max(mi - dmi, 0)
    extra_out = max(mo - dmo, 0)
    group = group_of[hand_route["pickup"]]
    fans = capacity * filled * mid["shuttle_share"] * splits[mid["origin_split"]][group]
    fans /= points_in_group[group]
    lost = mid["matches_in_tangier"] * fans * (extra_in + extra_out)
    trip_h = (mi + mo + 2 * layover) / 60
    pre = fans / arrival_hours * trip_h / bus_capacity
    post = fans / (mid["postmatch_exit_minutes"] / 60) * trip_h / bus_capacity
    km_extra = (hand_route["km_in"] - hand_route["d_km_in"]) + max(out_km - d_out_km, 0)
    hand = {
        "fans_on_route": fans,
        "extra_min_in": extra_in,
        "extra_min_out": extra_out,
        "fan_minutes_lost": lost,
        "buses_pre_match": pre,
        "buses_post_match": post,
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

# 2. Buses needed rises with the shuttle share and falls when bus capacity rises.
others = [k for k in KEY if k != "shuttle_share"]
ordered = scores.sort_values(["route_id"] + others + ["shuttle_share"])
for column in ["buses_pre_match", "buses_post_match"]:
    steps = ordered.groupby(["route_id"] + others)[column].diff().dropna()
    need((steps > 0).all(), f"{column} does not rise with the shuttle share")
double = score(routes, cases, bus_capacity * 2)
ratio = (double["buses_post_match"] / table["buses_post_match"]).to_numpy()
need(
    np.allclose(ratio, 0.5) and (double["buses_pre_match"] < table["buses_pre_match"]).all(),
    "buses needed do not fall when bus capacity rises",
)
print(
    f"[ok] buses rise with the shuttle share ({steps.min():.2f} buses is the smallest step) and "
    f"fall when bus capacity doubles (ratio {ratio.min():.4f} to {ratio.max():.4f})"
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

# 4. Direct routes have zero extra minutes and zero fans' minutes lost.
is_direct = scores["route_id"].isin(direct["route_id"])
zero = scores.loc[
    is_direct, ["extra_min_in", "extra_min_out", "fan_minutes_lost", "extra_bus_km_per_match"]
]
need((zero == 0).all().all(), "a direct route has extra minutes or fans' minutes lost")
print(
    f"[ok] {int(is_direct.sum())} direct rows: extra minutes, fans' minutes lost and extra "
    f"bus-km are all 0"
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
strict = pair["extra_min_out_both"] > 0
need(
    (pair.loc[strict, "fan_minutes_lost_in"] < pair.loc[strict, "fan_minutes_lost_both"]).all(),
    "an in_only detour does not lose fewer fans' minutes than its both_ways twin",
)
print(
    f"[ok] in_only: extra_min_out is 0 in {int((in_only['pattern'] == 'in_only').sum())} rows; "
    f"fewer fans' minutes lost than the both_ways twin in {int(strict.sum())} of "
    f"{len(pair)} pairs (the rest tie because the way out adds no minutes)"
)

# 6. No value negative or empty.
values = scores[OUTPUT_COLUMNS + [k for k in KEY if k != "origin_split"]]
need(not values.isna().any().any(), "a value is empty")
need((values >= 0).all().all(), "a value is negative")
need(not scores["origin_split"].isna().any(), "an origin_split name is empty")
print(f"[ok] no value empty or negative in {len(scores)} rows x {len(OUTPUT_COLUMNS)} columns")

# 7. Row count = shuttle routes x combinations of the assumptions, and the key is unique.
need(len(scores) == len(routes) * len(cases), "the row count is not routes x combinations")
need(not scores.duplicated(["route_id"] + KEY).any(), "the key route_id + assumptions repeats")
print(f"[ok] rows = {len(routes)} shuttle routes x {len(cases)} combinations = {len(scores)}")

# Extra check: the fans of the 7 pick-up points add up to capacity x share filled x shuttle share.
per_case = table[table["pattern"] == "direct"].groupby("case_id")["fans_on_route"].sum()
expected = capacity * filled * cases.set_index("case_id")["shuttle_share"]
need(
    np.allclose(per_case, expected.loc[per_case.index]),
    "the fans of the pick-up points do not add up to capacity x share filled x shuttle share",
)
print(
    f"[ok] fans of the {len(direct)} pick-up points add up to capacity x filled x shuttle share "
    f"in all {len(cases)} cases (e.g. {per_case.iloc[0]:,.0f} fans in case 0)"
)

# ---------------------------------------------------------------- 5. the whole plan, direct only
# Not a limit of the programme: as computed here these are the same for every choice of routes.
direct_set = (
    table[table["pattern"] == "direct"]
    .groupby("case_id")
    .agg(
        buses_after=("buses_post_match", "sum"),
        buses_before=("buses_pre_match", "sum"),
        buses_per_hour=("stadium_buses_per_hour", "sum"),
        clearance=("clearance_minutes", "max"),
    )
)
direct_set = cases.merge(direct_set, left_on="case_id", right_index=True)
print("\nWHOLE MATCH-DAY PLAN, all shuttles direct (a check, not a limit)")
print(
    f"  stadium_dropoff_buses_per_hour = {dropoff_per_hour:g}, fleet_available_matchday = "
    f"{fleet_matchday:g}, max_clearance_minutes = {max_clearance:g}"
)
print(
    f"  across the {len(direct_set)} combinations: buses needed after the match "
    f"{direct_set['buses_after'].min():,.0f} to {direct_set['buses_after'].max():,.0f}; "
    f"buses per hour at the stadium {direct_set['buses_per_hour'].min():,.1f} to "
    f"{direct_set['buses_per_hour'].max():,.1f}; time to clear "
    f"{direct_set['clearance'].min():.0f} to {direct_set['clearance'].max():.0f} min"
)
over_fleet = (direct_set["buses_after"] > fleet_matchday).mean() * 100
over_dropoff = (direct_set["buses_per_hour"] > dropoff_per_hour).mean() * 100
print(
    f"  {over_fleet:.0f}% of the combinations need more than {fleet_matchday:g} buses after the "
    f"match for the direct shuttles alone; {over_dropoff:.0f}% need more than "
    f"{dropoff_per_hour:g} buses an hour at the stadium"
)
headline = entry("headline_case")["values"][0]
head = direct_set
for name in KEY[:4]:
    head = head[
        head[name] == (float(headline[name] or 0) if name != "origin_split" else headline[name])
    ]
head = head[head["matches_in_tangier"] == entry("matches_in_tangier")["values"][0]]
print("  headline case (shuttle share, split, speeds as in the settings), by exit window:")
for _, r in head.iterrows():
    verdict = "more" if r["buses_after"] > fleet_matchday else "fewer"
    print(
        f"    exit {r['postmatch_exit_minutes']:g} min: {r['buses_after']:,.0f} buses after the "
        f"match ({verdict} than {fleet_matchday:g}), {r['buses_per_hour']:,.1f} buses/hour "
        f"at the stadium, clearance {r['clearance']:.0f} min"
    )
need(len(head) > 0, "the headline case was not found among the combinations")

# ---------------------------------------------------------------- 6. write
PROCESSED.mkdir(parents=True, exist_ok=True)
scores.to_parquet(PROCESSED / "matchday_scores.parquet", index=False)
print(
    f"\nWrote data/processed/matchday_scores.parquet: {len(scores)} rows, "
    f"{time.time() - started:.1f} s"
)
