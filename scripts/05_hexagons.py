"""Neighbourhood hexagons: every H3 hexagon described by the same few numbers.

Reads   data/processed/population_cells.parquet  residents and walk_min per 100 m cell
                                                 (walk_min comes from 04_walk_access.py)
        data/processed/bus_stops.parquet         today's OpenStreetMap stops, for lines_within_500m
        data/processed/hcp_zones.parquet         the three HCP rates, one per zone
        GHS-BUILT-S R2023A, 100 m, epochs 2015 and 2020, downloaded once into data/raw/ghsl/
        config/tangier.yaml                      h3_resolution, crs, city_centre
Writes  data/processed/hexagons.parquet          one row per hexagon holding a cell centre:
        hex_id, zone, population, density_per_km2, built_growth_2015_2020, walk_min,
        lines_within_500m, illiteracy_rate, unemployment_rate, pct_slum_housing, km_to_centre,
        geometry (the outline)

How each column is made
- Cells go into H3 hexagons through their centre (h3.latlng_to_cell), at the resolution in
  config/tangier.yaml (8, about 0.7 km²). A hexagon is kept if it holds the centre of at least
  one cell of population_cells, with residents or not.
- zone: a hexagon at the edge of two zones holds cells of both. It gets the zone that holds
  most of its residents (most of its cells when it has none). The script prints how many
  residents live in a cell whose own zone is not their hexagon's zone.
- population: the sum of its cells.
- density_per_km2: population divided by the area of the hexagon that lies inside the study
  zones (EPSG:32630). A hexagon cut by the coast or by the edge of the zones would otherwise look
  emptier than it is, and the sea or the next commune would count as empty land; that leans
  towards "thinly populated", so we do not do it. The script prints how many hexagons and how
  many residents this touches, and what the density would be over the whole hexagon.
- built_growth_2015_2020: (built-up m² in 2020 - in 2015) / in 2015, GHS-BUILT-S summed over the
  100 m cells whose centre is in the hexagon, the whole hexagon, inside the zones or not. A
  hexagon with no built-up surface in 2015 has no ratio and gets 0 (see the comment at step 4).
  A hexagon outside -5%..+100% must be listed with its reason in EXPLAINED_OUTSIDE below, or the
  script stops (merge test 4).
- walk_min: the average of the cells' walk_min, each cell weighted by its residents. It is the
  'all stops' time of 04_walk_access.py, computed with the 2030 stops. Null for a hexagon with no
  residents.
- lines_within_500m: how many different bus lines have a stop of today's bus_stops.parquet
  within 500 m (straight line) of the hexagon centre. A stop on no line counts for nothing.
- illiteracy_rate, unemployment_rate, pct_slum_housing: copied from the hexagon's zone.
  Every hexagon of a zone gets the same value: HCP publishes no finer figure, so these three
  features say nothing about differences between neighbourhoods of one zone.
- km_to_centre: straight-line km from the hexagon centre to the city_centre point of
  config/tangier.yaml, the point OpenStreetMap itself gives for the city.

The first run downloads the two GHS-BUILT-S tiles and keeps them in data/raw/ghsl, so later runs
work offline and give the same result.
"""

import time
import zipfile

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import rasterio
import requests
from pyproj import Transformer
from rasterio.windows import Window
from scipy.spatial import cKDTree
from shapely.geometry import Polygon

from common import PROCESSED, RAW, load_config

started = time.time()
tangier = load_config()
STORAGE = tangier["crs"]["storage"]
METRIC = tangier["crs"]["metric"]
MOLLWEIDE = "ESRI:54009"
H3_RESOLUTION = tangier["units"]["h3_resolution"]
CENTRE = tangier["city_centre"]

