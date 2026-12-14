"""Who gains from the changes chosen at three budgets, and the map of those changes.

Reads   data/processed/chosen_sets.csv        the sets chosen by 10_stress_test.py (Run B rows)
        data/processed/savings_by_cell.parquet  minutes saved per trip, per line and square
                                              (only the rows of the chosen lines are read)
        data/processed/routes.parquet         type, existing line and path of each candidate
        data/processed/population_cells.parquet  residents and walking time of each square
        data/processed/hexagons.parquet       is_desert (06_deserts.py)
        data/processed/bus_lines_repaired.parquet  today's bus lines
        data/processed/zones.parquet, allowed_ends.parquet, uptake_measured.csv
        config/assumptions.yaml               the headline values and the budget shares
Writes  data/processed/network_effect.csv     per budget and per threshold of minutes saved per
                                              trip: residents living in squares where the trip
                                              gets shorter by at least that much (all residents,
                                              those beyond the walking limit today, those of the
                                              desert groups), and residents in squares where a
                                              trip gets longer
        figures/network_changes.png           today's lines and the changes chosen at each budget
        figures/run_a_detour.png              Run A in the joint case where it picks a detour at
                                              the low uptake: the bent shuttle, the direct route
                                              it replaces and the lines Run A runs

Nothing is chosen or solved here: the script describes sets that 10_stress_test.py chose, at
the headline values (low measured uptake, no growth), one year, for every value of
everyday_budget_share. It counts residents of squares, not users: the uptake is what turns
them into minutes. Every threshold is written, so that no single one is picked after the fact.
"""

import re

import geopandas as gpd
import matplotlib
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from common import FIGURES, PROCESSED, load_config

matplotlib.use("Agg")

A = load_config("assumptions")
METRIC = load_config("tangier")["crs"]["metric"]
YEAR_DAYS = 365
THRESHOLDS = (0.0, 0.5, 1.0, 2.0, 5.0)  # minutes saved per trip; 0 means any saving above 0
TOL = 1e-6
FORBIDDEN_WORDS = ("served", "riders", "wins", "best", "optimal", "worst")
# colours: one blue ramp for the size of the saving, one orange for the chosen lines
SAVING_STEPS = ((0.5, "#b6d5f8"), (1.0, "#6aabf1"), (2.0, "#2370cd"), (5.0, "#0e3d7e"))
LINE_COLOUR, INK, DESERT_EDGE, LONGER_COLOUR = "#d9622b", "#191919", "#3d0c00", "#c2185b"
DETOUR_COLOUR = "#6a4ce2"


def stop(message):
    raise SystemExit(f"STOP: {message}")


def single(name):
    return A[name]["values"][0]


def check(name, ok, proof):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {proof}", flush=True)
    if not ok:
        stop(f"merge test failed: {name}")


# ================================================================ the chosen sets
print("The sets chosen by Run B at each budget", flush=True)
chosen = pd.read_csv(PROCESSED / "chosen_sets.csv", encoding="utf-8")
routes = gpd.read_parquet(PROCESSED / "routes.parquet").set_index("route_id")
budget_main = float(single("everyday_budget_share"))
budgets = sorted(float(v) for v in A["everyday_budget_share"]["values"])
case_of = {b: "headline" if b == budget_main else f"everyday_budget_share={b:g}" for b in budgets}
part = chosen[
    (chosen["run"] == "run_b")
    & (chosen["detour_cap_minutes"] == chosen["detour_cap_minutes"].min())
    & (chosen["horizon_days"] == YEAR_DAYS)
    & chosen["case_id"].isin(case_of.values())
].set_index("case_id")
if sorted(part.index) != sorted(case_of.values()):
    stop(f"chosen_sets.csv lacks a Run B row at {YEAR_DAYS} days for {sorted(case_of.values())}")
head = part.loc["headline"]
lines_of = {}
for b, case_id in case_of.items():
    ids = [i for i in str(part.loc[case_id, "chosen_route_ids"]).split(";") if i]
    missing = [i for i in ids if i not in routes.index]
    if missing:
        stop(f"{case_id}: chosen routes not in routes.parquet: {missing}")
    lines_of[b] = [i for i in ids if routes.loc[i, "type"] != "shuttle"]

