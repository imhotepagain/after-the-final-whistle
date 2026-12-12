"""Map of the transport deserts, and the 5 desert hexagons to check on satellite imagery.

Reads   data/processed/hexagons.parquet     with cluster and is_desert (06_deserts.py)
        data/processed/desert_centres.parquet  desert_id and hex_ids of each desert group
        data/processed/bus_lines.parquet    today's bus lines (OpenStreetMap)
        data/processed/bus_stops.parquet    today's bus stops (OpenStreetMap)
        data/processed/zones.parquet        the 7 zones
        config/sources.yaml                 licences and dates for the credit line
Writes  figures/deserts_map.png             hexagons coloured by cluster, bus lines on top
        docs/desert-check.md                the 5 desert hexagons with the most residents, with
                                            links to open each on imagery and the table a person
                                            fills in after looking

The satellite check is done by a person. This script picks the 5 hexagons and writes the table;
it never fills the verdict columns. When a table with the same 5 hexagons already exists, the
words a person typed are kept. When all 5 rows are filled in, the merge test "at least 4 of 5"
is checked here and the script stops if it fails. While they are empty, the script says so.
"""

import itertools
import re

import geopandas as gpd
import h3
import matplotlib
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from common import FIGURES, PROCESSED, ROOT, load_config

tangier = load_config()
sources = load_config("sources")
assumptions = load_config("assumptions")
MIN_CLUSTERED = assumptions["cluster_min_population"]["values"][0]
METRIC = tangier["crs"]["metric"]
STORAGE = tangier["crs"]["storage"]
DOCS = ROOT / "docs"

# Presentation settings. None of them changes a number in a table.
N_CHECK = 5  # ticket 09, step 2: the 5 desert hexagons with the most residents
SLIDE_INCHES = (13.33, 7.5)  # 16:9
DPI = 200
MIN_FONT_PT = 8  # smallest text on the figure (the credit line)
MIN_GREY_GAP_DESERT = 0.25  # desert outline vs every cluster fill, lightness 0..1, grey print
MIN_GREY_GAP_OTHER = 0.05  # between two cluster fills
MIN_CVD_DELTA_E_DESERT = 25  # desert outline vs every cluster fill, as a colour-blind reader sees
MIN_CVD_DELTA_E_OTHER = 10  # between two cluster fills, as a colour-blind reader sees them
MARGIN_M = 600  # empty border around the zones on the map
LINE_BAND_M = 1000  # bus lines are drawn this far outside the zones (the download band of 02)
DESERT_EDGE = "#3d0c00"  # outline and hatch of the desert hexagons, drawn over the clusters
CLUSTER_SCALE = (0.2, 0.6)  # part of matplotlib's YlGnBu scale used for the clusters
CHECK_IMAGERY_ZOOM = 16  # shows about one hexagon (about 0.9 km across) per screen

problems = []


def fail(message):
    raise SystemExit(f"STOP: {message}")


# ---------------------------------------------------------------- 1. inputs
for name in ("hexagons", "bus_lines", "bus_stops", "zones"):
    if not (PROCESSED / f"{name}.parquet").exists():
        fail(f"data/processed/{name}.parquet is missing. Run the earlier scripts first.")

hexes = gpd.read_parquet(PROCESSED / "hexagons.parquet")
for column in ("cluster", "is_desert", "population", "walk_min", "hex_id", "zone"):
    if column not in hexes.columns:
        fail(f"hexagons.parquet has no '{column}'. Run 06_deserts.py first.")
lines = gpd.read_parquet(PROCESSED / "bus_lines.parquet")
stops = gpd.read_parquet(PROCESSED / "bus_stops.parquet")
zones = gpd.read_parquet(PROCESSED / "zones.parquet")

hexes["is_desert"] = hexes["is_desert"].astype(bool)
if hexes.hex_id.duplicated().any():
    fail("hexagons.parquet repeats a hex_id")
clustered = hexes[hexes.cluster.notna()]
no_residents = hexes[hexes.cluster.isna()]
if not (hexes.loc[hexes.is_desert, "population"] > 0).all():
    fail("a desert hexagon has no residents")

# Deserts are the hexagons with is_desert true (the written rule of 06_deserts.py). The k-means
# clusters only describe neighbourhood types; no cluster is a desert. hexagons.parquet does not
# carry desert_id, so the group of each desert hexagon is read from desert_centres.parquet.
if not (PROCESSED / "desert_centres.parquet").exists():
    fail("data/processed/desert_centres.parquet is missing. Run 06_deserts.py first.")
centres = gpd.read_parquet(PROCESSED / "desert_centres.parquet")
desert_of = {h: int(r.desert_id) for r in centres.itertuples() for h in r.hex_ids}
hexes["desert_id"] = hexes.hex_id.map(desert_of).astype("Int64")
if set(desert_of) != set(hexes.loc[hexes.is_desert, "hex_id"]):
    fail(
        "desert_centres.parquet and hexagons.is_desert do not name the same hexagons. "
        "Run 06_deserts.py again."
    )
