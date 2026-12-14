"""How far the chosen lines reach into each desert group, and how far any candidate could.

Reads   chosen_sets.csv                the sets chosen by 10_stress_test.py
        savings_by_cell.parquet        minutes saved per trip, per line and square (only the rows
                                       of the squares of the desert groups, at the headline values)
        routes.parquet, population_cells.parquet, hexagons.parquet, desert_centres.parquet,
        zones.parquet, bus_lines_repaired.parquet, allowed_ends.parquet
Writes  data/processed/desert_reach.csv   per desert group, per set and per threshold of minutes
                                          saved per trip: residents of the group living in squares
                                          where the trip gets shorter by at least that much
        figures/desert_reach.png       share of each group's residents, set by set
        figures/desert_reach_map.png   the squares of the desert groups, at two budgets

Two limits are computed beside the chosen sets: the largest saving that any one candidate line
gives each square, among the lines on shuttle paths (what Run A and the level above it may
run) and among all everyday candidates (what Run B may run). They are not sets that could run
together within a budget: they tell whether the generator offers a square anything at all.

Nothing is chosen or solved here. Residents of squares are counted, not users.

The tables may sit in another checkout: set ROUTE_SOURCE_ROOT to its folder. Outputs are
written in this checkout.

Run it:  uv run python scripts/11c_desert_reach.py
"""

import os
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
import pandas as pd
import pyarrow.compute as pc
import pyarrow.dataset as ds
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
SHOWN = 1.0  # the threshold drawn; the table holds every one
FORBIDDEN_WORDS = ("served", "riders", "wins", "best", "optimal", "worst")
INK, MUTED, GRID = "#191919", "#666666", "#e3e3e3"
BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#b9b9b9"


def stop(message):
    raise SystemExit(f"STOP: {message}")


def check(name, ok, proof):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {proof}", flush=True)
    if not ok:
        stop(f"merge test failed: {name}")


# ================================================================ the desert groups
print(f"Tables read from {TABLES}", flush=True)
groups = gpd.read_parquet(TABLES / "desert_centres.parquet").set_index("desert_id")
group_of_hex = {h: d for d, ids in groups["hex_ids"].items() for h in ids}
hexes = gpd.read_parquet(TABLES / "hexagons.parquet")[["hex_id", "geometry"]].to_crs(METRIC)
hexes = hexes[hexes["hex_id"].isin(list(group_of_hex))]
hexes["desert_id"] = hexes["hex_id"].map(group_of_hex)
cells = gpd.read_parquet(TABLES / "population_cells.parquet")[
    ["cell_id", "population", "geometry"]
].to_crs(METRIC)
centres = gpd.GeoDataFrame(cells[["cell_id"]], geometry=cells.geometry.centroid, crs=METRIC)
joined = gpd.sjoin(centres, hexes[["desert_id", "geometry"]], how="inner")
cells = cells.set_index("cell_id")
cells = cells.loc[joined["cell_id"]].assign(desert_id=joined["desert_id"].to_numpy())
cells = cells[cells["population"] > 0]
residents = cells.groupby("desert_id")["population"].sum()
order = list(groups["residents"].sort_values(ascending=False).index)
name_of = {d: f"D{d}  {groups.loc[d, 'zone']}" for d in order}
print(
    f"  {len(order)} desert groups, {len(cells):,} squares with residents, "
    f"{residents.sum():,.0f} residents: "
    + ", ".join(f"{name_of[d]} {residents[d]:,.0f}" for d in order)
)

