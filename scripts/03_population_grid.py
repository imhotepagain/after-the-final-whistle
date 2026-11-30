"""Population per 100 m cell, scaled so each zone adds up to HCP's 2024 census figure.

Reads   data/processed/hcp_zones.parquet         from 01_hcp_tables.py: population and outline
        GHS-POP R2023A, 100 m, epoch 2020         downloaded once into data/raw/ghsl/
Writes  data/processed/population_cells.parquet  one row per 100 m cell: zone, population, centre
        data/processed/population_check.csv      per zone: raw grid total, HCP total, difference
        figures/population.png                   map of residents per km²

HCP gives one population figure per zone; GHS-POP, a satellite-based grid, tells us how that
figure is spread inside the zone. In each zone we multiply every cell by the same factor, so
the cells add up to HCP's figure while keeping GHS-POP's pattern.

The GHSL grid is in the Mollweide projection (ESRI:54009). We never resample it, since that
would smear the counts across cells. Instead we bring the zone outlines into Mollweide, give
each cell to the zone that holds its centre, and only turn the centres into longitude and
latitude at the end.

The first run downloads the tile and keeps it in data/raw/ghsl, so later runs work offline
and give the same result. Delete that folder to download it again.
"""

import time
import zipfile

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
import requests
from matplotlib.colors import LinearSegmentedColormap, ListedColormap, LogNorm
from matplotlib.patches import Patch
from rasterio.windows import Window

from common import FIGURES, PROCESSED, RAW, load_config

started = time.time()
tangier = load_config()
MOLLWEIDE = "ESRI:54009"
CELL_KM2 = 0.01  # a 100 m x 100 m cell

hcp = gpd.read_parquet(PROCESSED / "hcp_zones.parquet")
zones = hcp[["zone", "population", "area_km2", "geometry"]].to_crs(MOLLWEIDE)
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

# 2. Read the part of the grid that covers our zones, without resampling it.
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

# 3. One point per cell centre; each cell goes to the zone that holds its centre.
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
cells = cells.drop(columns="index_right")

# 4. In each zone, multiply the cells so they add up to HCP's 2024 population.
hcp_total = zones.set_index("zone")["population"]
ghs_total = cells.groupby("zone")["ghs_population"].sum().reindex(hcp_total.index).fillna(0)
if (ghs_total <= 0).any():
    raise SystemExit(f"GHS-POP has no resident at all in: {ghs_total[ghs_total <= 0].index.tolist()}")
cells["population"] = cells["ghs_population"] * cells["zone"].map(hcp_total / ghs_total)

# 5. The raw grid against HCP, per zone: a result for the report.
n_cells = cells.groupby("zone").size().reindex(hcp_total.index)
check = pd.DataFrame(
    {
        "cells": n_cells,
        "ghs_population": ghs_total.round(0),
        "hcp_population": hcp_total,
        "difference_pct": ((ghs_total - hcp_total) / hcp_total * 100).round(1),
    }
)
check.index.name = "zone"
check = check.reset_index()

# 6. Merge tests (ticket #4): stop here, with the reason, if the result is not what we expect.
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
if len(check) != len(tangier["zones"]) or check.isna().any().any():
    problems.append(f"the check table should have one full row per zone, found {len(check)}")
# The densest zones, measured on the cells: Bni Makada and Souani must lead.
density = (scaled_total / (n_cells * CELL_KM2)).sort_values(ascending=False)
if set(density.index[:2]) != {"Bni Makada", "Souani"}:
    problems.append(f"the densest zones are {density.index[:2].tolist()}, not Bni Makada and Souani")
if problems:
    raise SystemExit("Population grid checks failed:\n- " + "\n- ".join(problems))

# 7. Save. Cell centres are stored in longitude and latitude, like every other table.
out = cells[["cell_id", "zone", "population", "ghs_population", "geometry"]].to_crs(
    tangier["crs"]["storage"]
)
out = out.reset_index(drop=True)
PROCESSED.mkdir(parents=True, exist_ok=True)
FIGURES.mkdir(parents=True, exist_ok=True)
out.to_parquet(PROCESSED / "population_cells.parquet")
check.to_csv(PROCESSED / "population_check.csv", index=False)

# 8. Map: residents per km² in each cell, on the native 100 m grid.
#    Log scale, because density runs from a few houses to the old medina.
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
for _, z in zones.iterrows():
    point = z.geometry.representative_point()
    ax.annotate(
        z.zone, (point.x, point.y), ha="center", fontsize=8, color="#1f1f1f",
        bbox={"boxstyle": "round,pad=0.2", "fc": "white", "ec": "none", "alpha": 0.75},
    )
bar = fig.colorbar(shown, ax=ax, shrink=0.7, pad=0.02)
bar.set_label("Residents per km² (2024, log scale)")
bar.outline.set_visible(False)
ax.legend(
    handles=[Patch(facecolor="#f3f3f3", edgecolor="#3d3d3d", linewidth=0.5, label="No residents")],
    loc="upper left", frameon=False, fontsize=8,
)
ax.set_title(
    "Where people live: HCP 2024 population spread over the GHS-POP 100 m grid",
    fontsize=11, loc="left",
)
ax.text(
    0, -0.02,
    "Sources: HCP RGPH 2024; GHS-POP R2023A © European Commission JRC (CC BY 4.0); "
    "outlines © OpenStreetMap contributors (ODbL). Mollweide projection, native grid.",
    transform=ax.transAxes, fontsize=7, color="#5c5c5c", va="top",
)
ax.set_xlim(left, right)
ax.set_ylim(bottom, top)
ax.set_axis_off()
plt.savefig(FIGURES / "population.png", dpi=150, bbox_inches="tight")

# 9. Report.
print(check.to_string(index=False))
far = check.loc[check["difference_pct"].abs() > 30, "zone"].tolist()
print(f"Zones where the raw grid is more than 30% off HCP: {', '.join(far) or 'none'}")
print("Residents per km², from the cells:")
print(density.round(0).to_string())
print(
    f"{len(out):,} cells in {out.zone.nunique()} zones, "
    f"{(out.population > 0).sum():,} with residents; open-sea cells inside the zones: "
    f"{int(cells['open_sea'].sum())}"
)
print(f"Total population: {out.population.sum():,.1f} (HCP: {hcp_total.sum():,.0f})")
print(f"Done in {time.time() - started:.0f} s")
