"""Walking time from every 100 m cell to the nearest bus stop, and who lives far from one.

Reads   data/processed/population_cells.parquet  from 03_population_grid.py: residents per cell
        data/processed/bus_stops_2030.parquet    from 03b_bus_network_2030.py: today's stops plus
                                                 the stops of line 19 and of the rapid bus
        data/processed/walk_network.graphml      from 02_bus_network.py: streets and footpaths
        data/processed/hcp_zones.parquet         from 01_hcp_tables.py: HCP's population
        config/assumptions.yaml                  walking speed and the two walking settings
Writes  data/processed/population_cells.parquet  the same file, with walk_min and walk_min_urban
        data/processed/access_by_zone.csv        per zone and stop definition: residents and
                                                 share beyond 5, 10 and 15 minutes
        data/processed/access_sensitivity.csv    the headline without Gueznaia, under an even
                                                 population pattern, by straight line, on OSM
                                                 stops alone (audit findings 24, 26, 27)
        figures/walk_access.png                 map of the walking times and the shares

Two definitions of a bus stop, because the choice moves the headline (ticket 06):
  all     every stop on at least one line             -> walk_min
  urban   the same, without the stops whose lines all start with LI or I (industrial and
          regional lines)                              -> walk_min_urban
A stop on no line is left out of both. "Formal bus access" only: taxis are not in this data.

How the time is measured. Each cell centre and each stop is attached to its nearest point on
the walking network (a point on a street, not only a junction). A cell's walking distance is
the straight bit from its centre to that point, plus the shortest way along the network to
the point where the nearest stop is attached, plus the straight bit from there to the stop.
One shortest-path search that starts from all the stops at once gives this for every cell.
Minutes = metres at the walking speed of config/assumptions.yaml.

A cell centre further than walk_snap_max_m from any street cannot reach the network. If it has
residents, it is timed on the straight line to the nearest stop x walk_detour_factor, and its
residents are counted apart (residents_unreachable); they stay in the "beyond" columns like
everybody else. Without residents it gets no time.

The stop table read here holds every source: today's stops, the drawn line 19 and the planned
rapid bus (the main case, where the rapid bus is built). The headline is also printed on
today's OpenStreetMap stops alone, so a reader sees what the added lines change.
"""

import time

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import osmnx as ox
import pandas as pd
import shapely
from matplotlib.colors import BoundaryNorm, ListedColormap
from pyproj import Transformer
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from common import FIGURES, PROCESSED, load_config

started = time.time()
tangier = load_config()
assumptions = load_config("assumptions")
METRIC = tangier["crs"]["metric"]
MOLLWEIDE = "ESRI:54009"  # the grid of population_cells.parquet; cell_id is the centre in it
CELL_M = tangier["units"]["cell_m"]

# Ticket 06, step 4: "residents beyond 5, 10 and 15 minutes". These are the thresholds the
# ticket names, not walk_threshold_minutes (that one is for tickets 10 and 12).
THRESHOLDS_MIN = (5, 10, 15)
# Ticket 06, step 1: a stop whose lines all start with one of these is industrial or regional.
INDUSTRIAL_OR_REGIONAL_PREFIXES = ("LI", "I")
# Merge tests of ticket 06.
MAX_MIN_IN_CELL_WITH_STOP = 2  # a cell that contains a stop has under 2 minutes
MAX_UNREACHABLE_SHARE = 0.01  # cells that cannot reach the network hold under 1% of residents
MAX_RUN_SECONDS = 600  # the whole script runs in under 10 minutes
TOLERANCE = 0.5  # residents; sums of floats

speed_kmh = assumptions["walking_speed_kmh"]["values"][0]
detour_factor = assumptions["walk_detour_factor"]["values"][0]
snap_max_m = assumptions["walk_snap_max_m"]["values"][0]
m_per_min = speed_kmh * 1000 / 60

# 1. Read the tables and write the two stop definitions before computing anything.
cells = gpd.read_parquet(PROCESSED / "population_cells.parquet")
cells = cells.drop(columns=["walk_min", "walk_min_urban"], errors="ignore")  # a re-run starts clean
stops = gpd.read_parquet(PROCESSED / "bus_stops_2030.parquet")
hcp = gpd.read_parquet(PROCESSED / "hcp_zones.parquet")
hcp_population = hcp.set_index("zone")["population"]
zone_names = list(hcp_population.index)