# ================================================================ the sets
chosen = pd.read_csv(TABLES / "chosen_sets.csv", encoding="utf-8")
routes = gpd.read_parquet(TABLES / "routes.parquet").set_index("route_id")
budgets = sorted(float(v) for v in A["everyday_budget_share"]["values"])
budget_main = float(A["everyday_budget_share"]["values"][0])
case_of = {b: "headline" if b == budget_main else f"everyday_budget_share={b:g}" for b in budgets}
cap = chosen["detour_cap_minutes"].min()
part = chosen[
    (chosen["detour_cap_minutes"] == cap)
    & (chosen["horizon_days"] == YEAR_DAYS)
    & chosen["case_id"].isin(case_of.values())
].set_index(["run", "case_id"])
head = part.loc[("run_b", "headline")]
sets = {}
for level in ("run_a", "direct_plus_lines", "run_b"):
    for b in budgets:
        ids = [i for i in str(part.loc[(level, case_of[b]), "chosen_route_ids"]).split(";") if i]
        sets[(level, b)] = [i for i in ids if routes.loc[i, "type"] != "shuttle"]
base = routes[(routes["type"] != "shuttle") & ~routes["wider_only"].astype(bool)]
pool_b = set(base.index)
pool_a = set(base.index[base["type"] == "everyday"])
print(
    f"  everyday candidates in the base set: {len(pool_b):,}, of them on shuttle paths "
    f"{len(pool_a):,}; sets read at {YEAR_DAYS} days for budgets {budgets}"
)

# ================================================================ savings in the desert squares
print("Savings of every candidate in the squares of the desert groups", flush=True)
table = ds.dataset(TABLES / "savings_by_cell.parquet").to_table(
    columns=["route_id", "cell_id", "minutes_saved_per_trip"],
    filter=(
        pc.field("cell_id").isin(list(cells.index))
        & (pc.field("stop_definition") == head["stop_definition"])
        & (pc.field("bus_speed_everyday_kmh") == float(head["bus_speed_everyday_kmh"]))
        & (pc.field("existing_headway_factor") == float(head["existing_headway_factor"]))
        & (pc.field("destinations") == head["destinations"])
    ),
)
savings = table.to_pandas()
savings["minutes"] = np.minimum(
    savings["minutes_saved_per_trip"], float(head["saving_cap_minutes"])
)
savings = savings[savings["route_id"].isin(pool_b)]
print(
    f"  {len(savings):,} rows, {savings['route_id'].nunique():,} candidates with a row in a "
    f"desert square, {savings['cell_id'].nunique():,} of {len(cells):,} squares with a row"
)


def largest(route_ids):
    """Largest saving per square over these lines (0 where none of them has a row)."""
    own = savings[savings["route_id"].isin(route_ids) & (savings["minutes"] > 0)]
    return own.groupby("cell_id")["minutes"].max().reindex(cells.index).fillna(0.0)


minutes_of = {key: largest(ids) for key, ids in sets.items()}
minutes_of[("any_shuttle_path_line", None)] = largest(pool_a)
minutes_of[("any_candidate", None)] = largest(pool_b)
longer = savings[(savings["minutes"] < 0)]

rows = []
for (what, budget), minutes in minutes_of.items():
    for threshold in THRESHOLDS:
        keep = (minutes > 0) & (minutes >= threshold)
        by_group = cells.loc[keep].groupby("desert_id")["population"].sum().reindex(order).fillna(0)
        for d in [*order, "all"]:
            reached = float(by_group.sum() if d == "all" else by_group[d])
            whole = float(residents.sum() if d == "all" else residents[d])
            rows.append(
                {
                    "desert_id": d,
                    "zone": "" if d == "all" else groups.loc[d, "zone"],
                    "residents": whole,
                    "set": what,
                    "everyday_budget_share": budget,
                    "lines": ";".join(sets[(what, budget)]) if (what, budget) in sets else "",
                    "minutes_saved_per_trip_at_least": threshold,
                    "residents_shorter_trip": reached,
                    "share_of_group": reached / whole,
                }
            )
reach = pd.DataFrame(rows)
PROCESSED.mkdir(parents=True, exist_ok=True)
reach.to_csv(PROCESSED / "desert_reach.csv", index=False, encoding="utf-8")
print(f"  desert_reach.csv: {len(reach)} rows")


