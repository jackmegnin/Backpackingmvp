"""Closures and water are read from NPS text, never hard-coded."""
import asyncio
import datetime as dt
import json

import httpx
import pytest

from conftest import ROOT
from trekk import conditions as CN

PAGE = """<html><body><nav>menu Trail closed sign</nav>
<h1>Key Hiking Messages</h1><p>Last updated: November 13, 2026</p>
<h2>Trail and Bridge Status</h2>
<p><strong>Open:</strong></p>
<ul><li>South Kaibab Trail, trailhead to Black Bridge: open.</li>
<li>Tonto Trail between Tip-Off and Havasupai Gardens: open.</li></ul>
<p><strong>Closed:</strong></p>
<ul><li>Black Bridge and Silver Bridge over the Colorado River: closed due to flash flood hazards.</li>
<li>Bright Angel Trail between Mile-and-a-Half Resthouse and Havasupai Gardens: closed to stock use while trail damage is repaired.</li></ul>
<h2>Campground and Area Closures</h2>
<ul><li>Phantom Ranch, including Bright Angel Campground: entirely closed due to flash flood hazards.</li>
<li>North Kaibab Trail, from the trailhead to Phantom Ranch, including Cottonwood Campground: entirely closed.</li>
<li>Hermit Trail closed through December 4 for rockfall repair.</li>
<li>Zorblat Canyon is closed until further notice.</li></ul>
<h2>Water Station Status</h2>
<p>On:</p><ul><li>Bright Angel Trailhead: potable water available.</li></ul>
<p>Off:</p><ul><li>Havasupai Gardens (formerly Indian Garden): water off to conserve water.</li></ul>
<script>var closed = 1;</script></body></html>"""


@pytest.fixture(scope="module")
def rules(net):
    return CN.Rules(net, CN.Gazetteer(net))


def classify(rules, items, today=dt.date(2026, 11, 18)):
    return [rules.classify("nps_key_messages", sec, sub, t, today) for sec, sub, t in items]


def test_page_is_split_into_statements():
    pd, items = CN.key_messages_items(PAGE, dt.date(2026, 11, 18))
    assert pd == dt.date(2026, 11, 13)
    texts = [t for _, _, t in items]
    assert "menu Trail closed sign" not in texts and not any("var closed" in t for t in texts)   # nav / scripts skipped
    assert ("Trail and Bridge Status", "closed", "Black Bridge and Silver Bridge over the Colorado River: closed due to flash flood hazards.") in items
    assert any(sec == "Water Station Status" and sub == "off" for sec, sub, _ in items)


def test_closures_are_mapped_onto_the_network(rules):
    _, items = CN.key_messages_items(PAGE, dt.date(2026, 11, 18))
    by = {s.text[:20]: s for s in classify(rules, items)}
    bridges = by["Black Bridge and Sil"]
    assert bridges.kind == "closure" and bridges.effect == "applied"
    assert set(bridges.steps) == {"WP-TIPOFF>CBG", "WP-RRH>CBG"}
    assert by["Phantom Ranch, inclu"].nodes == ["CBG"]
    nk = by["North Kaibab Trail, "]
    assert {"CBG", "CCG"} <= set(nk.nodes) and "TH-NK>WP-SUPAI" in nk.steps
    assert by["Bright Angel Trail b"].kind == "stock" and by["Bright Angel Trail b"].effect == "none"
    assert by["South Kaibab Trail, "].kind == "open" and not by["South Kaibab Trail, "].steps
    hermit = by["Hermit Trail closed "]
    assert hermit.effect == "applied" and hermit.until == "2026-12-04" and hermit.steps     # whole trail, with an end date
    assert by["Zorblat Canyon is cl"].effect == "unclear"                                     # unknown name: not applied
    water = [s for s in classify(rules, items) if s.kind == "water"]
    assert {k: v for s in water for k, v in s.water.items()} == {"TH-BA": "on", "CIG": "off"}


def test_closure_dates(net, tmp_path):
    store = CN.ConditionsStore(net, tmp_path / "c.json", None)
    _, items = CN.key_messages_items(PAGE, dt.date(2026, 11, 18))
    store.update({"nps_key_messages": dict(ok=True, items=items, page_date="2026-11-13")}, "2026-11-18T09:00:00-07:00")
    hermit_steps = next(s for s in store.current.statements if s.text.startswith("Hermit Trail")).steps
    a, b = hermit_steps[0].split(">")
    assert frozenset((a, b)) in store.current.blocked(dt.date(2026, 12, 4))[1]
    assert frozenset((a, b)) not in store.current.blocked(dt.date(2026, 12, 5))[1]          # after "through December 4"


def test_failed_check_keeps_last_good_and_reports(net, tmp_path):
    store = CN.ConditionsStore(net, tmp_path / "c.json", None)
    _, items = CN.key_messages_items(PAGE, dt.date(2026, 11, 18))
    new_unclear, failed = store.update({"nps_key_messages": dict(ok=True, items=items, page_date="2026-11-13")}, "t1")
    assert [s.text for s in new_unclear] == ["Zorblat Canyon is closed until further notice."] and failed == []
    before = store.current.blocked()[0]
    new_unclear, failed = store.update({"nps_key_messages": dict(ok=False, error="timeout")}, "t2")
    assert failed == ["nps_key_messages"] and new_unclear == []
    assert store.current.blocked()[0] == before and store.current.checked_at == "t1"          # never assume open
    assert store.current.sources["nps_key_messages"]["ok"] is False
    again = CN.ConditionsStore(net, tmp_path / "c.json", None)                               # survives a restart
    assert again.current.blocked()[0] == before


def test_seed_file_is_only_source_text():
    seed = json.loads((ROOT / "data" / "conditions_seed.json").read_text())
    assert seed["seeded"] and set(seed) >= {"raw", "sources", "checked_at"}
    assert "statements" not in seed                                    # decisions are made by the rules, not stored


def test_fetch_uses_page_and_api(net):
    def handler(request):
        if request.url.host == "www.nps.gov":
            return httpx.Response(200, text=PAGE)
        assert request.url.params["parkCode"] == "grca" and request.url.params["api_key"] == "k"
        return httpx.Response(200, json={"data": [{"title": "Clear Creek Trail closed", "description": "<p>Closed for repairs.</p>",
                                                   "category": "Park Closure"}]})
    out = asyncio.run(CN.fetch_all("k", transport=httpx.MockTransport(handler), today=dt.date(2026, 11, 18)))
    assert out["nps_key_messages"]["ok"] and out["nps_key_messages"]["page_date"] == "2026-11-13"
    assert out["nps_alerts"]["items"] == [("Park Closure", "", "Clear Creek Trail closed. Closed for repairs.")]
    bad = asyncio.run(CN.fetch_all("", transport=httpx.MockTransport(lambda r: httpx.Response(503)), today=dt.date(2026, 11, 18)))
    assert bad["nps_key_messages"]["ok"] is False and "nps_alerts" not in bad              # no key: API not called
