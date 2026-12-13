"""The HTML document every screen is served in.

The wireframes are drawn on a 390 x 844 iPhone frame. On a phone the page uses
`<meta name="viewport" content="width=390">`, so iOS scales the 390 px design to the exact width of
any iPhone (SE to Pro Max) and every screen looks like the wireframe. Footers are pinned to the
bottom of the screen above the home indicator (safe area). On a desktop browser the 390 px column
is centred.
"""
from html import escape

from .kit import BG, BODY, FOREST, INK, LINE2, SAGE_BG, SURF, TEAL

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;700;800&amp;family=Inter:wght@400;500;600;700&amp;display=swap" rel="stylesheet">')

CSS = f"""
html,body{{margin:0;padding:0}}
html{{background:#E7E1D5;-webkit-text-size-adjust:100%;text-size-adjust:100%}}
body{{min-height:100vh;min-height:100dvh}}
a{{color:{TEAL}}}a:hover{{color:#1E5556}}
a,button,label{{-webkit-tap-highlight-color:rgba(20,76,20,0.08)}}
*:focus-visible{{outline:3px solid {TEAL};outline-offset:2px}}
.t-app{{position:relative;width:390px;margin:0 auto;min-height:100vh;min-height:100dvh;background:{BG};
  font-family:{BODY};color:{INK};font-feature-settings:'tnum' 1,'cv11' 1;overflow-x:hidden;
  padding-top:env(safe-area-inset-top);box-sizing:border-box}}
.t-foot{{position:fixed!important;top:auto!important;bottom:0!important;left:50%!important;right:auto!important;
  width:390px;transform:translateX(-50%);z-index:20;box-sizing:border-box;height:auto!important;
  padding-bottom:calc(18px + env(safe-area-inset-bottom))!important}}
.t-pad{{height:calc(90px + env(safe-area-inset-bottom))}}
.t-sr{{position:absolute!important;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);border:0}}
.t-sw{{display:inline-flex;flex:none;cursor:pointer}}
.t-track{{width:48px;height:30px;border-radius:15px;padding:3px;box-sizing:border-box;background:{LINE2};display:inline-flex;justify-content:flex-start;transition:background .15s}}
.t-knob{{width:24px;height:24px;border-radius:12px;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.2)}}
.t-sw input:checked+.t-track{{background:{FOREST};justify-content:flex-end}}
.t-sw input:focus-visible+.t-track{{outline:3px solid {TEAL};outline-offset:2px}}
.t-choice{{display:flex;gap:12px;align-items:flex-start;padding:14px;border-radius:18px;border:1.5px solid {LINE2};background:{SURF};cursor:pointer;box-sizing:border-box;width:100%}}
.t-choice:has(input:checked){{border:2px solid {FOREST};background:{SAGE_BG}}}
.t-dot{{width:22px;height:22px;border-radius:11px;box-sizing:border-box;border:2px solid {LINE2};background:#fff;flex:none;margin-top:1px}}
.t-choice input:checked~.t-dot{{border:7px solid {FOREST}}}
.t-box{{width:22px;height:22px;border-radius:6px;box-sizing:border-box;border:2px solid {LINE2};background:#fff;flex:none;margin-top:1px}}
.t-choice input:checked~.t-box{{background:{FOREST} url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='m6 12.5 4 4 8-9' fill='none' stroke='white' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/16px no-repeat;border-color:{FOREST}}}
.t-err{{margin:-4px 16px 12px 50px;font:600 12.5px/1.4 {BODY};color:#9C0006}}
.t-toast{{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(100px + env(safe-area-inset-bottom));background:rgba(29,36,27,.92);color:#fff;
  font:600 14px {BODY};padding:10px 16px;border-radius:12px;z-index:50;opacity:0;transition:opacity .2s;pointer-events:none}}
.t-toast.on{{opacity:1}}
input,button{{font-family:inherit}}
input[type=tel],input[type=email],input[type=text]{{font-size:16px!important}}
.t-sg{{display:flex;align-items:center;gap:12px;padding:9px 2px;text-decoration:none;color:{INK};border-top:1px solid #EFEAE0}}
.t-sg:first-child{{border-top:none}}
.t-sg-k{{flex:none;min-width:64px;height:24px;padding:0 8px;box-sizing:border-box;border-radius:12px;background:#EFEAE0;color:#5B4134;font:700 11px {BODY};display:inline-flex;align-items:center;justify-content:center;text-transform:uppercase;letter-spacing:.04em}}
.t-sg-t{{display:flex;flex-direction:column;gap:1px;min-width:0}}
.t-sg-t b{{font:700 15px {BODY};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.t-sg-t span{{font:500 12.5px {BODY};color:#5B4134;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}

/* computers: a panel on the left (the search's trail, or your trip's map) and the page in a wide column on the right.
   Pages without that panel stay the 390 px column. Phones (viewport width=390) never see this. */
.t-aside{{display:none}}
.t-dq{{display:none}}
@media (min-width:1000px){{
  :root{{--aw:min(38vw,600px);--cw:min(760px,calc(100vw - var(--aw) - 96px))}}
  html:has(.t-aside){{background:#F6F3EC}}
  .t-aside{{display:block;position:fixed;left:0;top:0;bottom:0;width:var(--aw);background:#EDE7DB;overflow:hidden;box-sizing:border-box;z-index:30}}
  .t-app.has-aside{{width:var(--cw);margin:0 0 0 calc(var(--aw) + (100vw - var(--aw) - var(--cw)) / 2);background:transparent}}
  .t-app.has-aside .t-backdrop{{display:none}}
  .t-app.has-aside ~ .t-foot{{left:calc(var(--aw) + (100vw - var(--aw)) / 2)!important;width:var(--cw)!important}}
  .has-aside .t-hdr,.has-aside .t-row,.has-aside .t-ph,.has-aside .t-hero,.has-aside .t-ttl{{display:none!important}}
  .has-aside .t-dq{{display:block}}
  .has-aside .t-qcard{{background:none!important;box-shadow:none!important;padding:0!important;gap:24px!important}}
  .has-aside .t-q-main{{min-height:calc(100vh - 100px)!important;padding:48px 0 24px!important}}
  .has-aside #t-sugg-list:has(>.t-opt){{display:grid!important;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:0!important}}
  .has-aside .t-opt{{position:relative;flex-direction:column;align-items:flex-start!important;gap:14px!important;padding:20px!important;border-radius:20px;background:#FFFDF8!important;border:1.5px solid #E3DCCF!important;box-sizing:border-box}}
  .has-aside .t-opt.t-on{{background:#E8EEDC!important;border:2px solid #2F5E1D!important}}
  .has-aside .t-opt.t-off{{background:#F1EDE5!important;border:1.5px dashed #D5CCBC!important}}
  .has-aside .t-opt>:nth-child(3){{position:absolute;top:14px;right:14px}}
  .has-aside .t-months{{grid-template-columns:repeat(6,minmax(0,1fr))!important}}
  .has-aside .t-cal{{max-width:520px}}
  .has-aside .t-first{{padding-top:40px!important}}
  .t-app.has-aside ~ .t-qf{{background:#F6F3EC!important;border-top:1px solid #E3DCCF!important;padding-left:0!important;padding-right:0!important}}
}}
.t-opt.t-off{{cursor:default!important;opacity:.62}}
.t-opt.t-off:hover{{transform:none}}
.t-sg-none{{padding:10px 2px;font:500 13.5px/1.45 {BODY};color:#5B4134}}
"""

