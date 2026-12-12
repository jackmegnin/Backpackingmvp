"""Alerts fire when the watched night opens, not twice, and log when an opening is taken again."""
import dataclasses
import datetime as dt

from conftest import TODAY
from trekk import alerts as A
from trekk import engine as E
from trekk.availability import write_json
from trekk.store import Store

PLAN = "TH-HER>BM7-BL7-CIG>TH-BA"
START = dt.date(2026, 11, 28)            # night 1 (BM7, Sat Nov 28) is full in the seed data


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def send(self, w, subject, sms, email):
        self.sent.append((subject, sms, email))
        return ["sms", "email"], []


def set_night(store, net, place, date, groups_left, people_left):
    """Edit the availability on disk the way a new scrape would."""
    snap = store.snapshot
    divs = {d for d, x in net.divisions.items() if x["place_code"] == place and x["use_in_app"] and x["group_min"] <= 2 <= x["group_max"]}
    rows = [dataclasses.replace(r, groups_left=groups_left, people_left=people_left)
            if r.division_id in divs and r.date == date else r for r in snap.rows]
    snap = dataclasses.replace(snap, rows=rows, log=snap.log + [("Edited", str(groups_left))])
    write_json(snap, store.json_path)
    store._stamp = None                  # make the store reload


def test_alert_lifecycle(svc, store, net, settings, tmp_path):
    store.current()
    db = Store(tmp_path / "t.sqlite3")
    n = FakeNotifier()
    info, trip = svc.trip(PLAN, START, 2)
    assert trip.status == "watch" and trip.nights[0].status == E.WATCH_FULL
    w = db.create_watch(plan_key=PLAN, start_date=START.isoformat(), nights=3, group_size=2, mode="all", watch_nights=[],
                        phone="+16025550143", email="a@b.co", sms_on=True, email_on=True, state=dict(ready=False))
    assert A.check_all(svc, db, n, settings, TODAY)["alerted"] == 0 and not n.sent

    set_night(store, net, "BM7", START, 2, 12)                     # a cancellation: night 1 opens
    stats = A.check_all(svc, db, n, settings, TODAY)
    assert stats["alerted"] == 1 and len(n.sent) == 1
    subject, sms, email = n.sent[0]
    assert subject == "Open now: Hermit to Bright Angel, Nov 28 – Dec 1"
    assert "Hermit Creek for Sat Nov 28 just opened" in sms and "All 3 nights are open now" in sms
    assert "/trip?" in sms and "p=TH-HER%3EBM7-BL7-CIG%3ETH-BA" in sms and "t=2026-11-28" in sms
    assert A.check_all(svc, db, n, settings, TODAY)["alerted"] == 0 and len(n.sent) == 1   # no repeat

    set_night(store, net, "BM7", START, 0, 4)                      # someone else booked it
    assert A.check_all(svc, db, n, settings, TODAY)["taken"] == 1
    hist = db.alerts(w["id"])
    assert hist[0]["kind"] == "taken" and "Still watching" in hist[0]["text"]
    assert hist[1]["kind"] == "opened" and hist[1]["channels"] == "sms,email"


def test_watch_ends_when_online_booking_closes(svc, store, settings, tmp_path):
    store.current()
    db = Store(tmp_path / "t.sqlite3")
    n = FakeNotifier()
    w = db.create_watch(plan_key=PLAN, start_date=START.isoformat(), nights=3, group_size=2, mode="all", watch_nights=[],
                        phone=None, email="a@b.co", sms_on=False, email_on=True)
    stats = A.check_all(svc, db, n, settings, START - dt.timedelta(days=3))
    assert stats["ended"] == 1 and db.get(w["token"])["status"] == "expired"
    assert "walk-up" in n.sent[0][2]


def test_contacts_are_purged_after_retention(tmp_path):
    db = Store(tmp_path / "t.sqlite3")
    w = db.create_watch(plan_key=PLAN, start_date="2026-12-01", nights=3, group_size=2, mode="all", watch_nights=[],
                        phone="+16025550143", email="a@b.co", sms_on=True, email_on=True)
    db.end(w["id"], "stopped")
    assert db.purge_contacts(30) == 0
    db.db().execute("UPDATE watches SET ended_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (w["id"],))
    assert db.purge_contacts(30) == 1
    w = db.get(w["token"])
    assert w["phone"] is None and w["email"] is None
