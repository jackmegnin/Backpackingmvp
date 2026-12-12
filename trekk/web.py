"""The TREKK web app (FastAPI). Every screen of the wireframes is a URL; the search lives in the query string.

  /                 Where (the first question)    /results       Results (or No results)
  /where            Where                         /filters       Filters sheet
  /where/map        Pick trailheads / campsites on the NPS map
  /when             When: flexible months         /route?r=      Ways to camp it
  /when/dates       When: date range              /trip?p=&t=    Trip detail
  /when/exact       When: exact days              /book?p=&t=    Book (all open) / Book (one night to watch)
  /length           Time on trail: exact          POST /watch    Set alert -> /watch/{token} (Watching)
  /length/range     Time on trail: flexible       /trip.pdf      Itinerary PDF
  /who              Who                           /map           Browse parks on a map
  POST /water       one-tap hiker water report    /admin/conditions  closures TREKK read from the NPS (admin)
"""
from __future__ import annotations

import asyncio
import json
import contextlib
import secrets
import datetime as dt
import logging
import os
import time
from collections import defaultdict, deque
from dataclasses import replace
from html import escape
from pathlib import Path
from urllib.parse import parse_qsl, quote
from zoneinfo import ZoneInfo

try:
    import fcntl                     # file lock so two processes never scrape at once (Linux / macOS)
except ImportError:                  # Windows: no cross-process lock, the in-process lock still applies
    fcntl = None

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import alerts as A
from . import conditions as CN
from . import engine as E
from . import release as R
from . import knowledge as K
from . import mapapp as MA
from . import notify as NT
from .availability import AvailabilityStore
from .config import Settings, settings as default_settings
from .pdf import itinerary_pdf
from .search import Query, SearchService
from .store import Store
from .ui import builder_page as BP
from .ui import flow_pages as FP
from .ui import search_pages as SP
from .ui import shell as SH
from .ui import trip_page as TP

log = logging.getLogger("trekk.web")
STATIC = Path(__file__).parent / "static"
FLASH = {"set": "Alert set. We sent you a confirmation.",
         "unsent": "Alert set, but we couldn’t send the confirmation. Check your phone number and email below.",
         "saved": "Saved.",
         "stopped": "Alert stopped. We won’t message you about this trip again.",
         "thanks": "Thanks! Your water report helps the next hikers."}
TRIP_FLASH = {"set": "",                                  # the "Alert on" card says it
              "unsent": "Alert on, but the confirmation didn’t go through. Check your number and email under Manage."}


PLANNER = STATIC / "planner"


def planner_html(ctx: dict) -> str:
    """The map page with the search: <base> makes its own files load from /static/planner/."""
    html = (PLANNER / "index.html").read_text()
    data = json.dumps(ctx).replace("</", "<\\/")
    head = f'<base href="/static/planner/"><script>window.TREKK_APP = {data};</script>'
    return html.replace("<head>", "<head>" + head, 1)



