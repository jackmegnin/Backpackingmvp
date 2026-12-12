#!/usr/bin/env python3
"""
TREKK route finder - Grand Canyon backcountry (Recreation.gov permit 4675337)

Turns the two back-end workbooks into the data the wireframes show:

    grand_canyon_network.xlsx       (the map half: places, links, trail segments)
  + grand_canyon_availability.xlsx  (the calendar half: spots left per division per night)
  + a search (where / when / nights / group / filters)
  = Results (route folders) -> Ways to camp it (campsite plans) -> Trip detail -> Book guide

The pipeline, in plain words
----------------------------
 1. LOAD      Read both workbooks into plain Python objects.
 2. VERIFY    Check every hiking day ("link") against the trail graph and the NPS
              use-area map: both ends exist, the route follows real trail segments,
              miles / gain / loss / effort add up. Anything that fails is left out.
 3. GRAPH     Build a one-way "day graph": each edge is one allowed day of hiking
              (trailhead -> camp, camp -> camp, camp -> trailhead). Reverse
              direction swaps gain/loss and uses effort_reverse.
 4. PLANS     Walk the graph to list every campsite plan (no dates yet):
              start trailhead -> camp 1 -> ... -> camp N -> end trailhead,
              obeying the park's next-night list, layover rules and stay limits.
 5. DATES     Slide each plan across the search window. For each start date, look
              up every night's status for the group size: open / full / walk-up /
              closed / not released. Keep "all open" trips and (optionally) trips
              with exactly one full night to watch.
 6. RATE      Score each trip: per-day miles, gain, loss, effort; hardest day sets
              the difficulty (Easy / Moderate / Hard); totals; loop or point to point.
 7. GROUP     Folder = same start and finish trailheads (same trail, different
              campsites). Each folder holds its plans; each plan holds its dates.
 8. SCREENS   Shape the output for Results, Ways to camp it, Trip detail and the
              Recreation.gov booking guide (starting area + each night's row).

Usage
-----
  python3 -m trekk.engine --network grand_canyon_network.xlsx \
      --availability grand_canyon_availability.xlsx \
      --nights 3 --from 2026-12-10 --until 2026-12-20 --group 2 \
      --difficulty Moderate --out results.json

  python3 -m trekk.engine ... --months 2026-11,2026-12,2027-01 --nights 3
  python3 -m trekk.engine ... --in 2026-12-15 --out-date 2026-12-18
  python3 -m trekk.engine ... --min-nights 2 --max-nights 4 --include-watch

Only the standard library and openpyxl are needed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from collections import defaultdict
from dataclasses import dataclass, field

import openpyxl

# ----------------------------------------------------------------------------
# Settings (all in one place so product decisions are easy to change)
# ----------------------------------------------------------------------------
# MVP scope: Grand Canyon, South Rim - the four inner-canyon trailheads.
MVP_TRAILHEADS = ["TH-HER", "TH-BA", "TH-SK", "TH-GV"]
TRAILHEAD_SHORT = {"TH-HER": "Hermit", "TH-BA": "Bright Angel", "TH-SK": "South Kaibab",
                   "TH-GV": "Grandview", "TH-NK": "North Kaibab", "TH-TAN": "Tanner",
                   "TH-NH": "New Hance", "TH-SC": "South Canyon", "TH-SOW": "Sowats Point",
                   "TH-SWP": "Swamp Point", "TH-RID": "Rider Canyon", "TH-SOAP": "Soap Creek",
                   "TH-ER": "Eremita Mesa", "TH-CF": "Cape Final", "TH-MP": "Bill Hall", "TH-IH": "Thunder River",
                   "TH-SB": "South Bass", "TH-NAN-W": "Nankoweap", "TH-NAN-N": "Nankoweap (north)",
                   "TH-DV": "Desert View"}

MAX_DAY_MILES = 16.0          # same cap the network used for trailhead links
MAX_DAY_EFFORT = 9.5          # above this a day is too hard to suggest
DIFFICULTY_TIERS = [("Easy", 0.0, 5.5), ("Moderate", 5.5, 7.5), ("Hard", 7.5, 99.0)]
ONLINE_CUTOFF_DAYS = 5        # Recreation.gov books online until 5 days before start
DEFAULT_MAX_NIGHTS = 5        # "Any length" search
MAX_LAYOVERS = 1              # at most one rest day per trip (keeps plans realistic)
MAX_OPTIONS_PER_ROUTE = 40    # Ways to camp it shows the best 40; the count shows all
FEE_PER_PERMIT = 10           # NPS: $10 per permit
FEE_PER_PERSON_NIGHT = 15     # NPS: $15 per person per night below the rim
RECGOV_PERMIT = "https://www.recreation.gov/permits/4675337"
RECGOV_GRID = RECGOV_PERMIT + "/registration/detailed-availability?date={date}"

# Recreation.gov "Select a Starting Area" button for the first night's camp.
# Confirmed = seen on the live Recreation.gov grid (Nov 18 2026; BM7 confirmed by the TREKK team). Others fall back
# to the NPS zone of the place and are marked unconfirmed.
START_AREA_CONFIRMED = {
    "CIG": "Classic GC Hike - via South Rim", "CBG": "Classic GC Hike - via South Rim",
    "CCG": "Classic GC Hike - via North Rim",
    "BM7": "Requires Prev GC Experience", "BL4": "Requires Prev GC Experience", "BL5": "Requires Prev GC Experience",
    "BL6": "Requires Prev GC Experience", "BL7": "Requires Prev GC Experience",
    "AK9": "Requires Prev GC Experience", "BJ9": "Requires Prev GC Experience",
}
START_AREA_BY_ZONE = {"Corridor": "Classic GC Hike - via South Rim",
                      "Threshold": "Requires Prev GC Experience",
                      "Primitive": "Requires Adv GC Experience or Unusual",
                      "Wild": "Requires Adv GC Experience or Unusual"}

# Use-area codes printed on the NPS Backcountry Use Area map (useAreaMap.pdf).
# Campgrounds (CIG, CBG, CCG) are drawn as campground symbols, not codes.
NPS_MAP_CODES = set("""AC9 AD9 AE9 AF9 AG9 AH9 AJ9 AK9 AM9 AN9 AP9 AQ9 AR9 AS9 AT9 AU9 AV9 AW7
AW8 AX7 AY9 AZ9 BA9 BB9 BC9 BD9 BE9 BF5 BG9 BH9 BJ9 BL4 BL5 BL6 BL7 BL8 BM7 BM8 BN9 BO9 BP9
BQ9 BR9 BS9 BT9 BU9 LA9 LB9 NA0 NA1 NB9 NC9 ND9 NF9 NG9 NH1 NJ0 NJ1 NJ2 NK9 SA9 SB9 SC9 SE0
SE1 SE2 SE3 SF9 SG9""".split())

# Night status, best to worst (used to pick a place's best division for a night)
OPEN, WATCH_FULL, WALKUP, CLOSED, UNRELEASED = "open", "full", "walk-up", "closed", "not released"
STATUS_RANK = {OPEN: 0, WATCH_FULL: 1, WALKUP: 2, CLOSED: 3, UNRELEASED: 4}

# Link statuses the route finder can rate
RATED = "Complete"                        # miles + elevation along the trail (NPS tables)
CAMP_TO_CAMP = "Miles + camp elevations"  # NPS miles; gain/loss = tonight's camp - last night's camp
USE_CAMP_TO_CAMP = True                   # set False to use fully measured links only
RIVER_ROUTE = "River miles + camp elevations"   # camp-to-camp along the river (river miles, not walking miles)
USE_RIVER_ROUTES = False                  # off by default; --include-river-routes turns it on


# ----------------------------------------------------------------------------
# 1. LOAD
# ----------------------------------------------------------------------------
def _sheet(wb, name):
    rows = list(wb[name].iter_rows(values_only=True))
    head = rows[0]
    return [dict(zip(head, r)) for r in rows[1:] if r and r[0] is not None]


@dataclass
class Network:
    places: dict        # place_code -> row
    divisions: dict     # division_id -> row
    links: list         # Links rows
    trailheads: dict    # trailhead_id -> row
    nodes: dict         # node_id -> row
    segments: dict      # (node_a, node_b) -> row, both directions


def load_network(path) -> Network:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    segs = {}
    for s in _sheet(wb, "Segments"):
        segs[(s["node_a"], s["node_b"])] = s
        segs[(s["node_b"], s["node_a"])] = s
    SEGMENTS.clear()
    SEGMENTS.update(segs)
    return Network(
        places={p["place_code"]: p for p in _sheet(wb, "Places")},
        divisions={str(d["division_id"]): d for d in _sheet(wb, "Divisions")},
        links=_sheet(wb, "Links"),
        trailheads={t["trailhead_id"]: t for t in _sheet(wb, "Trailheads")},
        nodes={n["node_id"]: n for n in _sheet(wb, "Nodes")},
        segments=segs,
    )


@dataclass
class Availability:
    cells: dict          # (division_id, date) -> dict(groups, people, total, walkup, hidden, season)
    dates: list          # every date in the scrape, sorted
    checked_at: str      # when the scrape finished


def load_availability(path) -> Availability:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    cells = {}
    for r in _sheet(wb, "Raw"):
        key = (str(r["Division ID"]), dt.date.fromisoformat(str(r["Date"])[:10]))
        c = cells.setdefault(key, dict(walkup=bool(r["Show walk-up"]), hidden=bool(r["Hidden"]),
                                       season=r["Season"]))
        kind = "groups" if str(r["Quota type"]).startswith("Groups") else "people"
        c[kind] = r["Remaining"]
        c[kind + "_total"] = r["Total"]
    log = {r[0]: r[1] for r in wb["Run Log"].iter_rows(values_only=True) if r and r[0]}
    return Availability(cells=cells, dates=sorted({d for _, d in cells}),
                        checked_at=str(log.get("Finished", "")))


# ----------------------------------------------------------------------------
# 2. VERIFY - every hiking day must match the trail graph and the NPS map
# ----------------------------------------------------------------------------
def effort(miles, gain, loss, avg_elev):
    """The network's effort formula for one day (README of the network workbook)."""
    e = avg_elev or 0
    a = 20.897 / (8e-21 * e**5 - 2e-16 * e**4 + 2e-12 * e**3 + 4e-9 * e**2 - 0.0008 * e + 20.897)
    return miles**1.5 / 7.3 + (2 / 3 * gain * a**3 + 1 / 3 * loss) * 0.001


