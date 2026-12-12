"""'Download itinerary (PDF)', styled like the NPS Backcountry Use Area map.

Page 1: black title band (like the NPS map's), the route drawn on TREKK's relief map (same tiles the app uses),
        labelled trailheads, campsites and sights, the NPS map key next to TREKK's key.
Page 2+: day by day (miles, up / down, water, what you'll see), how to book, cost, notes.
"""
from __future__ import annotations

import datetime as dt
import io
from functools import lru_cache
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (Flowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from . import engine as E
from . import knowledge as K

FOREST = colors.HexColor("#144C14")
INK = colors.HexColor("#1D241B")
INK2 = colors.HexColor("#5B4134")
LINE = colors.HexColor("#E2DACB")
SAND = colors.HexColor("#F6F3EC")
OCHRE = colors.HexColor("#8A4F1C")
DAY = [colors.HexColor(c) for c in ('#2A7475', '#6E8C2C', '#B4622C', '#3A86B4', '#144C14', '#8A4F1C', '#5B4134')]

H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=INK, spaceAfter=4)
H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=INK, spaceBefore=12, spaceAfter=6)
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14, textColor=INK, alignment=TA_LEFT)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8.5, leading=11.5, textColor=INK2)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=9, leading=12)
CELLB = ParagraphStyle("cellb", parent=CELL, fontName="Helvetica-Bold")

ROOT = Path(__file__).resolve().parent
TILES = ROOT / "static" / "map" / "relief"          # TREKK relief + trails (scripts/build_relief.py), same as the app
LEGEND = ROOT.parent / "data" / "map" / "legend.png"


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _table(rows, widths, header=True):
    t = Table([[c if isinstance(c, Flowable) else Paragraph(c if str(c).startswith("<") else _esc(c), CELLB if (header and i == 0) else CELL)
                for c in r] for i, r in enumerate(rows)], colWidths=widths, repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), SAND)]
    t.setStyle(TableStyle(style))
    return t


