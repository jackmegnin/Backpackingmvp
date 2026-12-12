"""Checks every active watch against the latest availability and sends alerts.

A watch is "ready" when the nights it waits for are open for the group:
  * mode "all"  - every night of the trip is open (they book everything at once);
  * mode "part" - the watched night(s) are open (they already booked the other nights).

Alert rules
  * not ready -> ready             send an alert (no more often than alert_min_gap_min per watch)
  * ready -> not ready             no message; a line in Recent alerts ("... was taken. Still watching.")
  * online booking closes          (start date is less than 5 days away) the watch ends with one last message
"""
from __future__ import annotations

import datetime as dt
import json
import logging

from . import engine as E
from . import release as R

log = logging.getLogger("trekk.alerts")
MAX_SEND_TRIES = 5          # an opening alert that reached no one is retried on the next checks, up to this many times


def short_range(a, b):
    return f'{a:%b} {a.day}–{b.day}' if (a.year, a.month) == (b.year, b.month) else f'{a:%b} {a.day} – {b:%b} {b.day}'


def watched_nights(w) -> list:
    """Night numbers (1-based) this watch waits for."""
    if w["mode"] in ("part", "any") and w["watch_nights"]:
        return [int(x) for x in w["watch_nights"].split(",") if x]
    return list(range(1, w["nights"] + 1))


def links(base_url, w):
    from urllib.parse import quote
    qs = w["search_qs"] or ""
    sep = "&" if qs else "?"
    plan = quote(w["plan_key"], safe="")
    book = f'{base_url}/trip{qs}{sep}p={plan}&t={w["start_date"]}&alert={w["token"]}#next'
    water = f'{base_url}/water{qs}{sep}p={plan}&t={w["start_date"]}'
    return dict(manage=f'{base_url}/watch/{w["token"]}', book=book, water=water)


def describe_night(net, trip, k):
    x = trip.nights[k - 1]
    d = trip.start + dt.timedelta(days=k - 1)
    return f'{net.places[x.place]["name"]} for {d:%a %b} {d.day}'


def _shift_words(delta):
    if delta == 0:
        return ""
    n = abs(delta)
    return f" ({'a day' if n == 1 else f'{n} days'} {'later' if delta > 0 else 'earlier'})"


def confirm(notifier, net, w, trip, base_url):
    """First message after someone sets an alert (also proves the number / address works)."""
    name = E.route_name(trip.plan)
    when = short_range(trip.start, trip.end)
    L = links(base_url, w)
    flex = int(w.get("flex_days") or 0)
    also = f" We also check starting {'a day' if flex == 1 else f'up to {flex} days'} earlier or later." if flex else ""
    if (w.get("kind") or "cancel") == "later":
        sc = R.schedule(trip.start)
        today = dt.date.today()
        first = (f"before the early access lottery opens (about {R.md(sc.lottery_opens)}) and " if today < sc.lottery_opens else "")
        what = (f"We'll remind you {first}the day before it opens to everyone ({R.md(sc.public)}). Then we watch your "
                f"nights and tell you when the whole trip can be booked.{also}")
    else:
        full = [i + 1 for i, x in enumerate(trip.nights) if x.status != E.OPEN]
        waiting = ", ".join(describe_night(net, trip, k) for k in full) or "your nights"
        if w["mode"] == "part":
            what = f"We'll tell you when {waiting} opens, so you can swap it into the permit you book now.{also}"
        elif w["mode"] == "any":
            what = f"We'll tell you when {waiting} opens{' (any of them)' if len(full) > 1 else ''}.{also}"
        else:
            what = f"We'll tell you when {waiting} opens and the whole trip can be booked.{also}"
    note = "An alert isn't a reservation: other people get alerts too, so book fast."
    sms = f"TREKK: Watching {name}, {when}. {what} Manage: {L['manage']} Reply STOP to stop."
    email = (f"You're watching {name}, {when} ({len(trip.nights)} nights, {w['group_size']} people).\n\n{what}\n\n"
             f"{note}\n\nManage or stop this alert: {L['manage']}\n\n"
             f"We only use your contact details for this trip's alerts and delete them after the alert ends.")
    ok, errs = notifier.send(w, f"Watching {name}, {when}", sms, email)
    return ok, errs


def _book_link(base_url, w, start):
    from urllib.parse import quote
    qs = w["search_qs"] or ""
    sep = "&" if qs else "?"
    return f'{base_url}/trip{qs}{sep}p={quote(w["plan_key"], safe="")}&t={start.isoformat()}&alert={w["token"]}#next'


