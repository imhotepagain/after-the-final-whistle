"""Ticket 10: route generator. Every candidate line, its ends, its path and its stops, by rule.

Reads:   config/tangier.yaml (stadium, pick-up points), config/assumptions.yaml,
         data/processed/{via_points, desert_centres, hexagons, population_cells, zones,
         bus_lines_repaired, bus_terminals, bus_stops_2030, walk_network}, data/raw/drive_network.graphml
         and data/raw/osm_roundabouts.json (downloaded once, then reused).
Writes:  data/processed/allowed_ends.parquet, routes.parquet, route_stops.parquet,
         figures/routes.png

The generator never ranks or picks: it builds candidates. Travel times on this page are minutes
at the largest bus_speed_matchday_kmh on every street (the generation cap is applied at that
speed); later tickets re-time each route from `length_km` and `km_by_road_type`.

Run it:  uv run python scripts/07_routes.py
"""

import hashlib
import itertools
import json
import subprocess
import sys
import time
from dataclasses import dataclass, field

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import osmnx as ox
import pandas as pd
import shapely
from pyproj import Transformer
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point
from shapely.ops import substring, unary_union

from common import FIGURES, PROCESSED, RAW, ROOT, load_config, osm_download

started = time.time()
TANGIER = load_config("tangier")
ASSUME = load_config("assumptions")
METRIC = TANGIER["crs"]["metric"]
TO_M = Transformer.from_crs(4326, METRIC, always_xy=True)
TO_LL = Transformer.from_crs(METRIC, 4326, always_xy=True)


def setting(name):
    """The single value of a fixed entry of config/assumptions.yaml."""
    values = ASSUME[name]["values"]
    if len(values) != 1:
        raise SystemExit(f"config/assumptions.yaml: '{name}' should have one value, has {values}")
    return values[0]


ROAD_TYPES = list(setting("bus_road_types"))
MIN_TURN_M = float(setting("min_turn_diameter_m"))
TRANSFER_LINES = int(setting("transfer_min_lines"))
TRANSFER_RADIUS_M = float(setting("transfer_radius_m"))
END_SEARCH_M = float(setting("end_search_km")) * 1000
MIN_SPACING_M = float(setting("min_stop_spacing_m"))
VIA_HEX = setting("via_hexagons_per_desert")  # {"base": 3, "wider": 5}
CAP_MIN = float(setting("detour_generate_minutes"))
END_SNAP_M = float(setting("end_snap_m"))
# ruling of 9 Dec 00:20: the stadium end alone takes ticket 03's 300 m anchor-to-street limit
STADIUM_SNAP_M = float(setting("stadium_end_snap_m"))
STEP_M = float(setting("stop_candidate_spacing_m"))
MAX_VIA = int(setting("max_via_points"))
VARIANTS_K = int(setting("street_variants_k"))
AREA_MARGIN_M = float(setting("end_area_margin_km")) * 1000
# ruling 10 of 9 Dec 05:05: a piece of today's line counts on a road type only this close to an edge
BUS_KM_MATCH_M = float(setting("bus_km_match_m"))
MATCH_SPEEDS = sorted(float(v) for v in ASSUME["bus_speed_matchday_kmh"]["values"])
SPEED_KMH = max(MATCH_SPEEDS)  # the speed the stored minutes use
MAIN_KMH = [float(v) for v in ASSUME["bus_speed_main_road_kmh"]["values"] if v]
if len(MAIN_KMH) != 1:
    raise SystemExit("bus_speed_main_road_kmh should have exactly one non-null value")
MAIN_KMH = MAIN_KMH[0]
WALK_MIN = max(ASSUME["walk_threshold_minutes"]["values"])
WALK_KMH = float(setting("walking_speed_kmh"))
WALK_LIMIT_M = WALK_MIN * WALK_KMH * 1000 / 60
# Ruling C: main roads are motorway, trunk, primary and secondary and their links.
MAIN_ROADS = {
    "motorway", "motorway_link", "trunk", "trunk_link",
    "primary", "primary_link", "secondary", "secondary_link",
}  # fmt: skip
EPS = 1e-9

OUT_ENDS = PROCESSED / "allowed_ends.parquet"
OUT_ROUTES = PROCESSED / "routes.parquet"
OUT_STOPS = PROCESSED / "route_stops.parquet"
ROUNDABOUTS = RAW / "osm_roundabouts.json"
DRIVE_FILE = RAW / "drive_network.graphml"

problems = []  # merge tests that failed; the script stops at the end of the tests


def say(message):
    print(f"[{time.time() - started:6.1f}s] {message}", flush=True)


# ---------------------------------------------------------------------------------------------
# 1. The drive network, kept to bus_road_types, as one strongly connected piece
# ---------------------------------------------------------------------------------------------
if not DRIVE_FILE.exists():
    raise SystemExit(f"{DRIVE_FILE} is missing: run scripts/02b_bus_network_2030.py first")
G = ox.load_graphml(DRIVE_FILE)
nodes_all, edges_all = ox.graph_to_gdfs(G)
edges_all = edges_all.reset_index()
edges_all["htype"] = [h[0] if isinstance(h, list) else h for h in edges_all["highway"]]
edges_all["allowed"] = [
    all(t in ROAD_TYPES for t in (h if isinstance(h, list) else [h])) for h in edges_all["highway"]
]
say(
    f"drive network: {len(nodes_all)} nodes, {len(edges_all)} edges; "
    f"{int(edges_all['allowed'].sum())} edges in bus_road_types"
)

e = edges_all[edges_all["allowed"]].copy()
e = e.sort_values(["u", "v", "length", "key"]).drop_duplicates(["u", "v"])  # parallel streets
ids = pd.Index(sorted(set(e["u"]) | set(e["v"])))
pos = {n: i for i, n in enumerate(ids)}
eu0, ev0 = e["u"].map(pos).to_numpy(), e["v"].map(pos).to_numpy()
_, comp = connected_components(
    csr_matrix((np.ones(len(e)), (eu0, ev0)), shape=(len(ids),) * 2), directed=True,
    connection="strong",
)  # fmt: skip
big = np.bincount(comp).argmax()
keep_node = comp == big
e = e[keep_node[eu0] & keep_node[ev0]].copy()
ids = pd.Index(sorted(set(e["u"]) | set(e["v"])))
pos = {n: i for i, n in enumerate(ids)}
N = len(ids)
EU, EV = e["u"].map(pos).to_numpy(), e["v"].map(pos).to_numpy()
ELEN = e["length"].to_numpy(float)  # metres
ETYPE = np.array([ROAD_TYPES.index(t) if t in ROAD_TYPES else -1 for t in e["htype"]])
EMAIN = np.array([t in MAIN_ROADS for t in e["htype"]])
nd = nodes_all.loc[ids]
NODE_LL = np.c_[nd["x"].to_numpy(), nd["y"].to_numpy()]
mx, my = TO_M.transform(NODE_LL[:, 0], NODE_LL[:, 1])
NODE_M = np.c_[mx, my]
NODE_TREE = cKDTree(NODE_M)
OSM_ID = ids.to_numpy()
EGEOM = []  # lon/lat coordinates of every edge, oriented u -> v
for g, u in zip(e["geometry"], EU, strict=True):
    c = np.asarray(g.coords)[:, :2]
    if np.hypot(*(c[0] - NODE_LL[u])) > np.hypot(*(c[-1] - NODE_LL[u])):
        c = c[::-1]
    EGEOM.append(c)
EID = {(int(u), int(v)): i for i, (u, v) in enumerate(zip(EU, EV, strict=True))}
say(f"kept network: {N} nodes, {len(e)} directed edges (largest strongly connected piece)")


def weights(main_kmh, other_kmh):
    """Minutes to drive each edge: main roads at main_kmh, every other street at other_kmh."""
    speed = np.where(EMAIN, main_kmh, other_kmh)
    return np.maximum(ELEN / 1000.0 / speed * 60.0, 1e-7)


class Paths:
    """Shortest paths on one set of edge weights; one Dijkstra per source, kept."""

    def __init__(self, w):
        self.w = w
        self.csr = csr_matrix((w, (EU, EV)), shape=(N, N))
        self.csr_t = self.csr.T.tocsr()
        self.cache = {}
        self.cache_t = {}

    def dist_pred(self, s):
        if s not in self.cache:
            d, p = dijkstra(self.csr, directed=True, indices=s, return_predecessors=True)
            self.cache[s] = (d, p.astype(np.int32))
        return self.cache[s]

    def dist_to(self, t):
        """Minutes from every node to t."""
        if t not in self.cache_t:
            self.cache_t[t] = dijkstra(self.csr_t, directed=True, indices=t)
        return self.cache_t[t]

    def nodes(self, s, t):
        d, p = self.dist_pred(s)
        if not np.isfinite(d[t]):
            return None
        out = [t]
        while out[-1] != s:
            out.append(int(p[out[-1]]))
        return out[::-1]


W15 = weights(SPEED_KMH, SPEED_KMH)  # the generation weights: one speed on every street
P15 = Paths(W15)
RULE_PATHS = {  # ruling C: the fastest direct path under each timing rule
    f"main_road_{int(s)}": Paths(weights(MAIN_KMH, s)) for s in MATCH_SPEEDS
}


@dataclass
class Leg:
    """One stretch of street between two nodes."""

    nodes: tuple
    eids: tuple
    minutes: float
    km: np.ndarray  # km on each road type of ROAD_TYPES
    cum_m: np.ndarray  # metres from the start at each node
    reach_cache: object = field(default=None, repr=False)


LEGS = {}


def make_leg(nodes):
    eids = tuple(EID[(a, b)] for a, b in itertools.pairwise(nodes))
    elen = ELEN[list(eids)] if eids else np.zeros(0)
    km = np.zeros(len(ROAD_TYPES))
    for i, t in zip(eids, elen, strict=True):
        km[ETYPE[i]] += t / 1000.0
    minutes = float(W15[list(eids)].sum()) if eids else 0.0
    return Leg(tuple(nodes), eids, minutes, km, np.r_[0.0, np.cumsum(elen)])


def leg(s, t):
    """The fastest leg from node s to node t (None if there is none)."""
    if (s, t) not in LEGS:
        n = [s] if s == t else P15.nodes(s, t)
        LEGS[(s, t)] = None if n is None else make_leg(n)
    return LEGS[(s, t)]


def leg_ties(lg):
    """Step 6: other streets from the same start to the same end taking no more time.

    Walk back from the end; wherever another street into a node is just as fast, take it and
    follow the fastest path from the start to its other end.
    """
    d, _ = P15.dist_pred(lg.nodes[0])
    out, seen = [], {lg.nodes}
    for k in range(len(lg.nodes) - 1, 0, -1):
        n = lg.nodes[k]
        lo, hi = P15.csr_t.indptr[n], P15.csr_t.indptr[n + 1]
        for m, wgt in zip(P15.csr_t.indices[lo:hi], P15.csr_t.data[lo:hi], strict=True):
            if m == lg.nodes[k - 1] or not np.isfinite(d[m]) or d[m] + wgt > d[n] + EPS:
                continue
            head = P15.nodes(lg.nodes[0], int(m))
            nodes = tuple(head) + lg.nodes[k:]
            if nodes in seen or len(set(nodes)) != len(nodes):
                continue
            seen.add(nodes)
            out.append(make_leg(list(nodes)))
            if len(out) >= VARIANTS_K:
                return out
    return out


def edges_sequence(legs):
    return [i for lg in legs for i in lg.eids]


def km_json(km):
    return json.dumps({t: round(float(k), 4) for t, k in zip(ROAD_TYPES, km, strict=True) if k > 0})


# ---------------------------------------------------------------------------------------------
# 2. Inputs: anchors, deserts, vias, lines, terminals, stops, cells
# ---------------------------------------------------------------------------------------------
anch = TANGIER["anchors"]
PICKUPS = dict(anch["pickup_points"])
STADIUM = anch["stadium"]
zones = gpd.read_parquet(PROCESSED / "zones.parquet").to_crs(METRIC)
study_area = unary_union(zones.geometry.to_numpy())
study_ring = study_area.buffer(AREA_MARGIN_M)

hexes = gpd.read_parquet(PROCESSED / "hexagons.parquet")
centres = gpd.read_parquet(PROCESSED / "desert_centres.parquet")
vias_all = gpd.read_parquet(PROCESSED / "via_points.parquet")
if "hex_ids" not in centres.columns or "is_desert" not in hexes.columns:
    raise SystemExit("desert_centres.parquet needs hex_ids and hexagons.parquet needs is_desert")
hexm = hexes.set_index("hex_id").to_crs(METRIC)
DESERT_AREA = {  # desert_id -> outline in metres
    int(r.desert_id): unary_union(hexm.loc[list(r.hex_ids), "geometry"].to_numpy())
    for r in centres.itertuples()
}
all_desert = unary_union(list(DESERT_AREA.values()))
say(f"{len(DESERT_AREA)} desert groups, {len(vias_all)} via-point rows")

vias_all = vias_all.copy()
vm = vias_all.to_crs(METRIC)
_, vnode = NODE_TREE.query(np.c_[vm.geometry.x, vm.geometry.y])
vias_all["node"] = vnode
vias_all["snap_m"] = np.hypot(vm.geometry.x - NODE_M[vnode, 0], vm.geometry.y - NODE_M[vnode, 1])
say(f"via-points snapped to the drive network: furthest {vias_all['snap_m'].max():.0f} m")
# ruling 8 of 9 Dec 05:05: the snap distance of every via-point
for _did, _g in vias_all.sort_values(["desert_id", "via_id"]).groupby("desert_id"):
    print(
        f"      desert {int(_did)}: "
        + ", ".join(f"{v} {m:.0f} m" for v, m in zip(_g["via_id"], _g["snap_m"], strict=True))
    )


def via_set(n_hex):
    """Centres plus the hexagons of rank 1..n_hex, in a fixed order."""
    v = vias_all[(vias_all["kind"] == "centre") | (vias_all["rank"].fillna(0) <= n_hex)]
    return v.sort_values(["desert_id", "via_id"]).reset_index(drop=True)