def share(what, budget, d, threshold=SHOWN):
    r = reach[
        (reach["set"] == what)
        & (reach["desert_id"] == d)
        & (reach["minutes_saved_per_trip_at_least"] == threshold)
    ]
    r = (
        r[r["everyday_budget_share"].isna()]
        if budget is None
        else r[r["everyday_budget_share"] == budget]
    )
    return float(r["share_of_group"].iloc[0]), float(r["residents_shorter_trip"].iloc[0])


for d in [*order, "all"]:
    label = "All groups" if d == "all" else name_of[d]
    whole = residents.sum() if d == "all" else residents[d]
    print(
        f"  {label} ({whole:,.0f} residents), trip shorter by {SHOWN:g} minute or more: "
        + "; ".join(
            f"{text} {share(what, b, d)[1]:,.0f} ({share(what, b, d)[0]:.0%})"
            for text, what, b in (
                ("Run A", "run_a", budget_main),
                ("lines free among shuttle paths", "direct_plus_lines", budget_main),
                (f"Run B at {budgets[0]:.0%}", "run_b", budgets[0]),
                (f"at {budgets[1]:.0%}", "run_b", budgets[1]),
                (f"at {budgets[-1]:.0%}", "run_b", budgets[-1]),
                ("any line on a shuttle path", "any_shuttle_path_line", None),
                ("any candidate", "any_candidate", None),
            )
        )
    )

# ================================================================ figure 1: shares per group
print("Figures", flush=True)
plt.rcParams.update({"font.family": "DejaVu Sans"})
marks = [
    ("Run A", "run_a", budget_main, ORANGE, "o"),
    ("Direct shuttles, lines free among shuttle paths", "direct_plus_lines", budget_main, AQUA, "o"),
    (f"Run B, budget {budgets[0]:.0%}", "run_b", budgets[0], BLUE, "o"),
    (f"Run B, budget {budgets[-1]:.0%}", "run_b", budgets[-1], BLUE, "D"),
]  # fmt: skip
fig, ax = plt.subplots(figsize=(12.5, 6.2), dpi=150, facecolor="white")
ys = np.arange(len(order) + 1)[::-1]
for yy, d in zip(ys, [*order, "all"], strict=True):
    limit = share("any_candidate", None, d)[0]
    ax.barh(yy, 1.0, height=0.56, color="#f1f1f1", zorder=1)
    ax.barh(yy, limit, height=0.56, color="#d4d4d4", zorder=2)
    ax.text(
        min(limit + 0.012, 1.012), yy - 0.4, f"{limit:.0%}", fontsize=8, color=MUTED, va="center"
    )
    for (_text, what, b, colour, marker), lift in zip(
        marks, (0.165, 0.055, -0.055, -0.165), strict=True
    ):
        hollow = marker == "D"
        ax.scatter(share(what, b, d)[0], yy + lift, s=34 if hollow else 40, marker=marker,
                   facecolor="white" if hollow else colour, edgecolor=colour if hollow else "white",
                   linewidth=1.6 if hollow else 0.8, zorder=5, clip_on=False)  # fmt: skip
ax.axhline(0.5, color=GRID, linewidth=1.0)
ax.set_yticks(ys)
ax.set_yticklabels(
    [f"{name_of[d]}\n{residents[d]:,.0f} residents" for d in order]
    + [f"All {len(order)} groups\n{residents.sum():,.0f} residents"],
    fontsize=9.3, color=INK, linespacing=1.35,
)  # fmt: skip
ax.set_xlim(-0.015, 1.06)
ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
ax.tick_params(axis="x", labelsize=8.5, colors=MUTED, length=0)
ax.tick_params(axis="y", length=0)
ax.grid(axis="x", color="white", linewidth=0.9, zorder=3)
for side in ("top", "right", "left", "bottom"):
    ax.spines[side].set_visible(False)
