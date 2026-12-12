"""The workbook writer reproduces the original scraper's workbook exactly, and the JSON cache is lossless."""
import json

import openpyxl

from conftest import ROOT
from trekk import availability as A
from trekk import engine as E


def _rows(wb, sheet):
    return [tuple(r) for r in wb[sheet].iter_rows(values_only=True)]


def test_workbook_round_trip_is_exact(tmp_path, seed_snapshot):
    out = tmp_path / "out.xlsx"
    A.write_workbook(seed_snapshot, out)
    orig = openpyxl.load_workbook(ROOT / "data" / "grand_canyon_availability.xlsx")
    new = openpyxl.load_workbook(out)
    for sheet in ("Availability", "Raw", "Run Log"):
        assert _rows(orig, sheet) == _rows(new, sheet), sheet
    for ra, rb in zip(orig["Availability"].iter_rows(), new["Availability"].iter_rows()):
        for a, b in zip(ra, rb):
            assert a.fill.fgColor.rgb == b.fill.fgColor.rgb and bool(a.font.b) == bool(b.font.b), a.coordinate


def test_json_cache_is_lossless(seed_snapshot):
    back = A.Snapshot.from_json(json.loads(json.dumps(seed_snapshot.to_json())))
    assert back.rows == seed_snapshot.rows
    assert list(back.divisions) == list(seed_snapshot.divisions)
    assert back.log == seed_snapshot.log


def test_engine_view_matches_original_loader(seed_snapshot):
    ref = E.load_availability(ROOT / "data" / "grand_canyon_availability.xlsx")
    mine = seed_snapshot.to_engine()
    assert mine.cells == ref.cells
    assert mine.checked_at == ref.checked_at == "2026-11-17 13:06:47"


def test_grid_codes():
    r = lambda **k: A.Row("1", None, **{**dict(groups_total=3, groups_left=2, people_total=18, people_left=9,
                                              walkup=False, hidden=False, season="Low"), **k})
    assert A.grid_value(None) == (None, "blank")
    assert A.grid_value(r(hidden=True)) == (None, "blank")
    assert A.grid_value(r(walkup=True)) == ("W", "walkup")
    assert A.grid_value(r(groups_total=0)) == ("-", "closed")
    assert A.grid_value(r(groups_left=0)) == (0, "full")
    assert A.grid_value(r(people_left=0)) == (0, "full")
    assert A.grid_value(r()) == (2, "open")