# ---------------------------------------------------------------------------------------------------
# Title band (black, like the NPS map's header)
# ---------------------------------------------------------------------------------------------------
class Band(Flowable):
    def __init__(self, width, title, sub, right):
        super().__init__()
        self.width, self.height = width, 0.95 * inch
        self.title, self.sub, self.right = title, sub, right

    def draw(self):
        c = self.canv
        c.setFillColor(colors.black)
        c.rect(0, 0, self.width, self.height, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(12, self.height - 16, "GRAND CANYON NATIONAL PARK · BACKCOUNTRY ITINERARY")
        c.setFont("Helvetica-Bold", 20)
        c.drawString(12, self.height - 42, self.title[:60])
        c.setFont("Helvetica", 9.5)
        c.drawString(12, 11, self.sub[:110])
        c.setFont("Helvetica-Bold", 9)
        c.drawRightString(self.width - 12, self.height - 16, "TREKK")
        c.setFont("Helvetica", 8.5)
        c.drawRightString(self.width - 12, 10, self.right[:60])


# ---------------------------------------------------------------------------------------------------
# The route on the NPS map
# ---------------------------------------------------------------------------------------------------
@lru_cache(maxsize=64)
def _tile(level, x, y):
    from PIL import Image
    p = TILES / str(level) / f"{x}_{y}.jpg"
    return Image.open(p).convert("RGB") if p.exists() else None


def _crop(x0, y0, x1, y1, max_px=2600):
    """The NPS map (level-0 px box) as a PIL image, from the best tile level for print (~200 dpi)."""
    from PIL import Image
    from .ui.geo import map_meta
    meta = map_meta()
    tile = meta.get("tile", 512)
    nlev = len(meta.get("levels", [[1, 1]]))
    L = 0
    while L + 1 < nlev and (x1 - x0) / 2 ** L > max_px:
        L += 1
    f = 2 ** L
    a, b, c, d = int(x0 // f), int(y0 // f), int(-(-x1 // f)), int(-(-y1 // f))
    out = Image.new("RGB", (max(c - a, 1), max(d - b, 1)), (242, 239, 230))
    for ty in range(b // tile, (d - 1) // tile + 1):
        for tx in range(a // tile, (c - 1) // tile + 1):
            if tx < 0 or ty < 0:
                continue
            im = _tile(L, tx, ty)
            if im is not None:
                out.paste(im, (tx * tile - a, ty * tile - b))
    return out


class RouteMap(Flowable):
    def __init__(self, width, height, plan, net, pad=140):
        super().__init__()
        from .ui.geo import P, day_points, has
        self.width, self.height, self.plan, self.net = width, height, plan, net
        self.days = [([P(d.b)] if d.layover and has(d.b) else day_points(d)) for d in plan.days]
        pts = [p for d in self.days for p in d]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x0, y0, x1, y1 = min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad
        cw, ch = x1 - x0, y1 - y0
        if cw / ch > width / height:
            ch2 = cw * height / width
            y0 -= (ch2 - ch) / 2
            ch = ch2
        else:
            cw2 = ch * width / height
            x0 -= (cw2 - cw) / 2
            cw = cw2
        self.x0, self.y0, self.cw, self.ch = x0, y0, cw, ch
        self.P = P

    def xy(self, p):
        return (p[0] - self.x0) / self.cw * self.width, self.height - (p[1] - self.y0) / self.ch * self.height

    def draw(self):
        c = self.canv
        try:
            img = _crop(self.x0, self.y0, self.x0 + self.cw, self.y0 + self.ch, max_px=2000)
            jpg = io.BytesIO()
            img.save(jpg, "JPEG", quality=82, optimize=True)        # JPEG keeps the PDF small
            jpg.seek(0)
            c.drawImage(ImageReader(jpg), 0, 0, self.width, self.height)
        except Exception:                                   # no tiles: plain background, routes still drawn
            c.setFillColor(SAND)
            c.rect(0, 0, self.width, self.height, stroke=0, fill=1)
        arrows = E.shape_detail(self.plan) != "Out and back"
        for i, d in enumerate(self.days):
            if len(d) < 2:
                continue
            for w, col in ((5.2, colors.white), (3.0, DAY[i % len(DAY)])):
                path = c.beginPath()
                path.moveTo(*self.xy(d[0]))
                for p in d[1:]:
                    path.lineTo(*self.xy(p))
                c.setStrokeColor(col)
                c.setLineWidth(w)
                c.setLineCap(1)
                c.setLineJoin(1)
                c.drawPath(path, stroke=1, fill=0)
            if arrows:
                self._arrow(d, DAY[i % len(DAY)])
        # sights (dots now, names last so they never cover a campsite or trailhead name)
        sights = []
        for lm in K.plan_landmarks(self.plan):
            x, y = self.xy(lm["xy"])
            if not (0 <= x <= self.width and 0 <= y <= self.height):
                continue
            c.setFillColor(OCHRE)
            c.setStrokeColor(colors.white)
            c.setLineWidth(1.2)
            c.circle(x, y, 4.2, stroke=1, fill=1)
            sights.append((x, y, lm["name"]))
        # trailheads
        for code, word in ((self.plan.start, "Start"), (self.plan.end, "Finish")):
            if word == "Finish" and self.plan.end == self.plan.start:
                continue
            x, y = self.xy(self.P(code))
            c.setFillColor(colors.white)
            c.setStrokeColor(INK)
            c.setLineWidth(1.6)
            c.roundRect(x - 5.5, y - 5.5, 11, 11, 2.5, stroke=1, fill=1)
            name = self.net.trailheads[code]["name"]
            lab = f"{'Start & finish' if self.plan.start == self.plan.end else word}: {name}"
            self._label(x + 9, y - 3, lab, 8.5, INK, bold=True)
        # campsites
        seen = {}
        for i, cp in enumerate(self.plan.camps):
            seen.setdefault(cp, []).append(i + 1)
        for cp, nights in seen.items():
            x, y = self.xy(self.P(cp))
            c.setFillColor(FOREST)
            c.setStrokeColor(colors.white)
            c.setLineWidth(1.4)
            c.circle(x, y, 7, stroke=1, fill=1)
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 7.5)
            c.drawCentredString(x, y - 2.6, "&".join(map(str, nights)))
            self._label(x + 10, y + 1, f"{self.net.places[cp]['name']} ({cp})", 8.5, INK, bold=True)
        for x, y, name in sights:
            self._label(x + 6, y - 3, name, 7.5, OCHRE, bold=False, optional=True)
        c.setStrokeColor(colors.black)
        c.setLineWidth(1.5)
        c.rect(0, 0, self.width, self.height, stroke=1, fill=0)

    def _label(self, x, y, text, size, col, bold=False, optional=False):
        c = self.canv
        font = "Helvetica-Bold" if bold else "Helvetica"
        w = c.stringWidth(text, font, size)
        if x + w > self.width - 4:                        # keep labels on the map
            x = max(4, x - w - 20)
        r = (x - 2, y - 2.5, w + 4, size + 3)
        taken = getattr(self, "_taken", [])
        if optional and any(r[0] < a + cw and a < r[0] + r[2] and r[1] < b + ch and b < r[1] + r[3] for a, b, cw, ch in taken):
            return                                        # a sight's name that would cover another label
        self._taken = taken + [r]
        c.setFillColor(colors.Color(1, 1, 1, alpha=0.85))
        c.roundRect(x - 2, y - 2.5, w + 4, size + 3, 2, stroke=0, fill=1)
        c.setFillColor(col)
        c.setFont(font, size)
        c.drawString(x, y, text)

    def _arrow(self, d, col):
        import math
        c = self.canv
        pts = [self.xy(p) for p in d]
        total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
        if total < 60:
            return
        want, acc = total / 2, 0.0
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            L = math.dist((x1, y1), (x2, y2))
            if acc + L >= want and L:
                t = (want - acc) / L
                x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
                ang = math.atan2(y2 - y1, x2 - x1)
                c.saveState()
                c.translate(x, y)
                c.rotate(math.degrees(ang))
                c.setFillColor(colors.white)
                c.setStrokeColor(col)
                c.setLineWidth(1.2)
                c.circle(0, 0, 5, stroke=1, fill=1)
                p = c.beginPath()
                p.moveTo(-1.6, -2.4)
                p.lineTo(1.8, 0)
                p.lineTo(-1.6, 2.4)
                c.setLineWidth(1.4)
                c.drawPath(p, stroke=1, fill=0)
                c.restoreState()
                return
            acc += L


class Key(Flowable):
    """TREKK's key (day colours, nights, trailheads, sights) beside the NPS map's own key."""

    def __init__(self, width, height, plan):
        super().__init__()
        self.width, self.height, self.plan = width, height, plan

    def draw(self):
        c = self.canv
        nps_w = self.height * 870 / 1290
        try:
            c.drawImage(ImageReader(str(LEGEND)), 0, 0, nps_w, self.height)
        except Exception:
            nps_w = 0
        x = nps_w + 14
        c.setStrokeColor(colors.black)
        c.setLineWidth(1.5)
        c.rect(x, 0, self.width - x, self.height, stroke=1, fill=0)
        y = self.height - 16
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(x + 10, y, "Your trip")
        y -= 18
        for i, d in enumerate(self.plan.days):
            c.setStrokeColor(DAY[i % len(DAY)])
            c.setLineWidth(3)
            c.line(x + 10, y + 3, x + 34, y + 3)
            c.setFillColor(INK)
            c.setFont("Helvetica", 8.5)
            c.drawString(x + 40, y, f"Day {i + 1}" + (" (rest)" if d.layover else f" · {d.miles:g} mi"))
            y -= 13
        y -= 4
        c.setFillColor(FOREST)
        c.circle(x + 22, y + 3, 6, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 7)
        c.drawCentredString(x + 22, y + 0.6, "1")
        c.setFillColor(INK)
        c.setFont("Helvetica", 8.5)
        c.drawString(x + 40, y, "Campsite (night number)")
        y -= 15
        c.setFillColor(colors.white)
        c.setStrokeColor(INK)
        c.setLineWidth(1.4)
        c.roundRect(x + 17, y - 2, 10, 10, 2, stroke=1, fill=1)
        c.setFillColor(INK)
        c.drawString(x + 40, y, "Trailhead")
        y -= 15
        c.setFillColor(OCHRE)
        c.circle(x + 22, y + 3, 4, stroke=0, fill=1)
        c.setFillColor(INK)
        c.drawString(x + 40, y, "Sight to see")
        if E.shape_detail(self.plan) != "Out and back":
            y -= 15
            c.setFillColor(colors.white)
            c.setStrokeColor(DAY[0])
            c.circle(x + 22, y + 3, 5, stroke=1, fill=1)
            c.setFillColor(INK)
            c.drawString(x + 40, y, "Direction of travel")


# ---------------------------------------------------------------------------------------------------
def itinerary_pdf(net, trip: E.Trip, group: int, checked_at: str, row_label, name_of, ctx=None) -> bytes:
    ctx = ctx or {}
    plan = trip.plan
    det = E.detail(net, trip, group)
    st = det["stats"]
    buf = io.BytesIO()
    W = LETTER[0] - 1.2 * inch
    doc = SimpleDocTemplate(buf, pagesize=LETTER, leftMargin=0.6 * inch, rightMargin=0.6 * inch,
                            topMargin=0.5 * inch, bottomMargin=0.5 * inch,
                            title=f"{det['name']} itinerary", author="TREKK")
    out = []
    n = len(plan.camps)
    end = trip.start + dt.timedelta(days=n)
    when = f"{trip.start:%a %b} {trip.start.day} – {end:%a %b} {end.day}, {end.year}"
    sub = f"{when} · {n + 1} days / {n} night{'s' if n != 1 else ''} · {group} {'person' if group == 1 else 'people'}"
    out.append(Band(W, det["name"], sub, f"{st['miles']:.1f} mi · +{st['gain']:,} ft · {st['difficulty']}"))
    out.append(Spacer(1, 8))
    try:
        out.append(RouteMap(W, 5.6 * inch, plan, net))
    except Exception:                                       # a place without map coordinates: skip the map
        out.append(Paragraph("Map unavailable for this route.", SMALL))
    out.append(Spacer(1, 8))
    out.append(Key(W, 2.35 * inch, plan))
    out.append(Spacer(1, 6))
    out.append(Paragraph("Basemap: NPS Grand Canyon Backcountry Use Area Map (GRCA GIS). Route lines follow the map's trails "
                         "where TREKK could trace them; carry the NPS map or a topo map.", SMALL))
    out.append(PageBreak())

    # ---- day by day
    ex = K.experience(net, plan, trip.start)
    out.append(Paragraph(_esc(det["name"]), H1))
    out.append(Paragraph(f"{_esc(sub)}<br/>Experience: <b>{_esc(ex['label'])}</b> (NPS {ex['zone']} zone). {_esc(ex['about'])}"
                         + (f" <font color='#9C0006'><b>{_esc(ex['heat'])}</b></font>" if ex["heat"] else ""), BODY))
    out.append(Spacer(1, 4))
    out.append(_table([["Miles", "Up", "Down", "Difficulty", "Hardest day"],
                       [f"{st['miles']:.1f}", f"{st['gain']:,} ft", f"{st['loss']:,} ft", st["difficulty"],
                        f"Day {st['hardest_day']['day']}: {st['hardest_day']['miles']:g} mi, {st['hardest_day']['gain']:,} ft up"]],
                      [0.8 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch, W - 3.8 * inch]))
    th = det["trailheads"]
    out.append(Paragraph("Trailheads", H2))
    out.append(Paragraph(f"Start: <b>{_esc(th['start'])}</b> ({th['start_ft']:,} ft) · Finish: <b>{_esc(th['finish'])}</b> "
                         f"({th['finish_ft']:,} ft)" + (" · Different trailheads: plan a ride between them." if th["shuttle_needed"] else ""), BODY))
    for code in dict.fromkeys((plan.start, plan.end)):
        a = K.access_for(code)
        if a:
            out.append(Paragraph(f"<b>{_esc(net.trailheads[code]['name'])}:</b> {_esc(a['parking'])} {_esc(a['shuttle'])}", SMALL))

    out.append(Paragraph("Day by day", H2))
    rows = [["Day", "Route", "Miles", "Up / down", "Water at camp", "You'll see"]]
    cond, reports = ctx.get("cond"), ctx.get("reports")
    for i, d in enumerate(plan.days):
        date = trip.start + dt.timedelta(days=i)
        if d.layover:
            route, mi, gl = f"Rest day at {name_of(d.b)}", "0", "–"
        else:
            route, mi, gl = f"{name_of(d.a)} → {name_of(d.b)}", f"{d.miles:g}", f"+{d.gain:,} / −{d.loss:,} ft"
        if i < n:
            w = K.water(trip.nights[i].place, cond, reports, date)
            water = (w["line"] + (f" ({w['note']})" if w.get("note") else "") + (" · DRY CAMP: carry water" if w["level"] == "none" else "")) if w else "Ask the Backcountry Information Center"
            route += f" · camp {trip.nights[i].place}"
        else:
            water = "Hike out"
        see = ", ".join(lm["name"] for lm in K.day_landmarks(d)) or "–"
        rows.append([f"<b>{i + 1}</b><br/>{date:%a %b} {date.day}", _esc(route), mi, gl, _esc(water), _esc(see)])
    out.append(_table(rows, [0.75 * inch, 1.85 * inch, 0.5 * inch, 1.0 * inch, 1.55 * inch, W - 5.65 * inch]))
    wp = K.water_plan(net, plan, cond, reports, trip.start)
    out.append(Spacer(1, 4))
    out.append(Paragraph(f"<b>Water:</b> {_esc(wp['summary'])}. Treat all natural water. Piped water can be off without notice: "
                         "confirm with the Backcountry Information Center (grca_bic@nps.gov) before you go.", SMALL))

    out.append(Paragraph("Book the permit", H2))
    g = det["booking_guide"]
    steps = [f"Open {g['link']} (your start date is filled in).",
             f"Starting area: {g['starting_area']}" + ("" if g["starting_area_confirmed"] else " (not there? try the other starting areas)"),
             f"Set group size to {group}"]
    for i, x in enumerate(trip.nights):
        d = trip.start + dt.timedelta(days=i)
        if x.status == E.OPEN:
            big = "large group" in (x.division_name or "").lower()
            steps.append(f"Night {i + 1}, {d:%a %b} {d.day}: tap {name_of(x.place)}" + (f" (use the {row_label(x.division_name)} row)" if big else ""))
        elif x.status == E.WALKUP:
            steps.append(f"Night {i + 1}, {d:%a %b} {d.day}: {name_of(x.place)} is walk-up only")
        else:
            steps.append(f"Night {i + 1}, {d:%a %b} {d.day}: {name_of(x.place)} was full when checked")
    steps.append("Tap Book Now, then log in.")
    out.append(KeepTogether([Paragraph(f"{k + 1}. {_esc(s)}", BODY) for k, s in enumerate(steps)]))
    walk = [i + 1 for i, x in enumerate(trip.nights) if x.status in (E.WALKUP, E.CLOSED)]
    today = ctx.get("today") or dt.date.today()
    if trip.start < today + dt.timedelta(days=E.ONLINE_CUTOFF_DAYS):
        out.append(Paragraph("<b>Not bookable online:</b> this trip starts in the next 4 days. Book in person at the Backcountry Information Center.", BODY))
    elif walk:
        out.append(Paragraph(f"<b>Not bookable online:</b> night {', '.join(map(str, walk))} isn't sold online. Fill out the Hiker Information Form "
                             "(nps.gov/grca/planyourvisit/upload/Hiker_Information_Sheet.pdf) and email it to grca_bic@nps.gov. "
                             "Allow up to a week for rangers to process it.", BODY))
    c = det["cost"]
    out.append(Spacer(1, 6))
    out.append(Paragraph(f"Estimated cost: permit ${c['permit']} + camping ${c['camping']} "
                         f"({group} × {n} nights × ${E.FEE_PER_PERSON_NIGHT}) = <b>${c['total']}</b> "
                         f"(${c['total'] / group:,.2f} per person). {_esc(c['note'])}", BODY))
    out.append(Spacer(1, 10))
    out.append(Paragraph(f"Availability checked {_esc(checked_at)} (Arizona time). Spots change quickly; Recreation.gov is "
                         "the source of truth. Print your permit: you need it with you below the rim. Miles and "
                         "elevation come from NPS and USGS sources; always carry a map.", SMALL))
    doc.build(out)
    return buf.getvalue()
