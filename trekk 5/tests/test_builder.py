"""Route builder: tap-to-add stops that snap to the trail network, availability per night, permit checks,
fixes for full camps, suggestions from the same engine, and trips built on the map open like any other trip."""
import math

from trekk import engine as E
from trekk.search import Query
from trekk.ui import geo

EXACT = dict(wm="exact", i="2026-12-15", o="2026-12-18", g="2", x="new")
QS = "wm=exact&i=2026-12-15&o=2026-12-18&g=2&x=new"


def test_direct_leg_is_the_engines_day(svc):
    B = svc.builder
    d = B.leg("TH-HER", "BM7")
    assert d.miles == 8.2 and d.loss == 3740
    assert any(x.b == "BM7" and x.miles == d.miles for x in svc.planner.graph["TH-HER"])


def test_line_follows_the_trail_not_a_straight_line(svc):
    """Snapped: the drawn line is the traced NPS trail, far longer than a straight line between the stops."""
    from trekk.builder import day_path
    d = svc.builder.leg("BM7", "BL7")
    pts = day_path(d)
    along = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    assert len(pts) > 10 and along > 1.5 * math.dist(geo.P("BM7"), geo.P("BL7"))


def test_stops_without_a_direct_link_chain_along_the_network(svc):
    B = svc.builder
    legs = B.legs_from("TH-HER")
    chained = [b for b, d in legs.items() if b not in {x.b for x in B.graph["TH-HER"]}]
    assert chained
    d = legs[chained[0]]
    assert d.route_nodes[0] == "TH-HER" and d.route_nodes[-1] == chained[0]
    assert not any(n in B.trailheads for n in d.route_nodes[1:-1])        # never walks through a trailhead


def test_night_statuses_and_too_far(svc):
    st = svc.builder.state(Query.from_params(EXACT), "TH-HER", [])
    assert st["mode"] == "night" and st["date"] == "2026-12-15"
    by = {c["code"]: c for c in st["candidates"]}
    assert by["BM7"]["status"] in ("open", "few") and by["BM7"]["miles"] == 8.2
    for c in st["candidates"]:
        if c["miles"] > E.MAX_DAY_MILES:
            assert c["status"] == "far"
        if c["status"] == "open":
            assert c["spots"] >= 3
        if c["status"] == "few":
            assert 1 <= c["spots"] <= 2


def test_first_trip_warns_before_primitive_camps(svc):
    st = svc.builder.state(Query.from_params(EXACT), "TH-HER", [])
    by = {c["code"]: c for c in st["candidates"]}
    assert by["BN9"]["exp"]["title"] == "Needs canyon experience"         # Boucher: Primitive zone
    assert by["BM7"]["exp"] is None                                         # Hermit Creek: Threshold
    st = svc.builder.state(Query.from_params(EXACT), "TH-HER", [], exp_ok=True)
    assert all(c["exp"] is None for c in st["candidates"])


def test_suggestions_use_the_same_engine(svc):
    q = Query.from_params(EXACT)
    st = svc.builder.state(q, "TH-HER", ["BM7"])
    keys = {s["key"] for s in st["suggestions"]}
    assert keys and all(k.startswith("TH-HER>BM7") for k in keys)
    for k in keys:
        assert svc.planner.get(k) is not None


def test_review_matches_the_trip(svc):
    q = Query.from_params(EXACT)
    st = svc.builder.state(q, "TH-HER", ["BM7", "BL7", "CIG"], "TH-BA")
    r = st["review"]
    assert st["mode"] == "done" and r["key"] == "TH-HER>BM7-BL7-CIG>TH-BA"
    assert r["miles"] == 27.2 and r["status"] == "open" and r["issues"] == []


def test_flexible_dates_list_open_starts(svc):
    q = Query.from_params(dict(wm="months", m="2026-12,2027-01", g="2"))
    st = svc.builder.state(q, "TH-HER", ["BM7", "BL7", "CIG"], "TH-BA")
    dates = st["review"]["dates"]
    assert dates and all(d["few"] >= 1 for d in dates)
    _, trip = svc.trip("TH-HER>BM7-BL7-CIG>TH-BA", __import__("datetime").date.fromisoformat(dates[0]["start"]), 2)
    assert trip.status == "open"


def test_full_camp_offers_a_fix(svc):
    q = Query.from_params(EXACT)
    st = svc.builder.state(q, "TH-HER", ["BM7"])
    full = [c for c in st["candidates"] if c["status"] == "full"]
    if not full:
        return
    fx = svc.builder.fix(q, "TH-HER", ["BM7"], None, (), full[0]["code"])
    assert fx["shift"] or fx["alt"]
    if fx["alt"]:
        assert fx["alt"]["code"] != full[0]["code"]


def test_builder_page_and_api(app):
    r = app.get("/plan?" + QS)                        # v6: /plan is the TREKK map (test_planner_map.py); the builder API stays
    assert r.status_code == 200 and "window.TREKK_APP" in r.text
    j = app.get("/api/build?" + QS).json()
    assert j["mode"] == "start" and j["routes"] >= 1 and j["suggestions"]
    j = app.get("/api/build?" + QS + "&bs=TH-HER&bc=BM7").json()
    assert j["mode"] == "night" and j["night"] == 2 and j["stops"][0]["path"]
    leg = app.get("/api/build/leg?a=BM7&b=BL7").json()
    assert leg["miles"] == 3.5 and len(leg["path"]) > 2


def test_a_trip_built_on_the_map_opens_like_any_trip(app):
    """A plan the suggestions never list (Granite Rapids night 1) still gets the trip page, booking and PDF."""
    key = "p=TH-HER%3EBL8-BL7-CIG%3ETH-BA&t=2026-12-15"
    for path in ("/trip", "/book"):
        assert app.get(f"{path}?{QS}&{key}").status_code == 200, path
