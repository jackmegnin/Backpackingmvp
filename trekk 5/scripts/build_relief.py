"""Build TREKK's own map tiles (the base layer under every map, interactive or not).

Layers, bottom to top (see "How TREKK draws a map"):
  1. Relief  - the NPS use-area map's own terrain layer (hillshade, contours, plant cover). Inside the PDF it is
               113 image strips (9900 x 53 px, stored upside down); we flip each strip and stack them. No labels,
               use-area codes or boundaries come with it.
  2. Context - every trail as a thin dashed brown line with a light halo, roads in white, the river in blue,
               drawn from data/map/lines.json (vector lines from the same PDF).
Routes, camps, trailheads and labels are NOT baked in: the app draws them on top, so they stay sharp and tappable.

Output: trekk/static/map/relief/{level}/{x}_{y}.jpg, 512 px tiles, the same pyramid as data/map/map_meta.json
(level 0 = 10200 x 6600 px = the NPS map at 300 dpi; each level halves it).

    python scripts/build_relief.py            # needs poppler's pdfimages (build time only)
"""
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageOps

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "data" / "source" / "useAreaMap.pdf"
OUT = ROOT / "trekk" / "static" / "map" / "relief"
META = json.loads((ROOT / "data" / "map" / "map_meta.json").read_text())
LINES = json.loads((ROOT / "data" / "map" / "lines.json").read_text())
K0 = META["dpi"] / 72                    # PDF points -> level-0 px
TILE = META["tile"]
SS = 2                                   # draw lines at 2x, then shrink: smooth edges
PAPER = (244, 241, 232)

# per level: trail width, trail halo, dash (on, off) or None, road width, road casing, river width   (level px)
STYLE = {
    0: dict(trail=3.0, halo=7.0, dash=(14, 8), road=6.0, casing=9.0, river=10.0),
    1: dict(trail=2.3, halo=5.0, dash=(10, 6), road=4.5, casing=6.5, river=7.0),
    2: dict(trail=1.6, halo=3.2, dash=None, road=3.2, casing=4.6, river=4.5),
    3: dict(trail=1.1, halo=0.0, dash=None, road=2.2, casing=3.0, river=3.0),
}
TRAIL, HALO = (112, 86, 62), (255, 252, 244)
ROAD, CASING, OTHER_ROAD = (255, 255, 255), (178, 166, 146), (150, 140, 124)
RIVER, RIVER_EDGE = (122, 182, 222), (96, 160, 206)


def relief():
    """The terrain layer on the NPS page: (image, origin in level-0 px). The PDF places the strips 12.48 pt apart
    but each is 53 px (12.72 pt) tall, so they overlap by about a pixel: put each one where the PDF puts it."""
    import pdfplumber
    with pdfplumber.open(str(PDF)) as pdf:
        boxes = [(i["x0"], i["top"]) for i in pdf.pages[0].images if i["srcsize"][0] == 9900]
    tmp = Path(tempfile.mkdtemp())
    try:
        subprocess.run(["pdfimages", "-j", str(PDF), str(tmp / "s")], check=True, capture_output=True)
        strips = [ImageOps.flip(Image.open(f).convert("RGB")) for f in sorted(tmp.glob("s-*.jpg"))
                  if Image.open(f).width == 9900 and Image.open(f).height <= 60]
        assert len(strips) == len(boxes), (len(strips), len(boxes))
        x0, top = boxes[0][0] * K0, boxes[0][1] * K0
        h = round(boxes[-1][1] * K0 - top) + strips[-1].height
        out = Image.new("RGB", (9900, h), PAPER)
        for (bx, by), s in zip(boxes, strips):
            out.paste(s, (0, round(by * K0 - top)))
        return out, (round(x0), round(top))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def soften(im):
    """Lighter, calmer relief so trails and routes read on top (AllTrails / Gaia style)."""
    im = ImageEnhance.Color(im).enhance(0.8)
    im = ImageEnhance.Contrast(im).enhance(0.92)
    return Image.blend(im, Image.new("RGB", im.size, PAPER), 0.2)


