"""Design tokens, icons and component helpers for the TREKK screens."""
import math
from .geo import *
from . import mapsvg as M

BLOB = '/static/basemap.jpg'     # the canyon basemap (was the design canvas blob)

# ---- tokens (derived from the TREKK palette: teal #296E6F, forest #144C14, brown #5B4134, sky #A4D0E6, sage #758E4F, sand #D8D1C3)
BG = '#F6F3EC'; SURF = '#FFFDF8'; SUNK = '#EFEAE0'; LINE = '#E2DACB'; LINE2 = '#D8D1C3'
INK = '#1D241B'; INK2 = '#5B4134'; INK3 = '#6E6257'
FOREST = '#144C14'; FOREST_D = '#0E3A0E'; TEAL = '#296E6F'
SAGE = '#758E4F'; SAGE_INK = '#45602A'; SAGE_BG = '#E8EEDC'
OCHRE = '#C27A35'; OCHRE_INK = '#8A4F1C'; OCHRE_BG = '#F7E8D6'
SKY = '#A4D0E6'; SKY_BG = '#E6F2F8'; SKY_INK = '#1F5F7E'
DAY = ['#2A7475', '#6E8C2C', '#B4622C', '#3A86B4', '#144C14', '#8A4F1C', '#5B4134']   # one color per hiking day
TIER = {'Easy': (SAGE, SAGE_INK, 1), 'Moderate': (TEAL, TEAL, 2), 'Hard': (INK2, INK2, 3)}
HEAD = "'Archivo', 'Inter', system-ui, sans-serif"
BODY = "'Inter', system-ui, sans-serif"

def tier(h): return 'Easy' if h < 5.5 else 'Moderate' if h < 7.5 else 'Hard'
def hrs(h):
    q = round(h*2)/2
    return (f'{int(q)}' if q == int(q) else f'{int(q)}½') + ' hrs'

ICONS = {
 'search': '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
 'cal': '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
 'users': '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.2c2.1.7 3.5 2.8 3.5 5.8"/>',
 'minus': '<path d="M5 12h14"/>', 'plus': '<path d="M12 5v14M5 12h14"/>',
 'chev-r': '<path d="m9 6 6 6-6 6"/>', 'chev-l': '<path d="m15 6-6 6 6 6"/>', 'chev-d': '<path d="m6 9 6 6 6-6"/>',
 'sliders': '<path d="M4 7h9M19 7h1M4 17h3M13 17h7"/><circle cx="16" cy="7" r="2.5"/><circle cx="10" cy="17" r="2.5"/>',
 'refresh': '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4.5V11h-6.5"/>',
 'eye': '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
 'bell': '<path d="M6 16v-5a6 6 0 1 1 12 0v5l1.5 2h-15Z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
 'check': '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
 'tent': '<path d="M3 20 12 5l9 15Z"/><path d="M9.6 20 12 15.6l2.4 4.4"/>',
 'flag': '<path d="M5.5 21V4"/><path d="M5.5 4.5h11l-2.3 4 2.3 4h-11"/>',
 'gain': '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
 'loss': '<path d="m3 7 6 6 4-4 8 8"/><path d="M15 17h6v-6"/>',
 'route': '<circle cx="5.5" cy="18.5" r="2"/><circle cx="18.5" cy="5.5" r="2"/><path d="M7.5 18.5H15a3.5 3.5 0 0 0 0-7H9a3.5 3.5 0 0 1 0-7h7.5"/>',
 'moon': '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z"/>',
 'tag': '<path d="M3 12V4h8l10 10-8 8Z"/><circle cx="7.5" cy="8.5" r="1.4"/>',
 'clock': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 'x': '<path d="M6 6l12 12M18 6 6 18"/>',
 'copy': '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
 'ext': '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
 'info': '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.8v.4"/>',
 'swap': '<path d="M7 4 3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/>',
 'pin': '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21Z"/><circle cx="12" cy="9.5" r="2.5"/>',
 'msg': '<path d="M4 5h16v11H9l-5 4Z"/>', 'mail': '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
 'phone': '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
 'share': '<path d="M12 3v13M7 8l5-5 5 5"/><path d="M5 13v6a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-6"/>',
 'layers': '<path d="m12 3 9 5-9 5-9-5Z"/><path d="m3 13 9 5 9-5"/>',
 'bus': '<rect x="4" y="3" width="16" height="14" rx="3"/><path d="M4 10h16M8 20v-3M16 20v-3"/>',
 'water': '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11Z"/>',
 'lock': '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
 'map': '<path d="m9 4-6 2.5v13.5l6-2.5 6 2.5 6-2.5V4l-6 2.5Z"/><path d="M9 4v13.5M15 6.5V20"/>',
}
def icon(name, size=20, color='currentColor', sw=2):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="flex: none; display: block">{ICONS[name]}</svg>')

