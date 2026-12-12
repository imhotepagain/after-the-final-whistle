"""Transport deserts by a written rule; neighbourhood types by k-means, as a description only.

Reads   data/processed/hexagons.parquet          from 05_hexagons.py: one row per H3 hexagon
                                                 with its features
        data/processed/population_cells.parquet  from 04_walk_access.py: walk_min and
                                                 walk_min_urban per 100 m cell
        data/processed/zones.parquet             from 00_boundaries.py: the study area
        data/processed/walk_network.graphml      from 02_bus_network.py: streets on foot
Writes  data/processed/hexagons.parquet          the same file with cluster and is_desert added
        data/processed/cluster_profiles.csv      per cluster: hexagons, residents, feature means,
                                                 the zone rates (described, not inputs) and the
                                                 share of its residents in desert groups
        data/processed/cluster_diagnostics.csv   measure, value, note: how far the clusters and
                                                 the desert groups can be trusted (see below)
        data/processed/desert_centres.parquet    one point per desert group, with its residents
        data/processed/via_points.parquet        per desert group: its centre and its most
                                                 populated hexagons, ranked
        figures/cluster_profiles.png             the cluster profiles

Method (ticket 08, #10, as changed by the orchestrator's rulings of 8 Dec 2026 after the audit,
docs/audit.md finding 3). Every number that changes a result comes from config/assumptions.yaml.

A. Deserts, by a rule written before any result (desert_walk_minutes, desert_min_share_far,
   desert_min_far_residents). A resident is far from a formal bus stop when the walk from
   their 100 m cell to the nearest stop on a line (population_cells.walk_min, 2030 stops) is
   strictly longer than desert_walk_minutes. A hexagon is far when at least
   desert_min_share_far of its residents are far. Far hexagons that share an H3 edge form a
   group; a group is kept as a desert group when its far residents add up to at least
   desert_min_far_residents. hexagons.is_desert is true exactly for the kept groups' hexagons.
   Zero groups is a possible answer; the script then says so and writes empty tables.
B. Each group's centre is the mean position of its far residents' cells, weighted by those
   residents, moved to the nearest node of the walking network. Via-points: the centre plus
   the via_hexagons_written_per_desert most populated hexagons of the group (ties by hex_id);
   a hexagon's via-point is the resident-weighted centre of its cells, moved to the nearest
   walking-network node (an H3 centre can fall in a field or the sea).
C. k-means, a description only: the hexagons with at least cluster_min_population residents
   are clustered on cluster_features (z-scores), k with the highest silhouette among
   cluster_counts_tried, stability over cluster_resamples bootstrap resamples. No cluster is
   named 'desert'. The zone rates are shown per cluster afterwards, not used as inputs.

Diagnostics (cluster_diagnostics.csv): the desert groups for 5, 10 and 15 minutes, both stop
definitions and 500, 1000 and 2000 far residents; the main case without Gueznaia; residents
and via-points per zone; the two-by-two table of residents; agreement of the clusters with
the zones, for five and, for comparison only, eight features. Bus access here is formal bus
access only: distance to a mapped stop, not how often buses come.

Every merge test of the ticket, as changed by the rulings, is checked below; the script stops
with the numbers when one fails. A stability under 0.7, and desert groups holding under half
of the far residents, are warnings: they are reported, not hidden. Every output is written
before the tests, so a failure can be looked at; run_all stops at the failure.
"""

import hashlib
import time

import geopandas as gpd
import h3
import matplotlib.pyplot as plt
import numpy as np
import osmnx as ox
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from shapely.geometry import Polygon
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

from common import FIGURES, PROCESSED, load_config

started = time.time()
tangier = load_config()
METRIC = tangier["crs"]["metric"]
STORAGE = tangier["crs"]["storage"]
H3_RESOLUTION = tangier["units"]["h3_resolution"]
assumptions = load_config("assumptions")


def single(name):
    """The one value of a 'fixed' entry of config/assumptions.yaml."""
    values = assumptions[name]["values"]
    if len(values) != 1:
        raise SystemExit(f"config/assumptions.yaml: '{name}' must hold exactly one value.")
    return values[0]


def with_alternatives(name):
    """The value of a fixed entry, then its alternatives (for the diagnostics only)."""
    return sorted({single(name), *assumptions[name].get("alternatives", [])})


FEATURES = list(single("cluster_features"))
SCALING = single("cluster_scaling")
COUNTS_TRIED = sorted(single("cluster_counts_tried"))
N_INIT = single("kmeans_n_init")
SEED = single("cluster_random_seed")
N_RESAMPLES = single("cluster_resamples")
RESAMPLE_METHOD = single("cluster_resample_method")
VIA_HEXAGONS = single("via_hexagons_written_per_desert")
MIN_CLUSTER_POPULATION = single("cluster_min_population")
FAR_MINUTES = single("desert_walk_minutes")
MIN_SHARE_FAR = single("desert_min_share_far")
MIN_FAR_RESIDENTS = single("desert_min_far_residents")
if SCALING != "zscore":
    raise SystemExit(f"cluster_scaling '{SCALING}' is not written in this script (zscore only).")
if RESAMPLE_METHOD != "bootstrap":
    raise SystemExit(
        f"cluster_resample_method '{RESAMPLE_METHOD}' is not written (bootstrap only)."
    )

# The three rates ticket 07 copies from the hexagon's zone: one value per zone. Not k-means
# inputs (ruling 5); shown per cluster afterwards.
ZONE_RATES = ["illiteracy_rate", "unemployment_rate", "pct_slum_housing"]
FEATURES_COMPARISON = [*FEATURES, *ZONE_RATES]  # the eight of the first version
if set(FEATURES) & set(ZONE_RATES):
    raise SystemExit("cluster_features holds a zone rate; ruling 5 leaves them out.")