# Numbers of the ticket (issue 9, "07 · Neighbourhood hexagons with their features").
LINES_RADIUS_M = 500  # step 3: lines with a stop within 500 m of the hexagon centre
GROWTH_MIN, GROWTH_MAX = -0.05, 1.00  # merge test: built-up growth between -5% and +100%
TICKET_TOTAL = 1_395_900  # merge test: hexagon populations add up to this, within 1 person
TOLERANCE = 1  # persons
RATES = ["illiteracy_rate", "unemployment_rate", "pct_slum_housing"]  # step 4
EPOCHS = (2015, 2020)
FEATURES = [
    "density_per_km2",
    "built_growth_2015_2020",
    "walk_min",
    "lines_within_500m",
    *RATES,
    "km_to_centre",
]
OUTPUT_COLUMNS = ["hex_id", "zone", "population", *FEATURES]  # the geometry column comes last

# Hexagons whose built-up growth is outside the ticket's range, and why (merge test 4:
# "anything outside is explained"). The script prints the evidence for each one on every run.
# A hexagon outside the range that is not listed here stops the script.
SMALL_BASE = (
    "small base: under 1% of the hexagon was built-up in 2015 (share_built_2015), so a modest "
    "gain in built-up surface is a large ratio. The layer is used as it is, not checked on imagery."
)
DOUBLED = (
    "built-up surface more than doubled from a base of 1% of the hexagon or more (the shares and "
    "the gain in m² are printed below from the layer): the layer's own figure, not checked on "
    "imagery."
)
SMALL_BASE_SHARE = 0.01  # a 'small base' is under 1% of the hexagon built-up in 2015 (checked)
EXPLAINED_OUTSIDE = {
    "88391a0361fffff": SMALL_BASE,
    "88391a182bfffff": SMALL_BASE,
    "88391a183dfffff": SMALL_BASE,
    "88391a1955fffff": SMALL_BASE,
    "88391a1aa1fffff": SMALL_BASE,
    "88391a1abbfffff": SMALL_BASE,
    "88391acc35fffff": SMALL_BASE,
    "88391acc37fffff": SMALL_BASE,
    "88391acc8dfffff": DOUBLED,
    "88391acce9fffff": SMALL_BASE,
}

cells = gpd.read_parquet(PROCESSED / "population_cells.parquet")
stops = gpd.read_parquet(PROCESSED / "bus_stops.parquet")
hcp = gpd.read_parquet(PROCESSED / "hcp_zones.parquet")

if "walk_min" not in cells.columns:
    raise SystemExit(
        "population_cells.parquet has no walk_min column: run 04_walk_access.py before this script."
    )
if len(cells) == 0 or cells["cell_id"].duplicated().any():
    raise SystemExit("population_cells.parquet is empty or has repeated cell_id values.")
if H3_RESOLUTION != 8:
    raise SystemExit(
        f"config/tangier.yaml units.h3_resolution is {H3_RESOLUTION}; the ticket says 8."
    )

# 1. Group the cells into hexagons through the cell centre.
centre_lon, centre_lat = cells.geometry.x.to_numpy(), cells.geometry.y.to_numpy()
cells["hex_id"] = [
    h3.latlng_to_cell(lat, lon, H3_RESOLUTION) for lon, lat in zip(centre_lon, centre_lat)
]
hex_ids = np.sort(cells["hex_id"].unique())
print(f"{len(cells):,} cells fall into {len(hex_ids):,} hexagons at resolution {H3_RESOLUTION}")

# The hexagon outlines and centres. h3 gives (latitude, longitude) pairs.
outline = gpd.GeoSeries(
    [Polygon([(lon, lat) for lat, lon in h3.cell_to_boundary(h)]) for h in hex_ids],
    index=hex_ids,
    crs=STORAGE,
)
to_metric = Transformer.from_crs(STORAGE, METRIC, always_xy=True)
to_storage = Transformer.from_crs(MOLLWEIDE, STORAGE, always_xy=True)
hex_centre_ll = np.array([h3.cell_to_latlng(h)[::-1] for h in hex_ids])  # lon, lat
centre_x_m, centre_y_m = to_metric.transform(hex_centre_ll[:, 0], hex_centre_ll[:, 1])
hex_centre_xy = np.c_[centre_x_m, centre_y_m]