n_groups = len(centres)
print(
    f"Hexagons: {len(hexes)}; with a cluster {len(clustered)}; not clustered (under "
    f"{MIN_CLUSTERED:g} resident) "
    f"{len(no_residents)}; desert groups (written rule) {n_groups}: "
    f"{int(hexes.is_desert.sum())} hexagons, "
    f"{hexes.loc[hexes.is_desert, 'population'].sum():,.0f} residents"
)
print(
    "Desert hexagons per cluster (description only): "
    + ", ".join(
        f"{int(c)}: {n}" for c, n in hexes[hexes.is_desert].groupby("cluster").size().items()
    )
)

# Clusters, from the shortest to the longest resident-weighted mean walk.
profile = (
    clustered.assign(minutes_x_people=clustered.walk_min * clustered.population)
    .groupby("cluster")
    .agg(
        hexagons=("hex_id", "size"),
        residents=("population", "sum"),
        minutes_x_people=("minutes_x_people", "sum"),
    )
)
profile["walk_min"] = profile.minutes_x_people / profile.residents
profile = profile.sort_values("walk_min")
print(
    "Resident-weighted mean walk per cluster (min): "
    + ", ".join(f"{int(c)}: {w:.1f}" for c, w in profile.walk_min.items())
)
cluster_ids = [int(c) for c in profile.index]

# ---------------------------------------------------------------- 2. the 5 hexagons to check
desert_hexes = hexes[hexes.is_desert]
if len(desert_hexes) < N_CHECK:
    fail(f"only {len(desert_hexes)} desert hexagons; the check needs {N_CHECK}")
# Most residents first; ties broken by hex_id so the same 5 come out on every run.
check = desert_hexes.sort_values(["population", "hex_id"], ascending=[False, True]).head(N_CHECK)
check = check.reset_index(drop=True)
check.insert(0, "number", range(1, N_CHECK + 1))
centre_m = check.to_crs(METRIC).geometry.centroid
centre = gpd.GeoSeries(centre_m, crs=METRIC).to_crs(STORAGE)
check["lon"], check["lat"] = centre.x.values, centre.y.values
for _, row in check.iterrows():
    if h3.latlng_to_cell(row.lat, row.lon, tangier["units"]["h3_resolution"]) != row.hex_id:
        fail(f"hexagon {row.hex_id}: its outline does not match its H3 index")
if not (check.population.diff().dropna() <= 0).all():
    fail("the 5 hexagons are not in order of residents")
print(f"\nThe {N_CHECK} desert hexagons with the most residents:")
print(
    check[["number", "hex_id", "zone", "population", "lat", "lon"]].to_string(
        index=False, float_format=lambda v: f"{v:,.5f}" if abs(v) < 100 else f"{v:,.0f}"
    )
)


HEX_ID = re.compile(r"^[0-9a-f]{15}$")
YES_NO = {"yes", "no"}
# the cells a person types for each hexagon: built-up housing, share of housing, bus stop inside
# the hexagon, bus stop visible outside it, verdict, read by
EMPTY_READING = [""] * 6


def tally(found):
    """Rows that count, rows that pass, hexagons that do not pass, rows not counted with the
    reason, and rows filled wrongly. A row counts only when a named person read it: a row with
    an empty 'Read by' cell or one labelled as an AI agent's is not counted, and a verdict
    starting with 'unclear' does not pass (bias audit of ticket 09, finding 5)."""
    counted, passing, failing, not_counted, wrong = 0, 0, [], [], []
    for hex_id, typed in found.items():
        built, _, bus, bus_out, verdict, read_by = (t.strip() for t in typed)
        built, bus, bus_out = built.lower(), bus.lower(), bus_out.lower()
        if not built and not bus:
            continue
        if built not in YES_NO or bus not in YES_NO or (bus_out and bus_out not in YES_NO):
            wrong.append(
                f"hexagon {hex_id}: 'built-up housing' and the two 'bus stop' cells must each "
                f"be yes or no, found '{typed[0]}', '{typed[2]}' and '{typed[3]}'"
            )
            continue
        if not read_by:
            not_counted.append(f"{hex_id}: the 'Read by' cell is empty")
            continue
        if "ai agent" in read_by.lower():
            not_counted.append(f"{hex_id}: read by an AI agent, to be redone by a teammate")
            continue
        counted += 1
        if built == "yes" and bus == "no" and not verdict.lower().startswith("unclear"):
            passing += 1
        else:
            failing.append(hex_id)
    return counted, passing, failing, not_counted, wrong


def kept_readings(path, wanted_ids):
    """The words a person typed, by hex_id, when the file already lists the same 5 hexagons."""
    if not path.exists():
        return {}
    found = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 1 + len(EMPTY_READING) and HEX_ID.match(cells[0].strip("`")):
            found[cells[0].strip("`")] = cells[1:]
    if set(found) != set(wanted_ids):
        if found:
            print(
                "\nWARNING: docs/desert-check.md listed other hexagons; its readings do not "
                "apply to these 5 and are replaced by empty rows."
            )
        return {}
    return found


