"""v7: one trip page (book now or wait), quick checks of watched months, alerts that don't get lost, Resend email."""
import asyncio
import datetime as dt
import json

import httpx

from conftest import TODAY
from test_alerts import FakeNotifier, set_night, PLAN, START
from test_web import text
from trekk import alerts as A
from trekk import notify as NT
from trekk import scraper as S
from trekk.store import Store

P = "p=TH-HER%3EBM7-BL7-CIG%3ETH-BA"
QM = "w=gc&wm=months&m=2026-11,2026-12&g=2"
TRIP = f"{QM}&{P}&t={START.isoformat()}"           # night 1 (Hermit Creek) is full in the seed


# ---- the trip page ---------------------------------------------------------------------------------------
def test_full_night_suggests_waiting_when_the_others_have_room(app):
    h = app.get("/trip?" + TRIP).text
    wait = h[h.index('value="wait"'):h.index('value="book"')]
    assert "checked" in wait and "Suggested" in wait                       # nothing else is about to go: wait
    assert "Turn on alert" in h


def test_full_night_suggests_booking_now_when_another_night_is_nearly_gone(app):
    store = app.trekk.avail
    store.current()
    set_night(store, app.trekk.net, "BL7", START + dt.timedelta(days=1), 1, 4)    # night 2: 1 site left
    h = app.get("/trip?" + TRIP).text
    book = h[h.index('value="book"'):h.index('</label>', h.index('value="book"'))]
    assert "checked" in book and "Suggested" in book and "Night 2 has only 1 site left" in book
    t = text(h)
    assert "Cancel by" in t or "Too late for a refund" in t                  # the money side of booking now
    assert "$10 permit fee isn’t refunded" in t or "was refundable until" in t


def test_refund_line_dates():
    from trekk.ui import trip_page as TP

    class T:
        start = dt.date(2027, 1, 15)
        nights = [0, 0, 0]
    assert TP.refund_line(T, 2, dt.date(2026, 12, 1)) == ("Not the trip you wanted? Cancel by Dec 16 and get $90 back "
                                                          "(the $10 permit fee isn’t refunded).")
    assert TP.refund_line(T, 2, dt.date(2026, 12, 20)).startswith("Too late for a refund")


def test_book_now_alert_then_swap_it_in(app):
    form = dict(p=PLAN, t=START.isoformat(), g="2", qs="?" + QM, kind="cancel", mode="book", em="1", email="a@b.co")
    r = app.post("/watch", data=form, follow_redirects=False)
    loc = r.headers["location"]
    tok = loc.split("&alert=")[1].split("&")[0]
    w = app.trekk.db.get(tok)
    assert w["mode"] == "part" and w["watch_nights"] == "1"
    t = text(app.get(loc).text)
    assert "Alert on" in t and "when Hermit Creek opens" in t and "Book it now" in t
    # the night opens: the same link now says how to swap it in
    set_night(app.trekk.avail, app.trekk.net, "BM7", START, 2, 12)
    t = text(app.get(loc).text)
    assert "Swap it in" in t and "change it to Hermit Creek" in t and "Haven’t booked yet?" in t
    # someone else's token doesn't show here
    assert "Alert on" not in text(app.get("/trip?" + TRIP + "&alert=nope").text)


def test_wait_alert_shows_no_booking_steps(app):
    form = dict(p=PLAN, t=START.isoformat(), g="2", qs="?" + QM, kind="cancel", mode="wait", em="1", email="a@b.co")
    loc = app.post("/watch", data=form, follow_redirects=False).headers["location"]
    tok = loc.split("&alert=")[1].split("&")[0]
    assert app.trekk.db.get(tok)["mode"] == "all"
    t = text(app.get(loc).text)
    assert "Alert on" in t and "Book it now" not in t and "On Recreation.gov" not in t and "Share with your group" in t


def test_form_errors_stay_on_the_trip_page(app):
    r = app.post("/watch", data=dict(p=PLAN, t=START.isoformat(), g="2", qs="?" + QM, kind="cancel", mode="book",
                                     em="1", email="nope"))
    assert r.status_code == 422 and "Enter an email address" in r.text and "Each day" in r.text
    i = r.text.index('value="book"')
    assert "checked" in r.text[i:i + 20]                                   # your choice is kept