STOP_DEFINITIONS = {"walk_min": "all", "walk_min_urban": "urban"}  # cells column -> name
EXCLUDED_ZONE_CHECK = "Gueznaia"  # ruling 6: the main case is also shown without this zone

# Merge-test thresholds, from ticket 08 (#10) and the rulings of 8 Dec 2026. They decide
# whether the script passes, stops or warns; they never change a desert or a via-point.
MIN_STABILITY = 0.7  # "Stability over 200 resamples is at least 0.7" (reported, not a stop)
WARN_SHARE_FAR_IN_GROUPS = 0.5  # ruling 7: warn when the groups hold under half the far
STREET_M = 300  # "within 300 m of a street" (the walking network)
GROUP_M = 300  # ruling 4: a via-point inside its group's hexagons or within 300 m of them

diagnostics = []  # rows of cluster_diagnostics.csv


def note(measure, value, text=""):
    diagnostics.append({"measure": measure, "value": value, "note": text})


# --------------------------------------------------------------------------- 1. the inputs
hexagons = gpd.read_parquet(PROCESSED / "hexagons.parquet")
hexagons = hexagons.drop(columns=["cluster", "is_desert"], errors="ignore")
needed = ["hex_id", "zone", "population", *FEATURES_COMPARISON, "geometry"]
missing = [c for c in needed if c not in hexagons.columns]
if missing:
    raise SystemExit(f"hexagons.parquet lacks {missing}; run 05_hexagons.py first.")
if hexagons.hex_id.duplicated().any():
    raise SystemExit("hexagons.parquet has the same hex_id twice.")
bad_res = [h for h in hexagons.hex_id if h3.get_resolution(h) != H3_RESOLUTION]
if bad_res:
    raise SystemExit(f"{len(bad_res)} hexagons are not at H3 resolution {H3_RESOLUTION}.")
hexagons = hexagons.sort_values("hex_id").reset_index(drop=True)

cells = gpd.read_parquet(PROCESSED / "population_cells.parquet")
missing = [c for c in ["cell_id", "zone", "population", *STOP_DEFINITIONS] if c not in cells]
if missing:
    raise SystemExit(f"population_cells.parquet lacks {missing}; run 04_walk_access.py first.")
cells = cells[cells.population > 0].reset_index(drop=True)
cells["hex_id"] = [
    h3.latlng_to_cell(y, x, H3_RESOLUTION)
    for x, y in zip(cells.geometry.x, cells.geometry.y, strict=True)
]
lost = ~cells.hex_id.isin(hexagons.hex_id)
if lost.any():
    raise SystemExit(f"{int(lost.sum())} cells with residents fall in no hexagon.")
cell_xy = cells.geometry.to_crs(METRIC)
cells["x"], cells["y"] = cell_xy.x.to_numpy(), cell_xy.y.to_numpy()
by_cells = cells.groupby("hex_id").population.sum().reindex(hexagons.hex_id, fill_value=0.0)
gap = np.abs(by_cells.to_numpy() - hexagons.population.to_numpy()).max()
if gap > 1:
    raise SystemExit(f"Hexagon population differs from its cells by up to {gap:,.1f}.")
cells["hex_zone"] = cells.hex_id.map(hexagons.set_index("hex_id").zone)
print(f"Cells with residents: {len(cells):,}; hexagons: {len(hexagons)}")

zones = gpd.read_parquet(PROCESSED / "zones.parquet").to_crs(METRIC)
ZONE_NAMES = sorted(zones.zone)
if EXCLUDED_ZONE_CHECK not in ZONE_NAMES:
    raise SystemExit(f"Zone '{EXCLUDED_ZONE_CHECK}' is not in zones.parquet.")

# Edges between hexagons that share an H3 edge (the 6 hexagons of the first ring).
hex_position = {h: i for i, h in enumerate(hexagons.hex_id)}
edge_pairs = np.array(
    [
        (i, hex_position[n])
        for i, h in enumerate(hexagons.hex_id)
        for n in h3.grid_ring(h, 1)
        if n in hex_position
    ],
    dtype=int,
).reshape(-1, 2)


# ------------------------------------------------------------------ 2. the desert rule (A)
def desert_groups(minutes, column, min_far, excluded_zone=None, min_share=None):
    """Apply the written rule. Returns (per hexagon: far residents and group id, groups).
    min_share is given only by the diagnostics; the rule itself uses desert_min_share_far."""
    min_share = MIN_SHARE_FAR if min_share is None else min_share
    far_cell = (
        cells[column] > minutes
    ).to_numpy()  # a null walk time would never be far; no inhabited cell has one
    per_hex = pd.DataFrame(
        {
            "residents": hexagons.hex_id.map(by_cells).to_numpy(),
            "residents_far": hexagons.hex_id.map(
                cells.loc[far_cell].groupby("hex_id").population.sum()
            )
            .fillna(0.0)
            .to_numpy(),
        },
        index=hexagons.hex_id,
    )
    with np.errstate(invalid="ignore", divide="ignore"):
        share = per_hex.residents_far / per_hex.residents
    per_hex["is_far"] = (per_hex.residents > 0) & (share >= min_share)
    if excluded_zone is not None:
        per_hex.loc[(hexagons.zone == excluded_zone).to_numpy(), "is_far"] = False
    far = per_hex.is_far.to_numpy()
    keep = far[edge_pairs[:, 0]] & far[edge_pairs[:, 1]] if len(edge_pairs) else []
    pairs = edge_pairs[keep]
    n = len(hexagons)
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    _, component = connected_components(graph, directed=False)
    per_hex["component"] = np.where(far, component, -1)
    groups = (
        per_hex[far]
        .reset_index()
        .groupby("component")
        .agg(
            residents=("residents", "sum"),
            residents_far=("residents_far", "sum"),
            hexagons=("hex_id", "size"),
            first=("hex_id", "min"),
        )
    )
    groups = groups[groups.residents_far >= min_far]
    groups = groups.sort_values(["residents_far", "first"], ascending=[False, True])
    groups["desert_id"] = np.arange(1, len(groups) + 1, dtype="int64")
    per_hex["desert_id"] = per_hex.component.map(groups.desert_id).astype("Int64")
    counted = far_cell
    if excluded_zone is not None:
        counted = far_cell & (cells.hex_zone != excluded_zone).to_numpy()
    far_total = cells.population[counted].sum()
    in_groups = groups.residents_far.sum()
    summary = {
        "groups": len(groups),
        "residents": float(groups.residents.sum()),
        "residents_far": float(in_groups),
        "share_of_all_far_in_groups": float(in_groups / far_total) if far_total else 0.0,
        "all_far": float(far_total),
    }
    return per_hex, groups.reset_index(), summary


