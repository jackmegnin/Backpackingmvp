"""Search flow (before results): Start, Where, When (months / date range / exact days), Time on trail
(exact / flexible), Who. Same markup as the wireframe generator (final.py); the wireframe's hard-coded
example values are replaced by the user's search, which lives in the URL so every tap is a link."""
import calendar as cal
import datetime as dt
import json
from html import escape
from urllib.parse import quote

from .art import CARD_SH as SH, backdrop, logo
from .kit import *
from .shell import document
from ..search import ANY_LENGTH, MAX_NIGHTS, Query

SH_ = SH

NIGHT = SKY_INK
GAP = 10
IN = 12
ANY_TIME = 'Any time in the next 6 months'


def U(path, q: Query, **extra):
    """A link: path + the search + extra one-off params."""
    qs = q.qs()
    ext = '&'.join(f'{k}={quote(str(v), safe=",-:")}' for k, v in extra.items() if v not in (None, ''))
    if ext:
        qs = (qs + '&' + ext) if qs else ('?' + ext)
    return escape(path + qs)


# ================= primitives (from final.py) =================
def ic(name, size=20, color=INK, sw=2):
    return icon(name, size, color, sw)


def header(height=112, h1_extra='', title=True):
    if not title:
        return (f'<div style="position: relative; height: 56px">'
                f'<div style="position: absolute; left: 20px; top: 14px"><a href="/" aria-label="TREKK home" style="text-decoration: none">{logo()}</a></div></div>')
    return (f'<div class="t-hdr" style="position: relative; height: {height}px{"; width: 390px" if height != 112 else ""}">'
            f'<div style="position: absolute; left: 20px; top: 14px"><a href="/" aria-label="TREKK home" style="text-decoration: none">{logo()}</a></div>'
            f'<div style="position: absolute; left: 20px; right: 20px; top: 48px"><h1 style="margin: 0; font: 800 28px/1.08 {HEAD}; letter-spacing: -0.02em; color: {INK}{h1_extra}">Find a backpacking trip you can book</h1></div></div>')


def row(label, value, href):
    return (f'<a href="{href}" class="t-row" style="display: flex; align-items: center; gap: 10px; height: 56px; padding: 0 16px 0 20px; border-radius: 20px; background: {SURF}; text-decoration: none; {SH}">'
            f'<span style="flex: 1 1 auto; font: 500 15px {BODY}; color: {INK3}">{label}</span>'
            f'<span style="font: 700 15px {BODY}; color: {INK}; white-space: nowrap">{value}</span>{ic("chev-r", 16, INK3, 2.2)}</a>')


ASK = {'Where?': 'Where do you want to backpack?', 'When?': 'When can you go?', 'How long?': 'How many nights?',
       'Who’s going?': 'Who’s going?'}


def card(title, inner, side=''):
    t = (f'<h2 class="t-ph" style="margin: 0; font: 800 26px/1.1 {HEAD}; letter-spacing: -0.02em; color: {INK}; white-space: nowrap">{title}</h2>'
         f'<h2 class="t-dq" style="margin: 0; font: 800 40px/1.1 {HEAD}; letter-spacing: -0.02em; color: {INK}">{ASK.get(title, title)}</h2>')
    head = f'<div style="display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 40px">{t}{side}</div>' if side else f'<div>{t}</div>'
    return f'<div class="t-qcard" style="background: {SURF}; border-radius: 28px; padding: 20px; display: flex; flex-direction: column; gap: {IN}px; {SH}">{head}{inner}</div>'


def switch(opts, active, compact=False):
    segs = ''.join(
        f'<a href="{h}" aria-current="{"true" if i == active else "false"}" style="height: 34px; padding: 0 {9 if compact else 13}px; border-radius: 17px; display: inline-flex; align-items: center; white-space: nowrap; text-decoration: none; '
        f'font: {"700" if i == active else "600"} {13.5 if compact else 14}px {BODY}; color: {INK if i == active else INK3}; background: {SURF if i == active else "transparent"}; box-shadow: {"0 1px 3px rgba(29,36,27,0.16)" if i == active else "none"}">{t}</a>'
        for i, (t, h) in enumerate(opts))
    return f'<div style="display: flex; padding: 3px; border-radius: 20px; background: {SUNK}; flex: none">{segs}</div>'


def pill_button(text, href=None, lead='cal', chevron=True, attrs=''):
    inner = f'{ic(lead, 20, FOREST)}<span style="flex: 1 1 auto; font: 700 16px {BODY}; color: {INK}; text-align: {"left" if chevron else "center"}">{text}</span>' + (ic('chev-r', 18, INK3, 2.2) if chevron else '')
    css = f'display: flex; align-items: center; justify-content: center; gap: 10px; height: 52px; padding: 0 18px; border-radius: 26px; border: 1.5px solid {LINE2}; background: {SURF}; text-decoration: none; cursor: pointer; box-sizing: border-box; width: 100%'
    return f'<a href="{href}" style="{css}"{attrs}>{inner}</a>' if href else f'<button type="button" style="{css}; font-family: {BODY}"{attrs}>{inner}</button>'


def primary(text='Search', href='/results', grow=False):
    return (f'<a href="{href}" style="height: 52px; padding: 0 26px; border-radius: 26px; background: {FOREST}; color: #FFFFFF; font: 700 16px {BODY}; display: inline-flex; align-items: center; justify-content: center; gap: 10px; '
            f'text-decoration: none; box-sizing: border-box; {"flex: 1 1 auto" if grow else "flex: none"}">{ic("search", 20, "#FFFFFF", 2.4)}<span>{text}</span></a>')


def next_button(href):
    return (f'<a href="{href}" style="height: 52px; padding: 0 26px; border-radius: 26px; background: {FOREST}; color: #FFFFFF; font: 700 16px {BODY}; display: inline-flex; align-items: center; justify-content: center; gap: 8px; '
            f'text-decoration: none; box-sizing: border-box; flex: none"><span>Next</span>{ic("chev-r", 20, "#FFFFFF", 2.4)}</a>')


def footer(q, back=None, next_href=None, search=False):
    """v4: Back (plain text) on the left, Next / Search pill on the right. The first screen has no Back."""
    back_a = (f'<a href="{back}" style="font: 600 16px {BODY}; color: #9A948A; text-decoration: none; padding: 12px 4px">Back</a>'
              if back else '<span></span>')
    if search:
        go = (f'<a href="{next_href}" style="height: 50px; padding: 0 24px; border-radius: 25px; background: {FOREST}; color: #FFFFFF; font: 700 16px {BODY}; '
              f'display: inline-flex; align-items: center; gap: 8px; text-decoration: none; box-sizing: border-box">{ic("search", 18, "#FFFFFF", 2.6)}<span>Search</span></a>')
    else:
        go = (f'<a href="{next_href}" style="height: 50px; padding: 0 18px 0 22px; border-radius: 25px; background: {FOREST}; color: #FFFFFF; font: 700 16px {BODY}; '
              f'display: inline-flex; align-items: center; gap: 8px; text-decoration: none; box-sizing: border-box"><span>Next</span>{ic("chev-r", 18, "#FFFFFF", 2.6)}</a>')
    return (f'<div class="t-foot" style="position: absolute; left: 0; right: 0; bottom: 0; padding: 12px 20px 18px; display: flex; align-items: center; justify-content: space-between">'
            f'{back_a}{go}</div>')