doc_path = DOCS / "desert-check.md"
readings = kept_readings(doc_path, check.hex_id)

# How many of the 5 rows a person has filled in so far. The figure may say "checked on imagery"
# only when all 5 are filled (bias audit of ticket 09, finding 1).
rows_filled, rows_passing, rows_failing, rows_not_counted, rows_wrong = tally(readings)
if rows_filled == N_CHECK:
    IMAGERY_LEGEND = "Hexagons checked on imagery (1 to 5)"
    IMAGERY_NOTE = (
        f"Numbers 1 to 5: on imagery, {rows_passing} of {N_CHECK} built-up with no stop in view"
    )
elif rows_filled:
    IMAGERY_LEGEND = "Picked for the imagery check (1 to 5)"
    IMAGERY_NOTE = f"Numbers 1 to 5: imagery check, {rows_filled} of {N_CHECK} read so far"
else:
    IMAGERY_LEGEND = "Picked for the imagery check (1 to 5)"
    IMAGERY_NOTE = "Numbers 1 to 5: imagery check not done yet"


# ---------------------------------------------------------------- 3. colours that survive grey print
def srgb_to_linear(rgb):
    rgb = np.asarray(rgb, dtype=float)
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(lin):
    lin = np.clip(lin, 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)


def lightness(rgb):
    """Relative luminance 0..1: how light the colour comes out in a grey print."""
    return float(srgb_to_linear(rgb[:3]) @ np.array([0.2126, 0.7152, 0.0722]))


def to_lab(rgb):
    lin = srgb_to_linear(rgb[:3])
    xyz = (
        np.array(
            [
                [0.4124, 0.3576, 0.1805],
                [0.2126, 0.7152, 0.0722],
                [0.0193, 0.1192, 0.9505],
            ]
        )
        @ lin
        / np.array([0.95047, 1.0, 1.08883])
    )
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


# Machado, Oliveira and Fernandes (2009), full severity, applied to linear RGB.
COLOUR_BLIND = {
    "protanopia": [
        [0.152286, 1.052583, -0.204868],
        [0.114503, 0.786281, 0.099216],
        [-0.003882, -0.048116, 1.051998],
    ],
    "deuteranopia": [
        [0.367322, 0.860646, -0.227968],
        [0.280085, 0.672501, 0.047413],
        [-0.011820, 0.042940, 0.968881],
    ],
    "tritanopia": [
        [1.255528, -0.076749, -0.178779],
        [-0.078411, 0.930809, 0.147602],
        [0.004733, 0.691367, 0.303900],
    ],
}


def as_seen(rgb, kind):
    return linear_to_srgb(np.array(COLOUR_BLIND[kind]) @ srgb_to_linear(rgb[:3]))


blues = plt.get_cmap("YlGnBu")(np.linspace(*CLUSTER_SCALE, max(len(cluster_ids), 1)))
fills = {}
for cluster, colour in zip(cluster_ids, blues, strict=False):
    fills[cluster] = tuple(colour[:3])
desert_rgb = to_rgb(DESERT_EDGE)

# The desert outline and hatch, drawn on top, must stand apart from every cluster fill; the
# cluster fills must stand apart from one another.
grey_desert = [abs(lightness(desert_rgb) - lightness(f)) for f in fills.values()]
grey_other = [
    abs(lightness(fills[a]) - lightness(fills[b]))
    for a, b in itertools.combinations(sorted(fills), 2)
]
cvd_desert, cvd_other = [], []
for kind in COLOUR_BLIND:
    seen_desert = to_lab(as_seen(desert_rgb, kind))
    for fill in fills.values():
        seen = to_lab(as_seen(fill, kind))
        cvd_desert.append((float(np.linalg.norm(seen_desert - seen)), kind))
    for a, b in itertools.combinations(sorted(fills), 2):
        seen_a, seen_b = to_lab(as_seen(fills[a], kind)), to_lab(as_seen(fills[b], kind))
        cvd_other.append((float(np.linalg.norm(seen_a - seen_b)), kind))
worst_desert_grey = min(grey_desert)
worst_other_grey = min(grey_other, default=1.0)
worst_cvd = min(cvd_desert, key=lambda g: g[0])
worst_cvd_other = min(cvd_other, key=lambda g: g[0], default=(100.0, "none"))
if worst_desert_grey < MIN_GREY_GAP_DESERT:
    problems.append(
        f"in grey print the desert outline is too close to a cluster fill ({worst_desert_grey:.2f})"
    )
if worst_other_grey < MIN_GREY_GAP_OTHER:
    problems.append(f"in grey print two clusters look alike (lightness gap {worst_other_grey:.2f})")
if worst_cvd[0] < MIN_CVD_DELTA_E_DESERT:
    problems.append(f"for a {worst_cvd[1]} reader the desert outline is too close to a fill")
if worst_cvd_other[0] < MIN_CVD_DELTA_E_OTHER:
    problems.append(f"for a {worst_cvd_other[1]} reader two cluster fills look alike")

