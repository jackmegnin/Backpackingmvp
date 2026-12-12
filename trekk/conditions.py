"""Trail conditions: closures and water, read from the National Park Service. Nothing is hard-coded.

Sources (checked every TREKK_CONDITIONS_INTERVAL_MIN minutes, 3 hours by default):
  * the NPS "Key Hiking Messages" page   https://www.nps.gov/grca/planyourvisit/key-messages.htm
  * NPS API alerts for Grand Canyon      https://developer.nps.gov/api/v1/alerts?parkCode=grca  (free key: NPS_API_KEY)

How a notice becomes a filter
  1. Each notice is split into statements ("Black Bridge and Silver Bridge ...: closed due to flash flood hazards.").
  2. Names in a statement are looked up in the gazetteer: every place, trailhead, named point and trail in the
     network workbook, plus data/source/gazetteer.csv (old names like Indian Garden, bridges, water stations).
  3. A statement that says "closed" (and isn't about stock / mules only) blocks what it names:
       a campsite / campground / named point  -> trips that stay at or walk through it
       a bridge (a step between two points)   -> trips that walk that step
       a trail "from X to Y" / "between X and Y" -> trips that walk that part of the trail
       a whole trail ("entirely closed")      -> trips that walk any of it
     "through <date>" / "until <date>" ends the closure after that date.
  4. Clear statements are applied automatically. A closure TREKK can't map with confidence (an unknown name,
     a partial closure it can't place) is NOT applied: trips stay visible with a warning, and the admin gets an
     email and a line on /admin/conditions to apply or ignore it. Admin decisions are kept in conditions_decisions.json.
  5. Water statements set piped water stations on / off (with the date the NPS page was updated).
  6. If a source can't be read, the last good result stays in use, the app shows when it was last checked,
     and the admin is emailed. TREKK never assumes a trail is open because a check failed.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import html as htmllib
import json
import logging
import os
import re
import tempfile
import threading
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path

log = logging.getLogger("trekk.conditions")

KEY_MESSAGES_URL = "https://www.nps.gov/grca/planyourvisit/key-messages.htm"
NPS_ALERTS_URL = "https://developer.nps.gov/api/v1/alerts"
GAZETTEER = Path(__file__).resolve().parent.parent / "data" / "source" / "gazetteer.csv"

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


# =====================================================================================================
# 1. Reading the sources into statements
# =====================================================================================================
class _Text(HTMLParser):
    """HTML -> [(tag, text)] blocks (headings, list items, paragraphs, table cells)."""
    BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "dt", "dd", "div", "br", "tr"}
    SKIP = {"script", "style", "noscript", "nav", "footer", "header", "form", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.buf, self.tag, self.skip = [], [], "p", 0
        self.strong = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.flush()
            self.tag = tag
        elif tag in ("strong", "b"):
            self.strong = True

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self.flush()
        elif tag in ("strong", "b"):
            self.strong = False

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)

    def flush(self):
        t = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        if t:
            self.blocks.append((self.tag, t))
        self.buf = []


def _date(text, today=None):
    """'November 13, 2026' / 'Nov. 13' / '11/13/2026' -> date (a date with no year = the next one on or after today - 30 days)."""
    today = today or dt.date.today()
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?", text, re.I)
    if m:
        mon, day = MONTHS[m.group(1).lower()[:3]], int(m.group(2))
        year = int(m.group(3)) if m.group(3) else None
        try:
            if year:
                return dt.date(year, mon, day)
            d = dt.date(today.year, mon, day)
            return d if d >= today - dt.timedelta(days=30) else dt.date(today.year + 1, mon, day)
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text)
    if m:
        try:
            return dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
        except ValueError:
            return None
    return None


def key_messages_items(page_html, today=None):
    """(page date or None, [(section, status heading, text)]) from the Key Hiking Messages page."""
    p = _Text()
    p.feed(page_html)
    p.flush()
    page_date, items, section, sub = None, [], "", ""
    for tag, t in p.blocks:
        low = t.lower().rstrip(":").strip()
        if page_date is None and "last updated" in low:
            page_date = _date(t, today)
            continue
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            section, sub = t.rstrip(":"), ""
            continue
        if low in ("open", "closed", "on", "off", "closures", "open trails", "closed trails"):
            sub = low
            continue
        if len(t.split()) < 3 or len(t) > 1200:
            continue
        items.append((section, sub, t))
    return page_date, items


def alerts_items(payload):
    """NPS API /alerts JSON -> [(category, '', 'title. description')]."""
    out = []
    for a in (payload or {}).get("data", []) or []:
        title = re.sub(r"\s+", " ", htmllib.unescape(str(a.get("title") or ""))).strip()
        desc = re.sub(r"<[^>]+>", " ", htmllib.unescape(str(a.get("description") or "")))
        desc = re.sub(r"\s+", " ", desc).strip()
        out.append((str(a.get("category") or "Alert"), "", f"{title}. {desc}".strip(". ") + "."))
    return out


# =====================================================================================================
# 2. The gazetteer: names -> network things
# =====================================================================================================
@dataclass
class Name:
    name: str
    kind: str            # place | trailhead | node | step | trail | water | ignore
    target: str
    trailhead: str = ""


def _norm(s):
    s = s.lower().replace("’", "'").replace("–", "-").replace("—", "-")
    s = re.sub(r"\bmile-and-a-half\b", "1.5-mile", s)
    s = re.sub(r"\bthree-mile\b", "3-mile", s)
    s = re.sub(r"\bthe\s+", "", s)
    return re.sub(r"\s+", " ", s)


class Gazetteer:
    def __init__(self, net, path=GAZETTEER):
        names = []
        for code, p in net.places.items():
            if p.get("name"):
                names.append(Name(p["name"], "place", code))
        for code, t in net.trailheads.items():
            if t.get("name"):
                names.append(Name(t["name"], "trailhead", code))
                short = re.sub(r"\s*\(.*\)$", "", t["name"])
                if short != t["name"]:
                    names.append(Name(short, "trailhead", code))
        for code, n in net.nodes.items():
            if n.get("name") and n.get("type") in ("landmark", "junction") and "(" not in n["name"]:
                names.append(Name(n["name"], "node", code))
        trails = {s.get("trail") for s in net.segments.values() if s.get("trail")}
        for t in sorted(trails):
            names.append(Name(t, "trail", t))
        if path and Path(path).exists():
            with open(path, newline="") as f:
                rows = [r for r in csv.DictReader(line for line in f if not line.startswith("#"))]
            for r in rows:
                names.append(Name(r["name"].strip(), r["kind"].strip(), (r.get("target") or "").strip(),
                                  (r.get("trailhead") or "").strip()))
        self.names = names
        self.trail_head = {n.target: n.trailhead for n in names if n.kind == "trail" and n.trailhead}
        self._pats = sorted(((re.compile(r"(?<![a-z0-9])" + re.escape(_norm(n.name)) + r"(?![a-z0-9])"), n) for n in names
                             if len(n.name) >= 4), key=lambda x: -len(x[1].name))

    def find(self, text, kinds=None):
        """Names in the text, longest first, no overlaps: [(start, end, Name)] in text order."""
        t = _norm(text)
        taken, out = [], []
        for pat, n in self._pats:
            if kinds and n.kind not in kinds:
                continue
            for m in pat.finditer(t):
                a, b = m.span()
                if any(a < y and x < b for x, y in taken):
                    continue
                taken.append((a, b))
                out.append((a, b, n))
        return sorted(out, key=lambda x: x[0]), t


# =====================================================================================================
# 3. Statements -> effects
# =====================================================================================================
@dataclass
class Statement:
    id: str
    source: str
    section: str
    text: str
    kind: str                      # closure | open | water | stock | info
    effect: str = "none"           # applied | unclear | ignored | none
    why: str = ""
    names: list = field(default_factory=list)       # matched names
    nodes: list = field(default_factory=list)       # blocked node ids
    steps: list = field(default_factory=list)       # blocked steps "A>B"
    water: dict = field(default_factory=dict)       # station target -> "on" | "off"
    until: str | None = None                        # closure ends after this date (ISO)
    from_date: str | None = None
    places: list = field(default_factory=list)      # campsites the statement touches (for warnings)


def statement_id(source, text):
    return hashlib.sha1(f"{source}|{_norm(text)}".encode()).hexdigest()[:12]


CLOSED = re.compile(r"\b(closed|closure|closes|not open|inaccessible|impassable|washed out)\b", re.I)
OPEN = re.compile(r"\b(open|reopened|reopens)\b", re.I)
STOCK = re.compile(r"\b(to stock|stock use|mule|mules|stock only|to livestock)\b", re.I)
PARTIAL = re.compile(r"\b(partial|partially|portions? of|sections? of|may close|intermittent|delays?|detour)\b", re.I)
RANGE = re.compile(r"\b(?:from|between)\s+(.+?)\s+(?:to|and|until)\s+(.+?)(?:[,.;:(]|\bincluding\b|$)", re.I)
RANGE2 = re.compile(r"[,:]\s*([^,:]+?)\s+to\s+([^,:]+?)\s*[:.]", re.I)


class Rules:
    def __init__(self, net, gaz: Gazetteer):
        self.net, self.gaz = net, gaz
        self.trail_steps = defaultdict(set)              # trail -> {frozenset(a, b)}
        self.adj = defaultdict(lambda: defaultdict(set))  # trail -> node -> {node}
        for (a, b), s in net.segments.items():
            t = s.get("trail")
            if not t:
                continue
            self.trail_steps[t].add(frozenset((a, b)))
            self.adj[t][a].add(b)
        self.place_of = {nid: (n.get("place_code") or "") for nid, n in net.nodes.items()}

    def _trail_key(self, name):
        ts = [t for t in self.trail_steps if t == name or t.startswith(name + " #") or t.startswith(name + " (")]
        return ts

    def _path(self, trail, a, b):
        adj = defaultdict(set)
        for t in self._trail_key(trail):
            for k, v in self.adj[t].items():
                adj[k] |= v
        prev, q = {a: None}, deque([a])
        while q:
            u = q.popleft()
            if u == b:
                break
            for v in adj[u]:
                if v not in prev:
                    prev[v] = u
                    q.append(v)
        if b not in prev:
            return None
        out, u = [], b
        while u is not None:
            out.append(u)
            u = prev[u]
        return out[::-1]

    def _point(self, name: Name, trail=None):
        """A name -> a network node id (places are their own node ids)."""
        if name.kind in ("place", "trailhead", "node"):
            return name.target
        if name.kind == "step":
            return name.target.split(">")[0]
        return None

    def classify(self, source, section, sub, text, today=None, page_date=None) -> Statement:
        sid = statement_id(source, text)
        st = Statement(sid, source, section, text, "info")
        sec, low = (section or "").lower(), text.lower()
        if "water" in sec or (sub in ("on", "off") and "water" in sec):
            return self._water(st, sub, text)
        if sub in ("closed", "closures", "closed trails") or (sub == "" and CLOSED.search(text) and not re.search(r"\bnow open\b|\breopened\b", low)):
            if STOCK.search(text) and not re.search(r"\b(hikers?|backpackers?|all users|everyone)\b", low):
                st.kind, st.why = "stock", "about stock / mules only"
                return st
            st.kind = "closure"
            return self._closure(st, text, today, page_date)
        if sub == "open" or OPEN.search(text):
            st.kind = "open"
        return st

    def _water(self, st, sub, text):
        st.kind = "water"
        found, _ = self.gaz.find(text, {"water", "ignore"})
        state = sub if sub in ("on", "off") else None
        low = text.lower()
        if state is None:
            if re.search(r"\b(off|not available|unavailable|shut off|no water)\b", low):
                state = "off"
            elif re.search(r"\b(on|available|potable)\b", low):
                state = "on"
        for _, _, n in found:
            if n.kind == "water" and state:
                st.water[n.target] = state
                st.names.append(n.name)
        st.effect = "applied" if st.water else "none"
        return st

    def _closure(self, st, text, today, page_date):
        found, norm = self.gaz.find(text)
        until = re.search(r"\b(?:through|thru|until|till)\s+([A-Za-z]{3,9}\.?\s+\d{1,2}(?:,?\s*\d{4})?|\d{1,2}/\d{1,2}/\d{4})", text)
        if until:
            d = _date(until.group(1), today)
            st.until = d.isoformat() if d else None
        begins = re.search(r"\b(?:beginning|starting|effective)\s+([A-Za-z]{3,9}\.?\s+\d{1,2}(?:,?\s*\d{4})?)", text)
        if begins:
            d = _date(begins.group(1), today)
            st.from_date = d.isoformat() if d else None
        if not found:
            st.effect, st.why = "unclear", "no place, trail or bridge TREKK knows is named"
            return st
        st.names = [n.name for _, _, n in found]
        if all(n.kind == "ignore" for _, _, n in found):
            st.effect, st.why = "ignored", "only names TREKK doesn't route through"
            return st
        trails = [n for _, _, n in found if n.kind == "trail"]
        points = [(a, n) for a, _, n in found if n.kind in ("place", "trailhead", "node", "step")]
        nodes, steps, unclear = set(), set(), []
        # a trail with a from / to (or between / and) range
        rng_hit = False
        for trail in trails:
            m = RANGE.search(norm) or RANGE2.search(norm)
            if not m:
                continue
            ends = []
            for grp in (1, 2):
                g = m.group(grp)
                if re.fullmatch(r"\s*(trailhead|top|rim)\s*", g):
                    th = self.gaz.trail_head.get(trail.target)
                    ends.append(th or None)
                    continue
                f2, _ = self.gaz.find(g, {"place", "trailhead", "node", "step"})
                ends.append(self._point(f2[0][2]) if f2 else None)
            if None in ends:
                unclear.append(f"couldn't place both ends of the {trail.name} closure")
                continue
            path = self._path(trail.target, ends[0], ends[1])
            if not path:
                unclear.append(f"no {trail.name} path between the named points")
                continue
            rng_hit = True
            for a, b in zip(path, path[1:]):
                steps.add(f"{a}>{b}")
            nodes |= set(path[1:-1])
            # a named end that is itself the closed place ("to Phantom Ranch ... entirely closed") is covered below
        for a, n in points:
            if n.kind == "step":
                steps.add(n.target)
                continue
            if rng_hit and n.kind == "trailhead":
                continue
            # a point named only as a range end of an open/other trail is still closed if the statement is about it
            nodes.add(n.target)
        if trails and not rng_hit and not points:
            if PARTIAL.search(text):
                unclear.append("a partial trail closure without clear end points")
            else:                                        # the whole trail
                for t in trails:
                    for k in self._trail_key(t.target):
                        for s in self.trail_steps[k]:
                            a, b = sorted(s)
                            steps.add(f"{a}>{b}")
        if PARTIAL.search(text) and not rng_hit and not unclear:
            unclear.append("the notice sounds partial or temporary")
        if unclear:
            st.effect, st.why = "unclear", "; ".join(unclear)
            st.nodes, st.steps = sorted(nodes), sorted(steps)
        else:
            st.effect = "applied"
            st.nodes, st.steps = sorted(nodes), sorted(steps)
        st.places = sorted({self.place_of.get(n) or n for n in nodes if (self.place_of.get(n) or n) in self.net.places})
        return st


# =====================================================================================================
# 4. The current conditions
# =====================================================================================================
@dataclass
class Conditions:
    checked_at: str = ""                                  # last time any source was read OK
    sources: dict = field(default_factory=dict)           # name -> dict(ok, at, error, page_date, items)
    statements: list = field(default_factory=list)        # [Statement]
    seeded: bool = False

    # ---- what the search uses -------------------------------------------------------------------
    def active(self, on: dt.date | None = None):
        on = on or dt.date.today()
        for s in self.statements:
            if s.effect != "applied" or s.kind != "closure":
                continue
            if s.until and dt.date.fromisoformat(s.until) < on:
                continue
            yield s

    def blocked(self, on=None):
        """(node ids, frozenset steps, {node or step: [statement]}) closed on a date."""
        nodes, steps, why = set(), set(), defaultdict(list)
        for s in self.active(on):
            for n in s.nodes:
                nodes.add(n)
                why[n].append(s)
            for st in s.steps:
                a, b = st.split(">")
                k = frozenset((a, b))
                steps.add(k)
                why[k].append(s)
        return nodes, steps, why

    def unclear(self):
        return [s for s in self.statements if s.effect == "unclear"]

    def water(self):
        """station target -> (state, statement)"""
        out = {}
        for s in self.statements:
            if s.kind == "water":
                for k, v in s.water.items():
                    out[k] = (v, s)
        return out

    def page_date(self):
        d = (self.sources.get("nps_key_messages") or {}).get("page_date")
        return dt.date.fromisoformat(d) if d else None

    def to_json(self):
        return dict(checked_at=self.checked_at, sources=self.sources, seeded=self.seeded,
                    statements=[asdict(s) for s in self.statements])

    @classmethod
    def from_json(cls, d):
        return cls(checked_at=d.get("checked_at", ""), sources=d.get("sources", {}), seeded=d.get("seeded", False),
                   statements=[Statement(**s) for s in d.get("statements", [])])


def build(net, rules: Rules, raw: dict, decisions: dict, today=None) -> list:
    """raw = {source: dict(items=[(section, sub, text)], page_date=...)} -> [Statement] with admin decisions applied."""
    out, seen = [], set()
    for source, r in raw.items():
        pd = r.get("page_date")
        pd = dt.date.fromisoformat(pd) if isinstance(pd, str) and pd else pd
        for section, sub, text in r.get("items", []):
            st = rules.classify(source, section, sub, text, today, pd)
            if st.id in seen:
                continue
            seen.add(st.id)
            d = decisions.get(st.id)
            if d and st.kind in ("closure", "info", "open", "stock"):
                if d.get("action") == "ignore":
                    st.effect, st.why = "ignored", f"ignored by admin {d.get('at', '')}".strip()
                elif d.get("action") == "apply":
                    codes = [c.strip() for c in d.get("codes", "").replace(";", ",").split(",") if c.strip()]
                    st.kind = "closure"
                    st.nodes = sorted({c for c in codes if ">" not in c})
                    st.steps = sorted({c for c in codes if ">" in c})
                    st.places = sorted(c for c in st.nodes if c in net.places)
                    st.effect, st.why = "applied", f"applied by admin {d.get('at', '')}".strip()
            out.append(st)
    return out


class ConditionsStore:
    """Holds the current conditions; reads / writes state_dir/conditions.json and conditions_decisions.json."""

    def __init__(self, net, path: Path, seed_path: Path | None = None, gazetteer=GAZETTEER):
        self.net, self.path, self.seed_path = net, Path(path), Path(seed_path) if seed_path else None
        self.decisions_path = self.path.with_name("conditions_decisions.json")
        self.rules = Rules(net, Gazetteer(net, gazetteer))
        self._lock = threading.Lock()
        self.version = 0
        self.raw = {}
        self.current = Conditions()
        self.failures = 0
        self._load()

    # ---- files ----------------------------------------------------------------------------------
    def _load(self):
        data = None
        for p, seeded in ((self.path, False), (self.seed_path, True)):
            if p and p.exists():
                try:
                    data = json.loads(p.read_text())
                    data["_seeded"] = seeded or data.get("seeded", False)
                    break
                except (OSError, ValueError):
                    log.exception("couldn't read %s", p)
        if data:
            self.raw = data.get("raw", {})
            self._rebuild(checked_at=data.get("checked_at", ""), sources=data.get("sources", {}), seeded=data["_seeded"])

    def decisions(self) -> dict:
        try:
            return json.loads(self.decisions_path.read_text()) if self.decisions_path.exists() else {}
        except (OSError, ValueError):
            return {}

    def decide(self, sid, action, codes="", who="admin"):
        d = self.decisions()
        if action == "clear":
            d.pop(sid, None)
        else:
            d[sid] = dict(action=action, codes=codes, at=dt.date.today().isoformat(), by=who)
        _write_json(self.decisions_path, d)
        self._rebuild(self.current.checked_at, self.current.sources, self.current.seeded)
        self._save()

    def _rebuild(self, checked_at, sources, seeded):
        sts = build(self.net, self.rules, self.raw, self.decisions())
        with self._lock:
            self.current = Conditions(checked_at=checked_at, sources=sources, statements=sts, seeded=seeded)
            self.version += 1

    def _save(self):
        d = self.current.to_json()
        d["raw"] = self.raw
        _write_json(self.path, d)

    # ---- refresh ----------------------------------------------------------------------------------
    def update(self, results: dict, now_iso: str):
        """results = {source: dict(ok, error, items, page_date)}. Failed sources keep their last good items.
        Returns (new unclear statements, failed source names)."""
        before = {s.id for s in self.current.unclear()}
        sources = dict(self.current.sources)
        failed = []
        for name, r in results.items():
            if r.get("ok"):
                self.raw[name] = dict(items=r["items"], page_date=r.get("page_date"))
                sources[name] = dict(ok=True, at=now_iso, error=None, page_date=r.get("page_date"),
                                     items=len(r["items"]))
            else:
                failed.append(name)
                prev = sources.get(name, {})
                sources[name] = dict(prev, ok=False, error=r.get("error"), failed_at=now_iso)
        ok_any = any(r.get("ok") for r in results.values())
        checked = now_iso if ok_any else self.current.checked_at
        self._rebuild(checked, sources, False if ok_any else self.current.seeded)
        self._save()
        self.failures = 0 if not failed else self.failures + 1
        new_unclear = [s for s in self.current.unclear() if s.id not in before]
        return new_unclear, failed


def _write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=1, default=str)
    os.replace(tmp, path)


# =====================================================================================================
# 5. Fetching (on the server; the sources are public pages / a free API)
# =====================================================================================================
async def fetch_all(api_key: str = "", user_agent="TREKK trip planner", transport=None, today=None) -> dict:
    import httpx
    out = {}
    headers = {"User-Agent": user_agent, "Accept": "text/html,application/json"}
    async with httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(25.0, connect=10.0), follow_redirects=True,
                                 transport=transport) as c:
        try:
            r = await c.get(KEY_MESSAGES_URL)
            r.raise_for_status()
            pd, items = key_messages_items(r.text, today)
            if len(items) < 3:
                raise ValueError(f"only {len(items)} statements found - the page layout may have changed")
            out["nps_key_messages"] = dict(ok=True, items=items, page_date=pd.isoformat() if pd else None)
        except Exception as e:                           # noqa: BLE001 - any failure keeps the last good data
            out["nps_key_messages"] = dict(ok=False, error=f"{type(e).__name__}: {e}"[:300])
        if api_key:
            try:
                r = await c.get(NPS_ALERTS_URL, params=dict(parkCode="grca", limit=50, api_key=api_key))
                r.raise_for_status()
                out["nps_alerts"] = dict(ok=True, items=alerts_items(r.json()), page_date=None)
            except Exception as e:                       # noqa: BLE001
                out["nps_alerts"] = dict(ok=False, error=f"{type(e).__name__}: {e}"[:300])
    return out


# =====================================================================================================
# 6. Helpers the screens use
# =====================================================================================================
def plan_steps(plan):
    """(node ids, frozenset steps) a plan walks through or stays at."""
    nodes, steps = {plan.start, plan.end, *plan.camps}, set()
    for d in plan.days:
        ids = list(d.route_nodes)
        nodes.update(ids)
        steps.update(frozenset(p) for p in zip(ids, ids[1:]))
    return nodes, steps


def why_blocked(plan, cond: Conditions, on=None):
    """Statements that close part of a plan (empty = not closed)."""
    nodes, steps, why = cond.blocked(on)
    pn, ps = plan_steps(plan)
    hits = []
    for k in (pn & nodes) | (ps & steps):
        for s in why[k]:
            if s not in hits:
                hits.append(s)
    return hits


def unclear_for(plan, cond: Conditions):
    """Unclear closure statements that mention a place on this plan (shown as a warning)."""
    pn, _ = plan_steps(plan)
    out = []
    for s in cond.unclear():
        if set(s.nodes) & pn or set(s.places) & pn:
            out.append(s)
    return out


def short_reason(s: Statement):
    """What is closed, in a few words: 'Black Bridge and Silver Bridge over the Colorado River: closed ...' ->
    'Black Bridge and Silver Bridge over the Colorado River'; 'Phantom Ranch, including ...' -> 'Phantom Ranch'."""
    t = s.text.strip()
    t = re.split(r"[:;]|,\s|\s[-–]\s|\.\s", t)[0].strip(" .")
    return t if len(t) <= 60 else t[:57].rsplit(" ", 1)[0] + "…"