uptake_file = pd.read_csv(PROCESSED / "uptake_measured.csv", encoding="utf-8")
summary = uptake_file[(uptake_file["kind"] == "summary") & (uptake_file["line"] == head["uptake"])]
low = summary[summary["walk_threshold_minutes"] == summary["walk_threshold_minutes"].max()]
if len(low) != 1:
    stop(f"uptake_measured.csv has {len(low)} summary rows '{head['uptake']}'")
UPTAKE = float(low["ratio"].iloc[0])
TRIPS = float(single("trips_per_day"))
FAR_MINUTES = float(single("desert_walk_minutes"))

# ================================================================ savings of the chosen lines
print("Savings of the chosen lines, square by square", flush=True)
wanted = sorted({i for ids in lines_of.values() for i in ids})
savings = pq.read_table(
    PROCESSED / "savings_by_cell.parquet",
    filters=[
        ("route_id", "in", wanted),
        ("stop_definition", "==", head["stop_definition"]),
        ("bus_speed_everyday_kmh", "==", float(head["bus_speed_everyday_kmh"])),
        ("existing_headway_factor", "==", float(head["existing_headway_factor"])),
        ("destinations", "==", head["destinations"]),
    ],
    columns=["route_id", "cell_id", "minutes_saved_per_trip", "residents_2024"],
).to_pandas()
if sorted(savings["route_id"].unique()) != wanted:
    stop("some chosen lines have no row in savings_by_cell.parquet at the headline values")
savings["minutes"] = np.minimum(
    savings["minutes_saved_per_trip"], float(head["saving_cap_minutes"])
)

cells = gpd.read_parquet(PROCESSED / "population_cells.parquet")[
    ["cell_id", "population", "walk_min", "geometry"]
].to_crs(METRIC)
hexes = gpd.read_parquet(PROCESSED / "hexagons.parquet")[["hex_id", "is_desert", "geometry"]]
hexes = hexes.to_crs(METRIC)
centres = gpd.GeoDataFrame(cells[["cell_id"]], geometry=cells.geometry.centroid, crs=METRIC)
joined = gpd.sjoin(centres, hexes[hexes["is_desert"].fillna(False).astype(bool)], how="left")
in_desert = joined.groupby(level=0)["hex_id"].first().notna()
cells["in_desert"] = in_desert.reindex(cells.index).fillna(False).to_numpy(bool)
cells["far"] = (cells["walk_min"] > FAR_MINUTES).to_numpy(bool)
cells = cells.set_index("cell_id")
total = {
    "all": float(cells["population"].sum()),
    "far": float(cells.loc[cells["far"], "population"].sum()),
    "desert": float(cells.loc[cells["in_desert"], "population"].sum()),
}
print(
    f"  residents on the grid {total['all']:,.0f}; more than {FAR_MINUTES:g} minutes' walk from a "
    f"stop today {total['far']:,.0f}; in the desert groups {total['desert']:,.0f}"
)