Q_CSS = """<style>
.t-q-main{min-height:calc(100vh - 112px - 104px);min-height:calc(100dvh - 112px - 104px - env(safe-area-inset-bottom));justify-content:center;padding-bottom:14px!important;box-sizing:border-box}
.t-qf{background:#FFFDF8;border-top:1px solid #E6E0D5}
.t-qback{display:inline-flex;align-items:center;gap:4px;height:48px;padding:0 10px 0 0;font:700 16px Inter,system-ui,sans-serif;color:#1D241B;text-decoration:none}
.t-qback:hover{color:#2F5E1D}
</style>"""


def qfooter(back=None, next_href=None, search_href=None):
    """Back (from the second question on) on the left; Next on the right, or Search on the last question (opens the map)."""
    left = (f'<a href="{back}" class="t-qback">{ic("chev-l", 18, INK, 2.4)}<span>Back</span></a>' if back else '<span></span>')
    if search_href:
        go = (f'<a href="{search_href}" data-go="plan" style="height: 52px; padding: 0 26px; border-radius: 26px; background: {FOREST}; color: #FFFFFF; font: 700 16px {BODY}; '
              f'display: inline-flex; align-items: center; justify-content: center; gap: 10px; text-decoration: none; box-sizing: border-box; flex: none">'
              f'{ic("search", 20, "#FFFFFF", 2.4)}<span>Search</span></a>')
    else:
        go = (f'<a href="{next_href}" data-go="next" style="height: 52px; padding: 0 22px 0 26px; border-radius: 26px; background: {FOREST}; color: #FFFFFF; font: 700 16px {BODY}; '
              f'display: inline-flex; align-items: center; justify-content: center; gap: 8px; text-decoration: none; box-sizing: border-box; flex: none">'
              f'<span>Next</span>{ic("chev-r", 20, "#FFFFFF", 2.4)}</a>')
    return (f'<div class="t-foot t-qf" style="position: absolute; left: 0; right: 0; bottom: 0; padding: 12px 20px 18px; display: flex; align-items: center; '
            f'justify-content: space-between; gap: 12px">{left}{go}</div>')


def screen(title, stack, foot, header_html=None, questions=False, q=None, step=0):
    body = f'''{backdrop()}
<div style="position: relative">
{header_html or header(title=False)}
<div class="{"t-q-main" if questions else ""}" style="padding: 2px 16px 0; display: flex; flex-direction: column; gap: {GAP}px">
{stack}
</div>
</div>'''
    if questions:
        from .shell import with_aside
        html = document(title, body, foot, head=Q_CSS, app_class='t-q')
        return with_aside(html, trail_panel(q, step)) if q is not None else html
    return document(title, body, foot)


CANYON_SVG = ('<svg viewBox="0 0 600 380" preserveAspectRatio="xMidYMax slice" aria-hidden="true" style="position: absolute; left: 0; bottom: 0; width: 100%; height: 28%; display: block">'
  '<path d="M0 120H70l22-16h80l16-14h74l22 20h80l18-14h88l22 18h108v260H0Z" fill="#E6D4BA"/>'
  '<path d="M0 175h58l20-16h72l20 22h58l18-14h80l14 20h76l20-16h78l20 22h66v207H0Z" fill="#D6B48E"/>'
  '<path d="M0 232h40l16-15h64l20 26h60l14-15h86l20 26h60l14-18h74l20 24h112v135H0Z" fill="#BF8B60"/>'
  '<path d="M0 300h92l20-16h78l40 30h96l32-26h92l30 20h120v72H0Z" fill="#96613F"/>'
  '<path d="M0 352c110-14 190 12 300-2s200-12 300 4" stroke="#8DB8D8" stroke-width="6" fill="none"/>'
  '<path d="M0 362c120-6 200 14 300 4s210-8 300 6v8H0Z" fill="#6F4630"/>'
  '<path d="M150 159c30 40 70 58 120 70s90 44 120 70" stroke="#FFFDF8" stroke-width="2.5" stroke-dasharray="3 7" fill="none" opacity=".85"/></svg>')


def trail_panel(q, step):
    """Computer screens: the title, then your answers as stops on a trail (Where, When, How long, Who, the map)."""
    stops = [('Where', where_value(q), U('/where', q)), ('When', when_value(q), when_href(q)),
             ('How long', length_value(q), length_href(q)), ('Who', who_value(q), who_href(q))]
    rows = ''
    for i, (lab, val, href) in enumerate(stops):
        done, now = i < step, i == step
        if done:
            dot = f'<span style="width: 28px; height: 28px; border-radius: 14px; background: {FOREST}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("check", 15, "#FFFFFF", 3)}</span>'
        elif now:
            dot = (f'<span style="width: 28px; height: 28px; border-radius: 14px; background: {SURF}; border: 3px solid {FOREST}; box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; flex: none; box-shadow: 0 0 0 5px rgba(47,94,29,.14)">'
                   f'<span style="width: 10px; height: 10px; border-radius: 5px; background: {FOREST}"></span></span>')
        else:
            dot = '<span style="width: 28px; height: 28px; border-radius: 14px; border: 2px dashed #B9B0A0; box-sizing: border-box; flex: none; background: #EDE7DB"></span>'
        title = f'<span style="font: {800 if now else 700} 17px {BODY}; color: {INK if (done or now) else "#7A746A"}">{lab}</span>'
        sub = f'<span style="font: 500 14px {BODY}; color: {INK2}">{escape(val)}</span>' if done else ''
        inner = f'{dot}<span style="display: flex; flex-direction: column; gap: 1px">{title}{sub}</span>'
        css = 'position: relative; display: flex; align-items: center; gap: 16px; min-height: 46px; text-decoration: none'
        rows += f'<a href="{href}" style="{css}">{inner}</a>' if done else f'<div style="{css}"{" aria-current=\"step\"" if now else ""}>{inner}</div>'
    rows += (f'<div style="display: flex; align-items: center; gap: 16px; min-height: 46px">'
             f'<span style="width: 28px; height: 28px; border-radius: 8px; background: {INK}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("map", 15, "#FFFFFF", 2.2)}</span>'
             f'<span style="font: 700 17px {BODY}; color: #7A746A">Plan it on the map</span></div>')
    return (f'<div style="position: relative; height: 100%; padding: 44px 52px; box-sizing: border-box">'
            f'<a href="/" aria-label="TREKK home" style="text-decoration: none; display: inline-block">{logo()}</a>'
            f'<h1 style="margin: 40px 0 0; font: 800 40px/1.06 {HEAD}; letter-spacing: -0.02em; color: {INK}; max-width: 440px">Find a backpacking trip you can book</h1>'
            f'<nav aria-label="Your answers" style="position: relative; display: flex; flex-direction: column; gap: 4px; margin-top: 32px">'
            f'<span aria-hidden="true" style="position: absolute; left: 13px; top: 24px; bottom: 24px; border-left: 2px dashed #C9BFAE"></span>{rows}</nav>'
            f'{CANYON_SVG}</div>')


def label(t, right=''):
    return f'<div style="display: flex; align-items: baseline; justify-content: space-between; gap: 8px"><span style="font: 700 16px {BODY}; color: {INK}">{t}</span>{right}</div>'


def caption(t, color=INK2):
    return f'<div style="font: 500 12.5px/1.45 {BODY}; color: {color}">{t}</div>'


