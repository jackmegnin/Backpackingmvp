"""End to end, with a fake Recreation.gov: set an alert on the trip page -> the quick check fetches only the watched
months -> a cancellation opens the full night -> one message goes out with a link back to the trip page."""
import asyncio
import functools

import httpx

from conftest import TODAY
from test_alerts import PLAN, START
from test_web import text
from trekk import scraper as S

QM = "w=gc&wm=months&m=2026-11,2026-12&g=2"


def fake_recgov(snapshot, opened):
    """Serves each division-month from the snapshot, with the (division, date) pairs in `opened` set to open."""
    by = {}
    for r in snapshot.rows:
        by.setdefault((r.division_id, r.date.year, r.date.month), []).append(r)
    calls = []

    def handler(request):
        did = request.url.path.split("/")[-3]
        y, m = int(request.url.params["year"]), int(request.url.params["month"])
        calls.append((did, y, m))
        g, p = {}, {}
        for r in by.get((did, y, m), []):
            gl, pl = (max(1, r.groups_left), max(8, r.people_left)) if (did, r.date) in opened else (r.groups_left, r.people_left)
            base = dict(show_walkup=r.walkup, is_hidden=r.hidden, season_type=r.season)
            g[r.date.isoformat()] = dict(base, total=r.groups_total, remaining=gl)
            p[r.date.isoformat()] = dict(base, total=r.people_total, remaining=pl)
        return httpx.Response(200, json={"payload": {"quota_type_maps": {"ConstantQuotaUsageDaily": g,
                                                                          "QuotaUsageByMemberDaily": p}}})
    return handler, calls


class Outbox:
    def __init__(self):
        self.sent, self.admins = [], []
        self.email_ready, self.sms_ready, self.email_via = True, True, "test"

    def send(self, w, subject, sms, email):
        self.sent.append((subject, sms, email))
        return ["email"], []

    def admin(self, subject, text):
        self.admins.append(subject)


def test_alert_end_to_end(app, monkeypatch):
    T = app.trekk
    T.notifier = Outbox()
    # 1. on the trip page: night 1 (Hermit Creek) is full -> wait, then book; alert by email
    page = text(app.get(f"/trip?{QM}&p=TH-HER%3EBM7-BL7-CIG%3ETH-BA&t={START.isoformat()}").text)
    assert "Hermit Creek is full on night 1" in page
    r = app.post("/watch", data=dict(p=PLAN, t=START.isoformat(), g="2", qs="?" + QM, kind="cancel", mode="wait",
                                     em="1", email="hiker@example.com"), follow_redirects=False)
    assert r.status_code == 303
    tok = r.headers["location"].split("&alert=")[1].split("&")[0]
    assert T.notifier.sent[-1][0].startswith("Watching Hermit to Bright Angel")        # the confirmation
    # 2. someone cancels: Hermit Creek opens on START. The quick check sees it.
    snap = T.avail.snapshot
    bm7 = {d for d, x in T.net.divisions.items() if x["place_code"] == "BM7"}
    handler, calls = fake_recgov(snap, {(d, START) for d in bm7})
    monkeypatch.setattr(S, "scrape", functools.partial(S.scrape, transport=httpx.MockTransport(handler), today=TODAY))
    res = asyncio.run(T.run_scrape(hot=True))
    assert res["status"] == "ok" and res["alerts"]["alerted"] == 1
    watched = {T.net.divisions[d]["place_code"] for d, _, _ in calls}
    assert watched == {"BM7", "BL7", "CIG"} and len(calls) == len(T.hot_jobs()) < 20      # a handful, not 1,000
    subject, sms, email = T.notifier.sent[-1]
    assert subject.startswith("Open now: Hermit to Bright Angel") and "Hermit Creek" in sms
    link = sms.split("Book: ")[1].split()[0]
    assert f"&alert={tok}" in link and link.startswith("https://trekk.test/trip?")
    # 3. the link opens the trip page: every night open now, what to tap, alert still shown
    t = text(app.get(link.replace("https://trekk.test", "")).text)
    assert "All 3 campsites are open" in t and "On Recreation.gov" in t and "Alert on" in t
    # 4. the next check doesn't send it again
    res = asyncio.run(T.run_scrape(hot=True))
    assert res["alerts"]["alerted"] == 0 and len(T.notifier.sent) == 2
    assert T.stale() is False and app.get("/healthz").json()["last_quick"]["status"] == "ok"
