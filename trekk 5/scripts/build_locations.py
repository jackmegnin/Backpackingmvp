"""Place every location of the network on the NPS map and trace every trail day along the NPS trail lines.

Inputs
  data/grand_canyon_network.xlsx      places (campsites with lat/lon), nodes, segments (miles), links (route_node_ids)
  data/map/map_meta.json, lines.json  from scripts/build_map.py (georeference + NPS vector layers)
  data/source/trailhead_seeds.csv     an approximate position + source for each trailhead (published coordinates)
Outputs
  data/map/locations.json   id -> lat, lon, x, y (map pixels at level 0), how it was placed, check distance
  data/map/geometry.json    "A>B" -> [[x, y], ...] for every consecutive pair of nodes used by a trail day,
                            traced along the NPS "GRCA Trail or Route" lines (or a straight line, flagged)
  data/map/placement_report.txt   what was placed how, for review

How it works
  1. The NPS trail layer is drawn as short dashes. They are joined into one graph (dash ends that are
     within ~150 m of each other are connected; dash ends that touch another dash are T-junctions).
  2. Points with known coordinates (campsites, campgrounds, some nodes) are snapped onto the nearest trail.
  3. Each trailhead is the trail end near its published position whose distance along the trails to the
     first known place on its trail best matches the NPS mileage (so a rough position is enough).
  4. Waypoints without coordinates (resthouses, junctions, saddles) are placed along the trail between their
     known neighbours, at the fraction given by the NPS segment miles.
"""
import csv
import heapq
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
import openpyxl
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MAP = DATA / "map"
MI = 1609.344


# ---------------------------------------------------------------- georeference
def utm(lat, lon, lon0=-111.0):
    a = 6378137.0; f = 1 / 298.257222101; k0 = 0.9996; e2 = f * (2 - f); ep2 = e2 / (1 - e2)
    phi = math.radians(lat); lam = math.radians(lon - lon0)
    N = a / math.sqrt(1 - e2 * math.sin(phi) ** 2); T = math.tan(phi) ** 2; C = ep2 * math.cos(phi) ** 2; A = lam * math.cos(phi)
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi) - (35 * e2 ** 3 / 3072) * math.sin(6 * phi))
    x = k0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120) + 500000
    y = k0 * (M + N * math.tan(phi) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24 + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720))
    return x, y


def utm_inv(x, y, lon0=-111.0):
    a = 6378137.0; f = 1 / 298.257222101; k0 = 0.9996; e2 = f * (2 - f); ep2 = e2 / (1 - e2)
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    M = y / k0; mu = M / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    p1 = mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu) + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu) \
         + (151 * e1 ** 3 / 96) * math.sin(6 * mu) + (1097 * e1 ** 4 / 512) * math.sin(8 * mu)
    N1 = a / math.sqrt(1 - e2 * math.sin(p1) ** 2); T1 = math.tan(p1) ** 2; C1 = ep2 * math.cos(p1) ** 2
    R1 = a * (1 - e2) / (1 - e2 * math.sin(p1) ** 2) ** 1.5; D = (x - 500000) / (N1 * k0)
    lat = p1 - (N1 * math.tan(p1) / R1) * (D * D / 2 - (5 + 3 * T1 + 10 * C1 - 4 * C1 * C1 - 9 * ep2) * D ** 4 / 24
                                           + (61 + 90 * T1 + 298 * C1 + 45 * T1 * T1 - 252 * ep2 - 3 * C1 * C1) * D ** 6 / 720)
    lon = (D - (1 + 2 * T1 + C1) * D ** 3 / 6 + (5 - 2 * C1 + 28 * T1 - 3 * C1 * C1 + 8 * ep2 + 24 * T1 * T1) * D ** 5 / 120) / math.cos(p1)
    return math.degrees(lat), lon0 + math.degrees(lon)