def verify_links(net: Network):
    """Returns (good_links, problems). A link is kept only if every check passes."""
    good, problems = [], []
    for l in net.links:
        why = []
        estimated = l["status"] in (CAMP_TO_CAMP, RIVER_ROUTE)
        allowed = (l["status"] == CAMP_TO_CAMP and USE_CAMP_TO_CAMP) or (l["status"] == RIVER_ROUTE and USE_RIVER_ROUTES)
        if l["status"] != RATED and not allowed:
            why.append(f"status is '{l['status']}' (no miles+elevation to rate it)")
        ends_ok = all(x in net.places or x in net.trailheads for x in (l["from_id"], l["to_id"]))
        if not ends_ok:
            why.append("an end is not a known place or trailhead")
        for x in (l["from_id"], l["to_id"]):
            p = net.places.get(x)
            if p and p["kind"] != "Campground" and x not in NPS_MAP_CODES and not p.get("bookable_division_ids"):
                why.append(f"{x} is not on the NPS use-area map and has no Recreation.gov division")
        ids = (l["route_node_ids"] or "").split(",") if l["route_node_ids"] else []
        if not why and ids:
            first, last = net.nodes.get(ids[0]), net.nodes.get(ids[-1])
            if not (ids[0] == l["from_id"] or (first and first["place_code"] == l["from_id"])):
                why.append("route does not start at the link's start")
            if not (ids[-1] == l["to_id"] or (last and last["place_code"] == l["to_id"])):
                why.append("route does not end at the link's end")
            pairs = list(zip(ids, ids[1:]))
            gaps = [p for p in pairs if p not in net.segments]
            if estimated:                      # no trail segments: check the camp-to-camp rule instead
                ea, eb = net.nodes[ids[0]]["elevation_ft"], net.nodes[ids[-1]]["elevation_ft"]
                if ea is None or eb is None:
                    why.append("camp elevation missing")
                elif (max(eb - ea, 0), max(ea - eb, 0)) != (l["gain_ft"], l["loss_ft"]):
                    why.append("gain/loss is not the camp-to-camp difference")
                elif abs(effort(l["miles"], l["gain_ft"], l["loss_ft"], l["avg_elev_ft"]) - l["effort_forward"]) > 0.05:
                    why.append("effort does not match the formula")
            elif gaps:
                why.append(f"no trail segment between {gaps[0][0]} and {gaps[0][1]}")
            else:
                seg_mi = sum(net.segments[p]["miles"] for p in pairs)
                if l["miles"] + 0.05 < seg_mi:
                    why.append(f"miles {l['miles']} shorter than trail sum {seg_mi:.1f}")
                g = lo = 0
                for a, b in pairs:
                    ea, eb = net.nodes[a]["elevation_ft"], net.nodes[b]["elevation_ft"]
                    if ea is not None and eb is not None:
                        g += max(eb - ea, 0)
                        lo += max(ea - eb, 0)
                if abs(g - l["gain_ft"]) > 5 or abs(lo - l["loss_ft"]) > 5:
                    why.append("gain/loss do not match node elevations")
                ef = effort(l["miles"], l["gain_ft"], l["loss_ft"], l["avg_elev_ft"])
                if abs(ef - l["effort_forward"]) > 0.05:
                    why.append("effort does not match the formula")
        elif not why:
            why.append("no route_node_ids")
        (problems.append((l["link_id"], why)) if why else good.append(l))
    return good, problems