# ---------------------------------------------------------------- 4. the map
zones_m = zones.to_crs(METRIC)
hexes_m = hexes.to_crs(METRIC)
stops_m = stops[stops.n_lines > 0].to_crs(METRIC)
lines_m = lines[lines.geometry.apply(lambda g: g is not None and not g.is_empty)].to_crs(METRIC)
lines_m = lines_m.clip(zones_m.union_all().buffer(LINE_BAND_M))
lines_m = lines_m[~lines_m.geometry.is_empty]
x0, y0, x1, y1 = zones_m.total_bounds
x0, y0, x1, y1 = x0 - MARGIN_M, y0 - MARGIN_M, x1 + MARGIN_M, y1 + MARGIN_M
print(
    f"\nDrawn: {len(lines_m)} of {len(lines)} bus routes (the rest have no mapped path or lie more than "
    f"{LINE_BAND_M} m outside the zones), "
    f"{len(lines_m.line.unique())} line refs; {len(stops_m)} stops on a line "
    f"of {len(stops)}; {len(hexes_m)} hexagons"
)

plt.rcParams["hatch.linewidth"] = 0.9
fig = plt.figure(figsize=SLIDE_INCHES, dpi=DPI, facecolor="white")
ax = fig.add_axes([0.01, 0.075, 0.69, 0.80])
ax.set_xlim(x0, x1)
ax.set_ylim(y0, y1)
ax.set_aspect("equal")
ax.set_axis_off()

# not clustered (under cluster_min_population residents): outline only,
# so they are not mistaken for a cluster
hexes_m[hexes_m.cluster.isna()].plot(
    ax=ax, facecolor="none", edgecolor="#b8b8b8", linewidth=0.4, zorder=1
)
for cluster, fill in fills.items():
    part = hexes_m[hexes_m.cluster.eq(cluster).fillna(False).astype(bool)]
    part.plot(ax=ax, facecolor=fill, edgecolor="white", linewidth=0.5, zorder=2)
zones_m.boundary.plot(ax=ax, color="#555555", linewidth=1.1, linestyle=(0, (5, 2)), zorder=4)
# desert hexagons on top of the clusters: hatch, and each group's outline over a white halo
desert_m = hexes_m[hexes_m.is_desert]
groups_m = desert_m[["desert_id", "geometry"]].dissolve("desert_id")
desert_m.plot(ax=ax, facecolor="none", edgecolor=DESERT_EDGE, hatch="////", linewidth=0, zorder=3)
groups_m.boundary.plot(ax=ax, color="white", linewidth=3.4, zorder=3.1)
groups_m.boundary.plot(ax=ax, color=DESERT_EDGE, linewidth=1.8, zorder=3.2)

halo = [pe.Stroke(linewidth=2.6, foreground="white"), pe.Normal()]
lines_m.plot(ax=ax, color="white", linewidth=2.2, zorder=5)
lines_m.plot(ax=ax, color="#111111", linewidth=0.9, zorder=6)
stops_m.plot(ax=ax, color="#111111", markersize=5, edgecolor="white", linewidth=0.3, zorder=7)

zone_labels = []
# zone names are placed away from the desert hexagons so they never hide one
keep_clear = hexes_m[hexes_m.is_desert].union_all().buffer(800)
for _, zone in zones_m.iterrows():
    free = zone.geometry.difference(keep_clear)
    point = (free if not free.is_empty else zone.geometry).representative_point()
    label = ax.annotate(
        zone.zone,
        (point.x, point.y),
        ha="center",
        va="center",
        fontsize=11,
        fontweight="bold",
        fontstyle="italic",
        color="#1a1a1a",
        zorder=9,
        path_effects=[pe.Stroke(linewidth=3.2, foreground="white"), pe.Normal()],
    )
    zone_labels.append(label)

for desert_id, group in groups_m.iterrows():
    right = group.geometry.bounds[2]
    point = group.geometry.representative_point()
    ax.annotate(
        f"D{desert_id}",
        (right, point.y),
        xytext=(5, 0),
        textcoords="offset points",
        ha="left",
        va="center",
        fontsize=10,
        fontweight="bold",
        color=DESERT_EDGE,
        zorder=9.5,
        bbox={"boxstyle": "square,pad=0.18", "facecolor": "white", "edgecolor": DESERT_EDGE},
    )

check_m = check.to_crs(METRIC)
for _, row in check_m.iterrows():
    point = row.geometry.centroid
    ax.annotate(
        str(row.number),
        (point.x, point.y),
        xytext=(-16, -16),
        textcoords="offset points",
        arrowprops={"arrowstyle": "-", "color": "black", "linewidth": 1.0},
        ha="center",
        va="center",
        fontsize=10.5,
        fontweight="bold",
        color="black",
        zorder=10,
        bbox={
            "boxstyle": "circle,pad=0.22",
            "facecolor": "white",
            "edgecolor": "black",
            "linewidth": 1.1,
        },
    )

