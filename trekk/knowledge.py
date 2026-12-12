"""What TREKK knows about each campsite, trailhead and route beyond the permit data.

Everything here is data with a source (data/source/*.csv, data/map/*.json), never copied text:
  * campsites.csv        water source + reliability, toilet, river camp, views, shade, highlights, expert mentions
  * expert_routes.csv    trips on expert "best of" lists (Wildland Trekking, The Big Outside)
  * trailhead_access.csv parking and shuttles for each trailhead (Book page)
  * data/map/landmarks.json  viewpoints and sights, each placed on the NPS map from >= 2 sources
  * live: NPS water station status (trekk.conditions) and hiker water reports (Store.water_reports)

Experience: the NPS zone of each campsite (Corridor / Threshold / Primitive / Wild, from the network workbook);
a trip is rated by its hardest zone.

"Best match" score for a campsite plan (higher = better), all parts 0..1 and weighted:
  water every night 2.0 · campsite quality 2.0 (water, views, shade, toilet, river camp) · expert pick 1.5
  · popularity 1.0 (share of released nights that are booked up, from the latest availability)
  · logistics 0.5 (no ride needed, or a corridor shuttle connects the trailheads)
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "source"
MAP = ROOT / "data" / "map"

ZONES = ["Corridor", "Threshold", "Primitive", "Wild"]
EXPERIENCE = {
    "Corridor": ("First canyon trip OK", "Maintained corridor trails with ranger stations and toilets."),
    "Threshold": ("Grand Canyon experience recommended", "Unmaintained trails. Rangers suggest a corridor trip first."),
    "Primitive": ("Highly experienced", "Rough, faint trails and long dry stretches. For seasoned canyon hikers."),
    "Wild": ("Expert: route-finding", "No trail in places. Map, route-finding and scrambling skills needed."),
}
WATER_RANK = {"piped": 1.0, "perennial": 1.0, "river": 0.8, "seasonal": 0.35, "dry": 0.0}
CORRIDOR_THS = {"TH-BA", "TH-SK"}          # the Hikers' Express / Village shuttles connect these two


def _csv(name):
    p = SRC / name
    if not p.exists():
        return []
    with open(p, newline="") as f:
        return list(csv.DictReader(line for line in f if not line.lstrip().startswith("#")))


@lru_cache(maxsize=1)
def camps() -> dict:
    out = {}
    for r in _csv("campsites.csv"):
        r["views"] = int(r.get("views") or 1)
        r["shade"] = int(r.get("shade") or 0)
        r["expert"] = int(r.get("expert") or 0)
        r["toilet"] = r.get("toilet") == "yes"
        r["river_camp"] = r.get("river_camp") == "yes"
        out[r["code"]] = r
    return out


@lru_cache(maxsize=1)
def expert_routes() -> list:
    out = []
    for r in _csv("expert_routes.csv"):
        ths = r["trailheads"].split("|")
        out.append(dict(r, ths=frozenset(ths), loop=len(ths) == 2 and ths[0] == ths[1],
                        camps=[c for c in r["camps"].split(";") if c]))
    return out


@lru_cache(maxsize=1)
def access() -> dict:
    out = {}
    for r in _csv("trailhead_access.csv"):
        r["links"] = [tuple(x.split("|", 1)) for x in r["links"].split(";") if "|" in x]
        out[r["code"]] = r
    return out


def _json(name, default):
    p = MAP / name
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


@lru_cache(maxsize=1)
def landmarks() -> dict:
    return _json("landmarks.json", {})


@lru_cache(maxsize=1)
def locations() -> dict:
    return _json("locations.json", {})


@lru_cache(maxsize=1)
def geometry() -> dict:
    return _json("geometry.json", {})


# =====================================================================================================
# Experience
# =====================================================================================================
def zone_of(net, code):
    return (net.places.get(code) or {}).get("zone")


def experience(net, plan, start: dt.date | None = None):
    """dict(zone, label, about, heat) for a plan: its hardest NPS zone; heat = summer warning text or ''."""
    zs = [zone_of(net, c) for c in plan.camps]
    zs = [z for z in zs if z in ZONES] or ["Threshold"]
    z = max(zs, key=ZONES.index)
    label, about = EXPERIENCE[z]
    heat = ""
    if start and z in ("Primitive", "Wild"):
        days = [start + dt.timedelta(days=i) for i in range(len(plan.camps) + 1)]
        if any(d.month in (6, 7, 8) for d in days):
            heat = "Summer: dangerous heat and few water sources on this route. Rangers advise against it June–August."
    return dict(zone=z, label=label, about=about, heat=heat)


def experience_ok(net, plan, level: str) -> bool:
    """level = '' (any) | 'new' (no canyon backpacking yet) | 'gc' (has backpacked here) | 'expert' (off-trail too)."""
    z = experience(net, plan)["zone"]
    allowed = {"new": ["Corridor"], "gc": ["Corridor", "Threshold", "Primitive"], "expert": ZONES}.get(level)
    return allowed is None or z in allowed


# =====================================================================================================
# Water
# =====================================================================================================
def water(code, cond=None, reports=None, on: dt.date | None = None):
    """What to expect for water at a campsite. Returns dict(source, line, level, note) or None (no data).
    level: good | ok | low | none. Piped water status comes from the NPS water status (conditions)."""
    c = camps().get(code)
    if not c:
        return None
    kind = c["water_type"]
    src = c["water_source"]
    season = c["water_season"]
    words = {"perennial": "flows year-round", "river": "Colorado River", "seasonal": season or "seasonal",
             "dry": "no water", "piped": "piped tap"}
    line = f"{src} · {words.get(kind, kind)}" if kind != "river" else f"{src} · silty, settle it first"
    level = {"perennial": "good", "piped": "good", "river": "ok", "seasonal": "low", "dry": "none"}.get(kind, "ok")
    if kind == "seasonal" and on and on.month in (5, 6, 7, 8, 9):
        level = "none" if season in ("unreliable", "not recommended", "after rain only") else "low"
    note = ""
    tap = None
    if cond is not None:
        st = cond.water().get(code)
        if st:
            tap = st[0]
            pd = cond.page_date()
            when = f"NPS, {pd:%b} {pd.day}" if pd else "NPS"
            note = f"Tap {'ON' if tap == 'on' else 'OFF'} ({when})"
    rep = (reports or {}).get(code)
    if rep:
        d = dt.date.fromisoformat(rep["seen_on"])
        note = (note + " · " if note else "") + f"Hiker report {d:%b} {d.day}: {rep['status']}"
        if rep["status"] == "dry":
            level = "none"
        elif rep["status"] == "low" and level == "good":
            level = "ok"
    if kind != "dry":
        line += " · treat it"
    return dict(source=src, line=line, level=level, note=note, tap=tap, about=c["water_note"], kind=kind)


def water_plan(net, plan, cond=None, reports=None, start=None):
    """Per night water + a one-line summary ('Water every night' / '1 dry camp: carry water for Horn Creek')."""
    nights = []
    for i, c in enumerate(plan.camps):
        on = start + dt.timedelta(days=i) if start else None
        nights.append((c, water(c, cond, reports, on)))
    dry = [c for c, w in nights if w and w["level"] == "none"]
    low = [c for c, w in nights if w and w["level"] == "low"]
    unknown = [c for c, w in nights if not w]
    name = lambda c: net.places[c]["name"]
    if not dry and not low and not unknown:
        summary = "Water every night"
    elif dry:
        summary = (f"{len(dry)} dry camp{'s' if len(dry) > 1 else ''}: carry water for "
                   + " and ".join(dict.fromkeys(name(c) for c in dry)))
    elif low:
        summary = "Seasonal water at " + " and ".join(dict.fromkeys(name(c) for c in low)) + ": check before you go"
    else:
        summary = "No water details for " + " and ".join(dict.fromkeys(name(c) for c in unknown)) + ": ask the Backcountry Information Center"
    return dict(nights=nights, summary=summary, every_night=not dry and not low and not unknown)


# =====================================================================================================
# Landmarks
# =====================================================================================================
def day_landmarks(day):
    """Landmarks you pass (or can side-hike to) on one day: anchored on a node of the day's route,
    or on a step of it (A>B)."""
    if day.layover:
        return [lm for lm in landmarks().values() if lm["anchor"] == day.b]
    ids = list(day.route_nodes)
    steps = {f"{a}>{b}" for a, b in zip(ids, ids[1:])} | {f"{b}>{a}" for a, b in zip(ids, ids[1:])}
    out = []
    for k, lm in landmarks().items():
        a = lm["anchor"]
        if ">" in a and a in steps:
            out.append(dict(lm, id=k))
        elif ">" not in a and a in ids and (a != ids[0] or a.startswith("TH-")):   # a camp you start from was yesterday's
            out.append(dict(lm, id=k))
    order = {n: i for i, n in enumerate(ids)}
    out.sort(key=lambda lm: order.get(lm["anchor"].split(">")[0], 0))
    return out


def plan_landmarks(plan):
    seen, out = set(), []
    for d in plan.days:
        for lm in day_landmarks(d):
            if lm["id"] not in seen:
                seen.add(lm["id"])
                out.append(lm)
    return out


# =====================================================================================================
# Expert picks and "Best match"
# =====================================================================================================
def expert_matches(plan, shape=None) -> list:
    ths = frozenset((plan.start, plan.end))
    out = []
    for r in expert_routes():
        if r["loop"]:
            if shape is None:
                from .engine import shape_detail
                shape = shape_detail(plan)
            ok = plan.start == plan.end and plan.start in r["ths"] and shape == "Loop"
        else:
            ok = ths == r["ths"]
        need = min(2, len(r["camps"]), len(plan.camps))
        if ok and (not r["camps"] or len(set(r["camps"]) & set(plan.camps)) >= need):
            out.append(r)
    return out


def camp_quality(code) -> float:
    c = camps().get(code)
    if not c:
        return 0.3
    w = WATER_RANK.get(c["water_type"], 0.3)
    return min(1.0, 0.45 * w + 0.25 * (c["views"] - 1) / 2 + 0.1 * c["shade"] / 2 + 0.1 * c["toilet"]
               + 0.1 * c["river_camp"])


def score(plan, demand=None, every_night=None, shape=None):
    """(score, reasons) for a plan. demand = {camp: 0..1 share of released nights booked up}."""
    reasons = []
    wp = every_night if every_night is not None else all(
        (camps().get(c) or {}).get("water_type") in ("perennial", "piped", "river") for c in plan.camps)
    if wp:
        reasons.append("Water every night")
    q = sum(camp_quality(c) for c in plan.camps) / len(plan.camps)
    ex = expert_matches(plan, shape)
    if ex:
        reasons.append("Expert pick")
    pop = sum((demand or {}).get(c, 0.0) for c in plan.camps) / len(plan.camps)
    logistics = 1.0 if plan.start == plan.end or {plan.start, plan.end} <= CORRIDOR_THS else 0.0
    if any((camps().get(c) or {}).get("river_camp") for c in plan.camps):
        reasons.append("River camp")
    views = [(camps().get(c) or {}).get("views", 1) for c in plan.camps]
    if views and max(views) >= 3:
        reasons.append("Big views")
    s = 2.0 * wp + 2.0 * q + 1.5 * bool(ex) + 1.0 * pop + 0.5 * logistics
    return round(s, 4), reasons


def access_for(code):
    return access().get(code)


@lru_cache(maxsize=1)
def wildlife() -> dict:
    """Animals and food storage for the park (data/source/wildlife.csv)."""
    out = dict(animals=[], storage=[])
    for r in _csv("wildlife.csv"):
        if r["kind"] == "animal":
            out["animals"].append(r)
        elif r["kind"].startswith("storage:"):
            out["storage"].append(dict(r, value=r["kind"].split(":", 1)[1]))
    return out