JS = """
(function(){
  function toast(t){var e=document.getElementById('t-toast');if(!e)return;e.textContent=t;e.classList.add('on');
    clearTimeout(e._t);e._t=setTimeout(function(){e.classList.remove('on')},1600);}
  document.addEventListener('click',function(ev){
    var c=ev.target.closest('[data-copy]');
    if(c){ev.preventDefault();var v=c.getAttribute('data-copy');
      (navigator.clipboard?navigator.clipboard.writeText(v):Promise.reject()).then(function(){toast('Copied')},function(){
        var t=document.createElement('textarea');t.value=v;document.body.appendChild(t);t.select();
        try{document.execCommand('copy');toast('Copied')}catch(e){}document.body.removeChild(t);});return;}
    var so=ev.target.closest('[data-soon]');
    if(so){ev.preventDefault();toast(so.getAttribute('data-soon')||'Coming soon');return;}
    var s=ev.target.closest('[data-share]');
    if(s){ev.preventDefault();var url=s.getAttribute('data-share')||location.href;var title=s.getAttribute('data-title')||document.title;
      if(navigator.share){navigator.share({title:title,url:url}).catch(function(){});}
      else if(navigator.clipboard){navigator.clipboard.writeText(url).then(function(){toast('Link copied')});}
      return;}
  });
  // Where: type-ahead. Suggestions ship with the page as JSON; rows are re-drawn as you type (no round trips).
  var box=document.querySelector('[data-suggest]');
  var data=document.getElementById('t-sugg');
  if(box&&data){
    var items=JSON.parse(data.textContent),list=document.getElementById('t-sugg-list'),tpl=list?list.innerHTML:'';
    function norm(t){return (t||'').toLowerCase().replace(/[^a-z0-9 ]+/g,' ').replace(/\\s+/g,' ').trim();}
    function row(it){return '<a href="'+it.h+'" class="t-sg"><span class="t-sg-k">'+it.k+'</span><span class="t-sg-t"><b>'+it.t+'</b><span>'+it.s+'</span></span></a>';}
    box.addEventListener('input',function(){
      var v=norm(box.value);
      if(!v){list.innerHTML=tpl;return;}
      var ws=v.split(' '),hits=[];
      for(var i=0;i<items.length;i++){var w=items[i].w,ok=true;for(var j=0;j<ws.length;j++){if((' '+w).indexOf(' '+ws[j])<0){ok=false;break;}}
        if(ok){hits.push(items[i]);}}
      hits.sort(function(a,b){var sa=a.w.indexOf(v)===0?0:1,sb=b.w.indexOf(v)===0?0:1;return sa-sb||a.o-b.o;});
      list.innerHTML=hits.length?hits.slice(0,8).map(row).join(''):'<div class="t-sg-none">No matches. Try a trail, trailhead or campsite name.</div>';
    });
  }
})();
"""


def document(title, body, foot="", app_style="", head="", app_class=""):
    """A full HTML page. body = the screen's content; foot = its pinned bottom bar (or ''); head = extra <head> tags."""
    pad = '<div class="t-pad"></div>' if foot else ''
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=390, viewport-fit=cover">
<meta name="theme-color" content="{BG}">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="format-detection" content="telephone=no">
<title>{escape(title)}</title>
<link rel="icon" href="/static/icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/static/icon.png">
{FONTS}
<style>{CSS}</style>
{head}
</head>
<body>
<div class="t-app {app_class}" style="{app_style}">
{body}
{pad}
</div>
{foot}
<div id="t-toast" class="t-toast" role="status" aria-live="polite"></div>
<script>{JS}</script>
</body>
</html>
"""


def with_aside(html, aside):
    """Put a computer-screen side panel on a page (hidden on phones)."""
    if not aside or '<div class="t-app ' not in html:
        return html
    return html.replace('<div class="t-app ', f'<aside class="t-aside" aria-label="Your trip">{aside}</aside>\n<div class="t-app has-aside ', 1)