class Georef:
    """lat/lon <-> UTM <-> page points (y from top) <-> level-0 map pixels, from the PDF's own /Measure."""

    def __init__(self, meta):
        self.m = meta
        U = np.array([[*utm(*g), 1.0] for g in meta["gpts"]])
        L = np.array(meta["lpts"], float)
        self.fwd, *_ = np.linalg.lstsq(U, L, rcond=None)                 # utm -> unit square of the viewport
        Lh = np.c_[L, np.ones(len(L))]
        self.inv, *_ = np.linalg.lstsq(Lh, U[:, :2], rcond=None)         # unit square -> utm
        x0, y0b, x1, y1b = meta["bbox"]                                   # PDF coords (y from bottom)
        self.x0, self.x1 = x0, x1
        self.ytop0, self.ytop1 = meta["page_h"] - y0b, meta["page_h"] - y1b   # top-based
        self.k = meta["dpi"] / 72.0

    def pt(self, lat, lon):
        u, v = np.array([*utm(lat, lon), 1.0]) @ self.fwd
        return self.x0 + u * (self.x1 - self.x0), self.ytop0 + v * (self.ytop1 - self.ytop0)

    def latlon(self, X, Y):
        u = (X - self.x0) / (self.x1 - self.x0); v = (Y - self.ytop0) / (self.ytop1 - self.ytop0)
        ux, uy = np.array([u, v, 1.0]) @ self.inv
        return utm_inv(ux, uy)

    def pt_to_m(self, X, Y):
        u = (X - self.x0) / (self.x1 - self.x0); v = (Y - self.ytop0) / (self.ytop1 - self.ytop0)
        return tuple(np.array([u, v, 1.0]) @ self.inv)


# ---------------------------------------------------------------- trail graph
class TrailGraph:
    def __init__(self, polylines, G, gap_m=150.0, tee_m=60.0, bridge_m=900.0):
        self.G = G
        pts, idx, ends = [], {}, []
        adj = defaultdict(dict)

        def vid(p):
            k = (round(p[0], 2), round(p[1], 2))
            if k not in idx:
                idx[k] = len(pts)
                pts.append(k)
            return idx[k]
        for line in polylines:
            ids = [vid(p) for p in line]
            for a, b in zip(ids, ids[1:]):
                if a != b:
                    adj[a][b] = adj[b][a] = None
            ends.append((ids[0], ids[-1]))
        self.pts = pts
        self.xy_m = np.array([G.pt_to_m(*p) for p in pts])
        for a in list(adj):
            for b in adj[a]:
                adj[a][b] = float(np.hypot(*(self.xy_m[a] - self.xy_m[b])))
        tree = cKDTree(self.xy_m)
        end_ids = sorted({e for pair in ends for e in pair})
        owner = {}
        for k, (a, b) in enumerate(ends):
            owner.setdefault(a, set()).add(k); owner.setdefault(b, set()).add(k)
        # dash gaps: join each dash end to the nearest end of another dash within gap_m
        etree = cKDTree(self.xy_m[end_ids])
        for i, e in enumerate(end_ids):
            for d, j in zip(*etree.query(self.xy_m[e], k=6, distance_upper_bound=gap_m)):
                if not np.isfinite(d):
                    continue
                f = end_ids[j]
                if f != e and not (owner[e] & owner[f]):
                    adj[e][f] = adj[f][e] = max(float(d), 0.1)
                    break
        # T-junctions: a dash end that touches the middle of another line
        for e in end_ids:
            for d, j in zip(*tree.query(self.xy_m[e], k=8, distance_upper_bound=tee_m)):
                if np.isfinite(d) and j != e and j not in adj[e]:
                    adj[e][j] = adj[j][e] = max(float(d), 0.1)
                    break
        self.adj = adj
        self.tree = tree
        self._bridge_breaks(bridge_m)

    def _components(self):
        comp, cid = {}, 0
        for s in self.adj:
            if s in comp:
                continue
            stack = [s]; comp[s] = cid
            while stack:
                u = stack.pop()
                for v in self.adj[u]:
                    if v not in comp:
                        comp[v] = cid; stack.append(v)
            cid += 1
        return comp

    def _bridge_breaks(self, bridge_m):
        """Trail lines are interrupted where NPS printed a label on them (for example "Bright Angel").
        Join two loose ends that face each other across such a gap (end-to-end, pointing at each other),
        then join any loose end to a different piece of trail that touches it within 200 m."""
        def direction(e):
            (n,) = self.adj[e]
            v = self.xy_m[e] - self.xy_m[n]
            L = float(np.hypot(*v)) or 1.0
            return v / L
        for _ in range(4):
            comp = self._components()
            loose = [v for v in self.adj if len(self.adj[v]) == 1]
            ltree = cKDTree(self.xy_m[loose]) if loose else None
            pairs = []
            for i, e in enumerate(loose):
                de = direction(e)
                for d, j in zip(*ltree.query(self.xy_m[e], k=12, distance_upper_bound=bridge_m)):
                    if not np.isfinite(d) or j == i:
                        continue
                    f = loose[j]
                    if comp[f] == comp[e]:
                        continue
                    gap = (self.xy_m[f] - self.xy_m[e]) / max(d, 1e-6)
                    if float(de @ gap) > 0.6 and float(direction(f) @ -gap) > 0.6:
                        pairs.append((float(d), e, f))
            pairs.sort()
            joined, used = 0, set()
            for d, e, f in pairs:
                if e in used or f in used:
                    continue
                comp = comp if joined == 0 else self._components()
                if comp[e] == comp[f]:
                    continue
                self.adj[e][f] = self.adj[f][e] = d
                used |= {e, f}
                joined += 1
            if not joined:
                break
        # gaps around symbols (campground icons) where both sides are still connected the long way round:
        # join a loose end to the trail ahead of it if the graph only connects them by a long detour
        for e in [v for v in self.adj if len(self.adj[v]) == 1]:
            de = direction(e)
            for d, j in zip(*self.tree.query(self.xy_m[e], k=80, distance_upper_bound=450)):
                if not np.isfinite(d) or d < 30:
                    continue
                j = int(j)
                gap = (self.xy_m[j] - self.xy_m[e]) / d
                if float(de @ gap) < -0.2:
                    continue
                dist, _ = self.dijkstra(e, [j], limit=3 * d + 500)
                if j not in dist:
                    self.adj[e][j] = self.adj[j][e] = float(d)
                    break
        comp = self._components()
        for e in [v for v in self.adj if len(self.adj[v]) == 1]:
            for d, j in zip(*self.tree.query(self.xy_m[e], k=40, distance_upper_bound=200)):
                if not np.isfinite(d):
                    break
                j = int(j)
                if j in self.adj and comp.get(j) != comp.get(e):
                    self.adj[e][j] = self.adj[j][e] = float(d)
                    break

    def degree(self, v):
        return len(self.adj[v])

    def nearest(self, xm, ym, k=1, r=None):
        d, j = self.tree.query((xm, ym), k=k, distance_upper_bound=r or np.inf)
        return d, j

    def dijkstra(self, src, targets=None, limit=None):
        dist = {src: 0.0}; prev = {}; pq = [(0.0, src)]; left = set(targets or [])
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, 1e18):
                continue
            if left:
                left.discard(u)
                if not left:
                    break
            if limit and d > limit:
                break
            for v, w in self.adj[u].items():
                nd = d + w
                if nd < dist.get(v, 1e18):
                    dist[v] = nd; prev[v] = u
                    heapq.heappush(pq, (nd, v))
        return dist, prev

    def path(self, a, b, limit=None):
        dist, prev = self.dijkstra(a, [b], limit)
        if b not in dist:
            return None, None
        out = [b]
        while out[-1] != a:
            out.append(prev[out[-1]])
        return out[::-1], dist[b]