# ================================================================ who gains
rows, shorter_of, longer_of, largest_gap = [], {}, {}, 0.0
for b, case_id in case_of.items():
    own = savings[savings["route_id"].isin(lines_of[b])]
    shorter = (
        own[own["minutes"] > 0]
        .groupby("cell_id")
        .agg(minutes=("minutes", "max"), residents=("residents_2024", "first"))
    )
    longer = (
        own[own["minutes"] < 0]
        .groupby("cell_id")
        .agg(minutes=("minutes", "min"), residents=("residents_2024", "first"))
    )
    longer_of[b] = longer
    # the same set without its reroutes (many reroutes are costed at 0 bus-km: see the report)
    kept = [i for i in lines_of[b] if routes.loc[i, "type"] != "reroute"]
    rest = own[own["route_id"].isin(kept)]
    rest_shorter = (
        rest[rest["minutes"] > 0]
        .groupby("cell_id")
        .agg(minutes=("minutes", "max"), residents=("residents_2024", "first"))
    )
    rest_lost = rest[rest["minutes"] < 0]
    net_rest = float(
        (
            (rest_shorter["minutes"] * rest_shorter["residents"]).sum()
            + (rest_lost["minutes"] * rest_lost["residents_2024"]).sum()
        )
        * TRIPS * UPTAKE * YEAR_DAYS
    )  # fmt: skip
    order = shorter.sort_values("minutes")
    median = float(
        np.interp(0.5, (order["residents"].cumsum() / order["residents"].sum()).to_numpy(),
                  order["minutes"].to_numpy())
    )  # fmt: skip
    both = float(longer.loc[longer.index.isin(shorter.index), "residents"].sum())
    if not shorter.index.isin(cells.index).all():
        stop(f"{case_id}: squares of savings_by_cell.parquet missing from population_cells")
    shorter = shorter.join(cells[["far", "in_desert"]])
    shorter_of[b] = shorter
    gross = float((shorter["minutes"] * shorter["residents"]).sum() * TRIPS * UPTAKE * YEAR_DAYS)
    table = float(part.loc[case_id, "residents_minutes_saved_gross"])
    largest_gap = max(largest_gap, abs(gross - table) / max(1.0, abs(table)))
    kinds = routes.loc[lines_of[b], "type"].map(
        {"everyday": "new", "separate": "new", "extension": "extension", "reroute": "reroute"}
    )
    changed = routes.loc[lines_of[b], "existing_line"].dropna().tolist()
    for threshold in THRESHOLDS:
        keep = shorter[shorter["minutes"] > 0] if threshold == 0 else shorter
        keep = keep[keep["minutes"] >= threshold]
        counts = {
            "all": float(keep["residents"].sum()),
            "far": float(keep.loc[keep["far"], "residents"].sum()),
            "desert": float(keep.loc[keep["in_desert"], "residents"].sum()),
        }
        rows.append(
            {
                "case_id": case_id,
                "everyday_budget_share": b,
                "horizon_days": YEAR_DAYS,
                "changes": len(lines_of[b]),
                "new_lines": int((kinds == "new").sum()),
                "extensions": int((kinds == "extension").sum()),
                "reroutes": int((kinds == "reroute").sum()),
                "existing_lines_changed": ";".join(sorted(changed)),
                "chosen_line_ids": ";".join(lines_of[b]),
                "net_minutes": float(part.loc[case_id, "net_minutes"]),
                "everyday_bus_km_per_year": float(part.loc[case_id, "everyday_cost"]),
                "net_minutes_per_bus_km": float(part.loc[case_id, "net_minutes"])
                / float(part.loc[case_id, "everyday_cost"]),
                "minutes_saved_per_trip_at_least": threshold,
                "residents_shorter_trip": counts["all"],
                "share_of_residents": counts["all"] / total["all"],
                "residents_shorter_trip_beyond_walk_limit": counts["far"],
                "share_of_residents_beyond_walk_limit": counts["far"] / total["far"],
                "residents_shorter_trip_desert_groups": counts["desert"],
                "share_of_desert_group_residents": counts["desert"] / total["desert"],
                "users_a_day_at_the_uptake": counts["all"] * UPTAKE,
                "residents_shorter_trip_without_reroutes": float(
                    rest_shorter.loc[
                        (rest_shorter["minutes"] > 0) & (rest_shorter["minutes"] >= threshold),
                        "residents",
                    ].sum()
                ),
                "net_minutes_without_reroutes": net_rest,
                "mean_minutes_saved_where_shorter": float(
                    (shorter["minutes"] * shorter["residents"]).sum() / shorter["residents"].sum()
                ),
                "median_minutes_saved_where_shorter": median,
                "residents_longer_trip": float(longer["residents"].sum()),
                "residents_longer_trip_by_at_least_the_threshold": float(
                    longer.loc[-longer["minutes"] >= threshold, "residents"].sum()
                ),
                "mean_minutes_lost_where_longer": float(
                    (-longer["minutes"] * longer["residents"]).sum() / longer["residents"].sum()
                )
                if len(longer)
                else 0.0,
                "largest_minutes_lost_in_a_square": float(-longer["minutes"].min())
                if len(longer)
                else 0.0,
                "residents_counted_as_shorter_and_as_longer": both,
            }
        )