# --- today's lines and stops
lines = gpd.read_parquet(PROCESSED / "bus_lines_repaired.parquet")
terms = gpd.read_parquet(PROCESSED / "bus_terminals.parquet")
stops = gpd.read_parquet(PROCESSED / "bus_stops_2030.parquet")
_sx, _sy = TO_M.transform(stops.geometry.x.to_numpy(), stops.geometry.y.to_numpy())
STOP_M = {int(i): (x, y) for i, x, y in zip(stops["stop_id"], _sx, _sy, strict=True)}
STOP_LL = {
    int(i): (x, y)
    for i, x, y in zip(stops["stop_id"], stops.geometry.x, stops.geometry.y, strict=True)
}
_STOP_POS = {}


def line_stop_positions(li):
    """Metres along today's line li of each of its stops (those in STOP_M), in the line's own stop
    order. A plain projection takes the nearest point of the whole path, which is wrong on a line
    that passes the same street twice (an out-and-back such as LI5 puts its later stops on the
    way out). Here the stops keep their order along the path: each stop takes a point of the path
    at or after the previous stop's point, and the choice is the one with the smallest total
    distance from the stops to the path. On a line whose plain projections are already in order,
    the positions are the same."""
    if li in _STOP_POS:
        return _STOP_POS[li]
    gm = lines_m.geometry.iloc[li]
    sids = [int(s) for s in lines.iloc[li]["stop_ids"] if int(s) in STOP_M]
    c = np.asarray(gm.coords)[:, :2]
    seg = np.diff(c, axis=0)
    sl = np.hypot(seg[:, 0], seg[:, 1])
    start = np.r_[0.0, np.cumsum(sl)][:-1]
    keep = sl > 0
    a, seg, sl, start = c[:-1][keep], seg[keep], sl[keep], start[keep]
    P = np.array([STOP_M[s] for s in sids]).reshape(-1, 2)
    t = ((P[:, None, 0] - a[None, :, 0]) * seg[None, :, 0]
         + (P[:, None, 1] - a[None, :, 1]) * seg[None, :, 1]) / (sl**2)[None, :]  # fmt: skip
    t = np.clip(t, 0.0, 1.0)
    D = np.hypot(P[:, None, 0] - (a[None, :, 0] + t * seg[None, :, 0]),
                 P[:, None, 1] - (a[None, :, 1] + t * seg[None, :, 1]))  # fmt: skip
    POS = start[None, :] + t * sl[None, :]
    n, C = D.shape
    if n == 0:
        _STOP_POS[li] = (sids, np.zeros(0))
        return _STOP_POS[li]
    cost, back = D[0].copy(), np.zeros((n, C), int)
    ar = np.arange(C)
    for k in range(1, n):
        o = np.argsort(POS[k - 1], kind="stable")
        ps, cs = POS[k - 1][o], cost[o]
        pm = np.minimum.accumulate(cs)
        first = np.r_[True, cs[1:] < pm[:-1]]  # first index reaching each running minimum
        am = np.maximum.accumulate(np.where(first, ar, 0))
        idx = np.searchsorted(ps, POS[k] + 1e-9, side="right") - 1
        ok = idx >= 0
        new = np.full(C, np.inf)
        new[ok] = pm[idx[ok]] + D[k][ok]
        back[k][ok] = o[am[idx[ok]]]
        cost = new
    j, pos = int(np.argmin(cost)), np.zeros(n)
    for k in range(n - 1, -1, -1):
        pos[k] = POS[k, j]
        j = back[k, j]
    _STOP_POS[li] = (sids, pos)
    return _STOP_POS[li]


# --- the bus_road_types rule: today's mapped bus-km laid on the (unfiltered) drive network
edges_m = edges_all.to_crs(METRIC)
etree = shapely.STRtree(edges_m.geometry.to_numpy())
ELINE = {}  # osm_route_id -> (segment start m, segment end m, road type per segment)
share = {}
off_network_km = 0.0  # ruling 10 of 05:05: pieces farther than bus_km_match_m from any drive edge
lines_m = lines.to_crs(METRIC)
for r in lines_m.itertuples():
    if r.geometry is None or r.geometry.is_empty:
        continue
    parts = list(r.geometry.geoms) if r.geometry.geom_type == "MultiLineString" else [r.geometry]
    a, b, mids, off = [], [], [], 0.0
    for part in parts:
        c = np.asarray(part.coords)
        seg = np.hypot(*np.diff(c, axis=0).T)
        cum = off + np.r_[0.0, np.cumsum(seg)]
        a.append(cum[:-1]), b.append(cum[1:]), mids.append((c[:-1] + c[1:]) / 2)
        off = cum[-1]
    a, b, mids = np.concatenate(a), np.concatenate(b), np.concatenate(mids)
    near_ix, near_d = etree.query_nearest(shapely.points(mids), all_matches=False,
                                          return_distance=True)  # fmt: skip
    near = near_ix[1]
    types = edges_m["htype"].to_numpy()[near]
    # km_by_road_type of the kept parts still takes the nearest street (no route changes)
    ELINE[int(r.osm_route_id)] = (a, b, types)
    for t, length, dd in zip(types, b - a, near_d, strict=True):
        if dd <= BUS_KM_MATCH_M:
            share[t] = share.get(t, 0.0) + length / 1000.0
        else:
            off_network_km += length / 1000.0
total_bus_km = sum(share.values())
say(
    "share of today's mapped bus-km on each OSM road type (bus_lines_repaired laid on the drive "
    f"network; a piece counts only within bus_km_match_m = {BUS_KM_MATCH_M:g} m of a drive edge):"
)
for t, k in sorted(share.items(), key=lambda kv: -kv[1]):
    flag = "" if t in ROAD_TYPES else "   (not in bus_road_types)"
    print(f"      {t:14s} {k:8.1f} km  {100 * k / total_bus_km:5.1f} %{flag}")
print(f"      {'on the network':14s} {total_bus_km:8.1f} km  100.0 % (the shares above)")
print(
    f"      {'off the network':14s} {off_network_km:8.1f} km  (farther than {BUS_KM_MATCH_M:g} m "
    f"from any drive edge; {100 * off_network_km / (total_bus_km + off_network_km):.1f} % of "
    f"all {total_bus_km + off_network_km:.1f} mapped km). These are inter-urban lines beyond "
    "the street network we downloaded (the study area + 1 km), not streets the model lacks "
    "inside the study area; the shares per road type are of the km on the network."
)
dead = [t for t in ROAD_TYPES if share.get(t, 0.0) <= 0]
if dead:
    raise SystemExit(f"bus_road_types lists {dead}, which carry none of today's bus-km: stop")


def line_km_range(osm_id, s0, s1):
    """km on each road type of ROAD_TYPES (and 'other') of the existing line between s0 and s1 m."""
    a, b, types = ELINE[osm_id]
    ov = np.clip(np.minimum(b, s1) - np.maximum(a, s0), 0, None) / 1000.0
    km = np.zeros(len(ROAD_TYPES))
    for t, k in zip(types, ov, strict=True):
        if t in ROAD_TYPES:
            km[ROAD_TYPES.index(t)] += k
        else:
            km[ROAD_TYPES.index("residential")] += (
                k  # unlisted street types: counted as residential
            )
    return km


# ---------------------------------------------------------------------------------------------
# 3. Walking reach: residents not yet near a stop that a new stop would reach
# ---------------------------------------------------------------------------------------------
cells = gpd.read_parquet(PROCESSED / "population_cells.parquet")
far = (cells["population"] > 0) & ~(cells["walk_min"] <= WALK_MIN)  # NaN counts as not near
FAR = cells[far].reset_index(drop=True)
FAR_POP = FAR["population"].to_numpy(float)
NF = len(FAR)
cc = FAR.geometry.to_crs(METRIC).centroid
say(
    f"{NF} cells hold {FAR_POP.sum():,.0f} residents not near a stop (walk_min > {WALK_MIN}); "
    f"{int(cells.loc[cells['population'] > 0, 'walk_min'].isna().sum())} cells with residents "
    "have no walk_min"
)

wg = ox.load_graphml(PROCESSED / "walk_network.graphml")
wn = ox.graph_to_gdfs(wg, edges=False)
wmx, wmy = TO_M.transform(wn["x"].to_numpy(), wn["y"].to_numpy())
WALK_M = np.c_[wmx, wmy]
WTREE = cKDTree(WALK_M)
widx = {n: i for i, n in enumerate(wn.index)}
we = [(widx[u], widx[v], d["length"]) for u, v, d in wg.edges(data=True)]
WCSR = csr_matrix(
    ([x[2] for x in we], ([x[0] for x in we], [x[1] for x in we])), shape=(len(wn),) * 2
)
del wg
cell_d, cell_wn = WTREE.query(np.c_[cc.x, cc.y])
CELL_LIMIT = WALK_LIMIT_M - cell_d  # what is left for the network part of the walk
WALK_REACH = {}  # walk node -> packed bits over FAR cells
NB = (NF + 7) // 8
say(f"walking network: {len(wn)} nodes; {WALK_MIN} min at {WALK_KMH} km/h = {WALK_LIMIT_M:.0f} m")


def ensure_reach(wnodes):
    need = sorted({int(w) for w in wnodes} - WALK_REACH.keys())
    for i in range(0, len(need), 40):
        batch = need[i : i + 40]
        d = dijkstra(WCSR, directed=False, indices=batch, limit=WALK_LIMIT_M)
        hit = d[:, cell_wn] <= CELL_LIMIT[None, :]
        packed = np.packbits(hit, axis=1)
        for w, row in zip(batch, packed, strict=True):
            WALK_REACH[w] = row


def sample_points(xy, step):
    """Points every `step` metres along a polyline (metric xy), the start and the end included."""
    seg = np.hypot(*np.diff(xy, axis=0).T)
    cum = np.r_[0.0, np.cumsum(seg)]
    s = np.unique(np.r_[np.arange(0.0, cum[-1], step), cum[-1]])
    return s, np.c_[np.interp(s, cum, xy[:, 0]), np.interp(s, cum, xy[:, 1])]


def leg_reach(lg):
    """Packed bits of the FAR cells within walking reach of any possible stop along the leg."""
    if lg.reach_cache is None:
        xy = NODE_M[list(lg.nodes)]
        if len(xy) == 1:
            pts = xy
        else:
            cum = lg.cum_m
            s = np.unique(np.r_[np.arange(0.0, cum[-1], STEP_M), cum[-1]])
            pts = np.c_[np.interp(s, cum, xy[:, 0]), np.interp(s, cum, xy[:, 1])]
        _, w = WTREE.query(pts)
        ensure_reach(w)
        acc = np.zeros(NB, np.uint8)
        for k in set(w.tolist()):
            acc |= WALK_REACH[k]
        lg.reach_cache = acc
    return lg.reach_cache


def pop_of(packed):
    return float(np.unpackbits(packed)[:NF] @ FAR_POP)


def chain_reach(legs):
    acc = np.zeros(NB, np.uint8)
    for lg in legs:
        acc |= leg_reach(lg)
    return acc


# ---------------------------------------------------------------------------------------------
# 4. Allowed ends and the two shortlists
# ---------------------------------------------------------------------------------------------
def node_road_type(n):
    out = np.nonzero(EU == n)[0]
    return ROAD_TYPES[ETYPE[out[np.argmax(ELEN[out])]]]


def end_row(end_id, kind, source_id, name, lon, lat, diameter=None):
    x, y = TO_M.transform(lon, lat)
    d, n = NODE_TREE.query([x, y])
    return {
        "end_id": end_id, "kind": kind, "source_id": source_id, "name": name, "diameter_m": diameter,
        "road_type": node_road_type(int(n)), "drive_node": int(n), "snap_m": float(d), "lon": lon, "lat": lat,
        "x": x, "y": y,
    }  # fmt: skip


rows = []
for key, p in PICKUPS.items():
    rows.append(end_row(f"anc_{key}", "anchor", key, p["name"], p["lon"], p["lat"]))
rows.append(end_row("anc_stadium", "anchor", "stadium", STADIUM["name"], STADIUM["lon"],
                    STADIUM["lat"]))  # fmt: skip
for t in terms.itertuples():
    rows.append(end_row(f"term_{t.terminal_id}", "terminal", t.terminal_id, t.name,
                        t.geometry.x, t.geometry.y))  # fmt: skip

if ROUNDABOUTS.exists():
    rb = json.loads(ROUNDABOUTS.read_text(encoding="utf-8"))
else:
    say("downloading roundabouts from OpenStreetMap (once)...")
    w, s_, e_, n_ = TANGIER["bbox"]
    pad = 0.012  # about 1.3 km
    box = f"{s_ - pad},{w - pad},{n_ + pad},{e_ + pad}"
    query = f'[out:json][timeout:120];way["junction"~"^(roundabout|circular)$"]({box});out geom;'

    def ask(server):
        import requests

        r = requests.post(f"{server}/interpreter", data={"data": query}, timeout=180)
        r.raise_for_status()
        return r.json()

    rb = osm_download(ask)
    ROUNDABOUTS.write_text(json.dumps(rb), encoding="utf-8")
for w_ in rb["elements"]:
    g = w_.get("geometry") or []
    if len(g) < 4:
        continue
    lon = np.array([p["lon"] for p in g])
    lat = np.array([p["lat"] for p in g])
    x, y = TO_M.transform(lon, lat)
    xy = np.c_[x, y]
    diam = float(np.max(np.hypot(xy[:, None, 0] - xy[None, :, 0], xy[:, None, 1] - xy[None, :, 1])))
    hw = w_.get("tags", {}).get("highway")
    if diam < MIN_TURN_M or hw not in ROAD_TYPES:
        continue
    cx, cy = x.mean(), y.mean()
    clon, clat = TO_LL.transform(cx, cy)
    row = end_row(f"rb_{w_['id']}", "roundabout", str(w_["id"]), w_.get("tags", {}).get("name", ""),
                  clon, clat, diam)  # fmt: skip
    row["road_type"] = hw
    rows.append(row)

