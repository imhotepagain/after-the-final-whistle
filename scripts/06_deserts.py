"""Neighbourhood types by k-means, the transport-desert cluster, its centres and via-points.

Reads   data/processed/hexagons.parquet          from 05_hexagons.py: one row per H3 hexagon
                                                 with its eight features
        data/processed/population_cells.parquet  from 04_walk_access.py: walk_min per 100 m cell
        data/processed/zones.parquet             from 00_boundaries.py: the study area
        data/processed/walk_network.graphml      from 02_bus_network.py: streets on foot
Writes  data/processed/hexagons.parquet          the same file with cluster and is_desert added
        data/processed/cluster_profiles.csv      per cluster: hexagons, residents, feature means
        data/processed/cluster_diagnostics.csv   measure, value, note: how far the clusters can
                                                 be trusted (see below)
        data/processed/desert_centres.parquet    one point per group of neighbouring desert
                                                 hexagons, with the residents it stands for
        data/processed/via_points.parquet        per desert group: its centre and its most
                                                 populated hexagon centres, ranked
        figures/cluster_profiles.png             the cluster profiles

Method (ticket 08, #10). Every number comes from config/assumptions.yaml (ticket 08 block).
1. The hexagons with residents (population > 0) are clustered on the features listed in
   cluster_features, each standardised (z-score). k-means is run for each number of groups in
   cluster_counts_tried and the number with the highest silhouette score is kept (a tie goes
   to the smaller number). Cluster ids are then renumbered by residents, largest first, so the
   ids do not depend on the order k-means happens to find them in.
2. Stability: k-means is refitted on cluster_resamples bootstrap resamples and compared with
   the full clustering on the hexagons drawn (adjusted Rand index); stability is the mean.
3. The desert rule, written here before any result was looked at and never changed after:
   the desert cluster is the one with the longest resident-weighted mean walk_min.
4. Desert hexagons that share an edge (H3 neighbours) form a group; each group's centre is
   the mean of its hexagon centres weighted by residents.
5. Via-points: each group's centre plus its via_hexagons_written_per_desert most populated
   hexagon centres, ranked by residents (ties broken by hex_id).

What the clusters can and cannot show (docs/audit.md, finding 3). Three features
(illiteracy, unemployment, slum housing) hold one value per zone, so the clusters may mostly
redraw the zones, and walking time is both an input and the naming rule. The script does
not hide this; it measures it in cluster_diagnostics.csv: the agreement between clusters and
zones, the same clustering with the three zone rates left out (comparison only, never used
downstream), and the two-by-two table of residents (in a desert hexagon or not, beyond 10
minutes' walk or not) with both shares. The bus access measured here is formal bus access
only: distance to a mapped stop, not how often buses come.

Every merge test of the ticket is checked below; the script stops with the numbers when one
fails. A stability under 0.7 does not stop it: the ticket asks for the pull request and the
report to say so. Every output is written before the tests, so a failure can be looked at
and discussed; run_all stops at the failure, so nothing downstream runs on it.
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
from shapely.geometry import Point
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


FEATURES = list(single("cluster_features"))
SCALING = single("cluster_scaling")
COUNTS_TRIED = sorted(single("cluster_counts_tried"))
N_INIT = single("kmeans_n_init")
SEED = single("cluster_random_seed")
N_RESAMPLES = single("cluster_resamples")
RESAMPLE_METHOD = single("cluster_resample_method")
VIA_HEXAGONS = single("via_hexagons_written_per_desert")
if SCALING != "zscore":
    raise SystemExit(f"cluster_scaling '{SCALING}' is not written in this script (zscore only).")
if RESAMPLE_METHOD != "bootstrap":
    raise SystemExit(
        f"cluster_resample_method '{RESAMPLE_METHOD}' is not written (bootstrap only)."
    )

# Merge-test thresholds, copied word for word from ticket 08 (#10). They decide whether the
# script passes or stops; they never change a cluster, a desert or a via-point.
MIN_STABILITY = 0.7  # "Stability over 200 resamples is at least 0.7"
MIN_SHARE_FAR = 0.5  # "under 50% means stop and discuss before merging"
FAR_MINUTES = 10  # "beyond 10 minutes' walk"; beyond means strictly more than 10 minutes
CENTRES_MIN, CENTRES_MAX = 5, 8  # "5 to 8 desert centres"
STREET_M = 300  # "within 300 m of a street" (the walking network)

# Ticket 07 step 4 copies these three rates from the hexagon's zone: one value per zone.
ZONE_RATES = ["illiteracy_rate", "unemployment_rate", "pct_slum_housing"]

diagnostics = []  # rows of cluster_diagnostics.csv


def note(measure, value, text=""):
    diagnostics.append({"measure": measure, "value": value, "note": text})


# --------------------------------------------------------------------------- 1. the hexagons
hexagons = gpd.read_parquet(PROCESSED / "hexagons.parquet")
hexagons = hexagons.drop(columns=["cluster", "is_desert"], errors="ignore")
needed = ["hex_id", "zone", "population", *FEATURES, "geometry"]
missing = [c for c in needed if c not in hexagons.columns]
if missing:
    raise SystemExit(f"hexagons.parquet lacks {missing}; run 05_hexagons.py first.")
if hexagons.hex_id.duplicated().any():
    raise SystemExit("hexagons.parquet has the same hex_id twice.")
bad_res = [h for h in hexagons.hex_id if h3.get_resolution(h) != H3_RESOLUTION]
if bad_res:
    raise SystemExit(f"{len(bad_res)} hexagons are not at H3 resolution {H3_RESOLUTION}.")
hexagons = hexagons.sort_values("hex_id").reset_index(drop=True)

clustered = hexagons.population > 0
under_one = clustered & (hexagons.population < 1)
print(
    f"Hexagons: {len(hexagons)}; clustered (population > 0): {clustered.sum()}, "
    f"of which {under_one.sum()} hold under one resident."
)
note("hexagons_clustered", int(clustered.sum()), "hexagons with population > 0")
note("hexagons_under_one_resident", int(under_one.sum()), "clustered, but under one resident")

data = hexagons.loc[clustered].reset_index(drop=True)
empty = data[FEATURES].isna().sum()
if empty.any():
    raise SystemExit(f"Hexagons with residents but no value: {empty[empty > 0].to_dict()}")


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
    best = max(COUNTS_TRIED, key=lambda k: (scores[k], -k))
    return scores, best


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


x_all = standardise(data[FEATURES])
silhouettes, k_chosen = choose_k(x_all)
labels = renumber(kmeans(x_all, k_chosen).labels_)
again = renumber(kmeans(x_all, k_chosen).labels_)
stab = stability(x_all, labels, k_chosen)
data["cluster"] = labels

print("\nMerge test: silhouette score for each number of groups (all features)")
for k in COUNTS_TRIED:
    print(f"  {k} groups: {silhouettes[k]:.4f}{'   <- kept' if k == k_chosen else ''}")
    note(f"silhouette_k{k}", round(silhouettes[k], 4), f"{len(FEATURES)} features, z-scores")
note("k_chosen", k_chosen, "highest silhouette score")

fingerprint = hashlib.sha256(
    "".join(f"{h}:{c};" for h, c in zip(data.hex_id, labels, strict=True)).encode("utf-8")
).hexdigest()[:16]
print(
    f"\nMerge test: same result on every run. Seed {SEED}; a second fit gives the same "
    f"clusters: {bool((labels == again).all())}. Fingerprint of the clusters: {fingerprint} "
    "(compare it across systems)"
)
note("cluster_fingerprint", fingerprint, "sha256 of hex_id:cluster, first 16 characters")

ari_zones = adjusted_rand_score(data.zone, labels)
print(f"\nMerge test: stability over {N_RESAMPLES} bootstrap resamples (adjusted Rand index)")
print(
    f"  mean {stab.mean():.3f}, 5th percentile {np.percentile(stab, 5):.3f}, "
    f"minimum {stab.min():.3f}"
)
print(f"Agreement between the clusters and the 7 zones (adjusted Rand index): {ari_zones:.3f}")
note("stability_mean_ari", round(stab.mean(), 4), f"{N_RESAMPLES} bootstrap resamples")
note("resample_ari_p05", round(np.percentile(stab, 5), 4), "5th percentile over resamples")
note("resample_ari_min", round(stab.min(), 4), "")
note(
    "adjusted_rand_clusters_vs_zones",
    round(ari_zones, 4),
    "adjusted Rand index; 1 = the clusters are the zones",
)

# Comparison only, never used downstream: the same procedure without the three zone rates.
features_no_rates = [f for f in FEATURES if f not in ZONE_RATES]
x_no_rates = standardise(data[features_no_rates])
silhouettes_nr, k_nr = choose_k(x_no_rates)
labels_nr = renumber(kmeans(x_no_rates, k_nr).labels_)
stab_nr = stability(x_no_rates, labels_nr, k_nr)
ari_zones_nr = adjusted_rand_score(data.zone, labels_nr)
ari_both = adjusted_rand_score(labels, labels_nr)
print(f"\nComparison only (not used downstream): without the zone rates {ZONE_RATES}")
for k in COUNTS_TRIED:
    print(f"  {k} groups: silhouette {silhouettes_nr[k]:.4f}{'   <- kept' if k == k_nr else ''}")
    note(f"silhouette_k{k}_without_zone_rates", round(silhouettes_nr[k], 4), "comparison only")
print(
    f"  stability: mean {stab_nr.mean():.3f}, minimum {stab_nr.min():.3f}; agreement with the "
    f"zones {ari_zones_nr:.3f}; agreement with the main clustering {ari_both:.3f}"
)
note("k_chosen_without_zone_rates", k_nr, "comparison only")
note("stability_mean_ari_without_zone_rates", round(stab_nr.mean(), 4), "comparison only")
note("resample_ari_min_without_zone_rates", round(stab_nr.min(), 4), "comparison only")
note(
    "adjusted_rand_clusters_vs_zones_without_zone_rates", round(ari_zones_nr, 4), "comparison only"
)
note(
    "adjusted_rand_with_vs_without_zone_rates", round(ari_both, 4), "1 = the two clusterings agree"
)

# ------------------------------------------------------------------- 2. name the desert
# THE RULE (written before any result was seen): the desert cluster is the cluster with the
# longest resident-weighted mean walk_min. A tie goes to the smaller cluster id.
weighted_walk = (
    data.assign(walk_x_pop=data.walk_min * data.population)
    .groupby("cluster")[["walk_x_pop", "population"]]
    .sum()
)
weighted_walk = weighted_walk.walk_x_pop / weighted_walk.population
desert_cluster = int(weighted_walk.idxmax())
data["is_desert"] = data.cluster == desert_cluster
for c, minutes in weighted_walk.items():
    note(f"walk_min_resident_weighted_cluster_{c}", round(minutes, 2), "minutes")
note("desert_cluster", desert_cluster, "longest resident-weighted mean walk_min")

hexagons = hexagons.merge(data[["hex_id", "cluster", "is_desert"]], on="hex_id", how="left")
hexagons["cluster"] = hexagons.cluster.astype("Int64")
hexagons["is_desert"] = hexagons.is_desert.astype("boolean").fillna(False).astype(bool)

profiles = (
    data.groupby("cluster")
    .agg(hexagons=("hex_id", "size"), residents=("population", "sum"))
    .join(data.groupby("cluster")[FEATURES].mean())
    .reset_index()
)
profiles.insert(1, "is_desert", profiles.cluster == desert_cluster)
print(f"\nCluster profiles (desert cluster: {desert_cluster})")
print(profiles.round(2).to_string(index=False))
print("Resident-weighted mean walk_min per cluster:", weighted_walk.round(2).to_dict())

# --------------------------------------------- 3. desert residents, cell by cell (2 x 2 table)
cells = gpd.read_parquet(PROCESSED / "population_cells.parquet")
if "walk_min" not in cells.columns:
    raise SystemExit("population_cells.parquet has no walk_min; run 04_walk_access.py first.")
cells = cells[cells.population > 0]
cells_hex = [
    h3.latlng_to_cell(y, x, H3_RESOLUTION)
    for x, y in zip(cells.geometry.x, cells.geometry.y, strict=True)
]
desert_set = set(hexagons.hex_id[hexagons.is_desert])
known = set(hexagons.hex_id)
lost = sum(h not in known for h in cells_hex)
if lost:
    raise SystemExit(f"{lost} cells with residents fall in no hexagon of hexagons.parquet.")
in_desert = np.array([h in desert_set for h in cells_hex])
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
    index=["in a desert hexagon", "not in a desert hexagon"],
)
desert_residents = pop[in_desert].sum()
desert_hex_residents = hexagons.population[hexagons.is_desert].sum()
if abs(desert_residents - desert_hex_residents) > 1:
    raise SystemExit(
        f"Desert residents differ: {desert_residents:,.1f} by cell, "
        f"{desert_hex_residents:,.1f} by hexagon."
    )
# Residents with no walking time count in the denominator, not as beyond 10 minutes: the
# share can only be understated by them, never overstated.
share_desert_far = pop[in_desert & far].sum() / desert_residents if desert_residents else 0.0
share_far_in_desert = pop[in_desert & far].sum() / pop[far].sum() if pop[far].sum() else 0.0
print(
    f"\nResidents (population_cells.walk_min) by desert hexagon and walk beyond {FAR_MINUTES} min"
)
print(table.round(0).to_string())
print(
    f"Merge test: share of desert-cluster residents beyond {FAR_MINUTES} min: "
    f"{share_desert_far:.1%}"
)
print(
    f"Share of all residents beyond {FAR_MINUTES} min who live in a desert hexagon: "
    f"{share_far_in_desert:.1%} (the rest, {1 - share_far_in_desert:.1%}, live outside any desert)"
)
for row, key in (("in a desert hexagon", "desert"), ("not in a desert hexagon", "not_desert")):
    for col in table.columns:
        name = col.replace(" ", "_").replace("_min", "min")
        note(f"residents_{key}_{name}", round(table.loc[row, col], 1), "residents (2024)")
note(
    "share_desert_residents_beyond_10min",
    round(share_desert_far, 4),
    "denominator: all desert residents",
)
note(
    "share_beyond_10min_residents_in_desert",
    round(share_far_in_desert, 4),
    "denominator: all residents beyond 10 min",
)

per_zone = hexagons[hexagons.is_desert].groupby("zone").population.sum()
per_zone = per_zone.reindex(sorted(hexagons.zone.unique()), fill_value=0.0)
print(
    f"\nMerge test: residents in desert hexagons: {desert_hex_residents:,.0f} in total; per zone:"
)
print(per_zone.round(0).to_string())
note("desert_residents_total", round(desert_hex_residents, 1), "residents (2024)")
for zone, residents in per_zone.items():
    note(f"desert_residents_{zone}", round(residents, 1), "by the hexagon's zone")

# ----------------------------------------------------------------- 4. desert groups, centres
desert_hex = hexagons[hexagons.is_desert].sort_values("hex_id").reset_index(drop=True)
position = {h: i for i, h in enumerate(desert_hex.hex_id)}
pairs = [
    (i, position[n])
    for i, h in enumerate(desert_hex.hex_id)
    for n in h3.grid_ring(h, 1)  # the 6 hexagons sharing an edge with h
    if n in position
]
rows, cols = (np.array(p, dtype=int) for p in zip(*pairs, strict=True)) if pairs else ([], [])
size = len(desert_hex)
graph = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(size, size))
_, component = connected_components(graph, directed=False)
desert_hex["component"] = component

centre_xy = gpd.GeoSeries(
    [Point(lon, lat) for lat, lon in (h3.cell_to_latlng(h) for h in desert_hex.hex_id)],
    crs=STORAGE,
).to_crs(METRIC)
desert_hex["centre_x"], desert_hex["centre_y"] = centre_xy.x.to_numpy(), centre_xy.y.to_numpy()
desert_hex["wx"] = desert_hex.centre_x * desert_hex.population
desert_hex["wy"] = desert_hex.centre_y * desert_hex.population
groups = (
    desert_hex.groupby("component")
    .agg(
        residents=("population", "sum"),
        hexagons=("hex_id", "size"),
        first=("hex_id", "min"),
        wx=("wx", "sum"),
        wy=("wy", "sum"),
        hex_ids=("hex_id", lambda s: sorted(s)),
    )
    .sort_values(["residents", "first"], ascending=[False, True])
    .reset_index()
)
groups["desert_id"] = np.arange(1, len(groups) + 1)
desert_hex = desert_hex.merge(groups[["component", "desert_id"]], on="component")
zones = gpd.read_parquet(PROCESSED / "zones.parquet").to_crs(METRIC)
centres = gpd.GeoDataFrame(
    groups[["desert_id", "residents", "hexagons", "hex_ids"]],
    geometry=gpd.points_from_xy(groups.wx / groups.residents, groups.wy / groups.residents),
    crs=METRIC,
)
centres = centres.sjoin(zones[["zone", "geometry"]], how="left", predicate="within")
centres = centres.drop(columns="index_right").drop_duplicates("desert_id")  # point on a border
centres = centres[["desert_id", "residents", "hexagons", "hex_ids", "zone", "geometry"]]
centres["desert_id"] = centres.desert_id.astype("int64")
centres["hexagons"] = centres.hexagons.astype("int64")

# ------------------------------------------------------------------------- 5. via-points
ranked = desert_hex.sort_values(
    ["desert_id", "population", "hex_id"], ascending=[True, False, True]
)
ranked = ranked.groupby("desert_id").head(VIA_HEXAGONS).copy()
ranked["rank"] = ranked.groupby("desert_id").cumcount() + 1
hex_points = gpd.GeoDataFrame(
    {
        "desert_id": ranked.desert_id.to_numpy(),
        "kind": "hexagon",
        "rank": ranked["rank"].to_numpy(),
        "hex_id": ranked.hex_id.to_numpy(),
        "residents": ranked.population.to_numpy(),
    },
    geometry=gpd.points_from_xy(ranked.centre_x, ranked.centre_y),
    crs=METRIC,
)
centre_points = gpd.GeoDataFrame(
    {
        "desert_id": centres.desert_id.to_numpy(),
        "kind": "centre",
        "rank": pd.NA,
        "hex_id": None,
        "residents": centres.residents.to_numpy(),
    },
    geometry=centres.geometry.to_numpy(),
    crs=METRIC,
)
via = pd.concat([centre_points, hex_points], ignore_index=True)
via["rank"] = via["rank"].astype("Int64")
via["desert_id"] = via.desert_id.astype("int64")
via["hex_id"] = via.hex_id.astype("string")
via["via_id"] = [
    f"d{d}_c" if kind == "centre" else f"d{d}_h{r}"
    for d, kind, r in zip(via.desert_id, via.kind, via["rank"], strict=True)
]
via = via.sort_values(["desert_id", "rank"], na_position="first").reset_index(drop=True)
via = gpd.GeoDataFrame(
    via[["via_id", "desert_id", "kind", "rank", "hex_id", "residents", "geometry"]],
    geometry="geometry",
    crs=METRIC,
)

# --------------------------------------------------------- 6. checks against the walk network
print("\nLoading the walking network (about 15 s)...", flush=True)
walk = ox.load_graphml(PROCESSED / "walk_network.graphml")
streets = ox.graph_to_gdfs(walk, nodes=False).to_crs(METRIC).reset_index(drop=True)
streets_index = streets.sindex


def metres_to_street(points):
    if len(points) == 0:
        return np.array([])
    found, distance = streets_index.nearest(points.geometry, return_distance=True)
    out = np.full(len(points), np.inf)
    out[found[0]] = distance
    return out


study_area = zones.union_all()
centres["street_m"] = metres_to_street(centres)
centres["in_study_area"] = centres.geometry.covered_by(study_area)
via["street_m"] = metres_to_street(via)
group_shape = (
    hexagons.loc[hexagons.is_desert, ["hex_id", "geometry"]]
    .merge(desert_hex[["hex_id", "desert_id"]], on="hex_id")
    .to_crs(METRIC)
    .dissolve("desert_id")
    .geometry
)
via["in_group"] = [
    group_shape.loc[d].covers(p) for d, p in zip(via.desert_id, via.geometry, strict=True)
]
via_zone = via.sjoin(zones[["zone", "geometry"]], how="left", predicate="within")
via_zone = via_zone.drop_duplicates("via_id")
via_per_zone = via_zone.groupby("zone").size().reindex(per_zone.index, fill_value=0)
for zone, count in via_per_zone.items():
    note(f"via_points_{zone}", int(count), "centres and hexagons, by the zone holding the point")
note("desert_groups", len(centres), f"merge test asks for {CENTRES_MIN} to {CENTRES_MAX}")

print(f"\nMerge test: desert centres: {len(centres)} (ticket: {CENTRES_MIN} to {CENTRES_MAX})")
print(
    centres.drop(columns=["geometry", "hex_ids"])
    .assign(residents=centres.residents.round(0), street_m=centres.street_m.round(0))
    .to_string(index=False)
)
print("\nMerge test: via-points per desert group (centre + ranked hexagons)")
print(via.groupby("desert_id").size().rename("via-points").to_string())
print(f"Via-points per zone: {via_per_zone.to_dict()}")
print(
    f"Via-points inside their desert group: {int(via.in_group.sum())} of {len(via)}; "
    f"within {STREET_M} m of a street: {int((via.street_m <= STREET_M).sum())} of {len(via)} "
    f"(farthest {via.street_m.max():,.0f} m)"
)

# ------------------------------------------------------------------------ 7. write the files
hexagons.to_parquet(PROCESSED / "hexagons.parquet")
centres.drop(columns=["street_m", "in_study_area"]).to_crs(STORAGE).to_parquet(
    PROCESSED / "desert_centres.parquet"
)
via.drop(columns=["street_m", "in_group"]).to_crs(STORAGE).to_parquet(
    PROCESSED / "via_points.parquet"
)
profiles.to_csv(PROCESSED / "cluster_profiles.csv", index=False, encoding="utf-8")
pd.DataFrame(diagnostics).to_csv(
    PROCESSED / "cluster_diagnostics.csv", index=False, encoding="utf-8"
)

FIGURES.mkdir(exist_ok=True)
means = profiles.set_index("cluster")[FEATURES]
z = (means - data[FEATURES].mean()) / data[FEATURES].std(ddof=0)
fig, ax = plt.subplots(figsize=(11, 1.2 + 0.7 * len(profiles)))
image = ax.imshow(z.to_numpy(), cmap="RdBu_r", vmin=-2.5, vmax=2.5, aspect="auto")
for i in range(z.shape[0]):
    for j in range(z.shape[1]):
        value = means.iloc[i, j]
        text = f"{value:,.0f}" if abs(value) >= 100 else f"{value:.2f}"
        ink = "white" if abs(z.iloc[i, j]) > 1.5 else "#222222"
        ax.text(j, i, text, ha="center", va="center", fontsize=8, color=ink)
ax.set_xticks(
    range(len(FEATURES)), [f.replace("_", " ") for f in FEATURES], rotation=30, ha="right"
)
ax.set_yticks(
    range(len(profiles)),
    [
        f"cluster {r.cluster}{' (desert)' if r.is_desert else ''}: "
        f"{r.hexagons} hexagon{'s' if r.hexagons > 1 else ''}, {r.residents:,.0f} residents"
        for r in profiles.itertuples()
    ],
)
ax.tick_params(length=0)
bar = fig.colorbar(image, ax=ax, fraction=0.03, pad=0.02)
bar.set_label("cluster mean, standard deviations\nfrom the mean of all hexagons", fontsize=8)
ax.set_title(
    f"Neighbourhood types: k-means on {len(FEATURES)} features, {k_chosen} groups "
    f"(silhouette {silhouettes[k_chosen]:.2f}, stability {stab.mean():.2f}, "
    f"agreement with zones {ari_zones:.2f})",
    fontsize=10,
    loc="left",
)
ax.annotate(
    "Numbers: unstandardised cluster means. Desert = cluster with the longest resident-weighted "
    "walk to a stop (formal bus access). Three features are zone rates (one value per zone).\n"
    "Sources: HCP RGPH 2024, GHSL (CC BY 4.0), OpenStreetMap contributors (ODbL).",
    xy=(0, 0),
    xycoords="axes fraction",
    xytext=(0, -95),
    textcoords="offset points",
    fontsize=7,
    va="top",
)
fig.savefig(FIGURES / "cluster_profiles.png", dpi=150, bbox_inches="tight")
plt.close(fig)

# --------------------------------------------------------------------- 8. merge tests
problems = []
if not (labels == again).all():
    problems.append("two fits with the same seed gave different clusters")
if silhouettes[k_chosen] < max(silhouettes.values()):
    problems.append(f"{k_chosen} groups kept but it is not the best silhouette score")
if share_desert_far < MIN_SHARE_FAR:
    problems.append(
        f"only {share_desert_far:.1%} of desert-cluster residents are beyond {FAR_MINUTES} "
        f"minutes (ticket: under {MIN_SHARE_FAR:.0%} means stop and discuss before merging)"
    )
if not CENTRES_MIN <= len(centres) <= CENTRES_MAX:
    problems.append(
        f"{len(centres)} desert centres, outside {CENTRES_MIN} to {CENTRES_MAX}: stop and "
        "discuss; nothing (k, rule, features) is changed to bring it into range"
    )
for r in centres.itertuples():
    if not r.in_study_area:
        problems.append(f"desert centre {r.desert_id} is outside the study area")
    if r.street_m > STREET_M:
        problems.append(f"desert centre {r.desert_id} is {r.street_m:,.0f} m from a street")
for r in via.itertuples():
    if not r.in_group:
        problems.append(f"via-point {r.via_id} is outside its desert group")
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
        f"WARNING: stability {stab.mean():.3f} is under {MIN_STABILITY}. Ticket 08: the pull "
        "request says so and the report will too."
    )
if problems:
    raise SystemExit(
        "Desert checks failed. Every output is written so it can be looked at, but nothing "
        "downstream may use it until the failure is discussed:\n- " + "\n- ".join(problems)
    )

print(
    f"\nAll checks passed. Wrote {len(centres)} desert centres and {len(via)} via-points. "
    f"Done in {time.time() - started:.0f} s"
)