# 2. Zone, population and walking time per hexagon.
by_zone = (
    cells.groupby(["hex_id", "zone"])
    .agg(population=("population", "sum"), n_cells=("cell_id", "size"))
    .reset_index()
    .sort_values(["hex_id", "population", "n_cells", "zone"], ascending=[True, False, False, True])
)
hex_zone = by_zone.drop_duplicates("hex_id").set_index("hex_id")["zone"].reindex(hex_ids)
hexagons = pd.DataFrame({"hex_id": hex_ids, "zone": hex_zone.to_numpy()})
hexagons = hexagons.set_index("hex_id")
hexagons["population"] = cells.groupby("hex_id")["population"].sum().reindex(hex_ids)

residents = cells[cells["population"] > 0]
if residents["walk_min"].isna().any():
    raise SystemExit(
        f"{residents['walk_min'].isna().sum()} cells with residents have no walk_min: "
        "04_walk_access.py should give every cell with residents a walking time."
    )
weighted = (residents["population"] * residents["walk_min"]).groupby(residents["hex_id"]).sum()
hexagons["walk_min"] = (weighted / hexagons["population"]).reindex(hex_ids)
hexagons.loc[hexagons["population"] <= 0, "walk_min"] = np.nan

# Residents whose cell is in another zone than their hexagon: what the zone rule moves.
cell_hex_zone = cells["hex_id"].map(hexagons["zone"])
moved_residents = cells.loc[cell_hex_zone != cells["zone"], "population"].sum()
hexagons_over_zones = (cells.groupby("hex_id")["zone"].nunique() > 1).sum()

# 3. Density: residents per km² of the part of the hexagon that lies inside the study zones.
#    Our residents are counted only inside the zones, and the zone outlines stop at the shore, so
#    a hexagon cut by the coast or by the edge of the zones would look emptier than it is if the
#    sea or the land of the next commune counted in its area. That would push the edge hexagons
#    towards the thinly populated group, i.e. towards "desert", so the cautious choice is to
#    divide by the area inside the zones.
outline_metric = outline.to_crs(METRIC)
area_km2 = outline_metric.area.to_numpy() / 1e6
zones_union = hcp.to_crs(METRIC).union_all()
inside_km2 = outline_metric.intersection(zones_union).area.to_numpy() / 1e6
if (inside_km2 <= 0).any():
    raise SystemExit("A hexagon holds a cell centre but has no area inside the study zones.")
inside_share = inside_km2 / area_km2
hexagons["density_per_km2"] = hexagons["population"] / inside_km2
density_whole_hexagon = hexagons["population"] / area_km2  # information only, see the report

# 4. Built-up growth from the two GHS-BUILT-S tiles.
left, bottom, right, top = outline.to_crs(MOLLWEIDE).total_bounds
tiles = {
    f"R{int((9_000_000 - y) // 1_000_000) + 1}_C{int((x + 18_041_000) // 1_000_000) + 1}"
    for x in (left, right)
    for y in (bottom, top)
}
if len(tiles) != 1:
    raise SystemExit(f"The hexagons span several GHSL tiles ({sorted(tiles)}); join them first.")
tile = tiles.pop()
ghsl_dir = RAW / "ghsl"


def built_tile(epoch: int):
    """Path of the GHS-BUILT-S tile of this epoch; downloads it unless it is already there."""
    name = f"GHS_BUILT_S_E{epoch}_GLOBE_R2023A_54009_100_V1_0_{tile}"
    tif = ghsl_dir / f"{name}.tif"
    if tif.exists():
        print(f"Using the GHS-BUILT-S {epoch} tile {tile} already in data/raw/ghsl")
        return tif
    url = (
        "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_BUILT_S_GLOBE_R2023A/"
        f"GHS_BUILT_S_E{epoch}_GLOBE_R2023A_54009_100/V1-0/tiles/{name}.zip"
    )
    print(f"Downloading GHS-BUILT-S {epoch} tile {tile} (about 12 MB)...", flush=True)
    ghsl_dir.mkdir(parents=True, exist_ok=True)
    archive = ghsl_dir / f"{name}.zip"
    partial = ghsl_dir / f"{name}.part"  # renamed once complete: a cut never leaves half a file
    try:
        with requests.get(url, stream=True, timeout=60) as answer:
            answer.raise_for_status()
            with open(partial, "wb") as f:
                f.writelines(answer.iter_content(chunk_size=1 << 20))
    except requests.RequestException as problem:
        raise SystemExit(
            f"Could not download the GHS-BUILT-S tile ({type(problem).__name__}).\n"
            f"Check the internet connection and run again. Address: {url}"
        ) from None
    partial.replace(archive)
    with zipfile.ZipFile(archive) as z:
        z.extract(tif.name, ghsl_dir)
    archive.unlink()
    return tif