per_hex, groups, main = desert_groups(FAR_MINUTES, "walk_min", MIN_FAR_RESIDENTS)
hexagons["is_desert"] = per_hex.desert_id.notna().to_numpy()
hexagons["desert_id"] = per_hex.desert_id.to_numpy()
far_hexagons = int(per_hex.is_far.sum())
print(
    f"\nThe desert rule: far = walk_min > {FAR_MINUTES} min; a hexagon is far when at least "
    f"{MIN_SHARE_FAR:.0%} of its residents are; a group of far hexagons sharing an edge is kept "
    f"when it holds at least {MIN_FAR_RESIDENTS:,} far residents."
)
print(
    f"Far hexagons: {far_hexagons}, in "
    f"{int(per_hex.loc[per_hex.is_far, 'component'].nunique())} groups; kept as desert groups: "
    f"{main['groups']}"
)
if main["groups"] == 0:
    print("No desert group under this rule.")
note(
    "desert_rule",
    f"walk_min > {FAR_MINUTES}; share >= {MIN_SHARE_FAR}; far >= {MIN_FAR_RESIDENTS}",
    "fixed in config before any result",
)
note("far_hexagons", far_hexagons, "hexagons with at least the share of far residents")

# Sensitivity of the rule (ruling 6). The main case is the one written in config.
print("\nDesert groups under other thresholds (diagnostics; the main case is marked)")
print(
    f"  {'stops':>6} {'min':>4} {'far res.':>9} {'groups':>7} {'residents':>10} "
    f"{'far in groups':>14} {'share of all far':>17}"
)
for column, definition in STOP_DEFINITIONS.items():
    for minutes in with_alternatives("desert_walk_minutes"):
        for min_far in with_alternatives("desert_min_far_residents"):
            _, _, s = desert_groups(minutes, column, min_far)
            is_main = (column, minutes, min_far) == ("walk_min", FAR_MINUTES, MIN_FAR_RESIDENTS)
            flag = "MAIN CASE" if is_main else "sensitivity"
            key = f"case_{definition}_{minutes}min_{min_far}far"
            text = (
                f"{flag}; stops {definition} ({column}), beyond {minutes} min, groups of at "
                f"least {min_far} far residents"
            )
            note(f"{key}_groups", s["groups"], text)
            note(f"{key}_residents", round(s["residents"], 1), text)
            note(f"{key}_residents_far", round(s["residents_far"], 1), text)
            note(
                f"{key}_share_of_all_far_in_groups",
                round(s["share_of_all_far_in_groups"], 4),
                text + "; denominator: every resident beyond the threshold",
            )
            print(
                f"  {definition:>6} {minutes:>4} {min_far:>9,} {s['groups']:>7} "
                f"{s['residents']:>10,.0f} {s['residents_far']:>14,.0f} "
                f"{s['share_of_all_far_in_groups']:>17.1%}{'   <- main case' if is_main else ''}"
            )

# The share line of a 'far' hexagon, the one setting the loop above does not vary (bias audit
# of this ticket, finding 1): the main thresholds with the other share lines. Diagnostics only.
print(
    f"\nDesert groups under other share lines (main case otherwise: stops all, beyond "
    f"{FAR_MINUTES} min, groups of at least {MIN_FAR_RESIDENTS:,} far residents)"
)
for share_line in with_alternatives("desert_min_share_far"):
    _, _, s = desert_groups(FAR_MINUTES, "walk_min", MIN_FAR_RESIDENTS, min_share=share_line)
    is_main = share_line == MIN_SHARE_FAR
    text = (
        f"{'MAIN CASE' if is_main else 'sensitivity'}; a hexagon is far when at least "
        f"{share_line:.0%} of its residents are beyond {FAR_MINUTES} min"
    )
    key = f"case_share_{round(share_line * 100)}pct"
    note(f"{key}_groups", s["groups"], text)
    note(f"{key}_residents", round(s["residents"], 1), text)
    note(f"{key}_residents_far", round(s["residents_far"], 1), text)
    note(f"{key}_share_of_all_far_in_groups", round(s["share_of_all_far_in_groups"], 4), text)
    print(
        f"  share line {share_line:.0%}: {s['groups']} groups, {s['residents']:,.0f} residents, "
        f"{s['residents_far']:,.0f} beyond {FAR_MINUTES} min "
        f"({s['share_of_all_far_in_groups']:.1%} of all such residents)"
        f"{'   <- main case' if is_main else ''}"
    )