def stepper(lab, n, sub=None, minus=None, plus=None):
    """minus / plus = hrefs (None = at the limit, drawn disabled)."""
    def b(name, a, href):
        css = f'width: 44px; height: 44px; border-radius: 22px; border: none; background: {SUNK}; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; text-decoration: none'
        if href is None:
            return f'<span role="button" aria-disabled="true" aria-label="{a}" style="{css}; opacity: 0.4; cursor: default">{ic(name, 18, INK, 2.4)}</span>'
        return f'<a href="{href}" role="button" aria-label="{a}" style="{css}">{ic(name, 18, INK, 2.4)}</a>'
    s = f'<span style="font: 500 13px {BODY}; color: {INK2}">{sub}</span>' if sub else ''
    return (f'<div style="display: flex; align-items: center; justify-content: space-between; gap: 10px">'
            f'<div style="display: flex; flex-direction: column; gap: 2px"><span style="font: 700 16px {BODY}; color: {INK}">{lab}</span>{s}</div>'
            f'<div style="display: flex; align-items: center; gap: 12px">{b("minus", "Fewer " + lab.lower(), minus)}<span aria-live="polite" style="font: 800 20px {HEAD}; min-width: 22px; text-align: center">{n}</span>{b("plus", "More " + lab.lower(), plus)}</div></div>')


def tile(name, bg, fg, size=48):
    return f'<span style="width: {size}px; height: {size}px; border-radius: 14px; background: {bg}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic(name, 22, fg)}</span>'


def list_row(name, bg, fg, title, sub, href=None, right='', attrs=''):
    inner = (f'{tile(name, bg, fg)}<span style="flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 2px"><span style="font: 700 16px {BODY}; color: {INK}">{title}</span>'
             f'<span style="font: 500 13.5px {BODY}; color: {INK2}">{sub}</span></span>{right}')
    css = 'display: flex; align-items: center; gap: 14px; padding: 8px 0; text-decoration: none; background: transparent; border: none; width: 100%; text-align: left; cursor: pointer'
    return f'<a href="{href}" style="{css}"{attrs}>{inner}</a>' if href else f'<button type="button" style="{css}; font-family: {BODY}"{attrs}>{inner}</button>'


CHECK = f'<span style="width: 22px; height: 22px; border-radius: 11px; background: {FOREST}; display: inline-flex; align-items: center; justify-content: center; flex: none">{icon("check", 13, "#FFFFFF", 3)}</span>'
CHEV = ic('chev-r', 18, INK3, 2.2)


def note(name, text):
    return f'<div style="display: flex; gap: 10px; align-items: center; padding: 12px 14px; border-radius: 16px; background: {BG}; font: 500 13px/1.4 {BODY}; color: {INK2}">{ic(name, 18, FOREST)}<span>{text}</span></div>'


def selection(lab, value, action=''):
    return (f'<div style="display: flex; align-items: center; gap: 12px; min-height: 58px; padding: 8px 14px; border-radius: 16px; background: {SAGE_BG}; box-sizing: border-box">'
            f'<span style="width: 36px; height: 36px; border-radius: 12px; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("cal", 19, FOREST)}</span>'
            f'<span style="flex: 1 1 auto; display: flex; flex-direction: column; gap: 1px; min-width: 0"><span style="font: 500 12.5px {BODY}; color: {SAGE_INK}">{lab}</span><span style="font: 800 17px {HEAD}; color: {INK}">{value}</span></span>{action}</div>')


def calendar(year, month, a, b, labels, day_href, nav_href, disabled, cell=32):
    """A month grid. a / b = selected first and last date (or None); day_href(date) -> href;
    nav_href(year, month) -> href or None; disabled(date) -> True to draw a day greyed out and not tappable."""
    wk = ''.join(f'<span style="text-align: center; font: 600 11.5px {BODY}; color: {INK3}; padding-bottom: 2px">{d}</span>' for d in 'SMTWTFS')
    first = dt.date(year, month, 1)
    cells = ['<span></span>'] * ((first.weekday() + 1) % 7)            # Sunday-first grid
    for d in range(1, cal.monthrange(year, month)[1] + 1):
        day = dt.date(year, month, d)
        base = f'height: {cell}px; display: flex; align-items: center; justify-content: center; text-decoration: none'
        tag_open = f'<a href="{day_href(day)}" aria-label="{day:%A %B} {d}" style="{base}'
        if day in (a, b) and a is not None:
            lab = labels[0] if day == a else labels[1]
            if b is None or a == b:
                band = 'transparent'
            else:
                band = f'linear-gradient(90deg, transparent 50%, {SAGE_BG} 50%)' if day == a else f'linear-gradient(90deg, {SAGE_BG} 50%, transparent 50%)'
            cells.append(f'{tag_open}; background: {band}" aria-current="date"><span style="width: {cell + 2}px; height: {cell + 2}px; border-radius: {cell // 2 + 1}px; background: {FOREST}; color: #FFFFFF; display: inline-flex; flex-direction: column; align-items: center; justify-content: center"><span style="font: 800 7.5px {BODY}; letter-spacing: 0.06em; opacity: 0.85">{lab}</span><span style="font: 700 13.5px/1 {BODY}">{d}</span></span></a>')
        elif disabled(day):
            cells.append(f'<span aria-disabled="true" style="{base}; font: 600 14px {BODY}; color: {LINE2}">{d}</span>')
        elif a and b and a < day < b:
            cells.append(f'{tag_open}; background: {SAGE_BG}; font: 700 14px {BODY}; color: {FOREST}">{d}</a>')
        else:
            cells.append(f'{tag_open}; font: 600 14px {BODY}; color: {INK}">{d}</a>')

    def nb(name, a_, href):
        css = f'width: 32px; height: 32px; border-radius: 16px; border: none; background: {SUNK}; display: inline-flex; align-items: center; justify-content: center; cursor: pointer'
        if href is None:
            return f'<span aria-disabled="true" aria-label="{a_}" style="{css}; opacity: 0.35; cursor: default">{ic(name, 16, INK, 2.4)}</span>'
        return f'<a href="{href}" aria-label="{a_}" style="{css}">{ic(name, 16, INK, 2.4)}</a>'
    py, pm = (year, month - 1) if month > 1 else (year - 1, 12)
    ny, nm = (year, month + 1) if month < 12 else (year + 1, 1)
    nav = (f'<div style="display: flex; align-items: center; justify-content: space-between">{nb("chev-l", "Previous month", nav_href(py, pm))}'
           f'<span style="font: 700 15px {BODY}">{first:%B %Y}</span>{nb("chev-r", "Next month", nav_href(ny, nm))}</div>')
    return f'<div style="display: flex; flex-direction: column; gap: 6px">{nav}<div style="display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); row-gap: 3px">{wk}{"".join(cells)}</div></div>'


def moon(size=15, color=NIGHT, filled=True):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="{color if filled else "none"}" stroke="{color}" stroke-width="2" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true" style="display: block; flex: none">{ICONS["moon"]}</svg>')


def trail(days, sure_days=None, outlined=None):
    """Day circles with moons for the nights between. Days past sure_days are 'maybe' (grey). Every day is
    either green (for sure) or grey (maybe); outlined = the earliest hike-out day of a flexible trip (green too).
    The connecting line runs through the middle of the circles; the moons sit above it, clear of the title."""
    sure_days = sure_days or days
    out = []
    for d in range(1, days + 1):
        maybe = d > sure_days and d != outlined
        sub = 'Hike in' if d == 1 else ('Hike out' if d == days else '')
        circ = f'background: {LINE2}; color: {INK2}' if maybe else f'background: {FOREST}; color: #FFFFFF'
        out.append(f'<div style="display: flex; flex-direction: column; align-items: center; gap: 4px; flex: none; width: 44px; position: relative; z-index: 1">'
                   f'<span style="width: 34px; height: 34px; border-radius: 17px; {circ}; font: 800 13px {HEAD}; display: inline-flex; align-items: center; justify-content: center">{d}</span>'
                   f'<span style="font: 600 11px {BODY}; color: {INK2}; height: 14px; white-space: nowrap">{sub}</span></div>')
        if d < days:
            m = moon(15, NIGHT if d + 1 <= sure_days else '#9DB3C0')
            out.append(f'<div style="flex: 1 1 0; position: relative; height: 34px; margin: 0 -10px">'
                       f'<span style="position: absolute; left: 0; right: 0; top: 16px; height: 2px; background: {LINE2}"></span>'
                       f'<span style="position: absolute; left: 50%; top: -21px; transform: translateX(-50%)">{m}</span></div>')
    return f'<div style="display: flex; align-items: flex-start; gap: 2px; padding-top: 22px" role="img" aria-label="{days} days on trail">{"".join(out)}</div>'


