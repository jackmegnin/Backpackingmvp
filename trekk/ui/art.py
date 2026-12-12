"""Brand art shared by the screens: logo, blurred canyon backdrop, card shadow and the extra icons."""
import random

from .kit import FOREST, HEAD, ICONS, SKY

CARD_SH = 'box-shadow: 0 1px 2px rgba(29,36,27,0.06), 0 10px 28px -10px rgba(91,65,52,0.28)'

EXTRA = {
    'compass': '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2.2 4.8-4.8 2.2 2.2-4.8Z"/>',
    'canyon': '<path d="M2 20h20"/><path d="M3 20v-6h4v-4h5v3h3V9h4v5h2v6"/>',
    'boot': '<path d="M7 3h5v7l6 2.5a3 3 0 0 1 2 2.8V18H4V5a2 2 0 0 1 2-2Z"/><path d="M4 15h16M9 10h3"/>',
}
ICONS.update(EXTRA)
ICONS['moon'] = '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z"/>'


def logo():
    mark = (f'<svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true" style="display:block;flex:none">'
            f'<rect width="26" height="26" rx="8" fill="{FOREST}"/><path d="M4.5 19.5 10.5 9l3.5 5.5 2.2-3.2 5.3 8.2Z" fill="#E8EEDC"/>'
            f'<path d="M4 21.5h18" stroke="{SKY}" stroke-width="1.6" stroke-linecap="round"/></svg>')
    return f'<div style="display: flex; align-items: center; gap: 9px">{mark}<span style="font: 800 18px {HEAD}; letter-spacing: 0.22em; color: {FOREST}">TREKK</span></div>'


def canyon_art(w=390, h=262):
    def ridge(base, seed, hmin, hmax, gmin=6, gmax=40):
        rr = random.Random(seed); x = -30; pts = [(-30, h), (-30, base)]
        while x < w + 30:
            x += rr.uniform(gmin, gmax); pts.append((x, base - rr.uniform(0, 5)))
            hg = rr.uniform(hmin, hmax); sl = rr.uniform(9, 20); top = rr.uniform(22, 80)
            pts += [(x + sl*0.45, base - hg*0.5), (x + sl*0.75, base - hg*0.56), (x + sl, base - hg), (x + sl + top, base - hg),
                    (x + sl*1.25 + top, base - hg*0.62), (x + sl*1.6 + top, base - hg*0.57), (x + 2*sl + top, base)]
            x += 2*sl + top
        pts.append((w + 30, h))
        return 'M' + ' L'.join(f'{p:.1f} {q:.1f}' for p, q in pts) + ' Z'
    layers = [('#E4DCD0', ridge(178, 11, 26, 52)), ('#D2B8A2', ridge(198, 12, 22, 44)), ('#B3846B', ridge(218, 13, 16, 34)),
              ('#8E6450', ridge(236, 14, 10, 22, 20, 60)), ('#758E4F', ridge(250, 15, 4, 10, 4, 14)), ('#144C14', f'M0 {h-6} L{w} {h-9} L{w} {h} L0 {h} Z')]
    body = f'<rect width="{w}" height="{h}" fill="#DCEBF2"/><circle cx="326" cy="140" r="24" fill="#F6F3EC"/>' + ''.join(f'<path d="{d}" fill="{c}"/>' for c, d in layers)
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true" style="display: block; position: absolute; left: 0; top: 0">{body}</svg>'


_BACKDROP = None


def backdrop():
    global _BACKDROP
    if _BACKDROP is None:
        art = canyon_art(390, 262).replace('width="390" height="262" viewBox="0 0 390 262"', 'width="390" height="900" viewBox="60 40 270 222" preserveAspectRatio="xMidYMax slice"')
        art = art.replace('style="display: block; position: absolute; left: 0; top: 0"', 'style="display: block; position: absolute; left: -30px; top: -30px; width: 450px; height: 960px; filter: blur(22px)"')
        _BACKDROP = (f'<div aria-hidden="true" class="t-backdrop" style="position: absolute; inset: 0; overflow: hidden">{art}'
                     f'<div style="position: absolute; inset: 0; background: rgba(246,243,236,0.58)"></div></div>')
    return _BACKDROP