effect = pd.DataFrame(rows)
effect.to_csv(PROCESSED / "network_effect.csv", index=False, encoding="utf-8")
print(f"  network_effect.csv: {len(effect)} rows")
sentences = []
for b, case_id in case_of.items():
    e = effect[effect["everyday_budget_share"] == b].set_index("minutes_saved_per_trip_at_least")
    one = e.loc[1.0]
    sentences.append(
        f"Budget {b:.0%} of today's bus-km, one year, low measured uptake ({UPTAKE:.4f}): "
        f"{int(one['changes'])} changes ({int(one['new_lines'])} new lines, "
        f"{int(one['extensions'])} extensions, {int(one['reroutes'])} reroutes), "
        f"{one['net_minutes']:,.0f} net person-minutes for {one['everyday_bus_km_per_year']:,.0f} "
        f"bus-km. Residents living in squares where the trip gets shorter by at least 0.5, 1, 2 "
        f"and 5 minutes: "
        + ", ".join(f"{e.loc[t, 'residents_shorter_trip']:,.0f}" for t in THRESHOLDS[1:])
        + "; of them beyond the walking limit today: "
        + ", ".join(
            f"{e.loc[t, 'residents_shorter_trip_beyond_walk_limit']:,.0f}" for t in THRESHOLDS[1:]
        )
        + f" (of {total['far']:,.0f}); in the desert groups: "
        + ", ".join(
            f"{e.loc[t, 'residents_shorter_trip_desert_groups']:,.0f}" for t in THRESHOLDS[1:]
        )
        + f" (of {total['desert']:,.0f}). Mean saving where shorter "
        f"{one['mean_minutes_saved_where_shorter']:.2f} minutes per trip (median "
        f"{one['median_minutes_saved_where_shorter']:.2f}). Residents in squares where a trip gets "
        f"longer: {one['residents_longer_trip']:,.0f} (by 1 minute or more: "
        f"{one['residents_longer_trip_by_at_least_the_threshold']:,.0f}; mean "
        f"{one['mean_minutes_lost_where_longer']:.2f}; in both counts "
        f"{one['residents_counted_as_shorter_and_as_longer']:,.0f}). Without its reroutes the set "
        f"nets {one['net_minutes_without_reroutes']:,.0f} person-minutes, and "
        f"{one['residents_shorter_trip_without_reroutes']:,.0f} residents have a trip shorter by "
        f"1 minute or more."
    )
    print("  " + sentences[-1])