def box(title, right, body):
    return (f'<div style="padding: 14px; border-radius: 16px; background: {BG}; display: flex; flex-direction: column; gap: 12px">'
            f'<div style="display: flex; justify-content: space-between; align-items: center; gap: 8px"><span style="font: 800 17px {HEAD}; color: {INK}">{title}</span>{right}</div>{body}</div>')


def nights_tag(n):
    return f'<span style="font: 700 13px {BODY}; color: {NIGHT}; white-space: nowrap">{n}</span>'


# ================= what the search says, in words =================
def plural(n, word):
    return f'{n:,} {word}{"" if n == 1 else "s"}'


def md(d):                      # Dec 15
    return f'{d:%b} {d.day}'


def mdy_range(a, b):            # Dec 15 – Dec 18
    return f'{md(a)} – {md(b)}'


def month_names(months):
    return [dt.date.fromisoformat(m + '-01').strftime('%b') for m in months]


def where_value(q):
    return 'Grand Canyon' if q.where == 'gc' else 'Anywhere'


def when_value(q, compact=False):
    """'Nov, Dec, Jan' · 'Dec 10 – Dec 20' (compact: 'Dec 10 – 20') · 'Any time'."""
    rng = lambda a, b: (f'{md(a)} – {b.day}' if compact and (a.year, a.month) == (b.year, b.month) else mdy_range(a, b))
    if q.when == 'months' and q.months:
        return ', '.join(month_names(q.months))
    if q.when == 'range' and q.date_from and q.date_until:
        return rng(q.date_from, q.date_until)
    if q.when == 'exact' and q.date_in and q.date_out:
        return rng(q.date_in, q.date_out)
    return 'Any time'


def length_value(q):
    if q.when == 'exact' and q.date_in and q.date_out:
        n = (q.date_out - q.date_in).days
        return f'{n} night{"s" if n != 1 else ""}'
    if q.length == 'exact':
        return f'{q.nights} night{"s" if q.nights != 1 else ""}'
    if q.length == 'flex':
        return f'{q.nmin}–{q.nmax} nights'
    return 'Any length'


def who_value(q):
    if q.group is None:
        return 'Add group'
    return f'{q.group} {"person" if q.group == 1 else "people"}'


def when_href(q):
    return U({'range': '/when/dates', 'exact': '/when/exact'}.get(q.when, '/when'), q)


def length_href(q):
    if q.length == 'exact':
        return U('/length', q)
    return U('/length/range', q)                     # flexible, or Any length (its default)


def who_href(q):
    return U('/who', q if q.group is not None else _r(q, group=2))


def _r(q, **ch):
    from dataclasses import replace
    return replace(q, **ch)


def row_where(q):
    return row('Where', where_value(q), U('/where', q))


def row_when(q):
    return row('When', when_value(q), when_href(q))


def row_length(q):
    return row('Time on trail', length_value(q), length_href(q))


def row_who(q):
    return row('Who', who_value(q), who_href(q))


# ================= screens =================
def trailhead_name(net, code):
    t = net.trailheads.get(code) or {}
    from ..engine import TRAILHEAD_SHORT
    return TRAILHEAD_SHORT.get(code) or t.get('name', code)


def camp_name(net, code):
    return (net.places.get(code) or {}).get('name', code)


def _wq(q, **ch):
    """The search with a change, still on Grand Canyon (a pick means the park)."""
    return _r(q, where='gc', **ch)


def _add_stay(q, code):
    keep = [x for x in q.stay if x.split(':')[0] != code]
    return _wq(q, stay=tuple(keep + [code]))


def suggestions(net, trailheads, camps, q):
    """Everything the Where box can find: the park, trailheads, expert routes, campsites, trails.
    [dict(k=kind label, t=title, s=sub, h=href, w=search words, o=order)]"""
    from .. import conditions as CN
    from .. import knowledge as K
    alias = {}
    try:
        for n in CN.Gazetteer(net).names:
            if n.kind in ('place', 'trailhead') and n.target:
                alias.setdefault(n.target, []).append(n.name)
    except Exception:                           # the gazetteer is a nice-to-have here
        pass
    norm = lambda *xs: ' '.join(' '.join(str(x or '').lower().replace("'", '').replace('-', ' ').replace('/', ' ').split()) for x in xs)
    out = [dict(k='Park', t='Grand Canyon National Park', s='Every trailhead and campsite', h=U('/where', _wq(q)),
                w=norm('grand canyon national park south rim north rim arizona gc'), o=0)]
    for c in trailheads:
        t = net.trailheads[c]
        out.append(dict(k='Trailhead', t=t['name'], s='Start, finish or both', h=U('/where', q, pick=c),
                        w=norm(t['name'], trailhead_name(net, c), *alias.get(c, [])), o=1))
    seen = set()
    for r in K.expert_routes():
        ths = sorted(r['ths']) if not r['loop'] else [next(iter(r['ths']))] * 2
        a, b = r['trailheads'].split('|')
        key = (r['name'], a, b)
        if key in seen or a not in trailheads or b not in trailheads:
            continue
        seen.add(key)
        out.append(dict(k='Route', t=r['name'], s=f'{trailhead_name(net, a)} → {trailhead_name(net, b)} · {r["source"]}',
                        h=U('/where', _wq(q, start=a, finish=b)), w=norm(r['name'], trailhead_name(net, a), trailhead_name(net, b)), o=2))
    zones = {'Corridor': 'Corridor', 'Threshold': 'Threshold', 'Primitive': 'Primitive', 'Wild': 'Wild'}
    for c in camps:
        p = net.places.get(c)
        if not p or not p.get('zone') or not p.get('bookable_division_ids'):
            continue
        out.append(dict(k='Campsite', t=p['name'], s=f'{c} · {zones.get(p["zone"], p["zone"])} zone',
                        h=U('/where', _add_stay(q, c)), w=norm(p['name'], c, *alias.get(c, [])), o=3))
    try:
        from .. import conditions as CN2
        g = CN2.Gazetteer(net)
        for n in g.names:
            if n.kind == 'trail' and n.trailhead in trailheads:
                out.append(dict(k='Trail', t=n.name, s=f'From {net.trailheads[n.trailhead]["name"]}',
                                h=U('/where', q, pick=n.trailhead), w=norm(n.name), o=4))
    except Exception:
        pass
    return out


def match(items, text):
    ws = ' '.join(text.lower().replace("'", '').replace('-', ' ').split()).split()
    hits = [it for it in items if all((' ' + w) in (' ' + it['w']) for w in ws)]          # each word starts a word
    v = ' '.join(ws)
    hits.sort(key=lambda it: (0 if it['w'].startswith(v) else 1, it['o']))
    return hits


def sugg_row(it):
    return (f'<a href="{it["h"]}" class="t-sg"><span class="t-sg-k">{escape(it["k"])}</span>'
            f'<span class="t-sg-t"><b>{escape(it["t"])}</b><span>{escape(it["s"])}</span></span></a>')


