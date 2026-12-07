"""Population per 100 m cell, scaled so each zone adds up to HCP's 2024 census figure.

Reads   data/processed/hcp_zones.parquet         from 01_hcp_tables.py: population and outline
        data/processed/bus_stops.parquet         from 02_bus_network.py: only for step 9
        GHS-POP R2023A, 100 m, epoch 2020         downloaded once into data/raw/ghsl/
        OpenStreetMap industrial, commercial land downloaded once into data/raw/
Writes  data/processed/population_cells.parquet  one row per 100 m cell: zone, population, centre
        data/processed/population_check.csv      per zone: raw grid total, HCP total, difference,
                                                 residents moved off industrial land, and the
                                                 check that predicts each arrondissement
        figures/population.png                   map of residents per km²

HCP gives one population figure per zone; GHS-POP, a satellite-based grid, tells us how that
figure is spread inside the zone. In each zone we multiply every cell by the same factor, so
the cells add up to HCP's figure while keeping GHS-POP's pattern.

One correction to that pattern (docs/spec.md §6.1): the grid puts residents on factory land,
so a cell whose centre is inside an OpenStreetMap industrial or commercial outline gets no
residents. Those outlines are drawn by volunteers and may contain some housing. The column
on_industrial_land shows where the rule applied and ghs_population keeps the grid's own
value, so the choice can be undone.

HCP's totals cannot tell us whether the pattern inside a zone is right: scaling each zone to
its own total always fits. The one check that can fail (spec §6.1 and §7) is to pretend we
only know the city's total: scale the arrondissements together as one unit, then compare what
the pattern gives each of them with HCP's own figure.

The GHSL grid is in the Mollweide projection (ESRI:54009). We never resample it, since that
would smear the counts across cells. Instead we bring the zone outlines into Mollweide, give
each cell to the zone that holds its centre, and only turn the centres into longitude and
latitude at the end.

The first run downloads the tile and the outlines and keeps them in data/raw, so later runs
work offline and give the same result. Delete data/raw/ghsl or
data/raw/osm_industrial_land.json to download them again.
"""

import json
import time
import zipfile

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
import requests
from matplotlib.colors import LinearSegmentedColormap, ListedColormap, LogNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from rasterio.windows import Window
from shapely.geometry import LineString
from shapely.ops import polygonize, unary_union

from common import FIGURES, PROCESSED, RAW, load_config, osm_download

started = time.time()
tangier = load_config()
MOLLWEIDE = "ESRI:54009"
METRIC = tangier["crs"]["metric"]
CELL_KM2 = 0.01  # a 100 m x 100 m cell
PASS_MARK_PCT = 15  # docs/spec.md §7: the median error of the check in step 8 must be under this
FAR_M = 500  # "far from a bus stop" in step 9: a rough straight-line distance

hcp = gpd.read_parquet(PROCESSED / "hcp_zones.parquet")
zones = hcp[["zone", "kind", "population", "geometry"]].to_crs(MOLLWEIDE)
left, bottom, right, top = zones.total_bounds

# 1. Find the GHSL tile that covers the zones and download it once.
#    GHSL cuts the world into 1000 km tiles, numbered from the top-left corner of the map.
tiles = {
    f"R{int((9_000_000 - y) // 1_000_000) + 1}_C{int((x + 18_041_000) // 1_000_000) + 1}"
    for x in (left, right)
    for y in (bottom, top)
}
if len(tiles) != 1:
    raise SystemExit(f"The zones span several GHSL tiles ({sorted(tiles)}); join them first.")
tile = tiles.pop()

name = f"GHS_POP_E2020_GLOBE_R2023A_54009_100_V1_0_{tile}"
url = (
    "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_POP_GLOBE_R2023A/"
    f"GHS_POP_E2020_GLOBE_R2023A_54009_100/V1-0/tiles/{name}.zip"
)
ghsl_dir = RAW / "ghsl"
tif = ghsl_dir / f"{name}.tif"
if tif.exists():
    print(f"Using the GHS-POP tile {tile} already in data/raw/ghsl")
