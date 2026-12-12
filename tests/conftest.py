import datetime as dt
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TODAY = dt.date(2026, 11, 18)          # the day the seed availability was checked (+1)
WIREFRAME = dict(wm="months", m="2026-11,2026-12,2027-01", lm="exact", n="3", g="2", d="Moderate")


@pytest.fixture(scope="session")
def net():
    from trekk import engine as E
    return E.load_network(ROOT / "data" / "grand_canyon_network.xlsx")


@pytest.fixture(scope="session")
def seed_snapshot():
    from trekk.availability import read_workbook
    return read_workbook(ROOT / "data" / "grand_canyon_availability.xlsx")


@pytest.fixture
def settings(tmp_path):
    """The original MVP scope (4 trailheads, 16 campsites) with no closures, so the wireframe's numbers hold."""
    from trekk.config import Settings
    from trekk import engine as E
    from trekk.ui import geo
    return Settings(state_dir=tmp_path, scrape_interval_min=0, base_url="https://trekk.test",
                    trailheads=tuple(E.MVP_TRAILHEADS), camps=tuple(geo.CAMPS),
                    conditions_seed_path=None, conditions_interval_min=0)


@pytest.fixture
def park_settings(tmp_path):
    """The real default: the whole park, with the seeded NPS conditions."""
    from trekk.config import Settings
    return Settings(state_dir=tmp_path, scrape_interval_min=0, base_url="https://trekk.test",
                    conditions_interval_min=0, admin_token="test-admin")


@pytest.fixture
def store(tmp_path, seed_snapshot):
    from trekk.availability import AvailabilityStore, write_json
    write_json(seed_snapshot, tmp_path / "availability.json")
    return AvailabilityStore(tmp_path / "availability.json", tmp_path / "a.xlsx", ROOT / "data" / "grand_canyon_availability.xlsx")


@pytest.fixture
def svc(net, store):
    from trekk.search import SearchService
    from trekk.ui import geo
    from trekk import engine as E
    return SearchService(net, store, E.MVP_TRAILHEADS, geo.CAMPS, False, lambda: TODAY)


def _client(settings, monkeypatch, seed_snapshot):
    from fastapi.testclient import TestClient
    from trekk import web
    from trekk.availability import write_json
    write_json(seed_snapshot, settings.availability_json)
    monkeypatch.setattr(web.Trekk, "today", lambda self: TODAY)
    application = web.create_app(settings)
    return TestClient(application), application


@pytest.fixture
def app(settings, monkeypatch, seed_snapshot):
    c, application = _client(settings, monkeypatch, seed_snapshot)
    with c:
        c.trekk = application.state.trekk
        yield c


@pytest.fixture
def park(park_settings, monkeypatch, seed_snapshot):
    c, application = _client(park_settings, monkeypatch, seed_snapshot)
    with c:
        c.trekk = application.state.trekk
        yield c