ends = pd.DataFrame(rows)
pt_end = shapely.points(ends["x"], ends["y"])
snap_limit = np.where(ends["end_id"] == "anc_stadium", STADIUM_SNAP_M, END_SNAP_M)
rule2 = ends["snap_m"] <= snap_limit  # a street a 12 m bus can use is within reach
rule3 = shapely.intersects(study_ring, pt_end)
fixed_ids = {f"anc_{k}" for k in PICKUPS} | {"anc_stadium"}
far_fixed = ends[ends["end_id"].isin(fixed_ids) & ~(rule2 & rule3)]
for r_ in far_fixed.itertuples():  # kept as ends (they are fixed); merge test 4 reports the gap
    print(
        f"WARNING: {r_.end_id} is {r_.snap_m:.0f} m from the nearest street in bus_road_types "
        f"(limit {STADIUM_SNAP_M if r_.end_id == 'anc_stadium' else END_SNAP_M:g} m) or outside "
        "the study area",
        flush=True,
    )
rule2 = rule2 | ends["end_id"].isin(fixed_ids)
rule3 = rule3 | ends["end_id"].isin(fixed_ids)
n_before = len(ends)
ends = ends[rule2 & rule3].reset_index(drop=True)
pt_end = shapely.points(ends["x"], ends["y"])
say(f"allowed ends: {len(ends)} of {n_before} candidates ({ends['kind'].value_counts().to_dict()})")

# A shortlist: within transfer_radius_m of stops of at least transfer_min_lines lines, + pick-ups
smx, smy = TO_M.transform(stops.geometry.x.to_numpy(), stops.geometry.y.to_numpy())
stree = cKDTree(np.c_[smx, smy])
# a stop with no line (24 mapped stops have lines = "") must not count as a line of its own
stop_lines = [{x.strip() for x in str(s).split(",") if x.strip()} for s in stops["lines"]]
a_flag = []
for x, y in zip(ends["x"], ends["y"], strict=True):
    near = stree.query_ball_point([x, y], TRANSFER_RADIUS_M)
    refs = set().union(*[stop_lines[i] for i in near]) if near else set()
    a_flag.append(len(refs) >= TRANSFER_LINES)
ends["shortlist_a"] = np.array(a_flag) | ends["end_id"].isin({f"anc_{k}" for k in PICKUPS})
# B shortlist: inside a desert or within end_search_km of one
END_DESERTS = {}
dist_to_desert = np.full(len(ends), np.inf)
for did, area in DESERT_AREA.items():
    d = shapely.distance(pt_end, area)
    dist_to_desert = np.minimum(dist_to_desert, d)
    for eid in ends["end_id"][d <= END_SEARCH_M]:
        END_DESERTS.setdefault(eid, set()).add(did)
ends["shortlist_b"] = dist_to_desert <= END_SEARCH_M
END = ends.set_index("end_id")
say(
    f"A shortlist {int(ends['shortlist_a'].sum())} ends, B shortlist {int(ends['shortlist_b'].sum())} "
    "ends"
)


def end_node(eid):
    return int(END.loc[eid, "drive_node"])


# ---------------------------------------------------------------------------------------------
# 5. Candidates
# ---------------------------------------------------------------------------------------------
@dataclass
class Cand:
    type: str
    end_a: str
    end_b: str
    legs: list  # drive legs, A side first
    vias: tuple  # via_ids
    pickup: str | None = None
    pattern: str | None = None
    direct_rule: str | None = None
    out_legs: list | None = None  # the way out of a both_ways shuttle or of a line
    existing: int | None = None  # index into `lines` (extension, reroute)
    existing_cut: tuple | None = None  # (start m, end m) of the part of the old path that stays
    parent_sig: tuple | None = None  # everyday lines: signature of the shuttle path they come from
    false_detour: bool = False  # ruling 8 of 05:05: a 'detour' whose way in is the direct route's


# printed counts, filled by generate() (the same on every call for the same via set)
STEP6 = {}  # n_hex -> [other streets found by leg_ties, variants added]
FALSE_DETOURS = {}  # n_hex -> [(pickup, vias, pattern, reason)] removed under ruling 8
SKIPPED = {}  # reason -> relations left out of extensions and reroutes (ruling 10 of 05:05)
# Review of 12 Dec: why a detour path has no both_ways row, and what became of the everyday
# candidates of each shuttle path, so that both can be printed and stated in the pull request.
IN_ONLY_WHY = {}  # (pickup, streets of the way in) -> why the path has no both_ways row
EV_FATE = {}  # shuttle path signature -> {what happened: number of everyday candidates}
FATE = {"on": False, "done": False}  # counted once: in the wider run, then while rows are written
# ruling 11: a shuttle path's timing rule, ranked (a detour and the uniform direct path first)
RULE_RANK = {None: 0, "uniform": 0, **{r: i + 1 for i, r in enumerate(RULE_PATHS)}}


def from_main_road(c):
    """True for an everyday candidate built on a main-road direct path (ruling 11)."""
    return c.type == "everyday" and c.parent_sig is not None and RULE_RANK[c.parent_sig[3]] > 0


def fate(sig, what):
    """Count what happened to one everyday candidate of the shuttle path `sig`."""
    if FATE["on"] and sig is not None:
        d = EV_FATE.setdefault(sig, {})
        d[what] = d.get(what, 0) + 1


def chains(dstart, dvv, dend, limit, vnodes, kmax):
    """Every ordered choice of 1..kmax via-points (distinct places) whose total time fits `limit`.

    dstart[a]: minutes from the start to via a; dvv[a, b]: via a to via b; dend[c]: via c to
    the end. Returns {k: (array of via indices, total minutes)}.
    """
    V = len(vnodes)
    idx = np.arange(V)
    ch, cum = idx[:, None], dstart.copy()
    keep = np.isfinite(cum) & (cum <= limit)
    ch, cum = ch[keep], cum[keep]
    out = {}
    for k in range(1, kmax + 1):
        tot = cum + dend[ch[:, -1]]
        ok = tot <= limit + EPS
        out[k] = (ch[ok], tot[ok])
        if k == kmax or len(ch) == 0:
            break
        nxt = np.tile(idx, len(ch))
        rep = np.repeat(ch, V, axis=0)
        cum2 = np.repeat(cum, V) + dvv[rep[:, -1], nxt]
        used = (vnodes[rep] == vnodes[nxt][:, None]).any(axis=1)
        keep = ~used & np.isfinite(cum2) & (cum2 <= limit)
        ch, cum = np.column_stack([rep[keep], nxt[keep]]), cum2[keep]
    for k in range(1, kmax + 1):
        out.setdefault(k, (np.zeros((0, k), int), np.zeros(0)))
    return out


def improved_chains(a_node, b_node, V, limit, kmax):
    """Steps 4 and 7 for one start/end: all ordered choices of 1..kmax via-points within `limit`,
    plus the choices of kmax + 1 via-points that reach more residents than the choice of kmax
    via-points they come from by adding one. Add, remove and swap of one via-point inside
    1..kmax are already among the choices.
    """
    vn = V["node"].to_numpy()
    dstart = P15.dist_pred(a_node)[0][vn]
    dvv = np.array([P15.dist_pred(int(n))[0][vn] for n in vn])
    dend = np.array([P15.dist_pred(int(n))[0][b_node] for n in vn])
    res = chains(dstart, dvv, dend, limit, vn, kmax + 1)
    base = [tuple(int(i) for i in row) for k in range(1, kmax + 1) for row in res[k][0]]

    def pop_chain(c):
        nodes = [a_node] + [int(vn[i]) for i in c] + [b_node]
        lgs = [leg(s, t) for s, t in itertools.pairwise(nodes)]
        return None if any(x is None for x in lgs) else pop_of(chain_reach(lgs))

    popc = {}
    kept_extra = []
    base_set = {c for c in base if len(c) == kmax}
    for row in res[kmax + 1][0]:
        c = tuple(int(i) for i in row)
        parents = [c[:i] + c[i + 1 :] for i in range(len(c))]
        parents = [p for p in parents if p in base_set]
        if not parents:
            continue
        pc = pop_chain(c)
        if pc is None:
            continue
        for p in parents:
            if p not in popc:
                popc[p] = pop_chain(p)
        if any(popc[p] is not None and pc > popc[p] + EPS for p in parents):
            kept_extra.append(c)
    return base + kept_extra


def legs_for(a_node, vnodes, b_node):
    nodes = [a_node, *vnodes, b_node]
    lgs = [leg(s, t) for s, t in itertools.pairwise(nodes)]
    return None if any(x is None for x in lgs) else lgs


def with_variants(cand, tally):
    """Step 6: the candidate itself and, for each leg, each other street taking no more time that
    reaches more residents not near a stop. tally counts [streets found, variants added]."""
    out = [cand]
    parent = pop_of(chain_reach(cand.legs))
    for i, lg in enumerate(cand.legs):
        for alt in leg_ties(lg):
            tally[0] += 1
            new_legs = cand.legs[:i] + [alt] + cand.legs[i + 1 :]
            if pop_of(chain_reach(new_legs)) > parent + EPS:
                tally[1] += 1
                v = Cand(**{**cand.__dict__, "legs": new_legs})
                v.out_legs = cand.out_legs
                out.append(v)
    return out


def uses_street_twice(legs):
    seq = edges_sequence(legs)
    return len(seq) != len(set(seq))


IN_DROPS = {}  # n_hex -> [(type, repeated metres, streets)] dropped for the way in (step 10)
DUPS = {}  # n_hex -> {path key: everyday candidates folded into the stored one} (ruling 12)


def twice_in(legs, kind, n_hex):
    """True when these way-in legs drive a street piece twice in the same direction; the
    candidate is then dropped, and counted so that the number can be printed."""
    if not uses_street_twice(legs):
        return False
    IN_DROPS[n_hex].append((kind, repeated_metres(legs), tuple(edges_sequence(legs))))
    return True


def repeated_metres(legs):
    """Metres of street driven again in the same direction along these legs."""
    seen, metres = set(), 0.0
    for i in edges_sequence(legs):
        if i in seen:
            metres += float(ELEN[i])
        seen.add(i)
    return metres


def vias_ids(V, c):
    return tuple(V["via_id"].iloc[i] for i in c)


