"""The fast search service gives exactly the engine's answers, and the wireframe's trip is reproduced."""
import datetime as dt

import pytest

from conftest import TODAY, WIREFRAME
from trekk import engine as E
from trekk.search import Query
from trekk.ui import geo


def reference_plans(net, q):
    """The engine's plans for a search, filtered the way the search filters them."""
    nmin, nmax = q.nights_range()
    good, _ = E.verify_links(net)
    g = E.build_day_graph(net, good)
    plans = E.enumerate_plans(net, g, E.MVP_TRAILHEADS, set(E.MVP_TRAILHEADS), nmin, nmax,
                              allow_layovers=False, allowed=set(geo.CAMPS))
    if q.difficulty:
        plans = [p for p in plans if E.tier(p.hardest.effort) in q.difficulty]
    if q.shape:
        want = {"loop": "Loop", "oab": "Out and back", "p2p": "Point to point"}[q.shape]
        plans = [p for p in plans if E.shape_detail(p) == want]
    return plans


def brute_all(plan, lookup, first, last, exact):
    """'Show all trips' the slow way: every start where each night is open, full or walk-up.
    Best = most open nights, then most spots on the tightest open night, then earliest."""
    n = len(plan.camps)
    starts = [exact] if exact else [first + dt.timedelta(days=i) for i in range((last - first).days - n + 1)]
    ok = []
    for s in starts:
        if exact and not (first <= s and s + dt.timedelta(days=n) <= last):
            continue
        nights = [lookup.night(c, s + dt.timedelta(days=i)) for i, c in enumerate(plan.camps)]
        if all(x.status in (E.OPEN, E.WATCH_FULL, E.WALKUP) for x in nights):
            opened = [x for x in nights if x.status == E.OPEN]
            ok.append((len(opened), min((x.spots for x in opened), default=0), s))
    if not ok:
        return 0, None
    best = max(ok, key=lambda t: (t[0], t[1], -t[2].toordinal()))
    return len(ok), (best[2], best[1], best[0])


CASES = [
    WIREFRAME,
    {**WIREFRAME, "av": "all"},
    dict(wm="range", f="2026-12-10", u="2026-12-20", g="4"),
    dict(lm="flex", nmin="2", nmax="4", g="2", sh="loop", s="easiest"),
    dict(lm="flex", nmin="1", nmax="3", g="2", sh="oab"),
    dict(wm="exact", i="2026-12-15", o="2026-12-18", g="2"),
    dict(g="7", lm="exact", n="2", av="all", s="spots"),
    dict(g="1", lm="exact", n="1", s="shortest"),
    dict(wm="months", m="2027-01,2027-02", g="6", lm="flex", nmin="3", nmax="5", d="Hard"),
    dict(wm="months", m="2026-12", g="2", lm="exact", n="2", d="Easy,Hard"),
]


@pytest.mark.parametrize("params", CASES)
def test_same_trips_as_engine(svc, net, store, params):
    """For every campsite plan, the vectorised search finds exactly the engine's dated trips and best trip."""
    q = Query.from_params(params)
    first, last, exact = q.window(TODAY)
    lookup = E.NightLookup(net, store.current(), q.group_size)
    plans = reference_plans(net, q)
    trips = E.match_dates(plans, lookup, first, last, exact, True)
    by_plan = {}
    for t in trips:
        by_plan.setdefault(t.plan.key, []).append(t)
    mine = {a.info.plan.key: a for a in svc.visible(q)}
    for p in plans:
        ts = by_plan.get(p.key, [])
        op = [t for t in ts if t.status == "open"]
        if q.avail == "open":
            assert (p.key in mine) == bool(op), p.key
            if op:
                b = E.best_trip(op)
                assert mine[p.key].n_open == len(op)
                assert mine[p.key].best_open == (b.start, b.fewest_spots)
        else:
            n_all, best = brute_all(p, lookup, first, last, exact)
            assert (p.key in mine) == bool(n_all), p.key
            if n_all:
                assert mine[p.key].n_all == n_all
                assert mine[p.key].best_all == best
                assert mine[p.key].n_open == len(op)
                wa = [t for t in ts if t.status == "watch"]
                assert mine[p.key].n_watch == len(wa)