# ---- quick checks of watched months ------------------------------------------------------------------------
def test_hot_jobs_are_the_watched_months(app):
    T = app.trekk
    assert T.hot_jobs() == set()
    T.db.create_watch(plan_key=PLAN, start_date="2026-12-30", nights=3, group_size=2, mode="all", watch_nights=[],
                      phone=None, email="a@b.co", sms_on=False, email_on=True)
    jobs = T.hot_jobs()
    places = {T.net.divisions[d]["place_code"] for d, _, _ in jobs}
    assert places == {"BM7", "BL7", "CIG"} and {(y, m) for _, y, m in jobs} == {(2026, 12), (2027, 1)}


def test_quick_check_swaps_in_only_what_it_fetched(net, seed_snapshot):
    calls = []
    from pathlib import Path
    RELEASED = json.loads((Path(__file__).parent / "fixtures" / "month_released.json").read_text())

    def handler(request):
        calls.append((request.url.path.split("/")[-3], int(request.url.params["month"])))
        return httpx.Response(200, json=RELEASED)

    only = {("4675337142", 2026, 12)}
    snap = asyncio.run(S.scrape(net, scope="app", camps=("BM7", "BL7"), months_ahead=2, rate=1000,
                                previous=seed_snapshot, transport=httpx.MockTransport(handler), only=only,
                                today=dt.date(2026, 11, 18)))
    assert calls == [("4675337142", 12)]                                     # one request, not a full sweep
    new = {r.date: r for r in snap.rows if r.division_id == "4675337142" and r.date.month == 12}
    assert new[dt.date(2026, 12, 15)].groups_left == 3
    other = lambda s: sorted((r.division_id, r.date, r.groups_left) for r in s.rows
                             if r.division_id != "4675337142" and dt.date(2026, 11, 18) <= r.date <= dt.date(2027, 5, 17))
    assert other(snap) == other(seed_snapshot)                              # everything else kept as it was
    log = dict(snap.log)
    assert "Last quick check" in log and log["Finished"] == dict(seed_snapshot.log)["Finished"]


# ---- alerts that can't be delivered are retried ------------------------------------------------------------
class DownNotifier(FakeNotifier):
    def __init__(self):
        super().__init__()
        self.down, self.admins = True, []

    def send(self, w, subject, sms, email):
        self.sent.append((subject, sms, email))
        return ([], ["smtp error: down"]) if self.down else (["email"], [])

    def admin(self, subject, text):
        self.admins.append(subject)


def test_undelivered_alert_is_retried(svc, store, net, settings, tmp_path):
    store.current()
    db = Store(tmp_path / "d.sqlite3")
    n = DownNotifier()
    w = db.create_watch(plan_key=PLAN, start_date=START.isoformat(), nights=3, group_size=2, mode="all", watch_nights=[],
                        phone=None, email="a@b.co", sms_on=False, email_on=True, state=dict(ready=False))
    set_night(store, net, "BM7", START, 2, 12)
    assert A.check_all(svc, db, n, settings, TODAY)["alerted"] == 0 and len(n.sent) == 1
    assert not json.loads(db.get(w["token"])["last_state"]).get("ready")   # not marked as sent
    n.down = False
    assert A.check_all(svc, db, n, settings, TODAY)["alerted"] == 1 and len(n.sent) == 2
    assert A.check_all(svc, db, n, settings, TODAY)["alerted"] == 0          # and not twice


def test_alert_gives_up_after_max_tries_and_tells_the_admin(svc, store, net, settings, tmp_path):
    store.current()
    db = Store(tmp_path / "g.sqlite3")
    n = DownNotifier()
    db.create_watch(plan_key=PLAN, start_date=START.isoformat(), nights=3, group_size=2, mode="all", watch_nights=[],
                    phone=None, email="a@b.co", sms_on=False, email_on=True, state=dict(ready=False))
    set_night(store, net, "BM7", START, 2, 12)
    for _ in range(A.MAX_SEND_TRIES + 2):
        A.check_all(svc, db, n, settings, TODAY)
    assert len(n.sent) == A.MAX_SEND_TRIES and n.admins == ["an alert couldn't be delivered"]


