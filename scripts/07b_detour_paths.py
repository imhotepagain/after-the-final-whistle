"""The fastest streets of every shuttle detour under each main-road timing rule.

Why: 07_routes.py stores, for each pick-up point, the fastest direct path under each timing rule
(ruling C), but each detour only as the path that is fastest at one speed on every street. With
main roads timed faster, 08_matchday_score.py then compared a direct route re-routed for that
rule with detours that were not: the detours' extra minutes were an upper bound (audit of ticket
11, finding 5; audit of the route text, finding 9). This script gives every detour the same
treatment as the direct routes: the fastest path from its pick-up point through its own
via-points, in their order, to the stadium, under each rule. The via-points, the pick-up points
and the candidate set do not change; no route is added or removed.

Reads   data/raw/drive_network.graphml          the street network of 07_routes.py
        data/processed/routes.parquet           rows of type "shuttle"
        data/processed/via_points.parquet
        config/tangier.yaml, config/assumptions.yaml
Writes  data/processed/detour_paths_by_rule.parquet
        one row per detour (pattern in_only or both_ways) and per rule main_road_<speed>:
        route_id, timing_rule, km_by_road_type, km_by_road_type_out (JSON, as in routes.parquet),
        minutes_in_rule, minutes_out_rule (under the rule's speeds), drives_street_twice (the
        way in, or the own way out of a both_ways row, drives a street piece twice in the same
        direction: 07_routes.py drops such a row, so 08_matchday_score.py does not use the
        path).

The street network is built exactly as in 07_routes.py (same road types, same largest strongly
connected piece, same snapping of the via-points). Merge test 1 proves it: at one speed on every
street the path found here takes the minutes stored with every detour.
"""

import itertools
import json
import sys
import time

import geopandas as gpd
import numpy as np
import osmnx as ox
import pandas as pd
from pyproj import Transformer
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

from common import PROCESSED, RAW, load_config

started = time.time()
TANGIER = load_config("tangier")
ASSUME = load_config("assumptions")
METRIC = TANGIER["crs"]["metric"]
ROAD_TYPES = list(ASSUME["bus_road_types"]["values"][0])
MAIN_ROADS = {
    "motorway", "motorway_link", "trunk", "trunk_link",
    "primary", "primary_link", "secondary", "secondary_link",
}  # fmt: skip
SPEEDS = sorted(float(v) for v in ASSUME["bus_speed_matchday_kmh"]["values"])
TOP_SPEED = max(SPEEDS)  # the speed the stored minutes use
MAIN_KMH = [float(v) for v in ASSUME["bus_speed_main_road_kmh"]["values"] if v]
if len(MAIN_KMH) != 1:
    raise SystemExit("bus_speed_main_road_kmh should have exactly one non-null value")
MAIN_KMH = MAIN_KMH[0]
EPS = 1e-6
problems = []


def check(name, ok, proof):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {proof}", flush=True)
    if not ok:
        problems.append(name)


# ------------------------------------------------------------------ the street network
drive_file = RAW / "drive_network.graphml"
if not drive_file.exists():
    raise SystemExit(f"{drive_file} is missing: run scripts/02b_bus_network_2030.py first")
G = ox.load_graphml(drive_file)
nodes_all, edges_all = ox.graph_to_gdfs(G)
edges_all = edges_all.reset_index()
edges_all["htype"] = [h[0] if isinstance(h, list) else h for h in edges_all["highway"]]
edges_all["allowed"] = [
    all(t in ROAD_TYPES for t in (h if isinstance(h, list) else [h])) for h in edges_all["highway"]
]
e = edges_all[edges_all["allowed"]].copy()
e = e.sort_values(["u", "v", "length", "key"]).drop_duplicates(["u", "v"])
ids = pd.Index(sorted(set(e["u"]) | set(e["v"])))
pos = {n: i for i, n in enumerate(ids)}
eu0, ev0 = e["u"].map(pos).to_numpy(), e["v"].map(pos).to_numpy()
_, comp = connected_components(
    csr_matrix((np.ones(len(e)), (eu0, ev0)), shape=(len(ids),) * 2), directed=True,
    connection="strong",
)  # fmt: skip
keep = comp == np.bincount(comp).argmax()
e = e[keep[eu0] & keep[ev0]].copy()
ids = pd.Index(sorted(set(e["u"]) | set(e["v"])))
pos = {n: i for i, n in enumerate(ids)}
N = len(ids)
EU, EV = e["u"].map(pos).to_numpy(), e["v"].map(pos).to_numpy()
ELEN = e["length"].to_numpy(float)
ETYPE = e["htype"].to_numpy()
EMAIN = np.array([t in MAIN_ROADS for t in ETYPE])
EID = {(int(u), int(v)): i for i, (u, v) in enumerate(zip(EU, EV, strict=True))}
nd = nodes_all.loc[ids]
NODE_LL = np.c_[nd["x"].to_numpy(), nd["y"].to_numpy()]
mx, my = Transformer.from_crs(4326, METRIC, always_xy=True).transform(NODE_LL[:, 0], NODE_LL[:, 1])
TREE_M, TREE_LL = cKDTree(np.c_[mx, my]), cKDTree(NODE_LL)
print(f"street network: {N} nodes, {len(e)} directed edges", flush=True)