@pytest.mark.parametrize("params", CASES)
def test_folders_and_sorting(svc, params):
    """Folders: one per start + finish trailhead, out-and-backs on their own; sorted as documented."""
    q = Query.from_params(params)
    res = svc.results(q)
    seen = set()
    for r in res:
        assert r["id"] not in seen
        seen.add(r["id"])
        shapes = {a.info.shape for a in r["aggs"]}
        assert shapes <= ({"oab"} if r["id"].endswith("~oab") else {"loop", "p2p"})
        assert {(a.info.plan.start, a.info.plan.end) for a in r["aggs"]} == {(r["start"], r["end"])}
        assert r["ways"] == len(r["aggs"]) and r["dated"] == sum(svc.count(a, q.avail) for a in r["aggs"])
        assert r["shape"] == {"loop": "Loop", "oab": "Out and back", "p2p": "Point to point"}[next(iter(shapes))]
    if q.avail == "all":
        fr = [r["best"]["open_nights"] / len(r["best"]["agg"].info.plan.camps) for r in res]
        assert fr == sorted(fr, reverse=True)                      # most open nights first
    elif q.sort == "best":                                          # Most popular: expert lists + how fast it books up
        keys = [(r["best"]["status"] != "open", -r["popularity"]) for r in res]
        if q.exp == "new":
            keys = [({"first": 0, "next": 0}.get(r["first"], 1),) + k for r, k in zip(res, keys)]
        assert keys == sorted(keys)
    elif q.sort == "shortest":
        assert [min(r["miles"]) for r in res] == sorted(min(r["miles"]) for r in res)


def test_shape_rules(net):
    """Loop: back to the same trailhead without walking the way back on the same trail.
    Out and back: from halfway, the way back retraces the way out."""
    from trekk.search import Planner
    p = Planner(net, E.MVP_TRAILHEADS, geo.CAMPS)
    plans = {i.plan.key: i for i in p.plans(1, 3)}
    assert plans["TH-HER>BM7>TH-HER"].shape == "oab"
    assert plans["TH-HER>BM7-BL7>TH-HER"].shape == "oab"
    assert E.route_name(plans["TH-HER>BM7>TH-HER"].plan) == "Hermit out and back"
    assert plans["TH-HER>BM7-BL7-CIG>TH-BA"].shape == "p2p"
    assert plans["TH-HER>BL7-BN9>TH-HER"].shape == "loop"           # down Hermit, Tonto west, up the Boucher Trail
    assert E.route_name(plans["TH-HER>BL7-BN9>TH-HER"].plan) == "Hermit loop"


def test_wireframe_search(svc):
    q = Query.from_params(WIREFRAME)
    res = svc.results(q)
    assert len(res) == 9                                      # "9 routes"
    top = res[0]
    assert top["name"] == "Hermit to Bright Angel" and top["ways"] == 39
    assert (min(top["miles"]), max(top["miles"])) == (24.8, 36.5)
    assert (min(top["gain"]), max(top["gain"])) == (3865, 5440)
    assert (min(top["hard_miles"]), max(top["hard_miles"]), max(top["hard_gain"])) == (7.3, 11.7, 3310)
    assert top["best"]["start"] == dt.date(2026, 12, 15) and top["best"]["fewest"] == 3


def test_wireframe_trip(svc, net):
    info, trip = svc.trip("TH-HER>BM7-BL7-CIG>TH-BA", dt.date(2026, 12, 15), 2)
    assert trip.status == "open"
    assert [x.spots for x in trip.nights] == [3, 3, 13]
    d = E.detail(net, trip, 2)
    assert d["stats"]["miles"] == 27.2 and d["stats"]["gain"] == 4175
    assert [r["miles"] for r in d["itinerary"]] == [8.2, 3.5, 10.7, 4.8]
    assert [(r["elevation_gain_ft"], r["elevation_loss_ft"]) for r in d["itinerary"]] == [(0, 3740), (310, 215), (805, 0), (3060, 0)]
    assert d["elevation"]["lowest_camp_ft"] == 2900 and d["elevation"]["highest_point_ft"] == 6860
    assert d["cost"] == dict(permit=10, camping=90, total=100, note="NPS fees, paid on Recreation.gov when your permit is approved.")
    g = d["booking_guide"]
    assert g["link"] == "https://www.recreation.gov/permits/4675337/registration/detailed-availability?date=2026-12-15"
    assert g["starting_area"] == "Requires Prev GC Experience" and g["starting_area_confirmed"]


