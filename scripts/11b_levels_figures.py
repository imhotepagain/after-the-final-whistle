"""The four levels side by side, from the tables of 10_stress_test.py: three figures, one table.

Reads   chosen_sets.csv                the sets chosen at each level, case, detour cap and horizon
        savings_by_cell.parquet        minutes saved per trip, per line and square
                                       (only the rows of the lines chosen in the headline case)
        routes.parquet, population_cells.parquet, hexagons.parquet, zones.parquet,
        bus_lines_repaired.parquet, allowed_ends.parquet, uptake_measured.csv
        config/assumptions.yaml        trips a day, the walking limit
Writes  data/processed/levels_effect.csv  per level and per threshold of minutes saved per trip:
                                          residents living in squares where the trip gets shorter
        figures/levels_ladder.png      the four levels in the headline case, one year
        figures/levels_by_case.png     the three levels above the usual approach in every case
        figures/levels_map.png         the lines each level keeps or opens, on today's network

Nothing is chosen or solved here: the script describes sets that 10_stress_test.py chose.
Residents of squares are counted, not users: the uptake is what turns them into minutes.

The tables may sit in another checkout: set ROUTE_SOURCE_ROOT to its folder. Outputs are
written in this checkout.

Run it:  uv run python scripts/11b_levels_figures.py
"""

import os
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import yaml
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from common import FIGURES, PROCESSED, ROOT

SOURCE = Path(os.environ.get("ROUTE_SOURCE_ROOT", ROOT))
TABLES = SOURCE / "data" / "processed"
with open(SOURCE / "config" / "assumptions.yaml", encoding="utf-8") as f:
    A = yaml.safe_load(f)
with open(SOURCE / "config" / "tangier.yaml", encoding="utf-8") as f:
    METRIC = yaml.safe_load(f)["crs"]["metric"]

YEAR_DAYS = 365
THRESHOLDS = (0.0, 0.5, 1.0, 2.0, 5.0)  # minutes saved per trip; 0 means any saving above 0
FORBIDDEN_WORDS = ("served", "riders", "wins", "best", "optimal", "worst")
LEVELS = ["usual_approach", "run_a", "direct_plus_lines", "run_b"]
LEVEL_TEXT = {
    "usual_approach": "Usual approach\ndirect shuttles, then nothing",
    "run_a": "Run A\na line only on the path of a shuttle picked",
    "direct_plus_lines": "Direct shuttles, lines chosen freely\namong the shuttle paths, bent or not",
    "run_b": "Run B\ndirect shuttles, any change to today's network",
}
LEVEL_SHORT = {
    "run_a": "Run A",
    "direct_plus_lines": "Direct shuttles, lines free among shuttle paths",
    "run_b": "Run B",
}
INK, MUTED, GRID = "#191919", "#666666", "#e3e3e3"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"  # three hues told apart in every pair
LEVEL_COLOUR = {"run_a": ORANGE, "direct_plus_lines": AQUA, "run_b": BLUE}
SAVING_STEPS = ((0.5, "#b6d5f8"), (1.0, "#6aabf1"), (2.0, "#2370cd"), (5.0, "#0e3d7e"))
LINE_COLOUR, DESERT_EDGE, LONGER_COLOUR = "#d9622b", "#3d0c00", "#c2185b"


def stop(message):
    raise SystemExit(f"STOP: {message}")


def single(name):
    return A[name]["values"][0]


def check(name, ok, proof):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {proof}", flush=True)
    if not ok:
        stop(f"merge test failed: {name}")


def read(name, **keywords):
    return pd.read_csv(TABLES / name, encoding="utf-8", **keywords)


# ================================================================ the chosen sets
print(f"Tables read from {TABLES}", flush=True)
chosen = read("chosen_sets.csv")
missing = sorted(set(LEVELS) - set(chosen["run"]))
if missing:
    stop(f"chosen_sets.csv has no rows for {missing}")
cap_max = chosen["detour_cap_minutes"].max()
head = chosen[(chosen["case_id"] == "headline") & (chosen["horizon_days"] == YEAR_DAYS)]
spread = head.groupby("run")["net_minutes"].nunique().max()
if spread != 1:
    stop("the headline case differs between detour caps: a figure for one cap would hide it")
