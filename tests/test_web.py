"""Every screen renders, links carry the search, and the booking guide says exactly what to tap."""
import re
from html import unescape
from urllib.parse import urlencode

import pytest

from conftest import WIREFRAME

Q = urlencode(WIREFRAME, safe=",")
TRIP = "p=TH-HER%3EBM7-BL7-CIG%3ETH-BA&t=2026-12-15"


def text(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


@pytest.mark.parametrize("url,title", [
    ("/", "TREKK · Where"),                                   # the first screen is Where, open
    ("/where", "TREKK · Where"),
    ("/where?pick=TH-HER", "TREKK · Where"),
    ("/where?st=TH-HER&sy=BL7:2", "TREKK · Where"),
    ("/where/map", "TREKK · Pick on the map"),
    ("/where/map?c=BL7", "TREKK · Pick on the map"),
    ("/where/map?c=TH-HER", "TREKK · Pick on the map"),
    ("/where?text=hermit", "TREKK · Where"),
    ("/where?text=yosemite", "TREKK · Where"),
    ("/when?" + Q, "TREKK · When, flexible"),
    ("/when/dates?wm=range&f=2026-12-10&u=2026-12-20", "TREKK · When, date range"),
    ("/when/dates?wm=range&f=2026-12-10&cm=2027-01", "TREKK · When, date range"),
    ("/when/exact?wm=exact&i=2026-12-15&o=2026-12-18", "TREKK · When, exact days"),
    ("/length?lm=exact&n=3", "TREKK · Time on trail, exact"),
    ("/length/range?lm=flex&nmin=2&nmax=4", "TREKK · Time on trail, flexible"),
    ("/who?g=2", "TREKK · Who"),
    ("/map", "TREKK · Browse parks on a map"),
    ("/results?" + Q, "TREKK · Results"),
    ("/filters?" + Q, "TREKK · Sort &amp; filter"),
    ("/route?" + Q + "&r=TH-HER%3ETH-BA", "TREKK · Ways to camp it"),
    ("/trip?" + Q + "&" + TRIP, "TREKK · Hermit to Bright Angel"),
    ("/book?" + Q + "&" + TRIP, "TREKK · Hermit to Bright Angel"),      # v7: booking is on the trip page
    ("/results?g=12", "TREKK · No trips found"),
])
def test_pages_render(app, url, title):
    r = app.get(url)
    assert r.status_code == 200, url
    assert f"<title>{title}</title>" in r.text
    assert 'name="viewport" content="width=390' in r.text          # iPhone layout


def test_results_numbers(app):
    html = app.get("/results?" + Q).text
    t = text(html)
    assert "9 routes" in t and "spots as of Nov 17, 1:06 PM" in html
    assert "Hermit to Bright Angel" in t and "Hermit → Bright Angel" in t and " mi " in t
    assert "Best: Dec 15–18 · 3+ spots" in t and "See all plans" in t
    assert "Bright Angel out and back" in t and "From Bright Angel and back" in t


def test_detail_numbers(app):
    t = text(app.get("/trip?" + Q + "&" + TRIP).text)
    for s in ("Tue Dec 15 – Fri Dec 18 · 2 people", "All 3 campsites are open", "Each day", "27.2", "↑4,175 ↓3,955 ft",
              "8.2 mi", "Hardest day 10.7 mi", "Parking & shuttle", "Do your own research"):
        assert s in t, s
    t = text(app.get("/book?" + Q + "&" + TRIP + "&open=cost").text)
    for s in ("$100 for 2 people", "Permit fee $10", "Camping · 2 people × 3 nights × $15 $90", "Total $100"):
        assert s in t, s


def test_booking_guide(app):
    """v7: an open trip's page leads with what to tap on Recreation.gov, then the itinerary."""
    html = app.get("/trip?" + Q + "&" + TRIP).text
    t = text(html)
    assert "All 3 campsites are open" in t and "On Recreation.gov" in t
    assert "1 Starting area: Requires Prev GC Experience" in t
    assert "2 Group size: 2" in t
    assert "3 Night 1, Tue Dec 15: Hermit Creek" in t
    assert "4 Night 2, Wed Dec 16: Monument Creek" in t
    assert "5 Night 3, Thu Dec 17: Havasupai Gardens" in t
    assert "6 Tap Book Now and log in" in t
    assert t.index("On Recreation.gov") < t.index("Each day")              # the next step first, the itinerary below
    assert "Alert me by" not in t and "Wait, then book" not in t           # nothing to choose when every night is open
    assert 'href="/go/recgov?' in html and "I booked it" in t               # counted (anonymously), then on to Recreation.gov
    r = app.get("/go/recgov?" + Q + "&" + TRIP, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "https://www.recreation.gov/permits/4675337/registration/detailed-availability?date=2026-12-15"
    assert "Hiker_Information_Sheet.pdf" not in html and "Date not bookable online?" not in html   # every night is online
    # old links (alert messages, bookmarks) land on the same page
    r = app.get("/book?" + Q + "&" + TRIP, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/trip?") and r.headers["location"].endswith("#next")


def test_every_link_resolves(app):
    """Crawl from the start page: every internal link answers 200 (no dead taps)."""
    seen, todo = set(), ["/", "/results?" + Q]
    while todo and len(seen) < 120:
        u = todo.pop()
        if u in seen:
            continue
        seen.add(u)
        r = app.get(u, follow_redirects=not u.startswith("/go/"))
        assert r.status_code == (303 if u.startswith("/go/") else 200), u
        if "text/html" not in r.headers.get("content-type", ""):
            continue
        for h in re.findall(r'href="(/[^"]*)"', r.text):
            h = unescape(h)
            if not h.startswith("/static") and h not in seen and len(seen) + len(todo) < 160:
                todo.append(h)
    assert len(seen) > 40


def test_pdf(app):
    r = app.get("/trip.pdf?" + Q + "&" + TRIP)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:4] == b"%PDF"


def test_bad_trip_is_404(app):
    assert app.get("/trip?p=nope&t=2026-12-15").status_code == 404
    assert app.get("/book?p=TH-HER%3EBM7%3ETH-BA&t=not-a-date").status_code == 404


def test_walkup_window_on_book(app):
    r = app.get("/book?p=TH-HER%3EBM7-BL7-CIG%3ETH-BA&t=2026-11-20&g=2")
    assert "Walk-up permits only" in text(r.text) and "Alert me by" not in text(r.text)


def test_watch_flow(app):
    form = {"p": "TH-HER>BM7-BL7-CIG>TH-BA", "t": "2026-11-28", "g": "2", "qs": "?" + Q, "mode": "book",
            "sms": "1", "phone": "(602) 555-0143", "em": "1", "email": "Hiker@Example.COM"}
    bad = app.post("/watch", data={**form, "phone": "12", "email": "nope"})
    assert bad.status_code == 422 and "Enter a 10-digit US mobile number" in bad.text and "Enter an email address" in bad.text
    none = app.post("/watch", data={k: v for k, v in form.items() if k not in ("sms", "em")})
    assert none.status_code == 422 and "Turn on text message or email" in none.text
    r = app.post("/watch", data=form, follow_redirects=False)
    loc = r.headers["location"]
    assert r.status_code == 303 and loc.startswith("/trip?") and "&alert=" in loc and loc.endswith("#next")
    tok = loc.split("&alert=")[1].split("&")[0]
    t = text(app.get(loc).text)                                   # back on the trip page: the alert is on, and what to book now
    assert "Alert on" in t and "(602) 555-0143" in t and "Book it now" in t and "is full, so book another campsite for now" in t
    assert "Alert me by" not in t and "Open Recreation.gov" in t
    page = app.get(f"/watch/{tok}")
    t = text(page.text)
    assert "Watching" in t and "Night 1 full" in t
    assert 'value="(602) 555-0143"' in page.text and 'value="Hiker@example.com"' in page.text
    w = app.trekk.db.get(tok)
    assert w["phone"] == "+16025550143" and w["email"] == "Hiker@example.com" and w["mode"] == "part"
    assert w["watch_nights"] == "1" and w["consent_at"]
    # change contact details, then stop
    tok = w["token"]
    app.post(f"/watch/{tok}/contact", data={"em": "1", "email": "new@example.com"})
    w = app.trekk.db.get(tok)
    assert w["sms_on"] == 0 and w["email"] == "new@example.com"
    app.post(f"/watch/{tok}/stop")
    assert app.trekk.db.get(tok)["status"] == "stopped"
    assert "Alert stopped" in text(app.get(f"/watch/{tok}?m=stopped").text)


def test_unknown_watch_token(app):
    assert app.get("/watch/does-not-exist").status_code == 404


def test_security_headers(app):
    r = app.get("/")
    assert r.headers["x-frame-options"] == "DENY" and r.headers["referrer-policy"] == "same-origin"
    assert app.get("/watch/x").headers["cache-control"] == "no-store"


# ---------------------------------------------------------------------------------------------------
# v2 changes
# ---------------------------------------------------------------------------------------------------
def test_search_flow_back_and_next(app):
    """v6: every question shows the others as rows; Back on the left from the second question on (nothing on the
    first), Next on the right; the last question (Who) has Search, which opens the trip map."""
    where = app.get("/where").text
    assert ">Next<" in where and ">Back<" not in where and ">Search<" not in where and "Anywhere" in where
    when = app.get("/when?w=gc").text
    assert ">Back<" in when and ">Next<" in when and ">Search<" not in when and "Date range" not in when
    assert ">Back<" in app.get("/length?lm=exact&n=3").text and ">Next<" in app.get("/length/range").text
    who = app.get("/who?g=2").text
    assert ">Search<" in who and ">Back<" in who and ">Next<" not in who and "First time backpacking the Grand Canyon?" not in who and "Best if you’ve hiked the Grand Canyon before" in who and 'href="/plan?' in who


def test_trail_graphic_all_green_or_grey(app):
    html = app.get("/length/range?lm=flex&nmin=2&nmax=4").text
    assert "background-color: transparent" not in html                    # no un-filled circle any more
    assert "padding-top: 22px" in html and "top: 16px" in html             # moons clear of the title; line through the middle


def test_filters_multi_difficulty_and_availability(app):
    t = text(app.get("/filters?" + Q).text)
    assert "Show only available" in t and "Show all trips" in t and "Based on the hardest day" in t
    assert "Out and back" in t and "Earliest start" in t and "Most popular" in t
    html = app.get("/filters?" + Q).text
    assert "width: 40px; height: 5px" not in html                           # grab handle removed
    both = text(app.get("/results?" + Q.replace("d=Moderate", "d=Moderate%2CHard")).text)
    assert "Moderate" in both and "Hard" in both


def test_no_direction_arrows_on_out_and_back(app):
    t = app.get("/results?" + Q).text
    card = t[t.index('aria-label="Bright Angel out and back"'):]
    card = card[:card.index("</a>")]
    assert 'rotate(' not in card                                           # arrows are rotated chevrons


def test_ways_rows_show_elevation_and_sites_left(app):
    t = text(app.get("/route?" + Q + "&r=TH-HER%3ETH-BA").text)
    assert "3 nights 4 days · 27.2 mi" in t and "Hermit Creek → Monument Creek → Havasupai Gardens" in t
    assert "plans · most spots open first" in t


def test_detail_water_sights_experience(app):
    t = text(app.get("/trip?" + Q + "&" + TRIP + "&open=days&dy=1").text)
    assert "Water: Monument Creek · flows year-round · treat it" in t
    assert "You’ll see:" in t and "The Monument" in t
    t = text(app.get("/trip?" + Q + "&" + TRIP + "&open=animals").text)
    assert "Animal-proof bag or box" in t and "Bear canister" in t and "Hanging food" in t


def test_walkup_box_only_when_it_applies():
    import datetime as dt
    from trekk import engine as E
    from trekk.ui import flow_pages as FP
    plan = E.Plan("TH-HER", "TH-BA", ("BM7", "BL7"), ())
    today = dt.date(2026, 11, 18)
    n = lambda st, d: E.Night(d, "BM7", st, 3)
    far = dt.date(2026, 12, 15)
    open_trip = E.Trip(plan, far, [n(E.OPEN, far), n(E.OPEN, far)], "open")
    walk_trip = E.Trip(plan, far, [n(E.OPEN, far), n(E.WALKUP, far)], "walkup")
    soon_trip = E.Trip(plan, dt.date(2026, 11, 20), [n(E.OPEN, far), n(E.OPEN, far)], "open")
    assert FP.walkup_block(open_trip, today) == ""
    assert "Hiker Information Form" in FP.walkup_block(walk_trip, today) and "Night 2" in FP.walkup_block(walk_trip, today)
    assert "Backcountry Information Center" in FP.walkup_block(soon_trip, today)


def test_water_report(app):
    r = app.post("/water", data={"c": "BL7", "s": "dry", "back": "/water?" + TRIP}, follow_redirects=False)
    assert r.status_code == 303 and "m=thanks" in r.headers["location"]
    t = text(app.get("/trip?" + Q + "&" + TRIP + "&open=days&dy=1").text)
    assert "Hiker report" in t and "dry" in t
    assert app.post("/water", data={"c": "nope", "s": "dry", "back": "https://evil.example"},
                    follow_redirects=False).headers["location"] == "/"


def test_whole_park_and_closures(park):
    t = text(park.get("/results").text)
    assert "hidden" in t and "closed (NPS)" in t and "Phantom Ranch" in t
    html = park.get("/results?av=all").text
    assert "CBG" not in re.findall(r'href="/(?:trip|route)[^"]*"', html).__str__()      # no trip through Phantom Ranch
    where = text(park.get("/where?w=gc").text)
    assert "20 trailheads" in where
    # a trip through closed Phantom Ranch still opens from a shared link, with a red warning
    d = text(park.get("/trip?p=TH-SK%3ECBG%3ETH-BA&t=2026-12-15&g=2").text)
    assert "Part of this trip is closed" in d


def test_admin_conditions(park):
    assert park.get("/admin/conditions").status_code == 401
    page = park.get("/admin/conditions?token=test-admin")
    assert page.status_code == 200 and "Black Bridge" in page.text
    cond = park.trekk.cond.current
    boat = next(s for s in cond.statements if "Boat Beach" in s.text)
    r = park.post("/admin/conditions/decide", data={"token": "test-admin", "id": boat.id, "action": "apply", "codes": "BL7"},
                  follow_redirects=False)
    assert r.status_code == 303
    assert "BL7" in park.trekk.cond.current.blocked()[0]
    park.post("/admin/conditions/decide", data={"token": "test-admin", "id": boat.id, "action": "clear"})
    assert "BL7" not in park.trekk.cond.current.blocked()[0]


def test_pdf_has_map_and_key(app):
    r = app.get("/trip.pdf?" + Q + "&" + TRIP)
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and len(r.content) < 1_500_000
    assert b"/Image" in r.content or b"/XObject" in r.content                 # the NPS map + key images