built = {}
window_transform = None
for epoch in EPOCHS:
    with rasterio.open(built_tile(epoch)) as src:
        if src.crs.to_string() != MOLLWEIDE or src.res != (100.0, 100.0):
            raise SystemExit(
                f"Unexpected grid: {src.crs}, {src.res} m. Expected {MOLLWEIDE}, 100 m."
            )
        row_top, col_left = src.index(left, top)
        row_bottom, col_right = src.index(right, bottom)
        if row_top < 0 or col_left < 0 or row_bottom >= src.height or col_right >= src.width:
            raise SystemExit(f"The hexagons go beyond tile {tile}: the tile was not picked right.")
        window = Window(col_left, row_top, col_right - col_left + 1, row_bottom - row_top + 1)
        grid = src.read(1, window=window).astype("float64")
        if src.nodata is not None:
            n_nodata = int((grid == src.nodata).sum())
            if n_nodata:
                raise SystemExit(
                    f"GHS-BUILT-S {epoch} has {n_nodata} 'no data' cells in the study area."
                )
        this_transform = src.window_transform(window)
    if window_transform is not None and this_transform != window_transform:
        raise SystemExit("The 2015 and 2020 built-up grids are not on the same cells.")
    window_transform = this_transform
    built[epoch] = grid
if (built[2015] < 0).any() or (built[2020] < 0).any():
    raise SystemExit("GHS-BUILT-S has negative built-up values.")

# Each raster cell goes to the hexagon that holds its centre. Cells with no built-up surface in
# either epoch add nothing to the sums, so only the others are placed.
rows, cols = np.nonzero((built[2015] > 0) | (built[2020] > 0))
xs = window_transform.c + (cols + 0.5) * window_transform.a
ys = window_transform.f + (rows + 0.5) * window_transform.e
lon, lat = to_storage.transform(xs, ys)
raster_hex = pd.Series([h3.latlng_to_cell(la, lo, H3_RESOLUTION) for lo, la in zip(lon, lat)])
sums = (
    pd.DataFrame({"built_2015": built[2015][rows, cols], "built_2020": built[2020][rows, cols]})
    .groupby(raster_hex.to_numpy())
    .sum()
)
sums = sums.reindex(hex_ids).fillna(0.0)
sums.index.name = "hex_id"
with np.errstate(divide="ignore", invalid="ignore"):
    growth = (sums["built_2020"] - sums["built_2015"]) / sums["built_2015"]
# A ratio needs a starting surface. A hexagon with no built-up surface in 2015 has no ratio, and
# test 2 wants a value for every hexagon with residents. Our choice, not the ticket's: such a
# hexagon gets 0, "no growth measured". With none built in 2020 either, that is exact. With some
# built in 2020 it understates, and a growth that is credited to the hexagon would favour the
# story that the outskirts are changing, so the cautious value is 0. The report names them.
zero_base = sums["built_2015"] == 0
growth = growth.where(~zero_base, 0.0)
hexagons["built_growth_2015_2020"] = growth
sums["share_built_2015"] = sums["built_2015"] / (area_km2 * 1e6)
sums["share_built_2020"] = sums["built_2020"] / (area_km2 * 1e6)