head = head[head["detour_cap_minutes"] == cap_max].set_index("run").loc[LEVELS]
routes = gpd.read_parquet(TABLES / "routes.parquet").set_index("route_id")
shuttles_of, lines_of = {}, {}
for level in LEVELS:
    ids = [i for i in str(head.loc[level, "chosen_route_ids"]).split(";") if i]
    gone = [i for i in ids if i not in routes.index]
    if gone:
        stop(f"{level}: chosen routes not in routes.parquet: {gone}")
    shuttles_of[level] = [i for i in ids if routes.loc[i, "type"] == "shuttle"]
    lines_of[level] = [i for i in ids if routes.loc[i, "type"] != "shuttle"]
bent = {lv: [i for i in ids if len(routes.loc[i, "via"])] for lv, ids in shuttles_of.items()}

uptake_file = read("uptake_measured.csv")
summary = uptake_file[
    (uptake_file["kind"] == "summary") & (uptake_file["line"] == head["uptake"].iloc[0])
]
low = summary[summary["walk_threshold_minutes"] == summary["walk_threshold_minutes"].max()]
if len(low) != 1:
    stop(f"uptake_measured.csv has {len(low)} summary rows '{head['uptake'].iloc[0]}'")
UPTAKE = float(low["ratio"].iloc[0])
TRIPS = float(single("trips_per_day"))
FAR_MINUTES = float(single("desert_walk_minutes"))
BUDGET = float(head["everyday_budget_share"].iloc[0])
print(
    f"  headline case, {YEAR_DAYS} days, uptake {UPTAKE:.5f}, budget {BUDGET:.0%} of today's "
    f"bus-km; shuttles with a detour in the chosen sets: "
    + ", ".join(f"{lv} {len(ids)}" for lv, ids in bent.items())
)

# ================================================================ savings of the chosen lines
print("Savings of the chosen lines, square by square", flush=True)
one = head.iloc[0]
wanted = sorted({i for ids in lines_of.values() for i in ids})
savings = pq.read_table(
    TABLES / "savings_by_cell.parquet",
    filters=[
        ("route_id", "in", wanted),
        ("stop_definition", "==", one["stop_definition"]),
        ("bus_speed_everyday_kmh", "==", float(one["bus_speed_everyday_kmh"])),
        ("existing_headway_factor", "==", float(one["existing_headway_factor"])),
        ("destinations", "==", one["destinations"]),
    ],
    columns=["route_id", "cell_id", "minutes_saved_per_trip", "residents_2024"],
).to_pandas()
if sorted(savings["route_id"].unique()) != wanted:
    stop("some chosen lines have no row in savings_by_cell.parquet at the headline values")
savings["minutes"] = np.minimum(savings["minutes_saved_per_trip"], float(one["saving_cap_minutes"]))

cells = gpd.read_parquet(TABLES / "population_cells.parquet")[
    ["cell_id", "population", "walk_min", "geometry"]
].to_crs(METRIC)
hexes = gpd.read_parquet(TABLES / "hexagons.parquet")[["hex_id", "is_desert", "geometry"]]
hexes = hexes.to_crs(METRIC)
desert = hexes[hexes["is_desert"].fillna(False).astype(bool)]
centres = gpd.GeoDataFrame(cells[["cell_id"]], geometry=cells.geometry.centroid, crs=METRIC)
joined = gpd.sjoin(centres, desert, how="left")
in_desert = joined.groupby(level=0)["hex_id"].first().notna()
cells["in_desert"] = in_desert.reindex(cells.index).fillna(False).to_numpy(bool)
cells["far"] = (cells["walk_min"] > FAR_MINUTES).to_numpy(bool)
cells = cells.set_index("cell_id")
total = {
    "all": float(cells["population"].sum()),
    "far": float(cells.loc[cells["far"], "population"].sum()),
    "desert": float(cells.loc[cells["in_desert"], "population"].sum()),
}