def weights(main_kmh, other_kmh):
    return np.maximum(ELEN / 1000.0 / np.where(EMAIN, main_kmh, other_kmh) * 60.0, 1e-7)


class Paths:
    """Shortest paths on one set of edge weights; one Dijkstra per source, kept."""

    def __init__(self, w):
        self.csr = csr_matrix((w, (EU, EV)), shape=(N, N))
        self.cache = {}

    def from_node(self, s):
        if s not in self.cache:
            self.cache[s] = dijkstra(self.csr, directed=True, indices=s, return_predecessors=True)
        return self.cache[s]

    def edges(self, seq):
        """Minutes and edge numbers of the fastest path through the nodes of seq, in order."""
        minutes, out = 0.0, []
        for s, t in itertools.pairwise(seq):
            d, p = self.from_node(s)
            if not np.isfinite(d[t]):
                return None, None
            minutes += float(d[t])
            walk = [t]
            while walk[-1] != s:
                walk.append(int(p[walk[-1]]))
            walk = walk[::-1]
            out += [EID[(a, b)] for a, b in itertools.pairwise(walk)]
        return minutes, out


def mix(edge_ids):
    km = {}
    for i in edge_ids:
        km[ETYPE[i]] = km.get(ETYPE[i], 0.0) + ELEN[i] / 1000.0
    return {t: round(km[t], 4) for t in ROAD_TYPES if t in km}


def retimed(mix_json, main_kmh, other_kmh):
    km = json.loads(mix_json)
    fast = sum(v for k, v in km.items() if k in MAIN_ROADS)
    return 60 * fast / main_kmh + 60 * (sum(km.values()) - fast) / other_kmh


UNIFORM = Paths(weights(TOP_SPEED, TOP_SPEED))
RULES = {f"main_road_{v:g}": (v, Paths(weights(MAIN_KMH, v))) for v in SPEEDS}