else:
    print(f"Downloading GHS-POP tile {tile} (about 30 MB)...", flush=True)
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
            f"Could not download the GHS-POP tile ({type(problem).__name__}).\n"
            f"Check the internet connection and run again. Address: {url}"
        ) from None
    partial.replace(archive)
    with zipfile.ZipFile(archive) as z:
        z.extract(tif.name, ghsl_dir)
    archive.unlink()

# 2. Download the outlines of industrial and commercial land from OpenStreetMap, once.
LAND_FILE = RAW / "osm_industrial_land.json"


def download_industrial_land() -> dict:
    west, south, east, north = hcp.to_crs(tangier["crs"]["storage"]).total_bounds
    box = f"{south},{west},{north},{east}"
    query = f"""[out:json][timeout:120];
        (way["landuse"~"^(industrial|commercial)$"]({box});
         relation["landuse"~"^(industrial|commercial)$"]({box}););
        out geom;"""

    def ask(server):
        answer = requests.post(
            f"{server}/interpreter",
            data={"data": query},
            headers={"User-Agent": "population-grid-script"},
            timeout=180,
        )
        answer.raise_for_status()
        result = answer.json()
        # a server that runs out of time still answers "OK", with the reason in "remark"
        if "error" in result.get("remark", ""):
            raise RuntimeError(result["remark"])
        return result

    return osm_download(ask)


if LAND_FILE.exists():
    osm = json.loads(LAND_FILE.read_text(encoding="utf-8"))
else:
    print("Downloading industrial and commercial land from OpenStreetMap...", flush=True)
    osm = download_industrial_land()
    LAND_FILE.write_text(json.dumps(osm), encoding="utf-8")


# In OSM an outline is one closed line (a "way"), or a "relation": several lines that
# together draw the outer edge, and sometimes holes inside it.
def enclosed(lines):
    """The area enclosed by lines, each a list of {"lon", "lat"} points."""
    lines = [LineString([(p["lon"], p["lat"]) for p in line]) for line in lines if len(line) >= 2]
    return unary_union(list(polygonize(unary_union(lines))))


land_rows = []
for item in osm["elements"]:
    if item["type"] == "way":
        edge, holes = [item.get("geometry", [])], []
    else:
        parts = [m for m in item.get("members", []) if m["type"] == "way" and m.get("geometry")]
        edge = [m["geometry"] for m in parts if m.get("role") != "inner"]
        holes = [m["geometry"] for m in parts if m.get("role") == "inner"]
    area = enclosed(edge).difference(enclosed(holes))
    if not area.is_empty:
        tags = item["tags"]
        land_rows.append(
            {"landuse": tags["landuse"], "name": tags.get("name", ""), "geometry": area}
        )
land = gpd.GeoDataFrame(
    land_rows, columns=["landuse", "name", "geometry"], geometry="geometry", crs="EPSG:4326"
).to_crs(MOLLWEIDE)

# 3. Read the part of the grid that covers our zones, without resampling it.
with rasterio.open(tif) as src:
    if src.crs.to_string() != MOLLWEIDE or src.res != (100.0, 100.0):
        raise SystemExit(f"Unexpected grid: {src.crs}, {src.res} m. Expected {MOLLWEIDE}, 100 m.")
    row_top, col_left = src.index(left, top)
    row_bottom, col_right = src.index(right, bottom)
    if row_top < 0 or col_left < 0 or row_bottom >= src.height or col_right >= src.width:
        raise SystemExit(f"The zones go beyond tile {tile}: the tile was not picked right.")
    window = Window(col_left, row_top, col_right - col_left + 1, row_bottom - row_top + 1)
    grid = src.read(1, window=window)
    grid_transform = src.window_transform(window)
    nodata = src.nodata