def cut_along(G, tg, path, frac):
    """Point (page pts) at a fraction of a path's length."""
    pts = [tg.xy_m[v] for v in path]
    seg = [float(np.hypot(*(b - a))) for a, b in zip(pts, pts[1:])]
    tot = sum(seg) or 1.0
    want, acc = frac * tot, 0.0
    for (a, b), s in zip(zip(pts, pts[1:]), seg):
        if acc + s >= want:
            t = (want - acc) / s if s else 0
            m = a + (b - a) * t
            return m
        acc += s
    return pts[-1]


def simplify(points, tol):
    if len(points) < 3:
        return points
    a, b = np.array(points[0]), np.array(points[-1])
    ab = b - a; L = float(np.hypot(*ab)) or 1e-9
    dmax, imax = 0.0, 0
    for i in range(1, len(points) - 1):
        p = np.array(points[i])
        d = abs(ab[0] * (a[1] - p[1]) - ab[1] * (a[0] - p[0])) / L
        if d > dmax:
            dmax, imax = d, i
    if dmax <= tol:
        return [points[0], points[-1]]
    return simplify(points[:imax + 1], tol)[:-1] + simplify(points[imax:], tol)


def sheet(wb, name):
    rows = list(wb[name].iter_rows(values_only=True))
    return [dict(zip(rows[0], r)) for r in rows[1:] if r and r[0] is not None]


