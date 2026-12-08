"""Outlines of the zones we study, from OpenStreetMap.

Reads   config/tangier.yaml (bbox, zones, anchors, stadium_capacity)
        config/assumptions.yaml (only to check the stadium facts of ticket 03)
        config/sources.yaml (only to check that the stadium capacity has a source)
Writes  data/processed/zones.parquet   one row per zone: HCP name, kind, area, outline
        figures/zones.png              quick map to check the result by eye; it also shows the
                                       12 anchors (stadium, 7 pick-up points, 2 fan zones,
                                       2 ends of the rapid-bus line)

The first run downloads from OpenStreetMap and keeps the answer in data/raw/osm_cache,
so later runs work offline and give the same result.
"""

import geopandas as gpd
import matplotlib.pyplot as plt
import osmnx as ox
from shapely.geometry import Point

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

# 5. The anchors (ticket #5): the stadium, the 7 pick-up points, 2 fan zones and the 2 ends of the
#    planned rapid-bus line, all in config/tangier.yaml. Stop here, with the reason, if one is wrong.
#    (The check "each anchor within 300 m of a street" needs the walking network, which does not
#    exist yet at this point on a fresh clone: it is at the end of 02_bus_network.py.)
anchors = tangier["anchors"]
anchor_rows = [{"anchor": "stadium", "kind": "stadium", **anchors["stadium"]}]
for key, item in anchors["pickup_points"].items():
    anchor_rows.append({"anchor": key, "kind": "pickup point", **item})
for key, item in anchors["fan_zones"].items():
    anchor_rows.append({"anchor": key, "kind": "fan zone", **item})
for key, item in anchors["rapid_bus_ends"].items():
    anchor_rows.append({"anchor": key, "kind": "rapid-bus end", **item})

problems = []
kinds = [row["kind"] for row in anchor_rows]
for kind, expected in [("stadium", 1), ("pickup point", 7), ("fan zone", 2), ("rapid-bus end", 2)]:
    if kinds.count(kind) != expected:
        problems.append(f"{kinds.count(kind)} anchors of kind '{kind}', expected {expected}")
west, south, east, north = tangier["bbox"]
for row in anchor_rows:
    lon, lat = row.get("lon"), row.get("lat")
    if not isinstance(lon, int | float) or not isinstance(lat, int | float):
        problems.append(f"anchor {row['anchor']} has no lon / lat")
    elif not (west <= lon <= east and south <= lat <= north):
        problems.append(f"anchor {row['anchor']} ({lon}, {lat}) is outside the bounding box")
if problems:
    raise SystemExit("Anchor checks failed:\n- " + "\n- ".join(problems))

# Each pick-up point belongs to one origin group of assumptions.yaml (origin_split).
assumptions = load_config("assumptions")
groups = {k for k in assumptions["origin_split"]["values"][0] if k != "name"}
for row in anchor_rows:
    if row["kind"] == "pickup point" and row.get("origin_group") not in groups:
        problems.append(
            f"{row['anchor']}: origin_group {row.get('origin_group')!r} not in {sorted(groups)}"
        )

anchor_pts = gpd.GeoDataFrame(
    anchor_rows,
    geometry=[Point(row["lon"], row["lat"]) for row in anchor_rows],
    crs="EPSG:4326",
)
# Merge test 1: every anchor falls inside exactly one of the 7 zones.
in_zone = gpd.sjoin(
    anchor_pts[["anchor", "geometry"]], zones[["zone", "geometry"]], predicate="within"
)
zone_of = in_zone.groupby("anchor")["zone"].agg(list)
anchor_pts["zone"] = anchor_pts["anchor"].map(lambda a: zone_of.get(a, [None])[0])
for anchor_name in anchor_pts["anchor"]:
    found = zone_of.get(anchor_name, [])
    if len(found) != 1:
        problems.append(f"anchor {anchor_name} falls in {len(found)} zones, expected 1")