_, _, without = desert_groups(FAR_MINUTES, "walk_min", MIN_FAR_RESIDENTS, EXCLUDED_ZONE_CHECK)
text = f"main case with the hexagons of {EXCLUDED_ZONE_CHECK} never far"
for k in ("groups", "residents", "residents_far", "share_of_all_far_in_groups"):
    note(f"main_case_without_{EXCLUDED_ZONE_CHECK}_{k}", round(without[k], 4), text)
print(
    f"Main case without {EXCLUDED_ZONE_CHECK}: {without['groups']} groups, "
    f"{without['residents']:,.0f} residents, {without['residents_far']:,.0f} far "
    f"({without['share_of_all_far_in_groups']:.1%} of the far residents outside it)"
)

# ------------------------------------------------- 3. desert residents (2 x 2 table, zones)
in_desert = cells.hex_id.map(hexagons.set_index("hex_id").is_desert).to_numpy(dtype=bool)
far = (cells.walk_min > FAR_MINUTES).to_numpy()
no_time = cells.walk_min.isna().to_numpy()
pop = cells.population.to_numpy()
table = pd.DataFrame(
    {
        f"beyond {FAR_MINUTES} min": [pop[in_desert & far].sum(), pop[~in_desert & far].sum()],
        f"within {FAR_MINUTES} min": [
            pop[in_desert & ~far & ~no_time].sum(),
            pop[~in_desert & ~far & ~no_time].sum(),
        ],
        "no walking time": [pop[in_desert & no_time].sum(), pop[~in_desert & no_time].sum()],
    },
    index=["in a desert group", "not in a desert group"],
)
desert_residents = pop[in_desert].sum()
desert_hex_residents = hexagons.population[hexagons.is_desert].sum()
if abs(desert_residents - desert_hex_residents) > 1:
    raise SystemExit(
        f"Desert residents differ: {desert_residents:,.1f} by cell, "
        f"{desert_hex_residents:,.1f} by hexagon."
    )
all_far = pop[far].sum()
share_desert_far = pop[in_desert & far].sum() / desert_residents if desert_residents else 0.0
share_far_in_desert = pop[in_desert & far].sum() / all_far if all_far else 0.0
print(
    f"\nHeadline of the desert rule: {pop[in_desert & far].sum():,.0f} residents of the desert "
    f"groups are more than {FAR_MINUTES} min from a stop of the 2030 network (mapped today or "
    f"planned); all residents of those hexagons: {desert_residents:,.0f}. Later tickets score "
    "with residents_far or with the cells' own walking times, never with via_points.residents, "
    "and never add centre rows to hexagon rows."
)
print(f"\nResidents (2024) by desert group and walk beyond {FAR_MINUTES} min (walk_min)")
print(table.round(0).to_string())
print(
    f"Share of desert-group residents beyond {FAR_MINUTES} min: {share_desert_far:.1%} "
    f"(at least {MIN_SHARE_FAR:.0%} by construction of the rule)"
)
print(
    f"Share of all residents beyond {FAR_MINUTES} min who live in a desert group: "
    f"{share_far_in_desert:.1%} of {all_far:,.0f}"
)
for row, key in (("in a desert group", "desert"), ("not in a desert group", "not_desert")):
    for col in table.columns:
        name = col.replace(" ", "_").replace("_min", "min")
        note(f"residents_{key}_{name}", round(table.loc[row, col], 1), "residents (2024)")
note(
    "share_desert_residents_beyond_10min",
    round(share_desert_far, 4),
    "denominator: all residents of the desert groups",
)
note(
    "share_beyond_10min_residents_in_desert",
    round(share_far_in_desert, 4),
    "denominator: all residents beyond the threshold",
)

per_zone = cells[in_desert].groupby("zone").population.sum().reindex(ZONE_NAMES, fill_value=0.0)
per_zone_far = (
    cells[in_desert & far].groupby("zone").population.sum().reindex(ZONE_NAMES, fill_value=0.0)
)
print(
    f"\nMerge test: residents in desert groups: {desert_hex_residents:,.0f} in total; per zone "
    f"(by the cell's zone), with those beyond {FAR_MINUTES} min:"
)
print(pd.DataFrame({"residents": per_zone, "beyond": per_zone_far}).round(0).to_string())
note("desert_residents_total", round(desert_hex_residents, 1), "residents (2024)")
for zone in ZONE_NAMES:
    note(f"desert_residents_{zone}", round(per_zone[zone], 1), "by the cell's zone")
    note(f"desert_residents_far_{zone}", round(per_zone_far[zone], 1), "by the cell's zone")

# --------------------------------------------------- 4. the walking network, for snapping
print("\nLoading the walking network (about 15 s)...", flush=True)
walk = ox.load_graphml(PROCESSED / "walk_network.graphml")
nodes, streets = ox.graph_to_gdfs(walk)
nodes = nodes.to_crs(METRIC)
streets = streets.to_crs(METRIC).reset_index(drop=True)
node_tree = cKDTree(np.column_stack([nodes.geometry.x, nodes.geometry.y]))
streets_index = streets.sindex


def snap(x, y):
    """Nearest walking-network node to each point: (x, y, metres moved)."""
    if len(x) == 0:
        return np.array([]), np.array([]), np.array([])
    moved, i = node_tree.query(np.column_stack([x, y]))
    return node_tree.data[i, 0], node_tree.data[i, 1], moved


def metres_to_street(points):
    if len(points) == 0:
        return np.array([])
    found, distance = streets_index.nearest(points, return_distance=True)
    out = np.full(len(points), np.inf)
    out[found[0]] = distance
    return out