def pick_chip(label_, href_x):
    return (f'<span style="display: inline-flex; align-items: center; gap: 6px; height: 34px; padding: 0 6px 0 12px; border-radius: 17px; border: 1.5px solid {FOREST}; background: {SAGE_BG}; font: 700 13.5px {BODY}; color: {FOREST}; white-space: nowrap; max-width: 100%; box-sizing: border-box">'
            f'<span style="overflow: hidden; text-overflow: ellipsis">{label_}</span>'
            f'<a href="{href_x}" aria-label="Remove" style="width: 26px; height: 26px; border-radius: 13px; display: inline-flex; align-items: center; justify-content: center">{ic("x", 15, FOREST, 2.4)}</a></span>')


def night_pills(q, code, night, path='/where'):
    nmax = MAX_NIGHTS
    pills = []
    for n in [None] + list(range(1, nmax + 1)):
        on = n == night
        spec = code if n is None else f'{code}:{n}'
        nq = _wq(q, stay=tuple(spec if x.split(':')[0] == code else x for x in q.stay))
        t = 'Any night' if n is None else str(n)
        pills.append(f'<a href="{U(path, nq)}" aria-pressed="{"true" if on else "false"}" style="height: 28px; min-width: 28px; padding: 0 9px; box-sizing: border-box; border-radius: 14px; display: inline-flex; align-items: center; justify-content: center; text-decoration: none; '
                     f'font: {"700" if on else "600"} 12.5px {BODY}; color: {"#FFFFFF" if on else INK}; background: {FOREST if on else SUNK}">{t}</a>')
    return f'<div style="display: flex; gap: 5px; align-items: center; flex-wrap: wrap; padding-left: 2px"><span style="font: 600 12px {BODY}; color: {INK3}; margin-right: 2px">Night</span>{"".join(pills)}</div>'


def picks_block(q, net, path='/where'):
    """Chips for what's picked: Start at / Finish at / Stay at (any night, or a night)."""
    if not q.chips:
        return ''
    chips = []
    if q.start and q.start == q.finish:
        chips.append(pick_chip(f'Start and finish at {escape(trailhead_name(net, q.start))}', U(path, _r(q, start='', finish=''))))
    else:
        if q.start:
            chips.append(pick_chip(f'Start at {escape(trailhead_name(net, q.start))}', U(path, _r(q, start=''))))
        if q.finish:
            chips.append(pick_chip(f'Finish at {escape(trailhead_name(net, q.finish))}', U(path, _r(q, finish=''))))
    rows = [f'<div style="display: flex; gap: 6px; flex-wrap: wrap">{"".join(chips)}</div>'] if chips else []
    for code, n in q.stays():
        t = f'Stay at {escape(camp_name(net, code))}' + (f' · night {n}' if n else ' · any night')
        rows.append(f'<div style="display: flex; flex-direction: column; gap: 6px">{pick_chip(t, U(path, _r(q, stay=tuple(x for x in q.stay if x.split(":")[0] != code))))}{night_pills(q, code, n, path)}</div>')
    return f'<div style="display: flex; flex-direction: column; gap: 8px">{label("Your picks")}{"".join(rows)}</div>'


def th_choice(q, net, code):
    nm = escape(net.trailheads[code]['name'])
    b = lambda t, nq: (f'<a href="{U("/where", nq)}" style="flex: 1 1 0; min-width: 0; height: 44px; border-radius: 22px; border: 1.5px solid {LINE2}; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; '
                       f'font: 700 13.5px {BODY}; color: {INK}; text-decoration: none; white-space: nowrap">{t}</a>')
    return (f'<div style="padding: 12px; border-radius: 16px; background: {BG}; display: flex; flex-direction: column; gap: 10px">'
            f'<div style="display: flex; align-items: center; gap: 10px">{tile("flag", SAGE_BG, FOREST, 36)}<div><div style="font: 700 15px {BODY}">{nm}</div><div style="font: 500 12.5px {BODY}; color: {INK2}">How do you want to use it?</div></div></div>'
            f'<div style="display: flex; gap: 8px">{b("Start here", _wq(q, start=code))}{b("Finish here", _wq(q, finish=code))}</div>'
            f'{b("Start and finish here", _wq(q, start=code, finish=code))}</div>')


def where(q, text='', net=None, trailheads=(), camps=(), pick=''):
    text = (text or '').strip()[:60]
    items = suggestions(net, trailheads, camps, q) if net is not None else []
    search = (f'<form method="get" action="/where" role="search" style="margin: 0">'
              + ''.join(f'<input type="hidden" name="{k}" value="{escape(str(v))}">' for k, v in q.params().items())
              + f'<label style="display: flex; align-items: center; gap: 12px; height: 52px; padding: 0 16px; border: 1.5px solid {LINE2}; border-radius: 16px; box-sizing: border-box">{ic("search", 20, INK, 2.3)}'
              f'<input type="search" name="text" value="{escape(text)}" placeholder="Trail, trailhead or campsite" aria-label="Search trails, trailheads and campsites" enterkeyhint="search" autocomplete="off" data-suggest style="flex: 1 1 auto; min-width: 0; border: none; outline: none; background: transparent; font: 500 16px {BODY}; color: {INK}; -webkit-appearance: none"></label></form>')
    n_camps = sum(1 for c in camps if net is not None and (net.places.get(c) or {}).get('bookable_division_ids'))
    gc_row = list_row('canyon', OCHRE_BG, OCHRE_INK, 'Grand Canyon National Park', f'{n_camps} campsites · {len(trailheads)} trailheads',
                      U('/where', _wq(q)), CHECK if q.where == 'gc' else '', attrs=f' class="t-opt{" t-on" if q.where == "gc" else ""}"')
    any_row = list_row('compass', SAGE_BG, FOREST, 'Anywhere', 'Every trip with open campsites',
                       U('/where', _r(q, where='', start='', finish='', stay=())), CHECK if q.where != 'gc' and not q.chips else '',
                       attrs=f' class="t-opt{" t-on" if q.where != "gc" and not q.chips else ""}"')
    map_row = list_row('map', SKY_BG, SKY_INK, 'Browse on a map', 'Every trailhead and campsite',
                       U('/plan', q if q.group is not None else _r(q, group=2)), CHEV, attrs=' class="t-opt"')
    if text:
        hits = match(items, text)
        if hits:
            rows = ''.join(sugg_row(it) for it in hits[:8])
            lab = ''
        else:
            rows = (f'<div class="t-sg-none">No matches for “{escape(text)}”. Try a trail, trailhead or campsite name.</div>')
            lab = label('Matches')
        listing = f'<div id="t-sugg-list" style="display: flex; flex-direction: column; margin-top: -6px">{rows}</div>'
        rest = ''
    else:
        lab = label('Suggested')
        rows = any_row + gc_row + map_row
        listing = f'<div id="t-sugg-list" style="display: flex; flex-direction: column; margin-top: -6px">{rows}</div>'
        rest = ''
    choice = th_choice(q, net, pick) if net is not None and pick in (net.trailheads or {}) else ''
    data = json.dumps([{k: it[k] for k in ('k', 't', 's', 'h', 'w', 'o')} for it in items]).replace('</', '<\\/')
    inner = (f'{search}{choice}{picks_block(q, net) if net is not None else ""}{lab}{listing}{rest}'
             f'<script type="application/json" id="t-sugg">{data}</script>')
    stack = f"{card('Where?', inner)}{row_when(q)}{row_who(q)}"
    return screen('TREKK · Where', stack, qfooter(None, when_href(q)), header(), questions=True, q=q, step=0)


