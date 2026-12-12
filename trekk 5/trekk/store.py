"""SQLite storage for trip watches (the alerts people set up) and the alerts sent.

Privacy rules built in:
  * a phone number / email is only stored for a watch the person created, with the time they agreed;
  * it is only used for that watch's alerts;
  * once a watch ends (stopped, expired or the trip passed) the contact details are erased after
    `contact_retention_days` (purge_contacts runs after every alert check).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import secrets
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS watches (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    token            TEXT    NOT NULL UNIQUE,      -- secret link to manage the watch (no accounts)
    plan_key         TEXT    NOT NULL,             -- TH-HER>BM7-BL4-CIG>TH-BA
    start_date       TEXT    NOT NULL,             -- YYYY-MM-DD (hike-in day)
    nights           INTEGER NOT NULL,
    group_size       INTEGER NOT NULL,
    mode             TEXT    NOT NULL DEFAULT 'all',   -- all = alert when every night is open; part = only the watched nights
    watch_nights     TEXT    NOT NULL DEFAULT '',      -- comma list of night numbers to watch ('' = all nights)
    phone            TEXT,                          -- E.164, e.g. +15555550123
    email            TEXT,
    sms_on           INTEGER NOT NULL DEFAULT 0,
    email_on         INTEGER NOT NULL DEFAULT 0,
    consent_at       TEXT    NOT NULL,             -- when they agreed to alerts (UTC ISO)
    created_at       TEXT    NOT NULL,
    updated_at       TEXT    NOT NULL,
    status           TEXT    NOT NULL DEFAULT 'active',  -- active | stopped | expired
    ended_at         TEXT,
    last_state       TEXT    NOT NULL DEFAULT '{}',      -- JSON: what the last check saw
    last_alert_at    TEXT,
    alerts_sent      INTEGER NOT NULL DEFAULT 0,
    client_hash      TEXT,                          -- salted hash of the IP, only for rate limits
    search_qs        TEXT    NOT NULL DEFAULT ''    -- the search the watch came from (for back links)
);
CREATE INDEX IF NOT EXISTS watches_status ON watches(status);
CREATE INDEX IF NOT EXISTS watches_phone ON watches(phone);
CREATE INDEX IF NOT EXISTS watches_email ON watches(email);

CREATE TABLE IF NOT EXISTS alerts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    watch_id    INTEGER NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
    created_at  TEXT    NOT NULL,
    kind        TEXT    NOT NULL,      -- confirm | opened | taken | ended
    text        TEXT    NOT NULL,      -- what the person sees in Recent alerts
    channels    TEXT    NOT NULL DEFAULT '',   -- sms,email (empty = history only, nothing sent)
    delivered   INTEGER NOT NULL DEFAULT 1,
    error       TEXT
);
CREATE INDEX IF NOT EXISTS alerts_watch ON alerts(watch_id, created_at);

-- One-tap water reports from hikers (no names, phones or emails; client_hash only limits spam)
CREATE TABLE IF NOT EXISTS water_reports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    place       TEXT    NOT NULL,      -- campsite / use-area code, e.g. BL7
    status      TEXT    NOT NULL,      -- flowing | low | dry
    seen_on     TEXT    NOT NULL,      -- YYYY-MM-DD the hiker saw it
    created_at  TEXT    NOT NULL,
    client_hash TEXT
);
CREATE INDEX IF NOT EXISTS water_reports_place ON water_reports(place, seen_on);

-- Anonymous usage events for the MVP test (no names, phones, emails or IPs; a random per-browser-session id)
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT    NOT NULL,
    session     TEXT    NOT NULL,      -- random id from a session cookie (no account, no IP)
    name        TEXT    NOT NULL,      -- plan_started | plan_done | permit_viewed | book_started | recgov_opened | booked |
                                       -- alert_review | alert_set
    state       TEXT    NOT NULL DEFAULT '',   -- permit state when it happened: book | later | watch | unknown | ...
    kind        TEXT    NOT NULL DEFAULT '',   -- alert kind: later | cancel
    plan_key    TEXT    NOT NULL DEFAULT '',
    start_date  TEXT    NOT NULL DEFAULT '',
    group_size  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS events_name ON events(name, created_at);
"""


def utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