# --------------------------------------------------------- 5. centres and via-points (B)
cells["desert_id"] = cells.hex_id.map(hexagons.set_index("hex_id").desert_id)
desert_cells = cells[cells.desert_id.notna()].copy()
desert_cells["desert_id"] = desert_cells.desert_id.astype("int64")
desert_cells["far"] = desert_cells.walk_min > FAR_MINUTES
far_cells = desert_cells[desert_cells.far]
weight = far_cells.population
centre_x = (far_cells.x * weight).groupby(far_cells.desert_id).sum() / weight.groupby(
    far_cells.desert_id
).sum()
centre_y = (far_cells.y * weight).groupby(far_cells.desert_id).sum() / weight.groupby(
    far_cells.desert_id
).sum()
group_zone = (
    desert_cells.groupby(["desert_id", "zone"])
    .population.sum()
    .reset_index()
    .sort_values(["desert_id", "population", "zone"], ascending=[True, False, True])
    .drop_duplicates("desert_id")
    .set_index("desert_id")
    .zone
)
hex_lists = hexagons[hexagons.is_desert].groupby("desert_id").hex_id.agg(lambda s: sorted(s))
groups = groups.set_index("desert_id").sort_index()
sx, sy, moved = snap(
    centre_x.reindex(groups.index).to_numpy(), centre_y.reindex(groups.index).to_numpy()
)
centres = gpd.GeoDataFrame(
    {
        "desert_id": groups.index.to_numpy(dtype="int64"),
        "residents": groups.residents.to_numpy(dtype="float64"),
        "residents_far": groups.residents_far.to_numpy(dtype="float64"),
        "hexagons": groups.hexagons.to_numpy(dtype="int64"),
        "hex_ids": pd.Series([hex_lists[d] for d in groups.index], dtype=object),
        "zone": pd.array([group_zone[d] for d in groups.index], dtype="string"),
    },
    geometry=gpd.points_from_xy(sx, sy),
    crs=METRIC,
)
centres["moved_m"] = moved
print(f"\nDesert groups: {len(centres)}")
if len(centres):
    print("Centres (far-resident-weighted, moved to the nearest walking-network node):")
    print(
        centres.drop(columns=["geometry", "hex_ids"])
        .round({"residents": 0, "residents_far": 0, "moved_m": 0})
        .to_string(index=False)
    )
for r in centres.itertuples():
    note(
        f"centre_moved_m_desert_{r.desert_id}",
        round(r.moved_m, 1),
        "metres from the weighted centre to the nearest walking-network node",
    )

# A hexagon's via-point: the resident-weighted centre of its cells, snapped.
hex_sums = (
    desert_cells.assign(
        wx=desert_cells.x * desert_cells.population,
        wy=desert_cells.y * desert_cells.population,
        far_population=desert_cells.population.where(desert_cells.far, 0.0),
    )
    .groupby("hex_id")[["wx", "wy", "population", "far_population"]]
    .sum()
)
desert_hex = hexagons.loc[hexagons.is_desert, ["hex_id", "desert_id", "population"]].copy()
desert_hex["desert_id"] = desert_hex.desert_id.astype("int64")
ranked = desert_hex.sort_values(
    ["desert_id", "population", "hex_id"], ascending=[True, False, True]
)
ranked = ranked.groupby("desert_id").head(VIA_HEXAGONS).copy()
ranked["rank"] = ranked.groupby("desert_id").cumcount() + 1
ranked_sums = hex_sums.reindex(ranked.hex_id.to_numpy()).astype("float64")
hx, hy, hmoved = snap(
    (ranked_sums.wx / ranked_sums.population).to_numpy(dtype="float64"),
    (ranked_sums.wy / ranked_sums.population).to_numpy(dtype="float64"),
)
VIA_COLUMNS = ["via_id", "desert_id", "kind", "rank", "hex_id", "residents", "residents_far"]
via = pd.DataFrame(
    {
        "desert_id": np.concatenate([centres.desert_id.to_numpy(), ranked.desert_id.to_numpy()]),
        "kind": ["centre"] * len(centres) + ["hexagon"] * len(ranked),
        "rank": pd.array([pd.NA] * len(centres) + ranked["rank"].tolist(), dtype="Int64"),
        "hex_id": pd.array([pd.NA] * len(centres) + ranked.hex_id.tolist(), dtype="string"),
        "residents": np.concatenate(
            [centres.residents.to_numpy(), ranked.population.to_numpy()]
        ).astype("float64"),
        "residents_far": np.concatenate(
            [centres.residents_far.to_numpy(), ranked_sums.far_population.to_numpy()]
        ).astype("float64"),
        "moved_m": np.concatenate([centres.moved_m.to_numpy(), hmoved]),
        "x": np.concatenate([centres.geometry.x.to_numpy(), hx]),
        "y": np.concatenate([centres.geometry.y.to_numpy(), hy]),
    }
)
via["desert_id"] = via.desert_id.astype("int64")
via["kind"] = via.kind.astype("string")
via["via_id"] = pd.array(
    [
        f"d{d}_c" if kind == "centre" else f"d{d}_h{r}"
        for d, kind, r in zip(via.desert_id, via.kind, via["rank"], strict=True)
    ],
    dtype="string",
)
via = via.sort_values(["desert_id", "rank"], na_position="first").reset_index(drop=True)
via = gpd.GeoDataFrame(
    via[[*VIA_COLUMNS, "moved_m"]], geometry=gpd.points_from_xy(via.x, via.y), crs=METRIC
)