# ================================================================ the map
print("The map", flush=True)
zones = gpd.read_parquet(PROCESSED / "zones.parquet").to_crs(METRIC)
today = gpd.read_parquet(PROCESSED / "bus_lines_repaired.parquet").to_crs(METRIC)
today = today[~today.geometry.isna() & ~today.geometry.is_empty]
stadium = gpd.read_parquet(PROCESSED / "allowed_ends.parquet").to_crs(METRIC)
stadium = stadium[stadium["end_id"] == "anc_stadium"].geometry.iloc[0]
desert = hexes[hexes["is_desert"].fillna(False).astype(bool)]
paths = routes.to_crs(METRIC)
every_line = [i for ids in lines_of.values() for i in ids]
x0, y0, x1, y1 = pd.concat([desert.geometry, paths.loc[every_line].geometry]).total_bounds
pad = 1500.0
LIST_STEP = 0.023  # height of one row of the list of lines, as a share of the panel
LIST_SHARE = LIST_STEP * max(len(ids) for ids in lines_of.values()) + 0.02
kind_text = {"everyday": "new line", "separate": "new line"}
fig, axes = plt.subplots(1, len(budgets), figsize=(16, 8.0), dpi=150, facecolor="white")
for ax, b in zip(np.atleast_1d(axes), budgets, strict=True):
    case_id = case_of[b]
    zones.plot(ax=ax, facecolor="#f6f6f6", edgecolor="#c9c9c9", linewidth=0.6, zorder=1)
    shorter = shorter_of[b]
    floor = 0.0
    for upper, colour in [(s[0], None) for s in SAVING_STEPS[1:]] + [(np.inf, None)]:
        step = next(c for lo, c in reversed(SAVING_STEPS) if lo < upper)
        ids = shorter.index[(shorter["minutes"] >= max(floor, SAVING_STEPS[0][0])) & (shorter["minutes"] < upper)]  # fmt: skip
        if len(ids):
            cells.loc[ids].plot(ax=ax, facecolor=step, edgecolor="none", zorder=2)
        floor = upper
    lost = longer_of[b]
    lost_ids = lost.index[(-lost["minutes"] >= SAVING_STEPS[0][0]) & lost.index.isin(cells.index)]
    if len(lost_ids):
        cells.loc[lost_ids].plot(ax=ax, facecolor=LONGER_COLOUR, edgecolor="none", zorder=2.2)
    desert.dissolve().boundary.plot(ax=ax, color=DESERT_EDGE, linewidth=1.1, zorder=3)
    today.plot(ax=ax, color="#8c8c8c", linewidth=0.6, zorder=4)
    picked = paths.loc[lines_of[b]]
    picked.plot(ax=ax, color="white", linewidth=4.6, zorder=6)
    picked.plot(ax=ax, color=LINE_COLOUR, linewidth=2.4, zorder=7)
    ax.plot(stadium.x, stadium.y, marker="*", markersize=15, color=INK, markeredgecolor="white",
            zorder=9)  # fmt: skip
    for n, (_route_id, row) in enumerate(picked.iterrows(), start=1):
        p = row.geometry.interpolate(0.5, normalized=True)
        what = kind_text.get(row["type"]) or (
            f"line {row['existing_line']} "
            + ("extended" if row["type"] == "extension" else "rerouted")
        )
        ax.annotate(str(n), (p.x, p.y), ha="center", va="center", fontsize=8.5, color=INK,
                    zorder=10, bbox={"boxstyle": "circle,pad=0.25", "fc": "white",
                                     "ec": LINE_COLOUR, "lw": 1.4})  # fmt: skip
        ax.text(0.02, 0.01 + LIST_STEP * (len(picked) - n), f"{n}  {what}, {row['length_km']:.1f} km",
                transform=ax.transAxes, fontsize=7.5, color=INK, zorder=10,
                path_effects=[pe.withStroke(linewidth=2.5, foreground="white")])  # fmt: skip
    e = effect[(effect["everyday_budget_share"] == b)
               & (effect["minutes_saved_per_trip_at_least"] == 1.0)].iloc[0]  # fmt: skip
    ax.set_title(
        f"Extra bus-km: {b:.0%} of today's network "
        f"({'headline case' if case_id == 'headline' else 'stability case'}). "
        f"{len(picked)} changes\n"
        f"{e['net_minutes']:,.0f} net person-minutes a year\n"
        f"Trip shorter by 1 minute or more: {e['residents_shorter_trip']:,.0f} residents,\n"
        f"{e['residents_shorter_trip_beyond_walk_limit']:,.0f} of them among the "
        f"{total['far']:,.0f} far from a stop today "
        f"({e['share_of_residents_beyond_walk_limit']:.0%} of the {total['far']:,.0f})",
        fontsize=9.5,
        color=INK,
        loc="left",
    )
    ax.set_xlim(x0 - pad, x1 + pad)
    # room under the map for the list of lines, so that it covers no desert group
    ax.set_ylim(y0 - pad - (y1 - y0 + 2 * pad) * LIST_SHARE / (1 - LIST_SHARE), y1 + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()
labels = ("0.5 to 1", "1 to 2", "2 to 5", "5 or more")
handles = [
    Line2D([], [], color=LINE_COLOUR, linewidth=2.4, label="new, extended or rerouted line chosen"),
    Line2D([], [], color="#8c8c8c", linewidth=0.8, label="today's bus lines"),
    *[
        Patch(facecolor=c, label=f"trip shorter by {t} min")
        for (_lo, c), t in zip(SAVING_STEPS, labels, strict=True)
    ],
    Patch(
        facecolor=LONGER_COLOUR,
        label="trip longer by 0.5 min or more ("
        + f"{effect.loc[effect['minutes_saved_per_trip_at_least'] == 0.5, 'residents_longer_trip_by_at_least_the_threshold'].max():,.0f}"
        + " residents)",
    ),
    Patch(facecolor="none", edgecolor=DESERT_EDGE, label="desert groups (far from a stop today)"),
    Line2D([], [], marker="*", linestyle="none", markersize=11, color=INK, label="stadium"),
]
fig.legend(
    handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.045), ncol=5, frameon=False,
    fontsize=8.5,
)  # fmt: skip
TITLE = (
    f"Changes to today's bus network chosen among {int((routes['type'] != 'shuttle').sum() - (routes['wider_only'] & (routes['type'] != 'shuttle')).sum()):,} "
    f"candidate lines at three budgets (Run B), and the squares where the average trip gets "
    f"shorter. Low measured uptake ({UPTAKE:.4f}), no growth, one year."
)
fig.suptitle(TITLE, fontsize=10.5, color=INK, x=0.01, y=0.99, ha="left")
NOTE = (
    "Squares count their residents, not users. Squares where the trip changes by less than 0.5 "
    "minutes are not drawn. The 1-minute line of the titles was drawn after the numbers were "
    "seen; network_effect.csv gives every threshold.\nResidents in squares where a trip gets "
    f"longer (reroutes): {effect['residents_longer_trip'].max():,.0f}. Many reroutes are costed "
    "at no bus-km: the set without them is in network_effect.csv. Bus lines and zone outlines "
    "© OpenStreetMap contributors (ODbL)."
)
fig.text(0.01, 0.008, NOTE, fontsize=8, color="#444444")
fig.tight_layout(rect=(0, 0.1, 1, 0.9))
fig.savefig(FIGURES / "network_changes.png", dpi=150, facecolor="white")
print("  figures/network_changes.png written")

