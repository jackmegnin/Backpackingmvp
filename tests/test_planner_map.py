"""v6 trip planner: the first page (Where, When, Who) opens the TREKK map with the trips for the search on the left;
campsites carry their permit state for the search's dates and group; a trip planned on the map goes on to the
permit plan (/trip), the tap guide (/book), alerts (/alert) and the itinerary PDF."""
import datetime as dt
import json
import re
from urllib.parse import quote

from trekk import engine as E

EXACT = "w=gc&wm=exact&i=2026-12-15&o=2026-12-18&g=2"
TRIP = "TH-HER>BM7-BL7-CIG>TH-BA"


def _ctx(html):
    m = re.search(r"window\.TREKK_APP = (\{.*?\});</script>", html)
    assert m, "the map page carries the search"
    return json.loads(m.group(1).replace("<\\/", "</"))


# ---- the first page ----------------------------------------------------------------------------------
def test_first_page_asks_where_when_who_and_next(app):
    h = app.get("/").text
    assert "Find a backpacking trip you can book" in h and "Where?" in h and "Suggested" in h
    assert ">When<" in h and ">Who<" in h                              # the other questions as rows
    assert ">Next<" in h and ">Back<" not in h and ">Skip<" not in h    # the first page: Next only
    assert 'href="/when?w=gc"' in h and 'href="/plan?w=gc&amp;g=2"' in h   # Next goes on; Browse on a map opens the map
    assert "Browse on a map" in h
    # test version: Grand Canyon is picked, "Anywhere" is greyed out, and the page says why
    assert "Grand Canyon is the only national park for now" in h
    assert 'class="t-opt t-off" disabled aria-disabled="true"' in h and "Coming soon" in h
    assert h.index("Grand Canyon National Park") < h.index("Every trip with open campsites")
    assert "t-q-main" in h and "@media (min-width:1000px)" in h        # questions fill the screen; the computer layout


def test_every_question_keeps_the_others_as_rows_and_search_on_the_last(app):
    h = app.get("/when?w=gc").text
    assert ">Where<" in h and "Grand Canyon" in h and ">Time on trail<" in h and ">Who<" in h and "A trip any time" in h
    assert 'class="t-qback"' in h and 'href="/where?w=gc"' in h and 'href="/length/range?w=gc"' in h
    h = app.get("/when/exact?w=gc&wm=exact&i=2026-12-15&o=2026-12-18").text
    assert ">Next<" in h and ">Back<" in h and "/who?" in h
    h = app.get("/who?" + EXACT).text
    assert ">Search<" in h and ">Back<" in h and "/plan?w=gc&amp;wm=exact&amp;i=2026-12-15&amp;o=2026-12-18&amp;g=2" in h


def test_time_on_trail_any_lives_in_flexible(app):
    """Exact · Flexible; Any length is a switch at the top of Flexible, on by default, with the range greyed under it.
    Touching the range turns Any off; the switch turns it back on."""
    h = app.get("/length/range?w=gc").text
    assert ">Exact<" in h and ">Flexible<" in h and ">Any<" not in h
    assert 'role="switch" aria-checked="true"' in h and "Any length" in h and "1 to 5 nights" in h
    assert "opacity: .45" in h                                                     # the range waits, greyed
    assert 'href="/length/range?w=gc&amp;lm=flex&amp;nmin=1&amp;nmax=4"' in h       # a stepper turns Any off
    off = app.get("/length/range?w=gc&lm=flex&nmin=2&nmax=4").text
    assert 'role="switch" aria-checked="false"' in off and 'href="/length/range?w=gc"' in off and "opacity: .45" not in off
    assert "/length/range?" in app.get("/when?w=gc").text                           # the row opens Flexible (Any on)
    assert app.get("/length/any?w=gc").text.count('aria-checked="true"') >= 1      # old link still works
    assert "Any length" in app.get("/who?w=gc").text


def test_computer_screens_get_the_side_panel(app):
    """On a computer: the search's trail (answers as stops) and the trip's map sit on the left. Phones never see it."""
    h = app.get("/when?w=gc&wm=months&m=2026-12").text
    assert '<aside class="t-aside"' in h and 'class="t-app has-aside t-q"' in h
    assert "Plan it on the map" in h and ">Grand Canyon<" in h and "When can you go?" in h     # done stop + full question
    assert "@media (min-width:1000px)" in h and '<meta name="viewport" content="width=390' in h
    t = app.get(f"/trip?{EXACT}&p={quote(TRIP)}&t=2026-12-15").text
    assert '<aside class="t-aside"' in t and "Open map" in t.split('<aside class="t-aside"')[1].split("</aside>")[0]
    for path in ("/book", "/alert"):
        r = app.get(f"{path}?{EXACT}&p={quote(TRIP)}&t=2026-12-15&kind=cancel")
        assert r.status_code == 200 and '<aside class="t-aside"' in r.text, path