def test_window_rules():
    today = TODAY
    assert Query().window(today) == (today + dt.timedelta(days=5), today + dt.timedelta(days=183), None)
    q = Query.from_params(dict(wm="months", m="2026-12"))
    assert q.window(today) == (dt.date(2026, 12, 1), dt.date(2026, 12, 31), None)
    q = Query.from_params(dict(wm="exact", i="2026-11-20", o="2026-11-23"))
    first, last, exact = q.window(today)
    assert exact < first                       # walk-up only: no online results


def test_query_url_round_trip():
    q = Query.from_params(dict(WIREFRAME, sh="loop", av="all", s="spots", w="gc"))
    assert Query.from_params(dict(x.split("=") for x in q.qs()[1:].split("&"))) == q
    junk = Query.from_params(dict(n="99", g="abc", d="Extreme", wm="bogus", f="2026-13-40", st="<x>", sy="bad code,BL7:9"))
    assert junk.nights == 6 and junk.group is None and junk.difficulty == () and junk.when == ""
    assert junk.start == "" and junk.stay == ("BL7",)
    q = Query.from_params(dict(d="easy,Hard", st="TH-HER", fi="TH-BA", sy="BM7,BL7:2", x="gc", av="watch"))
    assert q.difficulty == ("Easy", "Hard") and q.where == "gc" and q.stays() == [("BM7", None), ("BL7", 2)]
    assert q.avail == "all" and q.exp == "gc"                     # old 'watch' links open "Show all trips"
    assert Query.from_params(dict(x.split("=") for x in q.qs()[1:].split("&"))) == q


def test_no_results_alternatives(svc):
    q = Query.from_params(dict(g="12"))
    assert svc.results(q) == []
    alt = svc.alternatives(q)
    assert any("11 people" in t for t in alt["tips"])


def test_picks_filter_and_closest(svc):
    q = Query.from_params(dict(WIREFRAME, st="TH-HER", sy="BL7"))
    res = svc.results(q)
    assert res and all(r["start"] == "TH-HER" for r in res)
    assert all("BL7" in a.info.plan.camps for r in res for a in r["aggs"])
    q2 = Query.from_params(dict(WIREFRAME, st="TH-HER", fi="TH-BA", sy="BM7:1,BL7:2,CIG:3"))
    exact = svc.results(q2)
    assert [a.info.plan.key for r in exact for a in r["aggs"]] == ["TH-HER>BM7-BL7-CIG>TH-BA"]
    close = svc.closest(q2)
    assert close and all(c["agg"].info.plan.key != "TH-HER>BM7-BL7-CIG>TH-BA" for c in close)
    assert {c["why"].split()[0] for c in close} & {"Reverse", "One", "Swap", "Start", "Finish"}


def test_experience_first_trip_sorts_not_hides(svc, net):
    """First canyon trip: good first trips (Corridor / Threshold camps) come first; nothing is hidden."""
    q = Query.from_params(dict(WIREFRAME, x="new"))
    res = svc.results(q)
    assert len(res) == len(svc.results(Query.from_params(WIREFRAME)))
    firsts = [bool(r["first"]) for r in res]
    assert firsts == sorted(firsts, reverse=True) and firsts[0]


def test_ranking_reasons(svc):
    res = svc.results(Query.from_params(WIREFRAME))
    top = res[0]
    assert top["name"] == "Hermit to Bright Angel"
    assert "Expert pick" in top["reasons"] and "Water every night" in top["reasons"]
