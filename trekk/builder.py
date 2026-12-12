"""Route builder: build your own trip one night at a time on the map.

Rules (from "How the TREKK builder works"):
- Each tap adds one stop. The line follows the trail network: the engine's day links (the same ones the
  suggestions use), chained along the shortest path when two stops have no direct link. No freehand drawing,
  because permits are booked by camp.
- Pins show the night you're picking, coloured by that night's availability for your group:
  open (3+ sites), few left (1-2), full or closed, too far (over a day's hike from your last stop).
- Permit checks run on every tap: canyon-experience zones, nights-per-camp limits and NPS closures.
- Flexible dates: build the route first, then see the start dates where every night is open.
- Suggestions and the builder use the same engine and make the same itinerary (same plan keys, same Trip).
"""
from __future__ import annotations

import datetime as dt
import heapq
import math
from functools import lru_cache

import numpy as np

from . import engine as E
from . import knowledge as K
from . import release as R
from .ui import geo

FEW_LEFT = 2                       # 1-2 sites left = "Few left"
SEARCH_MILES = 60.0                # how far the shortest-path search looks (several days)
NEW_ZONES_WARN = ("Primitive", "Wild")      # first canyon trip: warn before camping here


def _simplify(pts, tol=2.5):
    """Douglas-Peucker on map points (level-0 px)."""
    if len(pts) < 3:
        return [list(p) for p in pts]
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        L = math.hypot(x2 - x1, y2 - y1) or 1e-9
        best, at = 0.0, None
        for i in range(a + 1, b):
            x, y = pts[i]
            d = abs((x2 - x1) * (y1 - y) - (x1 - x) * (y2 - y1)) / L
            if d > best:
                best, at = d, i
        if at is not None and best > tol:
            keep[at] = True
            stack += [(a, at), (at, b)]
    return [[round(p[0], 1), round(p[1], 1)] for p, k in zip(pts, keep) if k]


def day_path(day):
    return _simplify(geo.day_points(day)) if not day.layover else []