# ------------------------------------------------------ 6. checks against network and zones
study_area = zones.union_all()
centres["street_m"] = metres_to_street(centres.geometry)
centres["in_study_area"] = centres.geometry.covered_by(study_area)
via["street_m"] = metres_to_street(via.geometry)
hex_shapes = gpd.GeoSeries(
    [Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(h)]) for h in desert_hex.hex_id],
    crs=STORAGE,
).to_crs(METRIC)
group_shape = (
    gpd.GeoDataFrame({"desert_id": desert_hex.desert_id.to_numpy()}, geometry=hex_shapes.values)
    .dissolve("desert_id")
    .geometry
)
via["group_m"] = [
    group_shape.loc[d].distance(p) for d, p in zip(via.desert_id, via.geometry, strict=True)
]
via_zone = via.sjoin(zones[["zone", "geometry"]], how="left", predicate="within")
via_zone = via_zone[~via_zone.index.duplicated()]
via["zone"] = via_zone.zone.reindex(via.index).fillna("outside the zones").to_numpy()
via_per_zone = via.groupby("zone").size().reindex([*ZONE_NAMES, "outside the zones"], fill_value=0)
for zone, count in via_per_zone.items():
    note(f"via_points_{zone}", int(count), "centres and hexagons, by the zone holding the point")
for r in via[via.zone == EXCLUDED_ZONE_CHECK].itertuples():
    note(
        f"via_point_in_{EXCLUDED_ZONE_CHECK}",
        r.via_id,
        f"FLAG: via-point in {EXCLUDED_ZONE_CHECK} (desert group {r.desert_id})",
    )
note("desert_groups", len(centres), "number of desert groups under the rule; zero is allowed")

print("\nMerge test: via-points per desert group (centre + ranked hexagons)")
if len(via):
    print(via.groupby("desert_id").size().rename("via-points").to_string())
    print(
        f"Via-points inside their group's hexagons or within {GROUP_M} m of them: "
        f"{int((via.group_m <= GROUP_M).sum())} of {len(via)} (farthest {via.group_m.max():,.0f} m)"
        f"; within {STREET_M} m of a street: {int((via.street_m <= STREET_M).sum())} of "
        f"{len(via)} (farthest {via.street_m.max():,.0f} m); moved to a node by at most "
        f"{via.moved_m.max():,.0f} m"
    )
print(f"Via-points per zone: {via_per_zone.to_dict()}")
flagged = via.via_id[via.zone == EXCLUDED_ZONE_CHECK].tolist()
print(f"Via-points in {EXCLUDED_ZONE_CHECK} (flagged): {flagged if flagged else 'none'}")


# ---------------------------------------------------------- 7. k-means, a description (C)
clustered = hexagons.population >= MIN_CLUSTER_POPULATION
under_one = (hexagons.population > 0) & ~clustered
print(
    f"\nk-means: hexagons clustered (population >= {MIN_CLUSTER_POPULATION}): "
    f"{int(clustered.sum())}; left out: {int(under_one.sum())} holding under "
    f"{MIN_CLUSTER_POPULATION} resident and {int((hexagons.population <= 0).sum())} with none"
)
note("hexagons_clustered", int(clustered.sum()), f"population >= {MIN_CLUSTER_POPULATION}")
note("hexagons_under_one_resident", int(under_one.sum()), "left out of k-means")

data = hexagons.loc[clustered].reset_index(drop=True)
empty = data[FEATURES_COMPARISON].isna().sum()
if empty.any():
    raise SystemExit(f"Clustered hexagons with no value: {empty[empty > 0].to_dict()}")


def standardise(frame):
    spread = frame.std(ddof=0)
    if (spread == 0).any():
        raise SystemExit(f"Features with one value everywhere: {list(spread[spread == 0].index)}")
    return ((frame - frame.mean()) / spread).to_numpy()


def kmeans(x, k):
    return KMeans(n_clusters=k, n_init=N_INIT, random_state=SEED).fit(x)


def choose_k(x):
    """Silhouette score for every number of groups tried; keep the highest (tie: fewer)."""
    scores = {k: silhouette_score(x, kmeans(x, k).labels_) for k in COUNTS_TRIED}
    chosen = max(COUNTS_TRIED, key=lambda k: (scores[k], -k))
    return scores, chosen


def stability(x, labels, k):
    """Adjusted Rand index between the full clustering and each bootstrap refit."""
    rng = np.random.default_rng(SEED)
    n = len(x)
    out = []
    for _ in range(N_RESAMPLES):
        drawn = rng.integers(0, n, n)
        kept = np.unique(drawn)
        refit = kmeans(x[drawn], k)
        out.append(adjusted_rand_score(labels[kept], refit.predict(x[kept])))
    return np.array(out)


def renumber(labels):
    """Cluster ids by residents, largest first (tie: smallest hex_id), so ids are stable."""
    order = (
        pd.DataFrame({"label": labels, "population": data.population, "hex_id": data.hex_id})
        .groupby("label")
        .agg(residents=("population", "sum"), first=("hex_id", "min"))
        .sort_values(["residents", "first"], ascending=[False, True])
    )
    mapping = {old: new for new, old in enumerate(order.index)}
    return np.array([mapping[label] for label in labels])


x_main = standardise(data[FEATURES])
silhouettes, k_chosen = choose_k(x_main)
labels = renumber(kmeans(x_main, k_chosen).labels_)
again = renumber(kmeans(x_main, k_chosen).labels_)
stab = stability(x_main, labels, k_chosen)
data["cluster"] = labels

print(f"\nMerge test: silhouette score for each number of groups ({len(FEATURES)} features)")
for k in COUNTS_TRIED:
    print(f"  {k} groups: {silhouettes[k]:.4f}{'   <- kept' if k == k_chosen else ''}")
    note(f"silhouette_k{k}", round(silhouettes[k], 4), f"{len(FEATURES)} features, z-scores")
note("k_chosen", k_chosen, "highest silhouette score")