# ---- the map page -------------------------------------------------------------------------------------
def test_plan_is_the_trekk_map_with_the_search(app):
    r = app.get("/plan?" + EXACT)
    assert r.status_code == 200 and '<base href="/static/planner/">' in r.text and 'id="map"' in r.text
    c = _ctx(r.text)
    assert c["exact"] == "2026-12-15" and c["last"] == "2026-12-18" and c["group"] == 2 and c["nights"] == [3, 3]
    assert c["summary"]["when"] == "Dec 15 – Dec 18" and c["edit"].startswith("/where?")
    for f in ("data.js", "vendor/leaflet.js", "vendor/maplibre-gl.js", "vendor/leaflet-maplibre-gl.js"):
        assert app.get("/static/planner/" + f).status_code == 200, f


def test_plan_reopens_a_trip_from_its_permit_plan(app):
    c = _ctx(app.get("/plan?" + EXACT + "&bs=TH-HER&bc=BM7,BL7,CIG&be=TH-BA&bt=2026-12-15").text)
    assert c["preset"] == dict(bs="TH-HER", bc=["BM7", "BL7", "CIG"], be="TH-BA", bt="2026-12-15")
    t = app.get(f"/trip?{EXACT}&p={quote(TRIP)}&t=2026-12-15&from=plan").text
    assert "/plan?" in t and "bt=2026-12-15" in t and "bc=BM7,BL7,CIG" in t      # Back and Open map return to the map


# ---- campsite permits on the map ------------------------------------------------------------------------
def test_avail_letters_are_the_engines_nights(app):
    """Every campsite, every night of the window: the same answer the trip page gives (best division, group size)."""
    a = app.get("/api/map/avail?" + EXACT).json()
    assert a["d0"] == "2026-12-15" and a["group"] == 2 and a["cutoff"] == "2026-11-23"
    d0 = dt.date.fromisoformat(a["d0"])
    lk = app.trekk.svc.lookup(2)
    want = {E.WATCH_FULL: "x", E.WALKUP: "w", E.CLOSED: "c", E.UNRELEASED: "u"}
    checked = 0
    for code in ("BM7", "BL7", "CIG", "BL4", "BF5", "BN9", "CBG"):
        row = a["camps"][code]
        assert len(row) == a["days"]
        for i, ch in enumerate(row):
            n = lk.night(code, d0 + dt.timedelta(days=i))
            exp = ("o" if n.spots >= 2 else "l") if n.status == E.OPEN else want[n.status]
            assert ch == exp, (code, i)
            checked += 1
    assert checked > 50
    assert set("".join(a["camps"].values())) <= set("olxuwcn")
    assert a["water"]["BM7"]["line"].startswith("Hermit Creek") and a["zones"]["CIG"] == "Corridor"


def test_avail_matches_the_trip_page_for_a_trip(app):
    a = app.get("/api/map/avail?" + EXACT).json()
    info, trip = app.trekk.svc.trip(TRIP, dt.date(2026, 12, 15), 2)
    letters = [a["camps"][c][i] for i, c in enumerate(trip.plan.camps)]
    assert all(ch in "ol" for ch in letters) == (trip.status == "open")


def test_avail_group_size_matters(app):
    small = app.get("/api/map/avail?" + EXACT).json()["camps"]
    big = app.get("/api/map/avail?" + EXACT.replace("g=2", "g=11")).json()["camps"]
    assert small != big                                   # 11 people: large-group sites only, many campsites can't take them
    assert any(set(r) == {"n"} for r in big.values())


def test_avail_not_released_months_have_release_dates(app):
    a = app.get("/api/map/avail?w=gc&wm=months&m=2027-04&g=2").json()
    assert a["d0"] == "2027-04-01" and "u" in a["camps"]["BM7"]
    r = a["release"]["2027-04"]
    assert r["public"] == "Jan 1" and r["lottery"]


def test_avail_carries_nps_closures(park):
    a = park.get("/api/map/avail?w=gc&g=2").json()
    assert "CBG" in a["closed"]["nodes"] and a["closed"]["steps"]           # Phantom Ranch, the bridges (seed conditions)
    assert all(len(s) == 3 for s in a["closed"]["steps"])