def outside_detail(mask: pd.Series) -> pd.DataFrame:
    """Evidence for the hexagons in mask: residents, growth, built-up m² and share of the hexagon."""
    detail = hexagons.loc[mask, ["zone", "population", "built_growth_2015_2020"]]
    return detail.join(sums.loc[mask])


# 5. Different bus lines with a stop within 500 m of the hexagon centre (today's OSM stops).
on_a_line = stops[stops["n_lines"] > 0].to_crs(METRIC)
stop_lines = [set(text.split(",")) for text in on_a_line["lines"]]
stop_tree = cKDTree(np.c_[on_a_line.geometry.x, on_a_line.geometry.y])
near = stop_tree.query_ball_point(hex_centre_xy, r=LINES_RADIUS_M)
hexagons["lines_within_500m"] = [
    len(set().union(*(stop_lines[i] for i in found))) if len(found) else 0 for found in near
]
hexagons["lines_within_500m"] = hexagons["lines_within_500m"].astype("int64")

# 6. The three HCP rates, copied from the hexagon's zone.
zone_rates = hcp.set_index("zone")[RATES]
for rate in RATES:
    hexagons[rate] = hexagons["zone"].map(zone_rates[rate])

# 7. Distance to the city centre point (straight line, EPSG:32630).
centre_x, centre_y = to_metric.transform(CENTRE["lon"], CENTRE["lat"])
hexagons["km_to_centre"] = (
    np.hypot(hex_centre_xy[:, 0] - centre_x, hex_centre_xy[:, 1] - centre_y) / 1000
)

# 8. Merge tests (ticket #9): stop here, with the reason, if the result is not what we expect.
problems = []
hcp_total = hcp["population"].sum()
total = hexagons["population"].sum()
if abs(total - hcp_total) > TOLERANCE:
    problems.append(f"hexagon populations add up to {total:,.2f}, HCP's total is {hcp_total:,.0f}")
if abs(total - TICKET_TOTAL) > TOLERANCE:
    problems.append(f"hexagon populations add up to {total:,.2f}, not {TICKET_TOTAL:,} +/- 1")
with_residents = hexagons["population"] > 0
columns = [c for c in OUTPUT_COLUMNS if c != "hex_id"]
missing = hexagons.loc[with_residents, columns].isna().sum()
missing = missing[missing > 0]
if len(missing):
    problems.append(
        "hexagons with residents lack a value: "
        + ", ".join(f"{col} ({n})" for col, n in missing.items())
    )
if hexagons["zone"].isna().any() or not hexagons["zone"].isin(hcp["zone"]).all():
    problems.append("some hexagons have no zone, or a zone that is not one of the study zones")
if (hexagons.index.map(h3.get_resolution) != H3_RESOLUTION).any():
    problems.append(f"some hexagons are not at resolution {H3_RESOLUTION}")
if hexagons.index.duplicated().any():
    problems.append("a hexagon appears twice")
outside = hexagons["built_growth_2015_2020"].notna() & ~hexagons["built_growth_2015_2020"].between(
    GROWTH_MIN, GROWTH_MAX
)
# "Anything outside is explained" (ticket): a hexagon outside the range passes only if it is in
# EXPLAINED_OUTSIDE with a reason. Any other hexagon outside the range stops the script.
unexplained = outside & ~hexagons.index.isin(list(EXPLAINED_OUTSIDE))
if unexplained.any():
    problems.append(
        f"built-up growth is outside {GROWTH_MIN:+.0%}..{GROWTH_MAX:+.0%} in "
        f"{int(unexplained.sum())} hexagons that have no explanation in this script:\n"
        f"{outside_detail(unexplained).round(3).to_string()}"
    )