class Builder:
    def __init__(self, svc):
        self.svc = svc
        self.net = svc.net
        self.graph = svc.planner.graph                     # verified day links, both directions
        self.trailheads = set(self.net.trailheads)
        self.links = {}
        for l in svc.planner.good_links:                   # average elevation, for the effort of chained days
            self.links[(l["from_id"], l["to_id"])] = l
            self.links[(l["to_id"], l["from_id"])] = l
        loc = geo.LOC()
        self.camps = sorted(c for c in svc.planner.camps
                            if c in loc and (self.net.places.get(c) or {}).get("bookable_division_ids"))
        self.ths = sorted(t for t in self.net.trailheads if t in loc and self.graph.get(t))

    # ---- names --------------------------------------------------------------------------------------
    def name(self, code):
        if code in self.net.places:
            return self.net.places[code]["name"]
        if code in self.net.trailheads:
            return self.net.trailheads[code]["name"]
        return code

    def short(self, code):
        if code in E.TRAILHEAD_SHORT:
            return E.TRAILHEAD_SHORT[code]
        return self.name(code).replace(" Trailhead", "").replace(" Campground", " CG")

    # ---- one day's hike between two stops ---------------------------------------------------------------
    @staticmethod
    def _ok(d):
        return d.miles <= E.MAX_DAY_MILES and d.effort <= E.MAX_DAY_EFFORT

    @lru_cache(maxsize=4096)
    def legs_from(self, a):
        """{b: Day} for every stop reachable from a. A direct link wins (the engine picks the same one);
        otherwise the shortest chain of links (miles), never passing through a trailhead."""
        out = {}
        for d in self.graph.get(a, []):                    # engine order: first allowed link, else first link
            if d.b not in out or (not self._ok(out[d.b]) and self._ok(d)):
                out[d.b] = d
        dist, prev = {a: 0.0}, {}
        pq = [(0.0, a)]
        while pq:
            m, u = heapq.heappop(pq)
            if m > dist.get(u, 1e9) or m > SEARCH_MILES:
                continue
            if u != a and u in self.trailheads:
                continue                                    # walk out here, don't walk through
            for d in self.graph.get(u, []):
                nm = m + d.miles
                if nm < dist.get(d.b, 1e9):
                    dist[d.b], prev[d.b] = nm, d
                    heapq.heappush(pq, (nm, d.b))
        for b in dist:
            if b == a or b in out:
                continue
            chain, x = [], b
            while x != a:
                chain.append(prev[x])
                x = prev[x].a
            out[b] = self._join(chain[::-1])
        return out

    def _join(self, days):
        miles = round(sum(d.miles for d in days), 1)
        gain, loss = sum(d.gain for d in days), sum(d.loss for d in days)
        w = [(self.links.get((d.a, d.b)) or {}).get("avg_elev_ft") for d in days]
        avg = (sum((e or 0) * d.miles for e, d in zip(w, days)) / miles) if miles and all(w) else None
        nodes = []
        for d in days:
            ids = list(d.route_nodes) or [d.a, d.b]
            nodes += ids if not nodes else ids[1:]
        trails = ", ".join(dict.fromkeys(t for d in days for t in (d.trails or "").split(", ") if t))
        eff = E.effort(miles, gain, loss, avg) if avg else sum(d.effort for d in days) * 1.15
        return E.Day(days[0].a, days[-1].b, miles, gain, loss, round(eff, 3), trails, tuple(nodes),
                     camp_to_camp=any(d.camp_to_camp for d in days))

    def leg(self, a, b):
        if a == b and a in self.net.places:
            return E.Day(a, a, 0.0, 0, 0, 0.0, "Layover", (a,), layover=True)
        return self.legs_from(a).get(b)

    # ---- plans built from stops -------------------------------------------------------------------------
    def plan(self, start, camps, end):
        days, here = [], start
        for c in list(camps) + [end]:
            d = self.leg(here, c)
            if d is None:
                return None
            days.append(d)
            here = c
        return E.Plan(start, end, tuple(camps), tuple(days))

    def plan_from_key(self, key):
        try:
            s, cs, e = key.split(">")
        except ValueError:
            return None
        camps = [c for c in cs.split("-") if c]
        if not camps or len(camps) > E.DEFAULT_MAX_NIGHTS + 3 or s not in self.trailheads or e not in self.trailheads:
            return None
        if any(c not in self.net.places for c in camps):
            return None
        return self.plan(s, camps, e)

    def info(self, key):
        """A PlanInfo for a builder plan (the search service uses this when a key isn't one it enumerated)."""
        from .search import PlanInfo
        p = self.plan_from_key(key)
        if p is None:
            return None
        st = E.plan_stats(p)
        st["shape"] = st["shape_detail"]
        return PlanInfo(p, -1, st, E.tier(p.hardest.effort),
                        {"Loop": "loop", "Out and back": "oab"}.get(st["shape_detail"], "p2p"), p.hardest.effort,
                        len(set(p.camps)) != len(p.camps))

    # ---- dates ------------------------------------------------------------------------------------------
    def starts(self, q, n, mat):
        """Start-day indices (lo, hi) in the matrix for n nights inside the search window."""
        first, last, exact = q.window(self.svc.today_fn())
        return self.svc._starts(n, mat, first, last, exact)

    def prefix_ok(self, mat, camps, watched, lo, L):
        ok = np.ones(L, bool)
        for i, c in enumerate(camps):
            ix = mat.index.get(c)
            if ix is None:
                return np.zeros(L, bool)
            o = mat.open[ix, lo + i: lo + i + L] | mat.later[ix, lo + i: lo + i + L]
            if i in watched:
                o = o | mat.full[ix, lo + i: lo + i + L]
            ok &= o
        return ok

    def open_starts(self, q, plan, group, limit=None):
        """[(start date, fewest spots)] where every night of the plan is open, best first (most spots, earliest)."""
        mat = self.svc.matrix(group)
        n = len(plan.camps)
        lo, hi = self.starts(q, n, mat)
        L = hi - lo + 1
        if L <= 0:
            return []
        ok = self.prefix_ok(mat, plan.camps, set(), lo, L)
        few = np.full(L, 1 << 30)
        for i, c in enumerate(plan.camps):
            few = np.minimum(few, mat.spots[mat.index[c], lo + i: lo + i + L])
        out = [(mat.d0 + dt.timedelta(days=int(lo + j)), int(few[j])) for j in np.flatnonzero(ok)]
        out.sort(key=lambda x: (x[0]))
        return out[:limit] if limit else out

    # ---- checks -----------------------------------------------------------------------------------------
    def closures(self, day, camp=None):
        b = self.svc._blocked()
        if not b:
            return []
        nodes, steps, why, _ = b
        ids = list(day.route_nodes) if day else []
        keys = set(ids) & nodes
        if camp and camp in nodes:
            keys.add(camp)
        keys |= {frozenset(p) for p in zip(ids, ids[1:])} & steps
        hits = []
        for k in keys:
            for s in why[k]:
                if s not in hits:
                    hits.append(s)
        return hits

    def experience_note(self, q, code, day):
        z = K.zone_of(self.net, code)
        if q.exp != "new" or z not in NEW_ZONES_WARN:
            return None
        label, about = K.EXPERIENCE[z]
        return dict(zone=z, title="Needs canyon experience",
                    text=f"{about} You told us this is your first canyon trip, so the permit may be refused.")

    # ---- release (not open yet) ------------------------------------------------------------------------------
    def later_from(self, q, exact=None):
        """The first start date in the search window whose permits aren't released to everyone yet (or None)."""
        today = self.svc.today_fn()
        first, last, ex = q.window(today)
        exact = exact or ex
        if exact:
            return exact if R.schedule(exact).public > today else None
        d = first
        while d <= last:
            if R.schedule(d).public > today:
                return d
            d = (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        return None

    def opens(self, q, exact=None):
        """'Opens Feb 1' for the window's not-yet-released dates, else 'Not checked yet'."""
        d = self.later_from(q, exact)
        return f"Opens {R.md(R.schedule(d).public)}" if d else "Not checked yet"

    def release_info(self, q, exact=None):
        d = self.later_from(q, exact)
        if not d:
            return None
        sc = R.schedule(d)
        today = self.svc.today_fn()
        return dict(start=d.isoformat(), public=R.md(sc.public), lottery=R.md(sc.lottery_opens),
                    lottery_closes=R.md(sc.lottery_closes), month=f"{d:%B}", phase=sc.phase(today),
                    lottery_text=R.lottery_text(d, today))

    # ---- the screen state -------------------------------------------------------------------------------
    def state(self, q, start="", camps=(), end="", date=None, watched=(), exp_ok=False):
        """Everything the builder screen needs for the current stops (JSON-ready)."""
        today = self.svc.today_fn()
        group = q.group_size
        mat = self.svc.matrix(group)
        lk = self.svc.lookup(group)
        nmin, nmax = q.nights_range()
        first, last, exact = q.window(today)
        exact = date or exact
        camps = [c for c in camps if c in self.net.places]
        watched = {int(i) for i in watched if str(i).isdigit()}
        k = len(camps)
        out = dict(group=group, nmin=nmin, nmax=nmax, exact=exact.isoformat() if exact else None,
                   start=start, camps=camps, end=end, watched=sorted(watched))
        # stops so far, with each day's line along the trails
        stops, here = [], start
        for i, c in enumerate(camps + ([end] if end else [])):
            d = self.leg(here, c)
            if d is None:
                break
            stops.append(dict(code=c, name=self.name(c), short=self.short(c), day=i + 1, miles=d.miles, gain=d.gain,
                              loss=d.loss, layover=d.layover, path=day_path(d), night=i + 1 if i < k else None,
                              date=(exact + dt.timedelta(days=i)).isoformat() if exact else None))
            here = c
        out["stops"] = stops
        if not start:
            out["mode"] = "start"
        elif end:
            out["mode"] = "done"
        elif k >= nmax:
            out["mode"] = "finish"
        else:
            out["mode"] = "night"
        out["night"] = k + 1
        here = camps[-1] if camps else start
        out["here"] = here
        out["here_name"] = self.name(here) if here else ""
        if exact:
            nd = exact + dt.timedelta(days=k)
            out["date"] = nd.isoformat()
        # availability of this night for every camp (window of start dates, so flexible dates work too)
        if exact:
            lo = hi = (exact - mat.d0).days
            if lo < 0 or lo + k >= mat.T:
                hi = lo - 1
        else:
            lo, hi = self.svc._starts(k + 1, mat, first, last, None)
        L = max(hi - lo + 1, 0)
        pref = self.prefix_ok(mat, camps, watched, lo, L) if L else np.zeros(0, bool)
        legs = self.legs_from(here) if here else {}
        opens = self.opens(q, exact)
        out["release"] = self.release_info(q, exact)
        cands = []
        if out["mode"] in ("night", "finish") and here:
            for c in self.camps:
                d = legs.get(c) if c != here else self.leg(here, c)
                if d is None:
                    continue
                if c in camps and c != here:
                    continue                                   # no revisits (engine rule)
                st = self._status(mat, lk, c, k, lo, L, pref, exact)
                if st["status"] == "unreleased":
                    st["status"], st["opens"] = "later", opens
                if c == here:
                    p = self.net.places[c]
                    if not (p.get("can_repeat_night") and camps.count(c) < E.stay_limit(p)) or not camps:
                        continue
                    st["layover"] = True
                far = not d.layover and d.miles > E.MAX_DAY_MILES
                if far:
                    st["status"] = "far"
                why = [] if far else self.closures(d, c)
                if why:
                    from .conditions import short_reason
                    st["status"], st["closed"] = "closed", short_reason(why[0])
                xp = self.experience_note(q, c, d) if not exp_ok else None
                w = K.water(c, None, None, (exact + dt.timedelta(days=k)) if exact else None)
                cands.append(dict(code=c, name=self.name(c), miles=d.miles, gain=d.gain, loss=d.loss,
                                  zone=K.zone_of(self.net, c), exp=xp, water=w["line"] if w else None,
                                  water_level=w["level"] if w else None, **st))
        out["candidates"] = cands
        # trailheads you can hike out to from here (after the minimum nights)
        ths = []
        if here and out["mode"] in ("night", "finish") and k >= max(nmin, 1):
            for t in self.ths:
                d = legs.get(t)
                if d is None:
                    continue
                ths.append(dict(code=t, name=self.name(t), short=self.short(t), miles=d.miles, gain=d.gain, loss=d.loss,
                                status="far" if d.miles > E.MAX_DAY_MILES else "ok"))
        out["finishes"] = ths
        out["suggestions"] = self.suggestions(q, start, camps, exact, out["mode"])
        out.setdefault("release", self.release_info(q, exact))
        if out["mode"] == "done":
            out["review"] = self.review(q, start, camps, end, exact, watched)
        return out

    def _status(self, mat, lk, c, k, lo, L, pref, exact):
        ix = mat.index.get(c)
        if ix is None or L <= 0:
            return dict(status="unreleased", spots=0, starts=0)
        o = mat.open[ix, lo + k: lo + k + L] & pref
        n_ok = int(o.sum())
        if exact:
            n = lk.night(c, exact + dt.timedelta(days=k))
            if n.status == E.OPEN and n_ok:
                return dict(status="few" if n.spots <= FEW_LEFT else "open", spots=n.spots, starts=1)
            return dict(status={E.WATCH_FULL: "full", E.WALKUP: "walkup", E.CLOSED: "closed",
                                E.OPEN: "full"}.get(n.status, "unreleased"), spots=n.spots, starts=0)
        if n_ok:
            best = int(mat.spots[ix, lo + k: lo + k + L][o].max())
            return dict(status="few" if n_ok <= 2 else "open", spots=best, starts=n_ok)
        if (mat.full[ix, lo + k: lo + k + L] & pref).any():
            return dict(status="full", spots=0, starts=0)
        if mat.walk[ix, lo + k: lo + k + L].any():
            return dict(status="walkup", spots=0, starts=0)
        return dict(status="unreleased" if not mat.full[ix].any() and not mat.open[ix].any() else "full", spots=0,
                    starts=0)

    # ---- suggestions (same engine) ------------------------------------------------------------------------
    def catalog(self, q, start="", camps=(), limit=3):
        """Popular routes for dates that aren't released yet (no availability to rank by): on expert lists
        first, then camps that book up fastest, then shorter. One per route (start, end)."""
        nmin, nmax = q.nights_range()
        mat = self.svc.matrix(q.group_size)
        k = len(camps)
        best = {}
        if q.group_size > 11:                              # no permit for more than 11 people
            return []
        for info in self.svc.planner.plans(max(nmin, k + 1 if k else nmin), nmax):
            p = info.plan
            if start and (p.start != start or tuple(p.camps[:k]) != tuple(camps)):
                continue
            if q.difficulty and info.tier not in q.difficulty:      # same filters as the results
                continue
            if q.shape and info.shape != q.shape:
                continue
            if q.chips and not self.svc._chips_ok(info, q):
                continue
            if q.exp and q.exp != "new" and not K.experience_ok(self.net, p, q.exp):
                continue
            if self.svc.closed(info):
                continue
            ex = len(K.expert_matches(p))
            dem = sum(mat.demand.get(c, 0.0) for c in p.camps) / len(p.camps)
            rank = (-ex, -round(dem, 2), info.stats["miles"])
            key = (p.start, p.end) if not start else p.end
            if key not in best or rank < best[key][0]:
                best[key] = (rank, p)
        return [p for _, p in sorted(best.values(), key=lambda x: x[0])[:limit]]

    def suggestions(self, q, start, camps, exact, mode, limit=3):
        out = []
        later = self.later_from(q, exact)
        if mode == "start":
            for f in self.svc.results(q)[:limit]:
                b = f["best"]
                p = b["agg"].info.plan
                out.append(self._sugg(p, b["start"], b["fewest"], b["status"], f["name"], 0, len(out)))
            if not out and later:
                for p in self.catalog(q, limit=limit):
                    out.append(self._sugg(p, later, 0, "later", E.route_name(p), 0, len(out), opens=self.opens(q, exact)))
            return out
        if mode not in ("night", "finish") or not start:
            return out
        k = len(camps)
        best = {}
        for a in self.svc.core(q):
            p = a.info.plan
            if p.start != start or tuple(p.camps[:k]) != tuple(camps) or not a.best_open:
                continue
            if len(p.camps) == k and mode != "finish":
                pass
            s, few = a.best_open
            if exact and s != exact:
                continue
            key = p.end
            rank = (-few, sum(d.miles for d in p.days[k:]), s)
            if key not in best or rank < best[key][0]:
                best[key] = (rank, p, s, few)
        for e, (_, p, s, few) in sorted(best.items(), key=lambda kv: kv[1][0])[:2]:
            title = f"Back to {self.short(e)}" if e == start else f"Finish at {self.short(e)}"
            out.append(self._sugg(p, s, few, "open", title, k, len(out)))
        if not out and later:
            for p in self.catalog(q, start, camps, limit=2):
                title = f"Back to {self.short(p.end)}" if p.end == start else f"Finish at {self.short(p.end)}"
                out.append(self._sugg(p, later, 0, "later", title, k, len(out), opens=self.opens(q, exact)))
        return out

    def _sugg(self, p, s, few, status, title, k, i, opens=None):
        rest = p.days[k:]
        more = len(p.camps) - k
        miles = round(sum(d.miles for d in rest), 1)
        if k == 0:
            sub = f"{more} night{'s' * (more != 1)} · {miles:g} mi"
        else:
            sub = f"{more} more night{'s' * (more != 1)} · {miles:g} mi" if more else f"Hike out · {miles:g} mi"
        sub += " · all open" if status == "open" else (f" · {opens[0].lower() + opens[1:]}" if status == "later" else " · 1 night full")
        path = []
        for d in rest:
            seg = day_path(d)
            path += seg if not path else seg[1:]
        return dict(letter="ABC"[i], key=p.key, title=title, sub=sub, start=s.isoformat(), few=few,
                    stops=[p.start, *p.camps, p.end], path=path, nights=len(p.camps), miles=miles,
                    th=p.start, end=p.end)

    # ---- review -------------------------------------------------------------------------------------------
    def review(self, q, start, camps, end, exact, watched):
        p = self.plan(start, camps, end)
        if p is None:
            return None
        st = E.plan_stats(p)
        issues = []
        for c in set(p.camps):
            if p.camps.count(c) > E.stay_limit(self.net.places[c]):
                issues.append(f"{self.name(c)}: at most {E.stay_limit(self.net.places[c])} nights per trip")
        for d in p.days:
            for s in self.closures(d, d.b):
                from .conditions import short_reason
                r = short_reason(s)
                if r not in issues:
                    issues.append(r)
        exp = K.experience(self.net, p)
        out = dict(key=p.key, name=E.route_name(p), miles=st["miles"], gain=st["gain"], loss=st["loss"],
                   difficulty=st["difficulty"], nights=len(p.camps), issues=issues, zone=exp["zone"],
                   exp_label=exp["label"], days=[dict(day=i + 1, name=self.short(d.b) if not d.layover else "Rest day",
                                                      miles=d.miles) for i, d in enumerate(p.days)])
        today = self.svc.today_fn()
        if exact:
            info, trip = self.svc.trip(p.key, exact, q.group_size)
            nights = trip.nights if trip else []
            state = R.permit_state(trip, today) if trip else "closed"
            out.update(start=exact.isoformat(), end_date=(exact + dt.timedelta(days=len(p.camps))).isoformat(),
                       status=trip.status if trip else "closed", fewest=trip.fewest_spots if trip else 0,
                       permit=state, release=self.release_info(q, exact) if state == "later" else None,
                       nights_status=[dict(code=n.place, name=self.name(n.place), status=n.status, spots=n.spots,
                                           date=(exact + dt.timedelta(days=i)).isoformat(),
                                           label=R.night_label(n, trip, today)[0], tone=R.night_label(n, trip, today)[1])
                                      for i, n in enumerate(nights)])
        else:
            dates = self.open_starts(q, p, q.group_size)
            out.update(dates=[dict(start=s.isoformat(), end=(s + dt.timedelta(days=len(p.camps))).isoformat(), few=f)
                              for s, f in dates])
            later = self.later_from(q)
            if later:                                  # dates not released yet: plan now, remind at release
                first, last, _ = q.window(today)
                n = len(p.camps)
                opts, d = [], max(later, first)
                while d + dt.timedelta(days=n) <= last and len(opts) < 8:
                    if d.weekday() in (3, 4, 5):       # Thu / Fri / Sat starts first
                        opts.append(d)
                    d += dt.timedelta(days=1)
                out["later_dates"] = [dict(start=s.isoformat(), end=(s + dt.timedelta(days=n)).isoformat(),
                                           opens=R.md(R.schedule(s).public)) for s in opts]
                out["release"] = self.release_info(q)
        return out

    # ---- a full / closed camp: what would fix it -------------------------------------------------------------
    def fix(self, q, start, camps, date, watched, f, exp_ok=False):
        """dict(shift=..., alt=...): move the whole trip a few days so every night incl. this camp is open,
        and the nearest camp that is open tonight."""
        st = self.state(q, start, camps, "", date, watched, exp_ok)
        k = len(camps)
        out = dict(shift=None, alt=None)
        exact = dt.date.fromisoformat(st["exact"]) if st["exact"] else None
        if exact:
            mat = self.svc.matrix(q.group_size)
            today = self.svc.today_fn()
            first = today + dt.timedelta(days=E.ONLINE_CUTOFF_DAYS)
            n = max(st["nmax"], k + 1)
            for delta in (1, -1, 2, -2, 3, -3):
                s = exact + dt.timedelta(days=delta)
                i0 = (s - mat.d0).days
                if s < first or i0 < 0 or i0 + k >= mat.T:
                    continue
                ok = all(mat.open[mat.index[c], i0 + i] for i, c in enumerate(camps) if c in mat.index)
                ix = mat.index.get(f)
                if ok and ix is not None and mat.open[ix, i0 + k]:
                    out["shift"] = dict(days=delta, start=s.isoformat(), end=(s + dt.timedelta(days=n)).isoformat())
                    break
        loc = geo.LOC()
        me = next((c for c in st["candidates"] if c["code"] == f), None)
        if f in loc:
            fx, fy = loc[f]
            ok = [c for c in st["candidates"] if c["status"] in ("open", "few") and not c.get("layover")
                  and c["code"] != f and c["code"] in loc and not c.get("exp")]
            if ok:
                c = min(ok, key=lambda c: math.dist(loc[c["code"]], (fx, fy)))
                bits = ["Open"]
                if st["exact"]:
                    bits.append(f"{c['spots']} left")
                if me:
                    d = round(c["miles"] - me["miles"], 1)
                    bits.append("same distance" if abs(d) < 0.1 else f"{abs(d):g} mi {'shorter' if d < 0 else 'longer'}")
                out["alt"] = dict(code=c["code"], name=c["name"], sub=" · ".join(bits))
        return out

    def leg_info(self, a, b):
        d = self.leg(a, b)
        if d is None:
            return {}
        sights = [lm["name"] for lm in K.day_landmarks(d) if lm.get("anchor") not in (a, b)]
        trails = ", ".join(t for t in (d.trails or "").split(", ") if t and t != "Layover")
        return dict(path=day_path(d), miles=d.miles, gain=d.gain, loss=d.loss, sights=sights[:4], trails=trails)
