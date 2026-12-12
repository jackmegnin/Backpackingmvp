"""Builds map SVG fragments in full-res terrain pixel coordinates."""
import math, heapq
from .geo import *

def P(pts): return [xy(a, b) for a, b in pts]

def smooth_path(pts, closed=False):
    # Catmull-Rom -> cubic bezier
    if len(pts) < 3:
        return 'M' + ' L'.join(f'{x:.1f} {y:.1f}' for x, y in pts)
    d = f'M{pts[0][0]:.1f} {pts[0][1]:.1f}'
    for i in range(len(pts)-1):
        p0 = pts[i-1] if i > 0 else pts[i]; p1 = pts[i]; p2 = pts[i+1]; p3 = pts[i+2] if i+2 < len(pts) else p2
        c1 = (p1[0]+(p2[0]-p0[0])/6, p1[1]+(p2[1]-p0[1])/6); c2 = (p2[0]-(p3[0]-p1[0])/6, p2[1]-(p3[1]-p1[1])/6)
        d += f' C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}'
    return d

import random
def wiggle(a, b, kind, seed):
    """Densify an edge with trail-like character: switchbacks ('sw') or contouring meander ('t')."""
    r = random.Random(seed)
    (x1, y1), (x2, y2) = a, b
    L = math.hypot(x2-x1, y2-y1); n = max(4, int(L/14))
    nx, ny = -(y2-y1)/L, (x2-x1)/L
    pts = []
    for i in range(n+1):
        t = i/n; x = x1+(x2-x1)*t; y = y1+(y2-y1)*t
        env = math.sin(math.pi*t)
        if kind == 'sw':
            off = (3.5 if i % 2 else -3.5)*env*(1 if 0 < i < n else 0)
        elif kind == 't':
            off = env*(18*math.sin(t*math.pi*3+seed) + r.uniform(-6, 6))
        else:
            off = env*(8*math.sin(t*math.pi*2+seed) + r.uniform(-3, 3))
        pts.append((x+nx*off, y+ny*off))
    return pts

EDGE_PTS = {}
for i, (a, b, k) in enumerate(E):
    pa, pb = xy(*N[a]), xy(*N[b])
    pts = wiggle(pa, pb, k, i*7+3)
    EDGE_PTS[(a, b)] = pts; EDGE_PTS[(b, a)] = pts[::-1]

ADJ = {}
for a, b, k in E:
    d = math.dist(xy(*N[a]), xy(*N[b]))
    ADJ.setdefault(a, []).append((b, d)); ADJ.setdefault(b, []).append((a, d))

def shortest(a, b):
    pq = [(0, a, [a])]; seen = set()
    while pq:
        d, u, path = heapq.heappop(pq)
        if u == b: return path
        if u in seen: continue
        seen.add(u)
        for v, w in ADJ.get(u, []):
            if v not in seen: heapq.heappush(pq, (d+w, v, path+[v]))
    raise ValueError((a, b))

def day_points(a, b):
    nodes = shortest(a, b); pts = []
    for u, v in zip(nodes[:-1], nodes[1:]):
        seg = EDGE_PTS[(u, v)]
        pts += seg if not pts else seg[1:]
    return pts

def base_trails_svg(stroke='#8A7A68', width=2.2, dash='7 6', opacity=0.75):
    out = []
    for a, b, k in E:
        out.append(f'<path d="{smooth_path(EDGE_PTS[(a,b)])}" fill="none" stroke="{stroke}" stroke-width="{width}" stroke-dasharray="{dash}" stroke-linecap="round" opacity="{opacity}"/>')
    return '\n'.join(out)

def river_svg():
    d = smooth_path(P(RIVER))
    return (f'<path d="{d}" fill="none" stroke="#7FB6D3" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{d}" fill="none" stroke="#A4D0E6" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>')

def rim_svg():
    return f'<path d="{smooth_path(P(RIM))}" fill="none" stroke="#5B4134" stroke-width="2" stroke-dasharray="2 5" stroke-linecap="round" opacity="0.45"/>'

def arrow_marks(pts, color, every=170, size=11):
    """Direction chevrons in white bubbles along a path (like the reference)."""
    out = []; acc = 0; nxt = every*0.55
    for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
        L = math.hypot(x2-x1, y2-y1)
        while acc+L >= nxt:
            t = (nxt-acc)/L; x = x1+(x2-x1)*t; y = y1+(y2-y1)*t
            ang = math.degrees(math.atan2(y2-y1, x2-x1))
            out.append(f'<g transform="translate({x:.1f} {y:.1f}) rotate({ang:.0f})"><circle r="{size}" fill="#fff" stroke="{color}" stroke-width="2.5"/><path d="M-3.5 -5 L3.5 0 L-3.5 5" fill="none" stroke="{color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></g>')
            nxt += every
        acc += L
    return '\n'.join(out)