# ---- trips for the search --------------------------------------------------------------------------------
def test_trips_are_the_searchs_results(app):
    t = app.get("/api/map/trips?" + EXACT).json()
    res = app.trekk.svc.results(app.trekk.svc and __import__("trekk.search", fromlist=["Query"]).Query.from_params(dict(
        w="gc", wm="exact", i="2026-12-15", o="2026-12-18", g="2")))
    opens = [x for x in t["trips"] if x["status"] == "open"]
    assert t["routes"] == len(res) and opens
    first = opens[0]
    assert first["key"].count(">") == 2 and first["start"] == "2026-12-15" and first["nights"] == 3
    assert first["s"] == res[0]["start"] and first["e"] == res[0]["end"] and first["shape"] in ("loop", "oab", "p2p")
    # every trip opens on the permit plan
    for x in t["trips"][:3]:
        assert app.get(f"/trip?{EXACT}&p={quote(x['key'])}&t={x['start']}&from=plan").status_code == 200


def test_trips_plan_ahead_when_not_released(app):
    t = app.get("/api/map/trips?w=gc&wm=months&m=2027-04&g=2").json()
    later = [x for x in t["trips"] if x["status"] == "later"]
    assert later and t["later"]["month"] == "April" and later[0]["opens"] == "Jan 1"


# ---- the three ways TREKK is used, end to end from a trip planned on the map ------------------------------
def test_last_minute_open_trip_books(app):
    """1: dates soon (past the online cutoff), every night open: the permit plan's next step is the tap guide."""
    q = f"{EXACT}&p={quote(TRIP)}&t=2026-12-15&from=plan"
    h = app.get("/trip?" + q).text                                # v7: one page, the tap guide up top
    assert "On Recreation.gov" in h and "Open Recreation.gov" in h and "/trip.pdf?" in h
    b = app.get("/book?" + q)                                      # old link: the same page
    assert b.status_code == 200 and "On Recreation.gov" in b.text


def test_not_released_yet_gets_release_reminders(app):
    """2: plan before permits are released: the next step is release reminders."""
    q = f"w=gc&wm=months&m=2027-04&g=2&p={quote(TRIP)}&t=2027-04-10&from=plan"
    t = app.get("/trip?" + q).text
    assert "Get reminders" in t and 'name="kind" value="later"' in t


def test_full_night_watches_for_cancellations(app):
    """3: some nights full (e.g. you got permits for the others): the next step is a cancellation alert."""
    a = app.get("/api/map/avail?w=gc&wm=months&m=2026-12&g=2").json()
    d0 = dt.date.fromisoformat(a["d0"])
    bm7 = a["camps"]["BM7"]
    full = [i for i, ch in enumerate(bm7) if ch == "x" and a["camps"]["BL7"][i + 1] in "ol" and a["camps"]["CIG"][i + 2] in "ol"]
    assert full, "the seed has a full night at Hermit Creek in December"
    start = (d0 + dt.timedelta(days=full[0])).isoformat()
    q = f"w=gc&wm=months&m=2026-12&g=2&p={quote(TRIP)}&t={start}&from=plan"
    h = app.get("/trip?" + q).text
    assert "Turn on alert" in h and "Wait, then book it all" in h and "Book now, swap it later" in h


# ---- the trip page (v6): map with colours only, each day, campsites open or a notification ----------------
def test_trip_page_is_condensed(app):
    q = f"{EXACT}&p={quote(TRIP)}&t=2026-12-15&from=plan"
    h = app.get("/trip?" + q).text
    assert "Each day" in h and h.count('class="t-day"') == 4                        # one row a day, details folded
    assert "All 3 campsites are open" in h and "Open Recreation.gov" in h
    assert "Your permit request" not in h and "Ready to book" not in h            # the old permit card is gone
    assert ">Book it<" not in h and ">Plan<" not in h                              # no Plan · Book it · Go tracker
    assert "Animals &amp; food" in h and "Parking &amp; shuttle" in h and "Getting there" not in h
    svg = h.split('aria-label="Hermit to Bright Angel route map"')[1].split("</svg>")[0] if 'route map"' in h else ""
    assert "Hermit TH" not in svg and "Night 1" not in svg                          # the map has no words


def test_trip_page_parking_is_short_with_links(app):
    h = app.get(f"/trip?{EXACT}&p={quote(TRIP)}&t=2026-12-15&open=access").text
    part = h.split('id="access"')[1].split('id="permit"')[0] if 'id="permit"' in h.split('id="access"')[1] else h.split('id="access"')[1]
    assert "gate code" in part and "nps.gov" in part
    assert "Hermit Road is closed to private cars" not in part                      # the long paragraphs are behind the links
