"""Availability scraper for the Grand Canyon backcountry permit (Recreation.gov permit 4675337).

What changed from the original scraper (39 min for 1,085 requests, one at a time):
  * async HTTP with a small pool of connections (HTTP keep-alive) and a few requests in flight at once;
  * a global rate limit (default 4 requests/second) so the load on Recreation.gov stays modest;
  * scope "app" (default) only fetches the divisions the app can use (the 16 South Rim campsites,
    about 29 divisions = ~200 requests, about a minute) - scope "all" fetches every division like before;
  * months that are not released yet come back empty and are skipped;
  * retries with exponential back-off on timeouts, 429 and 5xx, honouring Retry-After;
  * if a request still fails, the previous scrape's numbers for that division and month are kept
    (and the failure is written in the Run Log), so one hiccup never wipes data.

The endpoint (checked with a single request on Nov 18 2026):
  GET https://www.recreation.gov/api/permititinerary/4675337/division/{division_id}/availability/month?month=M&year=YYYY
  -> payload.quota_type_maps.ConstantQuotaUsageDaily[date] = {total, remaining, show_walkup, is_hidden, season_type}
     payload.quota_type_maps.QuotaUsageByMemberDaily[date] = same keys, counting people
Output: the same workbook (Availability / Raw / Run Log) plus the JSON cache the app reads.

Please read Recreation.gov's terms before running this: keep the rate low, identify yourself in the
User-Agent (TREKK_CONTACT_EMAIL), and ask Recreation One Stop for permission / an official feed.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import random
import time
from collections import Counter
from zoneinfo import ZoneInfo

import httpx

from .availability import Row, Snapshot

log = logging.getLogger("trekk.scraper")
URL = "https://www.recreation.gov/api/permititinerary/{permit}/division/{division}/availability/month"


class RateLimiter:
    """At most `rate` request starts per second across all workers."""

    def __init__(self, rate: float):
        self.interval = 1.0 / rate if rate > 0 else 0.0
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self):
        async with self._lock:
            now = time.monotonic()
            delay = self._next - now
            self._next = max(now, self._next) + self.interval
        if delay > 0:
            await asyncio.sleep(delay)


def months_in(start: dt.date, end: dt.date):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)


def add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    import calendar
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def parse_month(payload: dict, division_id: str, lo: dt.date, hi: dt.date) -> list:
    """Rows for one division-month response, limited to the date window [lo, hi]."""
    maps = ((payload or {}).get("payload") or {}).get("quota_type_maps") or {}
    g, p = maps.get("ConstantQuotaUsageDaily") or {}, maps.get("QuotaUsageByMemberDaily") or {}
    rows = []
    for ds in sorted(set(g) | set(p)):
        try:
            d = dt.date.fromisoformat(ds[:10])
        except ValueError:
            continue
        if not lo <= d <= hi:
            continue
        a, b = g.get(ds), p.get(ds)
        base = a or b
        rows.append(Row(
            division_id=division_id, date=d,
            groups_total=int((a or {}).get("total") or 0), groups_left=int((a or {}).get("remaining") or 0),
            people_total=int((b or {}).get("total") or 0), people_left=int((b or {}).get("remaining") or 0),
            walkup=bool(base.get("show_walkup")), hidden=bool(base.get("is_hidden")), season=base.get("season_type") or "Low",
            p_walkup=bool((b or base).get("show_walkup")), p_hidden=bool((b or base).get("is_hidden")),
            p_season=(b or base).get("season_type") or "Low"))
    return rows


def division_meta(net, previous: Snapshot | None):
    """Site/Zone, Area and Group type for every division (from the last workbook, else from the network)."""
    meta = dict(previous.divisions) if previous else {}
    for did, d in net.divisions.items():
        if did not in meta:
            name = d["division_name"] or ""
            area = name.split(" - ", 1)[1] if " - " in name else name
            meta[did] = dict(site=d["place_code"], area=area, group_type=d["group_type"])
    return meta


def pick_divisions(net, scope: str, camps, previous: Snapshot | None):
    if scope == "all":
        ids = list(previous.divisions) if previous else []
        ids += [d for d, x in net.divisions.items() if x["use_in_app"] and d not in ids]
        return ids
    return [d for d, x in net.divisions.items() if x["use_in_app"] and x["place_code"] in set(camps)]


async def scrape(net, *, permit_id="4675337", scope="app", camps=(), months_ahead=7, concurrency=4, rate=4.0,
                 previous: Snapshot | None = None, user_agent="TREKK", timeout=20.0, retries=5,
                 tz="America/Phoenix", transport=None, today: dt.date | None = None, only=None) -> Snapshot:
    """Full sweep: every division x every month in the window.
    only={(division_id, year, month), ...}: a quick check of just those; everything else is kept from `previous`."""
    zone = ZoneInfo(tz)
    started = dt.datetime.now(zone)
    today = today or started.date()
    hi = add_months(today, months_ahead - 1)                      # same window as before: today -> +6 months
    divisions = pick_divisions(net, scope, camps, previous)
    jobs = [(d, y, m) for d in divisions for y, m in months_in(today, hi)]
    if only is not None:
        jobs = [j for j in jobs if j in set(only)]
    limiter = RateLimiter(rate)
    queue: asyncio.Queue = asyncio.Queue()
    for j in jobs:
        queue.put_nowait(j)
    results, failures = {}, {}
    codes, times, retried = Counter(), [], 0

    headers = {"User-Agent": user_agent, "Accept": "application/json"}
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(timeout, connect=10.0), limits=limits,
                                 http2=False, transport=transport, follow_redirects=True) as client:

        async def worker():
            nonlocal retried
            while True:
                try:
                    did, y, m = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                url = URL.format(permit=permit_id, division=did)
                last_err = None
                for attempt in range(retries):
                    await limiter.wait()
                    t0 = time.monotonic()
                    try:
                        r = await client.get(url, params={"month": m, "year": y})
                        times.append(time.monotonic() - t0)
                        codes[r.status_code] += 1
                        if r.status_code == 200:
                            results[(did, y, m)] = parse_month(r.json(), did, today, hi)
                            last_err = None
                            break
                        last_err = f"HTTP {r.status_code}"
                        if r.status_code not in (408, 425, 429) and r.status_code < 500:
                            break                                # 4xx other than throttling: don't retry
                        wait = _retry_after(r) or min(60.0, 2 ** attempt + random.random())
                    except (httpx.TimeoutException, httpx.TransportError, ValueError) as e:
                        times.append(time.monotonic() - t0)
                        last_err = type(e).__name__
                        wait = min(60.0, 2 ** attempt + random.random())
                    if attempt < retries - 1:
                        retried += 1
                        await asyncio.sleep(wait)
                if last_err:
                    failures[(did, y, m)] = last_err
                    log.warning("scrape failed %s %04d-%02d: %s", did, y, m, last_err)

        await asyncio.gather(*(worker() for _ in range(max(1, concurrency))))

    # keep the previous numbers for any division-month that failed
    rows = [r for v in results.values() for r in v]
    if only is not None and previous:                            # quick check: swap in just what we fetched
        done = set(results)
        rows += [r for r in previous.rows if (r.division_id, r.date.year, r.date.month) not in done and today <= r.date]
        snap = Snapshot(rows=rows, divisions=dict(previous.divisions),
                        log=[(k, v) for k, v in previous.log if k not in ("Last quick check", "Quick check requests")]
                        + [("Last quick check", dt.datetime.now(zone).strftime("%Y-%m-%d %H:%M:%S")),
                           ("Quick check requests", f"{sum(codes.values())} ({len(done)} of {len(jobs)} ok)")])
        snap.failures = failures
        return snap
    if previous and failures:
        failed = {(did, y, m) for did, y, m in failures}
        rows += [r for r in previous.rows if (r.division_id, r.date.year, r.date.month) in failed and today <= r.date <= hi]

    finished = dt.datetime.now(zone)
    secs = int((finished - started).total_seconds())
    meta = division_meta(net, previous)
    order = [d for d in (list(previous.divisions) if previous else []) if d in divisions]
    order += [d for d in divisions if d not in order]
    log_rows = [
        ("Started", started.strftime("%Y-%m-%d %H:%M:%S")),
        ("Finished", finished.strftime("%Y-%m-%d %H:%M:%S")),
        ("Duration", f"{secs // 60} min {secs % 60} s"),
        ("Permit", f"{permit_id} (Grand Canyon backcountry)"),
        ("Scope", scope),
        ("Date range", f"{today.isoformat()} -> {hi.isoformat()}"),
        ("Camp areas", len(divisions)),
        ("Requests", sum(codes.values())),
        ("Fetch mode", f"async ({concurrency} at a time, {rate:g}/s max)"),
        ("Avg response time", f"{(sum(times) / len(times)) if times else 0:.2f} s"),
        ("Slowest response", f"{max(times) if times else 0:.2f} s"),
        ("HTTP codes", ", ".join(f"{k}: {v}" for k, v in sorted(codes.items())) or "none"),
        ("Retries (429/5xx)", retried),
        ("Errors", "none" if not failures else f"{len(failures)} division-months kept from the last run: "
                                                + "; ".join(f"{d} {y}-{m:02d} {e}" for (d, y, m), e in list(failures.items())[:20])),
    ]
    snap = Snapshot(rows=rows, divisions={d: meta[d] for d in order}, log=log_rows)
    snap.failures = failures
    return snap


def _retry_after(r) -> float | None:
    v = r.headers.get("Retry-After")
    if not v:
        return None
    try:
        return min(300.0, float(v))
    except ValueError:
        return None