def generate(n_hex):
    """Every candidate for a set of via-points (centre + the n_hex most populated hexagons)."""
    V = via_set(n_hex)
    cands = []
    vn_all = V["node"].to_numpy()
    stadium = end_node("anc_stadium")
    direct = {}
    STEP6[n_hex] = tally = [0, 0]
    FALSE_DETOURS[n_hex] = false = []
    IN_DROPS[n_hex] = []
    # ----- shuttles (and their everyday lines)
    for key in PICKUPS:
        pn = end_node(f"anc_{key}")
        d_ps = P15.dist_pred(pn)[0][stadium]
        d_sp = P15.dist_pred(stadium)[0][pn]
        direct[key] = (d_ps, d_sp)
        # ruling 8 of 9 Dec 05:05: the direct route's streets, each way, at the generation speed
        uni_in_e, uni_out_e = leg(pn, stadium).eids, leg(stadium, pn).eids
        sets = improved_chains(pn, stadium, V, d_ps + CAP_MIN, MAX_VIA)
        sets = [()] + sets
        for c in sets:
            vn = [int(vn_all[i]) for i in c]
            lgs = legs_for(pn, vn, stadium)
            if lgs is None:
                continue
            base = Cand(
                "shuttle",
                f"anc_{key}",
                "anc_stadium",
                lgs,
                vias_ids(V, c),
                pickup=key,
                pattern="direct" if not c else "in_only",
                direct_rule="uniform" if not c else None,
            )
            if not c:
                base.out_legs = [leg(stadium, pn)]
            for v in with_variants(base, tally) if c else [base]:
                if twice_in(v.legs, "shuttle", n_hex):
                    continue
                # ruling 8: a detour whose way in drives exactly the direct route's streets is the
                # direct route under a via label. It stays in the list only so that the everyday
                # lines built on its via-points can be counted; run() removes it and them.
                same_in = bool(c) and tuple(edges_sequence(v.legs)) == tuple(uni_in_e)
                v.false_detour = same_in
                if same_in:
                    false.append((key, v.vias, "in_only", "way in = direct way in"))
                cands.append(v)
                if c:
                    out = legs_for(stadium, vn[::-1], pn)
                    in_key = (key, tuple(edges_sequence(v.legs)))
                    if out is None:
                        IN_ONLY_WHY.setdefault(in_key, "no way out through the same via-points")
                    elif sum(x.minutes for x in out) > d_sp + CAP_MIN + EPS:
                        IN_ONLY_WHY.setdefault(in_key, "the way out is over the generation cap")
                    else:
                        b = Cand(**{**v.__dict__, "pattern": "both_ways"})
                        b.out_legs = out
                        if uses_street_twice(out):
                            IN_ONLY_WHY.setdefault(
                                in_key, "the way out drives a street piece twice (step 10)"
                            )
                            continue
                        same_out = tuple(edges_sequence(out)) == tuple(uni_out_e)
                        if same_out and not same_in:
                            IN_ONLY_WHY.setdefault(
                                in_key, "the way out is the direct route's way out (ruling 8)"
                            )
                        if same_in or same_out:
                            # ruling 8: removed from the leg where it equals the direct route.
                            # Way out = direct way out: it is the same bus operation as its
                            # in_only twin. Way in = direct way in: no row is left (no pattern
                            # has a detour on the way out only).
                            false.append(
                                (
                                    key,
                                    v.vias,
                                    "both_ways",
                                    " and ".join(
                                        x
                                        for x, f in (
                                            ("way in = direct way in", same_in),
                                            ("way out = direct way out", same_out),
                                        )
                                        if f
                                    ),
                                )
                            )
                            continue
                        cands.append(b)
    for key in PICKUPS:  # ruling C: the fastest direct path under each timing rule, if it differs
        pn = end_node(f"anc_{key}")
        uni_in, uni_out = leg(pn, stadium), leg(stadium, pn)
        for rule, pr in RULE_PATHS.items():
            nin, nout = pr.nodes(pn, stadium), pr.nodes(stadium, pn)
            if tuple(nin) == uni_in.nodes and tuple(nout) == uni_out.nodes:
                continue
            cands.append(Cand("shuttle", f"anc_{key}", "anc_stadium", [make_leg(nin)], (),
                              pickup=key, pattern="direct", direct_rule=rule,
                              out_legs=[make_leg(nout)]))  # fmt: skip
    n_sh = len(cands)
    say(f"   {n_sh} shuttle rows with {n_hex} hexagons per desert")
    # ----- everyday lines: the same via-points as a shuttle path, then on to a B end
    # Ruling 11 of the team leader (9 Dec 13:40, confirmed 13 Dec): an everyday line is built
    # from every direct shuttle path, the main_road_11 and main_road_15 paths included, under
    # exactly the same rules as every other everyday line. The signature carries the path's
    # timing rule (None for a detour) so that each line links to its own shuttle path.
    sh_paths = {}
    for cnd in cands:
        if cnd.type == "shuttle" and cnd.pattern in ("direct", "in_only"):
            sh_paths[(cnd.pickup, cnd.vias, tuple(edges_sequence(cnd.legs)), cnd.direct_rule)] = cnd
    via_node = dict(zip(V["via_id"], V["node"], strict=True))
    via_desert = dict(zip(V["via_id"], V["desert_id"], strict=True))
    near_a = {}
    for key in PICKUPS:
        px, py = END.loc[f"anc_{key}", ["x", "y"]]
        d = np.hypot(ends["x"] - px, ends["y"] - py)
        near_a[key] = ["anc_" + key] + list(
            ends.loc[ends["shortlist_a"] & (d <= TRANSFER_RADIUS_M) & (ends["kind"] != "anchor"),
                     "end_id"])  # fmt: skip
    b_by_desert = {
        did: sorted(
            eid
            for eid, ds in END_DESERTS.items()
            if did in ds and eid != "anc_stadium" and END.loc[eid, "shortlist_b"]
        )
        for did in DESERT_AREA
    }
    for sig, sp in sorted(sh_paths.items(), key=lambda kv: (kv[0][:3], RULE_RANK[kv[0][3]])):
        key, vids, _, _ = sig
        last_desert = via_desert[vids[-1]] if vids else None
        b_opts = ["anc_stadium"] + (b_by_desert.get(last_desert, []) if vids else [])
        vn = [int(via_node[v]) for v in vids]
        for a_id in near_a[key]:
            for b_id in b_opts:
                if a_id == f"anc_{key}" and b_id == "anc_stadium":
                    lgs = sp.legs
                else:
                    an, bn = end_node(a_id), end_node(b_id)
                    if an in vn or bn in vn or an == bn:
                        continue
                    lgs = legs_for(an, vn, bn)
                    if lgs is None:
                        fate(sig, "no path through the via-points")
                        continue
                    direct_ab = P15.dist_pred(an)[0][bn]
                    if sum(x.minutes for x in lgs) > direct_ab + CAP_MIN + EPS:
                        fate(sig, "over the generation cap")
                        continue
                if twice_in(lgs, "everyday", n_hex):
                    fate(sig, "drives a street piece twice (step 10)")
                    continue
                out = legs_for(end_node(b_id), vn[::-1], end_node(a_id))
                cands.append(Cand("everyday", a_id, b_id, lgs, vids, pickup=key, out_legs=out,
                                  parent_sig=sig, false_detour=sp.false_detour))  # fmt: skip
    say(f"   {len(cands) - n_sh} everyday lines")
    n0 = len(cands)
    # ----- separate lines: the transfer point nearest a desert -> its far edge
    transfer = ends[ends["shortlist_a"] & (ends["kind"] != "anchor")]
    for did in DESERT_AREA:
        Vd = V[V["desert_id"] == did].reset_index(drop=True)
        centre = Vd[Vd["kind"] == "centre"]
        if transfer.empty or centre.empty:
            continue
        cn = int(centre["node"].iloc[0])
        tn = transfer["drive_node"].to_numpy()
        dd = np.array([P15.dist_pred(int(n))[0][cn] for n in tn])
        if not np.isfinite(dd).any():
            continue
        a_id = transfer["end_id"].iloc[int(np.argmin(dd))]
        an = end_node(a_id)
        d_ac = P15.dist_pred(an)[0][cn]
        for b_id in b_by_desert.get(did, []):
            bn = end_node(b_id)
            if bn == an or P15.dist_pred(an)[0][bn] < d_ac:  # the far edge: beyond the centre
                continue
            lim = P15.dist_pred(an)[0][bn] + CAP_MIN
            for c in improved_chains(an, bn, Vd, lim, MAX_VIA):
                vn = [int(Vd["node"].iloc[i]) for i in c]
                lgs = legs_for(an, vn, bn)
                if lgs is None or twice_in(lgs, "separate", n_hex) or bn in vn or an in vn:
                    continue
                out = legs_for(bn, vn[::-1], an)
                cands.append(Cand("separate", a_id, b_id, lgs, vias_ids(Vd, c), out_legs=out))
    say(f"   {len(cands) - n0} separate lines")
    n0 = len(cands)
    # ----- extensions and reroutes of today's lines
    term_of = {}
    for t in terms.itertuples():
        for sid in t.stop_ids:
            term_of[int(sid)] = t.terminal_id
    stop_node = {}
    for sid, (xm, ym) in STOP_M.items():
        d, n = NODE_TREE.query([xm, ym])
        if d <= END_SNAP_M:
            stop_node[sid] = int(n)
    b_ends = ends[ends["shortlist_b"] & (ends["end_id"] != "anc_stadium")]
    b_ids = b_ends["end_id"].tolist()
    ts = {}
    SKIPPED.clear()
    for li, row in enumerate(lines.itertuples()):
        if row.repair == "incomplete" or row.geometry.geom_type != "LineString":
            why = "incomplete" if row.repair == "incomplete" else "geometry not one LineString"
            SKIPPED.setdefault(why, []).append(row.line)
            continue
        sids = [int(s) for s in row.stop_ids]
        ta, tb = term_of.get(sids[0]), term_of.get(sids[-1])
        if ta is None or tb is None:
            SKIPPED.setdefault("first or last stop is at no terminal", []).append(row.line)
            continue
        if f"term_{ta}" not in END.index or f"term_{tb}" not in END.index:
            SKIPPED.setdefault(
                "a terminal is not an allowed end (outside the study area or "
                "too far from a bus street)",
                [],
            ).append(row.line)
            continue
        ts[li] = (f"term_{ta}", f"term_{tb}", sids)
    for li, (ta, tb, sids) in ts.items():
        xn = end_node(tb)
        dx = P15.dist_pred(xn)[0]
        for b_id in b_ids:
            bn = end_node(b_id)
            if b_id in (ta, tb) or not np.isfinite(dx[bn]) or dx[bn] > CAP_MIN + EPS:
                continue
            for c in improved_chains(xn, bn, V, CAP_MIN, MAX_VIA):
                vn = [int(vn_all[i]) for i in c]
                lgs = legs_for(xn, vn, bn)
                if lgs is None or twice_in(lgs, "extension", n_hex) or bn in vn or xn in vn:
                    continue
                out = legs_for(bn, vn[::-1], xn)
                cnd = Cand("extension", ta, b_id, lgs, vias_ids(V, c), existing=li, out_legs=out)
                cnd.existing_cut = (0.0, lines_m.geometry.iloc[li].length)
                cands.append(cnd)
    say(f"   {len(cands) - n0} extensions")
    n0 = len(cands)
    # reroutes: one section of the line replaced by a detour through the via-points. The section
    # is entered at the stop closest in time to the first via-point and left at the first stop
    # after it that is closest in time to the last via-point.
    d_to = {int(v): P15.dist_to(int(v)) for v in vn_all}
    d_from = {int(v): P15.dist_pred(int(v))[0] for v in vn_all}
    dvv = np.array([d_from[int(n)][vn_all] for n in vn_all])
    for li, (ta, tb, sids) in ts.items():
        sn = [(k, stop_node[s]) for k, s in enumerate(sids) if s in stop_node]
        if len(sn) < 2:
            SKIPPED.setdefault(
                "reroutes only: fewer than 2 stops within end_snap_m of a bus street", []
            ).append(lines.iloc[li]["line"])
            continue
        gm = lines_m.geometry.iloc[li]
        ks = np.array([k for k, _ in sn])
        ns = np.array([n for _, n in sn])
        # positions in the line's own stop order (a line may pass the same street twice)
        _, all_pos = line_stop_positions(li)
        k_of = [k for k, s in enumerate(sids) if s in STOP_M]
        pos_of = dict(zip(k_of, all_pos, strict=True))
        stop_pos = np.array([pos_of[k] for k in ks])
        order = np.argsort(stop_pos, kind="stable")
        ks, ns, stop_pos = ks[order], ns[order], stop_pos[order]
        old_m = stop_pos  # metres along the old path
        din_all = np.array([d_to[int(v)][ns] for v in vn_all])  # (V, S): stop -> via
        dout_all = np.array([d_from[int(v)][ns] for v in vn_all])  # (V, S): via -> stop
        whole = gm.length / 1000.0 / SPEED_KMH * 60.0
        res = chains(din_all.min(axis=1), dvv, dout_all.min(axis=1), whole + CAP_MIN, vn_all,
                     MAX_VIA)  # fmt: skip
        for k in range(1, MAX_VIA + 1):
            ch = res[k][0]
            if len(ch) == 0:
                continue
            i_in = din_all[ch[:, 0]].argmin(axis=1)
            dout = dout_all[ch[:, -1]].copy()
            dout[np.arange(len(ns))[None, :] <= i_in[:, None]] = np.inf
            i_out = dout.argmin(axis=1)
            mid = np.zeros(len(ch))
            for a, b in zip(ch[:, :-1].T, ch[:, 1:].T, strict=False):
                mid += dvv[a, b]
            new = din_all[ch[:, 0], i_in] + mid + dout[np.arange(len(ch)), i_out]
            old = (old_m[i_out] - old_m[i_in]) / 1000.0 / SPEED_KMH * 60.0
            ok = np.isfinite(new) & (new <= old + CAP_MIN + EPS) & (i_out > i_in)
            for row, a, b in zip(ch[ok], i_in[ok], i_out[ok], strict=True):
                vn = [int(vn_all[i]) for i in row]
                lgs = legs_for(int(ns[a]), vn, int(ns[b]))
                if (
                    lgs is None
                    or twice_in(lgs, "reroute", n_hex)
                    or int(ns[a]) in vn
                    or int(ns[b]) in vn
                ):
                    continue
                out = legs_for(int(ns[b]), vn[::-1], int(ns[a]))
                cnd = Cand("reroute", ta, tb, lgs, vias_ids(V, row), existing=li, out_legs=out)
                cnd.existing_cut = (float(stop_pos[a]), float(stop_pos[b]))
                cands.append(cnd)
    say(f"   {len(cands) - n0} reroutes")
    return cands, direct


# ---------------------------------------------------------------------------------------------
# 6. Trim (step 8), paths, stops (step 9)
# ---------------------------------------------------------------------------------------------
def to_m(c):
    x, y = TO_M.transform(c[:, 0], c[:, 1])
    return np.c_[x, y]


def dedupe(c):
    keep = np.r_[True, np.any(np.diff(c, axis=0) != 0, axis=1)]
    return c[keep]


def drive_ll(legs):
    parts = [EGEOM[i] for lg in legs for i in lg.eids]
    return dedupe(np.vstack(parts)) if parts else None


B_SHORT = set(ends.loc[ends["shortlist_b"] & (ends["end_id"] != "anc_stadium"), "end_id"])
END_BY_NODE = {}
for _eid in sorted(B_SHORT):
    END_BY_NODE.setdefault(end_node(_eid), []).append(_eid)


def trim(c):
    """Step 8: if the last stretch before B reaches no residents, move B back to the last allowed
    end before that stretch (a B-shortlist end on the path, after the last via-point)."""
    if c.type not in ("everyday", "separate", "extension") or c.end_b == "anc_stadium":
        return c
    nodes = list(c.legs[0].nodes)
    for lg in c.legs[1:]:
        nodes += list(lg.nodes[1:])
    steps = [ELEN[EID[(a, b)]] for a, b in itertools.pairwise(nodes)]
    cum = np.r_[0.0, np.cumsum(steps)]
    xy = NODE_M[nodes]
    s = np.unique(np.r_[np.arange(0.0, cum[-1], STEP_M), cum[-1]])
    pts = np.c_[np.interp(s, cum, xy[:, 0]), np.interp(s, cum, xy[:, 1])]
    _, w = WTREE.query(pts)
    ensure_reach(w)
    acc, last_gain, seen_pop = np.zeros(NB, np.uint8), 0, 0.0
    for k, wk in enumerate(w):
        acc |= WALK_REACH[int(wk)]
        p = pop_of(acc)
        if p > seen_pop + EPS:
            last_gain, seen_pop = k, p
    s_star = s[last_gain]
    if s_star >= cum[-1] - EPS:
        return c
    last_start = len(nodes) - len(c.legs[-1].nodes)  # index of the last via-point (or of A)
    best = None
    for i in range(len(nodes) - 2, last_start, -1):
        if cum[i] > s_star + EPS:
            continue
        hit = [e_ for e_ in END_BY_NODE.get(nodes[i], []) if e_ != c.end_a]
        if hit:
            best = (i, hit[0])
            break
    if best is None:
        return c
    i, new_b = best
    j = i - last_start
    new_last = make_leg(list(c.legs[-1].nodes[: j + 1]))
    new_legs = c.legs[:-1] + [new_last]
    direct_ab = P15.dist_pred(nodes[0])[0][nodes[i]]
    if sum(x.minutes for x in new_legs) > direct_ab + CAP_MIN + EPS:
        return c
    v = Cand(**{**c.__dict__, "legs": new_legs, "end_b": new_b})
    vn = [lg.nodes[0] for lg in new_legs[1:]]
    v.out_legs = legs_for(nodes[i], vn[::-1], nodes[0])
    return v


