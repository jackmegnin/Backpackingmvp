"""Shared geography.

The maps now draw on the NPS Backcountry Use Area map (the whole park), cut into tiles by scripts/build_map.py.
Map coordinates are pixels of that map at 300 dpi ("level 0", 10200 x 6600). Places come from
data/map/locations.json and trail lines from data/map/geometry.json (scripts/build_locations.py).

The old approximate South Rim sketch below (LON0 ..., N, E) is kept only for reference; nothing draws it any more.
"""
import json
import math
from functools import lru_cache
from pathlib import Path

MAPDIR = Path(__file__).resolve().parent.parent.parent / "data" / "map"
TILE_URL = "/static/map/relief/{level}/{x}_{y}.jpg"   # TREKK relief + trails (scripts/build_relief.py)


@lru_cache(maxsize=1)
def map_meta():
    return json.loads((MAPDIR / "map_meta.json").read_text())


@lru_cache(maxsize=1)
def _geometry():
    try:
        return json.loads((MAPDIR / "geometry.json").read_text())
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def LOC():
    """code -> (x, y) on the NPS map (level-0 px): every place, trailhead and route point."""
    try:
        loc = json.loads((MAPDIR / "locations.json").read_text())
    except (OSError, ValueError):
        loc = {}
    out = {k: tuple(v["xy"]) for k, v in loc.items() if v.get("xy")}
    for key, g in _geometry().items():            # route points that only exist as ends of a traced line
        a, b = key.split(">")
        pts = g.get("pts") or []
        if pts:
            out.setdefault(a, tuple(pts[0]))
            out.setdefault(b, tuple(pts[-1]))
    return out


def P(code):
    """A place's map position (level-0 px)."""
    return LOC()[code]


def has(code):
    return code in LOC()


def leg_points(a, b):
    """Map points for one step of a route (a -> b): the traced NPS trail line, or a straight line."""
    g = _geometry()
    if f"{a}>{b}" in g and g[f"{a}>{b}"].get("pts"):
        return [tuple(p) for p in g[f"{a}>{b}"]["pts"]]
    if f"{b}>{a}" in g and g[f"{b}>{a}"].get("pts"):
        return [tuple(p) for p in g[f"{b}>{a}"]["pts"]][::-1]
    if a in LOC() and b in LOC():
        return [P(a), P(b)]
    return []


def day_points(day):
    """Map points for one hiking day (its route nodes in order)."""
    ids = list(day.route_nodes) or [day.a, day.b]
    pts = []
    for a, b in zip(ids, ids[1:]):
        seg = leg_points(a, b)
        if not seg:
            continue
        pts += seg if not pts else (seg[1:] if math.dist(pts[-1], seg[0]) < 1 else seg)
    if not pts and has(day.a):
        pts = [P(day.a), P(day.b)] if has(day.b) else [P(day.a)]
    return pts
LON0, LON1 = -112.242, -111.940
LAT0, LAT1 = 35.990, 36.124
KX = math.cos(math.radians(36.06))
W = 2600
PPD = W / ((LON1 - LON0) * KX)          # pixels per (scaled) degree
H = int(round((LAT1 - LAT0) * PPD))

def xy(lat, lon):
    return ((lon - LON0) * KX * PPD, (LAT1 - lat) * PPD)

# Colorado River (approx), west -> east
RIVER = [(36.124,-112.252),(36.117,-112.238),(36.108,-112.222),(36.101,-112.210),(36.0985,-112.196),(36.098,-112.181),
         (36.0955,-112.160),(36.0950,-112.142),(36.0935,-112.125),(36.0928,-112.113),(36.0965,-112.100),(36.1000,-112.093),
         (36.0985,-112.080),(36.0955,-112.067),(36.0925,-112.050),(36.0905,-112.036),(36.0820,-112.016),(36.0740,-112.002),
         (36.0660,-111.986),(36.0605,-111.968),(36.0540,-111.948),(36.0470,-111.925),(36.040,-111.905)]