ax.set_xlabel(
    f"Share of the group's residents living in squares where the trip gets shorter by {SHOWN:g} "
    "minute or more",
    fontsize=8.8, color=MUTED, loc="left",
)  # fmt: skip
handles = [
    Line2D([], [], marker=m, linestyle="none", markersize=8, label=text,
           markerfacecolor="white" if m == "D" else c, markeredgecolor=c if m == "D" else "white",
           markeredgewidth=1.8 if m == "D" else 1.0)
    for text, _w, _b, c, m in marks
] + [Patch(facecolor="#d4d4d4", label="limit: at least one candidate line would do it (share in grey figures)")]  # fmt: skip
ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncol=3, frameon=False,
          fontsize=8.8, handletextpad=0.3, columnspacing=1.4, borderaxespad=0.2)  # fmt: skip
fig.suptitle(
    "How far the chosen lines reach into each desert group: headline case, one year",
    x=0.012, y=0.985, ha="left", fontsize=13, color=INK,
)  # fmt: skip
reach_caveat = (
    "Residents of squares are counted, not users. The grey limit takes, for each square, the "
    "line that helps it most among all 2,685 everyday candidates: those lines could not all run "
    "within a budget.\nA square beyond the grey bar gets no line from the generator that shortens "
    f"its trip by {SHOWN:g} minute. The table desert_reach.csv holds every threshold (any saving, "
    "0.5, 1, 2 and 5 minutes)."
)
fig.text(0.012, 0.012, reach_caveat, fontsize=8.3, color=MUTED, va="bottom", linespacing=1.4)
fig.subplots_adjust(left=0.17, right=0.975, top=0.82, bottom=0.2)
fig.savefig(FIGURES / "desert_reach.png")
plt.close(fig)

# ================================================================ figure 2: the map
zones = gpd.read_parquet(TABLES / "zones.parquet").to_crs(METRIC)
today = gpd.read_parquet(TABLES / "bus_lines_repaired.parquet").to_crs(METRIC)
today = today[~today.geometry.isna() & ~today.geometry.is_empty]
stadium = gpd.read_parquet(TABLES / "allowed_ends.parquet").to_crs(METRIC)
stadium = stadium[stadium["end_id"] == "anc_stadium"].geometry.iloc[0]
paths = routes.to_crs(METRIC)
outline = hexes.dissolve("desert_id")
panels = [budgets[0], budgets[-1]]
every = [i for b in panels for i in sets[("run_b", b)]]
x0, y0, x1, y1 = pd.concat([hexes.geometry, paths.loc[every].geometry]).total_bounds
pad = 1200.0
possible = minutes_of[("any_candidate", None)] >= SHOWN
fig, axes = plt.subplots(1, 2, figsize=(15.5, 7.6), dpi=150, facecolor="white")
for ax, b in zip(axes, panels, strict=True):
    got = minutes_of[("run_b", b)] >= SHOWN
    zones.plot(ax=ax, facecolor="#f6f6f6", edgecolor="#c9c9c9", linewidth=0.6, zorder=1)
    today.plot(ax=ax, color="#9a9a9a", linewidth=0.6, zorder=2)
    for mask, colour in ((~possible, GREY), (possible & ~got, ORANGE), (got, BLUE)):
        if mask.any():
            cells.loc[mask].plot(ax=ax, facecolor=colour, edgecolor="none", zorder=4)
    outline.boundary.plot(ax=ax, color=INK, linewidth=0.9, zorder=5)
    picked = paths.loc[sets[("run_b", b)]]
    picked.plot(ax=ax, color="white", linewidth=4.2, zorder=6)
    picked.plot(ax=ax, color=INK, linewidth=2.0, zorder=7)
    ax.plot(stadium.x, stadium.y, marker="*", markersize=15, color=INK, markeredgecolor="white", zorder=9)  # fmt: skip
    for d in order:
        own = cells[cells["desert_id"] == d]
        pts = own.geometry.centroid
        cx = float(np.average(pts.x, weights=own["population"]))
        cy = float(np.average(pts.y, weights=own["population"]))
        top = outline.loc[d].geometry.bounds[3]
        ax.annotate(
            f"D{d}  {share('run_b', b, d)[0]:.0%} of {residents[d]:,.0f}",
            xy=(cx, cy), xytext=(cx, max(top, cy) + 700), ha="center", va="bottom",
            fontsize=8.8, color=INK, zorder=10,
            arrowprops={"arrowstyle": "-", "color": INK, "linewidth": 0.8, "shrinkB": 0},
            bbox={"boxstyle": "round,pad=0.22", "fc": "white", "ec": "none", "alpha": 0.9},
        )  # fmt: skip
    whole = share("run_b", b, "all")
    ax.set_title(
        f"Budget {b:.0%} of today's bus-km: {len(picked)} changes chosen\n"
        f"Trip shorter by {SHOWN:g} minute or more for {whole[1]:,.0f} of the "
        f"{residents.sum():,.0f} residents of the desert groups ({whole[0]:.0%})",
        fontsize=10.2, loc="left", color=INK, linespacing=1.4,
    )  # fmt: skip
    ax.set_xlim(x0 - pad, x1 + pad)
    ax.set_ylim(y0 - pad, y1 + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()
n_possible = float(cells.loc[possible, "population"].sum())
handles = [
    Patch(facecolor=BLUE, label=f"square whose trip gets shorter by {SHOWN:g} min or more with the chosen changes"),
    Patch(facecolor=ORANGE, label="not with the chosen changes, but at least one candidate line would do it"),
    Patch(facecolor=GREY, label="no candidate line does it"),
    Line2D([], [], color=INK, linewidth=2.0, label="change chosen by Run B"),
    Line2D([], [], color="#9a9a9a", linewidth=0.8, label="today's bus lines"),
    Line2D([], [], color=INK, linewidth=0.9, label="desert group; its label gives the share of its residents in blue squares"),
]  # fmt: skip
fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=8.8,
           bbox_to_anchor=(0.5, 0.045), columnspacing=2.0, handletextpad=0.5)  # fmt: skip