# Merge test 3: each coordinate is read from two sources and they agree.
anchor_metric = anchor_pts.to_crs(tangier["crs"]["metric"])
gaps = {}
for i, row in anchor_pts.iterrows():
    sources = row["sources"]
    if not isinstance(sources, list) or len({str(x) for x in sources}) < 2:
        problems.append(f"anchor {row['anchor']} names fewer than two different sources")
    check = tangier["anchor_second_check"].get(row["anchor"])
    if check:
        second = gpd.GeoSeries([Point(check["lon"], check["lat"])], crs="EPSG:4326")
        second = second.to_crs(tangier["crs"]["metric"]).iloc[0]
        gaps[row["anchor"]] = anchor_metric.geometry[i].distance(second)
        if gaps[row["anchor"]] > check["max_gap_m"]:
            problems.append(
                f"anchor {row['anchor']}: the two sources are {gaps[row['anchor']]:.0f} m apart, "
                f"more than {check['max_gap_m']} m"
            )
anchor_pts["gap_m"] = anchor_pts["anchor"].map(gaps)
unknown = set(tangier["anchor_second_check"]) - set(anchor_pts["anchor"])
if unknown:
    problems.append(f"anchor_second_check names anchors that do not exist: {sorted(unknown)}")

# Merge test 4: capacity, matches, drop-off capacity and exit window each have a source link
# and a date, or say "no source found" with their basis in assumptions.yaml.
sources_file = load_config("sources")
capacity = tangier["stadium_capacity"]
if not (isinstance(capacity.get("value"), int) and capacity["value"] > 0):
    problems.append("stadium_capacity.value must be a positive whole number")
if capacity.get("source") not in sources_file:
    problems.append(
        f"stadium_capacity.source {capacity.get('source')!r} is not in config/sources.yaml"
    )
elif not (
    sources_file[capacity["source"]].get("url") and sources_file[capacity["source"]].get("pulled")
):
    problems.append(
        "the stadium_capacity source has no url or no pulled date in config/sources.yaml"
    )
if not (capacity.get("url") and capacity.get("date")):
    problems.append("stadium_capacity needs a url and a date")
for entry_name in (
    "matches_in_tangier",
    "stadium_dropoff_buses_per_hour",
    "postmatch_exit_minutes",
):
    entry = assumptions.get(entry_name)
    if entry is None:
        problems.append(f"config/assumptions.yaml has no entry {entry_name}")
        continue
    basis = str(entry.get("basis", "")).lower()
    if not ("http" in basis or "no source found" in basis):
        problems.append(
            f"{entry_name}: the basis gives neither a source link nor 'no source found'"
        )
    if not (entry.get("unit") and entry.get("role") and entry.get("values")):
        problems.append(f"{entry_name}: needs values, role and unit")
if problems:
    raise SystemExit("Anchor checks failed:\n- " + "\n- ".join(problems))

# The drop-off limit must not contradict the project's own scenarios: the heaviest flow of buses
# before a match is all seats filled, the largest shuttle share and the arrival window.
heaviest_flow = (
    capacity["value"]
    * max(assumptions["fans_share_of_capacity"]["values"])
    * max(assumptions["shuttle_share"]["values"])
    / min(assumptions["arrival_window_hours"]["values"])
    / min(assumptions["bus_capacity"]["values"])
)
dropoff = max(assumptions["stadium_dropoff_buses_per_hour"]["values"])
if dropoff < heaviest_flow:
    raise SystemExit(
        f"Anchor checks failed: stadium_dropoff_buses_per_hour is {dropoff}, below the "
        f"{heaviest_flow:.1f} buses per hour the largest scenario needs before a match"
    )

print("Anchors: zone of each, and the gap to the second source where it gives a coordinate")
shown = anchor_pts.assign(gap_m=anchor_pts.gap_m.round(0))
print(shown[["anchor", "kind", "zone", "gap_m"]].to_string(index=False))
n_text_only = int(anchor_pts.gap_m.isna().sum())
print(
    f"{len(anchor_pts)} anchors, all inside a zone; {len(anchor_pts) - n_text_only} confirmed by a "
    f"second source's coordinate, {n_text_only} by a named place only"
)
print(
    f"Stadium capacity {capacity['value']:,} seats ({capacity['source']}, {capacity['date']}). "
    f"Matches in Tangier {assumptions['matches_in_tangier']['values']} "
    f"(other cases {assumptions['matches_in_tangier'].get('alternatives', 'none')}). "
    f"Drop-off {dropoff} buses per hour against {heaviest_flow:.1f} needed by the largest scenario. "
    f"Post-match exit {assumptions['postmatch_exit_minutes']['values']} min "
    f"(other cases {assumptions['postmatch_exit_minutes'].get('alternatives', 'none')})"
)

