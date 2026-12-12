"""The trip-planner map (``/plan``): the data the map needs to plan with real permits.

The map itself is the TREKK map (``trekk/static/planner``: Leaflet + MapLibre, the NPS trail network, every
trailhead and campsite). This module gives it, for the search in the URL:

* ``avail``: every campsite's state on every night of the search window for the group (same engine answer as
  the trip page: the campsite's best Recreation.gov division per night), the permit release dates, NPS closures,
  each campsite's experience zone and water;
* ``trips``: the trips that work for the search, from the same search engine as Results (open now, full nights
  worth watching, and not-released dates to plan ahead).

Nothing here books anything: a trip planned on the map opens the permit plan (``/trip``), which leads to the
tap guide, alerts and the itinerary PDF.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import replace

from . import engine as E
from . import knowledge as K
from . import release as R
from .search import Query

# one letter per night, so a whole season for every campsite is a few kilobytes
#   o open (2+ sites for the group)   l open, 1 site left   x full (cancellations possible)
#   u not released yet                w walk-up only        c closed           n not bookable online
EXTRA_DAYS = E.DEFAULT_MAX_NIGHTS + 2           # nights past the window, for trips longer than the dates


def _letter(n) -> str:
    if n.status == E.OPEN:
        return "o" if n.spots >= 2 else "l"
    return {E.WATCH_FULL: "x", E.WALKUP: "w", E.CLOSED: "c", E.UNRELEASED: "u"}.get(n.status, "c")


def _short(net, code):
    p = net.places.get(code) or net.trailheads.get(code) or {}
    return p.get("name") or code


def context(T, q: Query) -> dict:
    """What the map shows about the search (no availability yet: that comes from ``avail``)."""
    from .ui import search_pages as SP
    today = T.today()
    first, last, exact = q.window(today)
    nmin, nmax = q.nights_range()
    return dict(
        qs=q.qs().lstrip("?"),
        today=today.isoformat(),
        first=first.isoformat(), last=last.isoformat(), exact=exact.isoformat() if exact else None,
        nights=[nmin, nmax], length=bool(q.length or q.when == "exact"),
        group=q.group_size, groupSet=q.group is not None, exp=q.exp,
        summary=dict(where=SP.where_value(q), when=SP.when_value(q), length=SP.length_value(q), who=SP.who_value(q)),
        edit=SP.U("/where", q).replace("&amp;", "&"),
    )


def avail(T, q: Query) -> dict:
    today = T.today()
    first, last, exact = q.window(today)
    lk = T.svc.lookup(q.group_size)
    d0 = min(first, exact) if exact else first       # an exact start inside the online cutoff still shows its nights
    n = (last - d0).days + 1 + EXTRA_DAYS
    dates = [d0 + dt.timedelta(days=i) for i in range(n)]
    camps, zones, water = {}, {}, {}
    for c in sorted(T.net.places):
        p = T.net.places[c]
        if not lk.by_place.get(c):
            camps[c] = "n" * n                       # no Recreation.gov division for this group size
        else:
            camps[c] = "".join(_letter(lk.night(c, d)) for d in dates)
        z = K.zone_of(T.net, c)
        if z:
            zones[c] = z
        w = K.water(c, T.cond.current, T.water_reports())
        if w:
            water[c] = dict(line=w["line"], level=w["level"], note=w["note"])
    # release dates for every start month in the grid that isn't open to everyone yet
    rel, m = {}, d0.replace(day=1)
    while m <= dates[-1]:
        sc = R.schedule(m)
        if sc.public > today:
            rel[f"{m:%Y-%m}"] = dict(public=R.md(sc.public), lottery=R.md(sc.lottery_opens),
                                     lotteryCloses=R.md(sc.lottery_closes), phase=sc.phase(today),
                                     text=R.lottery_text(m, today))
        m = (m + dt.timedelta(days=32)).replace(day=1)
    # NPS closures (same blocks the search uses): closed campsites, trail points and the steps between them
    closed = dict(nodes={}, steps=[])
    b = T.svc._blocked()
    if b:
        from .conditions import short_reason
        nodes, steps, why, _ = b
        for k in nodes:
            ws = why.get(k) or []
            closed["nodes"][k] = short_reason(ws[0]) if ws else "Closed (NPS)"
        for s in steps:
            a, c = sorted(s)
            ws = why.get(s) or []
            closed["steps"].append([a, c, short_reason(ws[0]) if ws else "Closed (NPS)"])
    return dict(d0=d0.isoformat(), days=n, today=today.isoformat(), first=first.isoformat(), last=last.isoformat(),
                exact=exact.isoformat() if exact else None, group=q.group_size,
                cutoff=(today + dt.timedelta(days=E.ONLINE_CUTOFF_DAYS)).isoformat(),
                checked=T.asof(), camps=camps, zones=zones, water=water, release=rel, closed=closed)


def _trip_card(T, q, plan, start, status, fewest, name=None, reasons=(), rank=0):
    st = E.plan_stats(plan)
    lk = T.svc.lookup(q.group_size)
    nights = [lk.night(c, start + dt.timedelta(days=i)) for i, c in enumerate(plan.camps)]
    full = sum(1 for x in nights if x.status == E.WATCH_FULL)
    later = sum(1 for x in nights if x.status == E.UNRELEASED)
    sc = R.schedule(start)
    return dict(
        key=plan.key, s=plan.start, e=plan.end, n=list(plan.camps), name=name or E.route_name(plan),
        start=start.isoformat(), status=status, fewest=fewest, full=full, later=later,
        miles=st["miles"], gain=st["gain"], loss=st.get("loss"), nights=len(plan.camps),
        shape={"Loop": "loop", "Out and back": "oab"}.get(st.get("shape_detail") or st.get("shape"), "p2p"),
        tier=E.tier(plan.hardest.effort), zone=K.experience(T.net, plan)["zone"],
        opens=R.md(sc.public) if sc.public > T.today() else None,
        lottery=R.md(sc.lottery_opens) if sc.public > T.today() else None,
        reasons=list(reasons)[:3], rank=rank,
    )


def trips(T, q: Query, limit=24) -> dict:
    """Trips for the map's left panel: open, worth watching, and (for unreleased dates) plan ahead."""
    out, seen = [], set()
    res = T.svc.results(q)
    for i, f in enumerate(res[:limit]):
        b = f["best"]
        p = b["agg"].info.plan
        status = "open" if b["status"] == "open" else "watch"
        out.append(_trip_card(T, q, p, b["start"], status, b["fewest"], f["name"], f["reasons"], i))
        seen.add((p.start, p.end))
    # trips with a full night or two: worth an alert (use case: got some nights, want the rest)
    if q.avail != "all":
        for i, f in enumerate(T.svc.results(replace(q, avail="all"))):
            b = f["best"]
            p = b["agg"].info.plan
            if b["status"] == "open" or (p.start, p.end) in seen or len([x for x in out if x["status"] == "watch"]) >= 8:
                continue
            c = _trip_card(T, q, p, b["start"], "watch", 0, f["name"], f["reasons"], 100 + i)
            if c["full"]:
                out.append(c)
                seen.add((p.start, p.end))
    # dates that aren't released yet: popular routes to plan now and get reminders for
    B = T.svc.builder
    later_d = B.later_from(q)
    if later_d:
        for i, p in enumerate(B.catalog(q, limit=8)):
            out.append(_trip_card(T, q, p, later_d, "later", 0, None, (), 200 + i))
    hidden, sts = T.svc.hidden(q)
    from .conditions import short_reason
    return dict(trips=out, routes=len(res), hidden=hidden,
                closures=list(dict.fromkeys(short_reason(s) for s in sts))[:4], closureText=[s.text for s in sts][:4],
                checked=T.asof(),
                later=dict(start=later_d.isoformat(), month=f"{later_d:%B}") if later_d else None)