fig.suptitle(
    "The squares of the desert groups, and what Run B's changes do for them: one year",
    x=0.012, y=0.985, ha="left", fontsize=13, color=INK,
)  # fmt: skip
map_caveat = (
    f"Only squares with residents inside the {len(order)} desert groups are coloured. Low "
    f"measured uptake, no growth. At least one candidate line would do it for {n_possible:,.0f} "
    f"of the {residents.sum():,.0f} residents ({n_possible / residents.sum():.0%}); those lines "
    "could not all run within a budget."
)
fig.text(0.012, 0.012, map_caveat, fontsize=8.5, color=MUTED, va="bottom")
fig.subplots_adjust(left=0.01, right=0.99, top=0.86, bottom=0.15, wspace=0.03)
fig.savefig(FIGURES / "desert_reach_map.png")
plt.close(fig)

# ================================================================ merge tests
print("Merge tests", flush=True)
gap = (residents.reindex(order) - groups.loc[order, "residents"]).abs().max()
check(
    "the squares rebuild the residents of each desert group",
    gap < 1.0,
    f"largest gap to desert_centres.parquet {gap:.3f} residents",
)
inside = all((minutes_of[key] <= minutes_of[("any_candidate", None)] + 1e-9).all() for key in sets)
check("no chosen set gives a square more than the limit over all candidates", inside, "every set")
nested = (minutes_of[("any_shuttle_path_line", None)] <= minutes_of[("any_candidate", None)] + 1e-9).all()  # fmt: skip
check("the limit over shuttle-path lines is within the limit over all candidates", bool(nested), "every square")  # fmt: skip
texts = [reach_caveat, map_caveat, *[m[0] for m in marks], *[h.get_label() for h in handles]]
found = sorted({w for w in FORBIDDEN_WORDS for t in texts if w in t.lower()})
check("the figures hold none of the words ruled out", not found, f"found {found}")
print(
    f"  squares of the desert groups where a candidate makes the trip longer: "
    f"{longer['cell_id'].nunique():,}"
)
print("Wrote figures/desert_reach.png, desert_reach_map.png", flush=True)