# ================================================================ Run A where it picks a detour
# Among the sets of 10_stress_test.py, Run A picks a detour only in joint cases (spare buses with
# another value). The map shows one at the low uptake, picked by a rule set here so that the case
# is not picked by eye: the detour must drive the path of routes.parquet in that case (path_rule
# "stored" in matchday_scores.parquet), so that the streets drawn are the streets timed and the
# everyday lines run where the shuttle runs; then the smallest detour cap, then the shortest
# horizon. With main roads timed faster the shuttle is timed on other streets than its lines
# (07b_detour_paths.py), which this map could not draw. Nothing is chosen here.
CASE_WORDS = {
    "fleet_slack_share=0.1": "10% spare buses",
    "bus_speed_main_road_kmh=0": "main roads not timed faster",
    "bus_speed_matchday_kmh=15": "shuttles at 15 km/h",
    "uptake=middle": "middle uptake",
    "uptake=high": "high uptake",
}
print("Run A where it picks a detour", flush=True)
bent = chosen[
    (chosen["run"] == "run_a") & (chosen["fans_minutes_lost"] > 0) & (chosen["uptake"] == "low")
].sort_values(["detour_cap_minutes", "horizon_days", "case_id"])  # smallest cap, then horizon
path_rule = pd.read_parquet(
    PROCESSED / "matchday_scores.parquet",
    columns=["route_id", "bus_speed_matchday_kmh", "bus_speed_main_road_kmh", "path_rule"],
).drop_duplicates()
on_stored = set(
    map(tuple, path_rule[path_rule["path_rule"] == "stored"].drop(columns="path_rule").to_numpy())
)


def drives_stored_path(row):
    """True when every shuttle of the set drives its path of routes.parquet in the row's case."""
    ids = [i for i in str(row["chosen_route_ids"]).split(";") if i.startswith("sh_")]
    key = (float(row["bus_speed_matchday_kmh"]), float(row["bus_speed_main_road_kmh"]))
    return all((i, *key) in on_stored for i in ids)