rows, shorter_of, longer_of, largest_gap = [], {}, {}, 0.0
for level in LEVELS:
    own = savings[savings["route_id"].isin(lines_of[level])]
    shorter = (
        own[own["minutes"] > 0]
        .groupby("cell_id")
        .agg(minutes=("minutes", "max"), residents=("residents_2024", "first"))
        .join(cells[["far", "in_desert"]])
    )
    longer = (
        own[own["minutes"] < 0]
        .groupby("cell_id")
        .agg(minutes=("minutes", "min"), residents=("residents_2024", "first"))
    )
    shorter_of[level], longer_of[level] = shorter, longer
    gross = float((shorter["minutes"] * shorter["residents"]).sum() * TRIPS * UPTAKE * YEAR_DAYS)
    table = float(head.loc[level, "residents_minutes_saved_gross"])
    largest_gap = max(largest_gap, abs(gross - table) / max(1.0, abs(table)))
    cost = float(head.loc[level, "everyday_cost"])
    for threshold in THRESHOLDS:
        keep = shorter[(shorter["minutes"] > 0) & (shorter["minutes"] >= threshold)]
        rows.append(
            {
                "level": level,
                "case_id": "headline",
                "horizon_days": YEAR_DAYS,
                "shuttles_with_a_detour": len(bent[level]),
                "everyday_lines": len(lines_of[level]),
                "everyday_line_ids": ";".join(lines_of[level]),
                "net_minutes": float(head.loc[level, "net_minutes"]),
                "fans_minutes_lost": float(head.loc[level, "fans_minutes_lost"]),
                "everyday_bus_km_per_year": cost,
                "net_minutes_per_bus_km": float(head.loc[level, "net_minutes"]) / cost
                if cost
                else 0.0,
                "minutes_saved_per_trip_at_least": threshold,
                "residents_shorter_trip": float(keep["residents"].sum()),
                "residents_shorter_trip_beyond_walk_limit": float(
                    keep.loc[keep["far"], "residents"].sum()
                ),
                "residents_shorter_trip_desert_groups": float(
                    keep.loc[keep["in_desert"], "residents"].sum()
                ),
                "residents_longer_trip": float(longer["residents"].sum()),
            }
        )
effect = pd.DataFrame(rows)
PROCESSED.mkdir(parents=True, exist_ok=True)
effect.to_csv(PROCESSED / "levels_effect.csv", index=False, encoding="utf-8")
print(f"  levels_effect.csv: {len(effect)} rows")
for level in LEVELS[1:]:
    e = effect[effect["level"] == level].set_index("minutes_saved_per_trip_at_least")
    print(
        f"  {level}: {int(e.loc[0.0, 'everyday_lines'])} lines "
        f"({e.loc[0.0, 'everyday_line_ids']}), {e.loc[0.0, 'net_minutes']:,.0f} net "
        f"person-minutes for {e.loc[0.0, 'everyday_bus_km_per_year']:,.0f} bus-km "
        f"({e.loc[0.0, 'net_minutes_per_bus_km']:.2f} per bus-km). Residents in squares where "
        f"the trip gets shorter by more than 0, at least 0.5, 1, 2 and 5 minutes: "
        + ", ".join(f"{e.loc[t, 'residents_shorter_trip']:,.0f}" for t in THRESHOLDS)
        + f"; of them beyond the walking limit today (of {total['far']:,.0f}): "
        + ", ".join(f"{e.loc[t, 'residents_shorter_trip_beyond_walk_limit']:,.0f}" for t in THRESHOLDS)
        + f"; in the desert groups (of {total['desert']:,.0f}): "
        + ", ".join(f"{e.loc[t, 'residents_shorter_trip_desert_groups']:,.0f}" for t in THRESHOLDS)
        + f". Residents in squares where a trip gets longer: {e.loc[0.0, 'residents_longer_trip']:,.0f}."
    )  # fmt: skip

# ================================================================ every case
wide = chosen.pivot_table(
    index=["case_id", "detour_cap_minutes", "horizon_days"], columns="run", values="net_minutes"
)[LEVELS]
order_ok = (wide["run_a"] <= wide["direct_plus_lines"] + 1e-6) & (
    wide["direct_plus_lines"] <= wide["run_b"] + 1e-6
)
a_positive = wide["run_a"] > 0
by_horizon = a_positive.groupby(level="horizon_days").agg(["sum", "size"])
print(
    f"  every case, cap and horizon ({len(wide)} rows): Run A <= direct shuttles with free lines "
    f"<= Run B in {int(order_ok.sum())}; Run A above the usual approach in "
    + ", ".join(f"{int(r['sum'])} of {int(r['size'])} at {int(h)} days" for h, r in by_horizon.iterrows())
)  # fmt: skip
year = wide.xs(YEAR_DAYS, level="horizon_days").xs(cap_max, level="detour_cap_minutes")
year = year.sort_values(["run_a", "run_b"])

