"""Build the park map from the NPS "Grand Canyon Backcountry Use Area Map" (data/source/useAreaMap.pdf).

The PDF is a GeoPDF (NAD83 / UTM zone 12N). This script, run once (and again if NPS publishes a new map):

  1. reads the map's georeferencing (the /VP /Measure dictionary): page points <-> UTM metres <-> lat/lon;
  2. renders the map at 300 dpi and cuts it into 512 px tiles at 4 zoom levels -> trekk/static/map/tiles/z/x_y.jpg;
  3. pulls the vector layers out of the PDF by their legend styles (trails / routes, Kaibab NF trails,
     park roads, other roads, Colorado River) -> data/map/lines.json (page points, y from the top).

Needs: poppler (pdftoppm), pdfplumber, pypdf, Pillow. Only this build step needs them; the app reads the outputs.
usage: python scripts/build_map.py [path/to/useAreaMap.pdf]
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import pdfplumber
import pypdf
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "source" / "useAreaMap.pdf"
OUT_TILES = ROOT / "trekk" / "static" / "map" / "tiles"
OUT_DATA = ROOT / "data" / "map"
DPI = 300
TILE = 512
LEVELS = 4

# legend styles (stroke colour rounded to 3 decimals, line width) -> layer
STYLES = {
    ((0.0, 0.0, 0.0), 1.44): "trail",          # GRCA Trail or Route (dashed)
    ((0.659, 0.22, 0.0), 0.96): "knf_trail",    # Kaibab National Forest trail
    ((0.0, 0.0, 0.0), 3.36): "road",            # GRCA Public Road (casing)
    ((0.0, 0.0, 0.0), 0.96): "other_road",      # Non-NPS roads (casing)
    ((0.039, 0.576, 0.988), 1.44): "river",     # Colorado River centerline
}
LEGEND_BOX = (0, 1180, 420, 1584)                # the key in the lower-left corner: not map data


def georef(path):
    page = pypdf.PdfReader(str(path)).pages[0]
    vp = page["/VP"][0].get_object()
    m = vp["/Measure"].get_object()
    bbox = [float(x) for x in vp["/BBox"]]
    gpts = [float(x) for x in m["/GPTS"]]
    lpts = [float(x) for x in m["/LPTS"]]
    wkt = m["/GCS"].get_object()["/WKT"]
    assert "UTM_Zone_12N" in wkt, wkt
    return dict(page_w=float(page.mediabox.width), page_h=float(page.mediabox.height), bbox=bbox,
                gpts=[[gpts[i], gpts[i + 1]] for i in range(0, len(gpts), 2)],
                lpts=[[lpts[i], lpts[i + 1]] for i in range(0, len(lpts), 2)], wkt=wkt)


def render_tiles(path, page_w, page_h):
    OUT_TILES.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", str(DPI), "-jpeg", "-jpegopt", "quality=90", "-singlefile",
                        str(path), f"{tmp}/full"], check=True)
        Image.MAX_IMAGE_PIXELS = None
        img = Image.open(f"{tmp}/full.jpg").convert("RGB")
    sizes = []
    for z in range(LEVELS):
        lvl = img if z == 0 else img.resize((max(1, img.width >> z), max(1, img.height >> z)), Image.LANCZOS)
        sizes.append([lvl.width, lvl.height])
        d = OUT_TILES / str(z)
        d.mkdir(parents=True, exist_ok=True)
        for ty in range(math.ceil(lvl.height / TILE)):
            for tx in range(math.ceil(lvl.width / TILE)):
                tile = lvl.crop((tx * TILE, ty * TILE, min(lvl.width, (tx + 1) * TILE), min(lvl.height, (ty + 1) * TILE)))
                if tile.size != (TILE, TILE):                 # pad edge tiles with the map's margin colour
                    pad = Image.new("RGB", (TILE, TILE), (255, 255, 255))
                    pad.paste(tile, (0, 0))
                    tile = pad
                tile.save(d / f"{tx}_{ty}.jpg", quality=82, optimize=True, progressive=True)
    return sizes


def vector_layers(path):
    pdf = pdfplumber.open(str(path))
    p = pdf.pages[0]
    layers = {v: [] for v in STYLES.values()}
    for o in list(p.curves) + list(p.lines):
        c = o.get("stroking_color")
        if not isinstance(c, (tuple, list)) or len(c) != 3:
            continue
        k = (tuple(round(x, 3) for x in c), round(o.get("linewidth") or 0, 2))
        layer = STYLES.get(k)
        if not layer:
            continue
        pts = [(round(x, 2), round(y, 2)) for x, y in o["pts"]]
        if all(LEGEND_BOX[0] <= x <= LEGEND_BOX[2] and LEGEND_BOX[1] <= y <= LEGEND_BOX[3] for x, y in pts):
            continue
        if len(pts) >= 2:
            layers[layer].append(pts)
    return layers


def legend(out=Path(__file__).resolve().parent.parent / "data" / "map" / "legend.png"):
    """Crop the NPS map's own key (legend box, bottom left) from the level-0 tiles, for the itinerary PDF."""
    from PIL import Image
    tiles = Path(__file__).resolve().parent.parent / "trekk" / "static" / "map" / "tiles" / "0"
    box = (190, 4926, 1060, 6216)                     # level-0 px of the legend's frame
    x0, y0 = box[0] // 512, box[1] // 512
    x1, y1 = box[2] // 512, box[3] // 512
    im = Image.new("RGB", ((x1 - x0 + 1) * 512, (y1 - y0 + 1) * 512), "white")
    for tx in range(x0, x1 + 1):
        for ty in range(y0, y1 + 1):
            im.paste(Image.open(tiles / f"{tx}_{ty}.jpg"), ((tx - x0) * 512, (ty - y0) * 512))
    im = im.crop((box[0] - x0 * 512, box[1] - y0 * 512, box[2] - x0 * 512, box[3] - y0 * 512))
    im.save(out, optimize=True)
    return out


def main():
    g = georef(SRC)
    print("georeference:", g["gpts"])
    layers = vector_layers(SRC)
    print({k: len(v) for k, v in layers.items()})
    sizes = render_tiles(SRC, g["page_w"], g["page_h"])
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    meta = dict(source="NPS Grand Canyon Backcountry Use Area Map (Mark Nebel, GRCA GIS, July 20 2017)",
                dpi=DPI, tile=TILE, levels=sizes, **g)
    (OUT_DATA / "map_meta.json").write_text(json.dumps(meta, indent=1))
    (OUT_DATA / "lines.json").write_text(json.dumps(layers, separators=(",", ":")))
    print("levels", sizes)
    print("legend", legend())


if __name__ == "__main__":
    main()