def bars(level_name, size=14):
    col, _, n = TIER[level_name]
    hs = [0.45, 0.7, 1.0]; w = size*0.24; g = size*0.14
    rects = ''.join(f'<rect x="{i*(w+g):.1f}" y="{size*(1-h):.1f}" width="{w:.1f}" height="{size*h:.1f}" rx="1.2" fill="{col if i < n else LINE2}"/>' for i, h in enumerate(hs))
    W_ = 3*w+2*g
    return f'<svg width="{W_:.0f}" height="{size}" viewBox="0 0 {W_:.1f} {size}" aria-hidden="true" style="flex: none; display: block">{rects}</svg>'

def page(title, w, h, body, bg=BG):
    """Design-canvas wrapper (kept for reference). The web app uses ui.shell.document instead."""
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;700;800&amp;family=Inter:wght@400;500;600;700&amp;display=swap" rel="stylesheet">
<style>
body{{margin:0}}
a{{color:{TEAL}}}a:hover{{color:#1E5556}}
</style>
</helmet>
<div style="width: {w}px; min-height: {h}px; box-sizing: border-box; background: {bg}; font-family: {BODY}; color: {INK}; position: relative; overflow: hidden; font-feature-settings: 'tnum' 1, 'cv11' 1">
{body}
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{{"$preview":{{"width":{w},"height":{h}}}}}'>
class Component extends DCLogic {{
renderVals() {{
return {{}};
}}
}}
</script>
</body>
</html>
'''

# ---------- small components
def chip(text, ic=None, active=False, close=False, count=None, pad='0 14px', h=40):
    bg = FOREST if active else SURF; fg = '#FFFFFF' if active else INK; bd = FOREST if active else LINE2
    inner = (icon(ic, 18, fg) if ic else '') + f'<span>{text}</span>'
    if count is not None:
        inner += f'<span style="min-width: 20px; height: 20px; border-radius: 10px; background: {"#FFFFFF" if active else SUNK}; color: {FOREST if active else INK2}; font-size: 12px; font-weight: 700; display: inline-flex; align-items: center; justify-content: center; padding: 0 6px; box-sizing: border-box">{count}</span>'
    if close: inner += icon('x', 16, fg)
    return (f'<button type="button" style="height: {h}px; padding: {pad}; border-radius: 999px; border: 1.5px solid {bd}; background: {bg}; color: {fg}; '
            f'font: 600 14px {BODY}; display: inline-flex; align-items: center; gap: 8px; white-space: nowrap; cursor: pointer; flex: none">{inner}</button>')

def pill(text, kind='open', ic=None, size=13):
    m = {'open': (SAGE_BG, SAGE_INK), 'low': (OCHRE_BG, OCHRE_INK), 'info': (SKY_BG, SKY_INK), 'neutral': (SUNK, INK2), 'dark': ('rgba(29,36,27,0.78)', '#FFFFFF'), 'white': ('#FFFFFF', INK)}
    bg, fg = m[kind]
    dot = '' if ic else f'<span style="width: 7px; height: 7px; border-radius: 4px; background: {fg}; flex: none"></span>'
    ic_ = icon(ic, size+2, fg, 2.2) if ic else ''
    return (f'<span style="display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 999px; background: {bg}; color: {fg}; '
            f'font: 600 {size}px/1.2 {BODY}; white-space: nowrap">{dot}{ic_}{text}</span>')

def diff_badge(level, note=None, size=13):
    col, ink, n = TIER[level]
    s = f'<span style="display: inline-flex; align-items: center; gap: 7px; font: 700 {size}px/1.2 {BODY}; color: {ink}">{bars(level, size+1)}{level}</span>'
    if note: s += f'<span style="font: 500 {size}px/1.2 {BODY}; color: {INK3}">{note}</span>'
    return f'<span style="display: inline-flex; align-items: center; gap: 8px">{s}</span>'

def stat(label, value, unit='', sub=None, big=False):
    fs = 22 if big else 17
    u = f'<span style="font: 600 {12 if not big else 13}px {BODY}; color: {INK2}; margin-left: 3px">{unit}</span>' if unit else ''
    s = f'<div style="font: 700 {fs}px/1.1 {HEAD}; color: {INK}; letter-spacing: -0.01em">{value}{u}</div>'
    sb = f'<div style="font: 500 12px/1.3 {BODY}; color: {INK3}; margin-top: 2px">{sub}</div>' if sub else ''
    return f'<div style="display: flex; flex-direction: column; gap: 4px; min-width: 0"><div style="font: 600 11px/1.2 {BODY}; color: {INK3}; text-transform: uppercase; letter-spacing: 0.06em">{label}</div>{s}{sb}</div>'

def btn(text, kind='primary', ic=None, h=52, grow=True, href=None):
    if kind == 'primary': st = f'background: {FOREST}; color: #FFFFFF; border: none'
    elif kind == 'secondary': st = f'background: {SURF}; color: {FOREST}; border: 1.5px solid {FOREST}'
    else: st = f'background: transparent; color: {TEAL}; border: none'
    inner = (icon(ic, 20, 'currentColor') if ic else '') + f'<span>{text}</span>'
    css = (f'height: {h}px; padding: 0 20px; border-radius: 14px; {st}; font: 700 16px {BODY}; display: inline-flex; align-items: center; '
           f'justify-content: center; gap: 10px; cursor: pointer; box-sizing: border-box; text-decoration: none; {"flex: 1 1 0; width: 100%" if grow else "flex: none"}')
    if href: return f'<a href="{href}" style="{css}">{inner}</a>'
    return f'<button type="button" style="{css}">{inner}</button>'

def icon_btn(ic, label, bg=SURF, fg=INK, size=44, bd=LINE2, href=None, badge=None):
    b = f'<span style="position: absolute; top: -3px; right: -3px; min-width: 18px; height: 18px; border-radius: 9px; background: {OCHRE_INK}; color: #fff; font: 700 11px/18px {BODY}; text-align: center; padding: 0 4px; box-sizing: border-box">{badge}</span>' if badge else ''
    css = f'position: relative; width: {size}px; height: {size}px; border-radius: {size//2}px; background: {bg}; color: {fg}; border: 1.5px solid {bd}; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex: none; box-sizing: border-box; text-decoration: none'
    if href: return f'<a href="{href}" aria-label="{label}" style="{css}">{icon(ic, 20, fg)}{b}</a>'
    return f'<button type="button" aria-label="{label}" style="{css}">{icon(ic, 20, fg)}{b}</button>'

def stepper(label, value, sub=None, w='100%'):
    return f'''<div style="display: flex; flex-direction: column; gap: 8px; min-width: 0; width: {w}">
<div style="font: 600 13px {BODY}; color: {INK2}">{label}</div>
<div style="height: 48px; border: 1.5px solid {LINE2}; border-radius: 14px; display: flex; align-items: center; justify-content: space-between; padding: 0 2px; background: {SURF}">
<button type="button" aria-label="Fewer" style="width: 44px; height: 44px; border: none; background: transparent; color: {INK}; display: inline-flex; align-items: center; justify-content: center; cursor: pointer">{icon('minus', 18)}</button>
<span style="font: 700 16px {BODY}">{value}</span>
<button type="button" aria-label="More" style="width: 44px; height: 44px; border: none; background: transparent; color: {INK}; display: inline-flex; align-items: center; justify-content: center; cursor: pointer">{icon('plus', 18)}</button>
</div>{f'<div style="font: 500 12px/1.35 {BODY}; color: {INK3}">{sub}</div>' if sub else ''}</div>'''

def segmented(options, selected, counts=None, show_bars=True):
    cells = []
    for o in options:
        on = o == selected
        c = f'<span style="font: 600 12px {BODY}; color: {INK2 if not on else INK3}">{counts[o]} trips</span>' if counts else ''
        b = bars(o, 13) if show_bars else ''
        cells.append(f'<button type="button" aria-pressed="{"true" if on else "false"}" style="flex: 1 1 0; min-width: 0; height: 60px; border-radius: 12px; border: {"1.5px solid " + FOREST if on else "1.5px solid transparent"}; background: {SURF if on else "transparent"}; box-shadow: {"0 1px 2px rgba(29,36,27,0.08)" if on else "none"}; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; cursor: pointer; padding: 0"><span style="display: inline-flex; align-items: center; gap: 6px; font: 700 14px {BODY}; color: {INK}">{b}{o}</span>{c}</button>')
    return f'<div style="display: flex; gap: 4px; padding: 4px; background: {SUNK}; border-radius: 16px">{"".join(cells)}</div>'

def card(inner, pad=16, extra=''):
    return f'<div style="background: {SURF}; border: 1px solid {LINE}; border-radius: 20px; padding: {pad}px; box-shadow: 0 1px 2px rgba(29,36,27,0.05), 0 6px 20px -12px rgba(91,65,52,0.18); {extra}">{inner}</div>'

def h2(t, sub=None, right=''):
    s = f'<div style="font: 500 13px/1.4 {BODY}; color: {INK3}; margin-top: 4px">{sub}</div>' if sub else ''
    return f'<div style="display: flex; align-items: flex-end; justify-content: space-between; gap: 12px"><div><h2 style="margin: 0; font: 700 20px/1.2 {HEAD}; letter-spacing: -0.01em">{t}</h2>{s}</div>{right}</div>'

def camp_chain(codes, size=13, color=INK):
    parts = []
    for i, c in enumerate(codes):
        if i: parts.append(icon('chev-r', 14, INK3))
        parts.append(f'<span style="display: inline-flex; align-items: center; gap: 5px; white-space: nowrap">{icon("tent", 14, FOREST, 2)}{NAMES[c]}</span>')
    return f'<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 6px 6px; font: 600 {size}px/1.3 {BODY}; color: {color}">{"".join(parts)}</div>'

def legend_row(compact=False, arrows=True, landmarks=False):
    fs = 12
    tent = pin_svg_inline(18)
    th = th_svg_inline(16)
    arrow = f'<svg width="18" height="18" viewBox="0 0 22 22" aria-hidden="true" style="flex:none;display:block"><circle cx="11" cy="11" r="9" fill="#fff" stroke="{DAY[0]}" stroke-width="2"/><path d="M8.5 7 13 11 8.5 15" fill="none" stroke="{DAY[0]}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    it = lambda g, t: f'<span style="display: inline-flex; align-items: center; gap: 6px; font: 600 {fs}px {BODY}; color: {INK2}; white-space: nowrap">{g}{t}</span>'
    return (f'<div style="display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center">{it(tent, "Campsite (night #)")}{it(th, "Trailhead")}'
            + (it(arrow, "Direction") if arrows else '') + (it(lm_svg_inline(16), "Sight to see") if landmarks else '') + '</div>')

def pin_svg_inline(size=18, fill=FOREST, n=None):
    return (f'<svg width="{size}" height="{size*1.2:.0f}" viewBox="-15 -37 30 38" aria-hidden="true" style="flex:none;display:block">{pin_shape(fill, n)}</svg>')

def th_svg_inline(size=16):
    return f'<svg width="{size}" height="{size}" viewBox="-13 -13 26 26" aria-hidden="true" style="flex:none;display:block">{th_shape()}</svg>'

# ---------- map primitives (drawn in screen px, placed with translate/scale)
TENT_PATH = 'M-6.4 -15.5 L0 -27 L6.4 -15.5 Z M-2 -15.5 L0 -19.6 L2 -15.5'
def pin_shape(fill=FOREST, n=None, hollow=False):
    body = 'M0 0 C-3 -5 -13 -11 -13 -21.5 A13 13 0 1 1 13 -21.5 C13 -11 3 -5 0 0 Z'
    f = '#FFFFFF' if hollow else fill; st = INK3 if hollow else '#FFFFFF'; tc = INK3 if hollow else '#FFFFFF'
    s = (f'<path d="{body}" fill="{f}" stroke="{st}" stroke-width="2.4" stroke-linejoin="round"/>'
         f'<path d="{TENT_PATH}" fill="none" stroke="{tc}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
    if n is not None:
        s += (f'<circle cx="11" cy="-32" r="8" fill="#FFFFFF" stroke="{fill}" stroke-width="2"/>'
              f'<text x="11" y="-28.2" text-anchor="middle" font-family="Inter, sans-serif" font-size="10.5" font-weight="800" fill="{fill}">{n}</text>')
    return s

def th_shape():
    return (f'<rect x="-11" y="-11" width="22" height="22" rx="6" fill="#FFFFFF" stroke="{INK}" stroke-width="2.4"/>'
            f'<path d="M-4.2 6.5 V-6.5 M-4.2 -6 H5 L3 -2.6 L5 0.8 H-4.2" fill="none" stroke="{INK}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')

LM_GLYPH = {   # landmark kinds -> a tiny icon path (24-unit box)
 'viewpoint': '<circle cx="12" cy="12" r="3.2"/><path d="M2.5 12s3.6-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.6 6.5-9.5 6.5S2.5 12 2.5 12Z"/>',
 'waterfall': '<path d="M6 3v9c0 4 2.5 8 6 8s6-4 6-8V3"/><path d="M10 7v8M14 7v8"/>',
 'spring': '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11Z"/>',
 'creek': '<path d="M3 8c3-2 6 2 9 0s6-2 9 0M3 14c3-2 6 2 9 0s6-2 9 0"/>',
 'rapid': '<path d="M3 9c2-2 4-2 6 0s4 2 6 0 4-2 6 0M3 15c2-2 4-2 6 0s4 2 6 0 4-2 6 0"/>',
 'bridge': '<path d="M3 15h18M5 15V9M19 15V9M5 9c4 4 10 4 14 0"/>',
 'historic': '<path d="M4 20h16M6 20V10l6-5 6 5v10M10 20v-5h4v5"/>',
 'landmark': '<path d="m12 3 2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.4 6.7 19.4l1.2-6L3.4 9.3l6-.7Z"/>',
}

def lm_shape(kind):
    g = LM_GLYPH.get(kind, LM_GLYPH['landmark'])
    return (f'<circle r="10" fill="{OCHRE_INK}" stroke="#FFFFFF" stroke-width="2"/>'
            f'<g transform="translate(-6.5 -6.5) scale(0.54)" fill="none" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">{g}</g>')

def lm_svg_inline(size=16, kind='viewpoint'):
    return f'<svg width="{size}" height="{size}" viewBox="-12 -12 24 24" aria-hidden="true" style="flex:none;display:block">{lm_shape(kind)}</svg>'

class Map:
    """A map viewport on the NPS Backcountry Use Area map: tiles of the map behind vector routes / pins (screen px).
    Coordinates are level-0 pixels of the NPS map (10200 x 6600)."""
    MAX_SCALE = 1.0                      # never blow the map up past its own detail
    def __init__(self, w, h, bbox=None, center=None, cw=None, pad=60):
        self.w, self.h = w, h
        if bbox:
            x0, y0, x1, y1 = bbox
            x0 -= pad; y0 -= pad; x1 += pad; y1 += pad
            cw_, ch_ = x1-x0, y1-y0
            if cw_ < w/self.MAX_SCALE:
                x0 -= (w/self.MAX_SCALE - cw_)/2; cw_ = w/self.MAX_SCALE
            if ch_ < h/self.MAX_SCALE:
                y0 -= (h/self.MAX_SCALE - ch_)/2; ch_ = h/self.MAX_SCALE
            if cw_/ch_ > w/h: ch2 = cw_*h/w; y0 -= (ch2-ch_)/2; ch_ = ch2
            else: cw2 = ch_*w/h; x0 -= (cw2-cw_)/2; cw_ = cw2
            self.x0, self.y0, self.cw, self.ch = x0, y0, cw_, ch_
        elif center:
            cw_ = cw or w
            self.cw, self.ch = cw_, cw_*h/w
            self.x0, self.y0 = center[0]-self.cw/2, center[1]-self.ch/2
        self.s = w/self.cw
        self.layers = []
    def k(self): return 1/self.s
    def at(self, x, y, inner):
        return f'<g transform="translate({x:.1f} {y:.1f}) scale({self.k():.4f})">{inner}</g>'
    def route(self, pts, color, width=4.5, arrows=True, every=110):
        if len(pts) < 2:
            return
        d = M.smooth_path(pts)
        self.layers.append(f'<path d="{d}" fill="none" stroke="#FFFFFF" stroke-width="{(width+3.5)*self.k():.2f}" stroke-linecap="round" stroke-linejoin="round" opacity="0.95"/>'
                           f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width*self.k():.2f}" stroke-linecap="round" stroke-linejoin="round"/>')
        if arrows:
            out = []; acc = 0; nxt = every*0.5*self.k(); step = every*self.k()
            for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
                L = math.hypot(x2-x1, y2-y1)
                while L > 0 and acc+L >= nxt:
                    t = (nxt-acc)/L; x = x1+(x2-x1)*t; y = y1+(y2-y1)*t
                    ang = math.degrees(math.atan2(y2-y1, x2-x1))
                    out.append(f'<g transform="translate({x:.1f} {y:.1f}) scale({self.k():.4f}) rotate({ang:.0f})"><circle r="8" fill="#FFFFFF" stroke="{color}" stroke-width="2"/><path d="M-2.4 -3.6 L2.6 0 L-2.4 3.6" fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></g>')
                    nxt += step
                acc += L
            self.arrows = getattr(self, 'arrows', []) + out
    def pin(self, code, n=None, fill=FOREST, hollow=False, scale=1.0):
        x, y = P(code)
        sx, sy = (x - self.x0) * self.s, (y - self.y0) * self.s
        self._take((sx - 14 * scale, sy - 42 * scale, 34 * scale, 42 * scale))
        self.pins = getattr(self, 'pins', []) + [f'<g transform="translate({x:.1f} {y:.1f}) scale({self.k()*scale:.4f})">{pin_shape(fill, n, hollow)}</g>']
    def th(self, code, scale=1.0):
        x, y = P(code)
        sx, sy = (x - self.x0) * self.s, (y - self.y0) * self.s
        self._take((sx - 12 * scale, sy - 12 * scale, 24 * scale, 24 * scale))
        self.pins = getattr(self, 'pins', []) + [f'<g transform="translate({x:.1f} {y:.1f}) scale({self.k()*scale:.4f})">{th_shape()}</g>']
    def _free(self, r):
        """Screen rect (x, y, w, h) is clear of labels already placed (and of the map edge)."""
        x, y, w, h = r
        if x < 2 or y < 2 or x + w > self.w - 2 or y + h > self.h - 2:
            return False
        for a, b, c, d in getattr(self, 'taken', []):
            if x < a + c and a < x + w and y < b + d and b < y + h:
                return False
        return True
    def _take(self, r):
        self.taken = getattr(self, 'taken', []) + [r]
    def landmark(self, lm, label=False, fs=10.5, scale=1.0):
        x, y = lm['xy']
        g = f'<g transform="translate({x:.1f} {y:.1f}) scale({self.k()*scale:.4f})">{lm_shape(lm.get("kind"))}'
        if label:
            sx, sy = (x - self.x0) * self.s, (y - self.y0) * self.s
            r = (sx + 12, sy - fs, len(lm['name']) * fs * 0.6 + 6, fs + 6)
            if self._free(r):
                self._take(r)
            else:
                label = False
        if label:
            g += (f'<text x="14" y="4" font-family="Inter, sans-serif" font-size="{fs}" font-weight="700" fill="{INK}" '
                  f'stroke="rgba(255,253,248,0.92)" stroke-width="3.2" paint-order="stroke">{escape_xml(lm["name"])}</text>')
        self.marks = getattr(self, 'marks', []) + [g + '</g>']
    def inside(self, x, y, margin=0):
        return (self.x0 - margin <= x <= self.x0 + self.cw + margin) and (self.y0 - margin <= y <= self.y0 + self.ch + margin)
    def label(self, code, title, sub=None, dx=16, dy=-22, anchor='start', dark=False, fs=12):
        x, y = P(code)
        tw = max(len(title)*fs*0.58, len(sub or '')*(fs-1.5)*0.56) + 16
        hgt = 22 if not sub else 36
        rx = dx if anchor == 'start' else dx - tw
        sx, sy = (x - self.x0) * self.s, (y - self.y0) * self.s
        self._take((sx + rx, sy + dy - hgt / 2, tw, hgt))
        bg = 'rgba(29,36,27,0.86)' if dark else 'rgba(255,253,248,0.96)'
        c1 = '#FFFFFF' if dark else INK; c2 = '#E8EEDC' if dark else INK2
        t = (f'<rect x="{rx:.1f}" y="{dy-hgt/2:.1f}" width="{tw:.1f}" height="{hgt}" rx="8" fill="{bg}" stroke="{LINE2 if not dark else "none"}" stroke-width="1"/>'
             f'<text x="{rx+8:.1f}" y="{dy-hgt/2+ (15 if not sub else 15):.1f}" font-family="Inter, sans-serif" font-size="{fs}" font-weight="700" fill="{c1}">{escape_xml(title)}</text>')
        if sub: t += f'<text x="{rx+8:.1f}" y="{dy-hgt/2+29:.1f}" font-family="Inter, sans-serif" font-size="{fs-1.5}" font-weight="500" fill="{c2}">{escape_xml(sub)}</text>'
        self.labels = getattr(self, 'labels', []) + [f'<g transform="translate({x:.1f} {y:.1f}) scale({self.k():.4f})">{t}</g>']
    def tiles(self):
        """<img> tiles of TREKK's relief map (scripts/build_relief.py) covering the viewport, at the level that suits the zoom (2x for retina)."""
        meta = map_meta()
        tile = meta.get('tile', 512)
        levels = meta.get('levels', [[10200, 6600]])
        want = 1/(2*self.s)                          # level-0 px per device px on a 2x screen
        L = 0
        while L + 1 < len(levels) and 2**(L+1) <= want:
            L += 1
        f = 2**L                                     # level-0 px per level-L px
        span = tile*f
        x_lo, y_lo = max(0, int(self.x0 // span)), max(0, int(self.y0 // span))
        nx, ny = -(-levels[L][0]//tile), -(-levels[L][1]//tile)
        x_hi, y_hi = min(nx-1, int((self.x0+self.cw) // span)), min(ny-1, int((self.y0+self.ch) // span))
        out = []
        size = span*self.s
        for ty in range(y_lo, y_hi+1):
            for tx in range(x_lo, x_hi+1):
                left, top = (tx*span - self.x0)*self.s, (ty*span - self.y0)*self.s
                out.append(f'<img src="{TILE_URL.format(level=L, x=tx, y=ty)}" alt="" style="position: absolute; left: {left:.1f}px; top: {top:.1f}px; width: {size+0.6:.1f}px; height: {size+0.6:.1f}px; max-width: none; display: block">')
        return ''.join(out)
    def html(self, aria, radius=0, overlay=''):
        svg = (f'<svg viewBox="{self.x0:.1f} {self.y0:.1f} {self.cw:.1f} {self.ch:.1f}" width="{self.w}" height="{self.h}" role="img" aria-label="{aria}" '
               f'style="position: absolute; left: 0; top: 0; display: block">{"".join(self.layers)}{"".join(getattr(self, "arrows", []))}{"".join(getattr(self, "marks", []))}{"".join(getattr(self, "pins", []))}{"".join(getattr(self, "labels", []))}</svg>')
        return (f'<div style="position: relative; width: {self.w}px; height: {self.h}px; overflow: hidden; border-radius: {radius}px; background: #F2EFE6; flex: none">{self.tiles()}{svg}{overlay}</div>')

def escape_xml(t):
    return str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')

def bbox_of(codes, extra_pts=()):
    pts = [P(c) for c in codes] + list(extra_pts)
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))

def plan_points(plan):
    """One list of map points per hiking day (layover days: just the camp)."""
    out = []
    for d in plan.days:
        out.append([P(d.b)] if d.layover and has(d.b) else day_points(d))
    return out

def trip_map(w, h, plan, pad=70, arrows=True, arrows_every=120, width=4.5, radius=0, overlay='', aria='Route map', label_cfg=None, nums=True):
    days = plan_points(plan)
    allp = [p for d in days for p in d]
    xs = [p[0] for p in allp]; ys = [p[1] for p in allp]
    m = Map(w, h, bbox=(min(xs), min(ys), max(xs), max(ys)), pad=pad)
    for i, d in enumerate(days): m.route(d, DAY[i % len(DAY)], width=width, arrows=arrows, every=arrows_every)
    m.th(plan.start)
    if plan.end != plan.start: m.th(plan.end)
    for i, c in enumerate(plan.camps): m.pin(c, n=(i+1) if nums else None)
    if label_cfg:
        for args in label_cfg: m.label(*args[0], **args[1])
    return m.html(aria, radius, overlay)
