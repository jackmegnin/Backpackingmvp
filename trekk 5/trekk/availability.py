"""Availability data: read and write the workbook format the original scraper produced, plus a fast JSON cache.

Workbook format (unchanged from the original scraper):
  * Availability  one row per division, one column per date. number = spots (groups) left, W = walk-up only,
                  0 = full, '-' = closed / not offered online (total is 0), blank = not released yet.
  * Raw           one row per division x date x quota type:
                  Division ID, Site/Zone, Area, Group type, Date, Quota type, Total, Remaining, Show walk-up, Hidden, Season
  * Run Log       key / value rows (Started, Finished, Duration, Permit, Scope, Date range, Camp areas, Requests, ...)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from . import engine

GROUPS = "Groups (ConstantQuotaUsageDaily)"
PEOPLE = "People (QuotaUsageByMemberDaily)"
RAW_HEAD = ["Division ID", "Site/Zone", "Area", "Group type", "Date", "Quota type", "Total", "Remaining",
            "Show walk-up", "Hidden", "Season"]
LEGEND = ("number = spots left   W = walk-up only   0 = full   - (dark grey) = closed / not offered online "
          "(total is 0)   blank = not released yet")


@dataclass
class Row:
    """One division on one date (both quota types)."""
    division_id: str
    date: dt.date
    groups_total: int
    groups_left: int
    people_total: int
    people_left: int
    walkup: bool                  # flags as Recreation.gov sends them for the Groups quota (what the grid shows)
    hidden: bool
    season: str
    p_walkup: bool = None         # the People quota's own flags (they can differ from the Groups ones)
    p_hidden: bool = None
    p_season: str = None

    def __post_init__(self):
        if self.p_walkup is None:
            self.p_walkup = self.walkup
        if self.p_hidden is None:
            self.p_hidden = self.hidden
        if self.p_season is None:
            self.p_season = self.season


@dataclass
class Snapshot:
    rows: list                                   # list[Row]
    divisions: dict                              # division_id -> dict(site, area, group_type)
    log: list = field(default_factory=list)      # Run Log rows [(key, value)]

    @property
    def checked_at(self) -> str:
        return str(dict(self.log).get("Finished", ""))

    def date_range(self):
        """The scrape's date window from the Run Log ('2026-11-17 -> 2027-05-17'), or (None, None)."""
        v = str(dict(self.log).get("Date range", ""))
        try:
            a, b = (x.strip() for x in v.split("->"))
            return dt.date.fromisoformat(a), dt.date.fromisoformat(b)
        except ValueError:
            return None, None

    # ---- conversions ---------------------------------------------------------------------------
    def to_engine(self) -> engine.Availability:
        cells = {}
        for r in self.rows:
            cells[(r.division_id, r.date)] = dict(walkup=r.walkup, hidden=r.hidden, season=r.season,
                                                  groups=r.groups_left, groups_total=r.groups_total,
                                                  people=r.people_left, people_total=r.people_total)
        return engine.Availability(cells=cells, dates=sorted({d for _, d in cells}), checked_at=self.checked_at)

    def to_json(self) -> dict:
        return dict(version=1, log=[[k, v] for k, v in self.log], divisions=self.divisions,
                    rows=[[r.division_id, r.date.isoformat(), r.groups_total, r.groups_left, r.people_total,
                           r.people_left, int(r.walkup), int(r.hidden), r.season,
                           int(r.p_walkup), int(r.p_hidden), r.p_season] for r in self.rows])

    @classmethod
    def from_json(cls, d: dict) -> "Snapshot":
        rows = [Row(x[0], dt.date.fromisoformat(x[1]), x[2], x[3], x[4], x[5], bool(x[6]), bool(x[7]), x[8],
                    bool(x[9]), bool(x[10]), x[11]) for x in d["rows"]]
        return cls(rows=rows, divisions=d["divisions"], log=[tuple(x) for x in d["log"]])