def map_place_buttons(q, net, code):
    """Stay here / Start here / Finish here for the map's info sheet."""
    b = lambda t, nq, primary_=False: (f'<a href="{U("/where/map", nq, c=code)}" style="flex: 1 1 0; min-width: 0; height: 44px; border-radius: 22px; border: {"none" if primary_ else "1.5px solid " + LINE2}; '
                                       f'background: {FOREST if primary_ else SURF}; display: inline-flex; align-items: center; justify-content: center; font: 700 13.5px {BODY}; color: {"#FFFFFF" if primary_ else INK}; text-decoration: none; white-space: nowrap">{t}</a>')
    row_ = lambda *xs: f'<div style="display: flex; gap: 8px">{"".join(xs)}</div>'
    if code in net.trailheads:
        return (row_(b("Start here", _wq(q, start=code), True), b("Finish here", _wq(q, finish=code)))
                + row_(b("Start and finish here", _wq(q, start=code, finish=code))))
    staying = any(x.split(':')[0] == code for x in q.stay)
    if staying:
        return row_(b('Staying here ✓ · tap to remove', _r(q, stay=tuple(x for x in q.stay if x.split(':')[0] != code))))
    return row_(b('Stay here', _add_stay(q, code), True))


def month_list(today, released):
    """The six months the When grid offers: (iso, short name, year, status, is_released)."""
    out, y, m = [], today.year, today.month
    for i in range(6):
        iso = f'{y:04d}-{m:02d}'
        rel = iso in released
        status = 'This month' if i == 0 else ('Open now' if rel else 'Not released')
        out.append((iso, dt.date(y, m, 1).strftime('%b'), str(y), status, rel or i == 0))
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return out


def month_block(href, m, y, status, sel, released):
    chk = f'<span style="position: absolute; top: 8px; right: 8px">{CHECK.replace("22px", "20px").replace("11px", "10px")}</span>' if sel else ''
    st = '' if sel else f'<span style="font: 600 11px {BODY}; color: {SAGE_INK if released else INK3}; margin-top: 2px">{status}</span>'
    return (f'<a href="{href}" role="button" aria-pressed="{"true" if sel else "false"}" style="position: relative; height: 76px; border-radius: 16px; border: {"2px solid " + FOREST if sel else "1.5px solid " + LINE2}; '
            f'background: {SAGE_BG if sel else SURF}; display: flex; flex-direction: column; align-items: flex-start; justify-content: flex-end; gap: 1px; padding: 0 12px 10px; cursor: pointer; font-family: {BODY}; text-align: left; text-decoration: none; box-sizing: border-box">{chk}'
            f'<span style="font: 800 19px {HEAD}; color: {INK}">{m}</span><span style="font: 500 12px {BODY}; color: {INK3}">{y}</span>{st}</a>')


def when_switch(q, active):
    flex_q = _r(q, when='months' if q.months else '') if q.when not in ('months', 'range') else q
    if q.when == 'exact':
        flex_q = _r(q, when='months' if q.months else '')
    exact_q = _r(q, when='exact')
    return switch([('Flexible', when_href(flex_q)), ('Exact days', U('/when/exact', exact_q))], active)


def joined(names):
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' or ' + names[-1]


def when_months(q, today, released):
    sel = set(q.months) if q.when == 'months' else set()
    blocks = []
    for iso, m, y, status, rel in month_list(today, released):
        new = tuple(sorted(sel ^ {iso}))
        href = U('/when', _r(q, when='months' if new else '', months=new))
        blocks.append(month_block(href, m, y, status, iso in sel, rel))
    grid = f'<div class="t-months" style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px">{"".join(blocks)}</div>'
    picked = [dt.date.fromisoformat(m + '-01').strftime('%b') for m in sorted(sel)]
    sel_box = selection('A trip any time during', joined(picked)) if picked else selection('A trip any time', 'in the next 6 months')
    stack = row_where(q) + card('When?', sel_box + grid, when_switch(q, 0)) + row_length(q) + row_who(q)
    return screen('TREKK · When, flexible', stack, qfooter(U('/where', q), length_href(q)), header(), questions=True, q=q, step=1)


def _cal_month(cm, *dates, today):
    if cm:
        try:
            y, m = (int(x) for x in cm.split('-'))
            if 1 <= m <= 12:
                return y, m
        except ValueError:
            pass
    d = next((x for x in dates if x), None) or today
    return d.year, d.month


def _nav(path, q, today):
    lo = (today.year, today.month)
    last = today + dt.timedelta(days=365)
    hi = (last.year, last.month)
    return lambda y, m: U(path, q, cm=f'{y:04d}-{m:02d}') if lo <= (y, m) <= hi else None


def when_dates(q, today, cm=None):
    a, b = (q.date_from, q.date_until) if q.when == 'range' else (None, None)
    y, m = _cal_month(cm, a, today=today)

    def pick(d):
        if a is None or b is not None or d <= a:
            nq = _r(q, when='range', date_from=d, date_until=None)
        else:
            nq = _r(q, when='range', date_from=a, date_until=d)
        return U('/when/dates', nq, cm=f'{d.year:04d}-{d.month:02d}')
    back = f'<a href="{when_href(_r(q, when="months" if q.months else ""))}" style="display: inline-flex; align-items: center; gap: 2px; height: 32px; padding: 0 2px; font: 700 14px {BODY}; color: {TEAL}; text-decoration: none; flex: none">{ic("chev-l", 15, TEAL, 2.4)}Months</a>'
    value = mdy_range(a, b) if a and b else (f'{md(a)} – pick a day' if a else 'Pick your first day')
    inner = (f'{calendar(y, m, a, b, ("FROM", "UNTIL"), pick, _nav("/when/dates", q, today), lambda d: d < today)}'
             f'{pill_button("Months", when_href(_r(q, when="months" if q.months else "")))}')
    sel = selection('Free between', mdy_range(a, b)) if a and b else selection('Free between', value)
    stack = row_where(q) + card('When?', sel + inner, when_switch(q, 0)) + row_length(q) + row_who(q)
    return screen('TREKK · When, date range', stack, qfooter(U('/where', q), length_href(q)), header(), questions=True, q=q, step=1)


def when_exact(q, today, cm=None):
    a, b = (q.date_in, q.date_out) if q.when == 'exact' else (None, None)
    y, m = _cal_month(cm, a, today=today)

    def pick(d):
        if a is None or b is not None or d <= a:
            nq = _r(q, when='exact', date_in=d, date_out=None)
        else:
            nq = _r(q, when='exact', date_in=a, date_out=d)
        return U('/when/exact', nq, cm=f'{d.year:04d}-{d.month:02d}')

    def disabled(d):
        if d < today:
            return True
        return a is not None and b is None and d > a + dt.timedelta(days=MAX_NIGHTS)
    if a and b:
        n = (b - a).days
        info = box(f'{n + 1} days on trail', nights_tag(f'{n} night{"s" if n != 1 else ""}'),
                   trail(n + 1))
    elif a:
        info = box('Now pick your last day', '', caption(f'Hike in {a:%a %b} {a.day}. Tap the day you hike out (up to {MAX_NIGHTS} nights).'))
    else:
        info = box('Pick your days', '', caption('Tap the day you hike in, then the day you hike out.'))
    if a and a < today + dt.timedelta(days=5):
        info += note('info', 'Trips that start in the next 4 days are walk-up only. Book them in person at the Backcountry Information Center.')
    inner = f'{calendar(y, m, a, b, ("IN", "OUT"), pick, _nav("/when/exact", q, today), disabled)}{info}'
    stack = row_where(q) + card('When?', inner, when_switch(q, 1)) + row_who(q)
    return screen('TREKK · When, exact days', stack, qfooter(U('/where', q), who_href(q) if a and b else who_href(_r(q, when=''))), header(), questions=True, q=q, step=1)


def length_switch(q, active):
    """Exact · Flexible. Any length is part of Flexible (and the default)."""
    return switch([('Exact', U('/length', _r(q, length='exact'))), ('Flexible', U('/length/range', _r(q, length='')))], active)


