"""The route builder screen (after Search): a full-screen map you build your trip on.

Server renders the frame (header, sheet, config); trekk/static/builder.js draws the map (Leaflet over TREKK's
relief tiles) and talks to /api/build for every tap."""
import json
from html import escape

from .. import engine as E
from .. import knowledge as K
from .geo import LOC, map_meta
from .art import CARD_SH as SH
from .kit import BODY, DAY, FOREST, HEAD, ICONS, INK, INK2, INK3, LINE, LINE2, SAGE_BG, SUNK, SURF, TEAL, icon as ic
from .search_pages import U, when_value
from .shell import document

CSS = f"""
html,body{{height:100%;overflow:hidden;background:#E7E1D5}}
.t-app{{min-height:0!important;height:100vh;height:100dvh;padding-top:0!important;overflow:hidden}}
.b-app{{position:relative;width:100%;height:100%;overflow:hidden;font-family:{BODY};color:{INK}}}
#b-map{{position:absolute;inset:0;background:#F4F1E8}}
.leaflet-container{{font-family:{BODY};background:#F4F1E8}}
.leaflet-top.leaflet-right{{top:calc(env(safe-area-inset-top) + 158px)}}
.leaflet-control-zoom{{border:none!important;box-shadow:0 2px 10px rgba(40,30,20,.16)!important;border-radius:14px!important;overflow:hidden;margin-right:12px!important}}
.leaflet-control-zoom a{{width:38px!important;height:38px!important;line-height:38px!important;font:600 20px {BODY}!important;color:{INK}!important;background:{SURF}!important}}
.b-top{{position:absolute;left:0;right:0;top:0;z-index:600;padding:calc(env(safe-area-inset-top) + 10px) 12px 0;pointer-events:none}}
.b-top>*{{pointer-events:auto}}
.b-barrow{{display:flex;gap:8px;align-items:center}}
.b-btn{{width:42px;height:42px;border-radius:21px;background:{SURF};display:inline-flex;align-items:center;justify-content:center;flex:none;{SH};border:none;cursor:pointer;text-decoration:none}}
.b-pill{{flex:1 1 auto;min-width:0;height:42px;border-radius:21px;background:{SURF};display:flex;align-items:center;gap:8px;padding:0 14px;{SH};text-decoration:none;color:{INK};font:700 13.5px {BODY}}}
.b-pill span{{flex:1 1 auto;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
#b-head{{margin-top:8px;background:{SURF};border-radius:18px;padding:12px 12px 10px;{SH}}}
.b-ht{{display:flex;align-items:baseline;justify-content:space-between;gap:8px;padding:0 4px}}
.b-ht h1{{margin:0;font:800 17px {HEAD};letter-spacing:-.01em;white-space:nowrap}}
.b-ht span{{font:600 12px {BODY};color:{INK2};white-space:nowrap;display:inline-flex;align-items:center;gap:3px}}
.b-steps{{display:flex;align-items:flex-start;margin-top:10px}}
.b-bar{{flex:1 1 0;height:2px;background:{LINE2};margin-top:13px;min-width:6px}}
.b-st{{flex:none;display:flex;flex-direction:column;align-items:center;gap:4px;background:none;border:none;padding:0;cursor:pointer;width:52px;font-family:{BODY}}}
.b-st[disabled]{{cursor:default}}
.b-dot{{width:26px;height:26px;border-radius:13px;box-sizing:border-box;border:1.6px solid {LINE2};background:#fff;color:{INK3};display:inline-flex;align-items:center;justify-content:center;font:700 12px {BODY}}}
.b-dot b{{font:800 12px {HEAD}}}
.b-st.done .b-dot{{background:{FOREST};border-color:{FOREST};color:#fff}}
.b-st.cur .b-dot{{border:2.2px solid {FOREST};color:{FOREST};box-shadow:0 0 0 3px {SAGE_BG}}}
.b-sl{{font:600 10.5px {BODY};color:{INK3};max-width:56px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.b-st.done .b-sl,.b-st.cur .b-sl{{color:{INK};font-weight:700}}
#b-legend{{position:absolute;left:12px;z-index:550;bottom:calc(var(--sheet,260px) + 10px);display:flex;gap:10px;padding:6px 11px;border-radius:14px;background:rgba(255,253,248,.95);{SH};font:600 11.5px {BODY}}}
#b-legend span{{display:inline-flex;align-items:center;gap:5px}}
#b-legend i{{width:9px;height:9px;border-radius:5px;display:inline-block}}
.b-sheet{{position:absolute;left:0;right:0;bottom:0;z-index:700;background:{SURF};border-radius:22px 22px 0 0;box-shadow:0 -6px 24px rgba(40,30,20,.14);
  max-height:46%;display:flex;flex-direction:column;padding-bottom:env(safe-area-inset-bottom)}}
.b-sheet.tall{{max-height:64%}}
.b-grab{{width:40px;height:5px;border-radius:3px;background:{LINE2};margin:8px auto 2px;flex:none}}
#b-body{{overflow-y:auto;-webkit-overflow-scrolling:touch;padding:8px 16px 18px}}
.b-app.busy #b-body{{opacity:.55;transition:opacity .2s}}
#b-body h2{{margin:2px 0 0;font:800 19px/1.2 {HEAD};letter-spacing:-.01em}}
.b-sub{{margin:3px 0 8px;font:500 13px/1.4 {BODY};color:{INK2}}}
.b-hint{{margin:10px 0 0;font:500 12.5px/1.4 {BODY};color:{INK3};text-align:center}}
.b-note{{margin:6px 0 10px;font:500 13px/1.45 {BODY};color:{INK2};background:{SUNK};border-radius:12px;padding:10px 12px}}
.b-cap{{margin:14px 0 2px;font:700 11px {BODY};letter-spacing:.06em;text-transform:uppercase;color:{INK3}}}
.b-row,.b-fix{{display:flex;align-items:center;gap:12px;padding:11px 0;border-top:1px solid #EFEAE0}}
.b-cap+.b-row,.b-sub+.b-row{{border-top:none}}
.b-fix{{border:1px solid {LINE};border-radius:16px;padding:11px 12px;margin-top:8px}}
.b-ft{{width:38px;height:38px;border-radius:12px;background:{SUNK};display:inline-flex;align-items:center;justify-content:center;flex:none}}
.b-rt{{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;gap:1px}}
.b-rt b{{font:700 14.5px {BODY};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.b-rt span{{font:500 12.5px {BODY};color:{INK2};display:flex;align-items:center;gap:4px}}
.b-letter{{width:24px;height:24px;border-radius:12px;background:{INK};color:#fff;font:800 12px {HEAD};display:inline-flex;align-items:center;justify-content:center;border:2px solid #fff;box-sizing:border-box;box-shadow:0 1px 4px rgba(0,0,0,.25)}}
.b-letter.sm{{flex:none;box-shadow:none;border:none}}
.b-use{{flex:none;height:34px;padding:0 16px;border-radius:17px;border:none;background:{SAGE_BG};color:{FOREST};font:700 13.5px {BODY};cursor:pointer}}
.b-link{{display:block;text-align:center;margin-top:10px;font:700 14px {BODY};color:{TEAL};text-decoration:none}}
.b-cta{{display:flex;align-items:center;justify-content:center;gap:6px;width:100%;height:50px;margin-top:12px;border-radius:25px;border:none;background:{FOREST};color:#fff;font:700 16px {BODY};cursor:pointer;text-decoration:none;box-sizing:border-box}}
.b-ghost{{display:block;width:100%;margin-top:8px;padding:8px;border:none;background:none;font:700 14px {BODY};color:{TEAL};cursor:pointer}}
.b-more{{display:flex;align-items:center;justify-content:center;gap:6px;width:100%;margin-top:10px;padding:6px;border:none;background:none;font:700 13.5px {BODY};color:{TEAL};cursor:pointer;text-decoration:none}}
.b-moreb{{margin-top:4px;border-top:1px solid #EFEAE0;padding-top:6px}}
.b-moreb p{{margin:6px 0;font:500 13px/1.45 {BODY};color:{INK2};display:flex;gap:8px;align-items:flex-start}}
.b-moreb svg{{flex:none;margin-top:2px}}
.b-pt{{display:flex;align-items:center;justify-content:space-between;gap:8px}}
.b-chip{{display:inline-flex;align-items:center;gap:4px;height:26px;padding:0 10px;border-radius:13px;font:700 12px {BODY};white-space:nowrap;flex:none}}
.b-chip.grey{{background:{SUNK};color:{INK3}}}
.b-stats{{display:flex;flex-wrap:wrap;gap:6px 16px;margin:2px 0 4px;font:700 14px {BODY}}}
.b-stats span{{display:inline-flex;align-items:center;gap:5px}}
.b-w{{color:#1F5F7E}}
.b-warn{{display:flex;gap:10px;align-items:flex-start;margin:8px 0 2px;padding:12px;border-radius:14px;background:#F9E3D9;color:#6B2A12;font:500 13px/1.45 {BODY}}}
.b-warn b{{display:block;font:700 14px {BODY};color:#9C3B1B;margin-bottom:2px}}
.b-warn svg{{flex:none;margin-top:1px}}
.b-search{{display:flex;align-items:center;gap:8px;height:44px;padding:0 12px;border-radius:22px;background:{SUNK};margin-top:2px}}
.b-search input{{flex:1 1 auto;min-width:0;border:none;background:transparent;outline:none;font:500 16px {BODY};color:{INK};-webkit-appearance:none}}
.b-x{{border:none;background:none;padding:4px;cursor:pointer;display:inline-flex}}
.b-crow{{display:flex;width:100%;align-items:center;gap:10px;padding:10px 0;border:none;border-top:1px solid #EFEAE0;background:none;text-align:left;cursor:pointer;font-family:{BODY};color:{INK}}}
.b-cap+.b-crow{{border-top:none}}
.b-crow.faded{{opacity:.55}}
.b-sdot{{width:9px;height:9px;border-radius:5px;flex:none}}
.b-mi{{font:800 14px {HEAD};flex:none}}
.b-none,.b-load{{padding:14px 2px;font:500 13.5px/1.45 {BODY};color:{INK2}}}
.b-day{{display:flex;align-items:center;gap:10px;padding:9px 0;border-top:1px solid #EFEAE0;font:500 14px {BODY}}}
.b-day b{{flex:1 1 auto;font:700 14px {BODY}}}
.b-day span:last-child{{font:800 14px {HEAD}}}
.b-dc{{width:50px;height:22px;border-radius:11px;color:#fff;font:700 11px {BODY};display:inline-flex;align-items:center;justify-content:center;flex:none}}
.b-avail{{display:flex;gap:10px;align-items:center;margin:8px 0 10px;padding:12px;border-radius:16px;font:500 12.5px/1.4 {BODY};color:{INK2}}}
.b-avail.ok{{background:{SAGE_BG};border:1px solid #CFDDB8}}
.b-avail.warn{{background:#F7E8D6;border:1px solid #EBCFAE}}
.b-avail.later{{background:#E2EEF5;border:1px solid #C5DCEA}}
.b-avail svg{{flex:none}}
.b-later{{display:flex;gap:8px;align-items:flex-start;margin:8px 0 0;padding:10px 12px;border-radius:12px;background:#E2EEF5;font:500 13px/1.45 {BODY};color:#1F4F69}}
.b-later svg{{flex:none;margin-top:1px}}
.b-out{{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;height:46px;margin-top:10px;border-radius:23px;border:1.5px solid {LINE2};background:{SURF};font:700 14.5px {BODY};color:{INK};cursor:pointer}}
.b-fine{{margin:6px 0 0;font:500 12px/1.4 {BODY};color:{INK3};text-align:center}}
.b-nt{{flex:1 1 auto;min-width:0;display:flex;flex-direction:column}}
.b-nt b{{font:700 14px {BODY};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.b-nt em{{font:500 12px {BODY};color:{INK2};font-style:normal}}
.b-day .b-chip{{height:24px;font-size:11.5px}}
.b-date.later em{{color:#1F5F7E}}
.b-avail b{{display:block;font:700 15px {BODY};color:{INK}}}
.b-ok{{width:30px;height:30px;border-radius:15px;background:#2F6B1E;display:inline-flex;align-items:center;justify-content:center;flex:none}}
.b-dates{{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:6px}}
.b-date{{text-align:left;padding:10px 12px;border-radius:14px;border:1.5px solid {LINE};background:#fff;cursor:pointer;display:flex;flex-direction:column;gap:1px;font-family:{BODY};color:{INK}}}
.b-date span{{font:600 11.5px {BODY};color:{INK3}}}
.b-date b{{font:800 15px {HEAD}}}
.b-date em{{font:700 11.5px {BODY};color:#3F7A28;font-style:normal}}
.b-date.on{{border:2px solid {FOREST};background:{SAGE_BG}}}
.b-ic{{background:none;border:none}}
.b-ic svg{{display:block;filter:drop-shadow(0 1px 2px rgba(0,0,0,.25))}}
.b-z1{{z-index:100!important}}.b-z2{{z-index:300!important}}.b-z3{{z-index:600!important}}.b-z4{{z-index:800!important}}
.b-fade{{opacity:.45}}
.b-far{{display:block;width:10px;height:10px;border-radius:5px;background:#C9C3B8;border:1.5px solid #fff;box-sizing:border-box}}
.b-lbl{{position:absolute;left:calc(100% + 4px);top:50%;transform:translateY(-50%);white-space:nowrap;font:700 12px {BODY};color:{INK};
  text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff,0 0 2px #fff;pointer-events:none}}
.b-lbl.on{{font-weight:800;font-size:12.5px}}
.b-lbl.far{{color:{INK3};font-weight:600}}
.b-num{{position:absolute;right:-6px;top:-4px;min-width:17px;height:17px;border-radius:9px;background:{INK};color:#fff;font:800 10.5px {HEAD};display:flex;align-items:center;justify-content:center;border:1.6px solid #fff;box-sizing:border-box}}
.b-halo{{position:absolute;left:50%;top:50%;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:23px;background:rgba(194,122,53,.28)}}
"""