fingerprint = hashlib.sha256(
    (
        "".join(f"{h}:{c};" for h, c in zip(data.hex_id, labels, strict=True))
        + "".join(f"{h}:{d};" for h, d in zip(hexagons.hex_id, hexagons.desert_id, strict=True))
    ).encode("utf-8")
).hexdigest()[:16]
print(
    f"\nMerge test: same result on every run. Seed {SEED}; a second fit gives the same "
    f"clusters: {bool((labels == again).all())}. The desert rule has no randomness. "
    f"Fingerprint of clusters and desert groups: {fingerprint} (compare it across systems)"
)
note("cluster_fingerprint", fingerprint, "sha256 of hex_id:cluster and hex_id:desert_id, 16 chars")

ari_zones = adjusted_rand_score(data.zone, labels)
print(f"\nMerge test: stability over {N_RESAMPLES} bootstrap resamples (adjusted Rand index)")
print(
    f"  mean {stab.mean():.3f}, 5th percentile {np.percentile(stab, 5):.3f}, "
    f"minimum {stab.min():.3f}"
)
print(
    f"Agreement between the clusters and the {len(ZONE_NAMES)} zones (adjusted Rand index): "
    f"{ari_zones:.3f} ({len(FEATURES)} features)"
)
note("stability_mean_ari", round(stab.mean(), 4), f"{N_RESAMPLES} bootstrap resamples")
note("resample_ari_p05", round(np.percentile(stab, 5), 4), "5th percentile over resamples")
note("resample_ari_min", round(stab.min(), 4), "")
note(
    "adjusted_rand_clusters_vs_zones",
    round(ari_zones, 4),
    f"{len(FEATURES)} features (the clustering used); 1 = the clusters are the zones",
)

# Comparison only, never used downstream: the same procedure with the three zone rates added.
x_eight = standardise(data[FEATURES_COMPARISON])
silhouettes_8, k_8 = choose_k(x_eight)
labels_8 = renumber(kmeans(x_eight, k_8).labels_)
stab_8 = stability(x_eight, labels_8, k_8)
ari_zones_8 = adjusted_rand_score(data.zone, labels_8)
ari_both = adjusted_rand_score(labels, labels_8)
print(f"\nComparison only (not used downstream): with the zone rates {ZONE_RATES} added")
for k in COUNTS_TRIED:
    print(f"  {k} groups: silhouette {silhouettes_8[k]:.4f}{'   <- kept' if k == k_8 else ''}")
    note(f"silhouette_k{k}_with_zone_rates", round(silhouettes_8[k], 4), "comparison only")
print(
    f"  stability: mean {stab_8.mean():.3f}, minimum {stab_8.min():.3f}; agreement with the "
    f"zones {ari_zones_8:.3f}; agreement with the main clustering {ari_both:.3f}"
)
note("k_chosen_with_zone_rates", k_8, "comparison only")
note("stability_mean_ari_with_zone_rates", round(stab_8.mean(), 4), "comparison only")
note(
    "adjusted_rand_clusters_vs_zones_with_zone_rates",
    round(ari_zones_8, 4),
    f"{len(FEATURES_COMPARISON)} features, comparison only",
)
note(
    "adjusted_rand_with_vs_without_zone_rates", round(ari_both, 4), "1 = the two clusterings agree"
)

hexagons = hexagons.merge(data[["hex_id", "cluster"]], on="hex_id", how="left")
hexagons["cluster"] = hexagons.cluster.astype("Int64")

data["desert_residents"] = np.where(data.is_desert, data.population, 0.0)
profiles = (
    data.groupby("cluster")
    .agg(
        hexagons=("hex_id", "size"),
        residents=("population", "sum"),
        desert_residents=("desert_residents", "sum"),
    )
    .join(data.groupby("cluster")[[*FEATURES, *ZONE_RATES]].mean())
    .reset_index()
)
profiles.insert(
    3, "share_of_residents_in_desert_groups", profiles.desert_residents / profiles.residents
)
profiles = profiles.drop(columns="desert_residents")
profiles["zone_rates_note"] = (
    f"{', '.join(ZONE_RATES)}: means shown for description; they were not k-means inputs"
)
print("\nCluster profiles (a description; no cluster is named desert)")
print(profiles.drop(columns="zone_rates_note").round(2).to_string(index=False))

# ------------------------------------------------------------------------ 8. write the files
first_columns = [c for c in hexagons.columns if c not in ("cluster", "is_desert", "desert_id")]
hexagons[[*first_columns, "cluster", "is_desert"]].to_parquet(PROCESSED / "hexagons.parquet")
CENTRE_COLUMNS = ["desert_id", "residents", "residents_far", "hexagons", "hex_ids", "zone"]
centres[[*CENTRE_COLUMNS, "geometry"]].to_crs(STORAGE).to_parquet(
    PROCESSED / "desert_centres.parquet"
)
via[[*VIA_COLUMNS, "geometry"]].to_crs(STORAGE).to_parquet(PROCESSED / "via_points.parquet")
profiles.to_csv(PROCESSED / "cluster_profiles.csv", index=False, encoding="utf-8")
pd.DataFrame(diagnostics).astype({"value": "string"}).to_csv(
    PROCESSED / "cluster_diagnostics.csv", index=False, encoding="utf-8"
)

FIGURES.mkdir(exist_ok=True)
shown = [*FEATURES, *ZONE_RATES]
means = profiles.set_index("cluster")[shown]
z = (means - data[shown].mean()) / data[shown].std(ddof=0)
fig, ax = plt.subplots(figsize=(12, 1.4 + 0.7 * len(profiles)))
image = ax.imshow(z.to_numpy(), cmap="RdBu_r", vmin=-2.5, vmax=2.5, aspect="auto")
for i in range(z.shape[0]):
    for j in range(z.shape[1]):
        value = means.iloc[i, j]
        text = f"{value:,.0f}" if abs(value) >= 100 else f"{value:.2f}"
        ink = "white" if abs(z.iloc[i, j]) > 1.5 else "#222222"
        ax.text(j, i, text, ha="center", va="center", fontsize=8, color=ink)