# ---- read --------------------------------------------------------------------------------------
def read_workbook(path) -> Snapshot:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    raw = wb["Raw"].iter_rows(values_only=True)
    head = next(raw)
    ix = {h: i for i, h in enumerate(head)}
    merged, divisions = {}, {}
    for r in raw:
        if not r or r[0] is None:
            continue
        did = str(r[ix["Division ID"]])
        divisions.setdefault(did, dict(site=r[ix["Site/Zone"]], area=r[ix["Area"]], group_type=r[ix["Group type"]]))
        date = dt.date.fromisoformat(str(r[ix["Date"]])[:10])
        m = merged.setdefault((did, date), {})
        kind = "g" if str(r[ix["Quota type"]]).startswith("Groups") else "p"
        m[kind + "t"], m[kind + "l"] = int(r[ix["Total"]] or 0), int(r[ix["Remaining"]] or 0)
        m[kind + "w"], m[kind + "h"] = bool(r[ix["Show walk-up"]]), bool(r[ix["Hidden"]])
        m[kind + "s"] = r[ix["Season"]] or "Low"
    rows = []
    for (did, date), m in merged.items():
        g = "g" if "gw" in m else "p"            # a date with only a People row: use its flags for both
        p = "p" if "pw" in m else g
        rows.append(Row(did, date, m.get("gt", 0), m.get("gl", 0), m.get("pt", 0), m.get("pl", 0),
                        m[g + "w"], m[g + "h"], m[g + "s"], m[p + "w"], m[p + "h"], m[p + "s"]))
    log = [(r[0], r[1]) for r in wb["Run Log"].iter_rows(values_only=True) if r and r[0] and r[0] != "Legend"]
    wb.close()
    return Snapshot(rows=rows, divisions=divisions, log=log)


# ---- write -------------------------------------------------------------------------------------
HEAD_FILL = PatternFill("solid", fgColor="1F3A2E")
HEAD_FONT = Font(bold=True, color="FFFFFF")
CENTER = Alignment(horizontal="center")
STYLE = {
    "open": (PatternFill("solid", fgColor="C6EFCE"), Font(bold=True, color="006100")),
    "full": (PatternFill("solid", fgColor="FFC7CE"), Font(color="9C0006")),
    "walkup": (PatternFill("solid", fgColor="FFEB9C"), Font(bold=True, color="9C5700")),
    "closed": (PatternFill("solid", fgColor="BFBFBF"), Font(color="595959")),
    "blank": (PatternFill("solid", fgColor="F2F2F2"), None),
}


def grid_value(r: Row | None):
    """What the Availability sheet shows for one division on one date."""
    if r is None or r.hidden:                    # hidden = not released to the public yet
        return None, "blank"
    if r.walkup:
        return "W", "walkup"
    if r.groups_total == 0:
        return "-", "closed"
    left = r.groups_left if r.people_left > 0 else 0       # no people left = full, whatever the group count says
    return left, ("open" if left > 0 else "full")


def division_order(snap: Snapshot):
    """Rows keep the order the divisions were first seen in (the original workbook's order)."""
    return list(snap.divisions)