def _polys(kind):
    out = []
    for ln in LINES.get(kind, []):
        pts = [(x * K0, y * K0) for x, y in ln]
        if len(pts) > 1:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            out.append((min(xs), min(ys), max(xs), max(ys), pts))
    return out


def dashed(draw, pts, on, off, fill, width):
    """Dashes along a polyline (lengths in canvas px)."""
    pos, drawing, left = 0.0, True, on
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        seg = math.hypot(x2 - x1, y2 - y1)
        t = 0.0
        while seg - t > 1e-6:
            step = min(left, seg - t)
            if drawing:
                a, b = t / seg, (t + step) / seg
                draw.line([(x1 + (x2 - x1) * a, y1 + (y2 - y1) * a), (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b)],
                          fill=fill, width=max(1, round(width)))
            t += step
            left -= step
            if left <= 1e-6:
                drawing = not drawing
                left = on if drawing else off
        pos += seg


def main():
    print("relief ...", flush=True)
    base, ORIGIN = relief()
    base = soften(base)
    kinds = {k: _polys(k) for k in ("trail", "knf_trail", "road", "other_road", "river")}
    if OUT.exists():
        shutil.rmtree(OUT)
    for L, (W, H) in enumerate(META["levels"]):
        f = 2 ** L                                    # level-0 px per level px
        st = STYLE[min(L, 3)]
        lvl = Image.new("RGB", (W, H), PAPER)
        rw, rh = round(base.width / f), round(base.height / f)
        lvl.paste(base.resize((rw, rh), Image.LANCZOS), (round(ORIGIN[0] / f), round(ORIGIN[1] / f)))
        (OUT / str(L)).mkdir(parents=True, exist_ok=True)
        nx, ny = -(-W // TILE), -(-H // TILE)
        for ty in range(ny):
            for tx in range(nx):
                x0, y0 = tx * TILE, ty * TILE                     # level px
                tile = lvl.crop((x0, y0, x0 + TILE, y0 + TILE)).resize((TILE * SS, TILE * SS), Image.BICUBIC)
                d = ImageDraw.Draw(tile)
                X0, Y0, X1, Y1 = x0 * f, y0 * f, (x0 + TILE) * f, (y0 + TILE) * f   # level-0 px
                pad = 40 * f
                near = lambda b: b[0] <= X1 + pad and b[2] >= X0 - pad and b[1] <= Y1 + pad and b[3] >= Y0 - pad
                tp = lambda pts: [((x / f - x0) * SS, (y / f - y0) * SS) for x, y in pts]
                for b in kinds["river"]:
                    if near(b):
                        p = tp(b[4])
                        d.line(p, fill=RIVER_EDGE, width=round((st["river"] + 1.5) * SS), joint="curve")
                        d.line(p, fill=RIVER, width=round(st["river"] * SS), joint="curve")
                for b in kinds["other_road"]:
                    if near(b):
                        dashed(d, tp(b[4]), 8 * SS, 6 * SS, OTHER_ROAD, max(1.0, st["trail"] * 0.8) * SS)
                roads = [b for b in kinds["road"] if near(b)]
                for b in roads:
                    d.line(tp(b[4]), fill=CASING, width=round(st["casing"] * SS), joint="curve")
                for b in roads:
                    d.line(tp(b[4]), fill=ROAD, width=round(st["road"] * SS), joint="curve")
                trails = [b for k in ("trail", "knf_trail") for b in kinds[k] if near(b)]
                if st["halo"]:
                    for b in trails:
                        d.line(tp(b[4]), fill=HALO, width=round(st["halo"] * SS), joint="curve")
                for b in trails:
                    p = tp(b[4])
                    if st["dash"]:
                        dashed(d, p, st["dash"][0] * SS, st["dash"][1] * SS, TRAIL, st["trail"] * SS)
                    else:
                        d.line(p, fill=TRAIL, width=round(st["trail"] * SS), joint="curve")
                tile.resize((TILE, TILE), Image.LANCZOS).save(OUT / str(L) / f"{tx}_{ty}.jpg", quality=80, optimize=True)
        print(f"level {L}: {nx * ny} tiles", flush=True)


if __name__ == "__main__":
    sys.exit(main())