# ================================================================ figure 1: the ladder
print("Figures", flush=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": GRID})
caveat = (
    f"Headline case: low measured uptake ({UPTAKE:.2%} of residents near the line use it), no "
    f"growth, no spare bus, at most {BUDGET:.0%} more bus-km than today. Net = residents' minutes "
    "saved less minutes lost by fans and by today's passengers.\nRun B can never be below the "
    "other levels: every line they may run, Run B may run too. The gaps, not the order, are the "
    "result."
)
fig, (left, right) = plt.subplots(
    1, 2, figsize=(13, 4.9), dpi=150, facecolor="white", sharey=True,
    gridspec_kw={"width_ratios": [1.5, 1], "wspace": 0.06},
)  # fmt: skip
y = np.arange(len(LEVELS))[::-1]
net = head["net_minutes"].to_numpy(float)
cost = head["everyday_cost"].to_numpy(float)
per_km = np.divide(net, cost, out=np.zeros_like(net), where=cost > 0)
for ax, values, fmt, title in (
    (left, net, "{:,.0f}", "Net person-minutes a year"),
    (right, per_km, "{:.2f}", "Net person-minutes per extra bus-km"),
):
    ax.barh(y, values, height=0.46, color=BLUE, zorder=3)
    for yy, v in zip(y, values, strict=True):
        ax.text(v + values.max() * 0.015, yy, fmt.format(v), va="center", fontsize=10.5, color=INK)
    ax.set_xlim(0, values.max() * 1.2)
    ax.set_title(title, fontsize=10.5, loc="left", color=INK)
    ax.xaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}" if ax is left else "{x:.1f}"))  # fmt: skip
    ax.tick_params(axis="x", labelsize=8.5, colors=MUTED, length=0)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8, zorder=0)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
left.set_yticks(y)
left.set_yticklabels(
    [
        f"{LEVEL_TEXT[lv]}\n{c:,.0f} bus-km a year, {len(lines_of[lv])} "
        + ("changes to the network" if lv == "run_b" else "everyday lines")
        for lv, c in zip(LEVELS, cost, strict=True)
    ],
    fontsize=9.5, color=INK, linespacing=1.35,
)  # fmt: skip
fig.suptitle(
    "The four levels in the headline case, over one year", x=0.012, y=0.985, ha="left",
    fontsize=13, color=INK,
)  # fmt: skip
fig.text(0.012, 0.012, caveat, fontsize=8.3, color=MUTED, va="bottom", linespacing=1.4)
fig.subplots_adjust(left=0.285, right=0.985, top=0.86, bottom=0.2)
fig.savefig(FIGURES / "levels_ladder.png")
plt.close(fig)

# ================================================================ figure 2: every case
fig, ax = plt.subplots(figsize=(13, 10.6), dpi=150, facecolor="white")
rows_y = np.arange(len(year))
for yy, (_case, row) in zip(rows_y, year.iterrows(), strict=True):
    ax.plot([row["run_a"], row["run_b"]], [yy, yy], color=GRID, linewidth=1.4, zorder=1)
for level in LEVELS[1:]:
    ax.scatter(year[level], rows_y, s=44, color=LEVEL_COLOUR[level], edgecolor="white",
               linewidth=1.0, zorder=3, label=LEVEL_SHORT[level])  # fmt: skip
ax.set_xscale("log")
ax.set_yticks(rows_y)
ax.set_yticklabels(
    [c.replace("_", " ").replace("=", " = ") for c in year.index], fontsize=8.3, color=INK
)
ax.get_yticklabels()[list(year.index).index("headline")].set_fontweight("bold")
ax.xaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
ax.tick_params(axis="x", labelsize=8.5, colors=MUTED, length=0)
ax.tick_params(axis="y", length=0)
ax.grid(axis="x", color=GRID, linewidth=0.8, zorder=0)
ax.set_ylim(-0.8, len(year) - 0.2)
for side in ("top", "right", "left", "bottom"):
    ax.spines[side].set_visible(False)
ax.set_xlabel(
    "Net person-minutes over one year, against the usual approach (which is 0 in every case).\n"
    "The scale multiplies by 10 at each step.", fontsize=8.8, color=MUTED, loc="left",
    linespacing=1.4,
)  # fmt: skip
ax.legend(
    loc="lower left",
    bbox_to_anchor=(-0.01, 1.0),
    ncol=3,
    frameon=False,
    fontsize=9.5,
    handletextpad=0.2,
    columnspacing=1.6,
    borderaxespad=0.2,
)
n_cases = len(year)
fig.suptitle(
    f"The three levels above the usual approach in each of the {n_cases} cases, over one year",
    x=0.012, y=0.985, ha="left", fontsize=13, color=INK,
)  # fmt: skip
fig.text(
    0.012, 0.955,
    f"Run A is above the usual approach in {int((year['run_a'] > 0).sum())} of {n_cases} cases "
    f"(from {year['run_a'].min():,.0f} to {year['run_a'].max():,.0f} person-minutes). Each case "
    "changes one setting of the headline case, or two or three for the joint cases;\n"
    f"detour cap {cap_max:g} minutes. Run B can never be below the other levels: that order holds "
    "by construction.",
    fontsize=8.8, color=MUTED, va="top", linespacing=1.4,
)  # fmt: skip
fig.subplots_adjust(left=0.415, right=0.975, top=0.875, bottom=0.08)
fig.savefig(FIGURES / "levels_by_case.png")
plt.close(fig)