line_lists = stops["lines"].fillna("").map(lambda s: [x.strip() for x in s.split(",") if x.strip()])
has_line = line_lists.map(len) > 0
only_industrial_or_regional = line_lists.map(
    lambda refs: len(refs) > 0 and all(r.startswith(INDUSTRIAL_OR_REGIONAL_PREFIXES) for r in refs)
)
stops["in_all"] = has_line.to_numpy()
stops["in_urban"] = (has_line & ~only_industrial_or_regional).to_numpy()
DEFINITIONS = {"all": "walk_min", "urban": "walk_min_urban"}
print(
    f"{len(cells):,} cells ({(cells.population > 0).sum():,} with residents), "
    f"{cells.population.sum():,.0f} residents in {cells.zone.nunique()} zones"
)
print(f"{len(stops):,} stops in the table: {stops.source.value_counts().to_dict()}")
print(f"  stops on no line, left out of both definitions: {(~has_line).sum()}")
print(
    f"  stops on industrial or regional lines only (LI.., I..): {only_industrial_or_regional.sum()}"
)
print(
    f"  stops in definition 'all': {stops.in_all.sum()}; in definition 'urban': {stops.in_urban.sum()}"
)

# 2. Attach each cell and each stop to its nearest point on the walking network.
walk = ox.load_graphml(PROCESSED / "walk_network.graphml")
edges = ox.graph_to_gdfs(walk, nodes=False).reset_index().to_crs(METRIC)
nodes = pd.Index(list(walk.nodes))
n_nodes = len(nodes)
# Every street is stored once per direction; walking does not care, so keep one copy.
edges["u_i"] = nodes.get_indexer(edges["u"])
edges["v_i"] = nodes.get_indexer(edges["v"])
edges["street"] = list(
    zip(
        np.minimum(edges.u_i, edges.v_i),
        np.maximum(edges.u_i, edges.v_i),
        edges["length"].round(1),
        strict=True,
    )
)
edges = edges[(edges.u_i != edges.v_i)].drop_duplicates("street").reset_index(drop=True)
street_codes = pd.factorize(edges["street"])[0]
edge_geoms = edges.geometry.values
edge_len = edges["length"].to_numpy()
tree = shapely.STRtree(edge_geoms)


def attach(points: gpd.GeoSeries) -> pd.DataFrame:
    """Nearest point of the network, per point: street, metres from the street's start (u),
    and metres from the point to the street."""
    geoms = points.to_crs(METRIC).values
    pair, offset = tree.query_nearest(geoms, return_distance=True, all_matches=False)
    street = pair[1]
    along = shapely.line_locate_point(edge_geoms[street], geoms)
    along = along * edge_len[street] / shapely.length(edge_geoms[street])  # graph's own length
    return pd.DataFrame(
        {
            "edge": street,
            "along": along,
            "offset": offset,
            "x": shapely.get_x(geoms),
            "y": shapely.get_y(geoms),
        }
    )


cell_at = attach(cells.geometry)
stop_at = attach(stops.geometry)
print(
    f"Attached to the network: cell centres are {np.median(cell_at.offset):.0f} m (median) and "
    f"{cell_at.offset.max():,.0f} m (largest) from a street; stops {np.median(stop_at.offset):.0f}"
    f" m and {stop_at.offset.max():,.0f} m"
)

# One graph, both ways: junction i <-> junction j with the street's length (the shortest of
# several streets between the same two junctions). Row n_nodes is the "all stops" source.
a = np.concatenate([edges.u_i.to_numpy(), edges.v_i.to_numpy()])
b = np.concatenate([edges.v_i.to_numpy(), edges.u_i.to_numpy()])
w = np.concatenate([edge_len, edge_len])
street_links = pd.DataFrame({"a": a, "b": b, "w": w}).groupby(["a", "b"], as_index=False).w.min()
end_u = edges.u_i.to_numpy()
end_v = edges.v_i.to_numpy()