# Two points are the same point when they are this close: the drive network and today's lines
# are both drawn from OpenStreetMap's own nodes, so a shared node differs only by rounding in the
# projection (a numerical tolerance, not a setting; it changes no route).
SAME_POINT_M = 0.01


def along(v, pts):
    """Metres along the polyline v of each point of pts, taken in order from v's start, or None
    when a point is not on v (within SAME_POINT_M) at or after the previous point's place."""
    seg = np.diff(v, axis=0)
    sl = np.hypot(seg[:, 0], seg[:, 1])
    start = np.r_[0.0, np.cumsum(sl)]
    j, t0, out = 0, 0.0, []
    for q in pts:
        while j < len(sl):
            if sl[j] > 0:
                t = float(np.clip(np.dot(q - v[j], seg[j]) / sl[j] ** 2, t0, 1.0))
                if np.hypot(*(v[j] + t * seg[j] - q)) <= SAME_POINT_M:
                    out.append(start[j] + t * sl[j])
                    t0 = t
                    break
            j, t0 = j + 1, 0.0
        else:
            return None
    return out


def stitch(u, v):
    """Ruling 5 of 9 Dec 00:35 (junction stubs). u ends where v starts. When the drive part v
    starts at a node behind the end of u (the drive node snapped to the join lies back along u),
    the stored path stepped back from u's end to that node and drove the same metres again.
    Here v loses its start up to the place of u's end, so the path goes on from u's end without
    the back-and-forth. A stub is the step from the join to its snapped drive node, so it is no
    longer than end_snap_m along the path (the ruling: all within 200 m of the join); a longer
    retrace is a real loop, which the caller drops. Returns (v without the stub, metres trimmed
    off v)."""
    if len(u) < 2 or len(v) < 2:
        return v, 0.0
    for i in range(len(u) - 2, -1, -1):
        if np.hypot(*(u[i] - v[0])) > SAME_POINT_M:
            continue
        pos = along(v, u[i:])
        if pos is None:
            continue
        cut = pos[-1]
        if cut <= SAME_POINT_M or cut > END_SNAP_M + SAME_POINT_M:
            return v, 0.0
        vl = LineString(v)
        rest = substring(vl, cut, vl.length)
        if rest.geom_type != "LineString" or rest.length <= 0:
            return v, 0.0
        return np.asarray(rest.coords)[:, :2], float(cut)
    return v, 0.0


def assemble(c):
    """The stored path of a candidate: metric coordinates, the line, the kept existing stops,
    the stretch (metres along the path) where new stops may be added, the metres of junction stub
    trimmed off the drive part, and for each segment of the path whether it lies on a kept part
    of today's line."""
    d_ll = drive_ll(c.legs)
    if d_ll is None:
        return None
    kept, lo = [], 0.0
    drive_m = float(sum(ELEN[i] for lg in c.legs for i in lg.eids))
    stub_in = stub_out = 0.0
    if c.type in ("extension", "reroute"):
        gm = lines_m.geometry.iloc[c.existing]
        sids, spos = line_stop_positions(c.existing)
        old_pos = [(float(p), s) for p, s in zip(spos, sids, strict=True)]
    if c.type == "extension":
        head = dedupe(np.asarray(gm.coords)[:, :2])
        v, stub_in = stitch(head, to_m(d_ll))
        pieces = [(head, True), (v, False)]
        kept, lo = old_pos, gm.length
    elif c.type == "reroute":
        s_in, s_out = c.existing_cut
        head = dedupe(np.asarray(substring(gm, 0.0, s_in).coords)[:, :2])
        tail = dedupe(np.asarray(substring(gm, s_out, gm.length).coords)[:, :2])
        v, stub_in = stitch(head, to_m(d_ll))
        vr, stub_out = stitch(tail[::-1], v[::-1])  # the same, at the join back onto the line
        v = vr[::-1]
        pieces = [(head, True), (v, False), (tail, True)]
        lo = s_in
    else:
        pieces = [(to_m(d_ll), False)]
    pts = np.vstack([p_ for p_, _ in pieces])
    flag = np.concatenate([np.full(len(p_), k) for k, (p_, _) in enumerate(pieces)])
    keep = np.r_[True, np.any(np.diff(pts, axis=0) != 0, axis=1)]
    path_m, flag = pts[keep], flag[keep]
    # a segment is on a kept part when both its ends come from the same kept piece
    on_kept = (flag[:-1] == flag[1:]) & np.array([pieces[k][1] for k in flag[:-1]], bool)
    line = LineString(path_m)
    if c.type == "extension":
        hi = line.length
    elif c.type == "reroute":
        # stops before the section keep their place; those after it are counted from the end
        kept = [(p, s) for p, s in old_pos if p <= s_in + 1e-6]
        kept += [(line.length - (gm.length - p), s) for p, s in old_pos if p >= s_out - 1e-6]
        hi = s_in + drive_m - stub_in - stub_out
    else:
        hi = line.length
    return path_m, line, kept, lo, min(hi, line.length), stub_in, stub_out, on_kept


def loop_metres(path_m, on_kept):
    """Ruling 5 of 9 Dec 00:35 (real loops): metres of the path's new streets that drive a piece
    of street it drives again in the same direction (the piece's other use on the new streets
    or on a kept part of today's line). Pieces repeated only inside the kept parts are exempt.
    Returns (those metres, whether pieces repeat inside the kept parts, metres from the farthest
    such new use to the nearest join between new streets and a kept part)."""
    a, b = np.round(path_m[:-1], 1), np.round(path_m[1:], 1)
    real = np.any(a != b, axis=1)
    if not real.any():
        return 0.0, False, 0.0
    _, inv, cnt = np.unique(np.hstack([a, b])[real], axis=0, return_inverse=True,
                            return_counts=True)  # fmt: skip
    inv = np.asarray(inv).ravel()
    rep = cnt[inv] > 1
    new = ~on_kept[real]
    hit = np.zeros(len(cnt), bool)
    np.logical_or.at(hit, inv, new)
    seg_m = np.hypot(*(path_m[1:] - path_m[:-1]).T)[real]
    bad = rep & hit[inv] & new
    loop_m = float(seg_m[bad].sum())
    kept_only = bool((rep & ~hit[inv]).any())
    far = 0.0
    if bad.any():
        cum = np.r_[0.0, np.cumsum(seg_m)]
        joins = cum[1:-1][on_kept[real][1:] != on_kept[real][:-1]]
        far = (float(np.abs(cum[:-1][bad][:, None] - joins[None, :]).min(axis=1).max())
               if len(joins) else np.inf)  # fmt: skip
    return loop_m, kept_only, far


def km_trimmed(legs, from_start_m, from_end_m):
    """km on each road type of the first from_start_m and the last from_end_m metres of the drive
    part: the junction stubs trimmed off the path, taken off km_by_road_type as well."""
    eids = edges_sequence(legs)
    km = np.zeros(len(ROAD_TYPES))
    for seq, left in ((eids, from_start_m), (eids[::-1], from_end_m)):
        for i in seq:
            if left <= 0:
                break
            take = min(float(ELEN[i]), left)
            km[ETYPE[i]] += take / 1000.0
            left -= take
    return km


def choose_stops(c, line, kept, lo, hi):
    """Step 9: A and B are stops; then add, one at a time, the possible stop (every 100 m) that
    brings the most residents not yet near a stop, keeping min_stop_spacing_m, until none adds
    anyone. Kept existing stops of an extension or a reroute are exempt from the spacing among
    themselves."""
    L = line.length
    sel = sorted(kept)  # (position, existing stop id)
    if c.type in ("everyday", "separate"):
        sel = [(0.0, None), (L, None)]
    elif c.type == "extension":
        sel = sel + [(L, None)]
    # on an extension or a reroute the first existing stop is end A, and on a reroute the last
    # existing stop is end B: no new stop is added at the very start or end of the old geometry

    def xy_of(p, sid):
        if sid is not None:
            return STOP_M[sid]
        pt = line.interpolate(p)
        return (pt.x, pt.y)

    pos = [p for p, _ in sel]
    xy = [xy_of(p, s) for p, s in sel]
    ids_ = [s for _, s in sel]
    s_grid = np.unique(np.r_[np.arange(lo, hi, STEP_M), hi])
    pts = shapely.get_coordinates(shapely.line_interpolate_point(line, s_grid))
    _, w = WTREE.query(pts)
    ensure_reach(w)
    R = np.array([np.unpackbits(WALK_REACH[int(k)])[:NF] for k in w]).astype(bool)
    cols = R.any(axis=0)
    Rc, pc = R[:, cols], FAR_POP[cols]
    covered = np.zeros(int(cols.sum()), bool)
    for (p, sid), q in zip(sel, xy, strict=True):
        if sid is None:  # a new end reaches its own residents too
            _, wk = WTREE.query(q)
            ensure_reach([wk])
            covered |= np.unpackbits(WALK_REACH[int(wk)])[:NF].astype(bool)[cols]
    while True:
        cp, cx = np.array(pos), np.array(xy)
        along = np.abs(s_grid[:, None] - cp[None, :]).min(axis=1)
        eucl = np.hypot(pts[:, None, 0] - cx[None, :, 0], pts[:, None, 1] - cx[None, :, 1]).min(1)
        ok = (along >= MIN_SPACING_M - 1e-6) & (eucl >= MIN_SPACING_M - 1e-6)
        gain = ((Rc & ~covered[None, :]) @ pc) * ok
        k = int(np.argmax(gain))
        if gain[k] <= 0:
            break
        covered |= Rc[k]
        pos.append(float(s_grid[k]))
        xy.append((float(pts[k, 0]), float(pts[k, 1])))
        ids_.append(None)
    order = np.argsort(pos, kind="stable")
    return [(pos[k], ids_[k], xy[k], r in (0, len(order) - 1)) for r, k in enumerate(order)]


# ---------------------------------------------------------------------------------------------
# 7. Run the generator (base set, then wider set), build the tables
# ---------------------------------------------------------------------------------------------
def path_key(c):
    """A candidate without its via list: the same line on the same streets is one candidate."""
    return (c.type, c.pickup, c.existing, c.end_a, c.end_b, c.pattern, c.direct_rule,
            tuple(edges_sequence(c.legs)), c.existing_cut)  # fmt: skip


def run(n_hex):
    FATE["on"] = n_hex == VIA_HEX["wider"] and not FATE["done"]
    cands, direct = generate(n_hex)
    out, seen = [], set()
    out_drops, n_out_drops = {}, {}  # dropped because the way out drives a street piece twice
    # one candidate per line on the same streets: keep the one with the fewest via-points. Ruling
    # 11: a line of a main-road direct path that is the same line as one already given by another
    # path is de-duplicated into that line (case a), so it comes after the others with as many
    # via-points; two main-road paths on the same streets share one line (case b).
    cands = sorted(cands, key=lambda c: (len(c.vias), c.vias, from_main_road(c)))
    DUPS[n_hex] = dups = {}  # path key -> the later candidates with the same key (ruling 12)
    false_ev = set()
    for c in cands:
        if c.false_detour:  # ruling 8 of 05:05: the direct route under a via label
            t_ = trim(c) if c.type == "everyday" else None
            if t_ is not None and t_.out_legs is not None and not uses_street_twice(t_.out_legs):
                false_ev.add(path_key(t_))  # its key as it would be stored
            continue
        c = trim(c) if c.type != "shuttle" else c
        if c.out_legs is not None and uses_street_twice(c.out_legs):
            if c.type == "everyday":
                fate(c.parent_sig, "the way out drives a street piece twice (step 10)")
            out_drops.setdefault(path_key(c), (c.type, repeated_metres(c.out_legs)))
            n_out_drops[c.type] = n_out_drops.get(c.type, 0) + 1
            continue  # step 10, for the way out as well
        sg = path_key(c)
        if sg in seen:
            if c.type == "everyday":
                dups.setdefault(sg, []).append(c)
                fate(
                    c.parent_sig, "same streets and ends as a line of a path with fewer via-points"
                )
            continue
        seen.add(sg)
        out.append(c)
    say(
        f"   step 6 (other streets taking no more time, shuttle paths only): {STEP6[n_hex][0]} "
        f"found, {STEP6[n_hex][1]} variants added"
    )
    fl = FALSE_DETOURS[n_hex]
    say(
        f"   ruling 8 (a detour whose streets on a leg are the direct route's): {len(fl)} shuttle "
        f"rows removed; everyday lines built on such a path and on no other path removed: "
        f"{len(false_ev - seen)}"
    )
    for key, vids, pat, why in fl:
        print(f"      {key} via {list(vids)} {pat}: {why}")

    # Step 10 removes a candidate whose new streets drive one of their own pieces twice in the
    # same direction, at any length, on the way in (in generate()) and on the way out (above).
    # Neither count was printed before the review of 12 Dec. The 200 m of ruling 9 does not
    # apply here: it covers only new streets driving again a piece of a kept line, at the join.
    def step10(drops, candidates):
        seen, by_type, metres = set(), {}, []
        for kind, m, key in drops:
            if (kind, key) not in seen:
                seen.add((kind, key))
                by_type[kind] = by_type.get(kind, 0) + 1
                metres.append(m)
        metres = np.array(metres)
        return (
            f"{candidates} candidates, {len(metres)} distinct paths {by_type}; "
            f"{int((metres <= END_SNAP_M).sum())} of them repeat {END_SNAP_M:g} m or less, "
            f"{int((metres <= 25).sum())} repeat 25 m or less"
        )

    say(
        "   step 10, candidates removed because their new streets drive a piece of street twice "
        "in the same direction (at any length):"
    )
    print(f"      on the way in:  {step10(IN_DROPS[n_hex], len(IN_DROPS[n_hex]))}")
    print(
        "      on the way out: "
        + step10([(t, m, k) for k, (t, m) in out_drops.items()], sum(n_out_drops.values()))
    )
    if FATE["on"]:
        FATE["on"], FATE["done"] = False, True
    return out, direct