# ----------------------------------------------------------------------------
# 3. GRAPH - one edge per allowed day of hiking, in both directions
# ----------------------------------------------------------------------------
@dataclass(frozen=True)
class Day:
    a: str
    b: str
    miles: float
    gain: int
    loss: int
    effort: float
    trails: str
    route_nodes: tuple
    layover: bool = False
    camp_to_camp: bool = False     # gain/loss is tonight's camp minus last night's (no trail profile)


def build_day_graph(net: Network, links):
    out = defaultdict(list)
    for l in links:
        nodes = tuple((l["route_node_ids"] or "").split(","))
        est = l["status"] in (CAMP_TO_CAMP, RIVER_ROUTE)
        out[l["from_id"]].append(Day(l["from_id"], l["to_id"], l["miles"], l["gain_ft"], l["loss_ft"],
                                     l["effort_forward"], l["trails"] or "", nodes, camp_to_camp=est))
        out[l["to_id"]].append(Day(l["to_id"], l["from_id"], l["miles"], l["loss_ft"], l["gain_ft"],
                                   l["effort_reverse"], l["trails"] or "", nodes[::-1], camp_to_camp=est))
    return out


def stay_limit(place, season="Low"):
    """Max nights at one place in a trip. Blank in the data = not published."""
    if season == "Low" and place.get("stay_limit_low_season"):
        return int(place["stay_limit_low_season"])
    if place.get("stay_limit_high_season"):
        return int(place["stay_limit_high_season"])
    return 2 if place.get("can_repeat_night") else 1


# ----------------------------------------------------------------------------
# 4. PLANS - every campsite plan, before looking at dates
# ----------------------------------------------------------------------------
@dataclass
class Plan:
    start: str
    end: str
    camps: tuple          # one place code per night (repeats = layover nights)
    days: tuple           # Day objects, len = nights + 1

    @property
    def key(self):
        return f"{self.start}>{'-'.join(self.camps)}>{self.end}"

    @property
    def hardest(self):
        return max(self.days, key=lambda d: d.effort)


