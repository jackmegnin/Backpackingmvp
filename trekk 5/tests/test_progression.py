"""The MVP test's progression: Plan → Permit → Go, with three ways through Permit:
  1. every night open      → book it (the permit plan says exactly what to ask for)
  2. not released yet      → plan it anyway, get release reminders, then the watch takes over
  3. a night is full       → keep the plan, watch for cancellations (whole trip or any night, ± a day)
Plus the anonymous counts that tell us whether people use each path."""
import datetime as dt

from conftest import TODAY
from trekk import alerts as A
from trekk import engine as E
from trekk import release as R
from trekk.search import Query
from trekk.store import Store
from test_alerts import FakeNotifier, set_night, PLAN, START
from test_web import text

KEY = "TH-HER>BM7-BL7-CIG>TH-BA"
Q = "w=gc&wm=exact&i=2026-12-15&o=2026-12-18&g=2"
QL = "w=gc&wm=exact&i=2027-05-07&o=2027-05-10&g=2"
P = "p=TH-HER%3EBM7-BL7-CIG%3ETH-BA"


# ---- release schedule (NPS) ------------------------------------------------------------------------------
def test_release_schedule_matches_nps():
    sc = R.schedule(dt.date(2027, 5, 10))            # NPS table: May starts: lottery Dec 16 – Jan 1, everyone Feb 1
    assert (sc.lottery_opens, sc.lottery_closes, sc.public) == (dt.date(2026, 12, 16), dt.date(2027, 1, 1), dt.date(2027, 2, 1))
    assert sc.online_until == dt.date(2027, 5, 5)    # 5 days before the start date
    sc = R.schedule(dt.date(2027, 1, 20))            # January wraps the year
    assert (sc.lottery_opens, sc.public) == (dt.date(2026, 8, 16), dt.date(2026, 10, 1))
    assert sc.phase(dt.date(2026, 12, 2)) == "public"
    assert R.schedule(dt.date(2027, 5, 10)).phase(dt.date(2026, 12, 2)) == "before_lottery"
    assert R.schedule(dt.date(2027, 4, 10)).phase(dt.date(2026, 12, 2)) == "early_access"


def test_permit_state_for_each_path(svc):
    _, t = svc.trip(KEY, dt.date(2026, 12, 15), 2)
    assert R.permit_state(t, TODAY) == "book"
    _, t = svc.trip(KEY, dt.date(2027, 5, 7), 2)
    assert R.permit_state(t, TODAY) == "later"
    assert R.night_label(t.nights[0], t, TODAY) == ("Opens Feb 1", "later")
    _, t = svc.trip(PLAN, START, 2)                  # night 1 full in the seed
    assert R.permit_state(t, TODAY) == "watch"
    assert R.night_label(t.nights[0], t, TODAY)[0] == "Full · cancellations possible"


# ---- 1. plan before getting a permit ---------------------------------------------------------------------
def test_open_trip_shows_the_permit_request_and_book(app):
    html = app.get(f"/trip?{Q}&{P}&t=2026-12-15").text
    assert "Each day" in html and "Hermit Creek" in html                           # v6: each day, not a permit card
    assert "All 3 campsites are open" in html and "On Recreation.gov" in html and ">Open Recreation.gov<" in html


# ---- 2. not released yet ---------------------------------------------------------------------------------
def test_builder_lets_you_plan_nights_that_are_not_released(svc):
    q = Query.from_params(dict(w="gc", wm="exact", i="2027-05-07", o="2027-05-10", g="2"))
    st = svc.builder.state(q, "TH-HER", [])
    by = {c["code"]: c for c in st["candidates"]}
    assert by["BM7"]["status"] == "later" and by["BM7"]["opens"] == "Opens Feb 1"
    assert st["release"]["public"] == "Feb 1" and st["release"]["lottery"] == "Dec 16"
    assert st["suggestions"] and "opens Feb 1" in st["suggestions"][0]["sub"]      # popular routes, not availability
    st = svc.builder.state(q, "TH-HER", ["BM7", "BL7", "CIG"], "TH-BA")
    assert st["review"]["permit"] == "later" and st["review"]["nights_status"][0]["label"] == "Opens Feb 1"