def walking_metres(stop_mask: np.ndarray) -> np.ndarray:
    """Walking metres from each cell to the nearest of the stops in stop_mask (inf if none)."""
    s = stop_at[stop_mask]
    # The source joins each stop to the two ends of its street: offset + metres along.
    src = (
        pd.DataFrame(
            {
                "a": n_nodes,
                "b": np.concatenate([end_u[s.edge], end_v[s.edge]]),
                "w": np.concatenate([s.offset + s.along, s.offset + (edge_len[s.edge] - s.along)]),
            }
        )
        .groupby(["a", "b"], as_index=False)
        .w.min()
    )
    links = pd.concat([street_links, src], ignore_index=True)
    graph = csr_matrix((links.w, (links.a, links.b)), shape=(n_nodes + 1, n_nodes + 1))
    from_stops = dijkstra(graph, directed=True, indices=n_nodes)

    c = cell_at
    via_u = c.along.to_numpy() + from_stops[end_u[c.edge]]
    via_v = (edge_len[c.edge] - c.along.to_numpy()) + from_stops[end_v[c.edge]]
    metres = c.offset.to_numpy() + np.minimum(via_u, via_v)

    # A cell and a stop on the same street: they can walk straight along it.
    pairs = (
        c[["edge", "along", "offset"]]
        .reset_index()
        .merge(s[["edge", "along", "offset"]], on="edge", suffixes=("_c", "_s"))
    )
    if len(pairs):
        same = (pairs.offset_c + pairs.offset_s + (pairs.along_c - pairs.along_s).abs()).to_numpy()
        shortest = pd.Series(same).groupby(pairs["index"].to_numpy()).min()
        metres[shortest.index.to_numpy()] = np.minimum(
            metres[shortest.index.to_numpy()], shortest.to_numpy()
        )
    return metres


def straight_metres(stop_mask: np.ndarray) -> np.ndarray:
    """Straight-line metres from each cell centre to the nearest of the stops in stop_mask."""
    s = stop_at[stop_mask]
    return cKDTree(s[["x", "y"]].to_numpy()).query(cell_at[["x", "y"]].to_numpy())[0]


# 3. Shortest walking distance to the nearest stop, once per stop definition.
cannot_reach = cell_at.offset.to_numpy() > snap_max_m
has_residents = (cells.population > 0).to_numpy()

# A stop and the cell that contains it. The cell_id is the centre in Mollweide metres, so a stop
# is in the cell whose centre is within half a cell of it, both ways.
to_mollweide = Transformer.from_crs(stops.crs, MOLLWEIDE, always_xy=True)
mx, my = to_mollweide.transform(stops.geometry.x.to_numpy(), stops.geometry.y.to_numpy())
half = CELL_M // 2
stop_cell_id = (
    (np.floor(mx / CELL_M) * CELL_M + half).astype(np.int64).astype(str)
    + "_"
    + (np.floor(my / CELL_M) * CELL_M + half).astype(np.int64).astype(str)
)
cell_row = pd.Series(np.arange(len(cells)), index=cells.cell_id.to_numpy())


def in_cell_metres(stop_mask: np.ndarray) -> np.ndarray:
    """Straight-line metres from a cell centre to the nearest stop inside the same cell, x the
    detour factor (inf for a cell that contains no such stop).

    The grid places residents only to within its 100 m cells, so a resident of a cell that
    contains a stop is at that stop to the precision of the data. The network alone can say
    otherwise: a stop on a main road is reached from a street 30 m away only through the next
    junction, 800 m on. We take the shorter of the two, so no cell with a stop is made to look
    far from it. This only ever shortens a time, so it cannot enlarge a desert.
    """
    inside = pd.DataFrame(
        {
            "row": cell_row.reindex(stop_cell_id[stop_mask]).to_numpy(),
            "i": np.flatnonzero(stop_mask),
        }
    ).dropna(subset=["row"])
    row = inside.row.to_numpy().astype(int)
    stop_xy = stop_at[["x", "y"]].to_numpy()[inside.i.to_numpy()]
    straight = np.hypot(*(stop_xy - cell_at[["x", "y"]].to_numpy()[row]).T) * detour_factor
    shortest = pd.Series(straight).groupby(row).min()
    out = np.full(len(cells), np.inf)
    out[shortest.index.to_numpy()] = shortest.to_numpy()
    return out


cell_stop_check = {}  # per definition: straight-line and network metres, for the tests below
minutes = {}
network_only_minutes = {}  # per definition: the minutes without the in-cell rule, for the report