# South Rim edge (approx), west -> east
RIM = [(36.072,-112.260),(36.0645,-112.232),(36.0610,-112.2105),(36.0700,-112.1990),(36.0755,-112.1860),(36.0715,-112.1700),
       (36.0740,-112.1560),(36.0700,-112.1460),(36.0610,-112.1420),(36.0600,-112.1330),(36.0665,-112.1172),(36.0615,-112.1077),
       (36.0590,-112.0950),(36.0563,-112.0838),(36.0470,-112.0650),(36.0360,-112.0450),(36.0230,-112.0150),(36.0050,-111.9960),
       (35.9988,-111.9876),(36.0040,-111.9650),(36.0105,-111.9400),(36.0150,-111.920)]

# Trail graph nodes with coordinates (camps from Places tab; waypoints approximated)
N = {
 'TH-HER':(36.0600,-112.2110),'SMS':(36.0675,-112.2190),'BTJ':(36.0712,-112.2245),'YUMA':(36.0860,-112.2330),
 'BTTJ':(36.1000,-112.2235),'BN9':(36.1062,-112.2199),'HTJ':(36.0790,-112.2165),'BM7':(36.0822,-112.2127),
 'BM8':(36.0994,-112.2092),'BL7':(36.0826,-112.1865),'BL8':(36.0976,-112.1816),'BL6':(36.0888,-112.1782),
 'BL5':(36.0842,-112.1621),'BL4':(36.0849,-112.1439),'CIG':(36.0770,-112.1291),'TH-BA':(36.0573,-112.1438),
 'M15':(36.0625,-112.1420),'M3':(36.0680,-112.1350),'RRH':(36.0920,-112.1150),'CBG':(36.1013,-112.0959),
 'TH-SK':(36.0534,-112.0838),'CEDAR':(36.0628,-112.0850),'SKEL':(36.0745,-112.0830),'TIP':(36.0845,-112.0880),
 'BRIDGE':(36.0990,-112.0915),'LONE':(36.0650,-112.0430),'BJ9':(36.0749,-112.0562),'BH9':(36.0363,-112.0221),
 'BG9':(36.0248,-111.9871),'BF5':(36.0201,-111.9747),'COCO':(36.0085,-111.9805),'TH-GV':(35.9988,-111.9876),
 'BE9':(36.0308,-111.9555),'CCJ':(36.1070,-112.0930),'AK9':(36.1146,-112.0110),
}
# base trail edges (each a trail on the ground)
E = [
 ('TH-HER','SMS','sw'),('SMS','BTJ',''),('BTJ','YUMA',''),('YUMA','BTTJ','sw'),('BTTJ','BN9',''),
 ('SMS','HTJ','sw'),('HTJ','BM7',''),('BTTJ','HTJ','t'),('BM7','BM8',''),('BM7','BL7','t'),('BL7','BL8',''),
 ('BL7','BL6','t'),('BL6','BL5','t'),('BL5','BL4','t'),('BL4','CIG','t'),('TH-BA','M15','sw'),('M15','M3','sw'),
 ('M3','CIG','sw'),('CIG','RRH',''),('RRH','CBG','r'),('TH-SK','CEDAR','sw'),('CEDAR','SKEL','sw'),
 ('SKEL','TIP','sw'),('TIP','BRIDGE','sw'),('BRIDGE','CBG',''),('TIP','BJ9','t'),('BJ9','LONE','t'),('LONE','BH9','t'),
 ('BH9','BG9','t'),('BG9','BF5',''),('BF5','COCO','sw'),('COCO','TH-GV','sw'),('BF5','BE9','sw'),('BE9','BG9','t'),
 ('CBG','CCJ','sw'),('CCJ','AK9','t'),
]
NAMES = {'BM7':'Hermit Creek','BM8':'Hermit Rapids','BN9':'Boucher Creek','BL7':'Monument Creek','BL8':'Granite Rapids',
 'BL6':'Cedar Spring','BL5':'Salt Creek','BL4':'Horn Creek','CIG':'Havasupai Gardens','CBG':'Bright Angel CG',
 'BJ9':'Cremation','BH9':'Grapevine','BG9':'Cottonwood Creek','BF5':'Horseshoe Mesa','BE9':'Hance Creek','AK9':'Clear Creek',
 'TH-HER':'Hermit TH','TH-BA':'Bright Angel TH','TH-SK':'South Kaibab TH','TH-GV':'Grandview TH'}
CAMPS = ['BM7','BM8','BN9','BL7','BL8','BL6','BL5','BL4','CIG','CBG','BJ9','BH9','BG9','BF5','BE9','AK9']
THS = ['TH-HER','TH-BA','TH-SK','TH-GV']