# GHS-POP marks the open sea as "no data" (-200): 0 residents. The sea near the shore is
# already 0 in the grid. The OSM zone outlines stop at the shore, so a cell whose centre is
# in the sea is not kept at all.
open_sea = grid == nodata
grid = np.where(open_sea, 0.0, grid)

# 4. One point per cell centre; each cell goes to the zone that holds its centre.
#    The grid is north-up: a centre is the top-left corner plus (column + 0.5) cells to the
#    right and (row + 0.5) cells down.
rows, cols = np.indices(grid.shape)
xs = grid_transform.c + (cols.ravel() + 0.5) * grid_transform.a
ys = grid_transform.f + (rows.ravel() + 0.5) * grid_transform.e
centres = gpd.GeoDataFrame(
    {
        # Mollweide x_y of the centre in metres: the same cell gets the same id in every script.
        "cell_id": [f"{x:.0f}_{y:.0f}" for x, y in zip(xs, ys)],
        "ghs_population": grid.ravel(),
        "open_sea": open_sea.ravel(),
        "row": rows.ravel(),
        "col": cols.ravel(),
    },
    geometry=gpd.points_from_xy(xs, ys),
    crs=MOLLWEIDE,
)
cells = gpd.sjoin(centres, zones[["zone", "geometry"]], predicate="within", how="inner")
cells = cells.drop(columns="index_right").reset_index(drop=True)

# 5. No residents on industrial or commercial land: a cell whose centre is inside one of the
#    outlines keeps its place in the table but loses its share of the zone's population.
cells["on_industrial_land"] = cells.within(land.union_all())
kept = cells["ghs_population"].where(~cells["on_industrial_land"], 0.0)

# 6. In each zone, multiply the remaining cells so they add up to HCP's 2024 population.
hcp_total = zones.set_index("zone")["population"]
ghs_total = cells.groupby("zone")["ghs_population"].sum().reindex(hcp_total.index).fillna(0)
kept_total = kept.groupby(cells["zone"]).sum().reindex(hcp_total.index).fillna(0)
if (kept_total <= 0).any():
    empty = kept_total[kept_total <= 0].index.tolist()
    raise SystemExit(f"GHS-POP has no resident outside industrial land in: {empty}")
cells["population"] = kept * cells["zone"].map(hcp_total / kept_total)
# The same without the rule of step 5. Not saved: only to show what the rule changes.
without_rule = cells["ghs_population"] * cells["zone"].map(hcp_total / ghs_total)
moved = without_rule.where(cells["on_industrial_land"], 0.0).groupby(cells["zone"]).sum()
moved = moved.reindex(hcp_total.index)

# 7. The raw grid against HCP, per zone, and the residents the rule of step 5 moved.
n_cells = cells.groupby("zone").size().reindex(hcp_total.index)
check = pd.DataFrame(
    {
        "cells": n_cells,
        "ghs_population": ghs_total.round(0),
        "hcp_population": hcp_total,
        "difference_pct": ((ghs_total - hcp_total) / hcp_total * 100).round(1),
        "moved_off_industrial_land": moved.round(0),
    }
)
always_filled = list(check.columns)


# 8. The check that can fail. Scale the arrondissements together, as if HCP had published
#    only their joint total, and see what the pattern gives each one.
city = zones.loc[zones["kind"] == "arrondissement", "zone"].tolist()


def predict_from_city_total(weight: pd.Series) -> pd.Series:
    return weight / weight.sum() * hcp_total[city].sum()


check["predicted_population"] = np.nan
check["prediction_error_pct"] = np.nan
check["median_error_pct"] = np.nan
median_error = median_error_without_rule = None
if len(city) >= 2:
    predicted = predict_from_city_total(kept_total[city])
    error = (predicted - hcp_total[city]) / hcp_total[city] * 100
    median_error = error.abs().median()
    check.loc[city, "predicted_population"] = predicted.round(0)
    check.loc[city, "prediction_error_pct"] = error.round(1)
    check.loc[city, "median_error_pct"] = round(median_error, 1)
    error_without_rule = predict_from_city_total(ghs_total[city]) / hcp_total[city] * 100 - 100
    median_error_without_rule = error_without_rule.abs().median()