def write_workbook(snap: Snapshot, path, order=None):
    """Writes atomically (temp file + rename) so readers never see half a file."""
    order = order or division_order(snap)
    by = {(r.division_id, r.date): r for r in snap.rows}
    dates = sorted({r.date for r in snap.rows})
    lo, hi = snap.date_range()
    lo, hi = lo or (dates[0] if dates else None), hi or (dates[-1] if dates else None)
    dates = [lo + dt.timedelta(days=i) for i in range((hi - lo).days + 1)] if lo and hi else []

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Availability"
    ws.append(["Site/Zone", "Area", "Group type", "Division ID"] + [f"{d.month}/{d.day}" for d in dates])
    ws.append([None, None, None, None] + [d.strftime("%a") for d in dates])
    for row in ws.iter_rows(min_row=1, max_row=2):
        for c in row:
            c.fill, c.font, c.alignment = HEAD_FILL, HEAD_FONT, CENTER
    for did in order:
        meta = snap.divisions[did]
        ws.append([meta["site"], meta["area"], meta["group_type"], did] + [grid_value(by.get((did, d)))[0] for d in dates])
        rr = ws.max_row
        for j, d in enumerate(dates):
            fill, font = STYLE[grid_value(by.get((did, d)))[1]]
            c = ws.cell(rr, 5 + j)
            c.fill, c.alignment = fill, CENTER
            if font:
                c.font = font
    ws.freeze_panes = "E3"
    for col, w in zip("ABCD", (10, 38, 20, 12)):
        ws.column_dimensions[col].width = w
    for j in range(len(dates)):
        ws.column_dimensions[openpyxl.utils.get_column_letter(5 + j)].width = 5.5

    raw = wb.create_sheet("Raw")
    raw.append(RAW_HEAD)
    for c in raw[1]:
        c.font = Font(bold=True)
    for did in order:
        meta = snap.divisions[did]
        for d in dates:
            r = by.get((did, d))
            if r is None:
                continue
            for kind, tot, left, w, h, se in ((GROUPS, r.groups_total, r.groups_left, r.walkup, r.hidden, r.season),
                                              (PEOPLE, r.people_total, r.people_left, r.p_walkup, r.p_hidden, r.p_season)):
                raw.append([did, meta["site"], meta["area"], meta["group_type"], d.isoformat(), kind, tot, left,
                            w, h, se])
    raw.freeze_panes = "A2"
    for col, w in zip("ABCDEFGHIJK", (13, 10, 38, 20, 12, 34, 7, 10, 12, 8, 8)):
        raw.column_dimensions[col].width = w

    log = wb.create_sheet("Run Log")
    for k, v in snap.log:
        log.append([k, v])
    log.append([None, None])
    log.append(["Legend", LEGEND])
    log.column_dimensions["A"].width = 22
    log.column_dimensions["B"].width = 60

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".xlsx")
    os.close(fd)
    wb.save(tmp)
    os.replace(tmp, path)


def write_json(snap: Snapshot, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".json")
    with os.fdopen(fd, "w") as fh:
        json.dump(snap.to_json(), fh, separators=(",", ":"))
    os.replace(tmp, path)


# ---- the live copy the app reads ------------------------------------------------------------------
class AvailabilityStore:
    """Holds the current snapshot. Reloads when the JSON/xlsx on disk changes (for example after a scrape
    run by cron in another process). Falls back to the seed workbook that ships with the repo."""

    def __init__(self, json_path: Path, xlsx_path: Path, seed_xlsx: Path):
        self.json_path, self.xlsx_path, self.seed_xlsx = Path(json_path), Path(xlsx_path), Path(seed_xlsx)
        self._lock = threading.Lock()
        self._stamp = None
        self.snapshot: Snapshot | None = None
        self.engine: engine.Availability | None = None
        self.version = 0

    def _source(self):
        for p in (self.json_path, self.xlsx_path, self.seed_xlsx):
            if p.exists():
                return p
        raise FileNotFoundError(f"No availability data: looked for {self.json_path}, {self.xlsx_path}, {self.seed_xlsx}")

    def current(self) -> engine.Availability:
        src = self._source()
        stamp = (str(src), src.stat().st_mtime_ns)
        if stamp != self._stamp:
            with self._lock:
                if stamp != self._stamp:
                    snap = (Snapshot.from_json(json.loads(src.read_text())) if src.suffix == ".json"
                            else read_workbook(src))
                    if src.suffix != ".json":               # build the fast cache next to the live files
                        try:
                            write_json(snap, self.json_path)
                            src = self.json_path
                            stamp = (str(src), src.stat().st_mtime_ns)
                        except OSError:
                            pass
                    self.snapshot, self.engine = snap, snap.to_engine()
                    self._stamp = stamp
                    self.version += 1
        return self.engine

    def replace(self, snap: Snapshot, workbook: bool = True):
        """Called by the scraper in this process: write both files, then swap in memory.
        Quick checks skip the (slow) workbook; the next full sweep rewrites it."""
        if workbook:
            write_workbook(snap, self.xlsx_path)
        write_json(snap, self.json_path)
        with self._lock:
            self.snapshot, self.engine = snap, snap.to_engine()
            src = self.json_path
            self._stamp = (str(src), src.stat().st_mtime_ns)
            self.version += 1