# scale bar in metres: the map is drawn in a metric coordinate system, so its length is true
width_km = (x1 - x0) / 1000
scale_km = max(k for k in (1, 2, 5, 10, 20) if k <= width_km * 0.28)
bx, by = x0 + 0.03 * (x1 - x0), y0 + 0.04 * (y1 - y0)
half = scale_km * 500
ax.plot(
    [bx, bx + 2 * half], [by, by], color="black", linewidth=9.5, solid_capstyle="butt", zorder=10.5
)
ax.plot([bx, bx + half], [by, by], color="black", linewidth=7, solid_capstyle="butt", zorder=11)
ax.plot(
    [bx + half, bx + 2 * half],
    [by, by],
    color="white",
    linewidth=7,
    solid_capstyle="butt",
    zorder=11,
)
for position, text in (
    (bx, "0"),
    (bx + half, f"{scale_km / 2:g}"),
    (bx + 2 * half, f"{scale_km} km"),
):
    ax.text(
        position,
        by + 0.022 * (y1 - y0),
        text,
        ha="center",
        va="bottom",
        fontsize=10,
        zorder=11,
        path_effects=halo,
    )
nx, ny = x1 - 0.04 * (x1 - x0), y0 + 0.06 * (y1 - y0)
ax.annotate(
    "",
    xy=(nx, ny + 0.07 * (y1 - y0)),
    xytext=(nx, ny),
    arrowprops={"arrowstyle": "-|>", "color": "black", "linewidth": 1.6},
    zorder=11,
)
ax.text(
    nx,
    ny - 0.012 * (y1 - y0),
    "N",
    ha="center",
    va="top",
    fontsize=11,
    fontweight="bold",
    zorder=11,
    path_effects=halo,
)

# legend panel on the right
panel = fig.add_axes([0.715, 0.075, 0.275, 0.80])
panel.set_axis_off()
handles = []
walk_limit = assumptions["desert_walk_minutes"]["values"][0]
share_far = assumptions["desert_min_share_far"]["values"][0]
far_residents = assumptions["desert_min_far_residents"]["values"][0]
# how much of the problem the hatched groups hold (bias audit of ticket 09, finding 2)
cells = gpd.read_parquet(PROCESSED / "population_cells.parquet")
all_residents = float(cells.population.sum())
all_far = float(cells.population[cells.walk_min > walk_limit].sum())
far_in_groups = float(centres.residents_far.sum())
desert_all = float(hexes.loc[hexes.is_desert, "population"].sum())
_per = [
    f"D{int(r.desert_id)} {r.residents:,.0f}" for r in centres.sort_values("desert_id").itertuples()
]
_chunks = [_per[:2]] + [_per[n : n + 4] for n in range(2, len(_per), 4)]
per_group = ",\n".join(", ".join(chunk) for chunk in _chunks) + "."
handles.append(
    Patch(
        facecolor="white",
        edgecolor=DESERT_EDGE,
        hatch="////",
        linewidth=1.8,
        label=f"Transport desert, groups D1 to D{n_groups}:\n"
        f"{int(hexes.is_desert.sum())} hexagons, {desert_all:,.0f} residents, of whom\n"
        f"{far_in_groups:,.0f} beyond {walk_limit:g} min: {far_in_groups / all_far:.0%} of the "
        f"{all_far:,.0f}\n"
        f"such residents, {desert_all / all_residents:.1%} of all residents.\n"
        f"Residents per group: {per_group}\n"
        f"Rule: at least {share_far:.0%} of a hexagon's residents\n"
        f"walk over {walk_limit:g} min to a 2030 stop; joined\n"
        f"hexagons with {far_residents:,.0f}+ such residents",
    )
)
for cluster in cluster_ids:
    row = profile.loc[cluster]
    handles.append(
        Patch(
            facecolor=fills[cluster],
            edgecolor="white",
            label=f"Cluster {cluster}: {int(row.hexagons)} hexagons,\n"
            f"{row.residents:,.0f} residents, mean walk {row.walk_min:.1f} min",
        )
    )
handles += [
    Patch(
        facecolor="none",
        edgecolor="#b8b8b8",
        label=f"Not clustered: under {MIN_CLUSTERED:g} resident\n({len(no_residents)} hexagons)",
    ),
    Line2D([0], [0], color="#111111", linewidth=1.2, label="Bus line today (OpenStreetMap)"),
    Line2D(
        [0],
        [0],
        marker="o",
        color="none",
        markerfacecolor="#111111",
        markeredgecolor="white",
        markersize=5,
        label="Bus stop on a line",
    ),
    Line2D([0], [0], color="#555555", linewidth=1.1, linestyle=(0, (5, 2)), label="Zone boundary"),
    Line2D(
        [0],
        [0],
        marker="o",
        color="none",
        markerfacecolor="white",
        markeredgecolor="black",
        markersize=11,
        label=IMAGERY_LEGEND,
    ),
]
legend = panel.legend(
    handles=handles,
    loc="upper left",
    fontsize=9.5,
    frameon=False,
    labelspacing=0.6,
    handlelength=2.0,
    borderaxespad=0,
)
legend.set_title(
    "Neighbourhood types (H3 hexagons, 0.7 km²),\nk-means on five features, a description",
    prop={"size": 10, "weight": "bold"},
)
legend._legend_box.align = "left"
panel.text(
    0.0,
    0.0,
    "Lines and stops shown are today's network;\nthe 2029 rapid-bus line is not drawn.\n"
    "The desert rule uses the 2030 stops.\n"
    "Residents: HCP 2024 totals spread over\nthe grid by the GHSL 2020 pattern.\n"
    "Hatched area is not proportional to residents.",
    fontsize=9,
    va="bottom",
    ha="left",
    color="#333333",
    transform=panel.transAxes,
)