# ================================================================ figure 3: the map
zones = gpd.read_parquet(TABLES / "zones.parquet").to_crs(METRIC)
today = gpd.read_parquet(TABLES / "bus_lines_repaired.parquet").to_crs(METRIC)
today = today[~today.geometry.isna() & ~today.geometry.is_empty]
stadium = gpd.read_parquet(TABLES / "allowed_ends.parquet").to_crs(METRIC)
stadium = stadium[stadium["end_id"] == "anc_stadium"].geometry.iloc[0]
paths = routes.to_crs(METRIC)
shown = LEVELS[1:]
every = [i for lv in shown for i in lines_of[lv] + shuttles_of[lv]]
x0, y0, x1, y1 = pd.concat([desert.geometry, paths.loc[every].geometry]).total_bounds
pad = 1500.0
LIST_STEP = 0.03
kind_text = {"everyday": "new line", "separate": "new line"}
panel_title = {
    "run_a": "Run A: a line only on the path of a shuttle picked",
    "direct_plus_lines": "Direct shuttles; lines free among shuttle paths",
    "run_b": "Run B: direct shuttles; any change to the network",
}
fig, axes = plt.subplots(1, len(shown), figsize=(16.5, 6.9), dpi=150, facecolor="white")
for ax, level in zip(axes, shown, strict=True):
    zones.plot(ax=ax, facecolor="#f6f6f6", edgecolor="#c9c9c9", linewidth=0.6, zorder=1)
    shorter = shorter_of[level]
    edges = [s[0] for s in SAVING_STEPS] + [np.inf]
    for (lo, colour), hi in zip(SAVING_STEPS, edges[1:], strict=True):
        ids = shorter.index[(shorter["minutes"] >= lo) & (shorter["minutes"] < hi)]
        if len(ids):
            cells.loc[ids].plot(ax=ax, facecolor=colour, edgecolor="none", zorder=2)
    lost = longer_of[level]
    lost_ids = lost.index[(-lost["minutes"] >= SAVING_STEPS[0][0]) & lost.index.isin(cells.index)]
    if len(lost_ids):
        cells.loc[lost_ids].plot(ax=ax, facecolor=LONGER_COLOUR, edgecolor="none", zorder=2.2)
    desert.dissolve().boundary.plot(ax=ax, color=DESERT_EDGE, linewidth=1.1, zorder=3)
    today.plot(ax=ax, color="#8c8c8c", linewidth=0.6, zorder=4)
    paths.loc[shuttles_of[level]].plot(ax=ax, color=INK, linewidth=1.3, linestyle=(0, (4, 2.5)), zorder=5)  # fmt: skip
    picked = paths.loc[lines_of[level]]
    picked.plot(ax=ax, color="white", linewidth=4.6, zorder=6)
    picked.plot(ax=ax, color=LINE_COLOUR, linewidth=2.4, zorder=7)
    ax.plot(stadium.x, stadium.y, marker="*", markersize=15, color=INK, markeredgecolor="white", zorder=9)  # fmt: skip
    for n, (_route_id, row) in enumerate(picked.iterrows(), start=1):
        p = row.geometry.interpolate(0.35 + 0.3 * (n % 2), normalized=True)
        if row["type"] in kind_text:
            via = "through a far district" if len(row["via"]) else "on a direct shuttle path"
            what = f"new line {via}"
        else:
            what = f"line {row['existing_line']} " + ("extended" if row["type"] == "extension" else "rerouted")  # fmt: skip
        ax.annotate(str(n), (p.x, p.y), ha="center", va="center", fontsize=8.5, color=INK,
                    zorder=10, bbox={"boxstyle": "circle,pad=0.25", "fc": "white",
                                     "ec": LINE_COLOUR, "lw": 1.4})  # fmt: skip
        ax.text(0.02, 0.012 + LIST_STEP * (len(picked) - n), f"{n}  {what}, {row['length_km']:.1f} km",
                transform=ax.transAxes, fontsize=8.6, color=INK, zorder=10,
                path_effects=[pe.withStroke(linewidth=2.5, foreground="white")])  # fmt: skip
    e = effect[effect["level"] == level].set_index("minutes_saved_per_trip_at_least")
    ax.set_title(
        f"{panel_title[level]}\n"
        f"{e.loc[0.0, 'net_minutes']:,.0f} net person-minutes a year, "
        f"{e.loc[0.0, 'everyday_bus_km_per_year']:,.0f} bus-km\n"
        f"Trip shorter at all: {e.loc[0.0, 'residents_shorter_trip']:,.0f} residents; "
        f"by 1 minute or more: {e.loc[1.0, 'residents_shorter_trip']:,.0f}\n"
        f"Of the {total['far']:,.0f} far from a stop today: "
        f"{e.loc[0.0, 'residents_shorter_trip_beyond_walk_limit']:,.0f} and "
        f"{e.loc[1.0, 'residents_shorter_trip_beyond_walk_limit']:,.0f}",
        fontsize=10, loc="left", color=INK, linespacing=1.4,
    )  # fmt: skip
    ax.set_xlim(x0 - pad, x1 + pad)
    ax.set_ylim(y0 - pad, y1 + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()
handles = [
    Line2D([], [], color=LINE_COLOUR, linewidth=2.4, label="everyday line kept or opened"),
    Line2D([], [], color=INK, linewidth=1.3, linestyle=(0, (4, 2.5)), label="match-day shuttle (all direct here)"),
    Line2D([], [], color="#8c8c8c", linewidth=0.8, label="today's bus lines"),
    Line2D([], [], color=DESERT_EDGE, linewidth=1.1, label="districts far from a bus stop (desert groups)"),
    Line2D([], [], marker="*", markersize=12, color=INK, linestyle="none", label="stadium"),
] + [
    Patch(facecolor=c, label=f"trip shorter by {lo:g} to {hi:g} min" if np.isfinite(hi) else f"by {lo:g} min or more")
    for (lo, c), hi in zip(SAVING_STEPS, [s[0] for s in SAVING_STEPS[1:]] + [np.inf], strict=True)
] + [Patch(facecolor=LONGER_COLOUR, label="trip longer by 0.5 min or more")]  # fmt: skip
fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False, fontsize=8.8,
           bbox_to_anchor=(0.5, 0.05), columnspacing=1.6, handletextpad=0.5)  # fmt: skip