class Store:
    def __init__(self, path: Path, salt: str = ""):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self.salt = salt or self._salt()
        with self.db() as c:
            c.executescript(SCHEMA)
            cols = {r["name"] for r in c.execute("PRAGMA table_info(watches)")}
            if "kind" not in cols:            # v5: release reminders vs cancellation watches, ± days
                c.execute("ALTER TABLE watches ADD COLUMN kind TEXT NOT NULL DEFAULT 'cancel'")
            if "flex_days" not in cols:
                c.execute("ALTER TABLE watches ADD COLUMN flex_days INTEGER NOT NULL DEFAULT 0")

    def _salt(self):
        f = self.path.with_suffix(".salt")
        if not f.exists():
            f.write_text(secrets.token_hex(16))
            try:
                f.chmod(0o600)
            except OSError:
                pass
        return f.read_text().strip()

    def db(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA busy_timeout=30000")
            self._local.conn = c
        return c

    def hash_client(self, ip: str) -> str:
        return hashlib.sha256((self.salt + (ip or "")).encode()).hexdigest()[:32]

    # ---- watches ------------------------------------------------------------------------------------
    def create_watch(self, *, plan_key, start_date, nights, group_size, mode, watch_nights, phone, email,
                     sms_on, email_on, client_ip="", search_qs="", state=None, kind="cancel", flex_days=0) -> dict:
        """kind: cancel = watch released nights for openings (cancellations); later = not released yet:
        release reminders, then watch. mode: all = alert when the whole trip can be booked; any = when any
        watched night opens. flex_days: also check starting this many days earlier or later."""
        now = utcnow()
        token = secrets.token_urlsafe(18)
        with self.db() as c:
            c.execute("""INSERT INTO watches (token, plan_key, start_date, nights, group_size, mode, watch_nights, phone,
                         email, sms_on, email_on, consent_at, created_at, updated_at, client_hash, search_qs, last_state,
                         kind, flex_days)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (token, plan_key, start_date, nights, group_size, mode, ",".join(map(str, watch_nights)),
                       phone or None, email or None, int(bool(sms_on)), int(bool(email_on)), now, now, now,
                       self.hash_client(client_ip), search_qs, json.dumps(state or {}),
                       kind if kind in ("cancel", "later") else "cancel", max(0, min(int(flex_days or 0), 3))))
        return self.get(token)

    # ---- anonymous events (MVP test) ------------------------------------------------------------------
    EVENTS = ("plan_started", "plan_done", "permit_viewed", "book_started", "recgov_opened", "booked",
              "alert_review", "alert_set")

    def event(self, session, name, *, state="", kind="", plan_key="", start_date="", group_size=0):
        if name not in self.EVENTS or not session:
            return
        with self.db() as c:
            c.execute("""INSERT INTO events (created_at, session, name, state, kind, plan_key, start_date, group_size)
                         VALUES (?,?,?,?,?,?,?,?)""", (utcnow(), session[:40], name, state[:12], kind[:12],
                                                          plan_key[:120], start_date[:10], int(group_size or 0)))

    def funnel(self, since: str = "") -> dict:
        """Sessions per step, overall and by permit state (book / later / watch)."""
        c = self.db()
        w = "WHERE created_at >= ?" if since else ""
        args = (since,) if since else ()
        rows = c.execute(f"SELECT name, state, kind, COUNT(DISTINCT session) n FROM events {w} GROUP BY name, state, kind",
                         args).fetchall()
        out = dict(steps={}, by_state={}, alerts={})
        for r in rows:
            out["steps"][r["name"]] = out["steps"].get(r["name"], 0) + r["n"]
            if r["state"]:
                out["by_state"].setdefault(r["state"], {})
                out["by_state"][r["state"]][r["name"]] = out["by_state"][r["state"]].get(r["name"], 0) + r["n"]
            if r["name"] == "alert_set" and r["kind"]:
                out["alerts"][r["kind"]] = out["alerts"].get(r["kind"], 0) + r["n"]
        out["sessions"] = c.execute(f"SELECT COUNT(DISTINCT session) FROM events {w}", args).fetchone()[0]
        out["watches"] = {r["kind"]: r["n"] for r in c.execute(
            "SELECT kind, COUNT(*) n FROM watches WHERE status = 'active' GROUP BY kind")}
        return out

    def get(self, token) -> dict | None:
        r = self.db().execute("SELECT * FROM watches WHERE token = ?", (token,)).fetchone()
        return dict(r) if r else None

    def get_id(self, wid) -> dict | None:
        r = self.db().execute("SELECT * FROM watches WHERE id = ?", (wid,)).fetchone()
        return dict(r) if r else None

    def active(self) -> list:
        return [dict(r) for r in self.db().execute("SELECT * FROM watches WHERE status = 'active' ORDER BY id")]

    def update_contacts(self, wid, *, phone, email, sms_on, email_on):
        with self.db() as c:
            c.execute("""UPDATE watches SET phone = ?, email = ?, sms_on = ?, email_on = ?, consent_at = ?, updated_at = ?
                         WHERE id = ?""", (phone or None, email or None, int(bool(sms_on)), int(bool(email_on)),
                                           utcnow(), utcnow(), wid))

    def end(self, wid, status="stopped"):
        with self.db() as c:
            c.execute("UPDATE watches SET status = ?, ended_at = ?, updated_at = ? WHERE id = ? AND status = 'active'",
                      (status, utcnow(), utcnow(), wid))

    def stop_by_phone(self, phone) -> int:
        with self.db() as c:
            cur = c.execute("UPDATE watches SET status = 'stopped', ended_at = ?, updated_at = ? "
                            "WHERE phone = ? AND status = 'active'", (utcnow(), utcnow(), phone))
            return cur.rowcount

    def set_state(self, wid, state: dict, alerted: bool = False):
        with self.db() as c:
            if alerted:
                c.execute("UPDATE watches SET last_state = ?, last_alert_at = ?, alerts_sent = alerts_sent + 1, "
                          "updated_at = ? WHERE id = ?", (json.dumps(state), utcnow(), utcnow(), wid))
            else:
                c.execute("UPDATE watches SET last_state = ?, updated_at = ? WHERE id = ?",
                          (json.dumps(state), utcnow(), wid))

    # ---- alerts history -----------------------------------------------------------------------------
    def add_alert(self, wid, kind, text, channels="", delivered=True, error=None):
        with self.db() as c:
            c.execute("INSERT INTO alerts (watch_id, created_at, kind, text, channels, delivered, error) VALUES (?,?,?,?,?,?,?)",
                      (wid, utcnow(), kind, text, channels, int(bool(delivered)), error))

    def alerts(self, wid, limit=10) -> list:
        return [dict(r) for r in self.db().execute(
            "SELECT * FROM alerts WHERE watch_id = ? AND kind != 'confirm' ORDER BY id DESC LIMIT ?", (wid, limit))]

    # ---- limits -------------------------------------------------------------------------------------
    def recent_by_client(self, ip, hours=1) -> int:
        since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).replace(microsecond=0).isoformat()
        return self.db().execute("SELECT COUNT(*) FROM watches WHERE client_hash = ? AND created_at >= ?",
                                 (self.hash_client(ip), since)).fetchone()[0]

    def active_for_contact(self, phone, email) -> int:
        return self.db().execute(
            "SELECT COUNT(*) FROM watches WHERE status = 'active' AND ((phone IS NOT NULL AND phone = ?) OR "
            "(email IS NOT NULL AND email = ?))", (phone or "", email or "")).fetchone()[0]

    # ---- privacy ------------------------------------------------------------------------------------
    def purge_contacts(self, retention_days: int) -> int:
        """Erase phone numbers and emails of watches that ended more than retention_days ago."""
        cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=retention_days)).replace(microsecond=0).isoformat()
        with self.db() as c:
            cur = c.execute("UPDATE watches SET phone = NULL, email = NULL, sms_on = 0, email_on = 0, client_hash = NULL "
                            "WHERE status != 'active' AND ended_at IS NOT NULL AND ended_at < ? "
                            "AND (phone IS NOT NULL OR email IS NOT NULL)", (cutoff,))
            return cur.rowcount

    # ---- hiker water reports -------------------------------------------------------------------------
    def add_water_report(self, place: str, status: str, seen_on: str, ip: str = "") -> int:
        with self.db() as c:
            cur = c.execute("INSERT INTO water_reports (place, status, seen_on, created_at, client_hash) VALUES (?,?,?,?,?)",
                            (place, status, seen_on, utcnow(), self.hash_client(ip) if ip else None))
            return cur.lastrowid

    def water_reports_by_client(self, ip: str, hours: int = 24) -> int:
        since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).replace(microsecond=0).isoformat()
        with self.db() as c:
            return c.execute("SELECT COUNT(*) FROM water_reports WHERE client_hash = ? AND created_at >= ?",
                             (self.hash_client(ip), since)).fetchone()[0]

    def latest_water(self, since: str) -> dict:
        """place -> dict(status, seen_on, reports) from the newest day with reports on or after `since` (YYYY-MM-DD)."""
        out = {}
        with self.db() as c:
            rows = c.execute("SELECT place, status, seen_on FROM water_reports WHERE seen_on >= ? "
                             "ORDER BY seen_on DESC, id DESC", (since,)).fetchall()
        for place, status, seen in rows:
            r = out.get(place)
            if r is None:
                out[place] = dict(status=status, seen_on=seen, reports=1, votes={status: 1})
            elif r["seen_on"] == seen:
                r["reports"] += 1
                r["votes"][status] = r["votes"].get(status, 0) + 1
                r["status"] = max(r["votes"], key=lambda k: (r["votes"][k], k == "flowing"))
        return out