def enumerate_plans(net: Network, graph, start_ths, end_ths, min_nights, max_nights, allow_layovers=True,
                    allowed=None):
    """allowed = optional set of place codes a plan may camp at (None = every place)."""
    plans = []
    trailheads = set(net.trailheads)

    def extend(camps, days):
        n = len(camps)
        here = camps[-1]
        if n >= min_nights:                                  # hike out from here
            for d in graph[here]:
                if d.b in end_ths and ok_day(d):
                    plans.append(Plan(days[0].a, d.b, tuple(camps), tuple(days + [d])))
        if n == max_nights:
            return
        place = net.places[here]
        layovers = sum(1 for d in days if d.layover)
        if (allow_layovers and layovers < MAX_LAYOVERS and place.get("can_repeat_night")
                and camps.count(here) < stay_limit(place)):
            rest = Day(here, here, 0.0, 0, 0, 0.0, "Layover", (here,), layover=True)
            extend(camps + [here], days + [rest])
        for d in graph[here]:                                # move to the next camp
            nxt = d.b
            if nxt in trailheads or nxt in camps or not ok_day(d) or (allowed is not None and nxt not in allowed):
                continue                                     # no revisits, no passing a trailhead
            extend(camps + [nxt], days + [d])

    def ok_day(d):
        return d.miles <= MAX_DAY_MILES and d.effort <= MAX_DAY_EFFORT

    for th in start_ths:
        for d in graph[th]:
            if d.b in net.places and ok_day(d) and (allowed is None or d.b in allowed):
                extend([d.b], [d])
    return plans


# ----------------------------------------------------------------------------
# 5. DATES - nightly status for the group, then slide plans across the window
# ----------------------------------------------------------------------------
@dataclass
class Night:
    date: dt.date
    place: str
    status: str
    spots: int = 0                 # groups remaining (what the Recreation.gov grid shows)
    people_left: int = 0
    division_id: str = ""
    division_name: str = ""
    season: str = "Low"


class NightLookup:
    """Answers 'can a group of N stay at place P on date D?' using the best division."""

    def __init__(self, net: Network, avail: Availability, group: int):
        self.net, self.avail, self.group = net, avail, group
        self.by_place = defaultdict(list)
        for did, d in net.divisions.items():
            if d["use_in_app"] and d["group_min"] <= group <= d["group_max"]:
                self.by_place[d["place_code"]].append(did)
        self.cache = {}

    def night(self, place, date) -> Night:
        k = (place, date)
        if k in self.cache:
            return self.cache[k]
        best = Night(date, place, UNRELEASED)
        for did in self.by_place.get(place, []):
            c = self.avail.cells.get((did, date))
            n = self._one(did, date, c)
            if (STATUS_RANK[n.status], -n.spots) < (STATUS_RANK[best.status], -best.spots):
                best = n
        self.cache[k] = best
        return best

    def _one(self, did, date, c) -> Night:
        name = self.net.divisions[did]["division_name"]
        place = self.net.divisions[did]["place_code"]
        if c is None or c.get("groups") is None:
            return Night(date, place, UNRELEASED, division_id=did, division_name=name)
        base = dict(division_id=did, division_name=name, season=c.get("season") or "Low")
        if c["hidden"] or not c.get("groups_total"):
            return Night(date, place, CLOSED, **base)
        if c["walkup"]:
            return Night(date, place, WALKUP, **base)
        if c["groups"] >= 1 and (c.get("people") or 0) >= self.group:
            return Night(date, place, OPEN, spots=c["groups"], people_left=c["people"], **base)
        return Night(date, place, WATCH_FULL, spots=0, people_left=c.get("people") or 0, **base)


@dataclass
class Trip:
    plan: Plan
    start: dt.date
    nights: list                     # Night per night
    status: str                      # "open" or "watch"

    @property
    def end(self):
        return self.start + dt.timedelta(days=len(self.nights))

    @property
    def fewest_spots(self):
        return min((n.spots for n in self.nights if n.status == OPEN), default=0)

    @property
    def id(self):
        return f"{self.plan.key}@{self.start.isoformat()}"


