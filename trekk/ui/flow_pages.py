"""After the search: Results, Filters, Ways to camp it, Trip detail, Book (all open / one night to watch),
Watching and No results. Same markup as the wireframe generator (flow_final.py); every number, name,
date and map now comes from the live search instead of the wireframe's example data."""
import datetime as dt
from dataclasses import replace
from html import escape

from .art import CARD_SH
from .kit import *              # design tokens and map helpers (note: this also brings geo's edge list E)
from .. import engine as E      # ... so the engine is imported after it, as E
from .. import conditions as CN
from .. import knowledge as K
from ..search import DIFFS, Query
from .search_pages import (CHECK, U, caption, md, moon as _moon, note, pill_button, plural, tile,
                           when_value, where_value, length_value, who_value, when_href, length_href)
from .shell import document

SH = CARD_SH
FOOT_H = 82
YEL = '#E3B23C'                     # a night that isn't open yet
REC_URL = E.RECGOV_PERMIT
FORM_URL = 'https://www.nps.gov/grca/planyourvisit/upload/Hiker_Information_Sheet.pdf'


def ic(name, size=20, color=INK, sw=2):
    return icon(name, size, color, sw)


def name_of(net, code):
    if code in NAMES:
        return NAMES[code]
    p = net.places.get(code) or net.trailheads.get(code) or {}
    return p.get('name', code)


# ---------- dates in words ----------
def short_range(a, b):
    """Dec 15–18 · Nov 28 – Dec 1"""
    return f'{a:%b} {a.day}–{b.day}' if (a.year, a.month) == (b.year, b.month) else f'{md(a)} – {md(b)}'


def long_range(a, b):
    """Tue Dec 15 – Fri Dec 18"""
    return f'{a:%a %b} {a.day} – {b:%a %b} {b.day}'


def day_name(d):
    return f'{d:%a %b} {d.day}'


def asof_text(checked_at):
    try:
        t = dt.datetime.fromisoformat(str(checked_at))
        return f'{t:%b} {t.day}, {t.strftime("%I:%M %p").lstrip("0")}'
    except ValueError:
        return str(checked_at) or 'unknown'


def rng(vals, fmt='{:,}'):
    lo, hi = min(vals), max(vals)
    return fmt.format(lo) if lo == hi else f'{fmt.format(lo)}–{fmt.format(hi)}'


# ---------- elevation profile from the network (scaled to each day's miles) ----------
def profile(net, plan):
    """[(mile, elev, day index)], [(mile at end of day, elev at end)] for every day of the plan."""
    pts, ends, cum = [], [], 0.0
    for di, d in enumerate(plan.days):
        if d.layover:
            ends.append(ends[-1] if ends else (0.0, 0))
            continue
        ids = list(d.route_nodes)
        seg = [net.segments[(a, b)]['miles'] if (a, b) in net.segments else d.miles / max(len(ids) - 1, 1)
               for a, b in zip(ids, ids[1:])]
        scale = d.miles / sum(seg) if sum(seg) else 1
        m = cum
        for j, nid in enumerate(ids):
            if j:
                m += seg[j - 1] * scale
            e = net.nodes[nid]['elevation_ft']
            if e is None or (pts and j == 0):
                continue
            pts.append((m, e, di))
        cum += d.miles
        end_e = net.nodes[ids[-1]]['elevation_ft'] if ids and net.nodes[ids[-1]]['elevation_ft'] is not None else (pts[-1][1] if pts else 0)
        ends.append((cum, end_e))
    return pts, ends