ax.axvline(len(FEATURES) - 0.5, color="black", linewidth=1.5)
ax.set_xticks(
    range(len(shown)),
    [f.replace("_", " ") + ("\n(not an input)" if f in ZONE_RATES else "") for f in shown],
    rotation=30,
    ha="right",
)
ax.set_yticks(
    range(len(profiles)),
    [
        f"cluster {r.cluster}: {r.hexagons} hexagon{'s' if r.hexagons > 1 else ''}, "
        f"{r.residents:,.0f} residents, {r.share_of_residents_in_desert_groups:.0%} in a "
        "desert group"
        for r in profiles.itertuples()
    ],
)
ax.tick_params(length=0)
bar = fig.colorbar(image, ax=ax, fraction=0.03, pad=0.02)
bar.set_label("cluster mean, standard deviations\nfrom the mean of all hexagons", fontsize=8)
ax.set_title(
    f"Neighbourhood types (a description): k-means on {len(FEATURES)} features, {k_chosen} "
    f"groups (silhouette {silhouettes[k_chosen]:.2f}, stability {stab.mean():.2f}, "
    f"agreement with zones {ari_zones:.2f})",
    fontsize=10,
    loc="left",
)
ax.annotate(
    "Numbers: unstandardised cluster means. Right of the line: zone rates (one value per zone), "
    "shown per cluster, not used by k-means.\nDesert groups come from a written rule (at least "
    f"{MIN_SHARE_FAR:.0%} of a hexagon's residents more than {FAR_MINUTES} min from a bus stop "
    f"of the 2030 network, mapped today or planned; groups of at least {MIN_FAR_RESIDENTS:,} such "
    "residents), not from the clusters. Built-up growth 2015-2020 is a ratio (1.01 = +101%).\n"
    "Sources: HCP RGPH 2024, GHSL (CC BY 4.0), OpenStreetMap contributors (ODbL).",
    xy=(0, 0),
    xycoords="axes fraction",
    xytext=(0, -105),
    textcoords="offset points",
    fontsize=7,
    va="top",
)
fig.savefig(FIGURES / "cluster_profiles.png", dpi=150, bbox_inches="tight")
plt.close(fig)

# --------------------------------------------------------------------- 9. merge tests
problems = []
if not (labels == again).all():
    problems.append("two fits with the same seed gave different clusters")
if silhouettes[k_chosen] < max(silhouettes.values()):
    problems.append(f"{k_chosen} groups kept but it is not the highest silhouette score")
# The rule, checked on what is written.
kept_far = per_hex[per_hex.desert_id.notna()]
if not kept_far.is_far.all():
    problems.append("a desert hexagon is not a far hexagon")
if (groups.residents_far < MIN_FAR_RESIDENTS).any():
    problems.append("a desert group holds fewer far residents than desert_min_far_residents")
if len(centres) and share_desert_far < MIN_SHARE_FAR:
    problems.append(
        f"only {share_desert_far:.1%} of desert residents are far; the rule "
        f"guarantees at least {MIN_SHARE_FAR:.0%}"
    )
if hexagons.is_desert.sum() != groups.hexagons.sum():
    problems.append("is_desert does not mark exactly the hexagons of the kept groups")
for r in centres.itertuples():
    if not r.in_study_area:
        problems.append(f"desert centre {r.desert_id} is outside the study area")
    if r.street_m > STREET_M:
        problems.append(f"desert centre {r.desert_id} is {r.street_m:,.0f} m from a street")
for r in via.itertuples():
    if r.group_m > GROUP_M:
        problems.append(f"via-point {r.via_id} is {r.group_m:,.0f} m from its group's hexagons")
    if r.street_m > STREET_M:
        problems.append(f"via-point {r.via_id} is {r.street_m:,.0f} m from a street")
for desert_id, group in via[via.kind == "hexagon"].groupby("desert_id"):
    ranks = group["rank"].tolist()
    if ranks != list(range(1, len(ranks) + 1)):
        problems.append(f"desert group {desert_id}: ranks {ranks} are not 1, 2, ... in order")
    if (group.residents.diff().dropna() > 0).any():
        problems.append(f"desert group {desert_id}: residents rise as the rank goes up")
print(
    f"\nMerge test: ranks run from 1 with no gap or repeat, residents never rise: "
    f"{not any('rank' in p for p in problems)}"
)
if stab.mean() < MIN_STABILITY:
    print(
        f"WARNING: k-means stability {stab.mean():.3f} is under {MIN_STABILITY}. Ticket 08: the "
        "pull request says so and the report will too."
    )
if share_far_in_desert < WARN_SHARE_FAR_IN_GROUPS:
    print(
        f"WARNING: the desert groups hold {share_far_in_desert:.1%} of the residents beyond "
        f"{FAR_MINUTES} min, under {WARN_SHARE_FAR_IN_GROUPS:.0%}: most residents far from a "
        "formal bus stop live outside any desert group (information, not a stop)."
    )
if len(centres) == 0:
    print("No desert group under this rule: desert_centres and via_points are written empty.")
if problems:
    raise SystemExit(
        "Desert checks failed. Every output is written so it can be looked at, but nothing "
        "downstream may use it until the failure is discussed:\n- " + "\n- ".join(problems)
    )

print(
    f"\nAll checks passed. Wrote {len(centres)} desert groups and {len(via)} via-points. "
    f"Done in {time.time() - started:.0f} s"
)
