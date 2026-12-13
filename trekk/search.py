"""The search service: turns a search (where / when / how long / who / filters) into the data each screen shows.

It runs the same rules as trekk.engine (the verified route finder) but is built for a web server:

  * campsite plans are enumerated once per trip-length range and cached;
  * the nightly status of every campsite for a group size is read once per availability update
    (using engine.NightLookup itself, so the rules are identical);
  * sliding plans across dates is vectorised with numpy instead of one Python loop per start date.

tests/test_equivalence.py checks the results are identical to engine.run() for a range of searches.
"""
from __future__ import annotations

import datetime as dt
import threading
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field, replace
from urllib.parse import urlencode

import numpy as np

from . import engine as E
from . import knowledge as K

MAX_NIGHTS = 6                      # longest trip the stepper and the exact-days calendar allow
ANY_LENGTH = (1, E.DEFAULT_MAX_NIGHTS)
DIFFS = [t[0] for t in E.DIFFICULTY_TIERS]


# =====================================================================================================
# The search (what the user picked). Everything lives in the URL, so every screen is linkable.
# =====================================================================================================
def _date(v):
    try:
        return dt.date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def _int(v, lo, hi, default=None):
    try:
        return min(max(int(v), lo), hi)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Query:
    where: str = ""                 # "" = anywhere, "gc" = Grand Canyon South Rim
    when: str = ""                  # "" any time | months | range | exact
    months: tuple = ()              # ("2026-11", "2026-12")
    date_from: dt.date | None = None
    date_until: dt.date | None = None
    date_in: dt.date | None = None
    date_out: dt.date | None = None
    length: str = ""                # "" any length | exact | flex
    nights: int = 3
    nmin: int = 2
    nmax: int = 4
    group: int | None = None        # None = not set yet (searches use 2)
    difficulty: tuple = ()          # any of Easy, Moderate, Hard (several at once)
    shape: str = ""                 # loop | oab (out and back) | p2p
    avail: str = "open"             # open (only available) | all (every trip, sorted by open nights) | watchonly
    sort: str = "best"              # best (= Most popular) | earliest | spots | shortest | easiest
    start: str = ""                 # trailhead the trip must start at (TH-HER)
    finish: str = ""                # trailhead the trip must finish at
    stay: tuple = ()                # campsites the trip must stay at: "BL7" (any night) or "BL7:2" (night 2)
    exp: str = ""                   # '' | new (first canyon trip) | gc (backpacked here before) | expert (off-trail too)

    # ---- URL <-> Query ------------------------------------------------------------------------------
    @classmethod
    def from_params(cls, p) -> "Query":
        g = lambda k: str(p.get(k) or "").strip()
        when = g("wm") if g("wm") in ("months", "range", "exact") else ""
        months = tuple(sorted({m for m in g("m").split(",") if len(m) == 7 and _date(m + "-01")}))
        length = g("lm") if g("lm") in ("exact", "flex") else ""
        nmin = _int(g("nmin"), 1, MAX_NIGHTS, 2)
        nmax = _int(g("nmax"), 1, MAX_NIGHTS, 4)
        if nmax < nmin:
            nmax = nmin
        diff = tuple(t for t in DIFFS if t.lower() in {x.strip().lower() for x in g("d").split(",")})
        th = lambda v: v if v.startswith("TH-") and len(v) <= 12 and v.replace("-", "").isalnum() else ""
        stay = []
        for x in g("sy").split(","):
            code, _, night = x.strip().partition(":")
            if code and code.isalnum() and len(code) <= 4 and code.upper() == code:
                n = int(night) if night.isdigit() and 1 <= int(night) <= MAX_NIGHTS else None
                spec = f"{code}:{n}" if n else code
                if spec not in stay and len(stay) < MAX_NIGHTS:
                    stay.append(spec)
        av = g("av")
        av = "all" if av in ("all", "watch") else "watchonly" if av == "watchonly" else "open"
        st, fi = th(g("st")), th(g("fi"))
        return cls(
            where="gc",                                  # test version: Grand Canyon is the only park

            when=when, months=months,
            date_from=_date(g("f")), date_until=_date(g("u")), date_in=_date(g("i")), date_out=_date(g("o")),
            length=length, nights=_int(g("n"), 1, MAX_NIGHTS, 3), nmin=nmin, nmax=nmax,
            group=_int(g("g"), 1, 99, None),
            difficulty=diff,
            shape=g("sh") if g("sh") in ("loop", "oab", "p2p") else "",
            avail=av,
            sort=g("s") if g("s") in ("earliest", "spots", "shortest", "easiest") else "best",
            start=st, finish=fi, stay=tuple(stay),
            exp=g("x") if g("x") in ("new", "gc", "expert") else "",
        )

    def params(self) -> dict:
        p = {}
        if self.where:
            p["w"] = self.where
        if self.when:
            p["wm"] = self.when
        if self.when == "months" and self.months:
            p["m"] = ",".join(self.months)
        if self.when == "range":
            if self.date_from:
                p["f"] = self.date_from.isoformat()
            if self.date_until:
                p["u"] = self.date_until.isoformat()
        if self.when == "exact":
            if self.date_in:
                p["i"] = self.date_in.isoformat()
            if self.date_out:
                p["o"] = self.date_out.isoformat()
        if self.length:
            p["lm"] = self.length
        if self.length == "exact":
            p["n"] = self.nights
        if self.length == "flex":
            p["nmin"], p["nmax"] = self.nmin, self.nmax
        if self.group is not None:
            p["g"] = self.group
        if self.difficulty:
            p["d"] = ",".join(self.difficulty)
        if self.shape:
            p["sh"] = self.shape
        if self.avail != "open":
            p["av"] = self.avail
        if self.sort != "best":
            p["s"] = self.sort
        if self.start:
            p["st"] = self.start
        if self.finish:
            p["fi"] = self.finish
        if self.stay:
            p["sy"] = ",".join(self.stay)
        if self.exp:
            p["x"] = self.exp
        return p

    def qs(self, **changes) -> str:
        q = replace(self, **changes) if changes else self
        s = urlencode(q.params(), safe=",:")
        return ("?" + s) if s else ""

    # ---- what the search means -------------------------------------------------------------------
    @property
    def group_size(self) -> int:
        return self.group if self.group is not None else 2

    def nights_range(self):
        if self.when == "exact" and self.date_in and self.date_out:
            n = (self.date_out - self.date_in).days
            return n, n
        if self.length == "exact":
            return self.nights, self.nights
        if self.length == "flex":
            return self.nmin, self.nmax
        return ANY_LENGTH

    def window(self, today: dt.date):
        """(first allowed start, last allowed hike-out day, exact start or None) - same rules as engine.search_window."""
        earliest = today + dt.timedelta(days=E.ONLINE_CUTOFF_DAYS)
        if self.when == "exact" and self.date_in and self.date_out:
            return max(self.date_in, earliest), self.date_out, self.date_in
        if self.when == "months" and self.months:
            ms = [dt.date.fromisoformat(m + "-01") for m in self.months]
            nxt = (ms[-1].replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            return max(ms[0], earliest), nxt - dt.timedelta(days=1), None
        if self.when == "range" and self.date_from and self.date_until:
            return max(self.date_from, earliest), self.date_until, None
        return earliest, today + dt.timedelta(days=183), None

    @property
    def filter_count(self):
        return sum(1 for x in (self.difficulty, self.shape, self.avail != "open") if x)

    @property
    def chips(self) -> bool:
        return bool(self.start or self.finish or self.stay)

    def stays(self):
        """[(camp, night or None)]"""
        out = []
        for x in self.stay:
            c, _, n = x.partition(":")
            out.append((c, int(n) if n else None))
        return out


# =====================================================================================================
# Cached building blocks
# =====================================================================================================
@dataclass
class PlanInfo:
    plan: E.Plan
    order: int                       # position in the engine's enumeration (used for tie-breaks)
    stats: dict
    tier: str
    shape: str                       # loop | oab | p2p
    effort: float                    # hardest day's effort
    repeats: bool                    # a camp used twice (layover) -> season stay limits apply
    _walk: tuple = None              # (node ids, steps) the plan walks, for closures (filled on first use)

    @property
    def walk(self):
        if self._walk is None:
            from .conditions import plan_steps
            self._walk = plan_steps(self.plan)
        return self._walk


class Planner:
    """Every campsite plan for a trip-length range, enumerated once with the engine's own rules."""

    def __init__(self, net, trailheads, camps, allow_layovers=False):
        self.net = net
        self.trailheads = list(trailheads) or list(net.trailheads)     # empty = every trailhead
        self.camps = set(camps) or set(net.places)                   # empty = every campsite / use area
        self.allow_layovers = allow_layovers
        good, self.problems = E.verify_links(net)
        self.good_links = good
        self.graph = E.build_day_graph(net, good)
        self._cache, self._by_key, self._lock = {}, {}, threading.Lock()

    def plans(self, nmin, nmax) -> list:
        k = (nmin, nmax)
        with self._lock:
            if k not in self._cache:
                ps = E.enumerate_plans(self.net, self.graph, self.trailheads, set(self.trailheads), nmin, nmax,
                                       allow_layovers=self.allow_layovers, allowed=self.camps)
                infos = []
                for i, p in enumerate(ps):
                    h = p.hardest
                    st = E.plan_stats(p)
                    sd = st["shape"] = st["shape_detail"]
                    infos.append(PlanInfo(p, i, st, E.tier(h.effort),
                                          {"Loop": "loop", "Out and back": "oab"}.get(sd, "p2p"), h.effort,
                                          len(set(p.camps)) != len(p.camps)))
                self._cache[k] = infos
            return self._cache[k]

    def get(self, key: str):
        """A plan by its key 'TH-HER>BM7-BL7-CIG>TH-BA' (None if it is not a valid plan)."""
        try:
            start, camps, end = key.split(">")
            n = len(camps.split("-"))
        except ValueError:
            return None
        if not 1 <= n <= MAX_NIGHTS:
            return None
        if key not in self._by_key:
            for info in self.plans(n, n):
                self._by_key.setdefault(info.plan.key, info)
        return self._by_key.get(key)


class NightMatrix:
    """Status of every campsite on every date for one group size, as arrays.
    Built from engine.NightLookup so the open / full / walk-up rules are exactly the engine's."""

    def __init__(self, net, avail: E.Availability, group: int, places):
        self.lookup = E.NightLookup(net, avail, group)
        self.d0 = avail.dates[0] if avail.dates else dt.date.today()
        self.T = ((avail.dates[-1] - self.d0).days + 1) if avail.dates else 0
        self.index = {p: i for i, p in enumerate(sorted(places))}
        P = len(self.index)
        self.open = np.zeros((P, self.T), bool)
        self.full = np.zeros((P, self.T), bool)
        self.walk = np.zeros((P, self.T), bool)
        self.later = np.zeros((P, self.T), bool)          # not released yet (no calendar for that night)
        self.spots = np.zeros((P, self.T), np.int32)
        for p, i in self.index.items():
            for t in range(self.T):
                n = self.lookup.night(p, self.d0 + dt.timedelta(days=t))
                self.open[i, t] = n.status == E.OPEN
                self.full[i, t] = n.status == E.WATCH_FULL
                self.walk[i, t] = n.status == E.WALKUP
                self.later[i, t] = n.status == E.UNRELEASED
                self.spots[i, t] = n.spots
        booked = self.full.sum(1)
        released = booked + self.open.sum(1)
        # popularity: share of released nights that are booked up (for "Best match")
        self.demand = {p: (float(booked[i]) / released[i] if released[i] else 0.0) for p, i in self.index.items()}


@dataclass
class Agg:
    """One plan's dated trips for a search."""
    info: PlanInfo
    n_open: int
    n_watch: int
    best_open: tuple | None          # (start date, fewest spots)
    best_watch: tuple | None
    n_all: int = 0                   # trips where every night is open, full or walk-up ("Show all trips")
    best_all: tuple | None = None    # (start date, fewest spots on an open night, open nights)


# =====================================================================================================
# The service
# =====================================================================================================
class SearchService:
    def __init__(self, net, avail_store, trailheads, camps, allow_layovers=False, today_fn=None, conditions=None):
        self.net = net
        self.avail_store = avail_store
        self.planner = Planner(net, trailheads, camps, allow_layovers)
        self.today_fn = today_fn or dt.date.today
        self._mats, self._core = OrderedDict(), OrderedDict()
        self._lock = threading.Lock()
        self.conditions_store = conditions
        self.conditions = (lambda: conditions.current) if conditions is not None else None
        self._blocked_key, self._blocked_val = None, None
        self._scores = {}

    # ---- availability -------------------------------------------------------------------------------
    @property
    def avail(self) -> E.Availability:
        return self.avail_store.current()

    def _version(self):
        av = self.avail                               # reloads the data if a new scrape landed on disk
        return av, getattr(self.avail_store, "version", id(av))

    def matrix(self, group) -> NightMatrix:
        av, ver = self._version()
        k = (ver, group)
        with self._lock:
            m = self._mats.get(k)
        if m is None:
            m = NightMatrix(self.net, av, group, self.planner.camps)
            with self._lock:
                self._mats[k] = m
                while len(self._mats) > 12:
                    self._mats.popitem(last=False)
        return m

    def lookup(self, group) -> E.NightLookup:
        return self.matrix(group).lookup

    # ---- core: every plan's trips for a search (no difficulty / shape / availability filter) ---------
    def core(self, q: Query) -> list:
        today = self.today_fn()
        nmin, nmax = q.nights_range()
        first, last, exact = q.window(today)
        _, ver = self._version()
        k = (ver, q.group_size, nmin, nmax, first, last, exact)
        with self._lock:
            hit = self._core.get(k)
            if hit is not None:
                self._core.move_to_end(k)
                return hit
        out = self._compute(q.group_size, nmin, nmax, first, last, exact) if 1 <= nmin <= nmax <= MAX_NIGHTS else []
        with self._lock:
            self._core[k] = out
            while len(self._core) > 64:
                self._core.popitem(last=False)
        return out

    def _compute(self, group, nmin, nmax, first, last, exact):
        infos = self.planner.plans(nmin, nmax)
        mat = self.matrix(group)
        by_n = defaultdict(list)
        for info in infos:
            by_n[len(info.plan.camps)].append(info)
        aggs = {}
        for n, group_infos in by_n.items():
            slow = [x for x in group_infos if x.repeats]
            fast = [x for x in group_infos if not x.repeats]
            for info, a in zip(fast, self._match(fast, n, mat, first, last, exact)):
                aggs[info.order] = a
            for info in slow:                                      # layover plans: engine path (season limits)
                aggs[info.order] = self._match_slow(info, mat, first, last, exact)
        return [aggs[i.order] for i in infos if aggs[i.order].n_open or aggs[i.order].n_watch or aggs[i.order].n_all]

    @staticmethod
    def _starts(n, mat, first, last, exact):
        lo, hi = (first - mat.d0).days, (last - mat.d0).days - n      # start index range (hike-out <= last)
        if exact is not None:
            e = (exact - mat.d0).days
            lo, hi = (e, e) if lo <= e <= hi else (1, 0)
        lo, hi = max(lo, 0), min(hi, mat.T - n)                        # nights outside the data = not released
        return lo, hi

    def _match(self, infos, n, mat, first, last, exact):
        if not infos:
            return []
        lo, hi = self._starts(n, mat, first, last, exact)
        L = hi - lo + 1
        if L <= 0:
            return [Agg(i, 0, 0, None, None) for i in infos]
        C = np.array([[mat.index[c] for c in i.plan.camps] for i in infos], dtype=np.int64)
        P = len(infos)
        all_open = np.ones((P, L), bool)
        not_open = np.zeros((P, L), np.int16)
        n_full = np.zeros((P, L), np.int16)
        BIG = np.int32(1 << 30)
        fewest = np.full((P, L), BIG, np.int32)
        for i in range(n):
            o = mat.open[C[:, i], lo + i: lo + i + L]
            f = mat.full[C[:, i], lo + i: lo + i + L]
            s = mat.spots[C[:, i], lo + i: lo + i + L]
            all_open &= o
            not_open += ~o
            n_full += f
            fewest = np.minimum(fewest, np.where(o, s, BIG))
        fewest = np.where(fewest == BIG, 0, fewest)
        watch = (not_open == 1) & (n_full == 1)                        # exactly one night full, the rest open
        n_open, n_watch = all_open.sum(1), watch.sum(1)
        ko = np.where(all_open, fewest, -1)
        kw = np.where(watch, fewest, -1)
        jo, jw = ko.argmax(1), kw.argmax(1)                            # first max = earliest start
        # "Show all trips": every night open, full or walk-up; best = most open nights, then most spots
        any_ok = np.ones((P, L), bool)
        for i in range(n):
            any_ok &= (mat.open[C[:, i], lo + i: lo + i + L] | mat.full[C[:, i], lo + i: lo + i + L]
                       | mat.walk[C[:, i], lo + i: lo + i + L])
        opened = n - not_open.astype(np.int32)
        ka = np.where(any_ok, opened * 100000 + np.minimum(fewest, 99999), -1)
        ja, n_all = ka.argmax(1), any_ok.sum(1)
        out = []
        for r, info in enumerate(infos):
            bo = (mat.d0 + dt.timedelta(days=lo + int(jo[r])), int(ko[r, jo[r]])) if n_open[r] else None
            bw = (mat.d0 + dt.timedelta(days=lo + int(jw[r])), int(kw[r, jw[r]])) if n_watch[r] else None
            ba = ((mat.d0 + dt.timedelta(days=lo + int(ja[r])), int(ka[r, ja[r]] % 100000), int(ka[r, ja[r]] // 100000))
                  if n_all[r] else None)
            out.append(Agg(info, int(n_open[r]), int(n_watch[r]), bo, bw, int(n_all[r]), ba))
        return out

    def _match_slow(self, info, mat, first, last, exact):
        trips = E.match_dates([info.plan], mat.lookup, first, last, exact, True)
        op = [t for t in trips if t.status == "open"]
        wa = [t for t in trips if t.status == "watch"]
        bo = E.best_trip(op) if op else None
        bw = E.best_trip(wa) if wa else None
        ba = bo or bw
        return Agg(info, len(op), len(wa), (bo.start, bo.fewest_spots) if bo else None,
                   (bw.start, bw.fewest_spots) if bw else None, len(op) + len(wa),
                   (ba.start, ba.fewest_spots, sum(1 for x in ba.nights if x.status == E.OPEN)) if ba else None)

    # ---- views ----------------------------------------------------------------------------------------
    @staticmethod
    def count(a: Agg, avail: str) -> int:
        return {"open": a.n_open, "watch": a.n_open + a.n_watch, "watchonly": a.n_watch, "all": a.n_all}[avail]

    @staticmethod
    def best(a: Agg, avail: str):
        """(status, start, fewest) of a plan's best trip under an availability mode, or None.
        In "all" mode the best trip has the most open nights (status "open" when every night is open)."""
        if avail == "all":
            if not a.best_all:
                return None
            start, few, opened = a.best_all
            return ("open" if opened == len(a.info.plan.camps) else "watch", start, few)
        if avail != "watchonly" and a.best_open:
            return ("open",) + a.best_open
        if avail != "open" and a.best_watch:
            return ("watch",) + a.best_watch
        return None

    @staticmethod
    def open_nights(a: Agg, avail: str) -> int:
        if avail == "all" and a.best_all:
            return a.best_all[2]
        return len(a.info.plan.camps) if (a.best_open and avail != "watchonly") else len(a.info.plan.camps) - 1

    # ---- conditions (closures) ----------------------------------------------------------------------
    def _blocked(self):
        cond = self.conditions() if self.conditions else None
        if cond is None:
            return None
        v = getattr(self.conditions_store, "version", id(cond)) if self.conditions_store else id(cond)
        today = self.today_fn()
        k = (v, today)
        if self._blocked_key != k:
            nodes, steps, why = cond.blocked(today)
            self._blocked_val, self._blocked_key = (nodes, steps, why, cond), k
        return self._blocked_val

    def closed(self, info: PlanInfo):
        """Statements that close part of this plan today ([] = open)."""
        b = self._blocked()
        if not b or not (b[0] or b[1]):
            return []
        nodes, steps, why, _ = b
        pn, ps = info.walk
        hits = []
        for k in (pn & nodes) | (ps & steps):
            for st in why[k]:
                if st not in hits:
                    hits.append(st)
        return hits

    def _demand(self, group):
        return self.matrix(group).demand

    # ---- filters ------------------------------------------------------------------------------------------
    def _chips_ok(self, info: PlanInfo, q: Query) -> bool:
        p = info.plan
        if q.start and p.start != q.start:
            return False
        if q.finish and p.end != q.finish:
            return False
        for c, n in q.stays():
            if n is None:
                if c not in p.camps:
                    return False
            elif n > len(p.camps) or p.camps[n - 1] != c:
                return False
        return True

    def visible(self, q: Query, aggs=None, difficulty=None, shape=None, avail=None, chips=True, closures=True) -> list:
        aggs = self.core(q) if aggs is None else aggs
        d = q.difficulty if difficulty is None else difficulty
        if isinstance(d, str):
            d = (d,) if d else ()
        s = q.shape if shape is None else shape
        av = q.avail if avail is None else avail
        out = []
        for a in aggs:
            i = a.info
            if d and i.tier not in d:
                continue
            if s and i.shape != s:
                continue
            if not self.count(a, av):
                continue
            if chips and q.chips and not self._chips_ok(i, q):
                continue
            if q.exp and q.exp != "new" and not K.experience_ok(self.net, i.plan, q.exp):
                continue
            if closures and self.closed(i):
                continue
            out.append(a)
        return out

    def hidden(self, q: Query):
        """(trips hidden by closures for this search, [statements]) - for the Results note."""
        n, sts = 0, []
        for a in self.visible(q, closures=False):
            hits = self.closed(a.info)
            if hits:
                n += self.count(a, q.avail)
                for h in hits:
                    if h not in sts:
                        sts.append(h)
        return n, sts

    # ---- ranking ----------------------------------------------------------------------------------------
    def score(self, info: PlanInfo, group: int):
        k = (info.plan.key, group, self._version()[1])
        hit = self._scores.get(k)
        if hit is None:
            hit = K.score(info.plan, self._demand(group), shape=info.stats["shape_detail"])
            if len(self._scores) > 200000:
                self._scores.clear()
            self._scores[k] = hit
        return hit

    def results(self, q: Query):
        """Folders (Results cards): one per start + finish trailhead (out-and-backs get their own folder)."""
        vis = self.visible(q)
        folders = OrderedDict()
        for a in vis:
            p = a.info.plan
            fid = f"{p.start}>{p.end}" + ("~oab" if a.info.shape == "oab" else "")
            folders.setdefault(fid, []).append(a)
        out = []
        for fid, aggs in folders.items():
            p0 = aggs[0].info.plan
            s, e = p0.start, p0.end
            bests = [(self.best(a, q.avail), a) for a in aggs]
            if q.avail == "all":
                (bst, bstart, bfew), ba = min(bests, key=lambda x: (-self.open_nights(x[1], "all") / len(x[1].info.plan.camps),
                                                                    -x[0][2], x[0][1]))
            else:
                (bst, bstart, bfew), ba = min(bests, key=lambda x: (x[0][0] != "open", -x[0][2], x[0][1]))
            stats = [a.info.stats for a in aggs]
            hard = [st["hardest_day"] for st in stats]
            dated = sum(self.count(a, q.avail) for a in aggs)
            sc, reasons = self.score(ba.info, q.group_size)
            top = max((self.score(a.info, q.group_size)[0] for a in aggs), default=sc)
            onights = self.open_nights(ba, q.avail)
            frac = onights / len(ba.info.plan.camps)
            exp = K.experience(self.net, ba.info.plan, bstart)
            zones = {K.experience(self.net, a.info.plan)["zone"] for a in aggs}
            first = "Corridor" in zones and "first" or ("Threshold" in zones and "next") or ""
            experts = {m["source"] for a in aggs for m in K.expert_matches(a.info.plan, a.info.stats["shape_detail"])}
            dem = self._demand(q.group_size)
            booked = max(sum(dem.get(c, 0) for c in a.info.plan.camps) / len(a.info.plan.camps) for a in aggs)
            popularity = len(experts) + booked                 # expert lists + how fast its campsites book up
            out.append(dict(
                id=fid, start=s, end=e, aggs=aggs, ways=len(aggs), dated=dated,
                name=E.route_name(ba.info.plan), shape=stats[0]["shape"],
                nights=[st["nights"] for st in stats], miles=[st["miles"] for st in stats],
                gain=[st["gain"] for st in stats], tiers=sorted({a.info.tier for a in aggs}, key=DIFFS.index),
                hard_miles=[h["miles"] for h in hard], hard_gain=[h["gain"] for h in hard],
                best=dict(agg=ba, status=bst, start=bstart, fewest=bfew, open_nights=onights),
                score=sc, reasons=reasons, experience=exp, first=first, experts=sorted(experts),
                booked=booked, popularity=popularity,
                _sort=(bst != "open", -dated, min(st["miles"] for st in stats), min(h["effort"] for h in hard), -bfew,
                       -top, -frac, -onights),
            ))
        if q.avail == "all":                         # Show all trips: most open nights first
            keyf = {"best": lambda r: (r["_sort"][6], r["_sort"][7], -r["popularity"], r["_sort"][1]),
                    "earliest": lambda r: (r["_sort"][6], r["best"]["start"]),
                    "spots": lambda r: (r["_sort"][6], r["_sort"][4]),
                    "shortest": lambda r: (r["_sort"][6], r["_sort"][2]), "easiest": lambda r: (r["_sort"][6], r["_sort"][3])}[q.sort]
        else:
            keyf = {"best": lambda r: (r["_sort"][0], -r["popularity"], r["_sort"][5], r["_sort"][1]),
                    "earliest": lambda r: (r["best"]["start"], r["_sort"][0], -r["popularity"]),
                    "spots": lambda r: (r["_sort"][0], r["_sort"][4]),
                    "shortest": lambda r: r["_sort"][2], "easiest": lambda r: r["_sort"][3]}[q.sort]
        out.sort(key=keyf)
        if q.exp == "new":                         # first trip: good first trips first, nothing hidden
            out.sort(key=lambda r: {"first": 0, "next": 0}.get(r["first"], 1))
        return out

    def folder(self, q: Query, fid: str):
        for r in self.results(q):
            if r["id"] == fid:
                return r
        return None

    def options(self, q: Query, fid: str, order="spots"):
        """Ways to camp one route: each plan with its best trip. order = spots | miles | easy."""
        f = self.folder(q, fid)
        if not f:
            return None, [], []
        opts = []
        for a in f["aggs"]:
            st, start, few = self.best(a, q.avail)
            opts.append(dict(agg=a, status=st, start=start, fewest=few, open_nights=self.open_nights(a, q.avail)))
        if q.avail == "all":
            base = sorted(opts, key=lambda o: (-o["open_nights"] / len(o["agg"].info.plan.camps), -o["fewest"],
                                               o["agg"].info.stats["miles"]))
        else:
            base = sorted(opts, key=lambda o: (o["status"] != "open", -o["fewest"], o["agg"].info.stats["miles"]))
        if order == "miles":
            base = sorted(base, key=lambda o: (o["agg"].info.stats["miles"], o["status"] != "open", -o["fewest"]))
        elif order == "easy":
            base = sorted(base, key=lambda o: (o["agg"].info.effort, o["status"] != "open", -o["fewest"]))
        # "Other dates, one night to watch": the best watch trip of plans in this route
        fset = {a.info.plan.key for a in f["aggs"]}
        watch = [dict(agg=a, status="watch", start=a.best_watch[0], fewest=a.best_watch[1])
                 for a in self.visible(q, avail="watch") if a.info.plan.key in fset and a.best_watch]
        watch.sort(key=lambda o: (-o["fewest"], o["start"], o["agg"].info.stats["miles"]))
        return f, base, watch

    # ---- counts for the Filters sheet ------------------------------------------------------------
    def filter_counts(self, q: Query):
        aggs = self.core(q)
        tot = lambda vis, av: sum(self.count(a, av) for a in vis)
        diff = {}
        for t in DIFFS:
            vis = self.visible(q, aggs, difficulty=(t,))
            hm = [a.info.stats["hardest_day"]["miles"] for a in vis]
            hg = [a.info.stats["hardest_day"]["gain"] for a in vis]
            diff[t] = dict(trips=tot(vis, q.avail), miles=(min(hm), max(hm)) if hm else None,
                           gain=max(hg) if hg else None)
        open_n = tot(self.visible(q, aggs, avail="open"), "open")
        all_n = tot(self.visible(q, aggs, avail="all"), "all")
        watch_n = sum(a.n_watch for a in self.visible(q, aggs, avail="watchonly"))
        shape = {s: tot(self.visible(q, aggs, shape=s), q.avail) for s in ("", "loop", "oab", "p2p")}
        return dict(difficulty=diff, open=open_n, all=all_n, watch=watch_n, shape=shape,
                    total=tot(self.visible(q, aggs), q.avail))

    def totals(self, q: Query):
        res = self.results(q)
        return dict(routes=len(res), ways=sum(r["ways"] for r in res), trips=sum(r["dated"] for r in res))

    # ---- trailhead / campsite picks: the exact trip and the closest options -------------------------------
    def closest(self, q: Query, limit=3):
        """When the search names trailheads or campsites: plans that miss by one thing, with what's different.
        [dict(agg, status, start, fewest, why)] - shift dates / swap one campsite / one night more or less / reverse."""
        if not q.chips:
            return []
        want_st, want_fi, stays = q.start, q.finish, q.stays()
        exact = {a.info.plan.key for a in self.visible(q)}
        out = []
        qs = [(q, None)]
        lo, hi = q.nights_range()
        if lo == hi:
            for n, why in ((lo + 1, "One more night"), (lo - 1, "One night less")):
                if 1 <= n <= MAX_NIGHTS:
                    qs.append((replace(q, length="exact", nights=n, when=q.when if q.when != "exact" else "range",
                                       date_from=q.date_in if q.when == "exact" else q.date_from,
                                       date_until=(q.date_out + dt.timedelta(days=3)) if q.when == "exact" and q.date_out else q.date_until),
                               why))
        if q.when == "exact" and q.date_in and q.date_out:
            n = (q.date_out - q.date_in).days
            qs.append((replace(q, when="range", date_from=q.date_in - dt.timedelta(days=7),
                               date_until=q.date_out + dt.timedelta(days=7), length="exact", nights=n), "Other dates"))
        seen = set(exact)
        for qq, why_len in qs:
            for a in self.visible(qq, chips=False):
                p = a.info.plan
                if p.key in seen:
                    continue
                miss = []
                rev = q.start and q.finish and p.start == want_fi and p.end == want_st
                if want_st and p.start != want_st and not rev:
                    miss.append(f"Start at {E.TRAILHEAD_SHORT.get(p.start, p.start)}")
                if want_fi and p.end != want_fi and not rev:
                    miss.append(f"Finish at {E.TRAILHEAD_SHORT.get(p.end, p.end)}")
                for c, n in stays:
                    if c not in p.camps:
                        miss.append(f"Swap {self.net.places[c]['name']}")
                    elif n and not rev and (n > len(p.camps) or p.camps[n - 1] != c):
                        miss.append(f"{self.net.places[c]['name']} on night {p.camps.index(c) + 1}")
                if rev:
                    miss.insert(0, "Reverse direction")
                if why_len:
                    if miss:
                        continue
                    miss = [why_len]
                if len(miss) != 1:
                    continue
                st = self.best(a, qq.avail)
                if not st:
                    continue
                seen.add(p.key)
                sc = self.score(a.info, q.group_size)[0]
                out.append(dict(agg=a, status=st[0], start=st[1], fewest=st[2], why=miss[0], query=qq,
                                _k=(st[0] != "open", miss[0].startswith("Swap"), -sc, -st[2])))
        out.sort(key=lambda o: o["_k"])
        picked, kinds = [], set()
        for o in out:                                  # variety first: one of each kind, then the rest
            k = o["why"].split()[0]
            if k not in kinds:
                picked.append(o)
                kinds.add(k)
        for o in out:
            if o not in picked:
                picked.append(o)
        return picked[:limit]

    @property
    def builder(self):
        if getattr(self, "_builder", None) is None:
            from .builder import Builder
            self._builder = Builder(self)
        return self._builder

    # ---- one dated trip ------------------------------------------------------------------------------
    def trip(self, plan_key: str, start: dt.date, group: int):
        """The engine's Trip for a plan and start date, with today's status for every night (or None)."""
        info = self.planner.get(plan_key) or self.builder.info(plan_key)     # built on the map: same engine
        if info is None or start is None:
            return None, None
        lk = self.lookup(group)
        nights = [lk.night(c, start + dt.timedelta(days=i)) for i, c in enumerate(info.plan.camps)]
        bad = [x for x in nights if x.status != E.OPEN]
        if not bad:
            status = "open"
        elif all(x.status == E.WATCH_FULL for x in bad):
            status = "watch"                      # every night that isn't open is full: alerts can wait for them
        elif all(x.status in (E.WATCH_FULL, E.WALKUP) for x in bad):
            status = "walkup"                     # a night can't be booked online (walk-up / in-station)
        else:
            status = "closed"
        return info, E.Trip(info.plan, start, nights, status)

    # ---- no results: what would open things up ------------------------------------------------------
    def alternatives(self, q: Query, limit=2):
        """No results: loosen one thing at a time, in this order, and stop at the first step that finds trips:
        1 filters (each one on its own), 2 trip length, 3 dates. Each option lists its top routes."""
        today = self.today_fn()
        lo, hi = q.nights_range()
        steps = []
        f = []
        for d in q.difficulty:
            f.append((replace(q, difficulty=tuple(x for x in q.difficulty if x != d)), f"Remove “{d}”", "difficulty"))
        if q.shape:
            f.append((replace(q, shape=""), f"Remove “{ {'loop': 'Loop', 'oab': 'Out and back', 'p2p': 'Point to point'}[q.shape]}”", "shape"))
        if q.chips:
            f.append((replace(q, start="", finish="", stay=()), "Any trailhead and campsite", "picks"))
        steps.append(("Filters", f))
        n = []
        if lo == hi:
            for k in (lo - 1, lo + 1):
                if 1 <= k <= MAX_NIGHTS:
                    if q.when == "exact" and q.date_in:
                        alt = replace(q, date_out=q.date_in + dt.timedelta(days=k))
                    else:
                        alt = replace(q, length="exact", nights=k)
                    n.append((alt, f"{k} night{'s' if k > 1 else ''} instead of {lo}", "nights"))
        steps.append(("Nights", n))
        d = []
        if q.when == "exact" and q.date_in and q.date_out:
            k = (q.date_out - q.date_in).days
            d.append((replace(q, when="range", date_from=q.date_in - dt.timedelta(days=7), date_until=q.date_out + dt.timedelta(days=7),
                              length="exact", nights=k), "A week either side", "dates"))
        elif q.when:
            d.append((replace(q, when=""), "Any time in the next 6 months", "dates"))
        steps.append(("Dates", d))
        found_step, options = None, []
        for i, (name, cands) in enumerate(steps):
            for alt, title, kind in cands:
                res = self.results(alt)
                if res:
                    options.append(dict(query=alt, title=title, kind=kind, routes=len(res), trips=sum(r["dated"] for r in res),
                                        top=[(r["name"], r["dated"]) for r in res[:2]]))
            if options:
                found_step = i
                break
        options.sort(key=lambda o: -o["trips"])
        watch = sum(a.n_watch for a in self.visible(q, avail="watchonly"))
        first, last, exact = q.window(today)
        tips = []
        if q.group_size > 11:
            tips.append("Groups are 11 people max on one Grand Canyon permit.")
        if exact and exact < first:
            tips.append("Trips that start in the next 4 days are walk-up only: book in person at the "
                        "Backcountry Information Center.")
        return dict(alternatives=options[:limit], steps=[s_[0] for s_ in steps], step=found_step, watch=watch,
                    tips=tips, notes=self.camp_notes(q))

    def camp_notes(self, q: Query):
        """Campsites that can't be booked online at all in the search window (for the No results note)."""
        first, last, _ = q.window(self.today_fn())
        if last < first:
            return []
        lk = self.lookup(q.group_size)
        walk, offline = [], []
        days = [first + dt.timedelta(days=i) for i in range((last - first).days)]
        for c in sorted(self.planner.camps):
            st = {lk.night(c, d).status for d in days}
            name = self.net.places[c]["name"]
            if st == {E.WALKUP}:
                walk.append(name)
            elif st and st <= {E.CLOSED, E.UNRELEASED, E.WALKUP}:
                offline.append(name)
        return dict(walkup=walk, offline=offline)