check.index.name = "zone"
check = check.reset_index()

# 9. How much the rule of step 5 matters for the project's question: residents more than
#    500 m in a straight line from a bus stop, with and without it. A rough figure only;
#    walking times come in 04_walk_access.py.
stops = gpd.read_parquet(PROCESSED / "bus_stops.parquet").to_crs(METRIC)
far = cells.geometry.to_crs(METRIC).distance(stops.union_all()) > FAR_M
far_residents = pd.DataFrame(
    {
        "without_rule": without_rule.where(far, 0.0).groupby(cells["zone"]).sum(),
        "with_rule": cells["population"].where(far, 0.0).groupby(cells["zone"]).sum(),
    }
).reindex(hcp_total.index)

# 10. Merge tests (ticket #4): stop here, with the reason, if the result is not what we expect.
problems = []
scaled_total = cells.groupby("zone")["population"].sum().reindex(hcp_total.index)
gap = (scaled_total - hcp_total).abs()
if (gap > 1).any():
    problems.append(f"cells don't add up to HCP's population in {gap[gap > 1].index.tolist()}")
if abs(cells["population"].sum() - hcp_total.sum()) > 1:
    problems.append(
        f"total is {cells['population'].sum():,.1f}, HCP's is {hcp_total.sum():,.0f}"
    )
if cells["population"].isna().any() or (cells["population"] < 0).any():
    problems.append("some cells have a missing or negative population")
if cells["cell_id"].duplicated().any():
    problems.append(f"{cells['cell_id'].duplicated().sum()} cells belong to more than one zone")
if cells["zone"].isna().any():
    problems.append("some cells have no zone")
if (cells.loc[cells["open_sea"], "population"] != 0).any():
    problems.append("some sea cells have residents")
if (cells.loc[cells["on_industrial_land"], "population"] != 0).any():
    problems.append("some cells on industrial or commercial land have residents")
if len(check) != len(tangier["zones"]) or check[always_filled].isna().any().any():
    problems.append(f"the check table should have one full row per zone, found {len(check)}")
if len(city) >= 2 and check.loc[check["zone"].isin(city)].isna().any().any():
    problems.append("the check of step 8 is missing for some arrondissements")
if far_residents.isna().any().any():
    problems.append("the residents far from a bus stop could not be counted in every zone")
if problems:
    raise SystemExit("Population grid checks failed:\n- " + "\n- ".join(problems))

# 11. Save. Cell centres are stored in longitude and latitude, like every other table.
out = cells[
    ["cell_id", "zone", "population", "ghs_population", "on_industrial_land", "geometry"]
].to_crs(tangier["crs"]["storage"])
PROCESSED.mkdir(parents=True, exist_ok=True)
FIGURES.mkdir(parents=True, exist_ok=True)
out.to_parquet(PROCESSED / "population_cells.parquet")
check.to_csv(PROCESSED / "population_check.csv", index=False)

# 12. Map: residents per km² in each cell, on the native 100 m grid.
#     Log scale, because density runs from a few houses to the old medina.
per_km2 = np.full(grid.shape, np.nan)
per_km2[cells["row"], cells["col"]] = cells["population"] / CELL_KM2
in_zone_empty = np.where(per_km2 == 0, 1.0, np.nan)
per_km2[per_km2 == 0] = np.nan

blues = LinearSegmentedColormap.from_list(
    "blues", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
)
extent = (
    grid_transform.c,
    grid_transform.c + grid_transform.a * grid.shape[1],
    grid_transform.f + grid_transform.e * grid.shape[0],
    grid_transform.f,
)
fig, ax = plt.subplots(figsize=(10, 8))
ax.imshow(in_zone_empty, extent=extent, cmap=ListedColormap(["#f3f3f3"]), interpolation="nearest")
shown = ax.imshow(
    per_km2,
    extent=extent,
    cmap=blues,
    norm=LogNorm(vmin=100, vmax=np.nanmax(per_km2)),
    interpolation="nearest",
)
zones.boundary.plot(ax=ax, color="#3d3d3d", linewidth=0.7)
# Industrial land inside the zones, as a dashed line: it still reads in grey print.
land_shown = gpd.clip(land, zones.union_all())
if len(land_shown):
    land_shown.boundary.plot(ax=ax, color="#b3541e", linewidth=0.7, linestyle="--")