def search_window(args, avail: Availability):
    """Returns (first allowed start, last allowed hike-out day, exact start or None)."""
    today = dt.date.fromisoformat(args.today) if args.today else dt.date.fromisoformat(avail.checked_at[:10])
    earliest = today + dt.timedelta(days=ONLINE_CUTOFF_DAYS)       # online booking cutoff
    if args.in_date:                                                # Exact days: IN / OUT
        s = dt.date.fromisoformat(args.in_date)
        return max(s, earliest), dt.date.fromisoformat(args.out_date), s
    if args.months:                                                 # Flexible: whole months
        ms = sorted(dt.date.fromisoformat(m + "-01") for m in args.months.split(","))
        last = ms[-1]
        nxt = (last.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        return max(ms[0], earliest), nxt - dt.timedelta(days=1), None
    if args.date_from:                                              # Flexible: date range
        return (max(dt.date.fromisoformat(args.date_from), earliest),
                dt.date.fromisoformat(args.date_until), None)
    return earliest, today + dt.timedelta(days=183), None           # Any time, next 6 months


def match_dates(plans, lookup: NightLookup, first, last, exact_start, include_watch):
    trips = []
    for plan in plans:
        n = len(plan.camps)
        starts = [exact_start] if exact_start else \
                 [first + dt.timedelta(days=i) for i in range((last - first).days - n + 1)]
        for s in starts:
            if s is None or s < first or s + dt.timedelta(days=n) > last:
                continue
            nights, bad = [], []
            for i, c in enumerate(plan.camps):
                x = lookup.night(c, s + dt.timedelta(days=i))
                nights.append(x)
                if x.status != OPEN:
                    bad.append(x)
                    if not include_watch or len(bad) > 1 or x.status != WATCH_FULL:
                        break                                   # this start date can't work
            if len(nights) < len(plan.camps) or not season_limits_ok(lookup.net, plan, nights):
                continue
            if not bad:
                trips.append(Trip(plan, s, nights, "open"))
            elif include_watch and len(bad) == 1 and bad[0].status == WATCH_FULL:
                trips.append(Trip(plan, s, nights, "watch"))   # one full night: watch for a cancellation
    return trips


def season_limits_ok(net, plan, nights):
    for c in set(plan.camps):
        season = next(x.season for x in nights if x.place == c)
        if plan.camps.count(c) > stay_limit(net.places[c], season):
            return False
    return True


# ----------------------------------------------------------------------------
# 6. RATE - difficulty and numbers the cards show
# ----------------------------------------------------------------------------
def tier(e):
    return next(name for name, lo, hi in DIFFICULTY_TIERS if lo <= e < hi)


OUT_AND_BACK_SHARE = 0.5      # share of the way back (by miles) that retraces the way out


def _legs(plan: Plan, segments=None):
    """[(node a, node b, miles)] for every trail step of the plan, in hiking order."""
    out = []
    for d in plan.days:
        if d.layover:
            continue
        ids = list(d.route_nodes) or [d.a, d.b]
        pairs = list(zip(ids, ids[1:]))
        if not pairs:
            continue
        seg = [(segments or {}).get((a, b), {}).get("miles") or (segments or {}).get((b, a), {}).get("miles")
               for a, b in pairs]
        known = sum(x for x in seg if x)
        if not all(seg) or not known:
            seg = [d.miles / len(pairs)] * len(pairs)
        else:
            seg = [x * d.miles / known for x in seg]
        out += [(a, b, m) for (a, b), m in zip(pairs, seg)]
    return out


SEGMENTS = {}                 # set by load_network: shape_detail measures trail steps with the network's miles


def shape_detail(plan: Plan, segments=None):
    """Point to point: different trailheads. Same trailhead: split the hike at half its miles; if at least
    half of the way back (by miles) walks trail already walked on the way out it is an out and back,
    otherwise a loop (the way back from halfway doesn't repeat the trail)."""
    if plan.start != plan.end:
        return "Point to point"
    legs = _legs(plan, segments if segments is not None else SEGMENTS)
    total = sum(m for _, _, m in legs)
    if not total:
        return "Out and back"
    half, acc, out_edges, back = total / 2, 0.0, set(), []
    for a, b, m in legs:
        if acc + m <= half + 1e-9:
            out_edges.add(frozenset((a, b)))
        elif acc >= half - 1e-9:
            back.append((a, b, m))
        else:                                    # the step that crosses halfway: split it
            out_edges.add(frozenset((a, b)))
            back.append((a, b, acc + m - half))
        acc += m
    back_miles = sum(m for _, _, m in back)
    retraced = sum(m for a, b, m in back if frozenset((a, b)) in out_edges)
    return "Out and back" if back_miles and retraced / back_miles >= OUT_AND_BACK_SHARE else "Loop"


def plan_stats(plan: Plan):
    hike = [d for d in plan.days if not d.layover]
    h = plan.hardest
    return dict(
        nights=len(plan.camps),
        miles=round(sum(d.miles for d in hike), 1),
        gain=sum(d.gain for d in hike),
        loss=sum(d.loss for d in hike),
        difficulty=tier(h.effort),
        hardest_day=dict(day=plan.days.index(h) + 1, miles=h.miles, gain=h.gain, effort=round(h.effort, 2)),
        shape="Loop" if plan.start == plan.end else "Point to point",
        shape_detail=shape_detail(plan),
        layovers=sum(1 for d in plan.days if d.layover),
    )


def profile(net: Network, plan: Plan):
    """Elevation chart points + mile markers. Segment miles are scaled to the day's miles."""
    pts, camp_marks, cum = [], [dict(mile=0.0, label=net.trailheads[plan.start]["name"])], 0.0
    for i, d in enumerate(plan.days):
        if d.layover:
            continue
        ids = list(d.route_nodes)
        seg = [net.segments[(a, b)]["miles"] if (a, b) in net.segments else d.miles / max(len(ids) - 1, 1)
               for a, b in zip(ids, ids[1:])]
        scale = d.miles / sum(seg) if sum(seg) else 1
        m = cum
        for j, nid in enumerate(ids):
            if j:
                m += seg[j - 1] * scale
            if pts and j == 0:
                continue
            e = net.nodes[nid]["elevation_ft"]
            if e is not None:
                pts.append(dict(mile=round(m, 2), elev=e, node=nid))
        cum += d.miles
        label = net.places[d.b]["name"] if d.b in net.places else net.trailheads[d.b]["name"]
        camp_marks.append(dict(mile=round(cum, 1), label=label, night=i + 1 if i < len(plan.camps) else None))
    camp_elevs = [net.places[c]["elevation_ft"] or (net.nodes.get(c) or {}).get("elevation_ft") for c in plan.camps]
    camp_elevs = [e for e in camp_elevs if e]
    return dict(points=pts, mile_markers=camp_marks,
                lowest_camp_ft=min(camp_elevs) if camp_elevs else None,
                highest_point_ft=max(p["elev"] for p in pts) if pts else None)


def geometry(net: Network, plan: Plan):
    """Line for the interactive map: route nodes with coordinates (falls back to the place's)."""
    line, missing = [], []
    for k, d in enumerate(plan.days):
        if d.layover:
            continue
        for nid in d.route_nodes:
            n = net.nodes.get(nid, {})
            lat, lon = n.get("lat"), n.get("lon")
            if lat is None and n.get("place_code") in net.places:
                p = net.places[n["place_code"]]
                lat, lon = p["lat"], p["lon"]
            if lat is None:
                missing.append(nid)
            if not line or line[-1]["node"] != nid:
                line.append(dict(node=nid, day=k + 1, lat=lat, lon=lon))
    return dict(line=line, missing_coords=sorted(set(missing)))


# ----------------------------------------------------------------------------
# 7 + 8. GROUP and shape the screens
# ----------------------------------------------------------------------------
def route_name(plan):
    a, b = TRAILHEAD_SHORT.get(plan.start, plan.start), TRAILHEAD_SHORT.get(plan.end, plan.end)
    if a != b:
        return f"{a} to {b}"
    return f"{a} out and back" if shape_detail(plan) == "Out and back" else f"{a} loop"


def rng(vals, fmt="{:,}"):
    lo, hi = min(vals), max(vals)
    return fmt.format(lo) if lo == hi else f"{fmt.format(lo)}–{fmt.format(hi)}"


def fmt_dates(t: Trip):
    return f"{t.start:%a %b} {t.start.day} – {t.end:%a %b} {t.end.day}"


def trip_line(t: Trip):
    if t.status == "open":
        n = len(t.nights)
        return f"{fmt_dates(t)} · " + ("1 night open" if n == 1 else f"All {n} nights open")
    full = next(i for i, n in enumerate(t.nights) if n.status != OPEN) + 1
    return f"{fmt_dates(t)} · Night {full} not open yet"


def best_trip(trips):
    """Open beats watch, then most spots on the tightest night, then earliest."""
    return min(trips, key=lambda t: (t.status != "open", -t.fewest_spots, t.start))


def start_area(net, code):
    if code in START_AREA_CONFIRMED:
        return START_AREA_CONFIRMED[code], True
    if code == "CCG":
        return "Classic GC Hike - via North Rim", True
    return START_AREA_BY_ZONE.get(net.places[code]["zone"], "Requires Adv GC Experience or Unusual"), False


def day_rows(net, plan):
    rows = []
    for i, d in enumerate(plan.days):
        to = net.places[d.b]["name"] if d.b in net.places else net.trailheads[d.b]["name"]
        if d.layover:
            rows.append(dict(day=i + 1, layover=True, at=to))
            continue
        rows.append(dict(day=i + 1, to=to, to_code=d.b, hike_out=d.b in net.trailheads, miles=d.miles,
                         elevation_gain_ft=d.gain, elevation_loss_ft=d.loss, effort=round(d.effort, 2),
                         difficulty=tier(d.effort), trails=d.trails,
                         elevation_basis=("camp-to-camp difference" if d.camp_to_camp else "trail profile"),
                         distance_basis=("river miles" if d.trails == "" and d.camp_to_camp and d.a in net.places
                                         and d.b in net.places and _river(net, d) else "trail miles")))
    return rows


def _river(net, d):
    return any(l["status"] == RIVER_ROUTE and {l["from_id"], l["to_id"]} == {d.a, d.b} for l in net.links)


def detail(net, t: Trip, group):
    plan, st = t.plan, plan_stats(t.plan)
    area, confirmed = start_area(net, plan.camps[0])
    nights_in_order = [n for n in t.nights]
    return dict(
        id=t.id, name=route_name(plan), dates=fmt_dates(t), start=t.start.isoformat(), end=t.end.isoformat(),
        group=group, status=t.status, line=trip_line(t), stats=st,
        trailheads=dict(start=net.trailheads[plan.start]["name"], start_ft=net.trailheads[plan.start]["elevation_ft"],
                        finish=net.trailheads[plan.end]["name"], finish_ft=net.trailheads[plan.end]["elevation_ft"],
                        shuttle_needed=plan.start != plan.end),
        availability=dict(all_open=t.status == "open", fewest_spots=t.fewest_spots,
                          not_open_nights=[i + 1 for i, n in enumerate(t.nights) if n.status != OPEN]),
        itinerary=day_rows(net, plan),
        elevation=profile(net, plan),
        map=geometry(net, plan),
        permit=[dict(night=i + 1, date=n.date.isoformat(), code=n.place, name=net.places[n.place]["name"],
                     division_id=n.division_id, recgov_row=n.division_name, status=n.status, spots=n.spots)
                for i, n in enumerate(nights_in_order)],
        cost=dict(permit=FEE_PER_PERMIT, camping=FEE_PER_PERSON_NIGHT * group * len(t.nights),
                  total=FEE_PER_PERMIT + FEE_PER_PERSON_NIGHT * group * len(t.nights),
                  note="NPS fees, paid on Recreation.gov when your permit is approved."),
        booking_guide=dict(
            link=RECGOV_GRID.format(date=t.start.isoformat()),
            fallback_link=RECGOV_PERMIT,
            steps=[f"Starting area: tap {area}",
                   f"Group size: tap Add Group Members, set it to {group}, then tap Close"]
                  + [f"Night {i + 1}, {n.date:%a %b} {n.date.day}: tap the {n.division_name} row"
                     for i, n in enumerate(nights_in_order)]
                  + ["Tap Book Now, then log in to finish."],
            starting_area=area, starting_area_confirmed=confirmed),
    )


def build_screens(net, trips, group, sort="best", limit_details=None):
    folders = defaultdict(lambda: defaultdict(list))
    for t in trips:
        folders[(t.plan.start, t.plan.end)][t.plan.key].append(t)

    results, options, details = [], {}, {}
    for (s, e), by_plan in folders.items():
        plan_objs = {k: v[0].plan for k, v in by_plan.items()}
        stats = {k: plan_stats(p) for k, p in plan_objs.items()}
        all_trips = [t for v in by_plan.values() for t in v]
        best = best_trip(all_trips)
        fid = f"{s}>{e}"
        hard = [stats[k]["hardest_day"] for k in stats]
        results.append(dict(
            id=fid, name=route_name(best.plan), shape=stats[best.plan.key]["shape"],
            start=net.trailheads[s]["name"], finish=net.trailheads[e]["name"],
            ways=len(by_plan), dated_trips=len(all_trips),
            open_trips=sum(1 for t in all_trips if t.status == "open"),
            nights=rng([st["nights"] for st in stats.values()]),
            miles=rng([st["miles"] for st in stats.values()], "{:.1f}"),
            elevation_gain_ft=rng([st["gain"] for st in stats.values()]),
            difficulty=sorted({st["difficulty"] for st in stats.values()},
                              key=[x[0] for x in DIFFICULTY_TIERS].index),
            hardest_day=f"{rng([h['miles'] for h in hard], '{:.1f}')} mi · {rng([h['gain'] for h in hard])} ft elevation gain",
            best=trip_line(best), best_trip=best.id,
            cta="View this trip" if len(by_plan) == 1 else f"See {len(by_plan)} ways to camp it",
            _sort=(best.status != "open", -len(all_trips), min(st["miles"] for st in stats.values()),
                   min(h["effort"] for h in hard), -best.fewest_spots),
        ))
        opts = []
        for k, ts in by_plan.items():
            p, st, b = plan_objs[k], stats[k], best_trip(ts)
            cum, legs = 0.0, []
            for i, d in enumerate(p.days):
                cum += d.miles
                legs.append(dict(day=i + 1, to=d.b, to_name=(net.places.get(d.b) or net.trailheads[d.b])["name"],
                                 miles=d.miles, mile_marker=round(cum, 1), layover=d.layover,
                                 not_open_yet=i < len(b.nights) and b.nights[i].status != OPEN))
            opts.append(dict(plan=k, camps=list(p.camps), stats=st, legs=legs,
                             best=trip_line(b), best_trip=b.id,
                             status=b.status, fewest_spots=b.fewest_spots,
                             other_dates=sorted({t.start.isoformat() for t in ts} - {b.start.isoformat()}),
                             _trip=b))
        opts.sort(key=lambda o: (o["status"] != "open", -o["fewest_spots"], o["stats"]["miles"]))
        options[fid] = opts[:MAX_OPTIONS_PER_ROUTE]
        for o in options[fid]:
            b = o.pop("_trip")
            o["elevation"] = profile(net, b.plan)            # chart with mile markers
            details[b.id] = detail(net, b, group)
        details[best.id] = detail(net, best, group)          # the card's own trip

    keyf = {"best": lambda r: r["_sort"],
            "spots": lambda r: (r["_sort"][0], r["_sort"][4]),
            "shortest": lambda r: r["_sort"][2],
            "easiest": lambda r: r["_sort"][3]}[sort]
    results.sort(key=keyf)
    for r in results:
        r.pop("_sort")
    if limit_details:
        keep = {r["best_trip"] for r in results[:limit_details]} | \
               {o["best_trip"] for r in results[:limit_details] for o in options[r["id"]]}
        details = {k: v for k, v in details.items() if k in keep}
    return results, options, details


# ----------------------------------------------------------------------------
# Search entry point
# ----------------------------------------------------------------------------
def run(args):
    net = load_network(args.network)
    avail = load_availability(args.availability)

    good, problems = verify_links(net)
    graph = build_day_graph(net, good)

    if args.in_date:
        nights = (dt.date.fromisoformat(args.out_date) - dt.date.fromisoformat(args.in_date)).days
        nmin = nmax = nights
    elif args.nights:
        nmin = nmax = args.nights
    else:
        nmin, nmax = args.min_nights or 1, args.max_nights or DEFAULT_MAX_NIGHTS

    ths = args.trailheads.split(",") if args.trailheads else MVP_TRAILHEADS
    plans = enumerate_plans(net, graph, ths, set(ths), nmin, nmax, allow_layovers=not args.no_layovers)

    # Filters that do not depend on dates: difficulty and shape
    if args.difficulty:
        want = {x.strip().capitalize() for x in args.difficulty.split(",")}
        plans = [p for p in plans if tier(p.hardest.effort) in want]
    if args.shape:
        plans = [p for p in plans if (p.start == p.end) == (args.shape.lower() == "loop")]

    first, last, exact = search_window(args, avail)
    lookup = NightLookup(net, avail, args.group)
    trips = match_dates(plans, lookup, first, last, exact, args.include_watch)
    results, options, details = build_screens(net, trips, args.group, args.sort, args.details)

    camps_used = sorted({c for p in plans for c in p.camps})
    return dict(
        query=dict(trailheads=ths, nights=[nmin, nmax], group=args.group, first_start=first.isoformat(),
                   last_hike_out=last.isoformat(), exact_start=exact.isoformat() if exact else None,
                   difficulty=args.difficulty, shape=args.shape, include_watch=args.include_watch, sort=args.sort),
        checked_at=avail.checked_at,
        verification=dict(links_total=len(net.links), links_used=len(good),
                          links_left_out=len(problems),
                          reasons=_count_reasons(problems),
                          map_nodes_missing_coords=sorted({m for d in details.values()
                                                           for m in d["map"]["missing_coords"]})),
        counts=dict(campsite_plans=len(plans), campsites=len(camps_used),
                    routes=len(results), ways_to_camp=sum(r["ways"] for r in results),
                    dated_trips=len(trips), open_trips=sum(1 for t in trips if t.status == "open"),
                    watch_trips=sum(1 for t in trips if t.status == "watch")),
        results=results, options=options, details=details,
        no_results_hint=None if results else no_results_hint(args, first, exact),
    )


def _count_reasons(problems):
    c = defaultdict(int)
    for _, why in problems:
        c[why[0].split(" (")[0]] += 1
    return dict(c)


def no_results_hint(args, first, exact):
    tips = []
    if args.group > 11:
        tips.append("Groups are 11 people max on one Grand Canyon permit")
    if exact and exact < first:
        tips.append("Trips starting in the next 4 days are walk-up only: book in person at the "
                    "Backcountry Information Center")
    if args.difficulty:
        tips.append("Clear the difficulty filter")
    if not args.include_watch:
        tips.append("Also show trips with a night to watch")
    if args.nights or args.in_date:
        tips.append("Try a flexible trip length")
    tips.append("Widen your dates")
    return tips


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--network", required=True)
    ap.add_argument("--availability", required=True)
    w = ap.add_argument_group("When (pick one; default = any time in the next 6 months)")
    w.add_argument("--months", help="Flexible months, e.g. 2026-11,2026-12,2027-01")
    w.add_argument("--from", dest="date_from", help="Flexible date range start (YYYY-MM-DD)")
    w.add_argument("--until", dest="date_until", help="Flexible date range end = last hike-out day")
    w.add_argument("--in", dest="in_date", help="Exact days: hike in")
    w.add_argument("--out-date", help="Exact days: hike out")
    n = ap.add_argument_group("Time on trail (default = any length)")
    n.add_argument("--nights", type=int)
    n.add_argument("--min-nights", type=int)
    n.add_argument("--max-nights", type=int)
    ap.add_argument("--group", type=int, default=2)
    ap.add_argument("--trailheads", help="Comma list; default = the four South Rim MVP trailheads")
    f = ap.add_argument_group("Filters")
    f.add_argument("--difficulty", help="Easy, Moderate, Hard (comma list)")
    f.add_argument("--shape", choices=["loop", "p2p"])
    f.add_argument("--include-watch", action="store_true", help="Also trips with one full night")
    f.add_argument("--sort", choices=["best", "spots", "shortest", "easiest"], default="best")
    ap.add_argument("--no-layovers", action="store_true")
    ap.add_argument("--include-river-routes", action="store_true",
                    help="Also use camp-to-camp river pairs (river miles, not walking miles)")
    ap.add_argument("--today", help="Override 'today' (default = availability check date)")
    ap.add_argument("--details", type=int, default=None, help="Only build detail pages for the top N routes")
    ap.add_argument("--out", help="Write JSON here")
    args = ap.parse_args(argv)
    if (args.date_from is None) != (args.date_until is None) or (args.in_date is None) != (args.out_date is None):
        ap.error("--from needs --until, and --in needs --out-date")

    global USE_RIVER_ROUTES
    USE_RIVER_ROUTES = args.include_river_routes
    res = run(args)
    if args.out:
        with open(args.out, "w") as fh:
            json.dump(res, fh, indent=1, default=str)
    c, v = res["counts"], res["verification"]
    print(f"Verified {v['links_used']} of {v['links_total']} links ({v['links_left_out']} left out: {v['reasons']})")
    print(f"{c['campsite_plans']} campsite plans over {c['campsites']} campsites -> "
          f"{c['routes']} routes, {c['ways_to_camp']} ways to camp them, "
          f"{c['dated_trips']} dated trips ({c['open_trips']} all open, {c['watch_trips']} to watch)")
    for r in res["results"][:12]:
        print(f"  {r['name']:<26} {r['nights']:>4} nights  {r['miles']:>11} mi  {r['elevation_gain_ft']:>13} ft  "
              f"{'/'.join(r['difficulty']):<14} {r['cta']:<24} {r['best']}")
    if res["no_results_hint"]:
        print("No trips. Try:", "; ".join(res["no_results_hint"]))
    return res


if __name__ == "__main__":
    main()
