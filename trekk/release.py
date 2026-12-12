"""When Grand Canyon backcountry permits can be booked, and what that means for one trip.

Source (NPS, Grand Canyon backcountry permit pages, and Recreation.gov permit 4675337):
- Early access lottery for a start month M opens mid-month (about the 16th) five months before M and closes
  at 5 pm MST on the 1st, four months before M. Winners book with limited competition during that month.
- On the 1st, three months before M, everyone can check availability and reserve the remaining space.
- Recreation.gov takes new reservations until 5 days before the start date; after that it's walk-up only
  at the Backcountry Information Center.
- Cancelled space is released at a random time within 24 hours of the cancellation.
The lottery's exact opening day can move a day or so (NPS publishes the table each year), so we say "about".

A permit covers the whole itinerary and is booked under its START date, so every night of a trip follows
the start date's release.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from . import engine as E

NPS_PERMIT_URL = "https://www.nps.gov/grca/planyourvisit/backcountry-permit.htm"
LOTTERY_DAY = 16                     # "mid-month (about the 16th)"


def _month(d: dt.date, back: int) -> dt.date:
    """First day of the month `back` months before d's month."""
    y, m = d.year, d.month - back
    while m <= 0:
        m += 12
        y -= 1
    return dt.date(y, m, 1)


@dataclass(frozen=True)
class Schedule:
    start: dt.date
    lottery_opens: dt.date           # about
    lottery_closes: dt.date
    public: dt.date                  # everyone can book remaining space
    online_until: dt.date            # last day to book online

    def phase(self, today: dt.date) -> str:
        """before_lottery | lottery | early_access | public | walkup | past"""
        if today > self.start:
            return "past"
        if today > self.online_until:
            return "walkup"
        if today >= self.public:
            return "public"
        if today >= self.lottery_closes:
            return "early_access"
        if today >= self.lottery_opens:
            return "lottery"
        return "before_lottery"


def schedule(start: dt.date) -> Schedule:
    return Schedule(start=start,
                    lottery_opens=_month(start, 5).replace(day=LOTTERY_DAY),
                    lottery_closes=_month(start, 4),
                    public=_month(start, 3),
                    online_until=start - dt.timedelta(days=E.ONLINE_CUTOFF_DAYS))


def md(d: dt.date) -> str:
    return f"{d:%b} {d.day}"


# ---- one trip -------------------------------------------------------------------------------------------
STATES = ("book", "later", "watch", "unknown", "walkup", "closed")


def permit_state(trip, today: dt.date) -> str:
    """What the hiker can do about this trip right now.
    book    every night is open: book it now
    later   not released yet (the start date's public release is still ahead): plan now, get release reminders
    watch   released, every night not open is full: watch for cancellations
    unknown released by the calendar, but TREKK hasn't seen those nights yet: check Recreation.gov / watch
    walkup  starts within 5 days: walk-up only
    closed  a night is closed or can't be booked online at all"""
    sc = schedule(trip.start)
    ph = sc.phase(today)
    if ph in ("walkup", "past"):
        return "walkup"
    st = [n.status for n in trip.nights]
    if ph != "public":
        if all(s == E.OPEN for s in st):          # early-access space already visible
            return "book"
        return "later"
    if all(s == E.OPEN for s in st):
        return "book"
    if any(s == E.UNRELEASED for s in st) and all(s in (E.OPEN, E.UNRELEASED, E.WATCH_FULL) for s in st):
        return "unknown"
    if all(s in (E.OPEN, E.WATCH_FULL) for s in st):
        return "watch"
    return "closed"


def night_label(night, trip, today: dt.date) -> tuple[str, str]:
    """(label, tone) for one night. tone: open | low | later | full | off"""
    sc = schedule(trip.start)
    ph = sc.phase(today)
    s = night.status
    if s == E.OPEN:
        return (f"Open now · {night.spots} site{'s' * (night.spots != 1)}" if night.spots < 3 else "Open now", "open")
    if s == E.WATCH_FULL:
        return ("Full · cancellations possible", "full")
    if s == E.UNRELEASED:
        if ph in ("before_lottery", "lottery", "early_access"):
            return (f"Opens {md(sc.public)}", "later")
        return ("Not checked yet", "later")
    if s == E.WALKUP:
        return ("Walk-up only", "off")
    return ("Closed", "off")


def timeline(trip, today: dt.date) -> list[dict]:
    """The steps between now and the trip, each with done / now / next."""
    sc = schedule(trip.start)
    steps = [
        dict(key="lottery", date=sc.lottery_opens, title="Early access lottery opens",
             sub=f"About {md(sc.lottery_opens)} – {md(sc.lottery_closes)} · $10 to apply · winners book first", about=True),
        dict(key="public", date=sc.public, title="Open to everyone",
             sub=f"From {md(sc.public)}: book whatever's left on Recreation.gov"),
        dict(key="online", date=sc.online_until, title="Last day to book online",
             sub=f"{md(sc.online_until)}. After that, walk-up only at the Backcountry Information Center"),
    ]
    nxt = None
    for s in steps:
        s["done"] = today >= s["date"] if s["key"] != "online" else today > s["date"]
        if not s["done"] and nxt is None:
            nxt = s["key"]
    for s in steps:
        s["now"] = s["key"] == nxt
    return steps


def reminders(trip) -> list[tuple[str, dt.date, str]]:
    """Release reminders for a trip that isn't released yet: (key, send on, message)."""
    sc = schedule(trip.start)
    return [
        ("lottery", sc.lottery_opens - dt.timedelta(days=1),
         f"The early access lottery for {sc.start:%B} start dates opens about {md(sc.lottery_opens)} and closes "
         f"{md(sc.lottery_closes)} (5 pm MST). $10 to apply; winners book first."),
        ("public", sc.public - dt.timedelta(days=1),
         f"Tomorrow ({md(sc.public)}) everyone can book what's left for {sc.start:%B} start dates. "
         f"Spots go fast, so be ready when it opens."),
        ("released", sc.public,
         f"{sc.start:%B} start dates are open to everyone on Recreation.gov now. We're watching your nights."),
    ]


def lottery_text(start: dt.date, today: dt.date) -> str:
    """How the lottery stands for this start date, in a few words."""
    sc = schedule(start)
    ph = sc.phase(today)
    if ph == "before_lottery":
        return f"early access lottery about {md(sc.lottery_opens)} – {md(sc.lottery_closes)}"
    if ph == "lottery":
        return f"early access lottery open now until {md(sc.lottery_closes)}"
    if ph == "early_access":
        return f"the lottery closed {md(sc.lottery_closes)}; winners book first"
    return ""


def due_reminders(trip, today: dt.date, sent) -> list:
    """Reminders that are due and still make sense (never one for a step that has already happened)."""
    sc = schedule(trip.start)
    ok = {"lottery": today < sc.lottery_opens + dt.timedelta(days=1),
          "public": today < sc.public,
          "released": today <= sc.public + dt.timedelta(days=2)}
    return [(k, d, m) for k, d, m in reminders(trip) if d <= today and k not in sent and ok[k]]