def main():
    meta = json.loads((MAP / "map_meta.json").read_text())
    lines = json.loads((MAP / "lines.json").read_text())
    G = Georef(meta)
    tg = TrailGraph(lines["trail"] + lines["knf_trail"], G)
    road_m = np.array([G.pt_to_m(*p) for ln in lines["road"] + lines["other_road"] for p in ln[::3]])
    road_tree = cKDTree(road_m)
    report = []

    wb = openpyxl.load_workbook(DATA / "grand_canyon_network.xlsx", read_only=True, data_only=True)
    places = {p["place_code"]: p for p in sheet(wb, "Places")}
    nodes = {n["node_id"]: n for n in sheet(wb, "Nodes")}
    links = sheet(wb, "Links")
    trailheads = {t["trailhead_id"]: t for t in sheet(wb, "Trailheads")}
    segs = {}
    for s in sheet(wb, "Segments"):
        segs[(s["node_a"], s["node_b"])] = segs[(s["node_b"], s["node_a"])] = float(s["miles"])
    seeds = {r["id"]: r for r in csv.DictReader(open(DATA / "source" / "trailhead_seeds.csv"))}

    loc = {}      # id -> dict(xm, ym, how, vertex)

    comp = tg._components()
    size = defaultdict(int)
    for c in comp.values():
        size[c] += 1

    def snap(xm, ym, r=500):
        """Nearest trail point, preferring the connected trail network over stray fragments."""
        ds, js = tg.tree.query((xm, ym), k=60, distance_upper_bound=r)
        hits = [(float(d), int(j)) for d, j in zip(ds, js) if np.isfinite(d)]
        if not hits:
            return None, None
        big = [(d, j) for d, j in hits if size[comp.get(j)] >= 300]
        d, j = (big or hits)[0]
        return j, d

    # 1. known coordinates: nodes first, then places (campsite / campground / use area)
    for nid, n in nodes.items():
        if n.get("lat") and n.get("lon"):
            xm, ym = utm(n["lat"], n["lon"])
            v, d = snap(xm, ym)
            loc[nid] = dict(xm=xm, ym=ym, how="network coordinates", vertex=v, snap_m=d)
    for pc, p in places.items():
        if pc not in loc and p.get("lat") and p.get("lon"):
            xm, ym = utm(p["lat"], p["lon"])
            at_large = p["kind"] == "At-large zone"
            v, d = snap(xm, ym, r=3000 if at_large else 800)
            if at_large and v is not None:            # camp on the trail nearest the use area's point
                xm, ym = (float(c) for c in tg.xy_m[v])
            loc[pc] = dict(xm=xm, ym=ym, how=("use area: nearest point on its trail" if v is not None else "use-area coordinates")
                           if at_large else "network coordinates", vertex=v, snap_m=d)

    def pos_of(n):
        if n in loc:
            return loc[n]
        pc = (nodes.get(n) or {}).get("place_code")
        return loc.get(pc) if pc and pc in loc and loc[pc]["how"] != "use-area coordinates" else None

    def miles_between(route, i, j, link_miles):
        tot = 0.0
        for a, b in zip(route[i:j], route[i + 1:j + 1]):
            if (a, b) in segs:
                tot += segs[(a, b)]
            else:
                return None
        return tot

    # 2. trailheads: best-matching trail end near the published position
    th_links = defaultdict(list)
    for l in links:
        ids = (l["route_node_ids"] or "").split(",") if l["route_node_ids"] else []
        if len(ids) < 2:
            continue
        if ids[0] in trailheads:
            th_links[ids[0]].append((ids, l))
        if ids[-1] in trailheads:
            th_links[ids[-1]].append((ids[::-1], l))
    for th in trailheads:
        s = seeds.get(th)
        if not s:
            report.append(f"{th}: no seed position")
            continue
        sx, sy = utm(float(s["lat"]), float(s["lon"]))
        radius = float(s.get("search_m") or 3000)
        cand = [int(j) for j in tg.tree.query_ball_point((sx, sy), radius)]
        near_road = {c for c in cand if np.isfinite(road_tree.query(tg.xy_m[c], distance_upper_bound=250)[0])}
        targets = []
        for ids, l in th_links[th]:
            k = next((i for i, n in enumerate(ids[1:], 1) if pos_of(n) and pos_of(n)["vertex"] is not None), None)
            if k is not None:
                m = miles_between(ids, 0, k, l["miles"])
                if m:
                    targets.append((ids, k, m))
            last = len(ids) - 1                         # whole day: trailhead -> the day's camp, NPS link miles
            if l["miles"] and pos_of(ids[last]) and pos_of(ids[last])["vertex"] is not None:
                targets.append((ids, last, float(l["miles"])))
        best = None
        for ids, k, m in targets:
            dist, _ = tg.dijkstra(pos_of(ids[k])["vertex"], limit=m * MI * 1.6)
            for c in cand:
                if c not in dist:
                    continue
                ratio = (dist[c] / MI) / m              # map lines are generalised (fewer switchbacks): shorter is normal
                if not 0.35 <= ratio <= 1.4:
                    continue
                off = float(np.hypot(*(tg.xy_m[c] - np.array([sx, sy]))))
                # the trail's own rim end: short along the trail to the camp, close to the published spot, at a road
                score = dist[c] + 3.0 * off + (0 if c in near_road else 2000) + (0 if tg.degree(c) == 1 else 300)
                if best is None or score < best[0]:
                    best = (score, c, ratio, off, ids[k], m, dist[c] / MI)
        if best:
            sc, c, ratio, off, via, m, got = best
            loc[th] = dict(xm=float(tg.xy_m[c][0]), ym=float(tg.xy_m[c][1]), vertex=c, snap_m=0.0,
                           how=f"trail end at the road nearest the published position ({off:.0f} m away), on the trail to {via} "
                               f"({got:.1f} mi along the map's line vs {m:.1f} mi published)", source=s["source"])
        else:
            v, d = snap(sx, sy, r=600)
            loc[th] = dict(xm=sx, ym=sy, vertex=v, snap_m=d, how="published position (no trail end matched)", source=s["source"])
        report.append(f"{th}: {loc[th]['how']}")

    # 2b. positions read off the NPS map by hand where the automatic match is not reliable (documented in the CSV)
    for r in csv.DictReader(open(DATA / "source" / "location_overrides.csv")):
        lat, lon = G.latlon(float(r["x"]) / G.k, float(r["y"]) / G.k)
        xm, ym = utm(lat, lon)
        v, d = snap(xm, ym, r=250)
        loc[r["id"]] = dict(xm=xm, ym=ym, vertex=v, snap_m=d, how=r["note"], source="NPS Backcountry Use Area Map")
        report.append(f"{r['id']}: override - {r['note']}")

    # 3. waypoints between known neighbours, by segment miles along the trail
    changed = True
    while changed:
        changed = False
        for l in links:
            ids = (l["route_node_ids"] or "").split(",") if l["route_node_ids"] else []
            known = [i for i, n in enumerate(ids) if pos_of(n) and pos_of(n)["vertex"] is not None]
            for i, j in zip(known, known[1:]):
                gap = [n for n in ids[i + 1:j] if not pos_of(n)]
                if not gap:
                    continue
                tot = miles_between(ids, i, j, l["miles"])
                path, plen = tg.path(pos_of(ids[i])["vertex"], pos_of(ids[j])["vertex"])
                if not path or not tot:
                    continue
                acc = 0.0
                for t in range(i + 1, j):
                    acc += segs[(ids[t - 1], ids[t])]
                    if pos_of(ids[t]):
                        continue
                    xm, ym = cut_along(G, tg, path, acc / tot)
                    v, d = snap(xm, ym, r=50)
                    loc[ids[t]] = dict(xm=float(xm), ym=float(ym), vertex=v, snap_m=d,
                                       how=f"on the trail {acc:.1f} of {tot:.1f} mi from {ids[i]} to {ids[j]} (NPS segment miles)")
                    changed = True

    # 4. geometry of every consecutive pair used by a trail day
    geom, flagged = {}, []
    pairs = set()
    for l in links:
        ids = (l["route_node_ids"] or "").split(",") if l["route_node_ids"] else []
        pairs |= {(a, b) for a, b in zip(ids, ids[1:])}

    def to_px(xm, ym):
        lat, lon = utm_inv(xm, ym)
        X, Y = G.pt(lat, lon)
        return [round(X * G.k, 1), round(Y * G.k, 1)]
    for a, b in sorted(pairs):
        if f"{b}>{a}" in geom:
            continue
        pa, pb = pos_of(a), pos_of(b)
        if not pa or not pb:
            flagged.append(f"{a}>{b}: missing position")
            continue
        straight = float(np.hypot(pa["xm"] - pb["xm"], pa["ym"] - pb["ym"]))
        want = segs.get((a, b))
        cap = max(straight * 4, (want or 0) * MI * 1.6, 3000)
        path, plen = (tg.path(pa["vertex"], pb["vertex"], limit=cap)
                      if pa["vertex"] is not None and pb["vertex"] is not None else (None, None))
        ok = path and plen and (want is None or 0.45 <= (plen / MI) / max(want, 0.05) <= 2.2) and plen <= cap
        if ok:
            pts = [to_px(*tg.xy_m[v]) for v in path]
            pts = [to_px(pa["xm"], pa["ym"])] + pts + [to_px(pb["xm"], pb["ym"])]
            pts = simplify(pts, 1.2)
            geom[f"{a}>{b}"] = dict(pts=pts, traced=True)
        else:
            geom[f"{a}>{b}"] = dict(pts=[to_px(pa["xm"], pa["ym"]), to_px(pb["xm"], pb["ym"])], traced=False)
            flagged.append(f"{a}>{b}: not on an NPS trail line (straight line; NPS {want} mi, map path "
                           f"{(plen or 0) / MI:.1f} mi, straight {straight / MI:.1f} mi)")

    # 5. landmarks: on a location, or a fraction of the way along a traced pair
    marks = {}
    for r in csv.DictReader(open(DATA / "source" / "landmarks.csv")):
        a = r["anchor"]
        if "@" in a:
            pair, frac = a.split("@")
            g = geom.get(pair) or ({"pts": geom[">".join(pair.split(">")[::-1])]["pts"][::-1]}
                                   if ">".join(pair.split(">")[::-1]) in geom else None)
            if not g:
                report.append(f"landmark {r['id']}: no geometry for {pair}")
                continue
            pts = [np.array(p) for p in g["pts"]]
            seg = [float(np.hypot(*(b - c))) for c, b in zip(pts, pts[1:])]
            want, acc, xy = float(frac) * sum(seg), 0.0, pts[-1]
            for (p0, p1), sl in zip(zip(pts, pts[1:]), seg):
                if acc + sl >= want:
                    xy = p0 + (p1 - p0) * ((want - acc) / sl if sl else 0)
                    break
                acc += sl
            xy = [round(float(xy[0]), 1), round(float(xy[1]), 1)]
        elif pos_of(a):
            pa = pos_of(a)
            xy = to_px(pa["xm"], pa["ym"])
        else:
            report.append(f"landmark {r['id']}: anchor {a} has no position")
            continue
        lat, lon = G.latlon(xy[0] / G.k, xy[1] / G.k)
        marks[r["id"]] = dict(name=r["name"], kind=r["kind"], anchor=a.split("@")[0], side_trip=r["side_trip"] == "yes",
                              about=r["about"], sources=r["sources"], xy=xy, lat=round(lat, 6), lon=round(lon, 6))
    (MAP / "landmarks.json").write_text(json.dumps(marks, indent=0))

    out = {}
    for k, v in loc.items():
        lat, lon = utm_inv(v["xm"], v["ym"])
        nm = (trailheads.get(k) or places.get(k) or nodes.get(k) or {}).get("name")
        out[k] = dict(name=nm, lat=round(lat, 6), lon=round(lon, 6), xy=to_px(v["xm"], v["ym"]), how=v["how"],
                      snap_m=None if v.get("snap_m") is None else round(v["snap_m"]), source=v.get("source"))
    (MAP / "locations.json").write_text(json.dumps(out, indent=0, sort_keys=True))
    (MAP / "geometry.json").write_text(json.dumps(geom, separators=(",", ":")))
    missing = sorted(n for n in nodes if not pos_of(n))
    rep = ["TRAILHEADS"] + report + ["", f"NOT PLACED ({len(missing)}): " + ", ".join(missing), "",
           f"PAIRS: {len(geom)} traced {sum(1 for g in geom.values() if g['traced'])}", "FLAGGED"] + flagged
    (MAP / "placement_report.txt").write_text("\n".join(rep))
    print("\n".join(rep[:40]))
    print("...", len(flagged), "flagged")


if __name__ == "__main__":
    main()