fig.text(
    0.012,
    0.955,
    "Where Tangier's neighbourhoods are far from a bus stop",
    fontsize=20,
    fontweight="bold",
    va="center",
    ha="left",
)
fig.text(
    0.012,
    0.912,
    "Hatched and outlined: transport-desert groups (written rule). Colours: neighbourhood types. "
    + IMAGERY_NOTE,
    fontsize=12,
    va="center",
    ha="left",
    color="#333333",
)

osm, hcp, ghsl = sources["osm"], sources["hcp_rgph2024"], sources["ghs_pop"]
credits = (
    f"Data: bus lines, stops and zone outlines © OpenStreetMap contributors (ODbL, pulled {osm['pulled']}); "
    f"population from HCP RGPH 2024 (pulled {hcp['pulled']}) spread by GHSL GHS-POP 2020 "
    f"(CC BY 4.0, European Commission JRC); built-up growth from GHSL GHS-BUILT-S. "
    f"Projection: UTM 30N. Map built by scripts/06b_deserts_map.py."
)
credit_text = fig.text(
    0.012, 0.022, credits, fontsize=MIN_FONT_PT, va="center", ha="left", color="#333333", wrap=True
)
FIGURES.mkdir(parents=True, exist_ok=True)
figure_path = FIGURES / "deserts_map.png"
fig.savefig(
    figure_path,
    dpi=DPI,
    metadata={"Software": f"Matplotlib {matplotlib.__version__}, scripts/06b_deserts_map.py"},
)

# readability on a slide, measured on the figure that was just drawn
texts = [t for t in fig.findobj(plt.Text) if t.get_text().strip()]
smallest = min(t.get_fontsize() for t in texts)
named = {t.get_text() for t in zone_labels}
for needed in ("OpenStreetMap", "GHSL", "HCP"):
    if needed not in credit_text.get_text():
        problems.append(f"the credit line does not name {needed}")
if len(named) != len(zones):
    problems.append(f"{len(named)} zone names drawn for {len(zones)} zones")
if smallest < MIN_FONT_PT:
    problems.append(f"text as small as {smallest:.1f} pt")
if legend is None or not legend.get_visible():
    problems.append("no legend")
if figure_path.stat().st_size == 0:
    problems.append("the figure is empty")
plt.close(fig)

print("\nMap tests")
print(
    f"  figure {figure_path.relative_to(ROOT)}: {SLIDE_INCHES[0]} x {SLIDE_INCHES[1]} in at {DPI} dpi"
)
print(
    f"  legend entries {len(handles)}; zone names drawn {len(named)} of {len(zones)}; "
    f"scale bar {scale_km} km (map in {METRIC}, metres); smallest text {smallest:.1f} pt"
)
print("  credits name: OpenStreetMap, GHSL, HCP")
print(
    f"  grey print: desert outline vs cluster fills, smallest lightness gap "
    f"{worst_desert_grey:.2f} (needs {MIN_GREY_GAP_DESERT}); between cluster fills "
    f"{worst_other_grey:.2f} (needs {MIN_GREY_GAP_OTHER})"
)
print(
    f"  colour-blind: smallest colour distance, desert outline vs a cluster fill "
    f"{worst_cvd[0]:.0f} ({worst_cvd[1]}; needs {MIN_CVD_DELTA_E_DESERT}); between cluster "
    f"fills {worst_cvd_other[0]:.0f} ({worst_cvd_other[1]}; needs {MIN_CVD_DELTA_E_OTHER}); "
    f"the deserts also carry a hatch"
)

# ---------------------------------------------------------------- 5. the satellite-check page
stops_hex = gpd.sjoin(
    stops_m[["stop_id", "geometry"]],
    check_m[["hex_id", "geometry"]],
    predicate="within",
    how="inner",
)
stops_in = stops_hex.groupby("hex_id").size()
nearest = {}
for _, row in check_m.iterrows():
    nearest[row.hex_id] = float(stops_m.distance(row.geometry.centroid).min())