n_bent = len(bent)
bent = bent[bent.apply(drives_stored_path, axis=1)] if len(bent) else bent
print(f"  {n_bent} solves pick a detour at the low uptake; {len(bent)} of them on its stored path")
DETOUR_SENTENCE = "Run A picks no detour at the low uptake in any case of chosen_sets.csv."
if len(bent):
    pick = bent.iloc[0]
    same = (chosen["case_id"] == pick["case_id"]) & (chosen["horizon_days"] == pick["horizon_days"])
    same &= chosen["detour_cap_minutes"] == pick["detour_cap_minutes"]
    free = chosen[same & (chosen["run"] == "direct_plus_lines")].iloc[0]
    usual = chosen[same & (chosen["run"] == "usual_approach")].iloc[0]
    ids = [i for i in str(pick["chosen_route_ids"]).split(";") if i]
    shuttle_ids = [i for i in ids if routes.loc[i, "type"] == "shuttle"]
    line_ids = [i for i in ids if routes.loc[i, "type"] != "shuttle"]
    detour_ids = [i for i in shuttle_ids if routes.loc[i, "pattern"] != "direct"]
    replaced = [
        i for i in str(usual["chosen_route_ids"]).split(";")
        if i and routes.loc[i, "pickup"] in set(routes.loc[detour_ids, "pickup"])
    ]  # fmt: skip
    own = pq.read_table(
        PROCESSED / "savings_by_cell.parquet",
        filters=[
            ("route_id", "in", line_ids),
            ("stop_definition", "==", pick["stop_definition"]),
            ("bus_speed_everyday_kmh", "==", float(pick["bus_speed_everyday_kmh"])),
            ("existing_headway_factor", "==", float(pick["existing_headway_factor"])),
            ("destinations", "==", pick["destinations"]),
        ],
        columns=["route_id", "cell_id", "minutes_saved_per_trip"],
    ).to_pandas()
    own["minutes"] = np.minimum(own["minutes_saved_per_trip"], float(pick["saving_cap_minutes"]))
    gain = own[own["minutes"] > 0].groupby("cell_id")["minutes"].max()
    fig, ax = plt.subplots(figsize=(11, 7.6), dpi=150, facecolor="white")
    zones.plot(ax=ax, facecolor="#f6f6f6", edgecolor="#c9c9c9", linewidth=0.6, zorder=1)
    floor = SAVING_STEPS[0][0]
    for (lo, colour), hi in zip(
        SAVING_STEPS, [x[0] for x in SAVING_STEPS[1:]] + [np.inf], strict=True
    ):
        ids_step = gain.index[(gain >= max(lo, floor)) & (gain < hi) & gain.index.isin(cells.index)]
        if len(ids_step):
            cells.loc[ids_step].plot(ax=ax, facecolor=colour, edgecolor="none", zorder=2)
    desert.dissolve().boundary.plot(ax=ax, color=DESERT_EDGE, linewidth=1.1, zorder=3)
    today.plot(ax=ax, color="#8c8c8c", linewidth=0.6, zorder=4)
    paths.loc[[i for i in shuttle_ids if i not in detour_ids]].plot(
        ax=ax, color=INK, linewidth=1.2, linestyle=(0, (4, 2)), zorder=5
    )
    paths.loc[replaced].plot(ax=ax, color=DETOUR_COLOUR, linewidth=1.6, linestyle=(0, (2, 2)), zorder=8.5)  # fmt: skip
    # the lines run where the bent shuttle runs: wide under it, so that both can be seen
    paths.loc[line_ids].plot(ax=ax, color="white", linewidth=8.0, zorder=6.5)
    paths.loc[line_ids].plot(ax=ax, color=LINE_COLOUR, linewidth=6.0, zorder=7)
    paths.loc[detour_ids].plot(ax=ax, color=DETOUR_COLOUR, linewidth=2.2, zorder=8)
    ax.plot(stadium.x, stadium.y, marker="*", markersize=16, color=INK, markeredgecolor="white",
            zorder=9)  # fmt: skip
    bx0, by0, bx1, by1 = paths.loc[shuttle_ids + line_ids + replaced].total_bounds
    ax.set_xlim(bx0 - pad, bx1 + pad)
    ax.set_ylim(by0 - pad, by1 + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()
    av = pd.read_csv(PROCESSED / "detour_availability.csv", encoding="utf-8")
    av = av[(av["case_id"] == pick["case_id"]) & (av["horizon_days"] == pick["horizon_days"])
            & (av["detour_cap_minutes"] == pick["detour_cap_minutes"])].iloc[0]  # fmt: skip
    DETOUR_SENTENCE = (
        f"Run A where it picks a detour at the low measured uptake ({UPTAKE:.4f}): case "
        f"'{pick['case_id']}', {pick['detour_cap_minutes']:g}-minute cap, "
        f"{pick['horizon_days']:g} days. The shuttle {detour_ids[0]} adds "
        f"{av['nearest_detour_minutes_per_fan']:.1f} minutes per fan. Fans lose "
        f"{pick['fans_minutes_lost']:,.0f} person-minutes over all matches; residents save "
        f"{pick['residents_minutes_saved']:,.0f}; net {pick['net_minutes']:,.0f}. Buses after a "
        f"match: {pick['buses_post_match']:.1f} against {usual['buses_post_match']:.1f} for the "
        f"direct shuttles and {pick['fleet_available_matchday']:.0f} bought. Lines chosen freely "
        f"with every shuttle direct net {free['net_minutes']:,.0f}."
    )
    ax.set_title(
        "Run A where it picks a detour ("
        + ", ".join(CASE_WORDS.get(w, w) for w in str(pick["case_id"]).split(" + "))
        + f", {pick['detour_cap_minutes']:g}-minute cap, {pick['horizon_days'] / 365:g} years, "
        "low uptake)\n"
        f"The bent shuttle adds {av['nearest_detour_minutes_per_fan']:.1f} minutes per fan: fans "
        f"lose {pick['fans_minutes_lost']:,.0f} person-minutes, residents save "
        f"{pick['residents_minutes_saved']:,.0f}, net {pick['net_minutes']:,.0f}\n"
        f"It needs {pick['buses_post_match']:.1f} buses after a match against "
        f"{usual['buses_post_match']:.1f} for the direct shuttles ({pick['fleet_available_matchday']:.0f} bought)\n"
        f"The same budget with every shuttle direct and lines chosen freely nets "
        f"{free['net_minutes']:,.0f}",
        fontsize=9.5, color=INK, loc="left",
    )  # fmt: skip
    fig.legend(
        handles=[
            Line2D([], [], color=DETOUR_COLOUR, linewidth=2.2, label="shuttle bent through a desert group"),
            Line2D([], [], color=DETOUR_COLOUR, linewidth=1.4, linestyle=(0, (2, 2)),
                   label="the direct route it replaces"),
            Line2D([], [], color=INK, linewidth=1.2, linestyle=(0, (4, 2)), label="other shuttles, direct"),
            Line2D([], [], color=LINE_COLOUR, linewidth=6.0, label="everyday lines Run A runs"),
            Line2D([], [], color="#8c8c8c", linewidth=0.8, label="today's bus lines"),
            *[Patch(facecolor=c, label=f"trip shorter by {t} min")
              for (_lo, c), t in zip(SAVING_STEPS, labels, strict=True)],
            Patch(facecolor="none", edgecolor=DESERT_EDGE, label="desert groups"),
            Line2D([], [], marker="*", linestyle="none", markersize=11, color=INK, label="stadium"),
        ],
        loc="lower center", bbox_to_anchor=(0.5, 0.03), ncol=4, frameon=False, fontsize=8,
    )  # fmt: skip
    fig.text(
        0.01, 0.008,
        "A joint case, not the headline: in the headline case (no spare bus) no detour can be "
        "chosen.\nThe line run with the shuttle left direct saves residents the same minutes. "
        "Squares count their residents, not users. © OpenStreetMap contributors (ODbL).",
        fontsize=8, color="#444444",
    )  # fmt: skip
    fig.tight_layout(rect=(0, 0.13, 1, 1))
    fig.savefig(FIGURES / "run_a_detour.png", dpi=150, facecolor="white")
    print("  figures/run_a_detour.png written")
print("  " + DETOUR_SENTENCE)
sentences.append(DETOUR_SENTENCE)

# ================================================================ merge tests
print("Merge tests", flush=True)
check(
    "the gross minutes saved recomputed here equal chosen_sets.csv for each budget",
    largest_gap <= TOL,
    f"largest relative difference {largest_gap:.2e} over {len(case_of)} sets",
)
shares = effect[[c for c in effect.columns if c.startswith("share_")]]
check(
    "every share lies between 0 and 1",
    bool(((shares >= 0) & (shares <= 1)).all().all()),
    f"smallest {shares.min().min():.3f}, largest {shares.max().max():.3f}",
)
falls = all(
    g.sort_values("minutes_saved_per_trip_at_least")[
        "residents_shorter_trip"
    ].is_monotonic_decreasing
    for _b, g in effect.groupby("everyday_budget_share")
)
check("a higher threshold never counts more residents", falls, f"{len(THRESHOLDS)} thresholds")
check(
    "each budget's set fits its budget",
    bool((part["everyday_cost"] <= part["everyday_budget"] + 1e-6).all()),
    f"largest bus-km over budget {(part['everyday_cost'] - part['everyday_budget']).max():,.0f}",
)
texts = [
    *sentences,
    TITLE,
    NOTE,
    " ".join(effect.columns),
    " ".join(h.get_label() for h in handles),
]
found = [w for w in FORBIDDEN_WORDS if any(re.search(rf"\b{w}\b", t, re.IGNORECASE) for t in texts)]
check("no sentence, column or label holds a forbidden word", not found, f"found {found}")
print("All merge tests pass.")