fig.suptitle(
    "What each level keeps or opens after the tournament: headline case, one year",
    x=0.012, y=0.985, ha="left", fontsize=13, color=INK,
)  # fmt: skip
map_caveat = (
    f"Low measured uptake ({UPTAKE:.2%}), no growth, no spare bus, at most {BUDGET:.0%} more "
    "bus-km than today. Residents of squares are counted, not users. In this case no shuttle is "
    "bent at any level: no detour fits the fleet."
)
fig.text(0.012, 0.012, map_caveat, fontsize=8.6, color=MUTED, va="bottom")
fig.subplots_adjust(left=0.01, right=0.99, top=0.79, bottom=0.13, wspace=0.03)
fig.savefig(FIGURES / "levels_map.png")
plt.close(fig)

# ================================================================ merge tests
print("Merge tests", flush=True)
check(
    "the minutes of the chosen lines rebuild the table",
    largest_gap < 1e-6,
    f"largest relative gap to residents_minutes_saved_gross {largest_gap:.2e}",
)
check(
    "the order of the levels holds in every case, cap and horizon",
    bool(order_ok.all()),
    f"{int(order_ok.sum())} of {len(order_ok)} rows",
)
check(
    "no shuttle is bent in the headline sets drawn on the map",
    all(len(ids) == 0 for ids in bent.values()),
    ", ".join(f"{lv} {len(ids)}" for lv, ids in bent.items()),
)
texts = [caveat, map_caveat, *LEVEL_TEXT.values(), *panel_title.values(), *LEVEL_SHORT.values()]
found = sorted({w for w in FORBIDDEN_WORDS for t in texts if w in t.lower()})
check("the figures hold none of the words ruled out", not found, f"found {found}")
print("Wrote figures/levels_ladder.png, levels_by_case.png, levels_map.png", flush=True)