HEADER_VERDICT = [
    "Built-up housing (yes/no)",
    "About what share of the hexagon is housing (%)",
    "Bus stop in view inside the hexagon (yes/no)",
    "Bus stop visible on the same screen outside the hexagon (yes/no)",
    "Verdict",
    "Read by, date, imagery source and its date",
]
# What our own tables say about each of the 5 hexagons, for the comparison table (bias audit of
# ticket 09, findings 3 and 4): grid cells with residents, cells on industrial land, and the
# nearest stop of the 2030 table, which is the one the desert rule uses.
cells_m = cells.to_crs(METRIC)
cells_m["geometry"] = cells_m.geometry.centroid
cells_hex = gpd.sjoin(cells_m, check_m[["hex_id", "geometry"]], predicate="within", how="inner")
grid = cells_hex.groupby("hex_id").agg(
    cells=("cell_id", "size"),
    with_residents=("population", lambda v: int((v > 0).sum())),
    industrial=("on_industrial_land", "sum"),
    ghs=("ghs_population", "sum"),
)
stops_2030 = gpd.read_parquet(PROCESSED / "bus_stops_2030.parquet")
stops_2030_m = stops_2030[stops_2030.n_lines > 0].to_crs(METRIC)
nearest_2030, edge_2030 = {}, {}
for _, row in check_m.iterrows():
    nearest_2030[row.hex_id] = float(stops_2030_m.distance(row.geometry.centroid).min())
    edge_2030[row.hex_id] = float(stops_2030_m.distance(row.geometry).min())


def corners(hex_id):
    return "; ".join(f"{lat:.5f}, {lon:.5f}" for lat, lon in h3.cell_to_boundary(hex_id))


rows_facts, rows_links, rows_read, rows_compare = [], [], [], []
for _, r in check.iterrows():
    here = f"{r.lat:.5f},{r.lon:.5f}"
    rows_facts.append(
        f"| {r.number} | `{r.hex_id}` | D{r.desert_id} | {r.zone} | {r.lat:.5f}, {r.lon:.5f} "
        f"| {r.population:,.0f} "
        f"| [satellite](https://www.google.com/maps/@{here},{CHECK_IMAGERY_ZOOM}z/data=!3m1!1e3) |"
    )
    rows_links.append(
        f"| {r.number} "
        f"| [Google Maps satellite](https://www.google.com/maps/@{here},{CHECK_IMAGERY_ZOOM}z/data=!3m1!1e3) "
        f"| [Bing aerial](https://www.bing.com/maps?cp={r.lat:.5f}~{r.lon:.5f}&lvl={CHECK_IMAGERY_ZOOM}&style=a) "
        f"| [Esri Wayback (dated imagery)](https://livingatlas.arcgis.com/wayback/#mapCenter={r.lon:.5f}%2C{r.lat:.5f}%2C{CHECK_IMAGERY_ZOOM}) "
        f"| [OpenStreetMap](https://www.openstreetmap.org/#map={CHECK_IMAGERY_ZOOM}/{r.lat:.5f}/{r.lon:.5f}) |"
    )
    typed = readings.get(r.hex_id, EMPTY_READING)
    rows_read.append(f"| `{r.hex_id}` | " + " | ".join(typed) + " |")
    g = grid.loc[r.hex_id]
    rows_compare.append(
        f"| {r.number} | `{r.hex_id}` | {int(g.with_residents)} of {int(g.cells)} "
        f"| {int(g.industrial)} | {int(stops_in.get(r.hex_id, 0))} | {nearest[r.hex_id]:,.0f} "
        f"| {nearest_2030[r.hex_id]:,.0f} | {edge_2030[r.hex_id]:,.0f} "
        f"| {r.walk_min:.1f} | {int(r.lines_within_500m)} |"
    )
first = check.iloc[0]
g1 = grid.loc[first.hex_id]
near_edge = sorted(edge_2030[h] for h in check.hex_id if 0 < edge_2030[h] <= 150)