def check_all(svc, store, notifier, settings, today: dt.date) -> dict:
    """Runs after every availability update. Returns counts for the log.
    For each active watch: release reminders (trips not released yet), then is the trip (or, with ± days,
    a nearby start date) bookable now? Alerts go out when that changes from no to yes."""
    net = svc.net
    stats = dict(checked=0, alerted=0, taken=0, ended=0, errors=0, reminded=0)
    cutoff = today + dt.timedelta(days=E.ONLINE_CUTOFF_DAYS)
    for w in store.active():
        stats["checked"] += 1
        try:
            start = dt.date.fromisoformat(w["start_date"])
            info, trip = svc.trip(w["plan_key"], start, w["group_size"])
            L = links(settings.base_url, w)
            if trip is None:
                store.end(w["id"], "expired")
                stats["ended"] += 1
                continue
            name, when = E.route_name(trip.plan), short_range(trip.start, trip.end)
            flex = int(w.get("flex_days") or 0)
            starts = [start] + [start + dt.timedelta(days=d) for k in range(1, flex + 1) for d in (k, -k)]
            starts = [x for x in starts if x >= cutoff]
            if not starts:
                text = (f"Online booking has closed for {when}. Trips starting in the next 4 days are walk-up only "
                        f"at the Backcountry Information Center. This alert is now off.")
                after = f"Going anyway? After your trip, one tap tells other hikers how the water was: {L['water']}"
                ok, errs = notifier.send(w, f"Alert ended: {name}, {when}", f"TREKK: {name}, {when}. {text}",
                                         f"{name}, {when}\n\n{text}\n\n{after}\n\nSearch again: {settings.base_url}/")
                store.add_alert(w["id"], "ended", text, ",".join(ok), not errs, "; ".join(errs) or None)
                store.end(w["id"], "expired")
                stats["ended"] += 1
                continue
            prev = json.loads(w["last_state"] or "{}")
            sent = list(prev.get("sent", []))
            # 1. release reminders for a trip that isn't released yet
            if (w.get("kind") or "cancel") == "later":
                due = R.due_reminders(trip, today, sent)
                if due:
                    k, d, msg = due[-1]                            # only the latest one if several are due
                    sms = f"TREKK: {name}, {when}. {msg} Manage: {L['manage']}"
                    email = f"{name}, {when}\n\n{msg}\n\nYour trip: {L['book']}\n\nManage or stop: {L['manage']}"
                    ok, errs = notifier.send(w, f"Permit reminder: {name}, {when}", sms, email)
                    store.add_alert(w["id"], "reminder", msg, ",".join(ok), not errs, "; ".join(errs) or None)
                    sent += [x[0] for x in due]
                    stats["reminded"] += 1
            # 2. is it bookable now (this date first, then the nearby ones)?
            want = watched_nights(w)
            found, statuses = None, [x.status for x in trip.nights]
            for s_ in starts:
                t = trip if s_ == start else svc.trip(w["plan_key"], s_, w["group_size"])[1]
                if t is None:
                    continue
                opened = [k for k in want if k <= len(t.nights) and t.nights[k - 1].status == E.OPEN]
                ok_ = bool(opened) if w["mode"] == "any" else (len(opened) == len([k for k in want if k <= len(t.nights)]))
                if ok_:
                    found = (s_, t, opened)
                    break
            ready = found is not None
            state = dict(ready=ready, statuses=statuses, spots=[x.spots for x in trip.nights], sent=sent,
                         start=found[0].isoformat() if found else None,
                         checked=dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat())
            was_ready = bool(prev.get("ready"))
            if ready and not was_ready:
                last = w["last_alert_at"]
                gap_ok = (not last or dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(last)
                          >= dt.timedelta(minutes=settings.alert_min_gap_min))
                if not gap_ok:
                    store.set_state(w["id"], dict(prev, sent=sent))     # keep reminders; retry the alert next check
                    continue
                s_, t, opened = found
                when2 = short_range(t.start, t.end) + _shift_words((s_ - start).days)
                newly = [k for k in opened if not (s_ == start and prev.get("statuses") and k <= len(prev["statuses"])
                                                  and prev["statuses"][k - 1] == E.OPEN)] or opened
                what = " and ".join(describe_night(net, t, k) for k in newly)
                all_open = all(x.status == E.OPEN for x in t.nights)
                tail = ("Swap it into your permit on Recreation.gov (My Reservations, Modify) before you print it."
                        if w["mode"] == "part" else
                        f"All {len(t.nights)} nights are open now." if all_open and len(t.nights) > 1 else
                        "Your night is open now." if all_open else "Other nights still need a spot before you can book the whole trip.")
                book = _book_link(settings.base_url, w, s_)
                hist = f"{what} opened for {when2}. {tail}"
                sms = f"TREKK: {name}, {when2}: {what} just opened. {tail} Book: {book}"
                email = (f"Good news: {what} just opened.\n\n{name}, {when2} · {w['group_size']} people\n{tail}\n\n"
                         f"Book it now (we'll show you exactly what to tap on Recreation.gov):\n{book}\n\n"
                         f"An alert isn't a reservation: other people get alerts too, so spots can go fast.\n"
                         f"Manage or stop this alert: {L['manage']}")
                ok, errs = notifier.send(w, f"Open now: {name}, {when2}", sms, email)
                store.add_alert(w["id"], "opened", hist, ",".join(ok), not errs, "; ".join(errs) or None)
                if errs:
                    stats["errors"] += 1
                    log.error("alert %s delivery problems: %s", w["id"], errs)
                fails = int(prev.get("fails", 0)) + (0 if ok else 1)
                if not ok and fails < MAX_SEND_TRIES:              # nothing got through: try again next check
                    store.set_state(w["id"], dict(prev, sent=sent, fails=fails))
                    continue
                store.set_state(w["id"], state, alerted=bool(ok))
                if not ok:
                    notifier.admin("an alert couldn't be delivered",
                                   f"Watch {w['id']} ({name}, {when2}) opened, but {MAX_SEND_TRIES} tries failed: {'; '.join(errs)}")
                if ok:
                    stats["alerted"] += 1
                continue
            if was_ready and not ready:
                store.add_alert(w["id"], "taken", "The opening was taken before you booked it. Still watching.")
                stats["taken"] += 1
            store.set_state(w["id"], state)
        except Exception:                                       # one bad watch must not stop the others
            stats["errors"] += 1
            log.exception("watch %s check failed", w.get("id"))
    stats["purged"] = store.purge_contacts(settings.contact_retention_days)
    return stats