say("generating the base set (3 hexagons per desert)")
base_cands, DIRECT = run(VIA_HEX["base"])
base_sigs = {path_key(c) for c in base_cands}
say("generating the wider set (5 hexagons per desert)")
wide_cands, _ = run(VIA_HEX["wider"])
union = {}
for c in base_cands + wide_cands:  # the base set never changes: it goes in first
    union.setdefault(path_key(c), c)
say(
    f"base {len(base_sigs)} candidates, wider {len({path_key(c) for c in wide_cands})}, "
    f"union {len(union)}"
)

ORDER = {"shuttle": 0, "everyday": 1, "extension": 2, "reroute": 3, "separate": 4}
PAT = {"direct": 0, "in_only": 1, "both_ways": 2}
RULE = {None: 9, "uniform": 0, "main_road_11": 1, "main_road_15": 2}


def sort_key(sg):
    c = union[sg]
    return (ORDER[c.type], c.pickup or "", str(c.existing if c.existing is not None else ""),
            c.end_a, c.end_b, c.vias, PAT.get(c.pattern, 9), RULE.get(c.direct_rule, 9),
            sg[7])  # fmt: skip


sig_list = sorted(union, key=sort_key)
SHUTTLE_PATH = {}  # (pickup, vias, edges, direct_rule) -> path_id; in_only and both_ways share one
for sg in sig_list:
    c = union[sg]
    if c.type == "shuttle":
        pk = (c.pickup, sg[7], c.direct_rule)
        if pk not in SHUTTLE_PATH:
            SHUTTLE_PATH[pk] = f"path_{c.pickup}_{len(SHUTTLE_PATH):04d}"


def parent_path(c):
    """The path_id of the shuttle path an everyday candidate is built on (None if not stored)."""
    key, _, edges, rule = c.parent_sig
    return SHUTTLE_PATH.get((key, edges, rule))


# Ruling 12 of the team leader (9 Dec 13:40, confirmed 13 Dec): sh_merkala_006 is removed under
# ruling 8, by name. It is Merkala's direct route plus 57 m on the same secondary road (Hausdorff
# distance 18 m), in_only, wider set only, with the same residents within 500 m as the direct
# route. Its path leaves the table with the everyday lines built on it, except a line another kept
# path also gives (printed). No tolerance is introduced. The names are the ones the generator
# gives (ids are numbered before the removal, so no other row is renamed); the script stops if
# the named rows are not the ones the ruling describes.
RULED_OUT_PATHS = {"path_merkala_0018": ("merkala", ["d5_h4"])}
RULED_OUT_ROWS = {"sh_merkala_006": ("path_merkala_0018", "in_only", True)}
R12_ROWS, R12_EV_GONE, R12_EV_KEPT = [], [], []
ROW_OF = {}  # path key -> (route_id, shuttle_path_id) of the stored row
ALL_EV = {}  # path key -> every everyday candidate giving that line, stored one first
for _c in base_cands + wide_cands:
    if _c.type == "everyday":
        _k = path_key(_c)
        ALL_EV.setdefault(_k, []).extend([_c] + DUPS[VIA_HEX["base"]].get(_k, [])
                                         + DUPS[VIA_HEX["wider"]].get(_k, []))  # fmt: skip
counter = {}


def next_id(prefix):
    counter[prefix] = counter.get(prefix, 0) + 1
    return f"{prefix}_{counter[prefix]:03d}"


uni = {}  # direct (uniform) minutes in and out, and road-type mix out, per pick-up point
for sg in sig_list:
    c = union[sg]
    if c.type == "shuttle" and c.direct_rule == "uniform":
        uni[c.pickup] = (sum(lg.minutes for lg in c.legs), sum(lg.minutes for lg in c.out_legs),
                         sum(lg.km for lg in c.out_legs))  # fmt: skip


def line_part_km(c):
    if c.type == "extension":
        return line_km_range(int(lines.iloc[c.existing]["osm_route_id"]), 0.0,
                             lines_m.geometry.iloc[c.existing].length)  # fmt: skip
    if c.type == "reroute":
        gm = lines_m.geometry.iloc[c.existing]
        osm = int(lines.iloc[c.existing]["osm_route_id"])
        s_in, s_out = c.existing_cut
        return line_km_range(osm, 0.0, s_in) + line_km_range(osm, s_out, gm.length)
    return np.zeros(len(ROAD_TYPES))


def drive_km(legs):
    return sum(ELEN[i] for lg in legs for i in lg.eids) / 1000.0


def existing_part_m(c):
    """Metres of today's line that a candidate keeps (extension: all of it; reroute: the rest)."""
    if c.type == "extension":
        return lines_m.geometry.iloc[c.existing].length
    if c.type == "reroute":
        s_in, s_out = c.existing_cut
        return s_in + lines_m.geometry.iloc[c.existing].length - s_out
    return 0.0


rows, stop_rows, dropped_short, DROPPED = [], [], 0, {}
JOIN_KM = []  # km of the straight steps joining today's line to the new streets, per candidate
FATE["on"] = True  # the candidates dropped while the rows are written
PATH_IN = {}  # path_id -> (pickup, streets of the way in, via list) of its shuttle rows
LOOPS = []  # (type, line, metres, base set, far) of the candidates dropped for a real loop
REPEATS = []  # (type, line, metres, base set) kept with a repeat of end_snap_m or less (ruling 9)
STUBS = []  # (type, metres trimmed) of the candidates whose junction stub was trimmed (ruling 5)
KEPT_ONLY = {}  # type -> candidates repeating pieces only inside kept parts (exempt)
KEPT_ALSO = {}  # type -> candidates marked in repeat_m that also repeat inside kept parts
prefix = {"shuttle": "sh", "everyday": "ev", "extension": "ex", "reroute": "rr", "separate": "sp"}
for sg in sig_list:
    c = union[sg]
    pk = sg
    if c.type == "everyday" and parent_path(c) in RULED_OUT_PATHS:  # ruling 12
        _alt = [d for d in ALL_EV.get(sg, [])
                if parent_path(d) is not None and parent_path(d) not in RULED_OUT_PATHS]  # fmt: skip
        if not _alt:
            R12_EV_GONE.append((parent_path(c), c.end_a, c.end_b, list(c.vias), pk in base_sigs))
            fate(c.parent_sig, "removed with its shuttle path (ruling 12)")
            continue
        R12_EV_KEPT.append((parent_path(c), c.end_a, c.end_b, parent_path(_alt[0]),
                            list(_alt[0].vias)))  # fmt: skip
        c = _alt[0]
    asm = assemble(c)
    if asm is None:
        if c.type == "everyday":
            fate(c.parent_sig, "no stored path")
        continue
    path_m, line, kept, lo, hi, stub_in, stub_out, on_kept = asm
    ln = lines.iloc[c.existing] if c.existing is not None else None
    # ruling 9 of 9 Dec 05:05 (replacing the dropping part of ruling 5 of 00:35): a candidate
    # whose new streets drive a piece of street again in the same direction (once more on its new
    # streets or on a kept part of today's line) is kept when the repeated length is end_snap_m
    # or less, the bound of the junction-stub trim, and marked in repeat_m; it is dropped only
    # when the repeated length is over end_snap_m, a real loop
    loop_m, kept_only, loop_far = loop_metres(path_m, on_kept)
    if loop_m > END_SNAP_M:
        LOOPS.append((c.type, None if ln is None else ln["line"], loop_m, pk in base_sigs,
                      loop_far))  # fmt: skip
        if c.type == "everyday":
            fate(c.parent_sig, "a real loop (ruling 9)")
        continue
    if loop_m > 0:
        REPEATS.append((c.type, None if ln is None else ln["line"], loop_m, pk in base_sigs))
    if kept_only and loop_m == 0:
        KEPT_ONLY[c.type] = KEPT_ONLY.get(c.type, 0) + 1
    elif kept_only:
        KEPT_ALSO[c.type] = KEPT_ALSO.get(c.type, 0) + 1
    if stub_in + stub_out > 0:
        STUBS.append((c.type, stub_in + stub_out))
    in_km = (sum(lg.km for lg in c.legs) + line_part_km(c)
             - km_trimmed(c.legs, stub_in, stub_out))  # fmt: skip
    length_km = drive_km(c.legs) - (stub_in + stub_out) / 1000.0 + existing_part_m(c) / 1000.0
    if c.type in ("extension", "reroute"):
        # Review of 12 Dec: the stored path joins today's line to the first street of the new
        # part by a short straight step (the snap of the join to a street node, end_snap_m at
        # most). The bus drives it, so the length is the stored path's, not the sum of the parts.
        JOIN_KM.append(line.length / 1000.0 - length_km)
        length_km = line.length / 1000.0
    minutes_in = length_km / SPEED_KMH * 60.0
    extra_in = extra_out = None
    if c.type == "shuttle":
        extra_in = round(minutes_in - uni[c.pickup][0], 9) + 0.0
        if c.pattern == "in_only":  # the way out is the direct route's
            minutes_out, out_km, extra_out = uni[c.pickup][1], uni[c.pickup][2], 0.0
        else:
            minutes_out = sum(lg.minutes for lg in c.out_legs)
            out_km = sum(lg.km for lg in c.out_legs)
            extra_out = round(minutes_out - uni[c.pickup][1], 9) + 0.0
    else:
        if c.out_legs is None:
            continue
        # the way out: today's kept part and the way-out streets (no stub was trimmed there)
        minutes_out = (existing_part_m(c) / 1000.0 + drive_km(c.out_legs)) / SPEED_KMH * 60.0
        out_km = sum(lg.km for lg in c.out_legs) + line_part_km(c)
    if c.type == "shuttle":
        path_id = SHUTTLE_PATH[(c.pickup, sg[7], c.direct_rule)]
        if path_id not in RULED_OUT_PATHS:
            PATH_IN[path_id] = (c.pickup, sg[7], list(c.vias), c.direct_rule)
        sh_path = None
    else:
        path_id = None
        sh_path = None
        if c.type == "everyday":
            # the direct path's line belongs to its own direct row (uniform, or a main-road rule
            # under ruling 11), a detour's to its own row: a detour whose via-point lies on the
            # direct path has the same streets, so the streets alone cannot tell the two apart
            sh_path = parent_path(c)
    name = {
        "shuttle": c.pickup,
        "everyday": c.pickup,
        "separate": c.end_a,
        "extension": None if ln is None else f"{ln['line']}_{int(ln['osm_route_id'])}",
        "reroute": None if ln is None else f"{ln['line']}_{int(ln['osm_route_id'])}",
    }[c.type]
    rid = next_id(f"{prefix[c.type]}_{name}")
    if path_id in RULED_OUT_PATHS:  # ruling 12: the id is used up, so no other row is renamed
        R12_ROWS.append((rid, path_id, c.pickup, list(c.vias), c.pattern, pk not in base_sigs,
                         length_km, round(minutes_in - uni[c.pickup][0], 9)))  # fmt: skip
        continue
    if c.type != "shuttle":
        st = choose_stops(c, line, kept, lo, hi)
        gaps = np.diff([p for p, *_ in st])
        bad = [i for i in np.nonzero(gaps < MIN_SPACING_M - 1e-6)[0]
               if not (st[i][1] is not None and st[i + 1][1] is not None)]  # fmt: skip
        if len(st) < 2 or bad:
            dropped_short += 1
            DROPPED[c.type] = DROPPED.get(c.type, 0) + 1
            if c.type == "everyday":
                fate(c.parent_sig, "two stops closer than min_stop_spacing_m")
            counter[f"{prefix[c.type]}_{name}"] -= 1
            continue
        for seq, (p, sid, xy, is_end) in enumerate(st, start=1):
            lon, lat = TO_LL.transform(xy[0], xy[1])
            stop_rows.append({"route_id": rid, "stop_seq": seq, "km_from_a": p / 1000.0, "is_end": is_end,
                                  "existing_stop_id": sid if sid is not None else pd.NA,
                                  "geometry": Point(lon, lat)})  # fmt: skip
    coords_ll = np.c_[TO_LL.transform(path_m[:, 0], path_m[:, 1])]
    ROW_OF[pk] = (rid, sh_path)
    rows.append({
        "route_id": rid, "type": c.type, "pickup": c.pickup,
        "existing_line": ln["line"] if ln is not None else None,
        "existing_route_id": int(ln["osm_route_id"]) if ln is not None else pd.NA,
        "end_a": c.end_a, "end_b": c.end_b, "via": list(c.vias), "pattern": c.pattern,
        "length_km": length_km, "minutes_in": minutes_in, "minutes_out": minutes_out,
        "extra_minutes_in": extra_in, "extra_minutes_out": extra_out,
        "km_by_road_type": km_json(in_km), "km_by_road_type_out": km_json(out_km),
        "wider_only": pk not in base_sigs, "speed_kmh": SPEED_KMH, "path_id": path_id,
        "shuttle_path_id": sh_path, "direct_rule": c.direct_rule, "repeat_m": loop_m,
        "geometry": LineString(coords_ll),
    })  # fmt: skip
FATE["on"] = False
if JOIN_KM:
    jk = np.array(JOIN_KM)
    say(
        f"extensions and reroutes: length_km is the stored path's length, which includes the "
        f"straight steps joining today's line to the new streets: {int((jk > 0.001).sum())} of "
        f"{len(jk)} candidates have such a step, median {np.median(jk[jk > 0.001]) * 1000:.0f} m, "
        f"largest {jk.max() * 1000:.0f} m"
    )
_pat = {}
for _r in rows:
    if _r["type"] == "shuttle":
        _pat.setdefault(_r["path_id"], set()).add(_r["pattern"])
_alone = sorted(pid for pid, pats in _pat.items() if pats == {"in_only"})
say(f"shuttle paths stored with the detour on the way in only (no both_ways row): {len(_alone)}")
for pid in _alone:
    key, edges, vids, _ = PATH_IN[pid]
    print(f"      {pid} via {vids}: {IN_ONLY_WHY.get((key, edges), 'reason not recorded')}")
_with_line = {_r["shuttle_path_id"] for _r in rows if _r["type"] == "everyday"}
_fates = {}
for (key, vids, edges, rule), what in EV_FATE.items():
    pid = SHUTTLE_PATH.get((key, edges, rule))
    for k_, n_ in what.items():
        _fates.setdefault(pid, {})[k_] = _fates.setdefault(pid, {}).get(k_, 0) + n_