# The reason typed for each listed hexagon is checked, not only its presence (bias audit of
# this ticket, finding 2): a 'small base' must be under SMALL_BASE_SHARE in 2015, a 'doubled'
# one at or above it with growth over 100%.
for hex_id, reason in EXPLAINED_OUTSIDE.items():
    if hex_id not in hexagons.index or not outside.get(hex_id, False):
        continue
    base_share = sums.loc[hex_id, "share_built_2015"]
    if reason is SMALL_BASE and not base_share < SMALL_BASE_SHARE:
        problems.append(
            f"{hex_id} is listed as a small base, but {base_share:.2%} of it was built-up in 2015"
        )
    if reason is DOUBLED and not (
        base_share >= SMALL_BASE_SHARE and hexagons.loc[hex_id, "built_growth_2015_2020"] > 1
    ):
        problems.append(f"{hex_id} is listed as doubled, but its figures do not say so")
if (hexagons["lines_within_500m"] < 0).any() or (hexagons["km_to_centre"] < 0).any():
    problems.append("lines_within_500m or km_to_centre is negative")
if (hexagons["population"] < 0).any():
    problems.append("a hexagon has a negative population")
if problems:
    raise SystemExit("Hexagon checks failed:\n- " + "\n- ".join(problems))

# 9. Save: the outline is the geometry column, stored in longitude and latitude.
out = gpd.GeoDataFrame(
    hexagons.reset_index()[OUTPUT_COLUMNS],
    geometry=outline.to_numpy(),
    crs=STORAGE,
)
PROCESSED.mkdir(parents=True, exist_ok=True)
out.to_parquet(PROCESSED / "hexagons.parquet")

# 10. Report: the number that proves each merge test.
n_res = int(with_residents.sum())
print(f"Hexagons: {len(out):,} in all, {n_res:,} with residents")
print(
    f"Test 1: hexagon populations add up to {total:,.2f} (HCP: {hcp_total:,.0f}, "
    f"difference {total - hcp_total:+.4f})"
)
print(
    f"Test 2: {n_res:,} hexagons with residents, {int(missing.sum())} missing values in "
    f"{len(columns)} columns"
)
print(
    f"Test 3: every hexagon has one zone ({out['zone'].nunique()} zones), resolution "
    f"{sorted({h3.get_resolution(h) for h in out['hex_id']})}"
)
growth_known = hexagons["built_growth_2015_2020"].dropna()
print(
    f"Test 4: built-up growth from {growth_known.min():+.1%} to {growth_known.max():+.1%} "
    f"(median over all {len(growth_known)} hexagons {growth_known.median():+.1%}; over the "
    f"{n_res} with residents "
    f"{hexagons.loc[with_residents, 'built_growth_2015_2020'].median():+.1%}); outside the "
    f"range: {int(outside.sum())} hexagons, each listed below with a reason that describes the "
    f"arithmetic and is not checked on imagery"
)
print(
    "  The lower bound of this test cannot fail: the layer never decreases between epochs "
    f"({int((growth_known < 0).sum())} hexagons below 0). 'No negative growth' is a property "
    "of the product, not a finding about Tangier."
)
zone_built = sums.join(hexagons["zone"]).groupby("zone")[["built_2015", "built_2020"]].sum()
zone_growth = (zone_built["built_2020"] / zone_built["built_2015"] - 1).sort_values(ascending=False)
print(
    "  Built-up growth as one ratio per zone (sum of 2020 / sum of 2015), the reliable scale: "
    + ", ".join(f"{z} {g:+.1%}" for z, g in zone_growth.items())
    + f"; study area {sums['built_2020'].sum() / sums['built_2015'].sum() - 1:+.1%}"
)
small = with_residents & (sums["share_built_2015"] < SMALL_BASE_SHARE)
print(
    f"  Small base: {int(small.sum())} of {n_res} hexagons with residents had under "
    f"{SMALL_BASE_SHARE:.0%} of their surface built-up in 2015, so the ratio per hexagon rests "
    "on a small denominator in that many; it is reliable per zone, not per hexagon."
)
grown_from_nothing = zero_base & (sums["built_2020"] > 0)
print(
    f"  No built-up surface in 2015, so growth set to 0: {int(zero_base.sum())} hexagons "
    f"({int((zero_base & with_residents).sum())} with residents); "
    f"{int(grown_from_nothing.sum())} of them with some built-up surface in 2020:"
)
if grown_from_nothing.any():
    print(outside_detail(grown_from_nothing).round(4).to_string())