# ---- Resend email --------------------------------------------------------------------------------------------
def test_resend_email(monkeypatch, settings):
    import dataclasses
    s = dataclasses.replace(settings, resend_api_key="re_test", email_from="alerts@trekk.test")
    seen = {}

    def post(url, json=None, headers=None, timeout=None, **kw):
        seen.update(url=url, json=json, headers=headers)
        return httpx.Response(200, json={"id": "abc"}, request=httpx.Request("POST", url))
    monkeypatch.setattr(NT.httpx, "post", post)
    n = NT.Notifier(s)
    assert n.email_ready and n.email_via == "resend"
    assert n.send_email("a@b.co", "Hi", "Body") == (True, "abc")
    assert seen["url"] == "https://api.resend.com/emails" and seen["headers"]["Authorization"] == "Bearer re_test"
    assert seen["json"]["to"] == ["a@b.co"] and seen["json"]["from"] == "TREKK <alerts@trekk.test>"


# ---- ops --------------------------------------------------------------------------------------------------
def test_admin_test_alert_and_health(park):
    assert park.post("/admin/test-alert", json={"email": "a@b.co"}).status_code == 401
    r = park.post("/admin/test-alert", json={"email": "a@b.co"}, headers={"Authorization": "Bearer test-admin"})
    assert r.status_code == 200 and r.json()["delivered"] == ["email"]       # printed to the log without email set up
    h = park.get("/healthz").json()
    assert h["ok"] and h["stale"] is False and "last_quick" in h and h["email_via"] == "console"


def test_scheduler_runs_full_sweeps_and_quick_checks_in_between(settings, monkeypatch, seed_snapshot):
    import dataclasses
    from trekk import web
    from trekk.availability import write_json
    s = dataclasses.replace(settings, scrape_interval_min=0.06, hot_interval_min=0.02)     # 3.6 s and 1.2 s
    write_json(seed_snapshot, s.availability_json)
    T = web.Trekk(s)
    runs = []

    async def fake(hot=False):
        runs.append("quick" if hot else "full")
    monkeypatch.setattr(T, "_safe_scrape", fake)

    async def go():
        task = asyncio.create_task(T.scheduler())
        await asyncio.sleep(5.5)
        task.cancel()
    asyncio.run(go())
    assert runs.count("full") == 1 and runs.count("quick") >= 2 and runs[0] == "quick"


def test_privacy_terms_and_help(app):
    for u, words in (("/privacy", "never shared with third parties"), ("/terms", "Reply STOP to stop, HELP for help")):
        r = app.get(u)
        assert r.status_code == 200 and words in r.text
    h = app.get("/trip?" + TRIP).text
    assert 'href="/privacy"' in h and 'href="/terms"' in h                   # next to the opt-in
    r = app.post("/twilio/inbound", data={"From": "+16025550143", "Body": "help"})
    assert "<Message>TREKK trip alerts" in r.text and "Reply STOP to stop" in r.text


def test_texts_only_offered_when_twilio_is_set_up(settings, monkeypatch, seed_snapshot):
    import dataclasses
    from fastapi.testclient import TestClient
    from trekk import web
    from trekk.availability import write_json
    from trekk.ui import flow_pages as FP
    s = dataclasses.replace(settings, base_url="https://trekk.example.com")
    write_json(seed_snapshot, s.availability_json)
    monkeypatch.setattr(web.Trekk, "today", lambda self: TODAY)
    monkeypatch.setitem(FP.CHANNELS, "sms", True)
    with TestClient(web.create_app(s)) as c:
        h = c.get("/trip?" + TRIP).text
        assert "Text message" not in h and "Email" in h                       # no Twilio: no text option
        r = c.post("/watch", data=dict(p=PLAN, t=START.isoformat(), g="2", qs="?" + QM, kind="cancel", mode="wait",
                                       sms="1", phone="(602) 555-0143"))
        assert r.status_code == 422 and "Turn on email so we can alert you." in r.text
    FP.CHANNELS["sms"] = True


# ---- v7.1 ---------------------------------------------------------------------------------------------------
def test_booking_steps_say_trekk_cant_book(app):
    t = text(app.get("/trip?" + TRIP).text)
    assert "TREKK can’t book permits for you, so follow these steps:" in t


def test_map_asks_start_then_finish_then_nights(app):
    h = app.get("/plan?" + QM).text
    assert "Step 2 of 3 · Choose where you’ll finish" in h and "Step 3 of 3 · Add a campsite for each night" in h
    assert "const mode = () => !S.start ? 'start' : !S.end ? 'end' : 'plan';" in h
    assert "your last night" in h and "Is ' + esc(" not in h               # the finish trailhead ends it: no "last night?" question
    assert "The dotted line is the suggested way" in h
