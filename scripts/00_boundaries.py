"""Outlines of the zones we study, from OpenStreetMap.

Reads   config/tangier.yaml (bbox, zones)
Writes  data/processed/zones.parquet   one row per zone: HCP name, kind, area, outline
        figures/zones.png              quick map to check the result by eye

The first run downloads from OpenStreetMap and keeps the answer in data/raw/osm_cache,
so later runs work offline and give the same result.
"""

import geopandas as gpd
import matplotlib.pyplot as plt
import osmnx as ox

from common import FIGURES, PROCESSED, RAW, load_config, osm_download

tangier = load_config()
ox.settings.cache_folder = RAW / "osm_cache"

# 1. Every administrative outline that touches the bounding box.
#    In Morocco, OSM level 8 = commune and level 10 = arrondissement.
def download_outlines(server):
    ox.settings.overpass_url = server
    return ox.features_from_bbox(tuple(tangier["bbox"]), tags={"boundary": "administrative"})


outlines = osm_download(download_outlines)
outlines = outlines[outlines.geometry.type.isin(["Polygon", "MultiPolygon"])]
outlines = outlines[outlines["admin_level"].isin(["8", "10"])]

# 2. Keep only our zones and give each its HCP name.
#    OSM names look like "arrondissement de Bni Makada بني مكادة", so we match on the start.
rows = []
for osm_name, hcp_name in tangier["zones"].items():
    match = outlines[outlines["name"].str.startswith(osm_name)]
    if len(match) != 1:
        raise SystemExit(f"Expected one OSM outline starting with '{osm_name}', found {len(match)}")
    rows.append(
        {
            "zone": hcp_name,
            "osm_name": osm_name,
            "kind": "arrondissement" if match["admin_level"].iloc[0] == "10" else "commune",
            "geometry": match.geometry.iloc[0],
        }
    )

zones = gpd.GeoDataFrame(rows, crs=outlines.crs)

# 3. Areas in km², measured in the metric coordinate system (degrees can't be measured).
metric = zones.to_crs(tangier["crs"]["metric"])
zones["area_km2"] = (metric.area / 1e6).round(2)

# 4. Check that no two zones overlap: a resident must belong to one zone only.
for i in range(len(metric)):
    for j in range(i + 1, len(metric)):
        overlap = metric.geometry.iloc[i].intersection(metric.geometry.iloc[j]).area / 1e6
        if overlap > 0.01:
            raise SystemExit(f"{zones.zone[i]} and {zones.zone[j]} overlap by {overlap:.2f} km²")

# 5. Save the table and a map.
PROCESSED.mkdir(parents=True, exist_ok=True)
FIGURES.mkdir(parents=True, exist_ok=True)
zones.to_parquet(PROCESSED / "zones.parquet")

ax = zones.plot(column="zone", edgecolor="black", linewidth=0.6, alpha=0.6, figsize=(9, 6))
for _, z in zones.iterrows():
    point = z.geometry.representative_point()
    ax.annotate(z.zone, (point.x, point.y), ha="center", fontsize=8)
ax.set_title("Study area: zones matched to HCP names (outlines © OpenStreetMap contributors)")
ax.set_axis_off()
plt.savefig(FIGURES / "zones.png", dpi=150, bbox_inches="tight")

print(zones[["zone", "kind", "area_km2"]].to_string(index=False))
print(f"Total: {zones.area_km2.sum():.1f} km² in {len(zones)} zones")