if outside.any():
    print(
        f"Built-up growth outside {GROWTH_MIN:+.0%}..{GROWTH_MAX:+.0%} "
        f"({int(hexagons.loc[outside, 'population'].sum()):,} residents in all):"
    )
    print(outside_detail(outside).round(3).to_string())
    for reason in sorted({EXPLAINED_OUTSIDE[h] for h in hexagons.index[outside]}):
        print(f"  Explanation: {reason}")
stale = sorted(set(EXPLAINED_OUTSIDE) - set(hexagons.index[outside]))
if stale:
    print(f"  Listed in EXPLAINED_OUTSIDE but inside the range now: {stale}")
share = sums.loc[with_residents, "share_built_2015"]
print(
    f"  For comparison, built-up share of the hexagon in 2015, hexagons with residents: "
    f"median {share.median():.1%}, 25th percentile {share.quantile(0.25):.1%}, "
    f"75th {share.quantile(0.75):.1%}, maximum {share.max():.1%}"
)
print(
    f"Zone rule: {hexagons_over_zones} hexagons hold cells of several zones; {moved_residents:,.0f} "
    f"residents ({moved_residents / total:.2%}) live in a cell of another zone than their hexagon's"
)
print("Residents and hexagons per zone:")
print(
    pd.DataFrame(
        {
            "hexagons": hexagons.groupby("zone").size(),
            "with_residents": hexagons[with_residents].groupby("zone").size(),
            "residents": hexagons.groupby("zone")["population"].sum().round(0),
        }
    ).to_string()
)
cut = inside_share < 0.999
print(
    f"Density: {int(cut.sum())} hexagons ({hexagons.loc[cut, 'population'].sum() / total:.1%} of "
    f"residents) are not entirely inside the study zones; they are divided by the part inside. "
    f"Median density of those with residents: "
    f"{hexagons.loc[cut & with_residents, 'density_per_km2'].median():,.0f} per km² "
    f"(it would be {density_whole_hexagon[cut & with_residents].median():,.0f} per km² "
    "divided by the whole hexagon)"
)
print("Summary of the features, hexagons with residents (one row per hexagon, NOT per resident):")
print(hexagons.loc[with_residents, ["population", *FEATURES]].describe().round(2).to_string())
# A hexagon is not a unit of people: residents behind every count (bias audit, finding 1).
timed = cells[(cells["population"] > 0) & cells["walk_min"].notna()].sort_values("walk_min")
cum = timed["population"].cumsum() / timed["population"].sum()
w_median = float(timed["walk_min"].to_numpy()[int(np.searchsorted(cum.to_numpy(), 0.5))])
w_mean = float((timed["walk_min"] * timed["population"]).sum() / timed["population"].sum())
hw = hexagons.loc[with_residents]
print(
    f"Walk to the nearest stop: per resident, median {w_median:.1f} min and mean {w_mean:.1f} "
    f"min; per hexagon, median {hw['walk_min'].median():.1f} and mean {hw['walk_min'].mean():.1f}"
)


def behind(mask: pd.Series, what: str) -> None:
    people = hw.loc[mask, "population"].sum()
    print(
        f"  {int(mask.sum())} of {len(hw)} hexagons {what}: {people:,.0f} residents "
        f"({people / total:.1%})"
    )


behind(hw["walk_min"] > 10, "have a mean walk over 10 minutes")
behind(hw["lines_within_500m"] == 0, "have no line within 500 m of their centre")
behind(hw["population"] < 1, "hold under 1 resident")
behind(hw["population"] < 100, "hold under 100 residents")
print(
    "  Figures per hexagon are not figures per resident: give residents, never a share of hexagons."
)
print(
    f"The three HCP rates are the same for every hexagon of a zone: "
    f"{hexagons[RATES].drop_duplicates().shape[0]} different combinations in {hexagons['zone'].nunique()} zones"
)
print(f"Done in {time.time() - started:.0f} s")