def builder_page(q, net, B, results_n=None):
    loc = LOC()
    meta = map_meta()
    camps = [dict(c=c, n=net.places[c]["name"], x=round(loc[c][0], 1), y=round(loc[c][1], 1)) for c in B.camps]
    ths = [dict(c=t, n=net.trailheads[t]["name"], s=B.short(t), el=net.trailheads[t].get("elevation_ft"),
                x=round(loc[t][0], 1), y=round(loc[t][1], 1)) for t in B.ths]
    access = {t: (K.access_for(t) or {}).get("short", "") for t in B.ths}
    params = q.params()
    qs = "&".join(f"{k}={v}" for k, v in params.items())
    cfg = dict(
        q=qs, api="/api/build", results=U("/results", q).replace("&amp;", "&"), trip="/trip", book="/book",
        edit=U("/when", q).replace("&amp;", "&"), camps=camps, ths=ths, access=access,
        zones={z: f"{a}: {b}" for z, (a, b) in K.EXPERIENCE.items()},
        icons={k: ICONS[k] for k in ("check", "chev-r", "chev-d", "search", "x", "lock", "water", "route", "cal", "tent",
                                     "bell", "info", "pin", "users", "clock")},
        day=DAY, tiles="/static/map/relief/{l}/{x}_{y}.jpg", tile=meta.get("tile", 512), size=meta["levels"][0],
        center=[5600, 4900], main=list(E.MVP_TRAILHEADS), maxDay=int(E.MAX_DAY_MILES), when=when_value(q, compact=True),
        qstart=q.start or "",
    )
    back = U("/who", q)
    cfg_json = json.dumps(cfg).replace("</", "<\\/")
    body = (f'<div id="b-app" class="b-app"><div id="b-map" role="application" aria-label="Map: tap a trailhead or camp"></div>'
            f'<div class="b-top"><div class="b-barrow"><a id="b-back" class="b-btn" href="{back}" aria-label="Back">{ic("chev-l", 20, INK, 2.4)}</a>'
            f'<a id="b-pill" class="b-pill" href="{U("/when", q)}">{ic("cal", 17, INK)}<span id="b-pill-t">…</span>{ic("chev-d", 16, INK2, 2.2)}</a></div>'
            f'<div id="b-head"></div></div>'
            f'<div id="b-legend" style="display:none"><span><i style="background:#3F7A28"></i>Open</span><span><i style="background:#D99A1E"></i>Few left</span>'
            f'<span><i style="background:#9B978F"></i>Full</span><span id="b-lg-later" style="display:none"><i style="background:#3D7FA6"></i>Opens later</span><span><i style="background:#D3CEC4"></i>Too far</span></div>'
            f'<div id="b-sheet" class="b-sheet"><div class="b-grab"></div><div id="b-body"><div class="b-load">Loading the map…</div></div></div></div>'
            f'<script id="b-cfg" type="application/json">{cfg_json}</script>'
            f'<script src="/static/vendor/leaflet/leaflet.js"></script><script src="/static/builder.js?v=4"></script>'
            # keep the legend just above the sheet
            '<script>(function(){var s=document.getElementById("b-sheet"),a=document.getElementById("b-app");'
            'new ResizeObserver(function(){a.style.setProperty("--sheet",s.offsetHeight+"px")}).observe(s);})();</script>')
    head = f'<link rel="stylesheet" href="/static/vendor/leaflet/leaflet.css"><style>{CSS}</style>'
    return document("TREKK · Build your trip", body, "", head=head)