def length_any(q):
    """Old link (/length/any): the Flexible screen with Any length on."""
    return length_range(_r(q, length=''))


def any_toggle(q, on):
    """Any length: a switch at the top of Flexible. On = every length (1-5 nights); off = the range below."""
    lo, hi = ANY_LENGTH
    href = U('/length/range', _r(q, length='flex') if on else _r(q, length=''))
    track = (f'<span aria-hidden="true" style="flex: none; width: 52px; height: 30px; border-radius: 15px; padding: 3px; box-sizing: border-box; display: inline-flex; '
             f'justify-content: {"flex-end" if on else "flex-start"}; background: {FOREST if on else LINE2}"><span style="width: 24px; height: 24px; border-radius: 12px; background: #FFFFFF; box-shadow: 0 1px 2px rgba(0,0,0,.2)"></span></span>')
    return (f'<a href="{href}" role="switch" aria-checked="{"true" if on else "false"}" style="display: flex; align-items: center; gap: 14px; padding: 13px 14px 13px 16px; border-radius: 16px; '
            f'background: {SAGE_BG if on else BG}; text-decoration: none">'
            f'<span style="flex: 1 1 auto; display: flex; flex-direction: column; gap: 2px"><span style="font: 700 16px {BODY}; color: {INK}">Any length</span>'
            f'<span style="font: 500 13px {BODY}; color: {SAGE_INK if on else INK2}">{lo} to {hi} nights · not sure yet? Leave this on</span></span>{track}</a>')


def length_exact(q):
    q = _r(q, length='exact')
    n = q.nights
    minus = U('/length', _r(q, nights=n - 1)) if n > 1 else None
    plus = U('/length', _r(q, nights=n + 1)) if n < MAX_NIGHTS else None
    inner = f'{stepper("Nights", n, None, minus, plus)}{box(f"{n + 1} days on trail", nights_tag(plural(n, "night")), trail(n + 1))}'
    stack = row_where(q) + row_when(q) + card('How long?', inner, length_switch(q, 0)) + row_who(q)
    return screen('TREKK · Time on trail, exact', stack, qfooter(when_href(q), who_href(q)), header(), questions=True, q=q, step=2)


def length_range(q):
    any_on = q.length != 'flex'                      # Any length is the default
    q = _r(q, length='' if any_on else 'flex')
    lo, hi = q.nmin, q.nmax
    flex = lambda **ch: _r(q, length='flex', **ch)  # touching the range turns Any length off
    legend = (f'<span style="display: inline-flex; gap: 10px; font: 500 12px {BODY}; color: {INK2}">'
              f'<span style="display: inline-flex; align-items: center; gap: 5px"><span style="width: 10px; height: 10px; border-radius: 5px; background: {FOREST}"></span>For sure</span>'
              f'<span style="display: inline-flex; align-items: center; gap: 5px"><span style="width: 10px; height: 10px; border-radius: 5px; background: {LINE2}"></span>Maybe</span></span>')
    nights = ''
    s_lo = stepper('At least', lo, None, U('/length/range', flex(nmin=lo - 1)) if lo > 1 else None,
                   U('/length/range', flex(nmin=lo + 1, nmax=max(hi, lo + 1))) if lo < MAX_NIGHTS else None)
    s_hi = stepper('At most', hi, None, U('/length/range', flex(nmax=hi - 1, nmin=min(lo, hi - 1))) if hi > 1 else None,
                   U('/length/range', flex(nmax=hi + 1)) if hi < MAX_NIGHTS else None)
    title = f'{lo} night{"s" if lo != 1 else ""}' if lo == hi else f'{lo} to {hi} nights'
    rng = f'{nights}{s_lo}<div style="height: 1px; background: {LINE}"></div>{s_hi}'
    if any_on:                                       # the range waits underneath, greyed, until Any length is off
        a_lo, a_hi = ANY_LENGTH
        inner = (f'{any_toggle(q, True)}<div style="opacity: .45; display: flex; flex-direction: column; gap: {IN}px">{rng}</div>'
                 f'{box(f"{a_lo} to {a_hi} nights", legend, trail(a_hi + 1, sure_days=a_lo + 1))}')
    else:
        inner = (f'{any_toggle(q, False)}{rng}'
                 f'{box(title, legend, trail(hi + 1, sure_days=lo + 1, outlined=(lo + 1) if hi > lo else None))}')
    stack = row_where(q) + row_when(q) + card('How long?', inner, length_switch(q, 1)) + row_who(q)
    return screen('TREKK · Time on trail, flexible', stack, qfooter(when_href(q), who_href(q)), header(), questions=True, q=q, step=2)


def experience_question(q):
    """Optional: first Grand Canyon backpacking trip? Good first trips move to the top; nothing is hidden."""
    opts = (('new', 'Yes, first time'), ('gc', "No, I've been"))
    pills = ''.join(
        f'<a href="{U("/who", _r(q, exp="" if q.exp == k else k))}" role="radio" aria-checked="{"true" if q.exp == k else "false"}" '
        f'style="flex: 1 1 0; min-width: 0; height: 44px; border-radius: 22px; display: inline-flex; align-items: center; justify-content: center; text-decoration: none; white-space: nowrap; box-sizing: border-box; '
        f'font: {"700" if q.exp == k else "600"} 14.5px {BODY}; color: {INK}; border: {"2px solid " + FOREST if q.exp == k else "1.5px solid " + LINE2}; background: {SAGE_BG if q.exp == k else SURF}">{t}</a>'
        for k, t in opts)
    sub = 'Good first trips show at the top. Nothing is hidden.' if q.exp == 'new' else 'Optional. Tap again to clear.'
    return (f'<div style="height: 1px; background: {LINE}; margin: 0 -20px"></div>'
            f'<div style="display: flex; flex-direction: column; gap: 8px"><div style="font: 700 16px {BODY}">First time backpacking the Grand Canyon?</div>'
            f'<div role="radiogroup" style="display: flex; gap: 6px">{pills}</div>{caption(sub)}</div>')


def who(q, share_url):
    g = q.group_size
    q = _r(q, group=g)
    invite = (f'<div style="height: 1px; background: {LINE}; margin: 0 -20px"></div>'
              + pill_button("Invite your group", None, "share", chevron=False,
                            attrs=f' data-share="{escape(share_url)}" data-title="Backpacking trips we can book"'))
    minus = U('/who', _r(q, group=g - 1)) if g > 1 else None
    plus = U('/who', _r(q, group=g + 1)) if g < 11 else None
    sub = None
    tip = '' if g <= 6 else note('info', '7 to 11 people book a large-group site. 11 is the most on one permit.')
    exp = experience_question(q)
    inner = f'{stepper("Group size", g, sub, minus, plus)}{tip}{exp}{invite}'
    stack = row_where(q) + row_when(q) + (row_length(q) if q.when != 'exact' else '') + card('Who’s going?', inner)
    return screen('TREKK · Who', stack, qfooter(when_href(q) if q.when == 'exact' else length_href(q), search_href=U('/plan', q)), header(), questions=True, q=q, step=3)