doc = f"""# Satellite check of 5 desert hexagons

Written by `scripts/06b_deserts_map.py` from `data/processed/hexagons.parquet`; the map is
`figures/deserts_map.png`, where the hexagons carry the numbers 1 to 5 below. The script picks
the hexagons and writes everything except the reading, which a person types in the last table.
Re-running the script keeps the reading as long as the same 5 hexagons come out.

**Rule (ticket 09, step 2):** the 5 desert hexagons (`is_desert`, the written rule of
`06_deserts.py`) with the most residents, whatever their desert group; ties are broken by hex_id. Limit to name in the report: these are
the *largest* desert hexagons, the likeliest to be built up. A pass here shows that the label is not an artefact in the clearest
cases. It does not show that every desert hexagon is built-up housing.

## The 5 hexagons

| # | Hexagon (H3, resolution 8) | Desert group | Zone | Centre (latitude, longitude) | Residents (2024) | Imagery |
|---|---|---|---|---|---|---|
{chr(10).join(rows_facts)}

Residents are HCP 2024 totals spread over the grid by the GHSL 2020 pattern, so a hexagon the
imagery shows as empty may still carry residents in the table: that is a finding, write it down.
A hexagon is about 0.9 km across. Corners, for drawing it on the imagery:

{chr(10).join(f"- {r.number}: {corners(r.hex_id)}" for _, r in check.iterrows())}

## Open each on imagery

Zoom level {CHECK_IMAGERY_ZOOM} shows about one hexagon. Use the newest imagery the viewer offers and
write down its date: Esri Wayback lists the date of each image; the other viewers show it at
the bottom of the map.

| # | Satellite | Aerial | Dated imagery | Street map (to compare) |
|---|---|---|---|---|
{chr(10).join(rows_links)}

## The reading (a person fills this in, looking at imagery only)

- **Built-up housing:** `yes` when most of the hexagon is houses or apartment blocks; `no` when it is
  mostly fields, bare land, forest, industry or a large single site. Any other word is rejected by the
  script.
- **About what share of the hexagon is housing:** a rough percentage, by eye. It is recorded, not
  tested: it shows how much of the hexagon the word `yes` stands for.
- **Bus stop in view inside the hexagon:** `yes` when a bus stop or shelter can be seen from the
  imagery or from street view inside the hexagon; `no` otherwise. Do not look at the table below
  before filling this in.
- **Bus stop visible on the same screen outside the hexagon:** `yes` or `no`. It is recorded, not
  tested: stops lie just outside the edge of several of these hexagons.
- **Verdict:** `real desert` (built-up housing and no bus stop in view), `not a desert`, or `unclear`
  with a few words why.
- **Read by:** name, date, imagery source and the date of the image. A reading made by an AI agent
  must be labelled "read by an AI agent on <date>, to be redone by a teammate" and does not
  replace a teammate's.

Merge test: at least 4 of the 5 are `yes` for built-up housing and `no` for bus stop in view
inside the hexagon. A row counts only when its last cell names the person who read it; a row
labelled as an AI agent's is not counted, and a verdict starting with `unclear` does not pass.
If fewer than 4 pass, that is a stop-and-discuss, not a reason to change the wording above,
which was written before any reading.

| Hexagon | {" | ".join(HEADER_VERDICT)} |
|---|---|---|---|---|---|---|
{chr(10).join(rows_read)}

## For comparison, after reading (from our tables, not from imagery)

| # | Hexagon | Grid cells with residents, of the cells in it | Cells on OpenStreetMap industrial land | Today's OpenStreetMap stops on a line inside it | Centre to the nearest of today's stops (m, straight line) | Centre to the nearest stop of the 2030 table (m) | Edge of the hexagon to the nearest stop of the 2030 table (m; 0 = inside) | Mean walk to a stop of the 2030 table (min) | Today's lines with a stop within 500 m of the centre |
|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows_compare)}

The desert rule and the mean walk use the 2030 stop table (today's mapped stops, line 19 as
drawn, the planned rapid bus); the stop counts and the lines are today's OpenStreetMap stops.

**Limits to name in the report.** A "built-up housing" reading confirms that people live in the
hexagon, not how many: hexagon 1 carries {first.population:,.0f} residents,
{first.population / g1.ghs:.1f} times the GHSL 2020 count for the same cells, and
{int(g1.industrial)} of its {int(g1.cells)} grid cells are on industrial land. A bus stop is
rarely visible on satellite imagery, so "no bus stop in view" cannot catch a stop missing from
OpenStreetMap; a stop of the 2030 table lies {near_edge[0]:,.0f} to {near_edge[-1]:,.0f} m
outside the edge of {len(near_edge)} of the 5 hexagons.

A mismatch between a reading and this table is not an error to hide: OpenStreetMap may miss a stop
(see `docs/bus-data-check.md`), or imagery may show a stop that is not on a line.

Imagery viewers are public web pages and not data sources of the pipeline; nothing is downloaded.
"""
DOCS.mkdir(parents=True, exist_ok=True)
doc_path.write_text(doc, encoding="utf-8")
print(f"\nWrote {doc_path.relative_to(ROOT)} ({N_CHECK} hexagons)")

# ---------------------------------------------------------------- 6. the satellite-check test
filled, passes, fails = rows_filled, rows_passing, rows_failing
problems.extend(rows_wrong)
print("\nSatellite check (done by a person)")
for line in rows_not_counted:
    print(f"  not counted: {line}")
if filled == 0:
    print(
        f"  not done yet: 0 of {N_CHECK} rows filled in docs/desert-check.md. The merge test "
        f"'at least 4 of 5' stays open until a teammate has looked."
    )
else:
    print(
        f"  rows read by a named person: {filled} of {N_CHECK}; built-up housing, no bus stop "
        f"in view inside the hexagon and a verdict that is not 'unclear': {passes}"
    )
    if passes + (N_CHECK - filled) < 4:
        problems.append(
            f"only {passes} of {N_CHECK} hexagons are built-up housing with no bus stop in view "
            f"({', '.join(fails)} are not). Stop and discuss before merging."
        )
    elif filled < N_CHECK:
        print(f"  {N_CHECK - filled} rows still empty: the test cannot be closed yet.")
    else:
        print("  test 'at least 4 of the 5': passed")

if problems:
    print("\nFAILED:")
    for problem in problems:
        print(f"  - {problem}")
    raise SystemExit("A merge test of ticket 09 failed; see above.")
print("All checks of 06b_deserts_map.py passed (the satellite reading is a person's).")