def cell_minutes(stop_mask: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Walking minutes per cell for these stops (NaN: cannot reach the network, no residents),
    the same without the in-cell rule, then the straight-line and the network metres used by
    the checks in the merge tests."""
    network = walking_metres(stop_mask)
    straight = straight_metres(stop_mask)
    on_network = np.where(cannot_reach, straight * detour_factor, network)
    metres = np.minimum(on_network, in_cell_metres(stop_mask))
    out, network_only = metres / m_per_min, on_network / m_per_min
    out[cannot_reach & ~has_residents] = np.nan
    network_only[cannot_reach & ~has_residents] = np.nan
    return out, network_only, straight, network


for definition, column in DEFINITIONS.items():
    mask = stops[f"in_{definition}"].to_numpy()
    minutes[definition], network_only_minutes[definition], straight, network = cell_minutes(mask)
    cells[column] = minutes[definition]
    reach = ~cannot_reach
    cell_stop_check[definition] = (straight, network)
    print(
        f"Definition '{definition}': {mask.sum()} stops; median network distance / straight-line "
        f"distance over cells with residents that reach the network: "
        f"{np.median(network[reach & has_residents] / np.maximum(straight[reach & has_residents], 1)):.2f}"
        f" (the fallback uses {detour_factor})"
    )

# 4. Add up residents beyond each threshold, per zone and in total, for both definitions.
cells["unreachable"] = cannot_reach & has_residents


def access_table(frame: pd.DataFrame, stop_frame: pd.DataFrame) -> pd.DataFrame:
    """One row per zone and per stop definition, plus 'total'. `frame` holds the cells."""
    rows = []
    for definition, column in DEFINITIONS.items():
        in_definition = stop_frame[f"in_{definition}"]
        per_zone = {
            z: {
                "f_cells": frame[frame.zone == z],
                "stops": int((in_definition & (stop_frame.zone == z)).sum()),
            }
            for z in zone_names
        }
        per_zone["total"] = {"f_cells": frame, "stops": int(in_definition.sum())}
        for zone, parts in per_zone.items():
            f = parts["f_cells"]
            total = f.population.sum()
            row = {
                "zone": zone,
                "stop_definition": definition,
                "stops": parts["stops"],
                "residents": total,
            }
            for t in THRESHOLDS_MIN:
                row[f"residents_beyond_{t}_min"] = f.population[f[column] > t].sum()
            for t in THRESHOLDS_MIN:
                row[f"pct_beyond_{t}_min"] = 100 * row[f"residents_beyond_{t}_min"] / total
            row["residents_unreachable"] = f.population[f.unreachable].sum()
            rows.append(row)
    return pd.DataFrame(rows)


access = access_table(cells, stops)

# 5. Merge tests (ticket #8): stop here, with the reason, if the result is not what we expect.
problems = []
print("\nMerge tests")

# 5a. Every cell with residents has a walking time; the cells that cannot reach the network
#     hold under 1% of residents and are counted separately.
missing = int(cells.loc[has_residents, list(DEFINITIONS.values())].isna().any(axis=1).sum())
unreachable_residents = cells.population[cells.unreachable].sum()
unreachable_share = unreachable_residents / cells.population.sum()
print(
    f"- cells with residents and no walking time: {missing}; cells that cannot reach the network: "
    f"{int(cells.unreachable.sum())} with {unreachable_residents:,.0f} residents "
    f"({100 * unreachable_share:.2f}%, limit {100 * MAX_UNREACHABLE_SHARE:.0f}%)"
)
if missing:
    problems.append(f"{missing} cells with residents have no walking time")
if unreachable_share >= MAX_UNREACHABLE_SHARE:
    problems.append(
        f"cells that cannot reach the network hold {100 * unreachable_share:.2f}% of residents, "
        f"limit {100 * MAX_UNREACHABLE_SHARE:.0f}%"
    )

# 5b. A cell that contains a stop has under 2 minutes (the stop's cell is found in step 3).
for definition, column in DEFINITIONS.items():
    ids = set(stop_cell_id[stops[f"in_{definition}"].to_numpy()])
    inside = cells[cells.cell_id.isin(ids)]
    longest = inside[column].max()
    print(
        f"- definition '{definition}': {len(inside)} cells contain a stop; the longest walk in "
        f"such a cell is {longest:.2f} min (limit {MAX_MIN_IN_CELL_WITH_STOP})"
    )
    # What the in-cell rule of step 3 did, so the reader can judge it.
    before = pd.Series(network_only_minutes[definition], index=cells.index)[inside.index]
    changed = inside.index[before > inside[column] + 1e-9]
    long_before = before >= MAX_MIN_IN_CELL_WITH_STOP
    print(
        f"  on the network alone {int(long_before.sum())} of them take {MAX_MIN_IN_CELL_WITH_STOP} "
        f"min or more (longest {before.max():.1f} min); the in-cell rule shortens {len(changed)} "
        f"cells with {cells.population[changed].sum():,.0f} residents, of whom "
        f"{cells.population[changed][before[changed] > 10].sum():,.0f} were beyond 10 min"
    )
    if not longest < MAX_MIN_IN_CELL_WITH_STOP:
        worst = inside.loc[inside[column].idxmax(), "cell_id"]
        problems.append(
            f"a cell that contains a stop takes {longest:.2f} min to reach a stop "
            f"(definition '{definition}', cell {worst}); limit {MAX_MIN_IN_CELL_WITH_STOP}"
        )

# 5c. Within 10 minutes plus beyond 10 minutes equals HCP's population, in every zone.
wait = access[access.zone != "total"].copy()
wait["hcp"] = wait.zone.map(hcp_population)
wait["within_10"] = wait.residents - wait.residents_beyond_10_min
off = (wait.within_10 + wait.residents_beyond_10_min - wait.hcp).abs()
print(
    f"- within 10 min + beyond 10 min = HCP population in all {len(wait)} zone-definition rows; "
    f"largest difference {off.max():.6f} residents; total {wait.hcp.sum() / 2:,.0f}"
)
if (off > TOLERANCE).any():
    bad = wait.loc[off > TOLERANCE, ["zone", "stop_definition"]].to_dict("records")
    problems.append(f"within 10 min + beyond 10 min differs from HCP's population in {bad}")

# 5d. Residents beyond 5 min >= beyond 10 min >= beyond 15 min, in every row.
ordered = (access.residents_beyond_5_min >= access.residents_beyond_10_min) & (
    access.residents_beyond_10_min >= access.residents_beyond_15_min
)
print(f"- beyond 5 >= beyond 10 >= beyond 15 in all {len(access)} rows: {bool(ordered.all())}")
if not ordered.all():
    problems.append(f"beyond 5 >= beyond 10 >= beyond 15 fails in {access[~ordered].zone.tolist()}")

# 5e. walk_min_urban >= walk_min in every cell.
both = cells[["walk_min", "walk_min_urban"]].dropna()
worse = both.walk_min_urban < both.walk_min - 1e-9
print(
    f"- walk_min_urban >= walk_min in every cell: {not worse.any()} ({len(both):,} cells compared; "
    f"{int((both.walk_min_urban > both.walk_min + 1e-9).sum()):,} are longer without the "
    "industrial and regional stops)"
)
if worse.any():
    problems.append(f"walk_min_urban is shorter than walk_min in {int(worse.sum())} cells")

# 5f. The number of stops in each definition.
print(
    "- stops: "
    + ", ".join(f"{d} {int(stops[f'in_{d}'].sum())}" for d in DEFINITIONS)
    + f" (of {len(stops)}; {int((~has_line).sum())} on no line)"
)

# 5g. Walking speed comes from config/assumptions.yaml.
print(
    f"- walking speed {speed_kmh} km/h = {m_per_min:.1f} m per minute, from config/assumptions.yaml"
)

# 5h. A network distance cannot be shorter than the straight line to the nearest stop: if it
#     is, the attaching or the shortest-path search is wrong.
for definition, (straight, network) in cell_stop_check.items():
    ok = ~cannot_reach
    shorter = int((network[ok] < straight[ok] - 1).sum())
    print(
        f"- definition '{definition}': cells whose walk is shorter than the straight line: {shorter}"
    )
    if shorter:
        problems.append(
            f"{shorter} cells have a walk shorter than the straight line ({definition})"
        )

# 5i. run time: checked after the figure below.

if problems:
    raise SystemExit("Walking access checks failed:\n- " + "\n- ".join(problems))

# 6. Save the tables.
cells = cells.drop(columns="unreachable")
cells.to_parquet(PROCESSED / "population_cells.parquet")
access.to_csv(PROCESSED / "access_by_zone.csv", index=False, encoding="utf-8")


# 7. The headline: how many residents live more than 10 minutes' walk from a stop.
def headline(table: pd.DataFrame, label: str) -> None:
    print(f"\nHeadline, {label}")
    for definition in DEFINITIONS:
        t = table[table.stop_definition == definition]
        total = t[t.zone == "total"].iloc[0]
        zones_only = t[t.zone != "total"]
        # the first two zones of each ranking, with the gap: the bias audit of this ticket found
        # that which zone comes first changes with the method, so no single zone is named
        by_n = zones_only.sort_values("residents_beyond_10_min", ascending=False).head(2)
        by_pct = zones_only.sort_values("pct_beyond_10_min", ascending=False).head(2)
        n1, n2 = by_n.iloc[0], by_n.iloc[1]
        p1, p2 = by_pct.iloc[0], by_pct.iloc[1]
        print(
            f"  stops '{definition}' ({int(total.stops)} stops): "
            f"{total.residents_beyond_10_min:,.0f} residents ({total.pct_beyond_10_min:.1f}%) "
            f"live more than 10 minutes' walk from a stop; "
            f"beyond 5 min {total.residents_beyond_5_min:,.0f} ({total.pct_beyond_5_min:.1f}%), "
            f"beyond 15 min {total.residents_beyond_15_min:,.0f} ({total.pct_beyond_15_min:.1f}%)"
        )
        print(
            f"    residents beyond 10 min, the two largest zones: {n1.zone} "
            f"{n1.residents_beyond_10_min:,.0f} and {n2.zone} {n2.residents_beyond_10_min:,.0f} "
            f"(gap {n1.residents_beyond_10_min - n2.residents_beyond_10_min:,.0f}); "
            f"share of the zone's residents, the two highest: {p1.zone} "
            f"{p1.pct_beyond_10_min:.1f}% and {p2.zone} {p2.pct_beyond_10_min:.1f}% "
            f"(gap {p1.pct_beyond_10_min - p2.pct_beyond_10_min:.1f} points). The order changes "
            "with the method (see the sensitivity table below)."
        )


headline(access, "all sources of the 2030 stop table (line 19 and the rapid bus included)")

# Cross-check, printed only: the fallback of the ticket's Notes for every cell, that is the
# straight line x walk_detour_factor instead of the network.
print("\nCross-check, straight line x walk_detour_factor instead of the network (all sources)")
for definition in DEFINITIONS:
    line_min = straight_metres(stops[f"in_{definition}"].to_numpy()) * detour_factor / m_per_min
    beyond = cells.population[line_min > 10].sum()
    print(
        f"  stops '{definition}': {beyond:,.0f} residents "
        f"({100 * beyond / cells.population.sum():.1f}%) beyond 10 min"
    )

# The same on today's OpenStreetMap stops alone: what the added lines change. Printed only.
osm_only = stops[stops.source == "osm"]
if len(osm_only) < len(stops):
    today = cells[["zone", "population"]].copy()
    today["unreachable"] = cannot_reach & has_residents
    for definition, column in DEFINITIONS.items():
        mask = (stops.source == "osm").to_numpy() & stops[f"in_{definition}"].to_numpy()
        today[column] = cell_minutes(mask)[0]
    osm_access = access_table(today, osm_only)
    headline(osm_access, "today's OpenStreetMap stops alone (source osm)")
else:
    osm_access = access

print("\nBy zone, residents beyond 10 minutes (all sources):")
show = access[access.zone != "total"].pivot(
    index="zone", columns="stop_definition", values=["residents_beyond_10_min", "pct_beyond_10_min"]
)
print(show.round(1).to_string())

# 7b. Sensitivity figures the team leader asked for after the audit (docs/audit.md, findings 24,
#     26 and 27). Printed and saved to access_sensitivity.csv; they change neither
#     population_cells.parquet nor access_by_zone.csv.
#     (a) the headline without Gueznaia: the other six zones, as shares of their own residents;
#     (b) the same walk times under a second population pattern, population_even: each zone's
#         HCP total spread evenly over its cells that have grid residents (ghs_population > 0)
#         and are not on industrial land. A high case, deliberately pessimistic, not a
#         mathematical maximum;
#     (c) residents beyond 10 min by straight line x a detour ratio measured on the network (the
#         resident-weighted median of network / straight-line distance outside Gueznaia), next
#         to the walking-network figure, per zone, with each zone's own measured ratio;
#     (d) the headline on today's OpenStreetMap stops alone (source osm).
EXCLUDED_ZONE = "Gueznaia"  # the zone the audit asks to leave out (finding 24)
if EXCLUDED_ZONE not in zone_names:
    raise SystemExit(f"Sensitivity: zone {EXCLUDED_ZONE} is not in hcp_zones.parquet")
sensitivity = []


def add_row(case, definition, threshold, beyond, base, note=""):
    sensitivity.append(
        {
            "case": case,
            "stop_definition": definition,
            "threshold_min": threshold,
            "residents_beyond": beyond,
            "pct_beyond": 100 * beyond / base,
            "note": note,
        }
    )


def weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    order = np.argsort(values)
    cum = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(cum, cum[-1] / 2)])


# population_even: built from columns already saved by 03_population_grid.py.
even_cells = (cells.ghs_population > 0) & ~cells.on_industrial_land
even_count = even_cells.groupby(cells.zone).transform("sum")
population_even = np.where(even_cells, cells.zone.map(hcp_population) / even_count, 0.0)
if abs(population_even.sum() - hcp_population.sum()) > TOLERANCE:
    raise SystemExit(
        f"population_even holds {population_even.sum():,.0f} residents, HCP {hcp_population.sum():,.0f}"
    )
outside = (cells.zone != EXCLUDED_ZONE).to_numpy()
for definition, column in DEFINITIONS.items():
    walk_min = cells[column].to_numpy()
    if np.isnan(walk_min[population_even > 0]).any():
        raise SystemExit(
            f"population_even puts residents in a cell with no walking time ({definition})"
        )
    for t in THRESHOLDS_MIN:
        beyond = walk_min > t
        row = access[(access.zone == "total") & (access.stop_definition == definition)].iloc[0]
        add_row(
            "headline",
            definition,
            t,
            row[f"residents_beyond_{t}_min"],
            row.residents,
            "all sources of the 2030 stop table, GHS-POP pattern",
        )
        add_row(
            "without_" + EXCLUDED_ZONE.lower(),
            definition,
            t,
            cells.population[beyond & outside].sum(),
            cells.population[outside].sum(),
            f"the six zones other than {EXCLUDED_ZONE}, share of their own residents",
        )
        add_row(
            "population_even",
            definition,
            t,
            population_even[beyond].sum(),
            population_even.sum(),
            "high case, not a maximum: each zone's HCP total spread evenly over its inhabited, "
            "non-industrial cells; same walk times",
        )
        osm_row = osm_access[
            (osm_access.zone == "total") & (osm_access.stop_definition == definition)
        ]
        osm_row = osm_row.iloc[0]
        add_row(
            "osm_stops_only",
            definition,
            t,
            osm_row[f"residents_beyond_{t}_min"],
            osm_row.residents,
            "today's OpenStreetMap stops alone (source osm)",
        )

# (c) straight line x a ratio measured on the network, against the walking network, per zone.
population = cells.population.to_numpy()
zone_of = cells.zone.to_numpy()
measured_ratio = {}
for definition, column in DEFINITIONS.items():
    straight, network = cell_stop_check[definition]
    ratio = network / np.maximum(straight, 1)
    usable = ~cannot_reach & has_residents & np.isfinite(ratio)
    ref = usable & outside
    measured_ratio[definition] = weighted_median(ratio[ref], population[ref])
    line_min = straight * measured_ratio[definition] / m_per_min
    print(
        f"\nStraight line x measured ratio, stops '{definition}': resident-weighted median of "
        f"network / straight-line distance outside {EXCLUDED_ZONE} = {measured_ratio[definition]:.2f}"
    )
    print(f"  {'zone':<15}{'ratio':>7}{'network':>11}{'straight':>11}  (residents beyond 10 min)")
    for zone in [*zone_names, "total"]:
        in_zone = np.ones(len(cells), bool) if zone == "total" else zone_of == zone
        u = usable & in_zone
        zone_ratio = weighted_median(ratio[u], population[u])
        base = population[in_zone].sum()
        by_network = population[in_zone & (cells[column].to_numpy() > 10)].sum()
        by_line = population[in_zone & (line_min > 10)].sum()
        print(f"  {zone:<15}{zone_ratio:>7.2f}{by_network:>11,.0f}{by_line:>11,.0f}")
        add_row(
            f"network_walk | {zone}",
            definition,
            10,
            by_network,
            base,
            f"walking network; measured ratio in this zone {zone_ratio:.2f}",
        )
        add_row(
            f"straight_line_x_measured_ratio | {zone}",
            definition,
            10,
            by_line,
            base,
            f"straight line x {measured_ratio[definition]:.2f} (resident-weighted median "
            f"outside {EXCLUDED_ZONE}); measured ratio in this zone {zone_ratio:.2f}",
        )

sensitivity = pd.DataFrame(sensitivity)
print("\nSensitivity of the headline (access_sensitivity.csv):")
main_cases = sensitivity[~sensitivity.case.str.contains(r"\|")]
print(
    main_cases.pivot_table(
        index=["case", "threshold_min"], columns="stop_definition", values="pct_beyond"
    )
    .round(1)
    .to_string()
)
for case in ["without_" + EXCLUDED_ZONE.lower(), "population_even"]:
    for definition in DEFINITIONS:
        r = main_cases[
            (main_cases.case == case)
            & (main_cases.stop_definition == definition)
            & (main_cases.threshold_min == 10)
        ].iloc[0]
        print(
            f"  {case}, stops '{definition}': {r.residents_beyond:,.0f} residents "
            f"({r.pct_beyond:.1f}%) beyond 10 min"
        )
sensitivity.to_csv(PROCESSED / "access_sensitivity.csv", index=False, encoding="utf-8")

# 8. Figure: the walking time of each cell, for both definitions, and the share per zone.
cells_m = cells.to_crs(METRIC)
zones_m = hcp.to_crs(METRIC)
bins = [0, 5, 10, 15, np.inf]
labels = ["up to 5 min", "5 to 10 min", "10 to 15 min", "more than 15 min"]
colours = ["#e8e8e8", "#fdd49e", "#f46d43", "#a50026"]
cmap = ListedColormap(colours)
norm = BoundaryNorm(range(len(colours) + 1), cmap.N)
inhabited = cells_m[cells_m.population > 0]

fig, axes = plt.subplots(1, 3, figsize=(18, 7), gridspec_kw={"width_ratios": [1, 1, 0.9]})
for ax, (definition, column) in zip(axes[:2], DEFINITIONS.items(), strict=True):
    zones_m.boundary.plot(ax=ax, color="grey", linewidth=0.5)
    # Cells without a time (none have residents) are left out.
    drawn = inhabited[inhabited[column].notna()]
    klass = np.digitize(drawn[column].to_numpy(), bins[1:-1], right=True)
    ax.scatter(
        drawn.geometry.x,
        drawn.geometry.y,
        c=klass,
        cmap=cmap,
        norm=norm,
        s=1.6,
        marker="s",
        linewidths=0,
    )
    stop_pts = stops[stops[f"in_{definition}"]].to_crs(METRIC)
    today = stop_pts[stop_pts.source == "osm"]
    added = stop_pts[stop_pts.source != "osm"]
    ax.scatter(today.geometry.x, today.geometry.y, s=2, color="black", alpha=0.6)
    ax.scatter(added.geometry.x, added.geometry.y, s=5, color="#c51b7d", alpha=0.9)
    total = access[(access.zone == "total") & (access.stop_definition == definition)].iloc[0]
    ax.set_title(
        f"Stops: {definition} ({int(total.stops)} stops, {len(added)} of them not built today)\n"
        f"{total.residents_beyond_10_min:,.0f} residents ({total.pct_beyond_10_min:.1f}%) "
        "more than 10 min from a stop",
        fontsize=10,
    )
    ax.set_axis_off()
    ax.set_aspect("equal")
handles = [
    plt.Line2D([], [], marker="s", ls="", color=c, label=lab)
    for c, lab in zip(colours, labels, strict=True)
]
handles.append(
    plt.Line2D([], [], marker="o", ls="", color="black", markersize=3, label="stop mapped today")
)
handles.append(
    plt.Line2D(
        [],
        [],
        marker="o",
        ls="",
        color="#c51b7d",
        markersize=4,
        label="added for 2030 (line 19, rapid bus)",
    )
)
axes[0].legend(handles=handles, loc="upper left", fontsize=8, title="Walk to the nearest stop")

ax = axes[2]
zone_rows = access[access.zone != "total"]
order = zone_rows[zone_rows.stop_definition == "all"].sort_values("pct_beyond_10_min").zone.tolist()
height = 0.38
for k, (definition, colour) in enumerate((("all", "#4575b4"), ("urban", "#d73027"))):
    t = zone_rows[zone_rows.stop_definition == definition].set_index("zone").loc[order]
    ypos = np.arange(len(order)) + (k - 0.5) * height
    ax.barh(ypos, t.pct_beyond_10_min, height=height, color=colour, label=f"stops: {definition}")
    for y, pct, n in zip(ypos, t.pct_beyond_10_min, t.residents_beyond_10_min, strict=True):
        ax.text(pct + 0.5, y, f"{pct:.0f}% ({n:,.0f})", va="center", fontsize=7)
ax.set_yticks(range(len(order)), order)
ax.set_xlabel("% of the zone's residents more than 10 min from a stop (residents in brackets)")
ax.set_xlim(0, max(60, zone_rows.pct_beyond_10_min.max() * 1.35))
ax.legend(loc="lower right", fontsize=8)
ax.set_title("Formal bus access by zone", fontsize=10)
fig.suptitle(
    f"Walking time to the nearest bus stop, 100 m cells, {speed_kmh} km/h. 2030 stop table: "
    "today's mapped stops + line 19 as drawn + planned rapid bus\n"
    "(© OpenStreetMap contributors; GHSL, HCP). Taxis are not in this data.",
    fontsize=11,
)
fig.savefig(FIGURES / "walk_access.png", dpi=150, bbox_inches="tight")

elapsed = time.time() - started
print(f"\n- the whole script ran in {elapsed:.0f} s (limit {MAX_RUN_SECONDS} s)")
if elapsed > MAX_RUN_SECONDS:
    raise SystemExit(f"Walking access took {elapsed:.0f} s; the limit is {MAX_RUN_SECONDS} s")
print("Walking access done.")