# ------------------------------------------------------------------ the detours
vias = gpd.read_parquet(PROCESSED / "via_points.parquet")
vm = vias.to_crs(METRIC)
VIA_NODE = dict(
    zip(vias["via_id"], TREE_M.query(np.c_[vm.geometry.x, vm.geometry.y])[1], strict=True)
)
routes = gpd.read_parquet(PROCESSED / "routes.parquet")
shuttles = routes[routes["type"] == "shuttle"]
rows, gap_in, gap_out, slower, under_direct, n_twice, n_changed = [], 0.0, 0.0, 0, 0, 0, 0
n_twice_out = 0
for key, part in shuttles.groupby("pickup"):
    direct = part[(part["pattern"] == "direct") & (part["direct_rule"] == "uniform")].iloc[0]
    xy = np.asarray(direct.geometry.coords)[:, :2]
    pick_node, stadium = int(TREE_LL.query(xy[0])[1]), int(TREE_LL.query(xy[-1])[1])
    for r in part[part["pattern"] != "direct"].itertuples():
        seq = [pick_node] + [int(VIA_NODE[v]) for v in r.via] + [stadium]
        both = r.pattern == "both_ways"
        gap_in = max(gap_in, abs(UNIFORM.edges(seq)[0] - r.minutes_in))
        if both:
            gap_out = max(gap_out, abs(UNIFORM.edges(seq[::-1])[0] - r.minutes_out))
        for rule, (speed, paths) in RULES.items():
            m_in, e_in = paths.edges(seq)
            m_out, e_out = paths.edges(seq[::-1]) if both else (0.0, [])
            stored_in = retimed(r.km_by_road_type, MAIN_KMH, speed)
            stored_out = retimed(r.km_by_road_type_out, MAIN_KMH, speed) if both else 0.0
            slower += m_in > stored_in + 1e-3 or m_out > stored_out + 1e-3  # 4-decimal km in JSON
            d_in = paths.from_node(pick_node)[0][stadium]
            d_out = paths.from_node(stadium)[0][pick_node]
            under_direct += m_in < d_in - EPS or (both and m_out < d_out - EPS)
            # the rule of 07_routes.py: the way in, and the own way out of a both_ways row
            twice = len(set(e_in)) < len(e_in) or len(set(e_out)) < len(e_out)
            n_twice_out += len(set(e_in)) == len(e_in) and len(set(e_out)) < len(e_out)
            n_twice += twice
            n_changed += stored_in - m_in > 1e-3 or stored_out - m_out > 1e-3
            rows.append(
                {
                    "route_id": r.route_id,
                    "timing_rule": rule,
                    "km_by_road_type": json.dumps(mix(e_in)),
                    "km_by_road_type_out": json.dumps(mix(e_out))
                    if both
                    else r.km_by_road_type_out,
                    "minutes_in_rule": m_in,
                    "minutes_out_rule": m_out,
                    "minutes_in_stored_path": stored_in,
                    "minutes_out_stored_path": stored_out,
                    "drives_street_twice": bool(twice),
                }
            )
out = pd.DataFrame(rows)
n_detours = out["route_id"].nunique()
print(f"{n_detours} detours x {len(RULES)} rules = {len(out)} rows", flush=True)
for rule, part in out.groupby("timing_rule"):
    saved = part["minutes_in_stored_path"] - part["minutes_in_rule"]
    print(
        f"  {rule}: the way in is faster than the stored path re-timed for {int((saved > 1e-3).sum())} "
        f"of {len(part)} detours, by {saved.max():.1f} minutes at most (median {saved.median():.1f})"
    )

print("Merge tests")
check(
    "at one speed on every street the path found here takes the stored minutes of every detour",
    gap_in <= EPS and gap_out <= EPS,
    f"largest gap {gap_in:.2e} minutes on the way in, {gap_out:.2e} on the way out, "
    f"{n_detours} detours",
)
check(
    "under its rule no path found here is slower than the stored path re-timed",
    slower == 0,
    f"{slower} of {len(out)} rows slower; {n_changed} rows faster",
)
check(
    "no detour is faster than the direct route of its rule",
    under_direct == 0,
    f"{under_direct} of {len(out)} rows faster than the fastest direct path under the same rule",
)
km_gap = max(
    abs(sum(json.loads(r.km_by_road_type).values()) * 60 / MAIN_KMH - r.minutes_in_rule)
    for r in out.itertuples()
    if set(json.loads(r.km_by_road_type)) <= MAIN_ROADS
) if any(set(json.loads(x)) <= MAIN_ROADS for x in out["km_by_road_type"]) else 0.0  # fmt: skip
retime_gap = max(
    abs(
        retimed(r.km_by_road_type, MAIN_KMH, float(r.timing_rule.split("_")[-1]))
        - r.minutes_in_rule
    )
    for r in out.itertuples()
)
check(
    "the stored road-type km of each path give back its minutes",
    retime_gap <= 0.01,
    f"largest gap {retime_gap:.4f} minutes (km are stored to 4 decimals)",
)
print(
    f"  {n_twice} of {len(out)} rows drive a street piece twice in the same direction "
    f"({out.loc[out['drives_street_twice'], 'route_id'].nunique()} detours; {n_twice_out} of the "
    "rows on the way out only); 08_matchday_score.py does not use these paths, and the minutes "
    "of these detours under that rule stay an upper bound."
)
if problems:
    sys.exit("STOP - merge test(s) failed: " + "; ".join(problems))
print("All merge tests pass.")
out.to_parquet(PROCESSED / "detour_paths_by_rule.parquet", index=False)
print(
    f"Wrote data/processed/detour_paths_by_rule.parquet: {len(out)} rows, {time.time() - started:.0f} s"
)
print("All done.")