# v4: the park map is an interactive map (pan, pinch, tap) on TREKK's own relief tiles, like every other map
PARK_CSS = f"""
html,body{{height:100%;overflow:hidden}}
.t-app{{min-height:0!important;height:100vh;height:100dvh;padding-top:0!important;overflow:hidden}}
#pm{{position:absolute;inset:0;background:#F4F1E8}}
.leaflet-container{{font-family:{BODY};background:#F4F1E8}}
.pm-ic{{background:none;border:none}}
.pm-th{{display:block;width:20px;height:20px;border-radius:5px;background:#fff;border:2.6px solid {INK};box-sizing:border-box;box-shadow:0 1px 3px rgba(0,0,0,.25)}}
.pm-cp{{display:block;width:12px;height:12px;border-radius:6px;background:{FOREST};border:2px solid #fff;box-sizing:border-box;box-shadow:0 1px 2px rgba(0,0,0,.3)}}
.pm-on .pm-th{{width:26px;height:26px;border-width:3px}}
.pm-on .pm-cp{{width:16px;height:16px;background:{OCHRE_INK}}}
.pm-halo{{position:absolute;left:50%;top:50%;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:22px;background:rgba(194,122,53,.3)}}
.pm-l{{position:absolute;left:calc(100% + 5px);top:50%;transform:translateY(-50%);white-space:nowrap;font:700 12px {BODY};color:{INK};
  text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff}}
.pm-on .pm-l{{font:800 13.5px {BODY}}}
.pm-cp+.pm-l{{font:800 10.5px {BODY};color:{FOREST}}}
.leaflet-control-zoom{{border:none!important;box-shadow:0 2px 10px rgba(40,30,20,.16)!important;border-radius:14px!important;overflow:hidden}}
.leaflet-control-zoom a{{width:38px!important;height:38px!important;line-height:38px!important;font:600 20px {BODY}!important;color:{INK}!important;background:{SURF}!important}}
.leaflet-top.leaflet-right{{top:76px}}
"""


def where_map(q, net, trailheads, camps, code='', info=None):
    """p3/p4: Browse on a map. Trailheads (squares) and campsites (dots) on the park map; tap one for a card."""
    from .geo import LOC, map_meta
    loc = LOC()
    meta = map_meta()
    pts = []
    for c in trailheads:
        if c in loc:
            pts.append(dict(c=c, k='th', n=net.trailheads[c]['name'].replace(' Trailhead', ''), x=loc[c][0], y=loc[c][1]))
    for c in camps:
        p = net.places.get(c)
        if c in loc and p and p.get('bookable_division_ids'):
            pts.append(dict(c=c, k='camp', n=c, x=loc[c][0], y=loc[c][1]))
    sel = loc.get(code)
    cfg = dict(points=pts, base=U('/where/map', q).replace('&amp;', '&'), sel=code,
               center=list(sel) if sel else [5650, 4950], zoom=-1.25 if sel else -1.75,
               size=meta['levels'][0], tile=meta.get('tile', 512))
    js = f'''<script src="/static/vendor/leaflet/leaflet.js"></script>
<script>(function(){{var C={json.dumps(cfg)};
var m=L.map('pm',{{crs:L.CRS.Simple,minZoom:-4,maxZoom:1.5,zoomSnap:0.25,attributionControl:false,zoomControl:false}});
L.control.zoom({{position:'topright'}}).addTo(m);
var T=L.TileLayer.extend({{getTileUrl:function(c){{return '/static/map/relief/'+(-c.z)+'/'+c.x+'_'+c.y+'.jpg';}}}});
new T('',{{tileSize:C.tile,minZoom:-4,maxZoom:1.5,minNativeZoom:-3,maxNativeZoom:0,noWrap:true,bounds:[[-C.size[1],0],[0,C.size[0]]],keepBuffer:4}}).addTo(m);
var sh=document.getElementById('pm-card'),off=sh?sh.offsetHeight/2:0;
m.setView([-C.center[1],C.center[0]],C.zoom);m.panBy([0,off],{{animate:false}});
var lay=L.layerGroup().addTo(m);
function draw(){{lay.clearLayers();var z=m.getZoom();C.points.forEach(function(p){{var on=p.c===C.sel;
  if(p.k==='camp'&&z<-2&&!on)return;
  var lab=(p.k==='th'||z>=-1||on)?'<span class="pm-l">'+p.n+'</span>':'';
  var html=(on&&p.k==='th'?'<span class="pm-halo"></span>':'')+(p.k==='th'?'<span class="pm-th"></span>':'<span class="pm-cp"></span>')+lab;
  var sz=p.k==='th'?(on?26:20):(on?16:12);
  L.marker([-p.y,p.x],{{icon:L.divIcon({{className:'pm-ic'+(on?' pm-on':''),html:html,iconSize:[sz,sz],iconAnchor:[sz/2,sz/2]}}),title:p.n,keyboard:true,zIndexOffset:on?1000:(p.k==='th'?500:0)}})
   .addTo(lay).on('click',function(){{location.href=C.base+(C.base.indexOf('?')<0?'?':'&')+'c='+encodeURIComponent(p.c);}});}});}}
m.on('zoomend',draw);draw();
m.on('click',function(e){{var cp=m.latLngToContainerPoint(e.latlng),best=null,bd=40;C.points.forEach(function(p){{var q=m.latLngToContainerPoint([-p.y,p.x]),d=Math.hypot(q.x-cp.x,q.y-cp.y);if(d<bd){{bd=d;best=p;}}}});
  if(best)location.href=C.base+(C.base.indexOf('?')<0?'?':'&')+'c='+encodeURIComponent(best.c);}});
}})();</script>'''
    top = (f'<div style="position: absolute; left: 12px; right: 12px; top: calc(env(safe-area-inset-top) + 10px); z-index: 600; display: flex; gap: 8px; align-items: center">'
           f'<a href="{U("/where", q)}" aria-label="Back" style="width: 42px; height: 42px; border-radius: 21px; background: {SURF}; display: inline-flex; align-items: center; justify-content: center; flex: none; {SH}">{ic("chev-l", 20, INK, 2.4)}</a>'
           f'<div style="flex: 1 1 auto; min-width: 0; height: 46px; border-radius: 23px; background: {SURF}; display: flex; flex-direction: column; justify-content: center; padding: 0 16px; {SH}">'
           f'<span style="font: 700 14px {BODY}">Grand Canyon</span><span style="font: 500 11.5px {BODY}; color: {INK2}">Tap a trailhead or campsite</span></div></div>')
    name = ''
    if code in net.trailheads:
        name = net.trailheads[code]['name']
    elif code in net.places:
        name = net.places[code]['name']
    card_ = ''
    bottom = 96
    if name:
        card_ = (f'<div id="pm-card" style="position: absolute; left: 12px; right: 12px; bottom: calc(env(safe-area-inset-bottom) + 84px); z-index: 650; background: {SURF}; border-radius: 22px; padding: 16px; {SH}; display: flex; flex-direction: column; gap: 10px">'
                 f'<div style="font: 800 20px/1.2 {HEAD}">{escape(name)}</div>{map_place_buttons(q, net, code)}</div>')
        bottom = 96 + 150
    legend = (f'<div style="position: absolute; left: 12px; bottom: calc(env(safe-area-inset-bottom) + {bottom}px); z-index: 600; display: flex; gap: 12px; padding: 6px 12px; border-radius: 14px; background: rgba(255,253,248,.95); font: 600 12px {BODY}; {SH}">'
              f'<span style="display: inline-flex; align-items: center; gap: 6px"><span style="width: 11px; height: 11px; border-radius: 3px; border: 2.2px solid {INK}; background: #fff; box-sizing: border-box"></span>Trailhead</span>'
              f'<span style="display: inline-flex; align-items: center; gap: 6px"><span style="width: 10px; height: 10px; border-radius: 5px; background: {FOREST}"></span>Campsite</span></div>')
    body = f'<div style="position: relative; height: 100%">{top}<div id="pm"></div>{legend}{card_}</div>{js}'
    foot = footer(q, None, when_href(q))
    head = f'<link rel="stylesheet" href="/static/vendor/leaflet/leaflet.css"><style>{PARK_CSS}</style>'
    return document('TREKK · Pick on the map', body, foot, head=head)