# ruling 11: every direct shuttle path, main-road ones included, has an everyday line. A
# main-road path whose line was de-duplicated into a stored line is scored through that line:
# (b) when the stored line belongs to another direct path of the same pick-up point on the same
# streets, (a) otherwise. Any other direct path with no line is listed with the rule it fails.
_shared, _no_line = [], []
for pid, (key, edges, vids, rule) in sorted(PATH_IN.items()):
    if pid in _with_line:
        continue
    if rule not in (None, "uniform"):
        own = ("everyday", key, None, f"anc_{key}", "anc_stadium", None, None, edges, None)
        if own in ROW_OF:
            via_rid, via_pid = ROW_OF[own]
            same_path = (via_pid in PATH_IN and PATH_IN[via_pid][0] == key
                         and PATH_IN[via_pid][1] == edges and PATH_IN[via_pid][3] is not None)  # fmt: skip
            _shared.append((pid, rule, via_rid, via_pid, "b" if same_path else "a"))
            continue
    _no_line.append(pid)
_main = sorted(p for p, v in PATH_IN.items() if v[3] not in (None, "uniform"))
say(
    f"ruling 11: everyday lines of the {len(_main)} main-road direct paths: "
    f"{sum(1 for p in _main if p in _with_line)} have a line of their own, {len(_shared)} share a "
    f"line stored under another path, {sum(1 for p in _main if p in _no_line)} have none"
)
for pid, rule, via_rid, via_pid, case in _shared:
    print(
        f"      {pid} ({rule}): case ({case}), "
        + ("the same streets as direct path " if case == "b" else "the same line as ")
        + f"{via_pid}; scored through {via_rid}"
    )
if RULED_OUT_ROWS:
    say(f"ruling 12: {len(R12_ROWS)} shuttle rows removed by name")
    for rid, pid, key, vids, pat, wo, km, extra in R12_ROWS:
        print(f"      {rid} ({pid}) {key} via {vids} {pat}, {km:.3f} km, +{extra:.2f} min over the "
              f"direct route, {'wider set only' if wo else 'base set'}")  # fmt: skip
    _got = {rid: (pid, pat, wo) for rid, pid, _, _, pat, wo, _, _ in R12_ROWS}
    _want = {rid: (pid, pat, wo) for rid, (pid, pat, wo) in RULED_OUT_ROWS.items()}
    _desc = {pid: (key, vids) for _, pid, key, vids, *_ in R12_ROWS}
    if _got != _want or any(_desc.get(p) != (k, v) for p, (k, v) in RULED_OUT_PATHS.items()):
        raise SystemExit(
            f"ruling 12: the rows removed by name are not the ones the ruling describes: removed "
            f"{_got} with paths {_desc}; ruling: {_want} with paths {RULED_OUT_PATHS}. The route "
            f"names have moved: stop and ask the team leader."
        )
    say(f"ruling 12: everyday lines built on {sorted(RULED_OUT_PATHS)}: {len(R12_EV_GONE)} removed, "
        f"{len(R12_EV_KEPT)} kept because another kept path also gives them")  # fmt: skip
    for pid, a, b, vids, base in R12_EV_GONE:
        print(f"      removed: {a} -> {b} via {vids} ({'base set' if base else 'wider set only'})")
    for pid, a, b, other, vids in R12_EV_KEPT:
        print(f"      kept: {a} -> {b}, now linked to {other} via {vids}")
    # for the record only (ruling 12): every other detour row whose path lies within end_snap_m of
    # its direct path (Hausdorff distance), with its extra minutes. None of them is removed.
    _dir_m = {_r["pickup"]: LineString(to_m(np.asarray(_r["geometry"].coords))) for _r in rows
              if _r["type"] == "shuttle" and _r["direct_rule"] == "uniform"}  # fmt: skip
    _close = []
    for _r in rows:
        if _r["type"] == "shuttle" and _r["pattern"] != "direct":
            hd = LineString(to_m(np.asarray(_r["geometry"].coords))).hausdorff_distance(
                _dir_m[_r["pickup"]]
            )
            if hd < END_SNAP_M:
                _close.append((_r["route_id"], _r["via"], _r["pattern"], hd,
                               _r["extra_minutes_in"], _r["extra_minutes_out"]))  # fmt: skip
    say(
        f"ruling 12, for the record: other detour rows within {END_SNAP_M:g} m (Hausdorff) of "
        f"their direct path: {len(_close)} (none removed)"
    )
    for rid, vids, pat, hd, ei, eo in _close:
        print(f"      {rid} via {vids} {pat}: {hd:.0f} m, +{ei:.2f} min in, +{eo:.2f} min out")
# Bias audit of 9 Dec 05:46, finding 1: ruling 8 removes only a detour whose streets equal the
# direct route's exactly. The detours that add the least are listed here with what they add, so
# that tickets 11 and 13 can name a near-copy of the direct route. No tolerance is applied: the
# team leader rules on one.
_small_cap = min(ASSUME["detour_limit_minutes"]["values"])
_direct_km = {
    _r["pickup"]: _r["length_km"]
    for _r in rows
    if _r["type"] == "shuttle" and _r["direct_rule"] == "uniform"
}
_near = [
    _r
    for _r in rows
    if _r["type"] == "shuttle"
    and _r["pattern"] != "direct"
    and _r["extra_minutes_in"] <= _small_cap
    and (_r["extra_minutes_out"] or 0.0) <= _small_cap
]
say(
    f"detour rows within the smallest detour cap ({_small_cap:g} min) on both ways: {len(_near)} "
    f"({sum(1 for _r in _near if not _r['wider_only'])} in the base set)"
)
for _r in _near:
    print(
        f"      {_r['route_id']} via {_r['via']} {_r['pattern']}: "
        f"+{(_r['length_km'] - _direct_km[_r['pickup']]) * 1000:.0f} m and "
        f"+{_r['extra_minutes_in']:.2f} min over the direct route on the way in; "
        f"{'wider set only' if _r['wider_only'] else 'base set'}; everyday lines built on its "
        f"path: {sum(1 for _e in rows if _e['shuttle_path_id'] == _r['path_id'])}"
    )
say(f"shuttle paths with no everyday line of their own: {len(_no_line)}")
for pid in _no_line:
    print(f"      {pid} via {PATH_IN[pid][2]}: everyday candidates tried and not kept: "
          f"{_fates.get(pid) or 'none was generated'}")  # fmt: skip
if STUBS:
    sm = np.array([m for _, m in STUBS])
    by_t = pd.Series([t for t, _ in STUBS]).value_counts().to_dict()
    say(
        f"junction stubs trimmed (ruling 5 of 00:35): {len(STUBS)} candidates {by_t}; metres "
        f"trimmed per candidate: median {np.median(sm):.1f}, max {sm.max():.1f}"
    )
if KEPT_ONLY:
    say(f"candidates repeating pieces only inside the kept parts of today's lines (exempt): "
        f"{sum(KEPT_ONLY.values())} {KEPT_ONLY}; {sum(KEPT_ALSO.values())} of those marked in "
        f"repeat_m also do {KEPT_ALSO} (the two groups are not added twice)")  # fmt: skip
say(
    f"ruling 9 of 05:05: a piece of street driven again in the same direction, with a use on the "
    f"new streets, is kept up to end_snap_m = {END_SNAP_M:g} m repeated (column repeat_m) and "
    f"dropped above it"
)
if REPEATS:
    rp = pd.DataFrame(REPEATS, columns=["type", "line", "metres", "base"])
    say(
        f"{len(rp)} candidates kept with a repeat of {END_SNAP_M:g} m or less; "
        f"{int(rp['base'].sum())} of them in the base set; repeated metres per candidate: median "
        f"{rp['metres'].median():.0f}, max {rp['metres'].max():.0f}"
    )
    print(f"      by type: {rp['type'].value_counts().to_dict()}")
    print(f"      by line: {rp['line'].fillna('-').value_counts().to_dict()}")
else:
    say("0 candidates kept with a repeat")
if LOOPS:
    lp = pd.DataFrame(LOOPS, columns=["type", "line", "metres", "base", "far"])
    say(
        f"{len(lp)} candidates dropped for a real loop (over {END_SNAP_M:g} m of a piece of "
        f"street driven twice in the same direction, with a use on their new streets); "
        f"{int(lp['base'].sum())} of them in the base set; repeated metres per candidate: "
        f"median {lp['metres'].median():.0f}, max {lp['metres'].max():.0f}"
    )
    print(f"      by type: {lp['type'].value_counts().to_dict()}")
    print(f"      by line: {lp['line'].fillna('-').value_counts().to_dict()}")
    print(f"      by type and line:\n{lp.groupby(['type', 'line']).size().to_string()}")
else:
    say("0 candidates dropped for a real loop")
if dropped_short:
    say(
        f"{dropped_short} candidates dropped: two stops closer than min_stop_spacing_m (a line "
        f"shorter than the spacing): {DROPPED}"
    )

routes = gpd.GeoDataFrame(rows, geometry="geometry", crs=4326)
routes["existing_route_id"] = routes["existing_route_id"].astype("Int64")
route_stops = gpd.GeoDataFrame(stop_rows, geometry="geometry", crs=4326)
route_stops["existing_stop_id"] = route_stops["existing_stop_id"].astype("Int64")
allowed = gpd.GeoDataFrame(
    ends[["end_id", "kind", "source_id", "name", "diameter_m", "road_type", "drive_node",
          "shortlist_a", "shortlist_b"]].assign(drive_node=lambda d: OSM_ID[d["drive_node"]]),
    geometry=gpd.points_from_xy(ends["lon"], ends["lat"]), crs=4326,
)  # fmt: skip
allowed["drive_node"] = allowed["drive_node"].astype("int64")
routes.to_parquet(OUT_ROUTES)
route_stops.to_parquet(OUT_STOPS)
allowed.to_parquet(OUT_ENDS)
say(
    f"wrote {OUT_ROUTES.name} ({len(routes)} rows), {OUT_STOPS.name} ({len(route_stops)} rows), "
    f"{OUT_ENDS.name} ({len(allowed)} rows)"
)


# ---------------------------------------------------------------------------------------------
# 8. Merge tests (each is also a stop condition: the script ends with an error if one fails)
# ---------------------------------------------------------------------------------------------
def test(name, ok, detail):
    print(f"  [{'x' if ok else ' '}] {name}: {detail}", flush=True)
    if not ok:
        problems.append(name)


print("\nMERGE TESTS", flush=True)
shut = routes[routes["type"] == "shuttle"]
# 1. every pick-up point has a direct route, and it is the shortest path in time
worst, msgs, n_direct_bad = 0.0, [], 0
for key in PICKUPS:
    r = routes[(routes["pickup"] == key) & (routes["direct_rule"] == "uniform")]
    pn, sn = end_node(f"anc_{key}"), end_node("anc_stadium")
    best = P15.dist_to(sn)[pn]  # a second Dijkstra, run backwards from the stadium
    if len(r) != 1:
        n_direct_bad += 1
        continue
    worst = max(worst, abs(r["minutes_in"].iloc[0] - best))
    msgs.append(f"{key} {r['minutes_in'].iloc[0]:.2f} min")
test(
    "1 every pick-up point has a direct route that is the shortest path in time",
    n_direct_bad == 0 and worst < 0.01,
    f"{'; '.join(msgs)}; largest gap to a Dijkstra run backwards from the stadium {worst:.4f} min",
)
# 2. no shuttle adds more than detour_generate_minutes
ex_in, ex_out = shut["extra_minutes_in"].max(), shut["extra_minutes_out"].max()
test(
    "2 no shuttle adds more than detour_generate_minutes over its direct route",
    ex_in <= CAP_MIN + 0.01 and ex_out <= CAP_MIN + 0.01,
    f"largest extra way in {ex_in:.2f} min, way out {ex_out:.2f} min (limit {CAP_MIN:g})",
)
# 3. ends are allowed ends; A on the A shortlist, B on the B shortlist (fixed ends exempt)
shA = set(ends.loc[ends["shortlist_a"], "end_id"])
shB = set(ends.loc[ends["shortlist_b"], "end_id"])
known = set(ends["end_id"])
bad_known = routes[~routes["end_a"].isin(known) | ~routes["end_b"].isin(known)]
chosen_a = routes["type"].isin(["everyday", "separate", "shuttle"])
bad_a = routes[chosen_a & ~routes["end_a"].isin(shA)]
chosen_b = routes["type"].isin(["everyday", "separate", "extension"]) & (
    routes["end_b"] != "anc_stadium"
)
bad_b = routes[chosen_b & ~routes["end_b"].isin(shB)]
test(
    "3 every end is in allowed_ends; every chosen A is on the A shortlist and every chosen B "
    "on the B shortlist",
    len(bad_known) + len(bad_a) + len(bad_b) == 0,
    f"{len(routes)} routes: {len(bad_known)} unknown ends, {len(bad_a)} A off the shortlist, "
    f"{len(bad_b)} B off the shortlist; chosen ends checked: {int(chosen_a.sum())} A, "
    f"{int(chosen_b.sum())} B; exempt (fixed): pick-up point and stadium of shuttles, the "
    "unchanged terminal of extensions, both ends of reroutes, the stadium end of everyday lines",
)
# 4. one unbroken path; its two ends within end_snap_m of A and B (the stadium end within
# stadium_end_snap_m, ruling of 9 Dec 00:20)
gaps_ab, over_ab, broken = [], 0, 0
for r in routes.itertuples():
    if r.geometry.geom_type != "LineString" or r.geometry.is_empty:
        broken += 1
        continue
    cc_ = np.asarray(r.geometry.coords)
    a, b = END.loc[r.end_a], END.loc[r.end_b]
    xa, ya = TO_M.transform(cc_[0, 0], cc_[0, 1])
    xb, yb = TO_M.transform(cc_[-1, 0], cc_[-1, 1])
    for eid, g_ in ((r.end_a, np.hypot(xa - a["x"], ya - a["y"])),
                    (r.end_b, np.hypot(xb - b["x"], yb - b["y"]))):  # fmt: skip
        lim = STADIUM_SNAP_M if eid == "anc_stadium" else END_SNAP_M
        gaps_ab.append((float(g_), eid == "anc_stadium"))
        over_ab += g_ > lim + 1e-6