# 6. Save the table and a map: the zones, then the anchors on top.
PROCESSED.mkdir(parents=True, exist_ok=True)
FIGURES.mkdir(parents=True, exist_ok=True)
zones.to_parquet(PROCESSED / "zones.parquet")

# Left: the whole study area. Right: the centre, where 9 of the 12 anchors are too close to label
# on the left. The frame of the right-hand map is the dashed box on the left.
ZOOM = (-5.83, -5.76, 35.762, 35.797)  # lon_min, lon_max, lat_min, lat_max: only a drawing frame
styles = {
    "stadium": ("*", "red", 220),
    "pickup point": ("o", "black", 45),
    "fan zone": ("s", "tab:orange", 55),
    "rapid-bus end": ("^", "tab:blue", 55),
}
# Where each label sits in the zoomed map, in points from its marker (left, right, below, above).
label_offsets = {
    "merkala": (-6, 4, "right"),
    "corniche": (7, 5, "left"),
    "place_faro": (-6, -3, "right"),
    "option_1": (7, -9, "left"),
    "place_ligue_arabe": (-6, -9, "right"),
    "option_2": (7, -14, "left"),
    "tanger_ville_station": (7, 6, "left"),
    "tanja_balia": (7, -3, "left"),
    "stadium": (9, 6, "left"),  # the labels below are on the whole-area map
    "route_de_rabat_car_park": (-6, 6, "right"),
    "ibn_battouta_airport": (0, -14, "center"),
    "chu_mohammed_vi": (7, -12, "left"),
}
fig, (ax, ax_zoom) = plt.subplots(1, 2, figsize=(15, 7.5), gridspec_kw={"width_ratios": [1, 1]})
legend_handles = []
for axis in (ax, ax_zoom):
    zones.plot(ax=axis, column="zone", edgecolor="black", linewidth=0.6, alpha=0.6)
    for kind, (marker, colour, size) in styles.items():
        part = anchor_pts[anchor_pts.kind == kind]
        handle = axis.scatter(
            part.geometry.x,
            part.geometry.y,
            marker=marker,
            c=colour,
            s=size if axis is ax else size * 2.2,
            edgecolor="white",
            linewidth=0.6,
            label=f"{kind} ({len(part)})",
            zorder=3,
        )
        if axis is ax:
            legend_handles.append(handle)
    axis.set_axis_off()
for _, z in zones.iterrows():
    point = z.geometry.representative_point()
    ax.annotate(z.zone, (point.x, point.y), ha="center", fontsize=8)
lon0, lon1, lat0, lat1 = ZOOM
ax.plot([lon0, lon1, lon1, lon0, lon0], [lat0, lat0, lat1, lat1, lat0], "k--", linewidth=0.8)
for row in anchor_pts.itertuples():
    in_zoom = lon0 <= row.geometry.x <= lon1 and lat0 <= row.geometry.y <= lat1
    target = ax_zoom if in_zoom else ax
    dx, dy, align = label_offsets.get(row.anchor, (6, 4, "left"))
    target.annotate(
        row.name,
        (row.geometry.x, row.geometry.y),
        xytext=(dx, dy),
        textcoords="offset points",
        ha=align,
        fontsize=8 if in_zoom else 7,
        zorder=4,
    )
ax_zoom.set_xlim(lon0, lon1)
ax_zoom.set_ylim(lat0, lat1)
ax.legend(handles=legend_handles, loc="lower left", fontsize=8, title="Anchors", title_fontsize=8)
fig.suptitle(
    "Study area: zones matched to HCP names and the 12 anchors (© OpenStreetMap contributors)"
)
plt.savefig(FIGURES / "zones.png", dpi=150, bbox_inches="tight")

print(zones[["zone", "kind", "area_km2"]].to_string(index=False))
print(f"Total: {zones.area_km2.sum():.1f} km² in {len(zones)} zones")
