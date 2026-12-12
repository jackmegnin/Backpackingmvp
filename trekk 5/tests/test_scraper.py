"""Scraper: parses Recreation.gov's month response, retries politely, keeps old data when a request fails."""
import asyncio
import datetime as dt
import json
from pathlib import Path

import httpx

from trekk import scraper as S

FIX = Path(__file__).parent / "fixtures"
RELEASED = json.loads((FIX / "month_released.json").read_text())
UNRELEASED = json.loads((FIX / "month_unreleased.json").read_text())


def test_parse_month():
    rows = S.parse_month(RELEASED, "4675337142", dt.date(2026, 12, 1), dt.date(2026, 12, 31))
    by = {r.date.day: r for r in rows}
    assert len(rows) == 5
    assert (by[15].groups_total, by[15].groups_left, by[15].people_total, by[15].people_left) == (3, 3, 18, 18)
    assert (by[19].groups_left, by[19].people_left) == (0, 8)
    assert not by[1].walkup and by[1].season == "Low"
    assert S.parse_month(UNRELEASED, "x", dt.date(2027, 5, 1), dt.date(2027, 5, 31)) == []
    # dates outside the window are dropped
    assert len(S.parse_month(RELEASED, "x", dt.date(2026, 12, 10), dt.date(2026, 12, 20))) == 2


def test_months_window():
    assert list(S.months_in(dt.date(2026, 11, 18), dt.date(2027, 5, 18)))[0] == (2026, 11)
    assert len(list(S.months_in(dt.date(2026, 11, 18), S.add_months(dt.date(2026, 11, 18), 6)))) == 7
    assert S.add_months(dt.date(2026, 8, 31), 6) == dt.date(2027, 2, 28)


def test_scrape_with_retries_and_fallback(net, seed_snapshot):
    calls = {}

    def handler(request: httpx.Request):
        div = request.url.path.split("/")[-3]
        m = int(request.url.params["month"])
        key = (div, m)
        calls[key] = calls.get(key, 0) + 1
        if div == "4675337142" and m == 12 and calls[key] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})          # throttled once, then fine
        if div == "4675337143" and m == 12:
            return httpx.Response(503)                                        # keeps failing
        return httpx.Response(200, json=RELEASED if m == 12 else UNRELEASED)

    snap = asyncio.run(S.scrape(net, scope="app", camps=("BM7", "BL7"), months_ahead=2, concurrency=3, rate=1000,
                                previous=seed_snapshot, transport=httpx.MockTransport(handler), retries=3,
                                today=dt.date(2026, 11, 18)))
    log = dict(snap.log)
    assert log["Scope"] == "app" and log["Date range"] == "2026-11-18 -> 2026-12-18"
    assert calls[("4675337142", 12)] == 2                                       # retried after the 429
    assert ("4675337143", 2026, 12) in snap.failures and calls[("4675337143", 12)] == 3
    bm7 = {r.date: r for r in snap.rows if r.division_id == "4675337142"}
    assert bm7[dt.date(2026, 12, 15)].groups_left == 3
    assert dt.date(2026, 12, 19) not in bm7                                     # outside the 2-month window
    old = {(r.division_id, r.date) for r in seed_snapshot.rows if r.division_id == "4675337143"
           and dt.date(2026, 12, 1) <= r.date <= dt.date(2026, 12, 18)}
    kept = {(r.division_id, r.date) for r in snap.rows if r.division_id == "4675337143"}
    assert old and old <= kept                                                  # previous data kept for the failure
    assert "kept from the last run" in log["Errors"]
    assert list(snap.divisions)[:1] == [d for d in seed_snapshot.divisions if d in snap.divisions][:1]


def test_rate_limiter_spaces_requests():
    async def run():
        rl = S.RateLimiter(20)
        t = asyncio.get_running_loop().time()
        for _ in range(5):
            await rl.wait()
        return asyncio.get_running_loop().time() - t
    assert asyncio.run(run()) >= 0.19