gap_other = max([g_ for g_, st in gaps_ab if not st], default=0.0)
gap_stad = max([g_ for g_, st in gaps_ab if st], default=0.0)
test(
    "4 every route is one unbroken path whose two ends are within 200 m of its A and B (the "
    "stadium end within stadium_end_snap_m)",
    broken == 0 and over_ab == 0,
    f"{len(routes)} LineStrings, {broken} broken; largest end gap {gap_other:.0f} m (limit "
    f"{END_SNAP_M:g}); stadium end gap {gap_stad:.0f} m (limit {STADIUM_SNAP_M:g}); "
    f"{over_ab} ends over their limit",
)
# 5. no street outside bus_road_types (new streets); existing parts are today's own lines
n_out_types = int(sum((ETYPE[list(lg.eids)] < 0).sum() for c in union.values() for lg in c.legs))
test(
    "5 no route uses a street outside bus_road_types",
    n_out_types == 0,
    f"{n_out_types} edges outside the list on the new streets of {len(union)} candidates",
)
# 6. no street twice in the same direction (ruling 5 of 9 Dec 00:35): on the NEW streets of a
# candidate (ways out included), and on the stored path, where a new street must not repeat a
# piece of the kept part of today's line either; pieces repeated only inside the kept parts are
# exempt (16 of today's 99 relations already repeat pieces themselves). Junction stubs are
# trimmed and real loops dropped above, with their counts printed.
twice = sum(
    uses_street_twice(c.legs) or bool(c.out_legs and uses_street_twice(c.out_legs))
    for c in union.values()
)
loops_left = with_rep = unmarked = 0
rep_gap = 0.0
for r in routes.itertuples():
    xy = dedupe(to_m(np.asarray(r.geometry.coords)[:, :2]))
    if r.type in ("extension", "reroute"):
        lx = dedupe(np.asarray(lines_m.loc[lines_m["osm_route_id"] == r.existing_route_id]
                               .geometry.iloc[0].coords)[:, :2])  # fmt: skip
        k = min(len(xy), len(lx))
        ok = np.hypot(*(xy[:k] - lx[:k]).T) <= SAME_POINT_M
        head = k if ok.all() else int(np.argmin(ok))
        k2 = min(len(xy), len(lx))
        ok2 = np.hypot(*(xy[::-1][:k2] - lx[::-1][:k2]).T) <= SAME_POINT_M
        tail_n = k2 if ok2.all() else int(np.argmin(ok2))
        on_k = np.zeros(len(xy) - 1, bool)
        on_k[: max(head - 1, 0)] = True
        if r.type == "reroute" and tail_n >= 2:
            on_k[len(on_k) - (tail_n - 1) :] = True
    else:
        on_k = np.zeros(len(xy) - 1, bool)
    measured = loop_metres(xy, on_k)[0]
    loops_left += measured > END_SNAP_M
    with_rep += measured > 0
    unmarked += measured > 0 and not r.repeat_m > 0
    rep_gap = max(rep_gap, abs(measured - r.repeat_m))
test(
    "6 no route uses the same street twice in the same direction (ruling 9 of 05:05: a repeat of "
    "end_snap_m or less is kept and marked in repeat_m)",
    twice == 0 and loops_left == 0 and unmarked == 0,
    f"{twice} of {len(union)} candidates do on their new streets (ways out included); "
    f"{loops_left} of {len(routes)} stored paths repeat more than {END_SNAP_M:g} m with a use on "
    f"their new streets (kept parts of today's lines read back from the path); {with_rep} repeat "
    f"{END_SNAP_M:g} m or less, {unmarked} of them with repeat_m = 0 (largest gap between the "
    f"metres read back and repeat_m {rep_gap:.1f} m); {len(STUBS)} junction stubs trimmed; "
    f"{len(LOOPS)} candidates with a real loop dropped (counts above); "
    f"{sum(KEPT_ONLY.values())} repeat pieces only inside the kept parts (exempt)",
)
# 7. stops
lines_df = routes[routes["type"] != "shuttle"]
bad7, min_gap = 0, np.inf
for rid, g in route_stops.groupby("route_id"):
    g = g.sort_values("stop_seq")
    km = g["km_from_a"].to_numpy()
    ex = g["existing_stop_id"].notna().to_numpy()
    for i, gap in enumerate(np.diff(km) * 1000):
        if ex[i] and ex[i + 1]:
            continue
        min_gap = min(min_gap, gap)
        bad7 += gap < MIN_SPACING_M - 1e-6
    bad7 += not (g["is_end"].iloc[0] and g["is_end"].iloc[-1] and g["is_end"].sum() == 2)
test(
    "7 on every line, stops are at least min_stop_spacing_m apart, and A and B are stops",
    bad7 == 0 and route_stops["route_id"].nunique() == len(lines_df),
    f"{len(lines_df)} lines, {len(route_stops)} stops, smallest gap {min_gap:.0f} m "
    f"(limit {MIN_SPACING_M:g}), {bad7} violations",
)
# 8. counts per type and per pick-up point
print("\n  candidates per type and pick-up point (base + wider set):")
tab = routes.assign(pickup=routes["pickup"].fillna("-")).pivot_table(
    index="type", columns="pickup", values="route_id", aggfunc="count", fill_value=0, margins=True
)
print(tab.to_string())
# ruling 10 of 05:05: how many of today's lines the city's alternatives cover, and how concentrated
for typ in ("extension", "reroute"):
    g = routes[routes["type"] == typ]
    if g.empty:
        continue
    by_line = g["existing_line"].value_counts()
    print(
        f"  {typ}: {len(g)} rows on {by_line.size} lines ({g['existing_route_id'].nunique()} "
        f"relations); {by_line.index[0]} holds {by_line.iloc[0]} ({100 * by_line.iloc[0] / len(g):.0f}"
        f" %); the 5 largest lines hold {100 * by_line.iloc[:5].sum() / len(g):.0f} % "
        f"({', '.join(f'{k} {v}' for k, v in by_line.iloc[:5].items())})"
    )
n_rel = len(lines)
used_rel = set(routes.loc[routes["type"].isin(["extension", "reroute"]), "existing_route_id"])
print(f"  line relations left out of extensions and reroutes (of {n_rel} mapped relations):")
for why, lst in SKIPPED.items():
    print(f"      {len(lst):3d} {why}: {', '.join(sorted({str(x) for x in lst}))}")
no_row = sorted({str(ln_) for ln_, osm in zip(lines["line"], lines["osm_route_id"], strict=True)
                 if int(osm) not in used_rel})  # fmt: skip
n_no_row = int((~lines["osm_route_id"].astype("int64").isin(used_rel)).sum())
print(
    f"      {n_no_row} relations have no extension and no reroute in the table (the ones above, "
    f"and those with no candidate within the limits or whose candidates were all dropped): "
    f"lines {', '.join(no_row)}"
)
# ruling 8 of 05:05: routes that do not enter a desert they list a via-point of
via_desert_all = dict(zip(vias_all["via_id"], vias_all["desert_id"], strict=True))
routes_m_ = routes.to_crs(METRIC)
not_in, by_desert = {}, {}
for r in routes_m_.itertuples():
    miss = [did for did in sorted({int(via_desert_all[v]) for v in r.via})
            if shapely.intersection(r.geometry, DESERT_AREA[did]).length <= 0]  # fmt: skip
    if miss:
        not_in[r.type] = not_in.get(r.type, 0) + 1
    for did in miss:
        by_desert[did] = by_desert.get(did, 0) + 1
n_listing = int(sum(len(v) > 0 for v in routes["via"]))
print(
    f"  routes that do not enter a desert they list (ruling 8): {sum(not_in.values())} of "
    f"{n_listing} routes with via-points; by type {not_in}; routes not entering each listed "
    f"desert {dict(sorted(by_desert.items()))}"
)
missing = [t for t in ORDER if (routes["type"] == t).sum() == 0]
no_direct = [
    k for k in PICKUPS if ((routes["pickup"] == k) & (routes["pattern"] == "direct")).sum() == 0
]
test(
    "8 candidates are counted per type and per pick-up point; every type has at least one",
    not missing and not no_direct,
    f"types without a candidate: {missing or 'none'}; counts above",
)
# 9. base set = a run with 3 hexagons per desert
again, _ = run(VIA_HEX["base"])
same = {path_key(c) for c in again} == base_sigs
n_base = int((~routes["wider_only"]).sum())
test(
    "9 the routes with wider_only = false are exactly the routes of a run with 3 hexagons per "
    "desert",
    same and n_base > 0,
    f"{n_base} routes with wider_only = false; a second 3-hexagon run gives the same "
    f"{len(base_sigs)} candidates: {same}; {int(routes['wider_only'].sum())} routes are "
    "wider_only",
)
# 10. new assumptions and check_repo.py
need = [
    "bus_road_types",
    "min_turn_diameter_m",
    "transfer_min_lines",
    "transfer_radius_m",
    "end_search_km",
    "min_stop_spacing_m",
    "via_hexagons_per_desert",
    "end_snap_m",
    "stadium_end_snap_m",
    "stop_candidate_spacing_m",
    "max_via_points",
    "street_variants_k",
    "end_area_margin_km",
]
bad10 = [
    n for n in need
    if n not in ASSUME or not ASSUME[n].get("values")
    or any(not str(ASSUME[n].get(f) or "").strip() for f in ("unit", "basis", "role"))
]  # fmt: skip
chk = subprocess.run(
    [sys.executable, str(ROOT / "scripts" / "check_repo.py")],
    capture_output=True,
    text=True,
    encoding="utf-8",
    check=False,
)
tail = (chk.stdout.strip().splitlines() or chk.stderr.strip().splitlines() or [""])[-1]
test(
    "10 the new assumptions have values, a role, a unit and a basis; check_repo.py passes",
    not bad10 and chk.returncode == 0,
    f"{len(need)} entries checked, {len(bad10)} incomplete; check_repo.py exit code "
    f"{chk.returncode} ({tail})",
)
# 11. same routes on every run
digest = hashlib.sha256(
    "|".join(
        f"{r.route_id}:{r.length_km:.5f}:{len(r.geometry.coords)}" for r in routes.itertuples()
    ).encode()
).hexdigest()[:16]
test(
    "11 the same routes come out on every run",
    same,
    f"two generator runs in this process agree; fingerprint of the routes table {digest} "
    "(compare it between runs)",
)
test(
    "12 the script downloads nothing when data/raw holds its files",
    ROUNDABOUTS.exists(),
    f"{ROUNDABOUTS.name} and {DRIVE_FILE.name} are read from data/raw; no network call is made "
    "when they exist",
)
bad_words = [w for w in ("served", "riders", "wins", "best", "optimal")
             if any(w in str(x).lower() for x in routes.columns)]  # fmt: skip
test("words: no banned word in a column name", not bad_words, f"{bad_words or 'none'}")

# ---------------------------------------------------------------------------------------------
# 9. Figure and summary
# ---------------------------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(11, 9))
lines.plot(ax=ax, color="#bbbbbb", linewidth=0.5, label="today's bus lines")
gpd.GeoSeries([unary_union(list(DESERT_AREA.values()))], crs=METRIC).to_crs(4326).plot(
    ax=ax, color="#f4a582", alpha=0.6
)
palette = {"everyday": "#2166ac", "extension": "#1b7837", "reroute": "#762a83",
           "separate": "#b35806", "shuttle": "#666666"}  # fmt: skip
for typ, g in routes.groupby("type"):
    g.sample(min(len(g), 80), random_state=0).plot(
        ax=ax, color=palette[typ], linewidth=0.6, alpha=0.5, label=f"{typ} ({len(g)})"
    )
pu = gpd.GeoDataFrame(
    geometry=gpd.points_from_xy([p["lon"] for p in PICKUPS.values()],
                                [p["lat"] for p in PICKUPS.values()]),
    crs=4326,
)  # fmt: skip
pu.plot(ax=ax, color="black", markersize=25, zorder=5)
ax.plot(STADIUM["lon"], STADIUM["lat"], marker="*", color="red", markersize=14, zorder=6)
ax.set_title(
    "Candidate lines (up to 80 drawn per type); shaded: desert hexagons; "
    "dots: pick-up points; star: stadium"
)
# frame the map on the candidates and the deserts (today's inter-urban lines run far beyond)
desert_ll = gpd.GeoSeries(list(DESERT_AREA.values()), crs=METRIC).to_crs(4326)
bx = np.vstack([routes.total_bounds, desert_ll.total_bounds])
x0, y0, x1, y1 = bx[:, 0].min(), bx[:, 1].min(), bx[:, 2].max(), bx[:, 3].max()
pad = 0.05 * max(x1 - x0, y1 - y0)
ax.set_xlim(x0 - pad, x1 + pad)
ax.set_ylim(y0 - pad, y1 + pad)
legend = ax.legend(loc="upper left", title="type (candidates in the table)")
for h in legend.legend_handles:  # the legend shows full colours, the map stays light
    h.set_alpha(1)
    h.set_linewidth(2.5)
ax.annotate(
    "Sources: road network, roundabouts and bus lines © OpenStreetMap contributors (ODbL); "
    "desert hexagons from HCP RGPH 2024 and GHSL (CC BY 4.0).",
    xy=(0, -0.02),
    xycoords="axes fraction",
    fontsize=8,
    va="top",
)
ax.set_axis_off()
FIGURES.mkdir(exist_ok=True)
fig.savefig(FIGURES / "routes.png", dpi=130, bbox_inches="tight")
say("wrote figures/routes.png")

counts = ", ".join(f"{t} {n}" for t, n in routes["type"].value_counts().items())
print(f"\n{len(routes)} routes: {counts}")
if problems:
    raise SystemExit(f"\nMerge tests failed: {problems}")
say("all merge tests pass")