def test_not_released_trip_leads_to_release_reminders(app):
    html = app.get(f"/trip?{QL}&{P}&t=2027-05-07").text
    t = text(html)
    assert "Opens Feb 1" in t and "Not released yet" in t and "Remind me by" in t and "Get reminders" in t
    assert 'name="kind" value="later"' in html and "On Recreation.gov" not in t      # no booking steps yet
    assert "How the release works" in t                                              # one tap away, not up front
    r = app.get(f"/book?{QL}&{P}&t=2027-05-07", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/trip?")


def test_results_offer_routes_to_plan_ahead(app):
    html = app.get("/results?w=gc&wm=months&m=2027-04,2027-05&g=2").text
    assert "Plan ahead" in html and "Opens Jan 1" in html and "Plan it" in html


def test_release_reminders_then_watch(svc, store, net, settings, tmp_path):
    db = Store(tmp_path / "r.sqlite3")
    n = FakeNotifier()
    start = dt.date(2027, 5, 7)
    w = db.create_watch(plan_key=KEY, start_date=start.isoformat(), nights=3, group_size=2, mode="all", watch_nights=[],
                        phone=None, email="a@b.co", sms_on=False, email_on=True, kind="later")
    assert w["kind"] == "later"
    assert A.check_all(svc, db, n, settings, TODAY)["reminded"] == 0                  # Nov: nothing due yet
    assert A.check_all(svc, db, n, settings, dt.date(2026, 12, 15))["reminded"] == 1   # day before the lottery
    assert "early access lottery" in n.sent[-1][1]
    assert A.check_all(svc, db, n, settings, dt.date(2026, 12, 20))["reminded"] == 0   # not twice
    stats = A.check_all(svc, db, n, settings, dt.date(2027, 2, 1))                      # release day: one message
    assert stats["reminded"] == 1 and "open to everyone" in n.sent[-1][1]
    kinds = [a["kind"] for a in db.alerts(w["id"])]
    assert kinds.count("reminder") == 2


# ---- 3. trips that need a cancellation --------------------------------------------------------------------
def test_full_trip_leads_to_a_reviewed_cancellation_watch(app):
    q = "wm=months&m=2026-11,2026-12&g=2"
    t = "p=TH-HER%3EBM7-BL7-CIG%3ETH-BA&t=2026-11-28"
    html = app.get(f"/trip?{q}&{t}").text
    tx = text(html)
    assert "is full on night 1" in tx and "Wait, then book it all" in tx and "Book now, swap it later" in tx
    assert 'name="kind" value="cancel"' in html and "Alert me by" in tx
    # booking steps are there for "book now" only (hidden until it's picked)
    assert '<div class="t-onlybook">' in html and "is full, so book another campsite for now" in tx
    r = app.get(f"/alert?{q}&{t}&kind=cancel", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/trip?")


def test_watch_also_checks_a_day_either_side(svc, store, net, settings, tmp_path):
    store.current()
    db = Store(tmp_path / "f.sqlite3")
    n = FakeNotifier()
    db.create_watch(plan_key=PLAN, start_date=START.isoformat(), nights=3, group_size=2, mode="all", watch_nights=[],
                    phone=None, email="a@b.co", sms_on=False, email_on=True, kind="cancel", flex_days=1)
    other = START + dt.timedelta(days=1)
    _, t = svc.trip(PLAN, other, 2)
    for i, x in enumerate(t.nights):                 # make the day-later trip fully open
        set_night(store, net, x.place, other + dt.timedelta(days=i), 3, 12)
        store.current()                              # each edit builds on the last one
    stats = A.check_all(svc, db, n, settings, TODAY)
    assert stats["alerted"] == 1
    assert "a day later" in n.sent[-1][1] and f"t={other.isoformat()}" in n.sent[-1][1]


def test_any_night_mode_alerts_when_one_full_night_opens(svc, store, net, settings, tmp_path):
    store.current()
    db = Store(tmp_path / "a.sqlite3")
    n = FakeNotifier()
    db.create_watch(plan_key=PLAN, start_date=START.isoformat(), nights=3, group_size=2, mode="any", watch_nights=[1],
                    phone=None, email="a@b.co", sms_on=False, email_on=True)
    assert A.check_all(svc, db, n, settings, TODAY)["alerted"] == 0
    set_night(store, net, "BM7", START, 2, 12)
    assert A.check_all(svc, db, n, settings, TODAY)["alerted"] == 1


def test_setting_alerts_records_kind_and_days(app):
    for kind, qs, t in (("later", QL, "2027-05-07"), ("cancel", "wm=months&m=2026-11,2026-12&g=2", "2026-11-28")):
        r = app.post("/watch", data=dict(p=KEY, t=t, g="2", qs="?" + qs, kind=kind, flex="1", em="1", email="t@e.st"),
                     follow_redirects=False)
        loc = r.headers["location"]
        assert r.status_code == 303 and loc.startswith("/trip?") and "&alert=" in loc
        page = app.get("/watch/" + loc.split("&alert=")[1].split("&")[0]).text
        assert ("Wait for release" if kind == "later" else "Watch it") in page
        assert "also a day earlier or later" in page


# ---- the counts -------------------------------------------------------------------------------------------
def test_anonymous_counts_and_funnel(tmp_path):
    db = Store(tmp_path / "e.sqlite3")
    for sid, state in (("s1", "book"), ("s2", "later"), ("s3", "watch")):
        db.event(sid, "permit_viewed", state=state, plan_key=KEY)
    db.event("s2", "alert_set", state="later", kind="later")
    db.event("s1", "recgov_opened", state="book")
    db.event("s1", "nope")                            # unknown names are ignored
    f = db.funnel()
    assert f["sessions"] == 3 and f["steps"]["permit_viewed"] == 3
    assert f["by_state"]["later"]["alert_set"] == 1 and f["alerts"] == {"later": 1}
    cols = [r[1] for r in db.db().execute("PRAGMA table_info(events)")]
    assert not {"ip", "phone", "email", "client_hash"} & set(cols)


def test_funnel_page_is_admin_only(app):
    assert app.get("/admin/funnel").status_code == 401


def test_no_reminder_for_a_step_that_already_happened(svc, settings, tmp_path):
    """April starts on Dec 3: the lottery (Nov 16 – Dec 1) is over, so the first reminder is the public release."""
    db = Store(tmp_path / "s.sqlite3")
    n = FakeNotifier()
    db.create_watch(plan_key=KEY, start_date="2027-04-09", nights=3, group_size=2, mode="all", watch_nights=[],
                    phone=None, email="a@b.co", sms_on=False, email_on=True, kind="later")
    assert A.check_all(svc, db, n, settings, dt.date(2026, 12, 3))["reminded"] == 0
    assert R.lottery_text(dt.date(2027, 4, 9), dt.date(2026, 12, 3)) == "the lottery closed Dec 1; winners book first"
    assert A.check_all(svc, db, n, settings, dt.date(2026, 12, 31))["reminded"] == 1
    assert "Tomorrow (Jan 1)" in n.sent[-1][1]