for _, z in zones.iterrows():
    point = z.geometry.representative_point()
    ax.annotate(
        z.zone, (point.x, point.y), ha="center", fontsize=8, color="#1f1f1f",
        bbox={"boxstyle": "round,pad=0.2", "fc": "white", "ec": "none", "alpha": 0.75},
    )
bar = fig.colorbar(shown, ax=ax, shrink=0.7, pad=0.02)
bar.set_label("Residents per km², log scale\nHCP 2024 totals, spread by the GHS-POP 2020 pattern")
bar.outline.set_visible(False)
ax.legend(
    handles=[
        Patch(facecolor="#f3f3f3", edgecolor="#3d3d3d", linewidth=0.5, label="No residents"),
        Line2D(
            [], [], color="#b3541e", linewidth=0.9, linestyle="--",
            label="Industrial or commercial land:\nno residents, by our rule",
        ),
    ],
    loc="upper left", frameon=False, fontsize=8,
)
ax.set_title(
    "Where people live: HCP 2024 totals, spread by the GHS-POP 2020 pattern",
    fontsize=11, loc="left",
)
ax.text(
    0, -0.02,
    "Sources: HCP RGPH 2024; GHS-POP R2023A © European Commission JRC (CC BY 4.0); zone and "
    "industrial-land outlines © OpenStreetMap contributors (ODbL). Mollweide projection, native grid.",
    transform=ax.transAxes, fontsize=7, color="#5c5c5c", va="top",
)
ax.set_xlim(left, right)
ax.set_ylim(bottom, top)
ax.set_axis_off()
plt.savefig(FIGURES / "population.png", dpi=150, bbox_inches="tight")

# 13. Report.
total = hcp_total.sum()
print(check.to_string(index=False, na_rep=""))
print(
    f"Residents moved off industrial or commercial land: {moved.sum():,.0f} "
    f"({moved.sum() / total * 100:.1f}% of all), from {int(cells['on_industrial_land'].sum()):,} "
    f"cells inside {len(land_shown)} outlines"
)
if median_error is None:
    print("Check of the pattern: not possible here, it needs at least two arrondissements.")
else:
    verdict = "met" if median_error < PASS_MARK_PCT else "MISSED"
    print(
        f"Check of the pattern, predicting each arrondissement from their joint total: median "
        f"error {median_error:.1f}% (without the industrial-land rule: "
        f"{median_error_without_rule:.1f}%). Pass mark: under {PASS_MARK_PCT}%. {verdict}."
    )
    if verdict == "MISSED":
        print(
            "  The 100 m pattern is therefore not validated: say 'HCP 2024 totals, spread by "
            "the GHS-POP 2020 pattern', never 'HCP population at 100 m'."
        )
print(f"Residents more than {FAR_M} m in a straight line from a bus stop (rough figure):")
print(far_residents.round(0).to_string())
for label, column in (("without the rule", "without_rule"), ("with the rule", "with_rule")):
    count = far_residents[column].sum()
    print(f"  {label}: {count:,.0f} ({count / total * 100:.1f}% of all residents)")
print(
    f"{len(out):,} cells in {out.zone.nunique()} zones, "
    f"{(out.population > 0).sum():,} with residents; open-sea cells inside the zones: "
    f"{int(cells['open_sea'].sum())}"
)
print(f"Total population: {out.population.sum():,.1f} (HCP: {total:,.0f})")
print(f"Done in {time.time() - started:.0f} s")