def elev_svg(net, plan, w=318, h=92, labels=True, big=False, full=()):
    pts, ends = profile(net, plan)
    if not pts:
        return ''
    total = max(pts[-1][0], 0.1)
    lo = min(2000, (min(p[1] for p in pts) // 500) * 500)
    hi = max(7200, (max(p[1] for p in pts) // 500 + 1) * 500)
    pl, pr, pt, pb = (34 if labels else 4), 6, 10, (18 if labels else 6)
    X = lambda m: pl + m / total * (w - pl - pr)
    Y = lambda e: pt + (1 - (e - lo) / (hi - lo)) * (h - pt - pb)
    g = ''
    if labels:
        for e in (3000, 5000, 7000):
            g += f'<line x1="{pl}" x2="{w - pr}" y1="{Y(e):.1f}" y2="{Y(e):.1f}" stroke="{LINE}" stroke-width="1"/><text x="{pl - 5}" y="{Y(e) + 3.5:.1f}" text-anchor="end" font-family="Inter, sans-serif" font-size="9.5" font-weight="600" fill="{INK3}">{e // 1000}k ft</text>'
        ticks = [0.0] + [m for m, _ in ends[:-1]] + [total]
        txt = [f'{m:.1f}' + (' mi' if ti == len(ticks) - 1 else '') for ti, m in enumerate(ticks)]
        wid = [len(t) * 5.6 for t in txt]                   # label width at 9.5px bold, roughly
        left = lambda i: X(ticks[i]) - (0 if i == 0 else wid[i] if i == len(ticks) - 1 else wid[i] / 2)
        right = lambda i: X(ticks[i]) + (wid[i] if i == 0 else 0 if i == len(ticks) - 1 else wid[i] / 2)
        keep = [0]
        for i in range(1, len(ticks) - 1):                  # middle labels that fit between their neighbours
            if left(i) >= right(keep[-1]) + 4 and right(i) <= left(len(ticks) - 1) - 4:
                keep.append(i)
        keep.append(len(ticks) - 1)
        for ti in keep:
            m = ticks[ti]
            anc = 'start' if ti == 0 else ('end' if ti == len(ticks) - 1 else 'middle')
            g += (f'<line x1="{X(m):.1f}" x2="{X(m):.1f}" y1="{h - pb}" y2="{h - pb + 3}" stroke="{INK3}" stroke-width="1"/>'
                  f'<text x="{X(m):.1f}" y="{h - 4}" text-anchor="{anc}" font-family="Inter, sans-serif" font-size="9.5" font-weight="700" fill="{INK2}">{txt[ti]}</text>')
    days = {}
    for p in pts:
        days.setdefault(p[2], []).append(p)
    keys = sorted(days)
    for k_prev, k in zip(keys, keys[1:]):
        days[k].insert(0, days[k_prev][-1])
    for d in keys:
        ps = days[d]
        col = DAY[d % len(DAY)]
        line = ' L'.join(f'{X(p[0]):.1f} {Y(p[1]):.1f}' for p in ps)
        g += f'<path d="M{X(ps[0][0]):.1f} {Y(lo):.1f} L{line} L{X(ps[-1][0]):.1f} {Y(lo):.1f} Z" fill="{col}" opacity="0.15"/><path d="M{line}" fill="none" stroke="{col}" stroke-width="{3 if big else 2.5}" stroke-linejoin="round" stroke-linecap="round"/>'
    for i, (m, e) in enumerate(ends[:-1]):
        r = 8 if big else 7
        isfull = (i + 1) in full
        g += f'<circle cx="{X(m):.1f}" cy="{Y(e):.1f}" r="{r}" fill="{YEL if isfull else FOREST}" stroke="#fff" stroke-width="2"/><text x="{X(m):.1f}" y="{Y(e) + 3.5:.1f}" text-anchor="middle" font-family="Inter, sans-serif" font-size="9.5" font-weight="800" fill="{INK if isfull else "#fff"}">{i + 1}</text>'
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Elevation profile, {total:.1f} miles, campsites numbered by night" style="display: block">{g}</svg>'


# ---------- shell ----------
def topbar(back, center):
    return (f'<div style="display: flex; align-items: center; gap: 10px; padding: 12px 16px 8px">'
            f'<a href="{back}" aria-label="Back" style="width: 44px; height: 44px; border-radius: 22px; background: {SURF}; border: 1px solid {LINE}; display: inline-flex; align-items: center; justify-content: center; flex: none; {SH}">{ic("chev-l", 20, INK, 2.3)}</a>'
            f'{center}</div>')


def spec_pill(l1, l2, href):
    return (f'<a href="{href}" style="flex: 1 1 auto; min-width: 0; height: 52px; border-radius: 26px; background: {SURF}; border: 1px solid {LINE}; display: flex; align-items: center; gap: 12px; padding: 0 8px 0 16px; text-decoration: none; color: {INK}; box-sizing: border-box; {SH}">'
            f'{ic("search", 18, INK2, 2.3)}<span style="flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 1px"><span style="font: 700 14px {BODY}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{l1}</span>'
            f'<span style="font: 500 12.5px {BODY}; color: {INK2}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{l2}</span></span>'
            f'<span style="height: 36px; padding: 0 12px; border-radius: 18px; background: {SUNK}; display: inline-flex; align-items: center; font: 700 13px {BODY}; color: {INK}">Edit</span></a>')


def search_pill(q, with_difficulty=False):
    l1 = f'{where_value(q)} · {when_value(q, compact=True)}'
    bits = [length_value(q)] + ([q.difficulty] if with_difficulty and q.difficulty else []) + [plural(q.group_size, 'person').replace('persons', 'people')]
    return spec_pill(l1, ' · '.join(bits), U('/', q))


def title_center(t, sub=None):
    s = f'<span style="font: 500 12.5px {BODY}; color: {INK2}">{sub}</span>' if sub else ''
    return f'<div style="flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 1px"><span style="font: 800 18px {HEAD}; color: {INK}">{t}</span>{s}</div>'


def bar(inner):
    return f'<div class="t-foot" style="position: absolute; left: 0; right: 0; bottom: 0; height: {FOOT_H}px; box-sizing: border-box; padding: 12px 16px 18px; background: {SURF}; border-top: 1px solid {LINE}; display: flex; gap: 16px; align-items: center">{inner}</div>'


def btn_primary(text, href, ic_='search', grow=True, attrs=''):
    return (f'<a href="{href}" style="height: 52px; padding: 0 24px; border-radius: 26px; background: {FOREST}; color: #FFFFFF; font: 700 16px {BODY}; display: inline-flex; align-items: center; justify-content: center; gap: 10px; text-decoration: none; box-sizing: border-box; {"flex: 1 1 auto" if grow else "flex: none"}"{attrs}>'
            f'{ic(ic_, 20, "#FFFFFF", 2.4) if ic_ else ""}<span>{text}</span></a>')


def btn_submit(text, form, ic_='bell'):
    return (f'<button type="submit" form="{form}" style="height: 52px; padding: 0 24px; border-radius: 26px; border: none; background: {FOREST}; color: #FFFFFF; font: 700 16px {BODY}; display: inline-flex; align-items: center; justify-content: center; gap: 10px; cursor: pointer; box-sizing: border-box; flex: 1 1 auto">'
            f'{ic(ic_, 20, "#FFFFFF", 2.4)}<span>{text}</span></button>')


def phone(title, top, content, foot=None):
    return document(title, f'{top}{content}', foot or '')


# ---------- shared bits ----------
def tag(t, kind='neutral'):
    bg, fg = {'neutral': (SUNK, INK2), 'open': (SAGE_BG, SAGE_INK), 'low': (OCHRE_BG, OCHRE_INK), 'night': (SKY_BG, SKY_INK)}[kind]
    return f'<span style="display: inline-flex; align-items: center; height: 26px; padding: 0 10px; border-radius: 13px; background: {bg}; color: {fg}; font: 700 12px {BODY}; white-space: nowrap">{t}</span>'


def status(t, kind='open'):
    bg, fg = (SAGE_BG, SAGE_INK) if kind == 'open' else (OCHRE_BG, OCHRE_INK) if kind == 'low' else (SUNK, INK2)
    return f'<span style="display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 11px; border-radius: 14px; background: {bg}; color: {fg}; font: 700 12.5px {BODY}; white-space: nowrap"><span style="width: 7px; height: 7px; border-radius: 4px; background: {fg}"></span>{t}</span>'


def statcol(label, value, unit=''):
    u = f'<span style="font: 600 12px {BODY}; color: {INK2}; margin-left: 3px">{unit}</span>' if unit else ''
    return (f'<div style="display: flex; flex-direction: column; gap: 3px; min-width: 0"><span style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">{label}</span>'
            f'<span style="font: 800 16px/1.15 {HEAD}; color: {INK}; white-space: nowrap">{value}{u}</span></div>')


def ccard(inner, pad=16, extra=''):
    return f'<div style="background: {SURF}; border: 1px solid {LINE}; border-radius: 24px; padding: {pad}px; {SH}; {extra}">{inner}</div>'


def section(title, sub=None, right=''):
    s = f'<div style="font: 500 13px/1.4 {BODY}; color: {INK2}; margin-top: 3px">{sub}</div>' if sub else ''
    return f'<div style="display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; padding: 22px 16px 10px"><div><h2 style="margin: 0; font: 800 20px {HEAD}">{title}</h2>{s}</div>{right}</div>'


def folder_id(plan):
    """The Results folder a plan is filed in (out-and-backs get their own)."""
    return f'{plan.start}>{plan.end}' + ('~oab' if E.shape_detail(plan) == 'Out and back' else '')


def days_nights(lo, hi=None):
    """'3 days / 2 nights' · '3–5 days / 2–4 nights'"""
    hi = lo if hi is None else hi
    if lo == hi:
        return f'{lo + 1} days / {plural(lo, "night")}' if lo != 1 else '2 days / 1 night'
    return f'{lo + 1}–{hi + 1} days / {lo}–{hi} nights'


def route_map(w, h, plan, pins=False, radius=0, pad=55, landmarks=False):
    days = plan_points(plan)
    allp = [p for d in days for p in d]
    xs = [p[0] for p in allp]; ys = [p[1] for p in allp]
    m = Map(w, h, bbox=(min(xs), min(ys), max(xs), max(ys)), pad=pad)
    arrows = E.shape_detail(plan) != 'Out and back'          # no direction arrows on out and backs
    for i, d in enumerate(days):
        m.route(d, DAY[i % len(DAY)], width=3.8, arrows=arrows, every=95)
    if landmarks:
        for lm in K.plan_landmarks(plan):
            if m.inside(*lm['xy']):
                m.landmark(lm, scale=0.8)
    m.th(plan.start)
    if plan.end != plan.start:
        m.th(plan.end)
    if pins:
        for i, c in enumerate(plan.camps):
            m.pin(c, n=i + 1, scale=0.9)
    return m.html('Route map', radius)


def diff_range(tiers, size=13):
    if len(tiers) == 1:
        return diff_badge(tiers[0], None, size)
    col, ink, n = TIER[tiers[-1]]
    return (f'<span style="display: inline-flex; align-items: center; gap: 7px; font: 700 {size}px/1.2 {BODY}; color: {ink}">'
            f'{bars(tiers[-1], size + 1)}{tiers[0]}–{tiers[-1]}</span>')


def download_block(pdf_href):
    return ccard(f'''<div style="display: flex; gap: 12px; align-items: flex-start">{tile("copy", OCHRE_BG, OCHRE_INK, 44)}
<div style="flex: 1 1 auto"><div style="font: 700 16px {BODY}">Save your itinerary</div>
<div style="font: 500 13.5px/1.45 {BODY}; color: {INK2}; margin-top: 3px">TREKK doesn’t keep accounts or saved trips. Download your itinerary now or it’s gone when you close the app.</div></div></div>
<div style="margin-top: 14px">{pill_button("Download itinerary (PDF)", pdf_href, "share", chevron=False, attrs=" download")}</div>''', 16)


def toggle(name, on, label):
    return (f'<label class="t-sw"><input class="t-sr" type="checkbox" role="switch" name="{name}" value="1"{" checked" if on else ""} aria-label="{label}">'
            f'<span class="t-track"><span class="t-knob"></span></span></label>')


def field(lab, name, ph, typ='text', value='', err=None, auto=''):
    e = f'<div class="t-err" role="alert">{escape(err)}</div>' if err else ''
    return (f'<label style="display: flex; flex-direction: column; gap: 6px; margin: 0 16px 12px 50px"><span style="font: 600 12.5px {BODY}; color: {INK2}">{lab}</span>'
            f'<input type="{typ}" name="{name}" value="{escape(value or "")}" placeholder="{ph}" autocomplete="{auto}" style="height: 48px; padding: 0 14px; border-radius: 14px; border: 1.5px solid {"#C0392B" if err else LINE2}; background: {SURF}; font: 500 15px {BODY}; color: {INK}; outline: none; box-sizing: border-box; width: 100%"></label>{e}')


CHANNELS = dict(sms=True, email=True)       # set at startup: text messages only when Twilio is set up


def alert_block(v=None, errors=None, save=False):
    v, errors = v or {}, errors or {}
    sms_on = v.get('sms', True)
    em_on = v.get('em', True)
    top_err = f'<div class="t-err" role="alert" style="margin: 4px 16px 8px">{escape(errors["_"])}</div>' if errors.get('_') else ''
    texts = (f'<div style="display: flex; align-items: center; gap: 14px; padding: 12px 16px; min-height: 44px">{ic("msg", 20, INK2)}<span style="flex: 1 1 auto; font: 600 15px {BODY}">Text message</span>{toggle("sms", sms_on, "Text message")}</div>'
             f'{field("Mobile number", "phone", "(555) 555-0123", "tel", v.get("phone", ""), errors.get("phone"), "tel")}'
             f'<div style="height: 1px; background: {LINE}; margin: 0 16px"></div>') if CHANNELS['sms'] else ''
    rows = (f'{top_err}{texts}'
            f'<div style="display: flex; align-items: center; gap: 14px; padding: 12px 16px; min-height: 44px">{ic("mail", 20, INK2)}<span style="flex: 1 1 auto; font: 600 15px {BODY}">Email</span>{toggle("em", em_on, "Email")}</div>'
            f'{field("Email address", "email", "you@example.com", "email", v.get("email", ""), errors.get("email"), "email")}'
            f'<div style="padding: 0 16px 14px; font: 500 12.5px/1.45 {BODY}; color: {INK3}">Only used to send this trip’s alerts, a few messages at most. '
            + ('Texts: reply STOP to stop, HELP for help. Msg &amp; data rates may apply. ' if CHANNELS['sms'] else '')
            + f'<a href="/privacy" style="color: {INK2}">Privacy</a> · <a href="/terms" style="color: {INK2}">Terms</a></div>')
    if save:
        rows += (f'<div style="padding: 0 16px 16px"><button type="submit" style="width: 100%; height: 46px; border-radius: 23px; border: 1.5px solid {LINE2}; background: {SURF}; font: 700 14.5px {BODY}; color: {INK}; cursor: pointer">Save changes</button></div>')
    return f'<div style="background: {SURF}; border: 1px solid {LINE}; border-radius: 24px; padding-top: 4px; {SH}">{rows}</div>'


# ================= RESULTS =================
def trip_href(q, plan_key, start, path='/trip'):
    return U(path, q, p=plan_key, t=start.isoformat())


def best_line(b, nights):
    """The status pill on a Results card."""
    a, z = b['start'], b['start'] + dt.timedelta(days=nights)
    if b['status'] == 'watch':
        k = nights - b.get('open_nights', nights - 1)
        return f'Watch: {short_range(a, z)} · {plural(max(k, 1), "night")} not open', 'low'
    if b['fewest'] <= 1:
        return f'Tight: {short_range(a, z)} · 1 spot left', 'low'
    return f'Best: {short_range(a, z)} · {b["fewest"]}+ spots each night', 'open'


def reason_chips(reasons, limit=2):
    return ''.join(tag(r, 'open') for r in reasons[:limit])


def exp_badge(exp, size=12.5):
    col = {'Corridor': SAGE_INK, 'Threshold': TEAL, 'Primitive': OCHRE_INK, 'Wild': '#8E2C1B'}.get(exp['zone'], INK2)
    return (f'<span style="display: inline-flex; align-items: center; gap: 6px; font: 700 {size}px/1.25 {BODY}; color: {col}">'
            f'{ic("users", size + 2, col, 2.2)}{escape(exp["label"])}</span>')


def result_card(net, q, f):
    single = f['ways'] == 1
    plan = f['best']['agg'].info.plan
    mp = route_map(356, 150, plan, landmarks=True)
    s, e = f['start'], f['end']
    ths = f'{ic("flag", 15, INK2, 2.2)}<span>{name_of(net, s)}</span>' + (f'{ic("chev-r", 14, INK3, 2.2)}<span>{name_of(net, e)}</span>' if e != s else '<span style="color: ' + INK3 + '">· same start and finish</span>')
    length = (f'<div style="display: flex; flex-direction: column; gap: 3px; min-width: 0"><span style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">Length</span>'
              f'<span style="font: 800 16px/1.15 {HEAD}; color: {INK}; white-space: nowrap">{rng([n + 1 for n in f["nights"]])} days</span>'
              f'<span style="font: 600 11.5px {BODY}; color: {INK2}; white-space: nowrap">{rng(f["nights"])} night{"s" if max(f["nights"]) > 1 else ""}</span></div>')
    grid = (f'<div style="display: grid; grid-template-columns: 0.8fr 0.9fr 1.2fr; gap: 10px; padding: 12px 0; border-top: 1px solid {LINE}; border-bottom: 1px solid {LINE}">'
            f'{length}{statcol("Miles", rng(f["miles"], "{:.1f}"))}{statcol("Elevation gain", rng(f["gain"]), "ft")}</div>')
    hm, hg = f['hard_miles'], f['hard_gain']
    hard = (f'{rng(hm, "{:.1f}")} mi · ' + (f'up to {max(hg):,} ft gain' if len(set(hg)) > 1 else f'{hg[0]:,} ft gain'))
    cta_t = 'View this trip' if single else f'See {f["ways"]:,} ways to camp it'
    cta_s = 'Only one campsite plan fits your search' if single else 'Same trail and trailheads · different campsites'
    cta = (f'<div style="display: flex; align-items: center; gap: 12px; margin: 2px -16px -16px; padding: 14px 16px; border-top: 1px solid {LINE}; background: #FBF9F4; border-radius: 0 0 24px 24px">'
           f'{tile("tent", SAGE_BG, FOREST, 40)}<span style="flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 1px"><span style="font: 700 15px {BODY}; color: {INK}">{cta_t}</span>'
           f'<span style="font: 500 12.5px {BODY}; color: {INK2}">{cta_s}</span></span>{ic("chev-r", 20, INK, 2.4)}</div>')
    line, kind = best_line(f['best'], len(plan.camps))
    exp = f.get('experience')
    body = (f'<div style="padding: 14px 16px 16px; display: flex; flex-direction: column; gap: 10px">'
            f'<div style="display: flex; gap: 6px; flex-wrap: wrap">{tag(f["shape"])}{reason_chips(f.get("reasons") or [])}</div>'
            f'<div style="display: flex; flex-direction: column; gap: 4px"><h3 style="margin: 0; font: 800 19px/1.2 {HEAD}">{f["name"]}</h3>'
            f'<div style="display: flex; align-items: center; gap: 6px; font: 600 13px {BODY}; color: {INK2}; flex-wrap: wrap">{ths}</div></div>'
            f'{grid}<div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">{diff_range(f["tiers"], 13)}<span style="font: 500 13px {BODY}; color: {INK2}">Hardest day {hard}</span></div>'
            + (f'<div>{exp_badge(exp)}</div>' if exp else '')
            + f'<div>{status(line, kind)}</div>{cta}</div>')
    wrap = f'<div style="background: {SURF}; border: 1px solid {LINE}; border-radius: 24px; overflow: hidden; {SH}">{mp}{body}</div>'
    if single:
        href = trip_href(q, plan.key, f['best']['start'], '/book' if f['best']['status'] == 'watch' and q.avail != 'all' else '/trip')
    else:
        href = U('/route', q, r=f['id'])
    return f'<a href="{href}" aria-label="{f["name"]}" style="display: block; text-decoration: none; color: inherit">{wrap}</a>'


def filter_chips(q):
    n = q.filter_count
    badge = (f'<span style="min-width: 20px; height: 20px; border-radius: 10px; background: {FOREST}; color: #fff; font: 700 11.5px {BODY}; display: inline-flex; align-items: center; justify-content: center">{n}</span>' if n else '')
    out = (f'<a href="{U("/filters", q)}" style="height: 40px; padding: 0 14px; border-radius: 20px; border: 1.5px solid {LINE2}; background: {SURF}; display: inline-flex; align-items: center; gap: 8px; font: 700 14px {BODY}; color: {INK}; text-decoration: none; flex: none">{ic("sliders", 18, INK)}Filters{badge}</a>')
    chip = lambda label, lead, href, aria: (
        f'<a href="{href}" aria-label="{aria}" style="height: 40px; padding: 0 12px 0 14px; border-radius: 20px; border: 1.5px solid {FOREST}; background: {SAGE_BG}; display: inline-flex; align-items: center; gap: 8px; font: 700 14px {BODY}; color: {FOREST}; cursor: pointer; text-decoration: none; white-space: nowrap; flex: none">{lead}{label}{ic("x", 16, FOREST, 2.4)}</a>')
    for d in q.difficulty:
        out += chip(d, bars(d, 13), U('/results', replace(q, difficulty=tuple(x for x in q.difficulty if x != d))), f'Remove {d} filter')
    if q.shape:
        t = SHAPES[q.shape]
        out += chip(t, '', U('/results', replace(q, shape='')), f'Remove {t} filter')
    if q.avail != 'open':
        t = 'All trips' if q.avail == 'all' else 'Watch only'
        out += chip(t, '', U('/results', replace(q, avail='open')), f'Remove {t} filter')
    return f'<div style="display: flex; gap: 8px; padding: 4px 16px 0; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none">{out}</div>'


SHAPES = {'loop': 'Loop', 'oab': 'Out and back', 'p2p': 'Point to point'}


def picks_title(net, q, n):
    """('12 routes', 'that stay at Hermit Creek') · ('3 routes', 'from Hermit to Bright Angel')"""
    from .search_pages import trailhead_name, camp_name
    bits = []
    if q.start and q.finish:
        bits.append(f'from {trailhead_name(net, q.start)} to {trailhead_name(net, q.finish)}' if q.start != q.finish
                    else f'that start and finish at {trailhead_name(net, q.start)}')
    elif q.start:
        bits.append(f'that start at {trailhead_name(net, q.start)}')
    elif q.finish:
        bits.append(f'that finish at {trailhead_name(net, q.finish)}')
    stays = q.stays()
    if stays:
        names = [camp_name(net, c).replace(' Campground', '') + (f' (night {k})' if k else '') for c, k in stays]
        bits.append(('staying at ' if bits else 'that stay at ') + _and(names))
    return (plural(n, "route") if n else 'No exact match'), ' '.join(bits)


def closed_note(net, hidden):
    n, sts = hidden
    if not n or not sts:
        return ''
    names = list(dict.fromkeys(CN.short_reason(x) for x in sts))
    reasons = escape(_and(names))
    return (f'<div style="margin: 0 16px 12px; display: flex; gap: 10px; align-items: flex-start; padding: 12px 14px; border-radius: 16px; background: {OCHRE_BG}; font: 500 12.5px/1.45 {BODY}; color: {OCHRE_INK}">'
            f'{ic("info", 18, OCHRE_INK)}<span><b>{plural(n, "trip")} hidden:</b> {reasons} {"is" if len(names) == 1 else "are"} closed (NPS).</span></div>')


def closest_section(net, q, closest):
    if not closest:
        return ''
    cards = []
    for o in closest:
        p = o['agg'].info.plan
        n = len(p.camps)
        a, z = o['start'], o['start'] + dt.timedelta(days=n)
        st = status('All nights open' if o['status'] == 'open' else 'A night to watch', 'open' if o['status'] == 'open' else 'low')
        camps_line = ' → '.join(escape(name_of(net, c)) for c in p.camps)
        body = (f'<div style="display: flex; justify-content: space-between; gap: 10px; align-items: flex-start"><div style="min-width: 0">'
                f'<div style="font: 700 12px {BODY}; color: {SAGE_INK}; text-transform: uppercase; letter-spacing: 0.06em">{escape(o["why"])}</div>'
                f'<div style="font: 800 16px/1.25 {HEAD}; margin-top: 3px">{escape(E.route_name(p))}</div>'
                f'<div style="font: 600 12.5px {BODY}; color: {INK2}; margin-top: 2px">{long_range(a, z)} · {days_nights(n)}</div></div>{st}</div>'
                f'<div style="font: 500 12.5px/1.4 {BODY}; color: {INK2}; margin-top: 8px">{camps_line}</div>')
        href = trip_href(o.get('query') or q, p.key, a)
        cards.append(f'<a href="{href}" style="display: block; text-decoration: none; color: inherit">{ccard(body, 14)}</a>')
    return (f'<div style="padding: 6px 0 0"><div style="font: 800 18px {HEAD}">Closest options</div>'
            f'<div style="font: 500 13px/1.4 {BODY}; color: {INK2}; margin-top: 2px">One change from what you picked.</div></div>' + ''.join(cards))


def results_page(net, q, res, asof, limit, hidden=(0, []), closest=()):
    ways = sum(r['ways'] for r in res)
    tb = topbar(U('/who', q if q.group is not None else replace(q, group=2)), search_pill(q))
    here = U('/results', q, lim=limit if limit > 4 else None)
    if q.chips:
        t1, t2 = picks_title(net, q, len(res))
        title = escape(t1)
        picks_line = f'<div style="font: 700 15px/1.35 {BODY}; color: {INK}; margin-top: 4px">{escape(t2)}</div>'
    else:
        title, picks_line = plural(len(res), "route"), ''
    sub = (f'{plural(ways, "way")} to camp {"them" if len(res) != 1 else "it"} · ' if res else '') + f'spots as of {asof}'
    if q.avail == 'all':
        sub += ' · most open nights first'
    head = (f'<div style="display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; padding: 18px 16px 12px">'
            f'<div><h1 style="margin: 0; font: 800 26px/1.1 {HEAD}; letter-spacing: -0.02em">{title}</h1>{picks_line}<div style="font: 500 13px/1.4 {BODY}; color: {INK2}; margin-top: 4px">{sub}</div></div>'
            f'<a href="{here}" aria-label="Re-check availability" style="width: 44px; height: 44px; border-radius: 22px; border: 1px solid {LINE}; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex: none">{ic("refresh", 19, INK)}</a></div>')
    cards = ''.join(result_card(net, q, f) for f in res[:limit])
    rest = len(res) - limit
    more_t = f'Show {min(rest, 10)} more route' + ('s' if min(rest, 10) != 1 else '')
    more = (f'<div style="padding: 0 0 8px">{pill_button(more_t, U("/results", q, lim=limit + 10), "route", chevron=False)}</div>' if rest > 0 else '')
    none = ''
    if not res and closest:
        none = f'<div style="font: 500 14px/1.45 {BODY}; color: {INK2}">No trip matches every pick for these dates.</div>'
    lst = (f'<div style="display: flex; flex-direction: column; gap: 16px; padding: 0 16px 24px">{none}{cards}{more}'
           f'{closest_section(net, q, closest)}</div>')
    return phone('TREKK · Results', tb + filter_chips(q) + head + closed_note(net, hidden), lst)


# ================= FILTERS =================
def filters_page(q, counts, back_href):
    def link(**ch):
        return U('/filters', replace(q, **ch))

    def diff_opt(t):
        on = t in q.difficulty
        nd = tuple(x for x in DIFFS if (x in q.difficulty) != (x == t))       # tap toggles this level
        c = counts['difficulty'][t]
        if c['miles']:
            mi = f'{int(c["miles"][0])}–{int(-(-c["miles"][1] // 1))} mi' if int(c['miles'][0]) != int(-(-c['miles'][1] // 1)) else f'{c["miles"][0]:.0f} mi'
            ft = f'≤ {-(-c["gain"] // 100) * 100:,} ft up'
        else:
            mi, ft = 'No trips', 'for this search'
        chk = f'<span style="position: absolute; top: 8px; right: 8px">{CHECK.replace("22px", "18px").replace("11px", "9px")}</span>' if on else ''
        return (f'<a href="{link(difficulty=nd)}" role="button" aria-pressed="{"true" if on else "false"}" style="position: relative; border-radius: 16px; border: {"2px solid " + FOREST if on else "1.5px solid " + LINE2}; background: {SAGE_BG if on else SURF}; '
                f'padding: 12px 10px; display: flex; flex-direction: column; align-items: flex-start; gap: 6px; cursor: pointer; font-family: {BODY}; text-align: left; text-decoration: none; box-sizing: border-box">{chk}{bars(t, 14)}'
                f'<span style="font: 700 15px {BODY}; color: {INK}">{t}</span><span style="font: 500 12px/1.35 {BODY}; color: {INK2}">{mi}<br>{ft}</span></a>')
    diff = f'<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px">{"".join(diff_opt(t) for t in DIFFS)}</div>'

    def radio(t, sub, on, href):
        dot = f'<span style="width: 22px; height: 22px; border-radius: 11px; box-sizing: border-box; border: {"7px solid " + FOREST if on else "2px solid " + LINE2}; background: #fff; flex: none; margin-top: 1px"></span>'
        return (f'<a href="{href}" role="radio" aria-checked="{"true" if on else "false"}" style="display: flex; gap: 12px; align-items: flex-start; padding: 14px; border-radius: 16px; border: {"2px solid " + FOREST if on else "1.5px solid " + LINE2}; background: {SAGE_BG if on else SURF}; text-align: left; cursor: pointer; font-family: {BODY}; width: 100%; box-sizing: border-box; text-decoration: none">'
                f'{dot}<span style="display: flex; flex-direction: column; gap: 2px"><span style="font: 700 15px {BODY}; color: {INK}">{t}</span><span style="font: 500 13px/1.4 {BODY}; color: {INK2}">{sub}</span></span></a>')
    open_sub = f'Every night is open. {plural(counts["open"], "trip")} you can book today.'
    all_sub = (f'Also trips with full or walk-up nights ({plural(max(counts["all"] - counts["open"], 0), "more trip")}), '
               f'sorted by most open nights. We can alert you when full nights open.')
    avail = (f'<div role="radiogroup" style="display: flex; flex-direction: column; gap: 8px">'
             f'{radio("Show only available", open_sub, q.avail == "open", link(avail="open"))}'
             f'{radio("Show all trips", all_sub, q.avail != "open", link(avail="all"))}</div>')

    def chip(t, on, href, n=None):
        c = f'<span style="font: 600 12px {BODY}; color: {INK3 if not on else SAGE_INK}">{n}</span>' if n is not None else ''
        return (f'<a href="{href}" role="button" aria-pressed="{"true" if on else "false"}" style="height: 40px; padding: 0 14px; border-radius: 20px; border: {"2px solid " + FOREST if on else "1.5px solid " + LINE2}; background: {SAGE_BG if on else SURF}; '
                f'display: inline-flex; align-items: center; gap: 7px; font: 700 14px {BODY}; color: {INK}; cursor: pointer; white-space: nowrap; text-decoration: none; box-sizing: border-box">{t}{c}</a>')

    def sec(t, sub, inner):
        s = f'<div style="font: 500 13px/1.4 {BODY}; color: {INK2}; margin-top: 2px">{sub}</div>' if sub else ''
        return f'<section style="padding: 16px 20px; display: flex; flex-direction: column; gap: 12px; border-bottom: 1px solid {LINE}"><div><h2 style="margin: 0; font: 700 16px {BODY}">{t}</h2>{s}</div>{inner}</section>'
    sh = counts['shape']
    shapes = (chip('Any', q.shape == '', link(shape=''), f'{sh[""]:,}') + chip('Loop', q.shape == 'loop', link(shape='loop'), f'{sh["loop"]:,}')
              + chip('Out and back', q.shape == 'oab', link(shape='oab'), f'{sh["oab"]:,}')
              + chip('Point to point', q.shape == 'p2p', link(shape='p2p'), f'{sh["p2p"]:,}'))
    sorts = ''.join(chip(t, q.sort == k, link(sort=k)) for k, t in (('best', 'Best match'), ('spots', 'Most spots open'), ('shortest', 'Shortest'), ('easiest', 'Easiest')))
    content = (f'<div style="height: 44px; background: rgba(29,36,27,0.35)"></div>'
               f'<div style="background: {SURF}; border-radius: 28px 28px 0 0; min-height: 800px">'
               f'<div style="display: flex; align-items: center; justify-content: space-between; padding: 8px 8px 2px; border-bottom: 1px solid {LINE}">'
               f'<a href="{back_href}" aria-label="Close filters" style="width: 44px; height: 44px; display: inline-flex; align-items: center; justify-content: center">{ic("x", 22, INK, 2.2)}</a>'
               f'<h1 style="margin: 0; font: 800 18px {HEAD}">Filters</h1><a href="{link(difficulty=(), shape="", avail="open", sort="best")}" style="height: 44px; padding: 0 12px; display: inline-flex; align-items: center; font: 700 15px {BODY}; color: {TEAL}; text-decoration: none">Reset</a></div>'
               + sec('Difficulty', 'Optional. Based on your hardest day. Pick one or more.', diff)
               + sec('Availability', None, avail)
               + sec('Trip shape', None, f'<div style="display: flex; gap: 8px; flex-wrap: wrap">{shapes}</div>')
               + sec('Sort by', None, f'<div style="display: flex; gap: 8px; flex-wrap: wrap">{sorts}</div>')
               + '</div>')
    total = counts['total']
    foot = bar(btn_primary(f'Show {plural(total, "trip")}', U('/results', q), None))
    return phone('TREKK · Filters', '', content, foot)


# ================= WAYS TO CAMP (options) =================
def legs(net, plan, full=(), nights=None):
    """One row per day: 'Day 1 · Hermit Creek · 8.2 mi' then '↑0 ft ↓3,740 ft · 3 sites left'."""
    rows = []
    for i, d in enumerate(plan.days):
        last = i == len(plan.days) - 1
        if d.layover:
            dest = f'{icon("moon", 14, SKY_INK, 2)}<span style="overflow: hidden; text-overflow: ellipsis">Rest day at {name_of(net, d.b)}</span>'
        elif last:
            dest = f'{icon("flag", 14, INK2, 2.2)}<span style="overflow: hidden; text-overflow: ellipsis">{name_of(net, d.b)}</span>'
        else:
            dest = f'{icon("tent", 14, FOREST, 2)}<span style="overflow: hidden; text-overflow: ellipsis">{name_of(net, d.b)}</span>'
        bits = [] if d.layover else [f'↑{d.gain:,} ft', f'↓{d.loss:,} ft']
        x = nights[i] if nights and i < len(nights) and not last else None
        site = ''
        if x is not None:
            if x.status == E.OPEN:
                site = f'<span style="color: {SAGE_INK}; font-weight: 700">{plural(x.spots, "site")} left</span>'
            else:
                word = {E.WATCH_FULL: 'Full', E.WALKUP: 'Walk-up only', E.CLOSED: 'Not online', E.UNRELEASED: 'Not released'}.get(x.status, 'Not open')
                site = f'<span style="flex: none; height: 18px; padding: 0 7px; border-radius: 9px; background: {YEL}; color: {INK}; font: 700 10.5px {BODY}; display: inline-flex; align-items: center">{word}</span>'
        elif (i + 1) in full:
            site = f'<span style="flex: none; height: 18px; padding: 0 7px; border-radius: 9px; background: {YEL}; color: {INK}; font: 700 10.5px {BODY}; display: inline-flex; align-items: center">Not open yet</span>'
        sub = ' · '.join(bits)
        rows.append(f'<div style="display: flex; flex-direction: column; gap: 1px">'
                    f'<div style="display: flex; align-items: center; gap: 10px; min-height: 24px">'
                    f'<span style="width: 46px; flex: none; height: 22px; border-radius: 11px; background: {DAY[i % len(DAY)]}; color: #fff; font: 700 11px {BODY}; display: inline-flex; align-items: center; justify-content: center">Day {i + 1}</span>'
                    f'<span style="flex: 1 1 auto; min-width: 0; display: inline-flex; align-items: center; gap: 6px; font: 600 13.5px {BODY}; color: {INK}; white-space: nowrap; overflow: hidden">{dest}</span>'
                    f'<span style="flex: none; font: 800 14px {HEAD}; color: {INK}">{"Rest" if d.layover else f"{d.miles:.1f} mi"}</span></div>'
                    f'<div style="display: flex; align-items: center; gap: 8px; padding-left: 56px; font: 600 12px {BODY}; color: {INK2}; flex-wrap: wrap">'
                    f'{f"<span>{sub}</span>" if sub else ""}{(" · " if sub and site else "") + site}</div></div>')
    return f'<div style="display: flex; flex-direction: column; gap: 6px" aria-label="Each day: miles, elevation and campsites left">{"".join(rows)}</div>'


def nights_of(svc, plan, start, group):
    lk = svc.lookup(group)
    return [lk.night(c, start + dt.timedelta(days=i)) for i, c in enumerate(plan.camps)]


def option_card(svc, net, q, o, first=False):
    plan, st = o['agg'].info.plan, o['agg'].info.stats
    n = len(plan.camps)
    a, z = o['start'], o['start'] + dt.timedelta(days=n)
    nights = nights_of(svc, plan, a, q.group_size)
    full = tuple(i + 1 for i, x in enumerate(nights) if x.status != E.OPEN)
    if not full:
        stt = status('1 night open' if n == 1 else f'All {n} nights open')
    elif len(full) == 1:
        stt = status(f'Night {full[0]} is {"full" if nights[full[0] - 1].status == E.WATCH_FULL else "not open"}', 'low')
    else:
        stt = status(f'{n - len(full)} of {n} nights open', 'low')
    head = (f'<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 10px"><div><div style="font: 800 17px/1.2 {HEAD}">{long_range(a, z)}</div>'
            f'<div style="font: 600 13px {BODY}; color: {INK2}; margin-top: 3px">{days_nights(n)} · {st["miles"]:.1f} mi · {st["gain"]:,} ft gain</div></div>{stt}</div>')
    prof = (f'<div style="padding: 10px 10px 4px; border-radius: 16px; background: {BG}"><div style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em; padding: 0 2px 4px">Elevation</div>'
            f'{elev_svg(net, plan, 300, 92, full=full)}</div>')
    c = ccard(f'<div style="display: flex; flex-direction: column; gap: 12px">{head}{legs(net, plan, full, nights)}{prof}</div>', 16,
              f'border: {"2px solid " + FOREST if first else "1px solid " + LINE}')
    href = trip_href(q, plan.key, a, '/book' if o['status'] == 'watch' and q.avail != 'all' else '/trip')
    return f'<a href="{href}" style="display: block; text-decoration: none; color: inherit">{c}</a>'


def options_page(svc, net, q, f, opts, watch, order, limit):
    best = opts[0]['agg'].info.plan if opts else f['best']['agg'].info.plan
    tb = topbar(U('/results', q), '')
    oab = E.shape_detail(best) == 'Out and back'
    intro = (f'<div style="padding: 4px 16px 0; display: flex; flex-direction: column; gap: 6px"><div style="display: flex; gap: 6px; flex-wrap: wrap">{tag(f["shape"])}{reason_chips(f.get("reasons") or [])}</div>'
             f'<h1 style="margin: 0; font: 800 26px/1.1 {HEAD}; letter-spacing: -0.02em">{f["name"]}</h1>'
             f'<div style="font: 500 14px/1.45 {BODY}; color: {INK2}">{plural(f["ways"], "way")} to camp this route. Same trail and trailheads. Each plan stops at different campsites.</div></div>'
             f'<div style="padding: 14px 16px 0">{route_map(358, 160, best, pins=True, radius=20, landmarks=True)}</div>'
             f'<div style="padding: 10px 16px 0">{legend_row(arrows=not oab, landmarks=bool(K.plan_landmarks(best)))}</div>')
    sort = (f'<div style="display: flex; gap: 8px; padding: 14px 16px 12px; overflow-x: auto; scrollbar-width: none">'
            + ''.join(f'<a href="{U("/route", q, r=f["id"], o=k if k != "spots" else None)}" role="button" aria-pressed="{"true" if order == k else "false"}" style="height: 38px; padding: 0 14px; border-radius: 19px; border: {"2px solid " + FOREST if order == k else "1.5px solid " + LINE2}; background: {SAGE_BG if order == k else SURF}; font: 700 13.5px {BODY}; color: {INK}; white-space: nowrap; cursor: pointer; flex: none; display: inline-flex; align-items: center; text-decoration: none; box-sizing: border-box">{t}</a>'
                      for k, t in (('spots', 'Most spots open'), ('miles', 'Fewest miles'), ('easy', 'Easiest')))
            + '</div>')
    cards = ''.join(option_card(svc, net, q, o, i == 0 and order == 'spots') for i, o in enumerate(opts[:limit]))
    shown = {o['agg'].info.plan.key for o in opts[:limit] if o['status'] == 'watch'}
    wl = [w for w in watch if w['agg'].info.plan.key not in shown][:3] if q.avail == 'open' else []
    wsec = ''
    if wl:
        wsec = (f'<div style="padding: 10px 2px 0"><div style="font: 800 17px {HEAD}">Other dates, one night to watch</div><div style="font: 500 13px/1.4 {BODY}; color: {INK2}; margin-top: 2px">We alert you the moment the full night opens.</div></div>'
                + ''.join(option_card(svc, net, q, w) for w in wl))
    rest = len(opts) - limit
    more = pill_button(f'Show {min(rest, 20)} more', U('/route', q, r=f['id'], o=order if order != 'spots' else None, lim=limit + 20), 'tent', chevron=False) if rest > 0 else ''
    body = f'<div style="display: flex; flex-direction: column; gap: 14px; padding: 0 16px 24px">{cards}{more}{wsec}</div>'
    return phone('TREKK · Ways to camp it', tb + intro + sort, body)


# ================= TRIP DETAIL =================
LABEL_OVERRIDES = {     # hand-placed map labels from the wireframe, by plan
    'TH-HER>BM7-BL7-CIG>TH-BA': [(('BM7', 'Hermit Creek', 'Night 1'), dict(dx=-14, dy=-62, fs=11)),
                                 (('BL7', 'Monument Creek', 'Night 2'), dict(dx=10, dy=30, fs=11)),
                                 (('CIG', 'Havasupai Gardens', 'Night 3'), dict(dx=12, dy=-70, anchor='end', fs=11)),
                                 (('TH-HER', 'Hermit TH', 'Start'), dict(dx=16, dy=16, dark=True, fs=11)),
                                 (('TH-BA', 'Bright Angel TH', 'Finish'), dict(dx=-16, dy=18, anchor='end', dark=True, fs=11))],
}


def auto_labels(plan, m, net=None):
    """Night and trailhead labels placed away from the middle of the map, alternating above / below."""
    nm = (lambda c: name_of(net, c)) if net is not None else (lambda c: NAMES.get(c, c))
    cx = m.x0 + m.cw / 2
    out, seen = [], {}
    for i, c in enumerate(plan.camps):
        if c in seen:                                 # layover: one label for both nights
            prev = out[seen[c]]
            prev[0] = (c, prev[0][1], prev[0][2] + f' & {i + 1}')
            continue
        x, _ = P(c)
        right = x > cx
        above = i % 2 == 0
        kw = dict(dx=(12 if right else -14), dy=(-62 if above else 30), fs=11, anchor=('end' if right else 'start'))
        seen[c] = len(out)
        out.append([(c, nm(c), f'Night {i + 1}'), kw])
    s, e = plan.start, plan.end
    for code, word in ((s, 'Start' if s != e else 'Start · Finish'), (e, 'Finish')):
        if code == e and s == e and word == 'Finish':
            continue
        x, _ = P(code)
        right = x > cx
        out.append([(code, nm(code), word), dict(dx=(-16 if right else 16), dy=16, dark=True, fs=11, anchor=('end' if right else 'start'))])
    return [tuple(x) for x in out]


def detail_map(plan, back_href, share_url, net=None):
    days = plan_points(plan)
    allp = [p for d in days for p in d]
    xs = [p[0] for p in allp]; ys = [p[1] for p in allp]
    m = Map(390, 320, bbox=(min(xs), min(ys), max(xs), max(ys)), pad=48)
    arrows = E.shape_detail(plan) != 'Out and back'
    for i, d in enumerate(days):
        m.route(d, DAY[i % len(DAY)], width=5, arrows=arrows, every=95)
    m.th(plan.start)
    if plan.end != plan.start:
        m.th(plan.end)
    for i, c in enumerate(plan.camps):
        m.pin(c, n=i + 1, scale=1.1)
    for a, kw in LABEL_OVERRIDES.get(plan.key) or auto_labels(plan, m, net):
        m.label(*a, **kw)
    for lm in K.plan_landmarks(plan):                 # sights: icon always, name only where it doesn't collide
        if m.inside(*lm['xy']):
            m.landmark(lm, label=True)
    ov = (f'<div style="position: absolute; left: 16px; top: 12px"><a href="{back_href}" aria-label="Back" style="width: 44px; height: 44px; border-radius: 22px; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; {SH}">{ic("chev-l", 20, INK, 2.3)}</a></div>'
          f'<div style="position: absolute; right: 16px; top: 12px"><button type="button" data-share="{escape(share_url)}" data-title="{escape(E.route_name(plan))}" aria-label="Share trip" style="width: 44px; height: 44px; border-radius: 22px; border: none; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; {SH}">{ic("share", 19, INK)}</button></div>')
    return m.html(f'{E.route_name(plan)} route map', 0, ov)


def night_status_pill(x):
    if x.status == E.OPEN:
        return status(plural(x.spots, 'spot'))
    return status({E.WATCH_FULL: 'Full', E.WALKUP: 'Walk-up only', E.CLOSED: 'Not offered online',
                   E.UNRELEASED: 'Not released'}[x.status], 'low')


def water_line(w):
    """'Water: Monument Creek · flows year-round · treat it' with a colour for how reliable it is."""
    if not w:
        return ''
    col = {'good': SKY_INK, 'ok': SKY_INK, 'low': OCHRE_INK, 'none': '#9C0006'}[w['level']]
    warn = ''
    if w['level'] == 'none':
        warn = f'<div style="font: 700 12px/1.4 {BODY}; color: #9C0006; margin-top: 2px">Dry camp: carry all the water you need for the night and the next morning.</div>'
    elif w['level'] == 'low':
        warn = f'<div style="font: 600 12px/1.4 {BODY}; color: {OCHRE_INK}; margin-top: 2px">Not reliable: carry extra and check with the Backcountry Information Center.</div>'
    note_ = f'<div style="font: 600 11.5px/1.4 {BODY}; color: {INK3}; margin-top: 1px">{escape(w["note"])}</div>' if w.get('note') else ''
    return (f'<div style="display: flex; gap: 8px; align-items: flex-start; font: 600 13px/1.4 {BODY}; color: {col}">{ic("water", 15, col)}'
            f'<div style="min-width: 0"><span>Water: {escape(w["line"])}</span>{note_}{warn}</div></div>')


def see_line(lms):
    if not lms:
        return ''
    names = ', '.join(escape(lm['name']) + (' (side trip)' if lm.get('side_trip') else '') for lm in lms)
    return (f'<div style="display: flex; gap: 8px; align-items: flex-start; font: 600 13px/1.4 {BODY}; color: {OCHRE_INK}">{lm_svg_inline(15, lms[0].get("kind", "viewpoint"))}'
            f'<span>You’ll see: {names}</span></div>')


def day_row(net, plan, i, d, date, night, last, ctx=None):
    ctx = ctx or {}
    line = '' if last else f'<div style="position: absolute; left: 17px; top: 40px; bottom: -6px; width: 2px; background: {LINE2}"></div>'
    hike_out = i == len(plan.days) - 1
    if hike_out:
        el = net.trailheads[d.b]['elevation_ft']
        end_r = f'<span style="font: 500 13px {BODY}; color: {INK2}">{el:,} ft</span>'
        what = f'Finish at {name_of(net, d.b)}'
    else:
        end_r = night_status_pill(night)
        what = f'Camp at {name_of(net, d.b)}'
    end = (f'<div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 12px; border-radius: 14px; background: {SURF}; border: 1px solid {LINE}">'
           f'<span style="display: inline-flex; align-items: center; gap: 6px; font: 700 14px {BODY}">{ic("flag" if hike_out else "tent", 16, FOREST)}{what}</span>{end_r}</div>')
    if d.layover:
        middle = (f'<div style="font: 700 16px/1.3 {BODY}">Rest day at {name_of(net, d.b)}</div>'
                  f'<div style="font: 500 13px {BODY}; color: {INK2}">No hiking. Explore near camp.</div>')
    else:
        middle = (f'<div style="font: 700 16px/1.3 {BODY}">{name_of(net, d.a)} → {name_of(net, d.b)}</div>'
                  f'<div style="display: flex; gap: 12px; flex-wrap: wrap; font: 600 13px {BODY}">'
                  f'<span style="display: inline-flex; gap: 5px; align-items: center">{ic("route", 15, INK2)}{d.miles:g} mi</span>'
                  f'<span style="display: inline-flex; gap: 5px; align-items: center">{ic("gain", 15, INK2)}{d.gain:,} ft elevation gain</span>'
                  f'<span style="display: inline-flex; gap: 5px; align-items: center">{ic("loss", 15, INK2)}{d.loss:,} ft elevation loss</span></div>'
                  f'<div>{diff_badge(E.tier(d.effort), None, 12)}</div>')
    extra = see_line(K.day_landmarks(d))
    if not hike_out:
        extra += water_line(K.water(d.b, ctx.get('cond'), ctx.get('reports'), date))
    return (f'<div style="position: relative; display: flex; gap: 14px; padding-bottom: 20px">{line}'
            f'<div style="width: 36px; height: 36px; border-radius: 18px; background: {DAY[i % len(DAY)]}; color: #fff; font: 800 15px {HEAD}; display: flex; align-items: center; justify-content: center; flex: none; position: relative; box-shadow: 0 0 0 4px {BG}">{i + 1}</div>'
            f'<div style="flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 7px">'
            f'<div style="font: 600 12px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">Day {i + 1} · {day_name(date)}</div>'
            f'{middle}{extra}{end}</div></div>')


def avail_box(trip, asof):
    n = len(trip.nights)
    if trip.status == 'open':
        return (f'<div style="display: flex; gap: 12px; align-items: center; padding: 14px 16px; border-radius: 20px; background: {SAGE_BG}; border: 1px solid #D3DEC0">'
                f'<span style="width: 36px; height: 36px; border-radius: 18px; background: {SAGE_INK}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("check", 20, "#FFFFFF", 2.6)}</span>'
                f'<div style="flex: 1 1 auto"><div style="font: 700 15px {BODY}">{"1 night open" if n == 1 else f"All {n} nights open"}</div><div style="font: 500 12.5px {BODY}; color: {SAGE_INK}">Checked {asof} · fewest spots: {trip.fewest_spots}</div></div></div>')
    bad = [i + 1 for i, x in enumerate(trip.nights) if x.status != E.OPEN]
    if trip.status == 'watch':
        if len(bad) == 1:
            t, sub = f'Night {bad[0]} is full', f'Checked {asof} · we can alert you if it opens'
        else:
            t, sub = f'Nights {_and([str(b) for b in bad])} are full', f'Checked {asof} · we can alert you when they all open'
    elif trip.status == 'walkup':
        walk = [i for i in bad if trip.nights[i - 1].status == E.WALKUP]
        t = f'Night {_and([str(b) for b in walk])} {"is" if len(walk) == 1 else "are"} walk-up only'
        sub = f'Checked {asof} · not sold online; see how to request it when you book'
    else:
        t = 'Not bookable right now'
        sub = f'Checked {asof} · ' + ', '.join(f'night {i}: {trip.nights[i - 1].status}' for i in bad)
    return (f'<div style="display: flex; gap: 12px; align-items: center; padding: 14px 16px; border-radius: 20px; background: {OCHRE_BG}; border: 1px solid #EDD3B6">'
            f'<span style="width: 36px; height: 36px; border-radius: 18px; background: {OCHRE_INK}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("bell" if trip.status == "watch" else "info", 19, "#FFFFFF", 2.4)}</span>'
            f'<div style="flex: 1 1 auto"><div style="font: 700 15px {BODY}">{t}</div><div style="font: 500 12.5px {BODY}; color: {OCHRE_INK}">{sub}</div></div></div>')


def cost_rows(det, group, n):
    c = det['cost']
    rows = [('Permit fee', f'${c["permit"]:,}'), (f'Camping · {plural(group, "person").replace("persons", "people")} × {plural(n, "night")} × ${E.FEE_PER_PERSON_NIGHT}', f'${c["camping"]:,}')]
    return (f'<div style="margin-top: 14px; padding-top: 12px; border-top: 1px solid {LINE}; display: flex; flex-direction: column; gap: 8px">'
            f'<div style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">Estimated cost</div>'
            + ''.join(f'<div style="display: flex; justify-content: space-between; gap: 10px; font: 500 14px {BODY}"><span style="color: {INK2}">{a}</span><span style="font-weight: 700">{b}</span></div>' for a, b in rows)
            + f'<div style="display: flex; justify-content: space-between; font: 800 16px {BODY}; padding-top: 4px"><span>Total</span><span>${c["total"]:,}</span></div>'
            f'<div style="font: 500 12px/1.4 {BODY}; color: {INK3}">{c["note"]}</div></div>')


def warn_box(title, text, kind='low'):
    bg, fg, bd = (OCHRE_BG, OCHRE_INK, '#EDD3B6') if kind == 'low' else ('#FBE3DF', '#9C0006', '#F1C2BA')
    return (f'<div style="display: flex; gap: 12px; align-items: flex-start; padding: 14px 16px; border-radius: 20px; background: {bg}; border: 1px solid {bd}">'
            f'{ic("info", 20, fg, 2.2)}<div style="flex: 1 1 auto; min-width: 0"><div style="font: 700 14.5px {BODY}; color: {fg}">{title}</div>'
            f'<div style="font: 500 12.5px/1.45 {BODY}; color: {fg}; margin-top: 2px">{text}</div></div></div>')


def conditions_boxes(net, plan, ctx):
    """Closures that block this trip (red) and closure notices TREKK couldn't map but that mention it (ochre)."""
    cond = (ctx or {}).get('cond')
    if cond is None:
        return ''
    out = ''
    blocked = CN.why_blocked(plan, cond, (ctx or {}).get('today'))
    pd = cond.page_date()
    when = f'NPS, {pd:%b} {pd.day}' if pd else 'NPS'
    if blocked:
        out += warn_box('Part of this trip is closed', ' '.join(escape(x.text) for x in blocked[:2]) + f' ({when})', 'bad')
    for x in CN.unclear_for(plan, cond)[:2]:
        out += warn_box('Check this NPS notice', escape(x.text) + f' ({when}). Confirm with the Backcountry Information Center.')
    if cond.seeded or not cond.checked_at:
        pass
    return out


def experience_card(net, plan, start):
    ex = K.experience(net, plan, start)
    heat = (f'<div style="margin-top: 10px; padding: 10px 12px; border-radius: 12px; background: #FBE3DF; font: 600 12.5px/1.45 {BODY}; color: #9C0006">{escape(ex["heat"])}</div>'
            if ex['heat'] else '')
    return ccard(f'<div style="display: flex; gap: 12px; align-items: flex-start">{tile("users", SKY_BG, SKY_INK, 40)}'
                 f'<div style="min-width: 0"><div style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">Experience · NPS {ex["zone"]} zone</div>'
                 f'<div style="font: 700 16px/1.3 {BODY}; margin-top: 2px">{escape(ex["label"])}</div>'
                 f'<div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin-top: 2px">{escape(ex["about"])}</div></div></div>{heat}', 16)


def water_card(net, plan, start, ctx):
    wp = K.water_plan(net, plan, (ctx or {}).get('cond'), (ctx or {}).get('reports'), start)
    rows = ''
    for i, (c, w) in enumerate(wp['nights']):
        lvl = (w or {}).get('level')
        col = {'good': SAGE_INK, 'ok': SKY_INK, 'low': OCHRE_INK, 'none': '#9C0006'}.get(lvl, INK3)
        word = {'good': 'Reliable', 'ok': 'River', 'low': 'Seasonal', 'none': 'Dry'}.get(lvl, 'Ask BIC')
        rows += (f'<div style="display: flex; justify-content: space-between; gap: 10px; padding: 7px 0; border-top: 1px solid {LINE}; font: 500 13.5px {BODY}">'
                 f'<span style="min-width: 0"><b>Night {i + 1}</b> · {escape(name_of(net, c))}<span style="display: block; font: 500 12px/1.4 {BODY}; color: {INK2}">{escape(w["source"]) if w else "No water details yet"}</span></span>'
                 f'<span style="flex: none; font: 700 12.5px {BODY}; color: {col}">{word}</span></div>')
    cond = (ctx or {}).get('cond')
    pd = cond.page_date() if cond else None
    src = f'Piped water status from the NPS ({pd:%b} {pd.day}).' if pd else 'Piped water status from the NPS.'
    return ccard(f'<div style="display: flex; gap: 10px; align-items: center">{ic("water", 20, SKY_INK)}<span style="font: 700 15px {BODY}">{escape(wp["summary"])}</span></div>'
                 f'<div style="margin-top: 8px">{rows}</div>'
                 f'<div style="margin-top: 8px; font: 500 12px/1.45 {BODY}; color: {INK3}">{src} Natural sources from NPS trail guides and recent hiker reports. Always carry a way to treat water.</div>', 16)


def detail_page(net, q, trip, back_href, asof, share_url, ctx=None):
    plan, group = trip.plan, q.group_size
    det = E.detail(net, trip, group)
    st = det['stats']
    n = len(plan.camps)
    key = ''.join(f'<div style="display: flex; flex-direction: column; gap: 5px; min-width: 0"><span style="height: 5px; border-radius: 3px; background: {DAY[i % len(DAY)]}"></span><span style="font: 700 12px {BODY}">Day {i + 1}</span><span style="font: 500 12px {BODY}; color: {INK2}">{"Rest" if d.layover else f"{d.miles:g} mi"}</span></div>' for i, d in enumerate(plan.days))
    hd = st['hardest_day']
    miles, gain = f'{st["miles"]:.1f}', f'{st["gain"]:,}'
    hd_miles, hd_gain = f'{hd["miles"]:g}', f'{hd["gain"]:,}'
    stats = (f'<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px 12px">'
             f'<div style="display: flex; flex-direction: column; gap: 3px; min-width: 0"><span style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">Length</span>'
             f'<span style="font: 800 16px/1.15 {HEAD}; color: {INK}; white-space: nowrap">{n + 1} days</span><span style="font: 600 11.5px {BODY}; color: {INK2}">{plural(n, "night")}</span></div>'
             f'{statcol("Miles", miles)}{statcol("Elevation gain", gain, "ft")}'
             f'<div style="display: flex; flex-direction: column; gap: 6px"><span style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">Difficulty</span>{diff_badge(st["difficulty"], None, 14)}</div>'
             f'{statcol("Hardest day", hd_miles, "mi")}{statcol("Elevation Gain", hd_gain, "ft")}</div>')
    th = det['trailheads']
    same = plan.start == plan.end
    ths = ccard(f'''<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px">
<div style="display: flex; gap: 10px">{th_svg_inline(22)}<div><div style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">Start</div><div style="font: 700 14px/1.3 {BODY}">{th["start"]}</div><div style="font: 500 12px {BODY}; color: {INK2}">{th["start_ft"]:,} ft</div></div></div>
<div style="display: flex; gap: 10px">{th_svg_inline(22)}<div><div style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">Finish</div><div style="font: 700 14px/1.3 {BODY}">{th["finish"]}</div><div style="font: 500 12px {BODY}; color: {INK2}">{th["finish_ft"]:,} ft</div></div></div></div>
<div style="margin-top: 12px; display: flex; gap: 8px; align-items: center; font: 500 13px {BODY}; color: {INK2}">{ic("bus" if not same else "check", 17, INK2)}{"Different trailheads. Plan a ride between them." if not same else "Same start and finish. No ride needed."}</div>''', 16)
    dates = [trip.start + dt.timedelta(days=i) for i in range(len(plan.days))]
    itin = ''.join(day_row(net, plan, i, d, dates[i], trip.nights[i] if i < n else None, i == len(plan.days) - 1, ctx) for i, d in enumerate(plan.days))
    perm_rows = [(f'Night {i + 1}', f'{x.place} · {name_of(net, x.place)}') for i, x in enumerate(trip.nights)]
    permit = ccard(f'''<div style="font: 700 15px {BODY}">Grand Canyon backcountry permit</div><div style="font: 500 13px {BODY}; color: {INK2}; margin-top: 3px">Booked on Recreation.gov · trip leader must be 18+</div>
<div style="margin-top: 12px; display: flex; flex-direction: column; gap: 8px">{''.join(f'<div style="display: flex; justify-content: space-between; font: 500 14px {BODY}"><span style="color: {INK2}">{a}</span><span style="font-weight: 700">{b}</span></div>' for a, b in perm_rows)}</div>
{cost_rows(det, group, n)}''', 16)
    el = det['elevation']
    elev_sub = f'Lowest camp {el["lowest_camp_ft"]:,} ft · highest point {el["highest_point_ft"]:,} ft'
    hero = detail_map(plan, back_href, share_url, net)
    cboxes = conditions_boxes(net, plan, ctx)
    content = (f'{hero}<div style="display: grid; grid-template-columns: repeat({len(plan.days)}, minmax(0, 1fr)); gap: 10px; padding: 12px 16px; background: {SURF}; border-bottom: 1px solid {LINE}">{key}</div>'
               f'<div style="padding: 18px 16px 0; display: flex; flex-direction: column; gap: 6px"><h1 style="margin: 0; font: 800 26px/1.1 {HEAD}; letter-spacing: -0.02em">{det["name"]}</h1>'
               f'<div style="font: 500 14px {BODY}; color: {INK2}">{long_range(trip.start, trip.end)} · {plural(group, "person").replace("persons", "people")}</div></div>'
               f'<div style="padding: 14px 16px 0">{ccard(stats, 18)}</div><div style="padding: 12px 16px 0">{avail_box(trip, asof)}</div>'
               + (f'<div style="padding: 12px 16px 0; display: flex; flex-direction: column; gap: 10px">{cboxes}</div>' if cboxes else '')
               + f'<div style="padding: 12px 16px 0">{ths}</div>'
               f'<div style="padding: 12px 16px 0">{experience_card(net, plan, trip.start)}</div>'
               f'{section("Elevation", elev_sub)}<div style="padding: 0 16px">{ccard(elev_svg(net, plan, 324, 150, big=True), 14)}</div>'
               f'{section("Itinerary")}<div style="padding: 0 16px">{itin}</div>'
               f'{section("Water")}<div style="padding: 0 16px">{water_card(net, plan, trip.start, ctx)}</div>'
               f'{section("Permit")}<div style="padding: 0 16px 28px">{permit}</div>')
    book = trip_href(q, plan.key, trip.start, '/book')
    if trip.status == 'open':
        foot = bar(btn_primary('Book this trip', book, 'tent'))
    elif trip.status == 'watch':
        foot = bar(btn_primary('Watch this trip', book, 'bell'))
    elif trip.status == 'walkup':
        foot = bar(btn_primary('How to book this trip', book, 'tent'))
    else:
        foot = bar(btn_primary('Find other dates', U('/route', q, r=folder_id(plan)), 'cal'))
    return phone(f'TREKK · {det["name"]}', '', content, foot)


# ================= BOOK =================
def row_label(division_name):
    """'BM7 - Hermit Creek - Campsite - LARGE GROUP' -> 'BM7 – Hermit Creek – LARGE GROUP' (how the row starts on Recreation.gov)."""
    parts = [p.strip() for p in (division_name or '').split(' - ') if p.strip()]
    if not parts:
        return ''
    out = ' – '.join(parts[:2])
    low = division_name.lower()
    if 'large or small group' in low:
        out += ' – Large or Small Group'
    elif 'large group' in low:
        out += ' – LARGE GROUP'
    return out


def walkup_block(trip, today):
    """'Date not bookable online?' - only when it applies to this trip:
    starts in the next 4 days (walk-up at the Backcountry Information Center), or a night on the itinerary is
    walk-up only / not online and the start is 5+ days out (Hiker Information Form by email)."""
    lk = f'color: {TEAL}; font-weight: 700; text-decoration: underline; text-underline-offset: 2px'
    soon = trip.start < today + dt.timedelta(days=E.ONLINE_CUTOFF_DAYS)
    walk = [i + 1 for i, x in enumerate(trip.nights) if x.status in (E.WALKUP, E.CLOSED)]
    if soon:
        head, body = 'Starts in the next 4 days', 'Trips that start this soon aren’t sold online. Book in person at the Backcountry Information Center.'
    elif walk:
        which = 'Night ' + _and([str(k) for k in walk])
        head = f'{which} {"isn’t" if len(walk) == 1 else "aren’t"} sold online'
        body = (f'Fill out the <a href="{FORM_URL}" target="_blank" rel="noopener" style="{lk}">Hiker Information Form</a> for the whole trip and email it to '
                f'<a href="mailto:grca_bic@nps.gov" style="{lk}">grca_bic@nps.gov</a>. Allow up to a week for rangers to process it.')
    else:
        return ''
    return ccard(f'''<div style="display: flex; gap: 12px; align-items: flex-start">{tile("info", SKY_BG, SKY_INK, 40)}
<div><div style="font: 700 16px {BODY}">Date not bookable online?</div><div style="font: 700 14px {BODY}; margin-top: 6px">{head}</div><div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin-top: 2px">{body}</div></div></div>
<div style="margin-top: 10px; padding-top: 10px; border-top: 1px solid {LINE}; font: 500 12.5px/1.45 {BODY}; color: {INK3}">More in the permit’s <a href="{REC_URL}" target="_blank" rel="noopener" style="{lk}">Overview and Need to Know</a> on Recreation.gov.</div>''', 16)


def short_area(area):
    """Recreation.gov's starting-area button, as it reads on the page."""
    return area


def tap_steps(net, trip, group, det):
    g = det['booking_guide']
    area = g['starting_area']
    steps = [f'<b>Starting area:</b> {escape(short_area(area))}'
             + ('' if g['starting_area_confirmed'] else f'<span style="display: block; font: 500 12px/1.4 {BODY}; color: {INK3}; margin-top: 2px">Not there? Try the other starting areas.</span>'),
             f'<b>Set group size to {group}</b>']
    for i, x in enumerate(trip.nights):
        d = trip.start + dt.timedelta(days=i)
        nm = escape(name_of(net, x.place))
        if x.status == E.OPEN:
            big = 'large group' in (x.division_name or '').lower()
            note_ = (f'<span style="display: block; font: 500 12px/1.4 {BODY}; color: {INK3}; margin-top: 2px">Use the {escape(row_label(x.division_name))} row (7+ people).</span>'
                     if big else '')
            steps.append(f'<b>Night {i + 1}, {day_name(d)}:</b> tap {nm}{note_}')
        elif x.status == E.WALKUP:
            steps.append(f'<b>Night {i + 1}, {day_name(d)}:</b> {nm} is walk-up only (see below)')
        else:
            steps.append(f'<b>Night {i + 1}, {day_name(d)}:</b> {nm} is full. Pick another open campsite, or wait for our alert.')
    steps.append('Tap <b>Book Now</b>, then log in')
    lis = ''.join(f'<li style="display: flex; gap: 10px; align-items: flex-start; padding: 7px 0"><span style="flex: none; width: 24px; height: 24px; border-radius: 12px; background: {FOREST}; color: #fff; font: 800 12px {HEAD}; display: inline-flex; align-items: center; justify-content: center">{k + 1}</span><span style="font: 500 14px/1.45 {BODY}; color: {INK}">{s}</span></li>' for k, s in enumerate(steps))
    return f'<ol style="list-style: none; margin: 10px 0 0; padding: 0">{lis}</ol>'


def access_card(net, plan):
    """Parking and shuttles for the start (and finish) trailhead, with NPS links. Book page only."""
    lk = f'color: {TEAL}; font-weight: 700; text-decoration: underline; text-underline-offset: 2px'
    blocks, links = [], []
    for code, word in ((plan.start, 'Start'), (plan.end, 'Finish')):
        if word == 'Finish' and plan.end == plan.start:
            continue
        a = K.access_for(code)
        nm = escape(net.trailheads[code]['name'])
        if not a:
            blocks.append(f'<div><div style="font: 700 14px {BODY}">{word}: {nm}</div><div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin-top: 2px">Ask the Backcountry Information Center about parking and road conditions.</div></div>')
            continue
        blocks.append(f'<div><div style="font: 700 14px {BODY}">{word}: {nm}</div>'
                      f'<div style="font: 700 13px/1.45 {BODY}; color: {SAGE_INK}; margin-top: 3px">{escape(a["short"])}</div>'
                      f'<div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin-top: 3px">{escape(a["parking"])}</div>'
                      f'<div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin-top: 3px">{escape(a["shuttle"])}</div></div>')
        for lab, url in a['links']:
            if (lab, url) not in links:
                links.append((lab, url))
    if plan.start != plan.end:
        blocks.append(f'<div style="font: 600 13px/1.45 {BODY}; color: {INK2}">Different trailheads: leave a car at the finish, or plan a shuttle or ride back.</div>')
    lk_html = ' · '.join(f'<a href="{escape(u)}" target="_blank" rel="noopener" style="{lk}">{escape(l_)}</a>' for l_, u in links)
    return ccard(f'<div style="display: flex; gap: 12px; align-items: center">{tile("bus", SUNK, INK, 40)}<div style="font: 700 16px {BODY}">Parking &amp; shuttle</div></div>'
                 f'<div style="margin-top: 10px; display: flex; flex-direction: column; gap: 12px">{"".join(blocks)}</div>'
                 + (f'<div style="margin-top: 10px; padding-top: 10px; border-top: 1px solid {LINE}; font: 500 12.5px/1.6 {BODY}">{lk_html}</div>' if links else ''), 16)


def cost_card(det, group, n):
    c = det['cost']
    per = c['total'] / group
    per_t = f'${per:,.2f}'.replace('.00', '')
    return ccard(f'<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 10px"><div>'
                 f'<div style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">Estimated cost</div>'
                 f'<div style="font: 800 22px {HEAD}; margin-top: 2px">${c["total"]:,}</div>'
                 f'<div style="font: 500 13px {BODY}; color: {INK2}">{per_t} per person · {plural(group, "person").replace("persons", "people")}</div></div>'
                 f'<button type="button" data-soon="Splitting the cost is coming soon" style="height: 40px; padding: 0 14px; border-radius: 20px; border: 1.5px solid {LINE2}; background: {SURF}; font: 700 13.5px {BODY}; color: {INK}; display: inline-flex; align-items: center; gap: 6px; cursor: pointer; flex: none">{ic("users", 16, INK)}Split the cost</button></div>'
                 f'<div style="margin-top: 8px; font: 500 12px/1.4 {BODY}; color: {INK3}">Permit ${c["permit"]} + ${E.FEE_PER_PERSON_NIGHT} per person per night. {c["note"]}</div>', 16)


def book_page(net, q, trip, asof, pdf_href, back_href, part=False, ctx=None):
    plan, group = trip.plan, q.group_size
    det = E.detail(net, trip, group)
    n = len(plan.camps)
    today = (ctx or {}).get('today') or dt.date.today()
    link = det['booking_guide']['link']
    tb = topbar(back_href, title_center('Book your permit', f'{det["name"]} · {short_range(trip.start, trip.end)}'))
    if trip.status == 'open':
        ok = (f'<div style="display: flex; gap: 12px; align-items: center; padding: 14px 16px; border-radius: 20px; background: {SAGE_BG}; border: 1px solid #D3DEC0">'
              f'<span style="width: 36px; height: 36px; border-radius: 18px; background: {SAGE_INK}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("check", 20, "#FFFFFF", 2.6)}</span>'
              f'<div><div style="font: 700 15px {BODY}">{"Your night is open" if n == 1 else f"All {n} nights are open"}</div><div style="font: 500 12.5px {BODY}; color: {SAGE_INK}">Book soon. Spots can go fast.</div></div></div>')
    else:
        ok = avail_box(trip, asof) + (f'<div style="padding: 0 4px; font: 600 12.5px/1.45 {BODY}; color: {OCHRE_INK}">Your permit needs a camp every night, so you may have to change the full night later.</div>' if part else '')
    steps = ccard(f'''<div style="display: flex; gap: 12px; align-items: flex-start"><span style="width: 40px; height: 40px; border-radius: 20px; background: {SUNK}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("ext", 19, INK)}</span>
<div><div style="font: 700 16px {BODY}">Book on Recreation.gov</div><div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin-top: 3px">Your start date is filled in. Tap these, in order:</div></div></div>
{tap_steps(net, trip, group, det)}
<a href="{escape(link)}" target="_blank" rel="noopener" style="margin-top: 12px; display: flex; align-items: center; justify-content: space-between; padding: 12px 14px; border-radius: 14px; background: {SUNK}; text-decoration: none; color: {INK}; font: 600 13px {BODY}"><span>recreation.gov/permits/4675337</span>{ic("ext", 16, INK2)}</a>''', 16)
    cboxes = conditions_boxes(net, plan, ctx)
    water_tip = (f'<div style="display: flex; gap: 8px; align-items: flex-start; padding: 0 4px; font: 500 12.5px/1.45 {BODY}; color: {INK3}">{ic("water", 16, INK3)}'
                 f'<span>{escape(K.water_plan(net, plan, (ctx or {}).get("cond"), (ctx or {}).get("reports"), trip.start)["summary"])}. '
                 f'Confirm water with the Backcountry Information Center (<a href="mailto:grca_bic@nps.gov" style="color: {TEAL}">grca_bic@nps.gov</a>) before you go.</span></div>')
    content = (f'{tb}<div style="padding: 8px 16px 24px; display: flex; flex-direction: column; gap: 12px">{ok}{cboxes}{steps}{walkup_block(trip, today)}'
               f'{access_card(net, plan)}{cost_card(det, group, n)}{download_block(pdf_href)}{water_tip}'
               f'<div style="display: flex; gap: 8px; align-items: flex-start; padding: 0 4px; font: 500 12.5px/1.45 {BODY}; color: {INK3}">{ic("info", 16, INK3)}<span>Print your permit before you go. You need it with you below the rim.</span></div></div>')
    foot = bar(btn_primary('Open Recreation.gov', escape(link), 'ext', attrs=' target="_blank" rel="noopener"'))
    return phone('TREKK · Book your permit', '', content, foot)


def night_row(n, date, camp, st, spots):
    ok = st == E.OPEN
    pill = status(plural(spots, 'spot')) if ok else status('Full · watching' if st == E.WATCH_FULL else
                                                          {E.WALKUP: 'Walk-up only', E.CLOSED: 'Not online', E.UNRELEASED: 'Not released'}.get(st, st), 'low')
    return (f'<div style="display: flex; align-items: center; gap: 12px; padding: 12px 0; {"border-top: 1px solid " + LINE if n > 1 else ""}">'
            f'<span style="width: 34px; height: 34px; border-radius: 17px; background: {SKY_INK if ok else OCHRE_BG}; display: inline-flex; align-items: center; justify-content: center; flex: none">{_moon(15, "#FFFFFF" if ok else OCHRE_INK, True)}</span>'
            f'<span style="flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 1px"><span style="font: 700 14.5px {BODY}">Night {n} · {camp}</span><span style="font: 500 12.5px {BODY}; color: {INK2}">{date}</span></span>{pill}</div>')


def nights_list(net, trip):
    return ''.join(night_row(i + 1, day_name(trip.start + dt.timedelta(days=i)), name_of(net, x.place), x.status, x.spots)
                   for i, x in enumerate(trip.nights))


def choice(name, value, t, sub, on, extra=''):
    return (f'<label class="t-choice"><input class="t-sr" type="radio" name="{name}" value="{value}"{" checked" if on else ""}><span class="t-dot"></span>'
            f'<span style="display: flex; flex-direction: column; gap: 3px"><span style="font: 700 15.5px {BODY}; color: {INK}">{t}</span><span style="font: 500 13px/1.45 {BODY}; color: {INK2}">{sub}</span>{extra}</span></label>')


def book_watch_page(net, q, trip, asof, pdf_href, back_href, values=None, errors=None):
    plan, n = trip.plan, len(trip.plan.camps)
    det = E.detail(net, trip, q.group_size)
    bad = [i for i, x in enumerate(trip.nights) if x.status != E.OPEN]
    k = bad[0] if bad else 0
    full_names = _and(list(dict.fromkeys(name_of(net, trip.nights[i].place) for i in bad))) if bad else name_of(net, trip.nights[k].place)
    tb = topbar(back_href, title_center('Book your permit', f'{det["name"]} · {short_range(trip.start, trip.end)}'))
    head = '1 night isn’t open yet' if len(bad) <= 1 else f'{len(bad)} nights aren’t open yet'
    nights = ccard(f'<div style="font: 800 18px {HEAD}">{head}</div><div style="font: 500 13px {BODY}; color: {INK2}; margin-top: 3px">Checked {asof}</div><div style="margin-top: 6px">'
                   + nights_list(net, trip) + '</div>', 16)
    others = [i + 1 for i in range(n) if i not in bad]
    words = lambda ks: (('Night ' + str(ks[0])) if len(ks) == 1 else ('Nights ' + ', '.join(map(str, ks[:-1])) + ' and ' + str(ks[-1])))
    v = values or {}
    mode = v.get('mode', 'all')
    watched = words([i + 1 for i in bad]) if bad else f'Night {k + 1}'
    caution = f'<span style="display: block; margin-top: 6px; font: 600 12px/1.4 {BODY}; color: {OCHRE_INK}">Your permit needs a camp every night, so you may have to change {watched} later.</span>'
    opens = 'opens' if len(bad) <= 1 else 'all open'
    how = (f'<div role="radiogroup" style="display: flex; flex-direction: column; gap: 8px"><div style="font: 800 18px {HEAD}; padding: 6px 2px 2px">How do you want to book?</div>'
           f'{choice("mode", "all", "Wait and book all together", f"We alert you when {escape(full_names)} {opens}. Then you book all {n} nights at once.", mode != "part")}'
           + (choice("mode", "part", "Book the open nights now", f"Lock in {words(others)} today. We keep watching {watched} for you.", mode == "part", caution) if others else '')
           + '</div>')
    hidden = ''.join(f'<input type="hidden" name="{a}" value="{escape(str(b))}">' for a, b in
                     (('p', plan.key), ('t', trip.start.isoformat()), ('g', q.group_size), ('qs', q.qs())))
    alerts = f'<div style="font: 800 18px {HEAD}; padding: 6px 2px 0">Alert me by</div>{alert_block(v, errors)}'
    form = (f'<form id="watchform" method="post" action="/watch" novalidate style="display: flex; flex-direction: column; gap: 12px; margin: 0">'
            f'{hidden}{how}{alerts}</form>')
    content = f'{tb}<div style="padding: 8px 16px 24px; display: flex; flex-direction: column; gap: 12px">{nights}{form}{download_block(pdf_href)}</div>'
    foot = bar(btn_submit('Set alert', 'watchform'))
    return phone('TREKK · Book (one night to watch)', '', content, foot)


NEW_TAB = ' target="_blank" rel="noopener"'


# ================= WATCHING =================
def water_report_block(net, trip, back, done=False):
    """One tap per campsite: how was the water? (no account, no contact details)"""
    rows = ''
    for c in dict.fromkeys(trip.plan.camps):
        btns = ''.join(
            f'<button type="submit" name="s" value="{k}" style="flex: 1 1 0; height: 38px; border-radius: 19px; border: 1.5px solid {LINE2}; background: {SURF}; font: 700 13px {BODY}; color: {INK}; cursor: pointer">{t}</button>'
            for k, t in (('flowing', 'Flowing'), ('low', 'Low'), ('dry', 'Dry')))
        src = (K.camps().get(c) or {}).get('water_source') or ''
        src = f'<span style="font: 500 12.5px {BODY}; color: {INK2}"> · {escape(src)}</span>' if src and src != name_of(net, c) else ''
        rows += (f'<form method="post" action="/water" style="margin: 0; padding: 10px 0; border-top: 1px solid {LINE}">'
                 f'<input type="hidden" name="c" value="{escape(c)}"><input type="hidden" name="back" value="{escape(back)}">'
                 f'<div style="font: 700 14px {BODY}; margin-bottom: 8px">{escape(name_of(net, c))}{src}</div>'
                 f'<div style="display: flex; gap: 8px">{btns}</div></form>')
    thanks = (f'<div role="status" style="margin-top: 8px; padding: 10px 12px; border-radius: 12px; background: {SAGE_BG}; font: 600 13px {BODY}; color: {SAGE_INK}">Thanks! Your report helps the next hikers.</div>' if done else '')
    return ccard(f'<div id="water" style="display: flex; gap: 12px; align-items: flex-start">{tile("water", SKY_BG, SKY_INK, 40)}'
                 f'<div><div style="font: 700 16px {BODY}">Been there recently? Report the water</div>'
                 f'<div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin-top: 3px">One tap per campsite. Reports show on trips for 3 weeks.</div></div></div>{thanks}<div style="margin-top: 8px">{rows}</div>', 16)


def water_report_page(net, q, trip, ctx, done=False):
    from .search_pages import U as U_
    back = U_('/water', q, p=trip.plan.key, t=trip.start.isoformat()).replace('&amp;', '&')
    tb = topbar(U('/trip', q, p=trip.plan.key, t=trip.start.isoformat()), title_center('Water report', f'{E.route_name(trip.plan)} · {short_range(trip.start, trip.end)}'))
    content = f'{tb}<div style="padding: 8px 16px 24px; display: flex; flex-direction: column; gap: 12px">{water_report_block(net, trip, back, done)}</div>'
    return phone('TREKK · Water report', '', content, bar(btn_primary('New search', '/')))


def watching_page(net, w, trip, alerts, asof, interval, pdf_href, links, values=None, errors=None, flash=None, ctx=None):
    plan, n = trip.plan, len(trip.plan.camps)
    name = E.route_name(plan)
    active = w['status'] == 'active'
    tb = topbar('/', title_center('Watching', f'1 trip · checked every {interval} minutes' if active else 'Alert stopped'))
    bad = [i + 1 for i, x in enumerate(trip.nights) if x.status != E.OPEN]
    st = (status('All nights open') if not bad else
          status(f'Night {bad[0]} {"full" if trip.nights[bad[0] - 1].status == E.WATCH_FULL else "not open"}', 'low') if len(bad) == 1 else
          status(f'{len(bad)} nights not open', 'low'))
    fl = f'<div role="status" style="padding: 12px 14px; border-radius: 16px; background: {SAGE_BG}; font: 600 13.5px/1.45 {BODY}; color: {SAGE_INK}">{escape(flash)}</div>' if flash else ''
    tripc = ccard(f'''<div style="display: flex; justify-content: space-between; gap: 10px; align-items: flex-start"><div><div style="font: 800 17px/1.2 {HEAD}">{name}</div><div style="font: 500 13px {BODY}; color: {INK2}; margin-top: 3px">{long_range(trip.start, trip.end)} · {plural(n, "night")}</div></div>{st}</div>
<div style="margin-top: 6px">{nights_list(net, trip)}</div>
<div style="display: flex; gap: 8px; margin-top: 10px"><a href="{links['book']}" style="flex: 1 1 0; height: 46px; border-radius: 23px; border: 1.5px solid {LINE2}; display: inline-flex; align-items: center; justify-content: center; font: 700 14.5px {BODY}; color: {INK}; text-decoration: none">{"Book open nights" if bad else "Book now"}</a>
<a href="{links['trip']}" style="flex: 1 1 0; height: 46px; border-radius: 23px; border: 1.5px solid {LINE2}; display: inline-flex; align-items: center; justify-content: center; font: 700 14.5px {BODY}; color: {INK}; text-decoration: none">View trip</a></div>''', 16)
    if alerts:
        items = ''.join(f'<div style="margin-top: 10px; font: 600 12px {BODY}; color: {INK3}">{escape(a["when"])}</div><div style="font: 500 14px/1.45 {BODY}; margin-top: 2px">{escape(a["text"])}</div>' for a in alerts[:5])
        alert_ex = ccard(f'<div style="display: flex; justify-content: space-between; align-items: center"><span style="font: 700 15px {BODY}">Recent alerts</span></div>{items}', 16)
    else:
        alert_ex = ccard(f'<div style="display: flex; justify-content: space-between; align-items: center"><span style="font: 700 15px {BODY}">Recent alerts</span>{tag("None yet")}</div>'
                         f'<div style="font: 500 14px/1.45 {BODY}; margin-top: 8px; color: {INK2}">We check Recreation.gov every {interval} minutes and alert you the moment {"the full night opens" if bad else "anything changes"}.</div>', 16)
    form = (f'<form method="post" action="{links["contact"]}" novalidate style="margin: 0">{alert_block(values, errors, save=True)}</form>')
    stop = (f'<form method="post" action="{links["stop"]}" style="margin: 0"><button type="submit" style="width: 100%; height: 48px; border-radius: 24px; border: none; background: transparent; font: 700 15px {BODY}; color: {OCHRE_INK}; text-decoration: underline; text-underline-offset: 3px; cursor: pointer">Stop watching this trip</button></form>'
            if active else f'<div style="font: 500 13.5px/1.45 {BODY}; color: {INK2}; padding: 4px">This alert is off. Your phone number and email are deleted after {links["retention"]} days.</div>')
    body = (f'{tb}<div style="padding: 8px 16px 24px; display: flex; flex-direction: column; gap: 12px">{fl}{tripc}{alert_ex}'
            + (f'<div style="font: 800 18px {HEAD}; padding: 6px 2px 0">Alert me by</div>{form}' if active else '')
            + f'{stop}{download_block(pdf_href)}{water_report_block(net, trip, "/watch/" + w["token"], (flash or "") == "_water")}</div>')
    return phone('TREKK · Watching', '', body)


# ================= NO RESULTS =================
def noresults_page(q, alt, net=None, hidden=(0, [])):
    tb = topbar(U('/', q), search_pill(q, with_difficulty=True))

    def alt_row(a):
        return (f'<a href="{U("/results", a["query"])}" style="width: 100%; display: flex; align-items: center; gap: 12px; padding: 14px 16px; border-radius: 20px; border: 1px solid {LINE}; background: {SURF}; text-align: left; cursor: pointer; font-family: {BODY}; color: {INK}; text-decoration: none; box-sizing: border-box; {SH}">'
                f'<span style="flex: 1 1 auto"><span style="display: block; font: 700 16px {BODY}">{a["title"]}</span><span style="display: block; font: 500 13px {BODY}; color: {INK2}; margin-top: 2px">{a["sub"]}</span></span>'
                f'<span style="font: 800 15px {HEAD}; color: {FOREST}; white-space: nowrap">{a["trips"]:,} trips</span>{ic("chev-r", 18, FOREST, 2.4)}</a>')
    alts = ''.join(alt_row(a) for a in alt['alternatives'])
    lead = 'Change one thing and these open up:' if alt['alternatives'] else 'Nothing opens up with one small change. Try a new search.'
    watch = ''
    if alt['watch'] and q.avail == 'open':
        watch_t = f'Watch these {alt["watch"]:,} trips' if alt['watch'] > 1 else 'Watch this trip'
        watch = ccard(f'<div style="display: flex; gap: 12px; align-items: flex-start">{tile("bell", SKY_BG, SKY_INK, 44)}<div><div style="font: 700 16px {BODY}">Watch for cancellations</div><div style="font: 500 13.5px/1.45 {BODY}; color: {INK2}; margin-top: 3px">{plural(alt["watch"], "trip")} {"is" if alt["watch"] == 1 else "are"} one night short. We alert you the moment that night opens.</div></div></div>'
                      f'<div style="margin-top: 14px">{pill_button(watch_t, U("/results", replace(q, avail="watchonly")), "bell", chevron=False)}</div>', 16)
    notes = ''
    nt = alt['notes'] or {}
    bits = []
    if nt.get('offline'):
        bits.append(f'{_and(nt["offline"])} {"isn’t" if len(nt["offline"]) == 1 else "aren’t"} offered online for these dates')
    if nt.get('walkup'):
        bits.append(f'{_and(nt["walkup"])} {"is" if len(nt["walkup"]) == 1 else "are"} walk-up only')
    if bits:
        notes += note('info', escape(', and '.join(bits) + '.'))
    for t in alt['tips']:
        notes += note('info', escape(t))
    content = (f'{tb}<div style="padding: 18px 16px 24px; display: flex; flex-direction: column; gap: 12px">'
               f'<div><h1 style="margin: 0; font: 800 26px/1.1 {HEAD}; letter-spacing: -0.02em">No trips fit all of these</h1><div style="font: 500 14px {BODY}; color: {INK2}; margin-top: 6px">{lead}</div></div>'
               f'{alts}{watch}{notes}</div>')
    if net is not None and hidden and hidden[0]:
        content += closed_note(net, hidden)
    foot = bar(btn_primary('New search', '/'))
    return phone('TREKK · No trips found', '', content, foot)


def _and(names):
    names = list(names)
    if len(names) > 3:
        names = names[:3] + [f'{len(names) - 3} more']
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]


# ================= map picker: what a tapped trailhead / campsite is like =================
def place_info(net, svc, code, today, group, ctx):
    """The info sheet under the map picker (HTML). Buttons are added by search_pages.where_map."""
    from .search_pages import map_place_buttons
    q = ctx.get('q')
    if code in net.trailheads:
        t = net.trailheads[code]
        a = K.access_for(code)
        sub = f'Trailhead · {t["elevation_ft"]:,} ft' if t.get('elevation_ft') else 'Trailhead'
        body = (f'<div style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">{sub}</div>'
                f'<div style="font: 800 20px/1.2 {HEAD}; margin-top: 2px">{escape(t["name"])}</div>'
                + (f'<div style="font: 600 13px/1.45 {BODY}; color: {SAGE_INK}; margin-top: 4px">{escape(a["short"])}</div>' if a else ''))
        return body
    p = net.places[code]
    lk = svc.lookup(group)
    first = today + dt.timedelta(days=E.ONLINE_CUTOFF_DAYS)
    days = [first + dt.timedelta(days=i) for i in range(30)]
    st = [lk.night(code, d).status for d in days]
    n_open = sum(1 for x in st if x == E.OPEN)
    released = sum(1 for x in st if x in (E.OPEN, E.WATCH_FULL))
    w = K.water(code, ctx.get('cond'), ctx.get('reports'), first)
    c = K.camps().get(code) or {}
    ex = K.EXPERIENCE.get(p.get('zone') or '', ('', ''))[0]
    stars = '★' * c.get('views', 1) + '☆' * (3 - c.get('views', 1)) if c else ''
    facts = []
    if c.get('highlights'):
        facts.append(escape(c['highlights']))
    if c:
        facts.append(f'Views {stars}' + (' · toilet' if c.get('toilet') else '') + (' · river camp' if c.get('river_camp') else ''))
    open_t = (f'{n_open} of the next 30 nights open for {plural(group, "person").replace("persons", "people")}' if released
              else 'Not released online for the next 30 nights')
    body = (f'<div style="font: 600 11px {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">{escape(code)} · {escape(p.get("zone") or "")} zone{(" · " + escape(ex)) if ex else ""}</div>'
            f'<div style="font: 800 20px/1.2 {HEAD}; margin-top: 2px">{escape(p["name"])}</div>'
            f'<div style="display: flex; flex-direction: column; gap: 6px; margin-top: 8px">{water_line(w) if w else ""}'
            f'<div style="display: flex; gap: 8px; align-items: center; font: 600 13px {BODY}; color: {SAGE_INK if n_open else OCHRE_INK}">{ic("cal", 15, SAGE_INK if n_open else OCHRE_INK)}{open_t}</div>'
            + ''.join(f'<div style="font: 500 13px/1.45 {BODY}; color: {INK2}">{f}</div>' for f in facts) + '</div>')
    return body


def place_sheet(net, q, code, body):
    from .search_pages import map_place_buttons
    return (f'<div style="background: {SURF}; border: 1px solid {LINE}; border-radius: 20px; padding: 14px; {SH}">{body}'
            f'<div style="display: flex; flex-direction: column; gap: 8px; margin-top: 12px">{map_place_buttons(q, net, code)}</div></div>')


# ================= admin: trail conditions =================
def admin_conditions_page(cond, last, token):
    rows = []
    order = {'unclear': 0, 'applied': 1, 'ignored': 2, 'none': 3}
    for x in sorted(cond.statements, key=lambda x: (order.get(x.effect, 9), x.kind)):
        col = {'unclear': OCHRE_INK, 'applied': SAGE_INK, 'ignored': INK3}.get(x.effect, INK3)
        what = ''
        if x.nodes or x.steps:
            what = 'Blocks: ' + ', '.join(x.nodes + x.steps)
        if x.water:
            what = 'Water: ' + ', '.join(f'{k} {v}' for k, v in x.water.items())
        form = ''
        if x.kind in ('closure', 'info', 'open', 'stock'):
            form = (f'<form method="post" action="/admin/conditions/decide" style="display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px">'
                    f'<input type="hidden" name="token" value="{escape(token)}"><input type="hidden" name="id" value="{x.id}">'
                    f'<input name="codes" placeholder="codes to block, e.g. CBG, WP-TIPOFF>CBG" style="flex: 1 1 180px; height: 34px; border: 1.5px solid {LINE2}; border-radius: 10px; padding: 0 8px; font: 500 13px {BODY}">'
                    f'<button name="action" value="apply" style="height: 34px; border-radius: 10px; border: none; background: {FOREST}; color: #fff; font: 700 12.5px {BODY}; padding: 0 10px">Apply</button>'
                    f'<button name="action" value="ignore" style="height: 34px; border-radius: 10px; border: 1.5px solid {LINE2}; background: {SURF}; font: 700 12.5px {BODY}; padding: 0 10px">Ignore</button>'
                    f'<button name="action" value="clear" style="height: 34px; border-radius: 10px; border: 1.5px solid {LINE2}; background: {SURF}; font: 700 12.5px {BODY}; padding: 0 10px">Reset</button></form>')
        rows.append(f'<div style="padding: 12px 0; border-top: 1px solid {LINE}"><div style="font: 700 11.5px {BODY}; color: {col}; text-transform: uppercase; letter-spacing: 0.05em">{x.effect} · {x.kind} · {escape(x.source)}</div>'
                    f'<div style="font: 500 13.5px/1.45 {BODY}; margin-top: 3px">{escape(x.text)}</div>'
                    + (f'<div style="font: 600 12px/1.4 {BODY}; color: {INK2}; margin-top: 3px">{escape(what)}</div>' if what else '')
                    + (f'<div style="font: 500 12px/1.4 {BODY}; color: {OCHRE_INK}; margin-top: 2px">{escape(x.why)}</div>' if x.why else '')
                    + (f'<div style="font: 500 12px {BODY}; color: {INK3}; margin-top: 2px">Until {x.until}</div>' if x.until else '')
                    + form + '</div>')
    src = ''.join(f'<div style="font: 500 12.5px/1.5 {BODY}; color: {INK2}">{escape(k)}: {"OK" if v.get("ok") else "FAILED"} · checked {escape(str(v.get("at") or v.get("failed_at") or ""))} · page date {escape(str(v.get("page_date") or "-"))}'
                  + (f' · <span style="color: #9C0006">{escape(str(v.get("error")))}</span>' if v.get('error') else '') + '</div>'
                  for k, v in cond.sources.items())
    refresh = (f'<form method="post" action="/admin/conditions/refresh" style="margin: 0"><input type="hidden" name="token" value="{escape(token)}">'
               f'<button style="height: 40px; border-radius: 20px; border: none; background: {FOREST}; color: #fff; font: 700 14px {BODY}; padding: 0 16px">Check the NPS now</button></form>')
    content = (f'<div style="padding: 18px 16px 24px; display: flex; flex-direction: column; gap: 10px">'
               f'<h1 style="margin: 0; font: 800 24px {HEAD}">Trail conditions</h1>'
               f'<div style="font: 500 13px/1.45 {BODY}; color: {INK2}">Checked {escape(cond.checked_at or "never")}{" (seed data)" if cond.seeded else ""} · {len(cond.unclear())} need a look. '
               f'Unclear notices are not applied until you apply them here.</div>{src}{refresh}{"".join(rows)}</div>')
    return phone('TREKK · Trail conditions', '', content)


# ================= simple message page =================
def message_page(title, head, text, href='/', button='New search'):
    content = (f'{topbar(href, "")}<div style="padding: 18px 16px 24px; display: flex; flex-direction: column; gap: 12px">'
               f'<h1 style="margin: 0; font: 800 26px/1.1 {HEAD}; letter-spacing: -0.02em">{escape(head)}</h1>'
               f'<div style="font: 500 14px/1.5 {BODY}; color: {INK2}">{text}</div></div>')
    return phone(f'TREKK · {title}', '', content, bar(btn_primary(button, href)))


# =====================================================================================================
# v3: progressive disclosure, first trips, popularity, a stronger end of the journey
# (these replace the v2 versions above)
# =====================================================================================================
SORTS = (('best', 'Most popular', 'Expert picks and the trips that book up first'),
         ('earliest', 'Earliest start', 'The soonest trip you can book'),
         ('spots', 'Most spots open', 'Easiest to get a permit'),
         ('shortest', 'Shortest', 'Fewest miles'),
         ('easiest', 'Easiest', 'Gentlest hardest day'))
SORT_NAME = {k: t for k, t, _ in SORTS}


def filter_chips(q):
    n = q.filter_count
    badge = (f'<span style="min-width: 20px; height: 20px; border-radius: 10px; background: {FOREST}; color: #fff; font: 700 11.5px {BODY}; display: inline-flex; align-items: center; justify-content: center">{n}</span>' if n else '')
    out = (f'<a href="{U("/filters", q)}" style="height: 40px; padding: 0 14px; border-radius: 20px; border: 1.5px solid {LINE2}; background: {SURF}; display: inline-flex; align-items: center; gap: 8px; font: 700 14px {BODY}; color: {INK}; text-decoration: none; flex: none">{ic("sliders", 18, INK)}Filters{badge}</a>')
    out += (f'<a href="{U("/filters", q)}" aria-label="Sort" style="height: 40px; padding: 0 12px 0 14px; border-radius: 20px; border: 1.5px solid {LINE2}; background: {SURF}; display: inline-flex; align-items: center; gap: 6px; font: 700 14px {BODY}; color: {INK}; text-decoration: none; flex: none; white-space: nowrap">'
            f'{SORT_NAME[q.sort]}{ic("chev-d", 16, INK2, 2.2)}</a>')
    chip = lambda label, lead, href, aria: (
        f'<a href="{href}" aria-label="{aria}" style="height: 40px; padding: 0 12px 0 14px; border-radius: 20px; border: 1.5px solid {FOREST}; background: {SAGE_BG}; display: inline-flex; align-items: center; gap: 8px; font: 700 14px {BODY}; color: {FOREST}; text-decoration: none; white-space: nowrap; flex: none">{lead}{label}{ic("x", 16, FOREST, 2.4)}</a>')
    if q.exp == 'new':
        out += chip('First trip', '', U('/results', replace(q, exp='')), 'Remove first trip')
    for d in q.difficulty:
        out += chip(d, bars(d, 13), U('/results', replace(q, difficulty=tuple(x for x in q.difficulty if x != d))), f'Remove {d} filter')
    if q.shape:
        out += chip(SHAPES[q.shape], '', U('/results', replace(q, shape='')), f'Remove {SHAPES[q.shape]} filter')
    if q.avail != 'open':
        t = 'All trips' if q.avail == 'all' else 'Watch only'
        out += chip(t, '', U('/results', replace(q, avail='open')), f'Remove {t} filter')
    return f'<div style="display: flex; gap: 8px; padding: 4px 16px 0; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none">{out}</div>'


def first_tag(f):
    return {'first': tag('Good first trip', 'open'), 'next': tag('Good next step', 'low')}.get(f.get('first'), '')


def popular_badge(f):
    if f.get('experts'):
        t = f'On {len(f["experts"])} expert list' + ('s' if len(f['experts']) > 1 else '')
    elif f.get('booked', 0) >= 0.3:
        t = 'Books up fast'
    else:
        return ''
    return (f'<span style="position: absolute; left: 10px; top: 10px; display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 10px; border-radius: 14px; '
            f'background: {INK}; color: #FFFFFF; font: 700 12px {BODY}">{ic("users", 14, "#FFFFFF", 2.2)}{t}</span>')


def mini_stats(f):
    one = lambda icon_, t: f'<span style="display: inline-flex; align-items: center; gap: 6px; font: 700 13.5px {BODY}; color: {INK}; white-space: nowrap">{icon_}{t}</span>'
    tiers = f['tiers']
    lvl = tiers[0] if len(tiers) == 1 else f'{tiers[0]}–{tiers[-1]}'
    return (f'<div style="display: flex; gap: 14px; align-items: center; flex-wrap: wrap">'
            f'{one(ic("moon", 16, SKY_INK), rng([n + 1 for n in f["nights"]]) + " days")}{one(ic("route", 16, INK2), rng(f["miles"], "{:.0f}") + " mi")}'
            f'{one(bars(tiers[0], 14), lvl)}</div>')


def result_card(net, q, f):
    single = f['ways'] == 1
    plan = f['best']['agg'].info.plan
    mp = route_map(358, 128, plan, landmarks=False)
    s, e = f['start'], f['end']
    ths = (f'{E.TRAILHEAD_SHORT.get(s, name_of(net, s))} → {E.TRAILHEAD_SHORT.get(e, name_of(net, e))}' if e != s
           else f'From {E.TRAILHEAD_SHORT.get(s, name_of(net, s))} and back')
    line, kind = best_line(f['best'], len(plan.camps))
    tags = first_tag(f) + ''.join(tag(r, 'open') if r != 'Expert pick' else '' for r in (f.get('reasons') or [])[:1])
    body = (f'<div style="padding: 12px 14px 14px; display: flex; flex-direction: column; gap: 8px">'
            + (f'<div style="display: flex; gap: 6px; flex-wrap: wrap">{tags}</div>' if tags else '')
            + f'<div><h3 style="margin: 0; font: 800 18px/1.2 {HEAD}">{f["name"]}</h3><div style="font: 600 12.5px {BODY}; color: {INK2}; margin-top: 2px">{ths}</div></div>'
            f'{mini_stats(f)}'
            f'<div style="display: flex; align-items: center; justify-content: space-between; gap: 6px 8px; flex-wrap: wrap">{status(line.replace(" each night", ""), kind)}'
            + ('' if single else f'<span style="font: 700 12.5px {BODY}; color: {TEAL}; white-space: nowrap">{plural(f["ways"], "plan")} ›</span>') + '</div></div>')
    wrap = (f'<div style="background: {SURF}; border: 1px solid {LINE}; border-radius: 22px; overflow: hidden; {SH}">'
            f'<div style="position: relative">{mp}{popular_badge(f)}</div>{body}</div>')
    href = trip_href(q, plan.key, f['best']['start'], '/trip') if single else U('/route', q, r=f['id'])
    return f'<a href="{href}" aria-label="{f["name"]}" style="display: block; text-decoration: none; color: inherit">{wrap}</a>'


def results_page(net, q, res, asof, limit, hidden=(0, []), closest=()):
    tb = topbar(U('/who', q if q.group is not None else replace(q, group=2)), search_pill(q))
    here = U('/results', q, lim=limit if limit > 4 else None)
    if q.chips:
        t1, t2 = picks_title(net, q, len(res))
        title = escape(t1)
        picks_line = f'<div style="font: 700 15px/1.35 {BODY}; color: {INK}; margin-top: 4px">{escape(t2)}</div>'
    else:
        title, picks_line = plural(len(res), "route"), ''
    sub = f'{SORT_NAME[q.sort]} first · spots as of {asof}'
    head = (f'<div style="display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; padding: 18px 16px 12px">'
            f'<div><h1 style="margin: 0; font: 800 26px/1.1 {HEAD}; letter-spacing: -0.02em">{title}</h1>{picks_line}<div style="font: 500 13px/1.4 {BODY}; color: {INK2}; margin-top: 4px">{sub}</div></div>'
            f'<a href="{here}" aria-label="Re-check availability" style="width: 44px; height: 44px; border-radius: 22px; border: 1px solid {LINE}; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("refresh", 19, INK)}</a></div>')
    sec = lambda t, n: (f'<div style="display: flex; align-items: baseline; justify-content: space-between; padding: 2px 2px 0"><span style="font: 800 17px {HEAD}">{t}</span>'
                        f'<span style="font: 600 12.5px {BODY}; color: {INK2}">{plural(n, "route")}</span></div>')
    if q.exp == 'new':
        first = [f for f in res if f.get('first')]
        rest = [f for f in res if not f.get('first')]
        cards = sec('Good for a first canyon trip', len(first)) + ''.join(result_card(net, q, f) for f in first[:limit])
        if len(first) > limit:
            cards += pill_button(f'Show {min(len(first) - limit, 10)} more first trips', U('/results', q, lim=limit + 10), 'route', chevron=False)
        if rest:
            cards += ccard(f'<a href="{U("/results", q, lim=limit, more=1)}" style="display: flex; align-items: center; gap: 12px; text-decoration: none; color: {INK}">{tile("lock", SUNK, INK2, 40)}'
                           f'<span style="flex: 1 1 auto"><span style="display: block; font: 700 15px {BODY}">Needs canyon experience · {plural(len(rest), "route")}</span>'
                           f'<span style="display: block; font: 500 13px {BODY}; color: {INK2}; margin-top: 2px">Rough trails and long dry stretches. Tap to show.</span></span>{ic("chev-d", 18, INK3, 2.2)}</a>', 14)
    else:
        cards = ''.join(result_card(net, q, f) for f in res[:limit])
        rest_n = len(res) - limit
        if rest_n > 0:
            cards += pill_button(f'Show {min(rest_n, 10)} more route' + ('s' if min(rest_n, 10) != 1 else ''), U('/results', q, lim=limit + 10), 'route', chevron=False)
    none = f'<div style="font: 500 14px/1.45 {BODY}; color: {INK2}">No trip matches every pick for these dates.</div>' if not res and closest else ''
    lst = (f'<div style="display: flex; flex-direction: column; gap: 14px; padding: 0 16px 24px">{none}{cards}'
           f'{closest_section(net, q, closest)}</div>')
    return phone('TREKK · Results', tb + filter_chips(q) + head + closed_note(net, hidden), lst)


_filters_v2 = filters_page


def filters_page(q, counts, back_href):
    """Sort first (with what each one means), then the filters."""
    html = _filters_v2(q, counts, back_href)

    def radio(t, sub, on, href):
        dot = f'<span style="width: 22px; height: 22px; border-radius: 11px; box-sizing: border-box; border: {"7px solid " + FOREST if on else "2px solid " + LINE2}; background: #fff; flex: none"></span>'
        return (f'<a href="{href}" role="radio" aria-checked="{"true" if on else "false"}" style="display: flex; gap: 12px; align-items: center; padding: 11px 2px; border-top: 1px solid {LINE}; text-decoration: none">'
                f'{dot}<span style="display: flex; flex-direction: column; gap: 1px"><span style="font: 700 15px {BODY}; color: {INK}">{t}</span><span style="font: 500 12.5px {BODY}; color: {INK2}">{sub}</span></span></a>')
    sorts = ''.join(radio(t, sub, q.sort == k, U('/filters', replace(q, sort=k))) for k, t, sub in SORTS)
    sort_sec = (f'<section style="padding: 16px 20px 8px; display: flex; flex-direction: column; gap: 6px; border-bottom: 1px solid {LINE}">'
                f'<h2 style="margin: 0; font: 700 16px {BODY}">Sort by</h2><div role="radiogroup" style="display: flex; flex-direction: column">{sorts}</div></section>')
    # drop v2's sort chips section (last section) and put the new one first
    i = html.rindex('<section', 0, html.index('Sort by'))
    j = html.index('</section>', i) + len('</section>')
    html = html[:i] + html[j:]
    k = html.index('<section')
    html = html[:k] + sort_sec + html[k:]
    return html.replace('>Filters</h1>', '>Sort &amp; filter</h1>')


def noresults_page(q, alt, net=None, hidden=(0, [])):
    """No trips: what's set stays visible and removable, the 1-2-3 order we loosen things in, the closest options,
    and a way straight back to the filters."""
    tb = topbar(U('/', q), search_pill(q, with_difficulty=False))
    steps = alt.get('steps') or ['Filters', 'Nights', 'Dates']
    cur = alt.get('step')
    dots = ''
    for i, t in enumerate(steps):
        on = i == cur
        done = cur is not None and i < cur
        dots += (f'<div style="flex: 1 1 0; display: flex; flex-direction: column; align-items: center; gap: 6px; position: relative; z-index: 1">'
                 f'<span style="width: 34px; height: 34px; border-radius: 17px; background: {FOREST if on else (SAGE_BG if done else LINE2)}; color: {"#FFFFFF" if on else INK2}; font: 800 14px {HEAD}; display: inline-flex; align-items: center; justify-content: center">{i + 1}</span>'
                 f'<span style="font: 700 12.5px {BODY}; color: {INK if on else INK3}">{t}</span></div>')
    ladder = ccard(f'<div style="position: relative; display: flex"><span style="position: absolute; left: 16%; right: 16%; top: 17px; height: 2px; background: {LINE2}"></span>{dots}</div>'
                   f'<div style="font: 500 12.5px/1.45 {BODY}; color: {INK2}; margin-top: 10px; text-align: center">We loosen one thing at a time: filters, then nights, then dates.</div>', 14)

    def option(a):
        tops = ''.join(f'<div style="display: flex; justify-content: space-between; gap: 10px; padding: 7px 0; border-top: 1px solid {LINE}; font: 600 13.5px {BODY}">'
                       f'<span>{escape(n)}</span><span style="color: {SAGE_INK}; font-weight: 700">{plural(t, "trip")}</span></div>' for n, t in a['top'])
        return ccard(f'<div style="display: flex; justify-content: space-between; align-items: center; gap: 10px"><span style="font: 800 17px/1.25 {HEAD}">{escape(a["title"])}</span>{status(plural(a["routes"], "route"))}</div>'
                     f'<div style="margin-top: 8px">{tops}</div>'
                     f'<a href="{U("/results", a["query"])}" style="margin-top: 10px; display: flex; align-items: center; justify-content: center; height: 44px; border-radius: 22px; background: {SAGE_BG}; text-decoration: none; font: 700 14px {BODY}; color: {FOREST}">Show these {plural(a["trips"], "trip")}</a>', 16)
    opts = ''.join(option(a) for a in alt['alternatives'])
    if not opts:
        opts = f'<div style="font: 500 14px/1.45 {BODY}; color: {INK2}">Nothing opens up with one change. Try other dates or another trailhead.</div>'
    watch = ''
    if alt['watch'] and q.avail == 'open':
        watch = ccard(f'<a href="{U("/results", replace(q, avail="watchonly"))}" style="display: flex; align-items: center; gap: 12px; text-decoration: none; color: {INK}">{tile("bell", SKY_BG, SKY_INK, 40)}'
                      f'<span style="flex: 1 1 auto"><span style="display: block; font: 700 15px {BODY}">Watch for cancellations</span><span style="display: block; font: 500 13px {BODY}; color: {INK2}; margin-top: 2px">{plural(alt["watch"], "trip")} one night short</span></span>{ic("chev-r", 18, INK3, 2.2)}</a>', 14)
    content = (f'{tb}{filter_chips(q)}<div style="padding: 18px 16px 24px; display: flex; flex-direction: column; gap: 14px">'
               f'<h1 style="margin: 0; font: 800 24px/1.15 {HEAD}; letter-spacing: -0.02em">No trips fit all of these</h1>'
               f'{ladder}{opts}{watch}</div>')
    if net is not None and hidden and hidden[0]:
        content += closed_note(net, hidden)
    foot = bar(btn_secondary('Edit filters', U('/filters', q), 'sliders') + btn_primary('Edit search', U('/', q)))
    return phone('TREKK · No trips found', '', content, foot)


def btn_secondary(text, href, ic_=None):
    return (f'<a href="{href}" style="height: 52px; padding: 0 20px; border-radius: 26px; border: 1.5px solid {LINE2}; background: {SURF}; color: {INK}; font: 700 16px {BODY}; display: inline-flex; align-items: center; justify-content: center; gap: 8px; text-decoration: none; box-sizing: border-box; flex: 1 1 auto; white-space: nowrap">'
            f'{ic(ic_, 19, INK, 2.2) if ic_ else ""}<span>{text}</span></a>')


# ---------- Trip detail: one graphic + folded sections ----------
def glance_svg(net, plan, trip, ctx, w=326, h=150):
    pr = E.profile(net, plan)
    pts = [(p['mile'], p['elev']) for p in pr['points']]
    if len(pts) < 2:
        return ''
    ends = [m['mile'] for m in pr['mile_markers'][1:]]
    total = pts[-1][0] or 1
    lo = min(2000, (min(e for _, e in pts) // 500) * 500)
    hi = max(7500, (max(e for _, e in pts) // 500 + 1) * 500)
    pl, pr_, pt, pb = 8, 8, 36, 26
    X = lambda m: pl + m / total * (w - pl - pr_)
    Y = lambda e: pt + (1 - (e - lo) / (hi - lo)) * (h - pt - pb)
    g = ''
    bounds = [0.0] + ends
    days = [d for d in plan.days if not d.layover]
    for i in range(min(len(days), len(bounds) - 1)):
        a, b = bounds[i], bounds[i + 1]
        seg = [(m, e) for m, e in pts if a - 1e-6 <= m <= b + 1e-6]
        if len(seg) < 2:
            continue
        d = 'M' + ' L'.join(f'{X(m):.1f} {Y(e):.1f}' for m, e in seg)
        g += (f'<path d="{d} L{X(seg[-1][0]):.1f} {h - pb} L{X(seg[0][0]):.1f} {h - pb} Z" fill="{DAY[i % len(DAY)]}" opacity="0.16"/>'
              f'<path d="{d}" fill="none" stroke="{DAY[i % len(DAY)]}" stroke-width="2.6" stroke-linejoin="round"/>'
              f'<text x="{(X(a) + X(b)) / 2:.1f}" y="{h - 8}" text-anchor="middle" font-family="Inter, sans-serif" font-size="10.5" font-weight="700" fill="{DAY[i % len(DAY)]}">{days[i].miles:g} mi</text>')
        lms = [lm for lm in K.day_landmarks(days[i]) if lm['anchor'] not in plan.camps]
        for k, lm in enumerate(lms):
            mx = a + (b - a) * (k + 1) / (len(lms) + 1)
            e = min(seg, key=lambda p: abs(p[0] - mx))[1]
            g += (f'<g transform="translate({X(mx):.1f} {Y(e) - 13:.1f})"><circle r="6.5" fill="{OCHRE_INK}" stroke="#FFFFFF" stroke-width="1.6"/>'
                  f'<path d="M-3 1.4 L-0.7 -2.2 L0.8 0 L1.7 -1.2 L3.2 1.4Z" fill="#FFFFFF"/></g>')
    for i, c in enumerate(plan.camps):
        if i + 1 >= len(bounds):
            break
        m = bounds[i + 1]
        e = min(pts, key=lambda p: abs(p[0] - m))[1]
        x, y = X(m), Y(e)
        g += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="{FOREST}" stroke="#FFFFFF" stroke-width="2"/>'
              f'<text x="{x:.1f}" y="{y + 3.8:.1f}" text-anchor="middle" font-family="Inter, sans-serif" font-size="10.5" font-weight="800" fill="#FFFFFF">{i + 1}</text>')
        w_ = K.water(c, (ctx or {}).get('cond'), (ctx or {}).get('reports'), trip.start + dt.timedelta(days=i))
        if w_ and w_['level'] in ('good', 'ok'):
            g += f'<g transform="translate({x:.1f} {y - 20:.1f})"><path d="M0 -7 C3 -3 5 -0.5 5 2 A5 5 0 0 1 -5 2 C-5 -0.5 -3 -3 0 -7Z" fill="{SKY_INK}" stroke="#FFFFFF" stroke-width="1.5"/></g>'
    g += (f'<text x="{pl}" y="12" font-family="Inter, sans-serif" font-size="10" font-weight="600" fill="{INK3}">{pts[0][1]:,} ft</text>'
          f'<text x="{w - pr_}" y="12" text-anchor="end" font-family="Inter, sans-serif" font-size="10" font-weight="600" fill="{INK3}">{pts[-1][1]:,} ft</text>')
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Elevation by day, with camps, water and sights" style="display: block">{g}</svg>'


def glance_card(net, plan, trip, ctx, det):
    st = det['stats']
    n = len(plan.camps)
    hd = st['hardest_day']
    cell = lambda big, small: (f'<div style="flex: 1 1 0; display: flex; flex-direction: column; gap: 2px; padding: 4px 0 10px; align-items: center; min-width: 0">'
                               f'<span style="font: 800 17px {HEAD}; white-space: nowrap">{big}</span><span style="font: 600 11.5px {BODY}; color: {INK2}; white-space: nowrap">{small}</span></div>')
    sep = f'<span style="width: 1px; background: {LINE}; margin-bottom: 10px"></span>'
    top = (f'<div style="display: flex; border-bottom: 1px solid {LINE}; margin-bottom: 8px">'
           + cell(f'{n + 1} days', plural(n, 'night')) + sep + cell(f'{st["miles"]:g} mi', f'↑{st["gain"]:,} ↓{st["loss"]:,} ft') + sep
           + cell(f'<span style="display: inline-flex; align-items: center; gap: 6px">{bars(st["difficulty"], 14)}{st["difficulty"]}</span>', f'Hardest day {hd["miles"]:g} mi') + '</div>')
    key_i = lambda svg, t: f'<span style="display: inline-flex; align-items: center; gap: 5px">{svg}{t}</span>'
    key = (f'<div style="display: flex; gap: 14px; flex-wrap: wrap; font: 600 11.5px {BODY}; color: {INK2}; margin-top: 6px">'
           + key_i(f'<svg width="14" height="14" viewBox="-7 -7 14 14" aria-hidden="true"><circle r="6" fill="{FOREST}"/></svg>', 'Camp')
           + key_i(f'<svg width="12" height="14" viewBox="-6 -8 12 14" aria-hidden="true"><path d="M0 -7 C3 -3 5 -0.5 5 2 A5 5 0 0 1 -5 2 C-5 -0.5 -3 -3 0 -7Z" fill="{SKY_INK}"/></svg>', 'Water')
           + key_i(f'<svg width="14" height="14" viewBox="-7 -7 14 14" aria-hidden="true"><circle r="6" fill="{OCHRE_INK}"/></svg>', 'Sight') + '</div>')
    return ccard(top + glance_svg(net, plan, trip, ctx) + key, 14)


def fold(icon_, bg, fg, title, sub, href, open_=False, inner=''):
    chev = ic('chev-d', 18, FOREST if open_ else INK3, 2.3)
    if open_:
        chev = chev.replace('display: block', 'display: block; transform: rotate(180deg)')
    head = (f'<a href="{href}" aria-expanded="{"true" if open_ else "false"}" style="display: flex; align-items: center; gap: 12px; padding: 14px 16px; text-decoration: none; color: {INK}">'
            f'{tile(icon_, bg, fg, 40)}<span style="flex: 1 1 auto; min-width: 0"><span style="display: block; font: 700 15.5px {BODY}">{title}</span>'
            f'<span style="display: block; font: 500 13px {BODY}; color: {INK2}; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{sub}</span></span>{chev}</a>')
    return (f'<div style="background: {SURF}; border: 1px solid {LINE}; border-radius: 20px; overflow: hidden">{head}'
            + (f'<div style="padding: 0 16px 16px">{inner}</div>' if open_ else '') + '</div>')


def day_lines(net, plan, trip, ctx, open_day=None, href=lambda i: '#'):
    out = ''
    for i, d in enumerate(plan.days):
        last = i == len(plan.days) - 1
        dest = ('Rest day' if d.layover else name_of(net, d.b))
        date = trip.start + dt.timedelta(days=i)
        on = i == open_day
        out += (f'<a href="{href(i)}" style="display: flex; align-items: center; gap: 10px; padding: 11px 0; border-top: 1px solid {LINE}; text-decoration: none; color: {INK}">'
                f'<span style="width: 50px; flex: none; height: 24px; border-radius: 12px; background: {DAY[i % len(DAY)]}; color: #FFFFFF; font: 700 11.5px {BODY}; display: inline-flex; align-items: center; justify-content: center">Day {i + 1}</span>'
                f'<span style="flex: 1 1 auto; min-width: 0; font: 700 14px {BODY}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{escape(dest)}</span>'
                f'<span style="font: 800 14px {HEAD}">{"Rest" if d.layover else f"{d.miles:g} mi"}</span>{ic("chev-d", 16, INK3, 2.2)}</a>')
        if on:
            lms = ', '.join(lm['name'] for lm in K.day_landmarks(d) if lm['anchor'] != d.a)
            w = None if last else K.water(d.b, ctx.get('cond'), ctx.get('reports'), date)
            x = trip.nights[i] if i < len(trip.nights) else None
            line = lambda icon_, col, t: f'<div style="display: flex; gap: 8px; align-items: flex-start; font: 600 13px/1.4 {BODY}; color: {col}">{icon_}<span>{t}</span></div>'
            out += ('<div style="display: flex; flex-direction: column; gap: 7px; padding: 0 0 12px 60px">'
                    + line(ic('cal', 15, INK2), INK2, f'{date:%a %b} {date.day} · ↑{d.gain:,} ft ↓{d.loss:,} ft')
                    + (line(lm_svg_inline(15), OCHRE_INK, f'You’ll see: {escape(lms)}') if lms else '')
                    + (line(ic('water', 15, SKY_INK), SKY_INK, f'Water: {escape(w["line"])}' + (f' · {escape(w["note"])}' if w.get("note") else '')) if w else '')
                    + (line(ic('tent', 15, SAGE_INK), SAGE_INK, f'{plural(x.spots, "site")} left') if x and x.status == E.OPEN else '')
                    + '</div>')
    return out


def animals_inner():
    wl = K.wildlife()
    rows = ''.join(f'<div style="display: flex; gap: 10px; align-items: flex-start; padding: 8px 0; border-top: 1px solid {LINE}"><span style="font: 700 14px {BODY}; width: 112px; flex: none">{escape(a["name"])}</span>'
                   f'<span style="font: 500 13px/1.4 {BODY}; color: {INK2}">{escape(a["text"])}</span></div>' for a in wl['animals'])
    look = {'bring': (SAGE_BG, SAGE_INK, 'check', 'Bring one'), 'not_needed': (SUNK, INK3, 'x', 'Not needed'), 'dont': (OCHRE_BG, OCHRE_INK, 'info', 'Don’t')}
    tiles_ = ''
    for s_ in wl['storage']:
        bg, fg, icon_, word = look[s_['value']]
        tiles_ += (f'<div style="flex: 1 1 0; border-radius: 14px; padding: 10px 8px; background: {bg}; display: flex; flex-direction: column; align-items: center; gap: 4px; text-align: center">'
                   f'{ic(icon_, 18, fg, 2.6)}<span style="font: 700 12.5px/1.25 {BODY}">{escape(s_["name"])}</span><span style="font: 700 11.5px {BODY}; color: {fg}">{word}</span></div>')
    src = wl['animals'][0]['source'] if wl['animals'] else ''
    return (rows + f'<div style="font: 700 14px {BODY}; margin: 12px 0 8px">What to bring</div><div style="display: flex; gap: 6px">{tiles_}</div>'
            f'<div style="font: 500 12px/1.45 {BODY}; color: {INK3}; margin-top: 10px">Never leave food in your pack, even for a minute. Source: {escape(src)}.</div>')


def detail_page(net, q, trip, back_href, asof, share_url, ctx=None):
    ctx = ctx or {}
    plan, group = trip.plan, q.group_size
    det = E.detail(net, trip, group)
    n = len(plan.camps)
    opened = set(ctx.get('open') or ())
    here = lambda sec: trip_href(q, plan.key, trip.start, '/trip') + f'&open={sec}#{sec}'
    hero = detail_map(plan, back_href, share_url, net)
    exp = K.experience(net, plan, trip.start)
    fr = {'Corridor': 'first', 'Threshold': 'next'}.get(exp['zone'], '')
    f = dict(first=fr, experts=sorted({m['source'] for m in K.expert_matches(plan)}))
    tags = first_tag(f) + (tag(f'On {len(f["experts"])} expert list' + ('s' if len(f['experts']) > 1 else ''), 'night') if f['experts'] else '')
    wp = K.water_plan(net, plan, ctx.get('cond'), ctx.get('reports'), trip.start)
    if wp['every_night']:
        tags += tag('Water every night', 'open')
    cboxes = conditions_boxes(net, plan, ctx)
    a_ = K.access_for(plan.start)
    wl = K.wildlife()
    folds = (fold('route', SUNK, INK, 'Each day', f'{len(plan.days)} days · longest {max(d.miles for d in plan.days):g} mi', here('days'), 'days' in opened,
                  day_lines(net, plan, trip, ctx, 0 if 'days' in opened else None))
             + fold('water', SKY_BG, SKY_INK, 'Water', wp['summary'], here('water'), 'water' in opened, water_card(net, plan, trip.start, ctx))
             + fold('info', OCHRE_BG, OCHRE_INK, 'Animals &amp; food', ' and '.join(a['name'].lower() for a in wl['animals'][:2]).capitalize() + ' · animal-proof bag',
                    here('animals'), 'animals' in opened, animals_inner())
             + fold('users', SAGE_BG, SAGE_INK, 'Experience', escape(exp['label']), here('exp'), 'exp' in opened, experience_card(net, plan, trip.start))
             + fold('bus', SUNK, INK, 'Getting there', escape(a_['short']) if a_ else 'Parking and roads', here('access'), 'access' in opened, access_card(net, plan)))
    content = (f'{hero}<div style="padding: 16px 16px 0; display: flex; flex-direction: column; gap: 8px">'
               + (f'<div style="display: flex; gap: 6px; flex-wrap: wrap">{tags}</div>' if tags else '')
               + f'<h1 style="margin: 0; font: 800 27px/1.1 {HEAD}; letter-spacing: -0.02em">{det["name"]}</h1>'
               f'<div style="font: 600 14px {BODY}; color: {INK2}">{long_range(trip.start, trip.end)} · {plural(group, "person").replace("persons", "people")}</div></div>'
               f'<div style="padding: 12px 16px 0">{avail_box(trip, asof)}</div>'
               + (f'<div style="padding: 12px 16px 0; display: flex; flex-direction: column; gap: 10px">{cboxes}</div>' if cboxes else '')
               + f'<div style="padding: 12px 16px 0">{glance_card(net, plan, trip, ctx, det)}</div>'
               f'<div style="padding: 14px 16px 28px; display: flex; flex-direction: column; gap: 10px"><div style="font: 800 17px {HEAD}; padding: 4px 2px 0">More about this trip</div>{folds}</div>')
    book = trip_href(q, plan.key, trip.start, '/book')
    pdf = f'<a href="{trip_href(q, plan.key, trip.start, "/trip.pdf")}" aria-label="Download itinerary (PDF)" style="width: 52px; height: 52px; border-radius: 26px; border: 1.5px solid {LINE2}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("copy", 20, INK)}</a>'
    if trip.status == 'open':
        foot = bar(btn_primary('Book this trip', book, 'tent') + pdf)
    elif trip.status == 'watch':
        foot = bar(btn_primary('Watch this trip', book, 'bell') + pdf)
    elif trip.status == 'walkup':
        foot = bar(btn_primary('How to book this trip', book, 'tent') + pdf)
    else:
        foot = bar(btn_primary('Find other dates', U('/route', q, r=folder_id(plan)), 'cal'))
    return phone(f'TREKK · {det["name"]}', '', content, foot)


# ---------- Book: step 1 of 3, then Your trip ----------
def journey(step):
    out = ''
    for i, t in enumerate(('Book', 'Get ready', 'Go')):
        done, cur = i < step, i == step
        mark = ic('check', 15, '#FFFFFF', 3) if done else f'{i + 1}'
        out += (f'<div style="flex: 1 1 0; display: flex; flex-direction: column; align-items: center; gap: 5px; position: relative; z-index: 1">'
                f'<span style="width: 32px; height: 32px; border-radius: 16px; background: {FOREST if (done or cur) else LINE2}; color: {"#FFFFFF" if (done or cur) else INK2}; font: 800 14px {HEAD}; display: inline-flex; align-items: center; justify-content: center; {"box-shadow: 0 0 0 4px " + SAGE_BG if cur else ""}">{mark}</span>'
                f'<span style="font: 700 12.5px {BODY}; color: {INK if (done or cur) else INK3}">{t}</span></div>')
    return (f'<div style="position: relative; display: flex"><span style="position: absolute; left: 16%; right: 16%; top: 15px; height: 2px; background: {LINE2}"></span>{out}</div>')


def book_page(net, q, trip, asof, pdf_href, back_href, part=False, ctx=None):
    plan, group = trip.plan, q.group_size
    det = E.detail(net, trip, group)
    n = len(plan.camps)
    today = (ctx or {}).get('today') or dt.date.today()
    link = det['booking_guide']['link']
    tb = topbar(back_href, title_center('Book your permit', f'{det["name"]} · {short_range(trip.start, trip.end)}'))
    steps = ccard(f'<div style="font: 800 18px {HEAD}">Tap these on Recreation.gov</div>'
                  f'<div style="font: 500 13px {BODY}; color: {INK2}; margin-top: 2px">Your start date is already filled in.</div>{tap_steps(net, trip, group, det)}', 16)
    c = det['cost']
    per = c['total'] / group
    opened = set((ctx or {}).get('open') or ())
    here = lambda sec: trip_href(q, plan.key, trip.start, '/book') + f'&open={sec}#{sec}'
    folds = (fold('tag', SUNK, INK, f'${c["total"]:,} total · ${per:,.2f} each'.replace('.00 ', ' ').replace('.00', ''), 'Split the cost · coming soon', here('cost'), 'cost' in opened, cost_card(det, group, n))
             + fold('bus', SUNK, INK, 'Parking &amp; shuttle', escape((K.access_for(plan.start) or {}).get('short', 'Parking and roads')), here('access'), 'access' in opened, access_card(net, plan)))
    content = (f'{tb}<div style="padding: 8px 16px 24px; display: flex; flex-direction: column; gap: 12px">{ccard(journey(1, "Book it"), 14)}'
               + (avail_box(trip, asof) if trip.status != 'open' else '')
               + f'{conditions_boxes(net, plan, ctx)}{steps}{walkup_block(trip, today)}{folds}{download_block(pdf_href)}<div style="height: 46px"></div></div>')
    after = trip_href(q, plan.key, trip.start, '/yourtrip')
    foot = (f'<div class="t-foot" style="position: absolute; left: 0; right: 0; bottom: 0; box-sizing: border-box; padding: 12px 16px 14px; background: {SURF}; border-top: 1px solid {LINE}; display: flex; flex-direction: column; gap: 6px">'
            f'{btn_primary("Open Recreation.gov", trip_href(q, plan.key, trip.start, "/go/recgov"), "ext", attrs=NEW_TAB)}'
            f'<a href="{after}" style="text-align: center; font: 700 14.5px {BODY}; color: {TEAL}; padding: 6px 0">I booked it →</a></div>')
    return phone('TREKK · Book your permit', '', content, foot)


def your_trip_page(net, q, trip, pdf_href, share_url, ctx=None):
    ctx = ctx or {}
    plan = trip.plan
    today = ctx.get('today') or dt.date.today()
    days_to = (trip.start - today).days
    det = E.detail(net, trip, q.group_size)
    tb = topbar(trip_href(q, plan.key, trip.start, '/book'), title_center('Your trip', det['name']))
    count = (f'<div style="display: flex; align-items: center; gap: 14px; margin-top: 14px"><div style="width: 74px; height: 74px; border-radius: 37px; background: {FOREST}; color: #FFFFFF; display: flex; flex-direction: column; align-items: center; justify-content: center; flex: none">'
             f'<span style="font: 800 26px/1 {HEAD}">{days_to}</span><span style="font: 700 10.5px {BODY}; opacity: 0.85">DAYS</span></div>'
             f'<div><div style="font: 800 19px/1.2 {HEAD}">{long_range(trip.start, trip.end)}</div><div style="font: 500 13px {BODY}; color: {INK2}; margin-top: 2px">{plural(q.group_size, "person").replace("persons", "people")} · permit booked</div></div></div>')

    def item(t, sub, done=False, action=''):
        box = (f'<span style="width: 24px; height: 24px; border-radius: 7px; border: 2px solid {FOREST if done else LINE2}; background: {FOREST if done else SURF}; display: inline-flex; align-items: center; justify-content: center; flex: none; box-sizing: border-box">'
               + (ic('check', 14, '#FFFFFF', 3) if done else '') + '</span>')
        return (f'<label style="display: flex; gap: 12px; align-items: center; padding: 11px 0; border-top: 1px solid {LINE}">{box}'
                f'<span style="flex: 1 1 auto; min-width: 0"><span style="display: block; font: 700 14.5px {BODY}; {"text-decoration: line-through; color: " + INK3 if done else ""}">{t}</span>'
                f'<span style="display: block; font: 500 12.5px {BODY}; color: {INK2}">{sub}</span></span>{action}</label>')
    small = lambda t, href='#': f'<a href="{href}" style="font: 700 13px {BODY}; color: {TEAL}; white-space: nowrap">{t}</a>'
    wl = K.wildlife()
    store = next((s_['name'] for s_ in wl['storage'] if s_['value'] == 'bring'), 'Food storage')
    a_ = K.access_for(plan.start)
    wp = K.water_plan(net, plan, ctx.get('cond'), ctx.get('reports'), trip.start)
    checklist = ccard(f'<div style="font: 800 17px {HEAD}; margin-bottom: 4px">Get ready</div>'
                      + item('Book the permit', 'Done', True)
                      + item('Print your permit', 'You need it with you below the rim')
                      + item(escape(store), 'Mice and ravens visit every camp')
                      + item('Water', escape(wp['summary']) + ' · bring a way to treat it')
                      + (item('Getting there', escape(a_['short'])) if a_ else '')
                      + item('Tell someone your plan', 'Send them your itinerary', action=small('Share'))
                      + item('Add to calendar', 'Your dates and a reminder to print the permit', action=small('Add')), 16)
    cond = ctx.get('cond')
    closed = CN.why_blocked(plan, cond, today) if cond else []
    watch_t = 'Part of your route is closed (NPS)' if closed else 'No closures on your route (NPS)'
    watch = ccard(f'<div style="display: flex; align-items: center; gap: 12px">{tile("bell", SKY_BG, SKY_INK, 40)}<span><span style="display: block; font: 700 15px {BODY}">We’re watching your route</span>'
                  f'<span style="display: block; font: 500 13px/1.4 {BODY}; color: {INK2}; margin-top: 2px">{watch_t}. We text you 2 days before with water and closures.</span></span></div>', 14)
    after = ccard(f'<a href="{trip_href(q, plan.key, trip.start, "/water")}" style="display: flex; align-items: center; gap: 12px; text-decoration: none; color: {INK}">{tile("water", SKY_BG, SKY_INK, 40)}'
                  f'<span style="flex: 1 1 auto"><span style="display: block; font: 700 15px {BODY}">After your trip</span><span style="display: block; font: 500 13px {BODY}; color: {INK2}; margin-top: 2px">One tap: how was the water? It helps the next hikers.</span></span>{ic("chev-r", 18, INK3, 2.2)}</a>', 14)
    content = (f'{tb}<div style="padding: 8px 16px 24px; display: flex; flex-direction: column; gap: 12px">'
               f'{ccard(journey(2, "Get ready") + count, 16)}{checklist}{watch}{after}</div>')
    pdf = f'<a href="{pdf_href}" aria-label="Download itinerary (PDF)" style="width: 52px; height: 52px; border-radius: 26px; border: 1.5px solid {LINE2}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("copy", 20, INK)}</a>'
    foot = bar(f'<button type="button" data-share="{escape(share_url)}" data-title="{escape(det["name"])}" style="height: 52px; padding: 0 24px; border-radius: 26px; border: none; background: {FOREST}; color: #FFFFFF; font: 700 16px {BODY}; display: inline-flex; align-items: center; justify-content: center; gap: 10px; flex: 1 1 auto; cursor: pointer">{ic("share", 20, "#FFFFFF", 2.4)}<span>Share with your group</span></button>{pdf}')
    return phone('TREKK · Your trip', '', content, foot)


# =====================================================================================================
# v4 (TREKK Trip Planner — MVP screens v4): Results, Sort & filter, No trips, Route plans, Trip, Book.
# These replace the earlier versions above.
# =====================================================================================================
def filter_button(q, href=None):
    n = q.filter_count
    badge = (f'<span style="position: absolute; right: -3px; top: -3px; min-width: 19px; height: 19px; border-radius: 10px; background: {FOREST}; color: #fff; '
             f'font: 700 11px {BODY}; display: inline-flex; align-items: center; justify-content: center; border: 2px solid {BG}; box-sizing: border-box">{n}</span>' if n else '')
    return (f'<a href="{href or U("/filters", q)}" aria-label="Sort and filter" style="position: relative; width: 48px; height: 48px; border-radius: 24px; background: {SUNK}; '
            f'display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("sliders", 21, INK, 2.2)}{badge}</a>')


def search_head(q):
    """v4 header: the search (tap to change it) and the filter button."""
    l1 = f'{where_value(q)} · {when_value(q, compact=True)}'
    l2 = ' · '.join([length_value(q), plural(q.group_size, 'person').replace('persons', 'people')])
    pill = (f'<a href="{U("/", q)}" style="flex: 1 1 auto; min-width: 0; height: 52px; border-radius: 26px; background: {SURF}; border: 1px solid {LINE}; display: flex; align-items: center; gap: 12px; '
            f'padding: 0 16px; text-decoration: none; color: {INK}; box-sizing: border-box; {SH}">{ic("search", 18, INK, 2.3)}'
            f'<span style="flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 1px"><span style="font: 700 14px {BODY}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{l1}</span>'
            f'<span style="font: 500 12.5px {BODY}; color: {INK2}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{l2}</span></span></a>')
    return f'<div style="display: flex; align-items: center; gap: 10px; padding: 12px 16px 8px">{pill}{filter_button(q)}</div>'


def closed_note_short(hidden):
    """'Some trips may be hidden due to trail closures.' Tap it to see which closures (NPS)."""
    n, sts = hidden
    if not n:
        return ''
    names = list(dict.fromkeys(CN.short_reason(x) for x in sts)) if sts else []
    more = (f'<div style="margin-top: 6px; font: 500 12.5px/1.45 {BODY}">{plural(n, "trip")} hidden: {escape(_and(names))} '
            f'{"is" if len(names) == 1 else "are"} closed (NPS).</div>') if names else ''
    return (f'<details style="margin: 0 16px 14px; padding: 11px 14px; border-radius: 16px; background: {OCHRE_BG}; font: 500 13px/1.4 {BODY}; color: {OCHRE_INK}">'
            f'<summary style="list-style: none; display: flex; gap: 10px; align-items: center; cursor: pointer">{ic("info", 18, OCHRE_INK)}'
            f'<span>Some trips may be hidden due to trail closures.</span></summary>{more}</details>')


def best_pill(b, nights):
    a, z = b['start'], b['start'] + dt.timedelta(days=nights)
    if b['status'] == 'watch':
        return status(f'Watch: {short_range(a, z)}', 'low')
    if b['fewest'] <= 1:
        return status(f'Best: {short_range(a, z)} · 1 spot', 'low')
    return status(f'Best: {short_range(a, z)} · {b["fewest"]}+ spots')


def card_map(w, h, plan):
    """Card size: the route on the relief, trailheads, no labels, no arrows (How TREKK draws a map)."""
    days = plan_points(plan)
    allp = [p for d in days for p in d]
    xs = [p[0] for p in allp]; ys = [p[1] for p in allp]
    m = Map(w, h, bbox=(min(xs), min(ys), max(xs), max(ys)), pad=50)
    for i, d in enumerate(days):
        m.route(d, DAY[i % len(DAY)], width=4.2, arrows=False)
    m.th(plan.start)
    if plan.end != plan.start:
        m.th(plan.end)
    return m.html('Route map', 0)


def result_card(net, q, f):
    single = f['ways'] == 1
    plan = f['best']['agg'].info.plan
    s, e = f['start'], f['end']
    ths = (f'{E.TRAILHEAD_SHORT.get(s, name_of(net, s))} → {E.TRAILHEAD_SHORT.get(e, name_of(net, e))}' if e != s
           else f'From {E.TRAILHEAD_SHORT.get(s, name_of(net, s))} and back')
    more = 'See plan' if single else 'See all plans'
    body = (f'<div style="padding: 12px 14px 14px; display: flex; flex-direction: column; gap: 8px">'
            f'<div><h3 style="margin: 0; font: 800 19px/1.2 {HEAD}">{f["name"]}</h3><div style="font: 600 13px {BODY}; color: {INK2}; margin-top: 2px">{ths}</div></div>'
            f'{mini_stats(f)}'
            f'<div style="display: flex; align-items: center; justify-content: space-between; gap: 6px 8px; flex-wrap: wrap">{best_pill(f["best"], len(plan.camps))}'
            f'<span style="font: 700 13px {BODY}; color: {TEAL}; white-space: nowrap; display: inline-flex; align-items: center; gap: 2px">{more}{ic("chev-r", 14, TEAL, 2.4)}</span></div></div>')
    wrap = (f'<div style="background: {SURF}; border: 1px solid {LINE}; border-radius: 22px; overflow: hidden; {SH}">'
            f'{card_map(358, 130, plan)}{body}</div>')
    href = trip_href(q, plan.key, f['best']['start'], '/trip') if single else U('/route', q, r=f['id'])
    return f'<a href="{href}" aria-label="{f["name"]}" style="display: block; text-decoration: none; color: inherit">{wrap}</a>'


def results_page(net, q, res, asof, limit, hidden=(0, []), closest=(), later=(), release=None):
    here = U('/results', q, lim=limit if limit > 4 else None)
    head = (f'<div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 16px 12px">'
            f'<h1 style="margin: 0; font: 800 28px/1.1 {HEAD}; letter-spacing: -0.02em">{plural(len(res), "route")}</h1>'
            f'<a href="{here}" aria-label="Re-check availability (spots as of {escape(asof)})" style="width: 44px; height: 44px; border-radius: 22px; border: 1px solid {LINE}; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("refresh", 19, INK)}</a></div>')
    first = [f for f in res if f.get('first')] if q.exp == 'new' else res
    rest = [f for f in res if not f.get('first')] if q.exp == 'new' else []
    show_rest = bool(int(q.params().get('more', 0) if False else 0))
    cards = ''.join(result_card(net, q, f) for f in first[:limit])
    if len(first) > limit:
        n = min(len(first) - limit, 10)
        cards += pill_button(f'Show {plural(n, "more route")}', U('/results', q, lim=limit + 10), 'route', chevron=False)
    if rest:
        cards += (f'<details style="background: {SURF}; border: 1px solid {LINE}; border-radius: 20px; padding: 0 14px">'
                  f'<summary style="list-style: none; display: flex; align-items: center; gap: 12px; padding: 14px 0; cursor: pointer">{tile("lock", SUNK, INK2, 40)}'
                  f'<span style="flex: 1 1 auto"><span style="display: block; font: 700 15px {BODY}">Needs canyon experience · {plural(len(rest), "route")}</span>'
                  f'<span style="display: block; font: 500 13px {BODY}; color: {INK2}; margin-top: 2px">Rough trails and long dry stretches. Tap to show.</span></span>{ic("chev-d", 18, INK3, 2.2)}</summary>'
                  f'<div style="display: flex; flex-direction: column; gap: 14px; padding-bottom: 14px">{"".join(result_card(net, q, f) for f in rest[:10])}</div></details>')
    none = f'<div style="font: 500 14px/1.45 {BODY}; color: {INK2}">No trip matches every pick for these dates.</div>' if not res and closest else ''
    if later:
        rl = release or {}
        cards += (f'<div style="padding: 10px 2px 0"><div style="font: 800 19px {HEAD}">Plan ahead · {escape(rl.get("month", ""))} dates</div>'
                  f'<div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin-top: 3px">Not released yet. Open to everyone {escape(rl.get("public", ""))}'
                  f'{("; " + escape(rl["lottery_text"])) if rl.get("lottery_text") else ""}. Plan now and we’ll remind you.</div></div>')
        cards += ''.join(later_card(net, q, p, d) for p, d in later)
    lst = (f'<div style="display: flex; flex-direction: column; gap: 14px; padding: 0 16px 24px">{none}{cards}'
           f'{closest_section(net, q, closest)}</div>')
    return phone('TREKK · Results', search_head(q) + head + closed_note_short(hidden), lst)


def later_card(net, q, plan, start):
    """A route for dates that aren't released yet: plan it now (the trip page has the reminders)."""
    st = E.plan_stats(plan)
    n = len(plan.camps)
    s, e = plan.start, plan.end
    ths = (f'{E.TRAILHEAD_SHORT.get(s, name_of(net, s))} → {E.TRAILHEAD_SHORT.get(e, name_of(net, e))}' if e != s
           else f'From {E.TRAILHEAD_SHORT.get(s, name_of(net, s))} and back')
    sc = R.schedule(start)
    camps = ' → '.join(name_of(net, c).replace(' Campground', '') for i, c in enumerate(plan.camps) if i == 0 or plan.camps[i - 1] != c)
    body = (f'<div style="padding: 12px 14px 14px; display: flex; flex-direction: column; gap: 7px">'
            f'<div><h3 style="margin: 0; font: 800 18px/1.2 {HEAD}">{E.route_name(plan)}</h3><div style="font: 600 13px {BODY}; color: {INK2}; margin-top: 2px">{ths}</div></div>'
            f'<div style="font: 500 13px/1.4 {BODY}; color: {INK2}">{plural(n, "night")} · {st["miles"]:g} mi · {escape(camps)}</div>'
            f'<div style="display: flex; align-items: center; justify-content: space-between; gap: 8px">{night_chip("Opens " + R.md(sc.public), "later")}'
            f'<span style="font: 700 13px {BODY}; color: {TEAL}; white-space: nowrap">Plan it ›</span></div></div>')
    wrap = f'<div style="background: {SURF}; border: 1px solid {LINE}; border-radius: 22px; overflow: hidden; {SH}">{card_map(358, 120, plan)}{body}</div>'
    href = trip_href(q, plan.key, start, '/trip')
    return f'<a href="{href}" style="display: block; text-decoration: none; color: inherit">{wrap}</a>'


def filters_page(q, counts, back_href):
    """p21: Sort by (dropdown), Difficulty, Availability, Trip shape."""
    def link(**ch):
        return U('/filters', replace(q, **ch))

    def chip(inner, on, href):
        return (f'<a href="{href}" role="button" aria-pressed="{"true" if on else "false"}" style="height: 40px; padding: 0 14px; border-radius: 20px; border: {"2px solid " + FOREST if on else "1.5px solid " + LINE2}; '
                f'background: {SAGE_BG if on else SURF}; display: inline-flex; align-items: center; gap: 7px; font: 700 14px {BODY}; color: {INK}; white-space: nowrap; text-decoration: none; box-sizing: border-box">{inner}</a>')

    def sec(t, sub, inner):
        s = f'<div style="font: 500 13px/1.4 {BODY}; color: {INK2}; margin-top: 2px">{sub}</div>' if sub else ''
        return f'<section style="padding: 16px 20px; display: flex; flex-direction: column; gap: 12px; border-bottom: 1px solid {LINE}"><div><h2 style="margin: 0; font: 700 16px {BODY}">{t}</h2>{s}</div>{inner}</section>'
    opts = ''.join(f'<option value="{escape(link(sort=k))}"{" selected" if q.sort == k else ""}>{t}</option>' for k, t, _ in SORTS)
    sort = (f'<label style="position: relative; display: block"><select aria-label="Sort by" onchange="location.href=this.value" '
            f'style="width: 100%; height: 50px; padding: 0 44px 0 16px; border-radius: 14px; border: 1.5px solid {LINE2}; background: {SURF}; font: 600 15.5px {BODY}; color: {INK}; -webkit-appearance: none; appearance: none">{opts}</select>'
            f'<span style="position: absolute; right: 14px; top: 15px; pointer-events: none">{ic("chev-d", 20, INK, 2.2)}</span></label>')
    diff = ''.join(chip(f'{bars(t, 14)}{t}', t in q.difficulty, link(difficulty=tuple(x for x in DIFFS if (x in q.difficulty) != (x == t))))
                   for t in DIFFS)

    def radio(t, on, href):
        dot = f'<span style="width: 22px; height: 22px; border-radius: 11px; box-sizing: border-box; border: {"7px solid " + FOREST if on else "2px solid " + LINE2}; background: #fff; flex: none"></span>'
        return (f'<a href="{href}" role="radio" aria-checked="{"true" if on else "false"}" style="display: flex; gap: 12px; align-items: center; padding: 14px; border-radius: 16px; border: {"2px solid " + FOREST if on else "1.5px solid " + LINE2}; '
                f'background: {SAGE_BG if on else SURF}; text-decoration: none; box-sizing: border-box">{dot}<span style="font: 700 15px {BODY}; color: {INK}">{t}</span></a>')
    avail = (f'<div role="radiogroup" style="display: flex; flex-direction: column; gap: 8px">{radio("Show only available", q.avail == "open", link(avail="open"))}'
             f'{radio("Show all trips", q.avail != "open", link(avail="all"))}</div>')
    shapes = ''.join(chip(t, q.shape == k, link(shape=k)) for k, t in (('', 'Any'), ('loop', 'Loop'), ('oab', 'Out and back'), ('p2p', 'Point to point')))
    content = (f'<div style="background: {SURF}; min-height: 100vh">'
               f'<div style="display: flex; align-items: center; justify-content: space-between; padding: 8px 8px 2px; border-bottom: 1px solid {LINE}">'
               f'<a href="{back_href}" aria-label="Close" style="width: 44px; height: 44px; display: inline-flex; align-items: center; justify-content: center">{ic("x", 22, INK, 2.2)}</a>'
               f'<h1 style="margin: 0; font: 800 18px {HEAD}">Sort &amp; filter</h1><a href="{link(difficulty=(), shape="", avail="open", sort="best")}" style="height: 44px; padding: 0 12px; display: inline-flex; align-items: center; font: 700 15px {BODY}; color: {TEAL}; text-decoration: none">Reset</a></div>'
               + sec('Sort by', None, sort)
               + sec('Difficulty', 'Based on the hardest day.', f'<div style="display: flex; gap: 8px; flex-wrap: wrap">{diff}</div>')
               + sec('Availability', None, avail)
               + sec('Trip shape', None, f'<div style="display: flex; gap: 8px; flex-wrap: wrap">{shapes}</div>')
               + '</div>')
    foot = bar(btn_primary(f'Show {plural(counts["total"], "trip")}', U('/results', q), None))
    return phone('TREKK · Sort & filter', '', content, foot)


def noresults_page(q, alt, net=None, hidden=(0, [])):
    """p22: No trips fit all of these. Try loosening one thing."""
    def option(a):
        tops = ''.join(f'<div style="display: flex; justify-content: space-between; gap: 10px; padding: 7px 0; border-top: 1px solid {LINE}; font: 600 13.5px {BODY}">'
                       f'<span>{escape(n)}</span><span style="color: {SAGE_INK}; font-weight: 700">{plural(t, "trip")}</span></div>' for n, t in a['top'])
        return ccard(f'<div style="display: flex; justify-content: space-between; align-items: baseline; gap: 10px"><span style="font: 800 17px/1.25 {HEAD}">{escape(a["title"])}</span>'
                     f'<span style="font: 700 13px {BODY}; color: {INK2}; white-space: nowrap">{plural(a["trips"], "trip")}</span></div>'
                     f'<details style="margin-top: 8px"><summary style="list-style: none; display: flex; align-items: center; justify-content: space-between; gap: 10px; cursor: pointer">'
                     f'<span style="display: inline-flex; align-items: center; gap: 4px; font: 600 13px {BODY}; color: {INK2}">{plural(a["routes"], "route")}{ic("chev-d", 14, INK2, 2.2)}</span>'
                     f'<a href="{U("/results", a["query"])}" style="height: 36px; padding: 0 16px; border-radius: 18px; background: {SAGE_BG}; display: inline-flex; align-items: center; text-decoration: none; font: 700 13.5px {BODY}; color: {FOREST}">Show these trips</a></summary>'
                     f'<div style="margin-top: 8px">{tops}</div></details>', 16)
    filt = [a for a in alt['alternatives'] if a.get('kind') == 'filters'] or alt['alternatives']
    opts = ''.join(option(a) for a in filt)
    change = ccard(f'<a href="{U("/when", q)}" style="display: flex; align-items: center; justify-content: space-between; text-decoration: none; color: {INK}; font: 700 15px {BODY}">'
                   f'Change nights or dates{ic("chev-r", 18, INK3, 2.2)}</a>', 16)
    content = (f'{search_head(q)}<div style="padding: 14px 16px 24px; display: flex; flex-direction: column; gap: 12px">'
               f'<div><h1 style="margin: 0; font: 800 26px/1.15 {HEAD}; letter-spacing: -0.02em">No trips fit all of these</h1>'
               f'<div style="font: 500 14px {BODY}; color: {INK2}; margin-top: 4px">Try loosening one thing.</div></div>{opts}{change}</div>')
    return phone('TREKK · No trips found', '', content)


def mini_profile(net, plan, w=318, h=96, full=()):
    """Elevation by day (each day its own colour), numbered camps, miles under each day."""
    pr = E.profile(net, plan)
    pts = [(p['mile'], p['elev']) for p in pr['points']]
    if len(pts) < 2:
        return ''
    ends = [m['mile'] for m in pr['mile_markers'][1:]]
    total = pts[-1][0] or 1
    lo = min(e for _, e in pts) - 300
    hi = max(e for _, e in pts) + 200
    pl, pr_, pt, pb = 6, 6, 8, 22
    X = lambda m: pl + m / total * (w - pl - pr_)
    Y = lambda e: pt + (1 - (e - lo) / (hi - lo)) * (h - pt - pb)
    g = ''
    bounds = [0.0] + ends
    days = [d for d in plan.days if not d.layover]
    for i in range(min(len(days), len(bounds) - 1)):
        a, b = bounds[i], bounds[i + 1]
        seg = [(m, e) for m, e in pts if a - 1e-6 <= m <= b + 1e-6]
        if len(seg) < 2:
            continue
        col = DAY[i % len(DAY)]
        d = 'M' + ' L'.join(f'{X(m):.1f} {Y(e):.1f}' for m, e in seg)
        g += (f'<path d="{d} L{X(seg[-1][0]):.1f} {h - pb} L{X(seg[0][0]):.1f} {h - pb} Z" fill="{col}" opacity="0.15"/>'
              f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2.4" stroke-linejoin="round"/>'
              f'<text x="{(X(a) + X(b)) / 2:.1f}" y="{h - 6}" text-anchor="middle" font-family="Inter, sans-serif" font-size="10" font-weight="700" fill="{col}">{days[i].miles:g} mi</text>')
    for i, c in enumerate(plan.camps):
        if i + 1 >= len(bounds):
            break
        m = bounds[i + 1]
        e = min(pts, key=lambda p: abs(p[0] - m))[1]
        fill = OCHRE_INK if (i + 1) in full else FOREST
        g += (f'<circle cx="{X(m):.1f}" cy="{Y(e):.1f}" r="7.5" fill="{fill}" stroke="#FFFFFF" stroke-width="1.8"/>'
              f'<text x="{X(m):.1f}" y="{Y(e) + 3.4:.1f}" text-anchor="middle" font-family="Inter, sans-serif" font-size="9" font-weight="800" fill="#FFFFFF">{i + 1}</text>')
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Elevation by day" style="display: block">{g}</svg>'


def plan_card(svc, net, q, o):
    plan, st = o['agg'].info.plan, o['agg'].info.stats
    n = len(plan.camps)
    a, z = o['start'], o['start'] + dt.timedelta(days=n)
    nights = nights_of(svc, plan, a, q.group_size)
    full = tuple(i + 1 for i, x in enumerate(nights) if x.status != E.OPEN)
    camps = ' → '.join(name_of(net, c).replace(' Campground', '') for i, c in enumerate(plan.camps) if i == 0 or plan.camps[i - 1] != c)
    head = (f'<div style="display: flex; align-items: baseline; gap: 8px"><span style="font: 800 20px {HEAD}">{plural(n, "night")}</span>'
            f'<span style="flex: 1 1 auto; font: 600 13px {BODY}; color: {INK2}">{n + 1} days · {st["miles"]:g} mi</span>{ic("chev-r", 18, INK3, 2.2)}</div>'
            f'<div style="font: 500 13px/1.4 {BODY}; color: {INK2}">{escape(camps)}</div>')
    if not full:
        pill = status(f'{short_range(a, z)} · {o["fewest"]} spot{"s" * (o["fewest"] != 1)}')
    else:
        pill = status(f'{short_range(a, z)} · night {full[0]} full', 'low')
    foot = (f'<div style="display: flex; align-items: center; justify-content: space-between; gap: 8px">{pill}'
            f'<span style="display: inline-flex; align-items: center; gap: 6px; font: 700 13px {BODY}">{bars(o["agg"].info.tier, 13)}{o["agg"].info.tier}</span></div>')
    c = ccard(f'<div style="display: flex; flex-direction: column; gap: 8px">{head}<div style="margin: 2px -2px">{mini_profile(net, plan, 324, 96, full)}</div>{foot}</div>', 16)
    href = trip_href(q, plan.key, a, '/book' if o['status'] == 'watch' and q.avail != 'all' else '/trip')
    return f'<a href="{href}" style="display: block; text-decoration: none; color: inherit">{c}</a>'


def options_page(svc, net, q, f, opts, watch, order, limit):
    """p23: one route, every way to camp it (plans), most spots open first."""
    best = opts[0]['agg'].info.plan if opts else f['best']['agg'].info.plan
    hero = detail_map(best, U('/results', q), U('/route', q, r=f['id']), net)
    chip = lambda t, href, lead='': (f'<a href="{href}" style="height: 38px; padding: 0 14px; border-radius: 19px; border: 1.5px solid {LINE2}; background: {SURF}; display: inline-flex; align-items: center; gap: 6px; '
                                     f'font: 700 13.5px {BODY}; color: {INK}; text-decoration: none; white-space: nowrap; flex: none; box-sizing: border-box">{lead}{t}{"" if lead else ic("chev-d", 14, INK2, 2.2)}</a>')
    chips = (f'<div style="display: flex; gap: 8px; padding: 12px 16px 4px; overflow-x: auto; scrollbar-width: none">'
             f'{chip("Filters", U("/filters", q), ic("sliders", 16, INK, 2.2))}{chip("Nights", length_href(q))}{chip("Dates", when_href(q))}{chip("Difficulty", U("/filters", q))}</div>')
    sub = {'spots': 'most spots open first', 'miles': 'fewest miles first', 'easy': 'easiest first'}[order]
    intro = (f'{hero}<div style="padding: 16px 16px 0"><h1 style="margin: 0; font: 800 26px/1.1 {HEAD}; letter-spacing: -0.02em">{f["name"]}</h1></div>{chips}'
             f'<div style="padding: 8px 16px 12px; font: 600 13px {BODY}; color: {INK2}">{plural(f["ways"], "plan")} · {sub}</div>')
    cards = ''.join(plan_card(svc, net, q, o) for o in opts[:limit])
    rest = len(opts) - limit
    more = pill_button('Show more plans', U('/route', q, r=f['id'], o=order if order != 'spots' else None, lim=limit + 10), 'route', chevron=False) if rest > 0 else ''
    body = f'<div style="display: flex; flex-direction: column; gap: 12px; padding: 0 16px 24px">{cards}{more}</div>'
    return phone('TREKK · Ways to camp it', intro, body)


def research_card():
    return ccard(f'<div style="display: flex; gap: 12px; align-items: flex-start">{tile("info", OCHRE_BG, OCHRE_INK, 40)}'
                 f'<div><div style="font: 700 15px {BODY}">Do your own research</div><div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin-top: 3px">'
                 f'TREKK helps you plan and book, but it can’t see everything. Check closures, water and weather with the National Park Service before you go, '
                 f'and make sure the trip fits your experience.</div></div></div>', 14, f'background: {OCHRE_BG}; border: 1px solid #EDD3B6')


def detail_page(net, q, trip, back_href, asof, share_url, ctx=None):
    """p24/p25: map, name, dates, availability, one 'at a glance' graphic, then folded sections."""
    ctx = ctx or {}
    plan, group = trip.plan, q.group_size
    det = E.detail(net, trip, group)
    opened = set(ctx.get('open') or ())
    here = lambda sec: trip_href(q, plan.key, trip.start, '/trip') + f'&open={sec}#{sec}'
    wl = K.wildlife()
    a_ = K.access_for(plan.start)
    cboxes = conditions_boxes(net, plan, ctx)
    open_day = ctx.get('day', 0)
    day_href = lambda i: trip_href(q, plan.key, trip.start, '/trip') + f'&open={",".join(sorted(opened | {"days"}))}&dy={i}#days'
    folds = (f'<div id="days">{fold("route", SUNK, INK, "Each day", f"{len(plan.days)} days · longest {max(d.miles for d in plan.days):g} mi", here("days"), "days" in opened, day_lines(net, plan, trip, ctx, open_day if "days" in opened else None, day_href))}</div>'
             + f'<div id="animals">{fold("info", OCHRE_BG, OCHRE_INK, "Animals &amp; food", " and ".join(a["name"].lower() for a in wl["animals"][:2]).capitalize() + " · animal-proof bag", here("animals"), "animals" in opened, animals_inner())}</div>'
             + f'<div id="access">{fold("bus", SUNK, INK, "Getting there", escape(a_["short"]) if a_ else "Parking and roads", here("access"), "access" in opened, access_card(net, plan))}</div>')
    explore = U('/plan', q, bs=plan.start, bc=','.join(plan.camps), be=plan.end, bt=trip.start.isoformat())
    hero = detail_map(plan, back_href, share_url, net)
    open_map = (f'<a href="{explore}" style="height: 36px; padding: 0 13px; border-radius: 18px; border: 1.5px solid {LINE2}; background: {SURF}; '
                f'display: inline-flex; align-items: center; gap: 6px; font: 700 13px {BODY}; color: {INK}; text-decoration: none; flex: none">{ic("map", 16, INK, 2.2)}Open map</a>')
    content = (f'{hero}<div style="padding: 16px 16px 0; display: flex; flex-direction: column; gap: 4px">'
               f'<div style="display: flex; align-items: flex-start; justify-content: space-between; gap: 10px"><h1 style="margin: 0; font: 800 27px/1.1 {HEAD}; letter-spacing: -0.02em">{det["name"]}</h1>{open_map}</div>'
               f'<div style="font: 600 14px {BODY}; color: {INK2}">{long_range(trip.start, trip.end)} · {plural(group, "person").replace("persons", "people")}</div></div>'
               f'<div style="padding: 12px 16px 0; display: flex; flex-direction: column; gap: 10px">{ccard(journey(1, PERMIT_SUB[R.permit_state(trip, ctx.get("today") or dt.date.today())]), 14)}'
               f'{permit_card(net, trip, asof, ctx.get("today") or dt.date.today())}</div>'
               + (f'<div style="padding: 12px 16px 0; display: flex; flex-direction: column; gap: 10px">{cboxes}</div>' if cboxes else '')
               + f'<div style="padding: 12px 16px 0">{glance_card(net, plan, trip, ctx, det)}</div>'
               f'<div style="padding: 14px 16px 28px; display: flex; flex-direction: column; gap: 10px"><div style="font: 800 18px {HEAD}; padding: 4px 2px 0">More about this trip</div>{folds}{research_card()}</div>')
    foot = permit_next(q, trip, ctx.get('today') or dt.date.today(), trip_href(q, plan.key, trip.start, '/trip.pdf'))
    return phone(f'TREKK · {det["name"]}', '', content, foot)


# =====================================================================================================
# v5: one progression for the MVP test: Plan → Permit (book now / release reminders / cancellation watch) → Go
# =====================================================================================================
from .. import release as R

TONES = {'open': (SAGE_BG, SAGE_INK), 'low': (OCHRE_BG, OCHRE_INK), 'later': (SKY_BG, SKY_INK),
         'full': ('#F1E4DA', '#8A4F1C'), 'off': (SUNK, INK2)}


def journey(step, sub=None):
    """Plan → Permit → Go. step = the current one (0, 1, 2); sub names what the current step is about."""
    out = ''
    for i, t in enumerate(('Plan', 'Permit', 'Go')):
        done, cur = i < step, i == step
        mark = ic('check', 15, '#FFFFFF', 3) if done else f'{i + 1}'
        lab = sub if (cur and sub) else t
        out += (f'<div style="flex: 1 1 0; display: flex; flex-direction: column; align-items: center; gap: 5px; position: relative; z-index: 1">'
                f'<span style="width: 30px; height: 30px; border-radius: 15px; background: {FOREST if (done or cur) else LINE2}; color: {"#FFFFFF" if (done or cur) else INK2}; font: 800 13px {HEAD}; display: inline-flex; align-items: center; justify-content: center; {"box-shadow: 0 0 0 4px " + SAGE_BG if cur else ""}">{mark}</span>'
                f'<span style="font: 700 12px {BODY}; color: {INK if (done or cur) else INK3}; text-align: center; white-space: nowrap">{lab}</span></div>')
    return f'<div style="position: relative; display: flex"><span style="position: absolute; left: 16%; right: 16%; top: 14px; height: 2px; background: {LINE2}"></span>{out}</div>'


PERMIT_SUB = {'book': 'Book it', 'later': 'Wait for release', 'watch': 'Watch it', 'unknown': 'Check it',
              'walkup': 'Walk-up', 'closed': 'Change it'}


def night_chip(label, tone):
    bg, fg = TONES.get(tone, TONES['off'])
    return (f'<span style="display: inline-flex; align-items: center; height: 24px; padding: 0 9px; border-radius: 12px; background: {bg}; color: {fg}; '
            f'font: 700 11.5px {BODY}; white-space: nowrap; flex: none">{escape(label)}</span>')


def permit_request(net, trip, today):
    """What to ask for on Recreation.gov, night by night, with each night's state right now."""
    rows = ''
    for i, x in enumerate(trip.nights):
        d = trip.start + dt.timedelta(days=i)
        label, tone = R.night_label(x, trip, today)
        rows += (f'<div style="display: flex; align-items: center; gap: 10px; padding: 9px 0; border-top: 1px solid {LINE}">'
                 f'<span style="width: 76px; flex: none; font: 700 12px {BODY}; color: {INK2}; white-space: nowrap">Night {i + 1}<br><span style="font-weight: 500">{d:%a %b} {d.day}</span></span>'
                 f'<span style="flex: 1 1 auto; min-width: 0; font: 700 14px/1.3 {BODY}">{escape(name_of(net, x.place))} <span style="font-weight: 500; color: {INK3}">{x.place}</span></span>'
                 f'{night_chip(label, tone)}</div>')
    return rows


def release_steps(trip, today):
    out = ''
    for s in R.timeline(trip, today):
        dot_bg = FOREST if s['done'] else (SKY_INK if s['now'] else LINE2)
        mark = ic('check', 12, '#FFFFFF', 3) if s['done'] else ''
        out += (f'<div style="display: flex; gap: 12px; align-items: flex-start; padding: 7px 0">'
                f'<span style="width: 20px; height: 20px; border-radius: 10px; background: {dot_bg}; flex: none; display: inline-flex; align-items: center; justify-content: center; margin-top: 1px">{mark}</span>'
                f'<span><span style="display: block; font: 700 14px {BODY}; color: {INK if not s["done"] else INK3}">{s["title"]}{" · next" if s["now"] else ""}</span>'
                f'<span style="display: block; font: 500 12.5px/1.4 {BODY}; color: {INK2}">{escape(s["sub"])}</span></span></div>')
    return out


def permit_card(net, trip, asof, today):
    """Trip page: where this trip stands for a permit, and what you'd ask for."""
    state = R.permit_state(trip, today)
    sc = R.schedule(trip.start)
    n = len(trip.nights)
    bad = [i + 1 for i, x in enumerate(trip.nights) if x.status != E.OPEN]
    full = [i + 1 for i, x in enumerate(trip.nights) if x.status == E.WATCH_FULL]
    if state == 'book':
        t, sub, tone, icon_ = ('Ready to book · ' + ('1 night open' if n == 1 else f'all {n} nights open'),
                               f'Checked {asof} · fewest spots: {trip.fewest_spots}', 'open', 'check')
    elif state == 'later':
        t, sub, tone, icon_ = ('Not released yet', f'Opens to everyone {R.md(sc.public)}. Plan it now; we can remind you.', 'later', 'clock')
    elif state == 'watch':
        nm = f'Night {full[0]} is full' if len(full) == 1 else f'Nights {_and([str(k) for k in full])} are full'
        t, sub, tone, icon_ = (nm, f'Checked {asof} · people cancel often; we can watch it for you', 'full', 'bell')
    elif state == 'unknown':
        t, sub, tone, icon_ = (f'Released {R.md(sc.public)} · not checked yet', 'TREKK hasn’t seen these nights yet. Check Recreation.gov or watch it.', 'later', 'info')
    elif state == 'walkup':
        t, sub, tone, icon_ = ('Walk-up only', 'Online booking closes 5 days before the start date. Book in person at the Backcountry Information Center.', 'off', 'info')
    else:
        t, sub, tone, icon_ = ('A night can’t be booked', f'Checked {asof} · ' + ', '.join(f'night {k}: {trip.nights[k - 1].status}' for k in bad), 'off', 'info')
    bg, fg = TONES[tone]
    head = (f'<div style="display: flex; gap: 12px; align-items: center">'
            f'<span style="width: 38px; height: 38px; border-radius: 19px; background: {fg}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic(icon_, 20, "#FFFFFF", 2.6)}</span>'
            f'<div style="flex: 1 1 auto"><div style="font: 800 16px {BODY}">{t}</div><div style="font: 500 12.5px/1.4 {BODY}; color: {fg}">{sub}</div></div></div>')
    body = (f'<div style="margin-top: 12px; font: 700 11px {BODY}; letter-spacing: .06em; text-transform: uppercase; color: {INK3}">Your permit request</div>'
            f'{permit_request(net, trip, today)}')
    if state == 'later':
        body += (f'<div style="margin-top: 10px; font: 700 11px {BODY}; letter-spacing: .06em; text-transform: uppercase; color: {INK3}">How to get it</div>{release_steps(trip, today)}')
    return (f'<div id="permit" style="padding: 14px 16px; border-radius: 20px; background: {SURF}; border: 1px solid {LINE}; {SH}">'
            f'<div style="margin: -14px -16px 0; padding: 14px 16px; border-radius: 20px 20px 0 0; background: {bg}">{head}</div>{body}</div>')


def permit_next(q, trip, today, pdf_href):
    """The one next step for this trip (footer)."""
    state = R.permit_state(trip, today)
    plan = trip.plan
    pdf = f'<a href="{pdf_href}" aria-label="Download your permit plan (PDF)" style="width: 52px; height: 52px; border-radius: 26px; border: 1.5px solid {LINE2}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("copy", 20, INK)}</a>'
    alert = lambda kind: trip_href(q, plan.key, trip.start, '/alert') + f'&kind={kind}'
    if state == 'book':
        return bar(btn_primary('Book this trip', trip_href(q, plan.key, trip.start, '/book'), 'tent') + pdf)
    if state == 'later':
        return bar(btn_primary('Get release reminders', alert('later'), 'bell') + pdf)
    if state in ('watch', 'unknown'):
        return bar(btn_primary('Set a notification' if state == 'watch' else 'Watch this trip', alert('cancel'), 'bell') + pdf)
    return bar(btn_primary('Find other dates', U('/route', q, r=folder_id(plan)), 'cal'))


def alert_page(net, q, trip, kind, asof, today, pdf_href, back_href, values=None, errors=None):
    """Review exactly what TREKK will watch before turning an alert on."""
    plan, n = trip.plan, len(trip.plan.camps)
    v = values or {}
    det = E.detail(net, trip, q.group_size)
    sc = R.schedule(trip.start)
    bad = [i + 1 for i, x in enumerate(trip.nights) if x.status != E.OPEN]
    tb = topbar(back_href, title_center('Review your alert', f'{det["name"]} · {short_range(trip.start, trip.end)}'))
    what = ccard(f'<div style="font: 800 17px {HEAD}">What we’ll watch</div>'
                 f'<div style="font: 500 13px {BODY}; color: {INK2}; margin-top: 2px">{long_range(trip.start, trip.end)} · {plural(q.group_size, "person").replace("persons", "people")} · checked {asof}</div>'
                 f'<div style="margin-top: 6px">{permit_request(net, trip, today)}</div>', 16)
    if kind == 'later':
        how = ccard(f'<div style="font: 800 17px {HEAD}">Before it opens</div>{release_steps(trip, today)}'
                    f'<div style="margin-top: 6px; padding: 10px 12px; border-radius: 12px; background: {SKY_BG}; font: 500 13px/1.45 {BODY}; color: {SKY_INK}">'
                    + (f'We’ll remind you the day before the lottery opens (about {R.md(sc.lottery_opens - dt.timedelta(days=1))}) and ' if today < sc.lottery_opens else 'We’ll remind you ')
                    + f'the day before it opens to everyone ({R.md(sc.public - dt.timedelta(days=1))}). Then we watch your nights and tell you when the whole trip can be booked.</div>', 16)
        mode = ''
    else:
        mode_v = v.get('mode', 'all')
        names = _and([f'{name_of(net, trip.nights[k - 1].place)} ({(trip.start + dt.timedelta(days=k - 1)):%a})' for k in bad]) if bad else 'your nights'
        how = ''
        mode = ('<div role="radiogroup" style="display: flex; flex-direction: column; gap: 8px"><div style="font: 800 17px ' + HEAD + '; padding: 6px 2px 2px">Alert me when</div>'
                + choice('mode', 'all', 'The whole trip can be booked', f'Every night open for {plural(q.group_size, "person").replace("persons", "people")} at the same time. Best for booking.', mode_v != 'any')
                + choice('mode', 'any', 'Any of these nights opens', f'{escape(names)}. You’d still need every night open to get the permit.', mode_v == 'any')
                + '</div>')
    flex_on = v.get('flex', '1') == '1'
    flex = (f'<label class="t-choice" style="align-items: flex-start"><input class="t-sr" type="checkbox" name="flex" value="1"{" checked" if flex_on else ""}>'
            f'<span class="t-box"></span><span style="display: flex; flex-direction: column; gap: 3px"><span style="font: 700 15.5px {BODY}; color: {INK}">Also check a day earlier or later</span>'
            f'<span style="font: 500 13px/1.45 {BODY}; color: {INK2}">{short_range(trip.start - dt.timedelta(days=1), trip.end - dt.timedelta(days=1))} or {short_range(trip.start + dt.timedelta(days=1), trip.end + dt.timedelta(days=1))}, same camps.</span></span></label>')
    fine = note('info', 'An alert isn’t a reservation. Everyone watching gets an alert too, so book fast. '
                        'Cancelled space comes back at a random time within 24 hours (NPS).')
    hidden = ''.join(f'<input type="hidden" name="{a}" value="{escape(str(b))}">' for a, b in
                     (('p', plan.key), ('t', trip.start.isoformat()), ('g', q.group_size), ('qs', q.qs()), ('kind', kind)))
    form = (f'<form id="watchform" method="post" action="/watch" novalidate style="display: flex; flex-direction: column; gap: 12px; margin: 0">'
            f'{hidden}{mode}<div style="font: 800 17px {HEAD}; padding: 6px 2px 0">Also include</div>{flex}'
            f'<div style="font: 800 17px {HEAD}; padding: 6px 2px 0">Alert me by</div>{alert_block(v, errors)}</form>')
    content = (f'{tb}<div style="padding: 8px 16px 24px; display: flex; flex-direction: column; gap: 12px">'
               f'{ccard(journey(1, PERMIT_SUB["later" if kind == "later" else "watch"]), 14)}{what}{how}{form}{fine}{download_block(pdf_href)}</div>')
    foot = bar(btn_submit('Turn on alert', 'watchform'))
    return phone('TREKK · Review your alert', '', content, foot)


def admin_funnel_page(f, since=''):
    """The MVP test at a glance: how many sessions reached each step, overall and by permit state."""
    steps = [('plan_started', 'Opened the trip builder'), ('permit_viewed', 'Saw a permit plan (trip page)'),
             ('book_started', 'Started booking'), ('recgov_opened', 'Opened Recreation.gov'), ('booked', 'Tapped “I booked it”'),
             ('alert_review', 'Reviewed an alert'), ('alert_set', 'Turned on an alert')]
    st = f['steps']
    top = max([st.get(k, 0) for k, _ in steps] + [1])

    def row(label, n):
        w = int(100 * n / top)
        return (f'<div style="padding: 8px 0; border-top: 1px solid {LINE}"><div style="display: flex; justify-content: space-between; font: 600 14px {BODY}">'
                f'<span>{label}</span><b>{n:,}</b></div><div style="height: 6px; border-radius: 3px; background: {SUNK}; margin-top: 5px">'
                f'<div style="width: {w}%; height: 6px; border-radius: 3px; background: {FOREST}"></div></div></div>')
    overall = ccard(f'<div style="font: 800 17px {HEAD}">All sessions · {f["sessions"]:,}</div>' + ''.join(row(t, st.get(k, 0)) for k, t in steps), 16)
    tests = [('book', 'Test 1 · Plan before getting a permit', [('permit_viewed', 'Saw a bookable plan'), ('book_started', 'Started booking'),
                                                               ('recgov_opened', 'Opened Recreation.gov'), ('booked', 'Booked')]),
             ('later', 'Test 2 · Plan around camps not open yet', [('permit_viewed', 'Saw a not-released plan'), ('alert_review', 'Reviewed reminders'),
                                                                  ('alert_set', 'Turned on reminders')]),
             ('watch', 'Test 3 · Trips that need a cancellation', [('permit_viewed', 'Saw a plan with full nights'), ('alert_review', 'Reviewed the watch'),
                                                                  ('alert_set', 'Turned on the watch'), ('booked', 'Booked after a cancellation')])]
    cards = ''
    for state, title, rows in tests:
        b = f['by_state'].get(state, {})
        cards += ccard(f'<div style="font: 800 16px {HEAD}">{title}</div>' + ''.join(row(t, b.get(k, 0)) for k, t in rows), 16)
    act = f['watches']
    foot = ccard(f'<div style="font: 700 15px {BODY}">Active alerts</div><div style="font: 500 13.5px/1.5 {BODY}; color: {INK2}; margin-top: 4px">'
                 f'Release reminders: {act.get("later", 0):,} · Cancellation watches: {act.get("cancel", 0):,}</div>'
                 f'<div style="font: 500 12px/1.45 {BODY}; color: {INK3}; margin-top: 8px">Counts are distinct browser sessions (a random id in a session cookie). '
                 f'No names, phone numbers, emails or IP addresses are stored with these counts. Add &amp;since=2026-12-01 to count from a date.</div>', 14)
    body = (f'<div style="padding: 16px; display: flex; flex-direction: column; gap: 12px"><h1 style="margin: 0; font: 800 24px {HEAD}">MVP test funnel</h1>'
            f'<div style="font: 500 13px {BODY}; color: {INK2}">{"Since " + escape(since) if since else "All time"}</div>{overall}{cards}{foot}</div>')
    return phone('TREKK · Test funnel', '', body)


_watching_v2 = watching_page


def watching_page(net, w, trip, alerts, asof, interval, pdf_href, links, values=None, errors=None, flash=None, ctx=None):
    """v5: the tracker (Plan ✓ → Permit) and, for trips not released yet, the release steps."""
    html = _watching_v2(net, w, trip, alerts, asof, interval, pdf_href, links, values, errors, flash, ctx)
    today = (ctx or {}).get('today') or dt.date.today()
    later = (w.get('kind') or 'cancel') == 'later'
    flex = int(w.get('flex_days') or 0)
    bits = ccard(journey(1, 'Wait for release' if later else 'Watch it'), 14)
    info = []
    if later:
        info.append(f'<div style="font: 800 16px {HEAD}">Release reminders</div>{release_steps(trip, today)}')
    what = 'when the whole trip can be booked' if w['mode'] != 'any' else 'when any of the full nights opens'
    info.append(f'<div style="font: 500 13.5px/1.45 {BODY}; color: {INK2}; margin-top: 4px">We alert you {what}'
                + (' (also a day earlier or later)' if flex else '') + '. An alert isn’t a reservation: book fast.</div>')
    bits += ccard(''.join(info), 16)
    state = R.permit_state(trip, today)
    if state != 'book':                                    # nothing to book yet: the button opens the permit plan
        html = html.replace(f'href="{links["book"]}"', f'href="{links["trip"]}"', 1).replace('>Book open nights<', '>Your permit plan<', 1)
        html = html.replace('>View trip<', '>Change dates<', 1).replace(f'href="{links["trip"]}" style="flex: 1 1 0; height: 46px; border-radius: 23px; border: 1.5px solid {LINE2}; display: inline-flex; align-items: center; justify-content: center; font: 700 14.5px {BODY}; color: {INK}; text-decoration: none">Change dates',
                                                                     f'href="/when" style="flex: 1 1 0; height: 46px; border-radius: 23px; border: 1.5px solid {LINE2}; display: inline-flex; align-items: center; justify-content: center; font: 700 14.5px {BODY}; color: {INK}; text-decoration: none">Change dates', 1)
    html = html.replace('alert you the moment the full night opens', 'alert you the moment your trip can be booked'
                        if w['mode'] != 'any' else 'alert you the moment a full night opens')
    k = html.index('<div style="padding: 8px 16px 24px; display: flex; flex-direction: column; gap: 12px">') + len('<div style="padding: 8px 16px 24px; display: flex; flex-direction: column; gap: 12px">')
    return html[:k] + bits + html[k:]


# =====================================================================================================
# v6: the trip page, condensed. Map (colours only), each day, whether the campsites are open (or a notification),
# then animals & food and parking & shuttle, folded.
# =====================================================================================================
def detail_map_plain(plan, back_href, share_url):
    """The trip on the map: each day's colour along the trail, the trailheads and the numbered nights. No words."""
    days = plan_points(plan)
    allp = [p for d in days for p in d]
    xs = [p[0] for p in allp]; ys = [p[1] for p in allp]
    m = Map(390, 290, bbox=(min(xs), min(ys), max(xs), max(ys)), pad=46)
    arrows = E.shape_detail(plan) != 'Out and back'
    for i, d in enumerate(days):
        m.route(d, DAY[i % len(DAY)], width=5, arrows=arrows, every=95)
    m.th(plan.start)
    if plan.end != plan.start:
        m.th(plan.end)
    for i, c in enumerate(plan.camps):
        m.pin(c, n=i + 1, scale=1.1)
    ov = (f'<div style="position: absolute; left: 16px; top: 12px"><a href="{back_href}" aria-label="Back" style="width: 44px; height: 44px; border-radius: 22px; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; {SH}">{ic("chev-l", 20, INK, 2.3)}</a></div>'
          f'<div style="position: absolute; right: 16px; top: 12px"><button type="button" data-share="{escape(share_url)}" data-title="{escape(E.route_name(plan))}" aria-label="Share trip" style="width: 44px; height: 44px; border-radius: 22px; border: none; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; {SH}">{ic("share", 19, INK)}</button></div>')
    return m.html(f'{E.route_name(plan)} route map', 0, ov)


DAYS_CSS = f"""<style>
.t-day{{border-top:1px solid {LINE}}}
.t-day:first-of-type{{border-top:none}}
.t-day summary{{list-style:none;display:flex;align-items:center;gap:10px;padding:11px 0;cursor:pointer}}
.t-day summary::-webkit-details-marker{{display:none}}
.t-day summary .t-chev{{transition:transform .15s;flex:none}}
.t-day[open] summary .t-chev{{transform:rotate(180deg)}}
.t-day .t-more{{display:flex;flex-direction:column;gap:6px;padding:0 0 12px 60px}}
.t-day .t-more div{{display:flex;gap:8px;align-items:flex-start;font:600 13px/1.4 {BODY}}}
</style>"""


def trip_days(net, plan, trip, ctx, today):
    """Each day: where it ends, the date and the miles. Tap a day for the climb, water, sights and the campsite's permit."""
    rows = ''
    for i, d in enumerate(plan.days):
        last = i == len(plan.days) - 1
        date = trip.start + dt.timedelta(days=i)
        x = trip.nights[i] if i < len(trip.nights) else None
        dest = f'Rest day · {name_of(net, d.b)}' if d.layover else name_of(net, d.b)
        label, tone = R.night_label(x, trip, today) if x else ('', 'open')
        dot = (f'<span title="{escape(label)}" style="width: 9px; height: 9px; border-radius: 5px; background: {TONES[tone][1]}; flex: none"></span>'
               if x and tone != 'open' else '')
        more = []
        line = lambda icon_, col, t: f'<div style="color: {col}">{icon_}<span>{t}</span></div>'
        if not d.layover:
            more.append(line(ic('route', 15, INK2), INK2, f'↑{d.gain:,} ft ↓{d.loss:,} ft' + (f' · {escape(d.trails)}' if d.trails else '')))
        if x:
            more.append(line(ic('tent', 15, TONES[tone][1]), TONES[tone][1], f'Campsite: {escape(label)}'))
        w = None if last else K.water(d.b, ctx.get('cond'), ctx.get('reports'), date)
        if w:
            more.append(line(ic('water', 15, SKY_INK), SKY_INK, f'Water: {escape(w["line"])}' + (f' · {escape(w["note"])}' if w.get('note') else '')))
        lms = ', '.join(lm['name'] for lm in K.day_landmarks(d) if lm['anchor'] != d.a)
        if lms:
            more.append(line(lm_svg_inline(15), OCHRE_INK, f'You’ll see: {escape(lms)}'))
        rows += (f'<details class="t-day"><summary>'
                 f'<span style="width: 50px; flex: none; height: 24px; border-radius: 12px; background: {DAY[i % len(DAY)]}; color: #FFFFFF; font: 700 11.5px {BODY}; display: inline-flex; align-items: center; justify-content: center">Day {i + 1}</span>'
                 f'<span style="flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column"><span style="font: 700 14.5px {BODY}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{escape(dest)}</span>'
                 f'<span style="font: 500 12px {BODY}; color: {INK2}">{date:%a %b} {date.day}</span></span>'
                 f'{dot}<span style="font: 800 14px {HEAD}; white-space: nowrap">{"Rest" if d.layover else f"{d.miles:g} mi"}</span>'
                 f'<span class="t-chev">{ic("chev-d", 16, INK3, 2.2)}</span></summary>'
                 f'<div class="t-more">{"".join(more)}</div></details>')
    head = (f'<div style="display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 2px">'
            f'<span style="font: 800 17px {HEAD}">Each day</span>'
            f'<span style="font: 600 12.5px {BODY}; color: {INK2}">{plural(len(plan.days), "day")} · {E.plan_stats(plan)["miles"]:g} mi</span></div>')
    return ccard(head + rows, 16)


def camp_status(net, trip, group, asof, today):
    """One line: are the campsites open, or should you set a notification?"""
    state = R.permit_state(trip, today)
    sc = R.schedule(trip.start)
    n = len(trip.nights)
    full = [i for i, x in enumerate(trip.nights) if x.status == E.WATCH_FULL]
    people = plural(group, 'person').replace('persons', 'people')
    if state == 'book':
        t, sub, tone, icon_ = ('Your campsite is open' if n == 1 else f'All {n} campsites are open', f'For {people} · checked {asof}', 'open', 'check')
    elif state == 'watch':
        t = (f'{name_of(net, trip.nights[full[0]].place)} is full on night {full[0] + 1}' if len(full) == 1 else f'{len(full)} campsites are full')
        t, sub, tone, icon_ = (t, 'Set a notification: we’ll text or email you when a spot opens.', 'full', 'bell')
    elif state == 'later':
        t, sub, tone, icon_ = (f'Not released yet · opens {R.md(sc.public)}', 'Set a reminder and we’ll tell you before permits open.', 'later', 'clock')
    elif state == 'unknown':
        t, sub, tone, icon_ = (f'Released {R.md(sc.public)} · not checked yet', 'Watch it and we’ll tell you what’s open.', 'later', 'info')
    elif state == 'walkup':
        t, sub, tone, icon_ = ('Walk-up permits only', 'Starts in under 5 days: get it at the Backcountry Information Center.', 'off', 'info')
    else:
        t, sub, tone, icon_ = ('A campsite can’t be booked', 'Pick another campsite on the map or other dates.', 'off', 'info')
    bg, fg = TONES[tone]
    return (f'<div id="permit" style="display: flex; gap: 12px; align-items: center; padding: 13px 15px; border-radius: 18px; background: {bg}">'
            f'<span style="width: 36px; height: 36px; border-radius: 18px; background: {fg}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic(icon_, 19, "#FFFFFF", 2.6)}</span>'
            f'<div style="flex: 1 1 auto; min-width: 0"><div style="font: 800 15px/1.3 {BODY}">{t}</div><div style="font: 500 12.5px/1.4 {BODY}; color: {fg}">{sub}</div></div></div>')


def access_compact(net, plan):
    """Parking and shuttle in a few words per trailhead, with the NPS links for the rest."""
    lk = f'display: inline-flex; align-items: center; height: 30px; padding: 0 11px; border-radius: 15px; background: {SUNK}; color: {INK}; font: 700 12px {BODY}; text-decoration: none'
    rows, links = [], []
    for code, word in ((plan.start, 'Start'), (plan.end, 'Finish')):
        if word == 'Finish' and plan.end == plan.start:
            continue
        a = K.access_for(code)
        nm = escape(short_th(net, code))
        rows.append(f'<div style="display: flex; gap: 10px; align-items: baseline; padding: 8px 0; border-top: 1px solid {LINE}">'
                    f'<span style="width: 92px; flex: none; font: 700 13px {BODY}">{word}<br><span style="font-weight: 500; color: {INK2}">{nm}</span></span>'
                    f'<span style="font: 500 13px/1.4 {BODY}; color: {INK}">{escape(a["short"]) if a else "Ask the Backcountry Information Center."}</span></div>')
        for l_ in (a or {}).get('links', []):
            if l_ not in links:
                links.append(l_)
    if plan.start != plan.end:
        rows.append(f'<div style="padding: 8px 0 0; border-top: 1px solid {LINE}; font: 500 12.5px/1.4 {BODY}; color: {INK2}">Different trailheads: leave a car at the finish or plan a ride back.</div>')
    chips = ''.join(f'<a href="{escape(u)}" target="_blank" rel="noopener" style="{lk}">{escape(l_)} ↗</a>' for l_, u in links)
    return ''.join(rows) + (f'<div style="display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px">{chips}</div>' if chips else '')


def short_th(net, code):
    return (net.trailheads.get(code) or {}).get('name', code).replace(' Trailhead', '').split(' (')[0]


def detail_page(net, q, trip, back_href, asof, share_url, ctx=None):
    """v6 trip page: the map (colours only), each day, the campsites (open, or set a notification), then folded
    animals & food and parking & shuttle. The footer has the one next step."""
    ctx = ctx or {}
    plan, group = trip.plan, q.group_size
    today = ctx.get('today') or dt.date.today()
    det = E.detail(net, trip, group)
    opened = set(ctx.get('open') or ())
    here = lambda sec: trip_href(q, plan.key, trip.start, '/trip') + f'&open={sec}#{sec}'
    wl = K.wildlife()
    a_ = K.access_for(plan.start)
    cboxes = conditions_boxes(net, plan, ctx)
    folds = (f'<div id="animals">{fold("info", OCHRE_BG, OCHRE_INK, "Animals &amp; food", " and ".join(a["name"].lower() for a in wl["animals"][:2]).capitalize() + " · animal-proof bag", here("animals"), "animals" in opened, animals_inner())}</div>'
             + f'<div id="access">{fold("bus", SUNK, INK, "Parking &amp; shuttle", escape(a_["short"]) if a_ else "Parking and roads", here("access"), "access" in opened, access_compact(net, plan))}</div>')
    explore = U('/plan', q, bs=plan.start, bc=','.join(plan.camps), be=plan.end, bt=trip.start.isoformat())
    hero = detail_map_plain(plan, back_href, share_url)
    open_map = (f'<a href="{explore}" style="height: 36px; padding: 0 13px; border-radius: 18px; border: 1.5px solid {LINE2}; background: {SURF}; '
                f'display: inline-flex; align-items: center; gap: 6px; font: 700 13px {BODY}; color: {INK}; text-decoration: none; flex: none">{ic("map", 16, INK, 2.2)}Open map</a>')
    content = (f'{DAYS_CSS}<div class="t-hero">{hero}</div><div class="t-ttl" style="padding: 16px 16px 0; display: flex; flex-direction: column; gap: 4px">'
               f'<div style="display: flex; align-items: flex-start; justify-content: space-between; gap: 10px"><h1 style="margin: 0; font: 800 27px/1.1 {HEAD}; letter-spacing: -0.02em">{det["name"]}</h1>{open_map}</div>'
               f'<div style="font: 600 14px {BODY}; color: {INK2}">{long_range(trip.start, trip.end)} · {plural(group, "person").replace("persons", "people")}</div></div>'
               f'<div class="t-first" style="padding: 14px 16px 0; display: flex; flex-direction: column; gap: 10px">{trip_days(net, plan, trip, ctx, today)}'
               f'{camp_status(net, trip, group, asof, today)}{cboxes}{glance_card(net, plan, trip, ctx, det)}</div>'
               f'<div style="padding: 14px 16px 28px; display: flex; flex-direction: column; gap: 10px">{folds}{research_card()}</div>')
    foot = permit_next(q, trip, today, trip_href(q, plan.key, trip.start, '/trip.pdf'))
    return phone(f'TREKK · {det["name"]}', '', content, foot)


# =====================================================================================================
# v6.2: on a computer, the trip pages get the same split as the search: your trip on the left (name, dates,
# the map with its colours), the page on the right. Phones are unchanged.
# =====================================================================================================
def trip_aside(net, q, trip, back_href=None, share_url=None):
    from .art import logo
    plan = trip.plan
    explore = U('/plan', q, bs=plan.start, bc=','.join(plan.camps), be=plan.end, bt=trip.start.isoformat())
    days = plan_points(plan)
    allp = [p for d in days for p in d]
    xs = [p[0] for p in allp]; ys = [p[1] for p in allp]
    m = Map(720, 820, bbox=(min(xs), min(ys), max(xs), max(ys)), pad=150)
    arrows = E.shape_detail(plan) != 'Out and back'
    for i, d in enumerate(days):
        m.route(d, DAY[i % len(DAY)], width=5, arrows=arrows, every=95)
    m.th(plan.start)
    if plan.end != plan.start:
        m.th(plan.end)
    for i, c in enumerate(plan.camps):
        m.pin(c, n=i + 1, scale=1.1)
    btn = (f'height: 40px; padding: 0 14px; border-radius: 20px; border: 1.5px solid {LINE2}; background: {SURF}; display: inline-flex; align-items: center; gap: 7px; '
           f'font: 700 13.5px {BODY}; color: {INK}; text-decoration: none; cursor: pointer')
    top = (f'<div style="display: flex; align-items: center; justify-content: space-between; gap: 10px">'
           + (f'<a href="{back_href}" style="{btn}">{ic("chev-l", 16, INK, 2.4)}Back</a>' if back_href else f'<a href="/" aria-label="TREKK home" style="text-decoration: none">{logo()}</a>')
           + (f'<button type="button" data-share="{escape(share_url)}" data-title="{escape(E.route_name(plan))}" aria-label="Share trip" style="{btn}">{ic("share", 16, INK)}Share</button>' if share_url else '')
           + '</div>')
    people = plural(q.group_size, 'person').replace('persons', 'people')
    return (f'<div style="position: relative; height: 100%; display: flex; flex-direction: column">'
            f'<div style="padding: 36px 44px 20px; display: flex; flex-direction: column; gap: 16px">{top}'
            f'<div><h1 style="margin: 0; font: 800 38px/1.08 {HEAD}; letter-spacing: -0.02em; color: {INK}">{escape(E.route_name(plan))}</h1>'
            f'<div style="margin-top: 6px; font: 600 15px {BODY}; color: {INK2}">{long_range(trip.start, trip.end)} · {people}</div></div>'
            f'<a href="{explore}" style="{btn}; align-self: flex-start">{ic("map", 16, INK, 2.2)}Open map</a></div>'
            f'<div style="flex: 1 1 auto; position: relative; overflow: hidden; display: flex; justify-content: center; align-items: center; background: #F2EFE6">{m.html(f"{E.route_name(plan)} route map", 0)}</div></div>')
