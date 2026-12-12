"""The scheduled scrape swaps in new data, checks alerts, and refuses a scrape that mostly failed."""
import asyncio
import dataclasses

from trekk import scraper


def test_run_scrape_replaces_data(app, monkeypatch, seed_snapshot):
    T = app.trekk
    newer = dataclasses.replace(seed_snapshot, log=[(k, "2026-11-18 09:00:00" if k == "Finished" else v)
                                                    for k, v in seed_snapshot.log])
    newer.failures = {}

    async def fake_scrape(*a, **k):
        return newer
    monkeypatch.setattr(scraper, "scrape", fake_scrape)
    res = asyncio.run(T.run_scrape())
    assert res["status"] == "ok" and res["alerts"]["checked"] == 0
    assert T.avail.current().checked_at == "2026-11-18 09:00:00"
    assert (T.s.state_dir / "grand_canyon_availability.xlsx").exists()
    assert "spots as of Nov 18, 9:00 AM" in app.get("/results?g=2").text


def test_run_scrape_rejects_mostly_failed(app, monkeypatch, seed_snapshot):
    T = app.trekk
    bad = dataclasses.replace(seed_snapshot, rows=[], log=[("Camp areas", 29)])
    bad.failures = {("x", 2026, m): "HTTP 503" for m in range(1, 13)}

    async def fake_scrape(*a, **k):
        return bad
    monkeypatch.setattr(scraper, "scrape", fake_scrape)
    before = T.avail.current().checked_at
    assert asyncio.run(T.run_scrape())["status"] == "failed"
    assert T.avail.current().checked_at == before


def test_admin_scrape_needs_token(app):
    assert app.post("/admin/scrape").status_code == 401