class Trekk:
    """Everything the app needs, built once at startup."""

    def __init__(self, s: Settings):
        self.s = s
        s.state_dir.mkdir(parents=True, exist_ok=True)
        self.tz = ZoneInfo(s.timezone)
        E.USE_RIVER_ROUTES = False
        self.net = E.load_network(s.network_path)
        self.avail = AvailabilityStore(s.availability_json, s.availability_path, s.seed_availability_path)
        self.avail.current()
        self.cond = CN.ConditionsStore(self.net, s.conditions_path, s.conditions_seed_path)
        self.svc = SearchService(self.net, self.avail, s.trailheads, s.camps, allow_layovers=False, today_fn=self.today,
                                 conditions=self.cond)
        self.camps = sorted(self.svc.planner.camps)
        self.trailheads = list(self.svc.planner.trailheads)
        self.db = Store(s.db_path)
        self.last_conditions = dict(status="never", at=None)
        self.notifier = NT.Notifier(s)
        self.last_scrape = dict(status="never", at=None, seconds=None, requests=0, errors=0)
        self.last_hot = dict(status="never", at=None)
        self.scrape_fails = 0
        self.started = dt.datetime.now(self.tz)
        self.scrape_lock = asyncio.Lock()
        self.rate = defaultdict(deque)

    def today(self) -> dt.date:
        return dt.datetime.now(self.tz).date()

    def asof(self) -> str:
        return FP.asof_text(self.avail.current().checked_at)

    def released_months(self) -> set:
        """Months (YYYY-MM) with at least one released, non-hidden night for the app's campsites."""
        out = set()
        av = self.avail.current()
        app_divs = {d for d, x in self.net.divisions.items() if x["place_code"] in set(self.camps)}
        for (did, d), c in av.cells.items():
            if did in app_divs and not c["hidden"] and c.get("groups_total"):
                out.add(f"{d.year:04d}-{d.month:02d}")
        return out

    # ---- scraping + alerts ---------------------------------------------------------------------------
    def hot_jobs(self, limit: int = 240) -> set:
        """(division, year, month) for every night someone is watching (± their flex days), nearest dates first."""
        by_place = defaultdict(list)
        for did, x in self.net.divisions.items():
            if x["use_in_app"]:
                by_place[x["place_code"]].append(did)
        want = {}
        for w in self.db.active():
            try:
                start = dt.date.fromisoformat(w["start_date"])
                camps = w["plan_key"].split(">")[1].split("-")
            except (ValueError, IndexError):
                continue
            flex = int(w.get("flex_days") or 0)
            for off in range(-flex, flex + 1):
                for i, c in enumerate(camps):
                    d = start + dt.timedelta(days=i + off)
                    for did in by_place.get(c, ()):
                        k = (did, d.year, d.month)
                        want[k] = min(want.get(k, d), d)
        today = self.today()
        near = sorted((k for k, d in want.items() if d >= today), key=lambda k: want[k])
        return set(near[:limit])

    async def run_scrape(self, hot: bool = False) -> dict:
        """hot=True: a quick check of just the months people are watching (between full sweeps)."""
        from .scraper import scrape
        only = None
        if hot:
            only = self.hot_jobs()
            if not only:
                return dict(status="skipped", reason="nothing to watch")
        async with self.scrape_lock:
            lockf = open(self.s.state_dir / ".scrape.lock", "w")
            try:
                if fcntl:
                    fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                lockf.close()
                return dict(status="skipped", reason="another process is scraping")
            try:
                t0 = time.monotonic()
                if hot:
                    return await self._hot(scrape, only, t0)
                self.avail.current()
                prev = self.avail.snapshot
                ua = f"TREKK trip planner ({self.s.contact_email or 'set TREKK_CONTACT_EMAIL'})"
                snap = await scrape(self.net, permit_id=self.s.permit_id, scope=self.s.scrape_scope, camps=self.camps,
                                    months_ahead=self.s.scrape_months_ahead, concurrency=self.s.scrape_concurrency,
                                    rate=self.s.scrape_rate_per_sec, previous=prev, user_agent=ua, tz=self.s.timezone)
                jobs = int(dict(snap.log).get("Camp areas", 0)) * self.s.scrape_months_ahead
                if not snap.rows or len(snap.failures) > max(3, jobs // 2):
                    self.last_scrape = dict(status="failed", at=dt.datetime.now(self.tz).isoformat(timespec="seconds"),
                                            seconds=round(time.monotonic() - t0, 1), errors=len(snap.failures))
                    log.error("scrape rejected: %s failures, %s rows - keeping the previous data", len(snap.failures), len(snap.rows))
                    await self._scrape_failed(f"{len(snap.failures)} of {jobs} requests failed "
                                              + str(dict(snap.log).get("HTTP codes", "")))
                    return self.last_scrape
                self.scrape_fails = 0
                await asyncio.to_thread(self.avail.replace, snap)
                stats = await asyncio.to_thread(A.check_all, self.svc, self.db, self.notifier, self.s, self.today())
                self.last_scrape = dict(status="ok", at=dt.datetime.now(self.tz).isoformat(timespec="seconds"),
                                        seconds=round(time.monotonic() - t0, 1), requests=dict(snap.log).get("Requests"),
                                        errors=len(snap.failures), alerts=stats)
                log.info("scrape ok: %s", self.last_scrape)
                return self.last_scrape
            finally:
                if fcntl:
                    fcntl.flock(lockf, fcntl.LOCK_UN)
                lockf.close()

    async def _hot(self, scrape, only, t0):
        self.avail.current()
        ua = f"TREKK trip planner ({self.s.contact_email or 'set TREKK_CONTACT_EMAIL'})"
        snap = await scrape(self.net, permit_id=self.s.permit_id, scope=self.s.scrape_scope, camps=self.camps,
                            months_ahead=self.s.scrape_months_ahead, concurrency=min(2, self.s.scrape_concurrency),
                            rate=min(2.0, self.s.scrape_rate_per_sec), previous=self.avail.snapshot, user_agent=ua,
                            tz=self.s.timezone, only=only)
        now = dt.datetime.now(self.tz).isoformat(timespec="seconds")
        if len(snap.failures) > max(2, len(only) // 2):
            self.last_hot = dict(status="failed", at=now, jobs=len(only), errors=len(snap.failures))
            log.error("quick check rejected: %s of %s failed", len(snap.failures), len(only))
            await self._scrape_failed(f"quick check: {len(snap.failures)} of {len(only)} requests failed")
            return self.last_hot
        self.scrape_fails = 0
        await asyncio.to_thread(self.avail.replace, snap, False)
        stats = await asyncio.to_thread(A.check_all, self.svc, self.db, self.notifier, self.s, self.today())
        self.last_hot = dict(status="ok", at=now, seconds=round(time.monotonic() - t0, 1), jobs=len(only),
                             errors=len(snap.failures), alerts=stats)
        log.info("quick check ok: %s", self.last_hot)
        return self.last_hot

    async def _scrape_failed(self, why: str):
        """Tell the admin when Recreation.gov keeps failing (3rd failure in a row, then every 12th)."""
        self.scrape_fails += 1
        if self.scrape_fails == 3 or (self.scrape_fails > 3 and self.scrape_fails % 12 == 0):
            await asyncio.to_thread(self.notifier.admin, "availability checks are failing",
                                    f"{self.scrape_fails} checks in a row failed ({why}).\n\nAlerts keep using the last good data "
                                    f"from {self.avail.snapshot.checked_at if self.avail.snapshot else 'the seed file'}.\n\n"
                                    f"Status: {self.s.base_url}/healthz")

    def stale(self) -> bool:
        """No good full sweep for 3 intervals (or 2 hours, whichever is longer)."""
        if self.s.scrape_interval_min <= 0:
            return False
        at = self.last_scrape.get("at") if self.last_scrape.get("status") == "ok" else None
        ref = dt.datetime.fromisoformat(at) if at else self.started
        return dt.datetime.now(self.tz) - ref > dt.timedelta(minutes=max(120, 3 * self.s.scrape_interval_min))

    async def scheduler(self):
        """Full sweep every scrape_interval_min; quick checks of watched months every hot_interval_min in between."""
        if self.s.scrape_interval_min <= 0:
            if self.s.scrape_on_start:
                await self._safe_scrape()
            return
        full_every = self.s.scrape_interval_min * 60
        hot_every = self.s.hot_interval_min * 60 if self.s.hot_interval_min > 0 else None
        next_full = time.monotonic() + (0 if self.s.scrape_on_start else full_every)
        next_hot = time.monotonic() + (hot_every or 0)
        while True:
            now = time.monotonic()
            if now >= next_full:
                await self._safe_scrape()
                next_full = time.monotonic() + full_every
                next_hot = time.monotonic() + (hot_every or 0)
            elif hot_every and now >= next_hot:
                await self._safe_scrape(hot=True)
                next_hot = time.monotonic() + hot_every
            wake = min(next_full, next_hot) if hot_every else next_full
            await asyncio.sleep(max(1.0, wake - time.monotonic()))

    # ---- trail conditions (NPS closures + water) --------------------------------------------------
    async def run_conditions(self, transport=None) -> dict:
        now = dt.datetime.now(self.tz).isoformat(timespec="seconds")
        ua = f"TREKK trip planner ({self.s.contact_email or 'set TREKK_CONTACT_EMAIL'})"
        results = await CN.fetch_all(self.s.nps_api_key, ua, transport=transport, today=self.today())
        new_unclear, failed = await asyncio.to_thread(self.cond.update, results, now)
        self.last_conditions = dict(status="ok" if not failed else ("partial" if len(failed) < len(results) else "failed"),
                                    at=now, failed=failed, unclear=len(self.cond.current.unclear()))
        msgs = []
        if new_unclear:
            msgs.append("TREKK found closure notices it couldn't map with confidence. They are NOT applied yet "
                        "(trips stay visible with a warning):\n\n" + "\n".join(f"- {x.text}\n  ({x.why})" for x in new_unclear))
        if failed and self.cond.failures in (2, 10):              # don't email on a single blip, or forever
            msgs.append("TREKK couldn't read: " + ", ".join(f"{k} ({results[k].get('error')})" for k in failed)
                        + f". It keeps using the last good conditions from {self.cond.current.checked_at or 'the seed file'}.")
        if msgs and self.s.admin_email:
            link = f"{self.s.base_url}/admin/conditions"
            await asyncio.to_thread(self.notifier.send_email, self.s.admin_email, "TREKK: trail conditions need a look",
                                    "\n\n".join(msgs) + f"\n\nReview: {link}")
        log.info("conditions: %s", self.last_conditions)
        return self.last_conditions

    async def conditions_scheduler(self):
        while self.s.conditions_interval_min > 0:
            try:
                await self.run_conditions()
            except Exception:
                log.exception("conditions check failed")
            await asyncio.sleep(self.s.conditions_interval_min * 60)

    def warm(self):
        """Build the default search once in the background so the first visitor doesn't wait."""
        try:
            self.svc.results(Query())
            self.svc.results(Query(where="gc"))
        except Exception:
            log.exception("warm-up failed")

    def water_reports(self):
        since = (self.today() - dt.timedelta(days=21)).isoformat()
        try:
            return self.db.latest_water(since)
        except Exception:
            log.exception("water reports")
            return {}

    def ctx(self):
        """What the screens need beyond the search: conditions, hiker water reports, today."""
        return dict(cond=self.cond.current, reports=self.water_reports(), today=self.today(), svc=self.svc)

    async def _safe_scrape(self, hot: bool = False):
        try:
            await self.run_scrape(hot=hot)
        except Exception:
            log.exception("scheduled scrape failed")

    # ---- simple per-IP limiter for the alert form ---------------------------------------------------
    def allow(self, key: str, n: int, per_s: int) -> bool:
        q, now = self.rate[key], time.monotonic()
        while q and now - q[0] > per_s:
            q.popleft()
        if len(q) >= n:
            return False
        q.append(now)
        return True


def create_app(s: Settings | None = None) -> FastAPI:
    s = s or default_settings
    logging.basicConfig(level=os.environ.get("TREKK_LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    T = Trekk(s)
    # Offer only the alert channels that can really be sent (on a dev/test address, both: they print to the log).
    host = s.base_url.split("://")[-1].split("/")[0].split(":")[0]
    dev = host in ("localhost", "127.0.0.1", "0.0.0.0") or host.endswith(".test") or host.endswith(".local")
    FP.CHANNELS.update(sms=T.notifier.sms_ready or dev, email=True)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(T.scheduler()) if (s.scrape_interval_min > 0 or s.scrape_on_start) else None
        ctask = asyncio.create_task(T.conditions_scheduler()) if s.conditions_interval_min > 0 else None
        warm = asyncio.create_task(asyncio.to_thread(T.warm))
        yield
        for t in (task, ctask, warm):
            if t:
                t.cancel()

    app = FastAPI(title="TREKK", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.trekk = T
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.middleware("http")
    async def headers(request: Request, call_next):
        r = await call_next(request)
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("Referrer-Policy", "same-origin")
        r.headers.setdefault("X-Frame-Options", "DENY")
        r.headers.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=()")
        if request.url.path.startswith("/watch"):
            r.headers["Cache-Control"] = "no-store"
        if not request.cookies.get("tk") and not request.url.path.startswith(("/static", "/api", "/health")):
            r.set_cookie("tk", getattr(request.state, "tk", "") or secrets.token_urlsafe(12), httponly=True, samesite="lax")
        return r

    def ev(request, name, **kw):
        """Count one step of the test (anonymous: a random session id, never a name, phone, email or IP)."""
        sid = request.cookies.get("tk") or getattr(request.state, "tk", None)
        if not sid:
            sid = request.state.tk = secrets.token_urlsafe(12)
        try:
            T.db.event(sid, name, **kw)
        except Exception:                                   # counting must never break a page
            log.exception("event %s", name)

    def H(html, status=200):
        return HTMLResponse(html, status_code=status)

    def Q(request) -> Query:
        return Query.from_params(request.query_params)

    def share_url(path, q, **extra):
        return s.base_url + SP.U(path, q, **extra).replace("&amp;", "&")

    # ================= search flow =================
    def _where(request):
        q = Q(request)
        return H(SP.where(q, request.query_params.get("text", ""), T.net, T.trailheads, T.camps,
                          pick=request.query_params.get("pick", "")))

    @app.get("/", response_class=HTMLResponse)
    def start(request: Request):
        return _where(request)

    @app.get("/where", response_class=HTMLResponse)
    def where(request: Request):
        return _where(request)

    @app.get("/where/map", response_class=HTMLResponse)
    def where_map(request: Request):
        q = Q(request)
        code = request.query_params.get("c", "")
        info = None
        if code in T.net.places or code in T.net.trailheads:
            info = FP.place_sheet(T.net, q, code, FP.place_info(T.net, T.svc, code, T.today(), q.group_size, T.ctx()))
        return H(SP.where_map(q, T.net, T.trailheads, T.camps, code, info))

    @app.get("/when", response_class=HTMLResponse)
    def when(request: Request):
        return H(SP.when_months(Q(request), T.today(), T.released_months()))

    @app.get("/when/dates", response_class=HTMLResponse)
    def when_dates(request: Request):
        return H(SP.when_dates(Q(request), T.today(), request.query_params.get("cm")))

    @app.get("/when/exact", response_class=HTMLResponse)
    def when_exact(request: Request):
        return H(SP.when_exact(Q(request), T.today(), request.query_params.get("cm")))

    @app.get("/length", response_class=HTMLResponse)
    def length(request: Request):
        return H(SP.length_exact(Q(request)))

    @app.get("/length/any", response_class=HTMLResponse)
    def length_any(request: Request):
        return H(SP.length_any(Q(request)))

    @app.get("/length/range", response_class=HTMLResponse)
    def length_range(request: Request):
        return H(SP.length_range(Q(request)))

    @app.get("/who", response_class=HTMLResponse)
    def who(request: Request):
        q = Q(request)
        return H(SP.who(q, share_url("/results", q if q.group is not None else replace(q, group=2))))

    @app.get("/map", response_class=HTMLResponse)
    def parks_map(request: Request):
        q = Q(request)
        gc = replace(q, where="gc")
        html = (STATIC / "parks_map.html").read_text()
        html = (html.replace('href="SearchWhere.dc.html"', f'href="{SP.U("/where", q)}"')
                    .replace('href="Next.dc.html"', f'href="{SP.U("/when", gc)}"')
                    .replace('href="Results.dc.html"', f'href="{SP.U("/results", gc)}"')
                    .replace('href="SearchWhen.dc.html"', f'href="{SP.U("/when", replace(q, where=""))}"'))
        return H(html)

    # ================= results flow =================
    def _limit(request, default):
        try:
            return max(1, min(500, int(request.query_params.get("lim", default))))
        except ValueError:
            return default

    # ---- route builder: build the trip on the map ----------------------------------------------------
    def _bstate(request):
        qp = request.query_params
        q = Q(request)
        date = None
        with contextlib.suppress(ValueError):
            date = dt.date.fromisoformat(qp.get("bt", "")) if qp.get("bt") else None
        if date and q.when != "exact":
            date = None                                   # flexible dates: build first, pick dates at the end
        camps = [c for c in qp.get("bc", "").split(",") if c][:E.DEFAULT_MAX_NIGHTS + 3]
        watched = [w for w in qp.get("bw", "").split(",") if w]
        start = qp.get("bs", "") if qp.get("bs", "") in T.net.trailheads else ""
        end = qp.get("be", "") if qp.get("be", "") in T.net.trailheads else ""
        return q, start, camps, end, date, watched, qp.get("bx") == "1"

    @app.get("/plan", response_class=HTMLResponse)
    def plan(request: Request):
        """The trip planner: the TREKK map with the trips for this search on the left. Build a trip on the map
        (campsites coloured by their permit state for your dates) or take one, then go on to the permit plan."""
        q = Q(request)
        ev(request, "plan_started", group_size=q.group_size)
        qp = request.query_params
        preset = dict(bs=qp.get("bs", ""), bc=[c for c in qp.get("bc", "").split(",") if c], be=qp.get("be", ""),
                      bt=qp.get("bt", ""))
        ctx = dict(MA.context(T, q), preset=preset)
        return H(planner_html(ctx))

    @app.get("/api/map/avail")
    def api_map_avail(request: Request):
        return JSONResponse(MA.avail(T, Q(request)))

    @app.get("/api/map/trips")
    def api_map_trips(request: Request):
        return JSONResponse(MA.trips(T, Q(request)))

    @app.get("/api/build")
    def api_build(request: Request):
        q, start, camps, end, date, watched, xok = _bstate(request)
        st = T.svc.builder.state(q, start, camps, end, date, watched, xok)
        if st["mode"] == "start":
            st["routes"] = len(T.svc.results(q))
        return JSONResponse(st)

    @app.get("/api/build/leg")
    def api_build_leg(request: Request):
        qp = request.query_params
        return JSONResponse(T.svc.builder.leg_info(qp.get("a", ""), qp.get("b", "")))

    @app.get("/api/build/fix")
    def api_build_fix(request: Request):
        q, start, camps, end, date, watched, xok = _bstate(request)
        return JSONResponse(T.svc.builder.fix(q, start, camps, date, watched, request.query_params.get("f", ""), xok))

    @app.get("/results", response_class=HTMLResponse)
    def results(request: Request):
        q = Q(request)
        res = T.svc.results(q)
        hidden = T.svc.hidden(q)
        close = T.svc.closest(q) if q.chips else []
        B = T.svc.builder
        later_d = B.later_from(q)
        later = [(p, later_d) for p in B.catalog(q, limit=5)] if later_d else []
        if not res and not close and not later:
            return H(FP.noresults_page(q, T.svc.alternatives(q), T.net, hidden))
        return H(FP.results_page(T.net, q, res, T.asof(), _limit(request, 4), hidden=hidden, closest=close,
                                 later=later, release=B.release_info(q)))

    @app.get("/filters", response_class=HTMLResponse)
    def filters(request: Request):
        q = Q(request)
        return H(FP.filters_page(q, T.svc.filter_counts(q), SP.U("/results", q)))

    @app.get("/route", response_class=HTMLResponse)
    def route(request: Request):
        q = Q(request)
        fid = request.query_params.get("r", "")
        order = request.query_params.get("o", "spots")
        order = order if order in ("spots", "miles", "easy") else "spots"
        f, opts, watch = T.svc.options(q, fid, order)
        if not f:
            return RedirectResponse(SP.U("/results", q).replace("&amp;", "&"), status_code=303)
        return H(FP.options_page(T.svc, T.net, q, f, opts, watch, order, _limit(request, 3)))

    def _trip(request):
        q = Q(request)
        key = request.query_params.get("p", "")
        start = None
        with contextlib.suppress(ValueError):
            start = dt.date.fromisoformat(request.query_params.get("t", ""))
        info, trip = T.svc.trip(key, start, q.group_size) if start else (None, None)
        return q, info, trip

    def _back(q, trip):
        fid = FP.folder_id(trip.plan)
        f = T.svc.folder(q, fid)
        return SP.U("/route", q, r=fid) if f and f["ways"] > 1 else SP.U("/results", q)

    def _not_found(q):
        return H(FP.message_page("Trip not found", "We couldn’t find that trip",
                                 "The link may be incomplete, or the trip isn’t one TREKK can plan. Start a new search to see what’s open.",
                                 SP.U("/results", q)), 404)

    def _subs(trip, group):
        """Open campsites that fit a full night's day on each side (for 'book now, swap it later')."""
        B, lk = T.svc.builder, T.svc.lookup(group)
        stops = [trip.plan.start] + list(trip.plan.camps) + [trip.plan.end]
        out = {}
        for i, x in enumerate(trip.nights):
            if x.status == E.OPEN:
                continue
            a, b, date = stops[i], stops[i + 2], trip.start + dt.timedelta(days=i)
            cands = []
            for c in B.camps:
                if c in (x.place, a, b):
                    continue
                n = lk.night(c, date)
                if n.status != E.OPEN:
                    continue
                d1, d2 = B.leg(a, c), B.leg(c, b)
                if not d1 or not d2 or not B._ok(d1) or not B._ok(d2) or B.closures(d1, c) or B.closures(d2):
                    continue
                cands.append((round(d1.miles + d2.miles, 1), -n.spots, B.name(c) + (" (1 site left)" if n.spots <= 1 else "")))
            out[i] = [c[2] for c in sorted(cands)[:2]]
        return out

    def _trip_watch(request, t):
        """?w=<token>: the alert you set for this trip (only if it is for this trip)."""
        tok = request.query_params.get("alert", "")
        w = T.db.get(tok) if tok else None
        if w and w["plan_key"] == t.plan.key and w["start_date"] == t.start.isoformat():
            return w
        return None

    def _trip_page(request, q, t, values=None, errors=None, status=200, flash=None):
        if request.query_params.get("from") == "plan":       # built on the map: back goes to the builder, route kept
            back = SP.U("/plan", q, bs=t.plan.start, bc=",".join(t.plan.camps), be=t.plan.end, bt=t.start.isoformat())
        else:
            back = _back(q, t)
        dy = request.query_params.get("dy", "0")
        ctx = dict(T.ctx(), open=request.query_params.get("open", "").split(","), day=int(dy) if dy.isdigit() else 0)
        share = share_url("/trip", q, p=t.plan.key, t=t.start.isoformat())
        w = _trip_watch(request, t)
        state = R.permit_state(t, T.today())
        subs = _subs(t, q.group_size) if state == "watch" or (w and w.get("mode") == "part") else {}
        page = TP.trip_page(T.net, q, t, back_href=back, asof=T.asof(), share_url=share, ctx=ctx, pdf_href=_pdf_href(q, t),
                            watch=w, values=values, errors=errors, subs=subs,
                            flash=flash if flash is not None else TRIP_FLASH.get(request.query_params.get("note", "")))
        return H(SH.with_aside(page, FP.trip_aside(T.net, q, t, back, share)), status)

    @app.get("/trip", response_class=HTMLResponse)
    def trip(request: Request):
        q, info, t = _trip(request)
        if not t:
            return _not_found(q)
        ev(request, "permit_viewed", state=R.permit_state(t, T.today()), plan_key=t.plan.key, start_date=t.start.isoformat(),
           group_size=q.group_size)
        return _trip_page(request, q, t)

    @app.get("/yourtrip", response_class=HTMLResponse)
    def your_trip(request: Request):
        q, info, t = _trip(request)
        if not t:
            return _not_found(q)
        ev(request, "booked", state="book", plan_key=t.plan.key, start_date=t.start.isoformat(), group_size=q.group_size)
        return H(SH.with_aside(FP.your_trip_page(T.net, q, t, _pdf_href(q, t),
                                   share_url("/trip", q, p=t.plan.key, t=t.start.isoformat()), T.ctx()), FP.trip_aside(T.net, q, t)))

    def _pdf_href(q, t):
        return SP.U("/trip.pdf", q, p=t.plan.key, t=t.start.isoformat())

    def _to_trip(request, t, q, **extra):
        keep = {k: v for k, v in request.query_params.items() if k in ("from", "alert", "open")}
        return RedirectResponse(SP.U("/trip", q, p=t.plan.key, t=t.start.isoformat(), **keep, **extra).replace("&amp;", "&") + "#next",
                                status_code=303)

    @app.get("/book", response_class=HTMLResponse)
    def book(request: Request):
        """Old link (alerts, bookmarks): booking lives on the trip page now."""
        q, info, t = _trip(request)
        if not t:
            return _not_found(q)
        ev(request, "book_started", state=R.permit_state(t, T.today()), plan_key=t.plan.key, start_date=t.start.isoformat(),
           group_size=q.group_size)
        return _to_trip(request, t, q)

    @app.get("/alert", response_class=HTMLResponse)
    def alert(request: Request):
        q, info, t = _trip(request)
        if not t:
            return _not_found(q)
        return _to_trip(request, t, q)

    @app.get("/go/recgov")
    def go_recgov(request: Request):
        """Count 'Open Recreation.gov' (anonymous), then go there. Only ever redirects to Recreation.gov."""
        q, info, t = _trip(request)
        link = "https://www.recreation.gov/permits/4675337"
        if t:
            ev(request, "recgov_opened", state="book", plan_key=t.plan.key, start_date=t.start.isoformat(), group_size=q.group_size)
            g = E.detail(T.net, t, q.group_size)["booking_guide"]["link"]
            if g.startswith("https://www.recreation.gov/"):
                link = g
        return RedirectResponse(link, status_code=303)

    @app.get("/trip.pdf")
    def trip_pdf(request: Request):
        q, info, t = _trip(request)
        if not t:
            return Response("Trip not found", status_code=404, media_type="text/plain")
        data = itinerary_pdf(T.net, t, q.group_size, T.avail.current().checked_at, FP.row_label,
                             lambda c: FP.name_of(T.net, c), T.ctx())
        fname = f"TREKK-{E.route_name(t.plan).replace(' ', '-')}-{t.start.isoformat()}.pdf"
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{fname}"'})

    # ================= alerts =================
    def _contacts(form):
        v = dict(sms=form.get("sms") == "1" and FP.CHANNELS["sms"], em=form.get("em") == "1",
                 phone=(form.get("phone") or "").strip()[:40], email=(form.get("email") or "").strip()[:254])
        errors, phone, email = {}, None, None
        if v["sms"]:
            phone = NT.normalize_phone(v["phone"])
            if not phone:
                errors["phone"] = "Enter a 10-digit US mobile number, like (555) 555-0123."
        if v["em"]:
            email = NT.normalize_email(v["email"])
            if not email:
                errors["email"] = "Enter an email address, like you@example.com."
        if not v["sms"] and not v["em"]:
            errors["_"] = ("Turn on text message or email so we can alert you." if FP.CHANNELS["sms"]
                           else "Turn on email so we can alert you.")
        return v, errors, phone, email

    def _client_ip(request):
        fwd = request.headers.get("x-forwarded-for", "")
        return (fwd.split(",")[0].strip() if fwd else "") or (request.client.host if request.client else "")

    @app.post("/watch", response_class=HTMLResponse)
    async def create_watch(request: Request):
        form = await request.form()
        qs = str(form.get("qs") or "")
        q = Query.from_params(dict(parse_qsl(qs.lstrip("?")))) if qs else Query()
        q = Query.from_params({**q.params(), "g": form.get("g") or q.group_size})
        key = str(form.get("p") or "")
        start = None
        with contextlib.suppress(ValueError):
            start = dt.date.fromisoformat(str(form.get("t") or ""))
        info, t = T.svc.trip(key, start, q.group_size) if start else (None, None)
        if not t:
            return _not_found(q)
        back = SP.U("/trip", q, p=t.plan.key, t=t.start.isoformat())
        v, errors, phone, email = _contacts(form)
        v["mode"] = "book" if form.get("mode") in ("book", "part") else "wait"
        ip = _client_ip(request)
        if not errors and (not T.allow("watch:" + ip, 10, 3600) or T.db.recent_by_client(ip) >= 20):
            errors["_"] = "Too many alerts from this device in the last hour. Try again later."
        if not errors and T.db.active_for_contact(phone, email) >= 10:
            errors["_"] = "That phone number or email already has 10 active alerts. Stop one first."
        if not errors and t.start < T.today() + dt.timedelta(days=E.ONLINE_CUTOFF_DAYS):
            errors["_"] = "This trip starts in the next 4 days, so it can only be booked in person (walk-up)."
        kind = "later" if form.get("kind") == "later" else "cancel"
        v["flex"] = "1" if form.get("flex") == "1" else "0"
        if errors:
            return _trip_page(request, q, t, v, errors, 422, flash="")
        full = [i + 1 for i, x in enumerate(t.nights) if x.status != E.OPEN]
        mode = ("any" if (kind == "cancel" and form.get("mode") == "any") else
                "part" if (kind == "cancel" and form.get("mode") in ("book", "part")) else "all")
        watch_nights = full if mode in ("part", "any") else []
        state = dict(ready=(t.status == "open") if mode == "all" else False,
                     statuses=[x.status for x in t.nights], spots=[x.spots for x in t.nights])
        w = T.db.create_watch(plan_key=t.plan.key, start_date=t.start.isoformat(), nights=len(t.plan.camps),
                              group_size=q.group_size, mode=mode, watch_nights=watch_nights, phone=phone, email=email,
                              sms_on=v["sms"], email_on=v["em"], client_ip=ip, search_qs=q.qs(), state=state,
                              kind=kind, flex_days=1 if v["flex"] == "1" else 0)
        ev(request, "alert_set", state=R.permit_state(t, T.today()), kind=kind, plan_key=t.plan.key,
           start_date=t.start.isoformat(), group_size=q.group_size)
        ok, errs = await asyncio.to_thread(A.confirm, T.notifier, T.net, w, t, s.base_url)
        T.db.add_alert(w["id"], "confirm", "Alert set.", ",".join(ok), not errs, "; ".join(errs) or None)
        done = SP.U("/trip", q, p=t.plan.key, t=t.start.isoformat(), alert=w["token"], note="set" if ok else "unsent").replace("&amp;", "&")
        return RedirectResponse(done + "#next", status_code=303)

    def _watch_links(w, q):
        return dict(book=SP.U("/book", q, p=w["plan_key"], t=w["start_date"],
                              part="1" if w["mode"] == "part" else None),
                    trip=SP.U("/trip", q, p=w["plan_key"], t=w["start_date"], alert=w["token"]),
                    contact=f"/watch/{w['token']}/contact", stop=f"/watch/{w['token']}/stop",
                    retention=s.contact_retention_days)

    def _watch_page(w, values=None, errors=None, flash=None, status=200):
        q = Query.from_params(dict(parse_qsl((w["search_qs"] or "").lstrip("?"))))
        q = replace(q, group=w["group_size"])
        info, t = T.svc.trip(w["plan_key"], dt.date.fromisoformat(w["start_date"]), w["group_size"])
        if not t:
            return _not_found(q)
        hist = [dict(when=_when(a["created_at"]), text=a["text"]) for a in T.db.alerts(w["id"])]
        vals = values or dict(sms=bool(w["sms_on"]), em=bool(w["email_on"]),
                              phone=NT.pretty_phone(w["phone"] or ""), email=w["email"] or "")
        return H(SH.with_aside(FP.watching_page(T.net, w, t, hist, T.asof(), s.scrape_interval_min or 30, _pdf_href(q, t),
                                  _watch_links(w, q), vals, errors, flash, ctx=T.ctx()), FP.trip_aside(T.net, q, t)), status)

    def _when(iso):
        try:
            d = dt.datetime.fromisoformat(iso).astimezone(T.tz)
        except ValueError:
            return iso
        day = "Today" if d.date() == T.today() else ("Yesterday" if d.date() == T.today() - dt.timedelta(days=1) else f"{d:%b} {d.day}")
        return f"{day}, {d.strftime('%I:%M %p').lstrip('0')}"

    @app.get("/watch/{token}", response_class=HTMLResponse)
    def watching(token: str, request: Request):
        w = T.db.get(token)
        if not w:
            return H(FP.message_page("Alert not found", "We couldn’t find that alert",
                                     "The link may be incomplete, or the alert was removed.", "/"), 404)
        return _watch_page(w, flash=FLASH.get(request.query_params.get("m", "")))

    @app.post("/watch/{token}/contact", response_class=HTMLResponse)
    async def watching_contact(token: str, request: Request):
        w = T.db.get(token)
        if not w or w["status"] != "active":
            return RedirectResponse(f"/watch/{token}", status_code=303)
        form = await request.form()
        v, errors, phone, email = _contacts(form)
        if errors:
            return _watch_page(w, v, errors, status=422)
        T.db.update_contacts(w["id"], phone=phone, email=email, sms_on=v["sms"], email_on=v["em"])
        return RedirectResponse(f"/watch/{token}?m=saved", status_code=303)

    @app.post("/watch/{token}/stop", response_class=HTMLResponse)
    def watching_stop(token: str):
        w = T.db.get(token)
        if w:
            T.db.end(w["id"], "stopped")
            T.db.add_alert(w["id"], "ended", "You stopped this alert.")
        return RedirectResponse(f"/watch/{token}?m=stopped", status_code=303)

    @app.post("/twilio/inbound")
    async def twilio_inbound(request: Request):
        """Optional Twilio webhook: STOP / UNSUBSCRIBE / CANCEL ends every alert for that number."""
        form = await request.form()
        if s.twilio_token and not _twilio_valid(s.twilio_token, s.base_url + "/twilio/inbound", dict(form),
                                                request.headers.get("X-Twilio-Signature", "")):
            return Response(status_code=403)
        body = str(form.get("Body") or "").strip().upper()
        if body in ("STOP", "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT"):
            phone = NT.normalize_phone(str(form.get("From") or ""))
            if phone:
                T.db.stop_by_phone(phone)
        if body in ("HELP", "INFO"):
            msg = escape(f"TREKK trip alerts. Manage them with the link in your alert, or {s.base_url}. "
                         f"Reply STOP to stop. Msg & data rates may apply.")
            return Response(f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{msg}</Message></Response>',
                            media_type="application/xml")
        return Response('<?xml version="1.0" encoding="UTF-8"?><Response></Response>', media_type="application/xml")

    # ================= privacy + terms (also what Twilio's toll-free verification asks for) =================
    def _who():
        return escape(s.contact_email) if s.contact_email else "the email address on this site"

    @app.get("/privacy", response_class=HTMLResponse)
    def privacy():
        p = lambda t: f'<p style="margin: 0 0 12px">{t}</p>'
        body = (p("TREKK has no accounts. We don’t sell or share your information.")
                + p("<b>Alerts.</b> When you turn on an alert we keep the trip, your group size, and the phone number "
                    "and/or email you give us. We use them only to send that trip’s alerts. Mobile numbers and opt-in "
                    "consent are never shared with third parties or affiliates for marketing.")
                + p(f"<b>How long.</b> Your phone number and email are erased {s.contact_retention_days} days after the alert "
                    "ends (you stop it, the trip date passes, or online booking closes).")
                + p("<b>Who sends them.</b> Texts go through Twilio and emails through our email provider, only to deliver "
                    "your alerts.")
                + p("<b>Usage counts.</b> We count anonymous steps (for example, that a trip page was viewed) to improve "
                    "TREKK. They hold no name, phone number or email.")
                + p(f"<b>Stop or delete.</b> Use the link in any alert, reply STOP to a text, or write to {_who()}."))
        return H(FP.message_page("Privacy", "Privacy", body, "/", "Back to TREKK"))

    @app.get("/terms", response_class=HTMLResponse)
    def terms():
        p = lambda t: f'<p style="margin: 0 0 12px">{t}</p>'
        body = (p("TREKK helps you plan a Grand Canyon backpacking trip and tells you when campsites open. It is free.")
                + p("<b>Not a reservation.</b> TREKK never books for you. Permits are issued only by the National Park "
                    "Service through Recreation.gov, which has the final say on availability, prices and rules. Spots "
                    "can be taken before you book.")
                + p("<b>Text alerts.</b> By turning on text alerts you agree to receive up to a few automated messages "
                    "about the trip you chose (a confirmation, openings, reminders). Msg &amp; data rates may apply. "
                    "Reply STOP to stop, HELP for help. Carriers aren’t liable for delayed or undelivered messages.")
                + p("<b>Your safety.</b> Check trail closures, water and weather with the National Park Service before "
                    "you go, and make sure the trip fits your experience. TREKK’s information can be out of date.")
                + p(f"<b>Contact.</b> {_who()}."))
        return H(FP.message_page("Terms", "Terms", body, "/", "Back to TREKK"))

    # ================= hiker water reports =================
    @app.get("/water", response_class=HTMLResponse)
    def water_page(request: Request):
        q, info, t = _trip(request)
        if not t:
            return _not_found(q)
        done = request.query_params.get("m") == "thanks"
        return H(FP.water_report_page(T.net, q, t, T.ctx(), done))

    @app.post("/water", response_class=HTMLResponse)
    async def water_report(request: Request):
        form = await request.form()
        place = str(form.get("c") or "")
        status_ = str(form.get("s") or "")
        back = str(form.get("back") or "/")
        if not back.startswith("/") or back.startswith("//"):
            back = "/"
        if place not in T.net.places or status_ not in ("flowing", "low", "dry"):
            return RedirectResponse(back, status_code=303)
        ip = _client_ip(request)
        if T.allow("water:" + ip, 20, 3600) and T.db.water_reports_by_client(ip) < 40:
            seen = T.today()
            with contextlib.suppress(ValueError):
                d = dt.date.fromisoformat(str(form.get("d") or ""))
                if T.today() - dt.timedelta(days=30) <= d <= T.today():
                    seen = d
            T.db.add_water_report(place, status_, seen.isoformat(), ip)
        sep = "&" if "?" in back else "?"
        return RedirectResponse(f"{back}{sep}m=thanks#water", status_code=303)

    # ================= admin: trail conditions =================
    def _admin_ok(request, form=None):
        tok = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        tok = tok or request.query_params.get("token", "") or (str(form.get("token") or "") if form else "")
        return bool(s.admin_token) and tok == s.admin_token

    @app.get("/admin/funnel", response_class=HTMLResponse)
    def admin_funnel(request: Request):
        if not _admin_ok(request):
            return H(FP.message_page("Admin", "Admin only", "Add ?token=YOUR_ADMIN_TOKEN to the address (TREKK_ADMIN_TOKEN).", "/"), 401)
        since = request.query_params.get("since", "")
        return H(FP.admin_funnel_page(T.db.funnel(since), since))

    @app.get("/admin/conditions", response_class=HTMLResponse)
    def admin_conditions(request: Request):
        if not _admin_ok(request):
            return H(FP.message_page("Admin", "Admin only", "Add ?token=YOUR_ADMIN_TOKEN to the address (TREKK_ADMIN_TOKEN).", "/"), 401)
        return H(FP.admin_conditions_page(T.cond.current, T.last_conditions, request.query_params.get("token", "")))

    @app.post("/admin/conditions/decide")
    async def admin_decide(request: Request):
        form = await request.form()
        if not _admin_ok(request, form):
            return JSONResponse(dict(error="unauthorized"), status_code=401)
        action = str(form.get("action") or "")
        if action in ("ignore", "apply", "clear"):
            T.cond.decide(str(form.get("id") or ""), action, str(form.get("codes") or ""))
        return RedirectResponse(f"/admin/conditions?token={quote(str(form.get('token') or ''))}", status_code=303)

    @app.post("/admin/conditions/refresh")
    async def admin_conditions_refresh(request: Request):
        form = await request.form()
        if not _admin_ok(request, form):
            return JSONResponse(dict(error="unauthorized"), status_code=401)
        r = await T.run_conditions()
        if form.get("token"):
            return RedirectResponse(f"/admin/conditions?token={quote(str(form.get('token')))}", status_code=303)
        return JSONResponse(r)

    # ================= ops =================
    @app.get("/healthz")
    def healthz():
        av = T.avail.current()
        c = T.cond.current
        snap = T.avail.snapshot
        quick = dict(snap.log).get("Last quick check") if snap else None
        return JSONResponse(dict(ok=True, stale=T.stale(), availability_checked_at=av.checked_at, last_quick_check=quick,
                                 last_scrape=T.last_scrape, last_quick=T.last_hot,
                                 scrape_every_min=s.scrape_interval_min, quick_every_min=s.hot_interval_min,
                                 watching=len(T.hot_jobs()),
                                 conditions_checked_at=c.checked_at, conditions_seeded=c.seeded,
                                 conditions_unclear=len(c.unclear()), last_conditions=T.last_conditions,
                                 email=T.notifier.email_ready, email_via=T.notifier.email_via, sms=T.notifier.sms_ready))

    def _bearer_ok(request):
        """Header only (Authorization: Bearer <TREKK_ADMIN_TOKEN>), for the scripted admin calls."""
        return bool(s.admin_token) and secrets.compare_digest(request.headers.get("authorization", ""), f"Bearer {s.admin_token}")

    @app.post("/admin/scrape")
    async def admin_scrape(request: Request):
        if not _bearer_ok(request):
            return JSONResponse(dict(error="unauthorized"), status_code=401)
        return JSONResponse(await T.run_scrape(hot=request.query_params.get("quick") == "1"))

    @app.post("/admin/test-alert")
    async def admin_test_alert(request: Request):
        """Send one test text and/or email, to check the Twilio / email settings after deploying."""
        if not _bearer_ok(request):
            return JSONResponse(dict(error="unauthorized"), status_code=401)
        body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
        phone, email = NT.normalize_phone(body.get("phone", "")), NT.normalize_email(body.get("email", ""))
        if not phone and not email:
            return JSONResponse(dict(error="send {\"phone\": \"...\"} and/or {\"email\": \"...\"}"), status_code=400)
        w = dict(phone=phone, email=email, sms_on=bool(phone), email_on=bool(email))
        ok, errs = await asyncio.to_thread(T.notifier.send, w, "TREKK test alert",
                                           "TREKK: test alert. Texts work.", "TREKK test alert: email works.")
        return JSONResponse(dict(delivered=ok, errors=errs, email_via=T.notifier.email_via, sms_ready=T.notifier.sms_ready))

    @app.get("/api/search")
    def api_search(request: Request):
        q = Q(request)
        res = T.svc.results(q)
        return JSONResponse(dict(checked_at=T.avail.current().checked_at, query=q.params(),
                                 routes=len(res), ways=sum(r["ways"] for r in res), trips=sum(r["dated"] for r in res),
                                 results=[dict(id=r["id"], name=r["name"], ways=r["ways"], trips=r["dated"],
                                               best=f'{r["best"]["agg"].info.plan.key}@{r["best"]["start"]}',
                                               best_status=r["best"]["status"], fewest_spots=r["best"]["fewest"])
                                          for r in res]))

    @app.exception_handler(404)
    async def not_found(request, exc):
        return H(FP.message_page("Not found", "Page not found", "That page doesn’t exist.", "/"), 404)

    return app


def _twilio_valid(token, url, params, signature) -> bool:
    import base64
    import hashlib
    import hmac
    data = url + "".join(k + str(params[k]) for k in sorted(params))
    mac = base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(mac, signature or "")
