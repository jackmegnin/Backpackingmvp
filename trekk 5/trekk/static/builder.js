/* TREKK route builder: build a trip one night at a time on the map.
   Tap a trailhead to start, tap camps for each night, tap a trailhead to finish. The line always follows the
   trail network (the server snaps every leg to the trails; no freehand drawing, because permits are booked
   by camp). Pins show the night you are picking, coloured by availability for your group.
   State lives in the URL (bs, bc, be, bt, bw, bx) so Back, reload and sharing work. */
(function () {
  'use strict';
  var C = JSON.parse(document.getElementById('b-cfg').textContent);
  var DAY = C.day, $ = function (id) { return document.getElementById(id); };
  var app = $('b-app'), head = $('b-head'), body = $('b-body'), sheet = $('b-sheet'), legend = $('b-legend');
  var PINS = {};                    // code -> {c, n, x, y, k: 'camp'|'th', ...}
  C.camps.forEach(function (p) { p.k = 'camp'; PINS[p.c] = p; });
  C.ths.forEach(function (p) { p.k = 'th'; PINS[p.c] = p; });

  // ------------------------------------------------------------------ state (in the URL)
  var P = new URLSearchParams(location.search);
  var S = {
    s: P.get('bs') || '', c: (P.get('bc') || '').split(',').filter(Boolean), e: P.get('be') || '',
    t: P.get('bt') || '', w: (P.get('bw') || '').split(',').filter(Boolean).map(Number), x: P.get('bx') === '1'
  };
  if (!S.s && C.qstart) S.s = C.qstart;
  var D = null;                     // last server state
  var sel = null;                   // selected pin code
  var leg = null;                   // preview leg for the selected pin
  var ui = { search: false, query: '', more: false, dates: false, pick: null };
  function qs(extra) {
    var p = new URLSearchParams(C.q);
    if (S.s) p.set('bs', S.s);
    if (S.c.length) p.set('bc', S.c.join(','));
    if (S.e) p.set('be', S.e);
    if (S.t) p.set('bt', S.t);
    if (S.w.length) p.set('bw', S.w.join(','));
    if (S.x) p.set('bx', '1');
    if (extra) Object.keys(extra).forEach(function (k) { p.set(k, extra[k]); });
    return p.toString();
  }

  // ------------------------------------------------------------------ helpers
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  function dd(iso) { var a = iso.split('-'); return new Date(+a[0], +a[1] - 1, +a[2]); }
  function addD(iso, n) { var d = dd(iso); d.setDate(d.getDate() + n); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function fmt(iso) { var d = dd(iso); return WD[d.getDay()] + ' ' + MON[d.getMonth()] + ' ' + d.getDate(); }
  function wd(iso) { return WD[dd(iso).getDay()]; }
  function range(a, b) {
    var x = dd(a), y = dd(b);
    return x.getMonth() === y.getMonth() ? MON[x.getMonth()] + ' ' + x.getDate() + '–' + y.getDate()
      : MON[x.getMonth()] + ' ' + x.getDate() + ' – ' + MON[y.getMonth()] + ' ' + y.getDate();
  }
  function esc(t) { return String(t == null ? '' : t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function plural(n, w) { return n + ' ' + w + (n === 1 ? '' : 's'); }
  function mi(m) { return (Math.round(m * 10) / 10).toString(); }
  function ic(name, size, color, sw) {
    return '<svg width="' + (size || 18) + '" height="' + (size || 18) + '" viewBox="0 0 24 24" fill="none" stroke="' + (color || 'currentColor') +
      '" stroke-width="' + (sw || 2) + '" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + C.icons[name] + '</svg>';
  }
  var STATUS = {
    open: ['Open', '#3F7A28'], few: ['Few left', '#C98A16'], full: ['Full', '#8D8A84'], closed: ['Closed', '#8D8A84'],
    walkup: ['Walk-up only', '#8D8A84'], unreleased: ['Not released yet', '#8D8A84'], far: ['Too far', '#B9B3A8'],
    later: ['Opens later', '#3D7FA6']
  };
  function isOk(c) { return c.status === 'open' || c.status === 'few' || c.status === 'later'; }
  function statusText(c) {
    if (c.status === 'later') return (c.opens || 'Opens later') + ' · plan it now';
    if (c.status === 'open' || c.status === 'few') {
      if (!D.exact) return 'Open · ' + plural(c.starts, 'start date');
      return (c.status === 'few' ? 'Few left · ' : 'Open · ') + plural(c.spots, 'site') + ' left';
    }
    if (c.status === 'closed' && c.closed) return 'Closed · ' + c.closed;
    return STATUS[c.status][0] + (c.status === 'full' && D.date ? ' on ' + wd(D.date) : '');
  }
  function chip(c) {
    if (c.status === 'later') return '<span class="b-chip" style="background:#E2EEF5;color:#1F5F7E">' + ic('clock', 14, '#1F5F7E', 2.4) + esc(c.opens || 'Opens later') + '</span>';
    var ok = c.status === 'open' || c.status === 'few', col = ok ? (c.status === 'few' ? '#8A5A0B' : '#2F5E1D') : '#6E6257';
    var bg = ok ? (c.status === 'few' ? '#FBEFD6' : '#E8EEDC') : '#EFEAE0';
    var t = ok ? (c.status === 'few' ? 'Few left' : 'Open') + (D.exact ? ' · ' + plural(c.spots, 'site') + ' left' : '')
      : (STATUS[c.status][0] + (c.status === 'full' && D.date ? ' on ' + wd(D.date) : ''));
    return '<span class="b-chip" style="background:' + bg + ';color:' + col + '">' + (ok ? ic('check', 14, col, 3) : '') + esc(t) + '</span>';
  }

  // ------------------------------------------------------------------ map
  var W0 = C.size[0], H0 = C.size[1];
  var map = L.map('b-map', {
    crs: L.CRS.Simple, minZoom: -4, maxZoom: 1.5, zoomSnap: 0.25, zoomDelta: 0.5, attributionControl: false,
    zoomControl: false, tap: true, bounceAtZoomLimits: false
  });
  var Tiles = L.TileLayer.extend({ getTileUrl: function (c) { return C.tiles.replace('{l}', -c.z).replace('{x}', c.x).replace('{y}', c.y); } });
  new Tiles('', { tileSize: C.tile, minZoom: -4, maxZoom: 1.5, minNativeZoom: -3, maxNativeZoom: 0, noWrap: true, bounds: [[-H0, 0], [0, W0]], keepBuffer: 4 }).addTo(map);
  L.control.zoom({ position: 'topright' }).addTo(map);
  var ll = function (p) { return [-p[1], p[0]]; };
  var lines = L.layerGroup().addTo(map), pinsL = L.layerGroup().addTo(map), top = L.layerGroup().addTo(map);
  map.setView(ll(C.center), -2);

  function icon(html, w, h, ax, ay, cls) {
    return L.divIcon({ className: 'b-ic ' + (cls || ''), html: html, iconSize: [w, h], iconAnchor: [ax, ay] });
  }
  function label(text, cls) { return '<span class="b-lbl ' + (cls || '') + '">' + esc(text) + '</span>'; }
  var CHECK = '<path d="m6.5 12.5 3.6 3.6 7.4-8" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>';
  var BANG = '<path d="M12 6.5v7" stroke="#fff" stroke-width="3" stroke-linecap="round"/><circle cx="12" cy="17.6" r="1.7" fill="#fff"/>';
  var XX = '<path d="M8 8l8 8M16 8l-8 8" stroke="#fff" stroke-width="2.8" stroke-linecap="round"/>';
  var CLOCK = '<circle cx="12" cy="12" r="5.6" fill="none" stroke="#fff" stroke-width="2"/><path d="M12 9.2V12l1.9 1.4" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/>';
  function campIcon(c, on, named) {
    var st = c.status, sz = on ? 30 : 24;
    if (st === 'far') return icon('<span class="b-far"></span>' + (named ? label(c.name, 'far') : ''), 10, 10, 5, 5, 'b-z1');
    var fill = { open: '#3F7A28', few: '#D99A1E', full: '#9B978F', closed: '#9B978F', walkup: '#B6B1A7', unreleased: '#B6B1A7', later: '#3D7FA6' }[st];
    var glyph = st === 'open' ? CHECK : st === 'few' ? BANG : (st === 'full' || st === 'closed') ? XX : st === 'later' ? CLOCK : '';
    var ring = on ? '<circle cx="12" cy="12" r="11.5" fill="none" stroke="rgba(194,122,53,.55)" stroke-width="3"/>' : '';
    var svg = '<svg width="' + sz + '" height="' + sz + '" viewBox="-1 -1 26 26">' + ring + '<circle cx="12" cy="12" r="10" fill="' + fill +
      '" stroke="#fff" stroke-width="2.2"/>' + glyph + '</svg>';
    return icon(svg + (named || on ? label(c.name, on ? 'on' : '') : ''), sz, sz, sz / 2, sz / 2, on ? 'b-z3' : 'b-z2');
  }
  function nightIcon(n, color, name) {
    var svg = '<svg width="34" height="42" viewBox="-17 -40 34 42"><path d="M0 0 C-4 -9 -15 -14 -15 -25 A15 15 0 1 1 15 -25 C15 -14 4 -9 0 0Z" fill="' + color +
      '" stroke="#fff" stroke-width="2.4"/><path d="M-7 -19 L0 -32 L7 -19Z M-2.3 -19 L0 -23.5 L2.3 -19" fill="none" stroke="#fff" stroke-width="2.2" stroke-linejoin="round"/></svg>' +
      '<b class="b-num">' + n + '</b>';
    return icon(svg + (name ? label(name, 'on') : ''), 34, 42, 17, 40, 'b-z4');
  }
  function thIcon(p, on, named, faded) {
    var sz = on ? 30 : (map.getZoom() < -2.6 ? 18 : 24);
    var svg = '<svg width="' + sz + '" height="' + sz + '" viewBox="0 0 24 24"><rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#fff" stroke="#1D241B" stroke-width="2.6"/>' +
      '<path d="M9 18V6.5h4.2a3.4 3.4 0 0 1 0 6.8H9" fill="none" stroke="#1D241B" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    var halo = on ? '<span class="b-halo"></span>' : '';
    return icon(halo + svg + (named || on ? label(p.s || p.n, on ? 'on' : '') : ''), sz, sz, sz / 2, sz / 2, (on ? 'b-z4' : 'b-z2') + (faded ? ' b-fade' : ''));
  }
  function letterIcon(L_) { return icon('<span class="b-letter">' + L_ + '</span>', 24, 24, 12, 12, 'b-z3'); }

  function drawLine(path, color, opt) {
    opt = opt || {};
    if (!path || path.length < 2) return;
    var pts = path.map(ll);
    if (opt.dotted) {
      L.polyline(pts, { color: '#fff', weight: 7, opacity: 0.9, lineCap: 'round', interactive: false }).addTo(lines);
      L.polyline(pts, { color: '#1D241B', weight: 4, dashArray: '1 9', lineCap: 'round', interactive: false }).addTo(lines);
      return;
    }
    L.polyline(pts, { color: '#fff', weight: opt.w ? opt.w + 4 : 9, opacity: 0.95, lineCap: 'round', lineJoin: 'round', interactive: false }).addTo(lines);
    L.polyline(pts, { color: color, weight: opt.w || 5, opacity: opt.preview ? 0.85 : 1, dashArray: opt.preview ? '10 8' : null, lineCap: 'round', lineJoin: 'round', interactive: false }).addTo(lines);
  }
  function mid(path) { return path[Math.floor(path.length / 2)]; }

  var targets = [];                  // tappable pins this render: {c, x, y}
  var placed = [];                   // label boxes already on screen (container px)
  function room(p, text, w0) {       // can a label for pin p go right of it without covering another label?
    var pt = map.latLngToContainerPoint(ll([p.x, p.y])), w = text.length * 6.8 + 6, r = [pt.x + (w0 || 12), pt.y - 9, w, 18];
    for (var i = 0; i < placed.length; i++) { var q = placed[i];
      if (r[0] < q[0] + q[2] && q[0] < r[0] + r[2] && r[1] < q[1] + q[3] && q[1] < r[1] + r[3]) return false; }
    placed.push(r); return true;
  }
  function render() {
    lines.clearLayers(); pinsL.clearLayers(); top.clearLayers(); targets = []; placed = [];
    if (!D) return;
    var mode = D.mode, nightOn = {};
    if (sel && PINS[sel]) room(PINS[sel], PINS[sel].s || PINS[sel].n, 16);
    D.stops.forEach(function (s, i) { if (s.night && i === D.stops.length - 1 && PINS[s.code]) room(PINS[s.code], s.short, 18); });
    D.stops.forEach(function (s, i) { drawLine(s.path, DAY[i % DAY.length]); if (s.night) nightOn[s.code] = s.night; });
    if (leg && leg.path && sel) drawLine(leg.path, DAY[D.stops.length % DAY.length], { preview: true });
    var named = {};
    (D.suggestions || []).forEach(function (g) {
      if (mode === 'done' || (sel && leg)) return;            // previewing a camp: just its line
      drawLine(g.path, null, { dotted: true });
      g.stops.forEach(function (c) { named[c] = 1; });
      var end = PINS[g.end], m = g.path.length ? g.path[g.path.length - 1] : null;
      if (mode === 'start') m = mid(g.path);
      if (m) L.marker(ll(m), { icon: letterIcon(g.letter), interactive: false }).addTo(top);
    });
    // trailheads
    var fin = {}; (D.finishes || []).forEach(function (f) { fin[f.code] = f; });
    C.ths.forEach(function (p) {
      var isStart = p.c === D.start, isEnd = p.c === D.end, on = p.c === sel;
      var faded = false, show = true;
      if (mode === 'night' || mode === 'finish') { var f = fin[p.c]; faded = !isStart && (!f || f.status === 'far'); if (mode === 'finish' && !f && !isStart) show = false; }
      if (mode === 'done') show = isStart || isEnd;
      if (!show) return;
      var nm = (named[p.c] || isStart || isEnd || (mode === 'finish' && fin[p.c] && fin[p.c].status === 'ok')) && p.c !== sel && room(p, p.s || p.n);
      L.marker(ll([p.x, p.y]), { icon: thIcon(p, on || (mode === 'start' && isStart), nm, faded && !on), keyboard: false }).addTo(pinsL).on('click', function () { pick(p.c); });
      targets.push(p);
    });
    // camps for the night you're picking
    if (mode === 'night' || mode === 'finish') {
      (D.candidates || []).forEach(function (c) {
        if (nightOn[c.code] && !c.layover) return;
        if (mode === 'finish' && c.code !== sel) return;
        var p = PINS[c.code]; if (!p || c.layover) return;
        var nm = named[c.code] && c.code !== sel && room(p, c.name);
        L.marker(ll([p.x, p.y]), { icon: campIcon(c, c.code === sel, nm), keyboard: false }).addTo(pinsL).on('click', function () { pick(c.code); });
        targets.push(p);
      });
    }
    // your nights
    D.stops.forEach(function (s, i) {
      if (!s.night) return;
      if (i > 0 && D.stops[i - 1].code === s.code) return;      // layover: one pin
      var p = PINS[s.code]; if (!p) return;
      var mk = L.marker(ll([p.x, p.y]), { icon: nightIcon(s.night, DAY[i % DAY.length], mode === 'done' ? null : (i === D.stops.length - 1 ? s.short : null)), keyboard: false }).addTo(top);
      var rest = (D.candidates || []).some(function (c) { return c.code === s.code && c.layover; });
      mk.on('click', function () { if (s.code === D.here && mode === 'night' && rest) pick(s.code); });
      if (s.code === D.here && mode === 'night' && rest) targets.push(p);
    });
  }
  map.on('zoomend', function () { render(); });
  map.on('click', function (e) {                      // tap near a pin = tap the pin (snap)
    var cp = map.latLngToContainerPoint(e.latlng), best = null, bd = 44;
    targets.forEach(function (p) {
      var q = map.latLngToContainerPoint(ll([p.x, p.y])), d = Math.hypot(q.x - cp.x, q.y - cp.y);
      if (d < bd) { bd = d; best = p; }
    });
    if (best) pick(best.c); else if (sel) { sel = null; leg = null; render(); renderSheet(); }
  });

  function fit(pts, maxZ) {
    if (!pts.length) return;
    var b = L.latLngBounds(pts.map(ll));
    var topPad = head.getBoundingClientRect().bottom + 16, bot = sheet.offsetHeight + (legend.offsetHeight || 0) + 18;
    var z = map.getBoundsZoom(b, false, L.point(56, topPad + bot));
    z = Math.max(map.getMinZoom(), Math.min(maxZ == null ? -0.5 : maxZ, Math.floor(z * 4) / 4));
    var c = map.project(b.getCenter(), z).add([0, (bot - topPad) / 2]);
    map.setView(map.unproject(c, z), z, { animate: true });
  }
  function frame() {
    if (!D) return;
    var pts = [];
    D.stops.forEach(function (s) { pts = pts.concat(s.path.length ? s.path : []); });
    if (D.mode === 'start') {
      (D.suggestions || []).forEach(function (g) { pts = pts.concat(g.path); });
      if (!pts.length) C.ths.forEach(function (p) { if (C.main.indexOf(p.c) >= 0) pts.push([p.x, p.y]); });
    } else if (D.mode === 'night' || D.mode === 'finish') {
      var h = PINS[D.here]; if (h) pts.push([h.x, h.y]);
      (D.candidates || []).forEach(function (c) { if (isOk(c) && PINS[c.code]) pts.push([PINS[c.code].x, PINS[c.code].y]); });
      (D.suggestions || []).forEach(function (g) { pts = pts.concat(g.path); });
      (D.finishes || []).forEach(function (f) { if (f.status === 'ok') pts.push([PINS[f.code].x, PINS[f.code].y]); });
    }
    fit(pts);
  }

  // ------------------------------------------------------------------ header + stepper
  function stepper() {
    var n = Math.max(D.nmin, D.camps.length + (D.mode === 'night' ? 1 : 0)), items = [];
    if (D.nmax === D.nmin) n = D.nmax;
    items.push({ k: 'th', label: D.start ? (PINS[D.start].s || 'Start') : 'Start', done: !!D.start, cur: D.mode === 'start', i: 0 });
    for (var i = 0; i < n; i++) {
      var c = D.camps[i], date = D.exact ? addD(D.exact, i) : null;
      items.push({ k: 'n', n: i + 1, label: c ? (D.stops[i] ? D.stops[i].short : c) : (date ? wd(date) : 'Night ' + (i + 1)),
        done: !!c, cur: D.mode === 'night' && i === D.camps.length, i: i + 1 });
    }
    items.push({ k: 'th', label: D.end ? (PINS[D.end].s || 'Finish') : 'Finish', done: !!D.end, cur: D.mode === 'finish', i: -1 });
    return '<div class="b-steps">' + items.map(function (it) {
      var dot = it.k === 'th' ? '<b>P</b>' : (it.done ? ic('check', 15, '#fff', 3) : '<b>' + it.n + '</b>');
      var cls = 'b-st' + (it.done ? ' done' : '') + (it.cur ? ' cur' : '');
      return '<button type="button" class="' + cls + '" data-step="' + it.i + '"' + (it.done ? '' : ' disabled') + '><span class="b-dot">' + dot + '</span><span class="b-sl">' + esc(it.label) + '</span></button>';
    }).join('<span class="b-bar"></span>') + '</div>';
  }
  function renderHead() {
    var t = '', r = '';
    var last = D.stops.length ? D.stops[D.stops.length - 1] : null;
    var lastDay = last && !last.layover ? 'Day ' + last.day + ' · ' + mi(last.miles) + ' mi ' + ic('check', 13, '#3F7A28', 3) : (last ? 'Day ' + last.day + ' · rest ' + ic('check', 13, '#3F7A28', 3) : '');
    if (D.mode === 'start') { t = 'Pick where to start'; r = 'Tap a trailhead'; }
    else if (D.mode === 'night') { t = 'Night ' + D.night + (D.date ? ' · ' + fmt(D.date) : ''); r = lastDay || 'Tap a camp'; }
    else if (D.mode === 'finish') { t = 'Hike out' + (D.date ? ' · ' + fmt(D.date) : ''); r = lastDay || 'Tap a trailhead'; }
    else { var rv = D.review || {}; t = 'Your route'; r = (rv.miles != null ? mi(rv.miles) + ' mi · ' + rv.difficulty : ''); }
    var pill = (D.exact ? range(D.exact, addD(D.exact, D.nmax)) : C.when) + ' · ' + (D.nmin === D.nmax ? plural(D.nmax, 'night') : D.nmin + '–' + D.nmax + ' nights') + ' · ' + plural(D.group, 'person').replace('persons', 'people');
    $('b-pill-t').textContent = pill;
    head.innerHTML = '<div class="b-ht"><h1>' + esc(t) + '</h1><span>' + r + '</span></div>' + stepper();
  }

  // ------------------------------------------------------------------ bottom sheet
  function row(letter, title, sub, btn, attrs) {
    return '<div class="b-row">' + (letter ? '<span class="b-letter sm">' + letter + '</span>' : '') +
      '<span class="b-rt"><b>' + esc(title) + '</b><span>' + sub + '</span></span>' +
      (btn ? '<button type="button" class="b-use" ' + attrs + '>' + btn + '</button>' : '') + '</div>';
  }
  function suggRows(list) {
    return list.map(function (g, i) { return row(g.letter, g.title, esc(g.sub), 'Use', 'data-sugg="' + i + '"'); }).join('');
  }
  function searchBox() {
    return '<label class="b-search">' + ic('search', 18, '#6E6257') + '<input id="b-q" type="text" enterkeyhint="search" placeholder="Search camps" autocomplete="off" value="' + esc(ui.query) + '">' +
      (ui.search ? '<button type="button" class="b-x" data-act="closesearch" aria-label="Clear">' + ic('x', 16, '#1D241B', 2.4) + '</button>' : '') + '</label>';
  }
  function campList() {
    var q = ui.query.toLowerCase().trim(), ok = [], far = [];
    D.candidates.forEach(function (c) {
      if (c.layover) return;
      if (q && c.name.toLowerCase().indexOf(q) < 0 && c.code.toLowerCase().indexOf(q) < 0) return;
      (c.status === 'far' ? far : ok).push(c);
    });
    ok.sort(function (a, b) { return a.miles - b.miles; }); far.sort(function (a, b) { return a.miles - b.miles; });
    function r(c, faded) {
      var dot = '<span class="b-sdot" style="background:' + (faded ? '#D3CEC4' : STATUS[c.status][1]) + '"></span>';
      var sub = faded ? 'More than ' + C.maxDay + ' mi from your last ' + (D.camps.length ? 'camp' : 'stop')
        : (c.exp ? ic('lock', 13, '#8A4F1C') + ' Needs canyon experience' : esc(statusText(c)));
      return '<button type="button" class="b-crow' + (faded ? ' faded' : '') + '" data-pick="' + c.code + '">' + dot +
        '<span class="b-rt"><b>' + esc(c.name) + '</b><span>' + sub + '</span></span><span class="b-mi">' + mi(c.miles) + ' mi</span></button>';
    }
    var hdr = (D.date ? fmt(D.date) + ' · ' : 'Night ' + D.night + ' · ') + 'from ' + D.here_name;
    var out = '<div class="b-cap">' + esc(hdr) + '</div>' + (ok.length ? ok.map(function (c) { return r(c, false); }).join('') : '<div class="b-none">No camps match.</div>');
    if (far.length) out += '<div class="b-cap">Too far for one day</div>' + far.map(function (c) { return r(c, true); }).join('');
    return out;
  }
  function finishRows() {
    var f = (D.finishes || []).filter(function (x) { return x.status === 'ok'; });
    return f.map(function (x) {
      return row('', 'Finish at ' + x.short, mi(x.miles) + ' mi · ↑' + x.gain.toLocaleString() + ' ↓' + x.loss.toLocaleString() + ' ft', 'Use', 'data-finish="' + x.code + '"');
    }).join('');
  }

  function renderSheet() {
    var h = '';
    legend.style.display = (D && (D.mode === 'night') && !sel && !ui.search) ? '' : 'none';
    if (D) { var lt = $('b-lg-later'); if (lt) lt.style.display = (D.candidates || []).some(function (c) { return c.status === 'later'; }) ? '' : 'none'; }
    if (!D) { body.innerHTML = '<div class="b-load">Loading…</div>'; return; }
    if (sel) { h = preview(); }
    else if (D.mode === 'start') {
      var allLater = D.suggestions.length && D.suggestions.every(function (g) { return g.sub.indexOf('opens ') >= 0; });
      h = (allLater ? '<h2>Popular trips to plan ahead</h2><p class="b-sub">Not released yet' + (D.release ? ': opens to everyone ' + esc(D.release.public) + (D.release.lottery_text ? ' (' + esc(D.release.lottery_text) + ')' : '') : '') + '</p>'
        : '<h2>Trips that work for your dates</h2><p class="b-sub">' + (D.exact ? 'Every night open for ' : 'Open nights for ') + plural(D.group, 'person').replace('persons', 'people') + '</p>') +
        (D.suggestions.length ? suggRows(D.suggestions) : '<div class="b-none">No trips are fully open for these dates yet. Tap a trailhead to build your own.</div>') +
        (D.routes ? '<a class="b-link" href="' + C.results + '">See all ' + plural(D.routes, 'route') + '</a>' : '') +
        '<p class="b-hint">Or tap any trailhead on the map to build your own.</p>';
    } else if (D.mode === 'night') {
      if (ui.search) h = searchBox() + campList();
      else {
        h = searchBox();
        if (D.suggestions.length) h += '<div class="b-cap">Suggested from ' + esc(PINS[D.here] ? (PINS[D.here].s || PINS[D.here].n) : D.here_name) + '</div>' + suggRows(D.suggestions);
        else h += '<p class="b-hint">Tap a green pin to camp there for night ' + D.night + '.</p>';
        var fr = finishRows();
        if (fr && D.camps.length >= D.nmin && D.nmax > D.nmin) h += '<div class="b-cap">Or hike out</div>' + fr;
      }
    } else if (D.mode === 'finish') {
      var fr2 = finishRows();
      h = '<h2>Where do you finish?</h2><p class="b-sub">Trailheads within a day of ' + esc(D.here_name) + '</p>' +
        (fr2 || '<div class="b-none">No trailhead is within a day’s hike. Go back a night and pick a camp closer to the rim.</div>');
      if (D.suggestions.length) h += '<div class="b-cap">Suggested</div>' + suggRows(D.suggestions);
    } else h = review();
    body.innerHTML = h;
    var inp = $('b-q');
    if (inp) {
      inp.addEventListener('focus', function () { if (!ui.search) { ui.search = true; renderSheet(); var i2 = $('b-q'); i2.focus(); i2.setSelectionRange(i2.value.length, i2.value.length); } });
      inp.addEventListener('input', function () { ui.query = inp.value; var pos = inp.selectionStart; renderSheet(); var i2 = $('b-q'); i2.focus(); i2.setSelectionRange(pos, pos); });
    }
    sheet.classList.toggle('tall', ui.search || (D.mode === 'done' && !D.exact));
  }

  function preview() {
    var p = PINS[sel], cand = (D.candidates || []).filter(function (c) { return c.code === sel; })[0];
    var fin = (D.finishes || []).filter(function (f) { return f.code === sel; })[0];
    var h = '';
    if (p.k === 'th') {
      var acc = C.access[sel] || '';
      if (D.mode === 'start' || sel === D.start && !D.camps.length) {
        h = '<h2>' + esc(p.n) + '</h2><p class="b-sub">' + (p.el ? p.el.toLocaleString() + ' ft · ' : '') + 'Trailhead</p>' +
          (acc ? '<p class="b-note">' + esc(acc) + '</p>' : '') +
          '<button type="button" class="b-cta" data-act="start">Start here</button>' +
          '<button type="button" class="b-ghost" data-act="close">Not this one</button>';
      } else if (fin && fin.status === 'ok') {
        h = '<h2>' + esc(p.n) + '</h2><p class="b-sub">Day ' + (D.stops.length + 1) + ' from ' + esc(D.here_name) + '</p>' + stats(fin) +
          (acc ? '<p class="b-note">' + esc(acc) + '</p>' : '') +
          '<button type="button" class="b-cta" data-act="finish">Finish here</button>';
      } else if (fin) {
        h = '<h2>' + esc(p.n) + '</h2><span class="b-chip grey">Too far for one day</span><p class="b-sub">' + mi(fin.miles) + ' mi from ' + esc(D.here_name) + '. Add another night on the way.</p>' +
          '<button type="button" class="b-cta" data-act="close">Pick a camp</button>';
      } else if (D.mode === 'night' && D.camps.length < D.nmin) {
        h = '<h2>' + esc(p.n) + '</h2><p class="b-sub">Pick ' + plural(D.nmin - D.camps.length, 'more night') + ' before you hike out.</p>' +
          '<button type="button" class="b-cta" data-act="close">Keep picking camps</button>';
      } else {
        h = '<h2>' + esc(p.n) + '</h2><p class="b-sub">Trailhead</p>' + '<button type="button" class="b-cta" data-act="close">Close</button>';
      }
      return h;
    }
    if (!cand) return '<h2>' + esc(p.n) + '</h2><p class="b-sub">Not reachable from ' + esc(D.here_name) + '.</p><button type="button" class="b-cta" data-act="close">Close</button>';
    var from = 'Day ' + (D.stops.length + 1) + ' from ' + esc(D.here_name);
    var ok = isOk(cand);
    if (cand.layover) {
      return '<div class="b-pt"><h2>Stay another night</h2>' + chip(cand) + '</div><p class="b-sub">Rest day at ' + esc(cand.name) + '</p>' +
        (ok ? '<button type="button" class="b-cta" data-act="camp">Stay here for Night ' + D.night + '</button>' : '<button type="button" class="b-cta" data-act="close">Pick another camp</button>');
    }
    if (ok && cand.exp && !S.x) {
      return '<div class="b-pt"><h2>' + esc(cand.name) + '</h2>' + chip(cand) + '</div><p class="b-sub">' + mi(cand.miles) + ' mi from ' + esc(D.here_name) + '</p>' +
        '<div class="b-warn">' + ic('lock', 18, '#9C3B1B') + '<span><b>' + esc(cand.exp.title) + '</b>' + esc(cand.exp.text) + '</span></div>' +
        '<button type="button" class="b-cta" data-act="close">Pick another camp</button>' +
        '<button type="button" class="b-ghost" data-act="expok">I’ve hiked the canyon before</button>';
    }
    if (ok) {
      var rel = D.release;
      var later = cand.status === 'later' ? '<p class="b-later">' + ic('clock', 16, '#1F5F7E') + '<span>' + (rel ?
        'Not released yet: opens to everyone ' + esc(rel.public) + (rel.lottery_text ? ' (' + esc(rel.lottery_text) + ')' : '') + '. Plan it now and we’ll remind you.'
        : 'TREKK hasn’t seen this night yet. You can still plan it and watch it.') + '</span></p>' : '';
      h = '<div class="b-pt"><h2>' + esc(cand.name) + '</h2>' + chip(cand) + '</div><p class="b-sub">' + from + '</p>' + stats(cand, true) + later +
        '<button type="button" class="b-cta" data-act="camp">Camp here for Night ' + D.night + '</button>' +
        '<button type="button" class="b-more" data-act="more">More about ' + esc(cand.name) + ' ' + ic('chev-d', 14, '#296E6F', 2.4) + '</button>';
      if (ui.more) h += more(cand);
      return h;
    }
    if (cand.status === 'far') {
      return '<div class="b-pt"><h2>' + esc(cand.name) + '</h2><span class="b-chip grey">Too far</span></div><p class="b-sub">' + mi(cand.miles) + ' mi from ' + esc(D.here_name) +
        ' — more than ' + C.maxDay + ' mi in one day. Camp somewhere in between first.</p><button type="button" class="b-cta" data-act="close">Pick a closer camp</button>';
    }
    // full / closed / walk-up / not released: offer a fix
    h = '<div class="b-pt"><h2>' + esc(cand.name) + '</h2>' + chip(cand) + '</div><p class="b-sub">' + mi(cand.miles) + ' mi from ' + esc(D.here_name) + (ui.fix ? ' · Try one of these instead' : '') + '</p>';
    if (cand.status === 'walkup') h += '<p class="b-note">Walk-up only: this night can’t be booked online.</p>';
    if (cand.status === 'closed' && cand.closed) h += '<p class="b-note">' + esc(cand.closed) + ' (NPS)</p>';
    if (!ui.fix) h += '<div class="b-load">Looking for a fix…</div>';
    else {
      if (ui.fix.shift) h += '<div class="b-fix">' + '<span class="b-ft">' + ic('cal', 20, '#296E6F') + '</span><span class="b-rt"><b>Shift your trip ' + (Math.abs(ui.fix.shift.days) === 1 ? 'a day' : Math.abs(ui.fix.shift.days) + ' days') + (ui.fix.shift.days < 0 ? ' earlier' : '') + '</b><span>' + range(ui.fix.shift.start, ui.fix.shift.end) + ' · every night open</span></span><button type="button" class="b-use" data-act="shift">Shift</button></div>';
      if (ui.fix.alt) h += '<div class="b-fix"><span class="b-ft">' + ic('tent', 20, '#3F7A28') + '</span><span class="b-rt"><b>' + esc(ui.fix.alt.name) + '</b><span>' + esc(ui.fix.alt.sub) + '</span></span><button type="button" class="b-use" data-pick="' + ui.fix.alt.code + '">Use</button></div>';
      if (cand.status === 'full' || cand.status === 'unreleased') h += '<button type="button" class="b-out" data-act="watch">' + ic('bell', 16, '#1D241B') + ' Keep it · watch for cancellations</button>' +
        '<p class="b-fine">People cancel often. Cancelled space comes back at a random time within 24 hours (NPS).</p>';
      if (!ui.fix.shift && !ui.fix.alt && cand.status !== 'full') h += '<button type="button" class="b-cta" data-act="close">Pick another camp</button>';
    }
    return h;
  }
  function stats(x, water) {
    var w = water && x.water ? '<span class="b-w">' + ic('water', 14, '#1F5F7E') + esc(x.water.split(' · ')[1] || x.water) + '</span>' : '';
    return '<div class="b-stats"><span>' + ic('route', 15, '#1D241B') + mi(x.miles) + ' mi</span><span>↑' + x.gain.toLocaleString() + ' ↓' + x.loss.toLocaleString() + ' ft</span>' + w + '</div>';
  }
  function more(c) {
    var out = '<div class="b-moreb">';
    if (leg && leg.code === c.code) {
      if (leg.sights && leg.sights.length) out += '<p>' + ic('pin', 14, '#8A4F1C') + ' You’ll see: ' + esc(leg.sights.join(', ')) + '</p>';
      if (leg.trails) out += '<p>' + ic('route', 14, '#5B4134') + ' ' + esc(leg.trails) + '</p>';
    }
    if (c.water) out += '<p>' + ic('water', 14, '#1F5F7E') + ' ' + esc(c.water) + '</p>';
    if (C.zones[c.zone]) out += '<p>' + ic('users', 14, '#45602A') + ' ' + esc(C.zones[c.zone]) + '</p>';
    return out + '</div>';
  }

  var TONE = { open: ['#E8EEDC', '#2F5E1D'], low: ['#FBEFD6', '#8A5A0B'], later: ['#E2EEF5', '#1F5F7E'], full: ['#F1E4DA', '#8A4F1C'], off: ['#EFEAE0', '#6E6257'] };
  function nightRows(r) {
    return (r.nights_status || []).map(function (n, i) {
      var t = TONE[n.tone] || TONE.off;
      return '<div class="b-day"><span class="b-dc" style="background:' + DAY[i % DAY.length] + '">Night ' + (i + 1) + '</span><span class="b-nt"><b>' + esc(n.name.replace(' Campground', '')) + '</b><em>' + fmt(n.date) + '</em></span>' +
        '<span class="b-chip" style="background:' + t[0] + ';color:' + t[1] + '">' + esc(n.label) + '</span></div>';
    }).join('');
  }
  var NEXT = {
    book: ['ok', 'Every night is open', 'Book it now: your permit plan has exactly what to tap on Recreation.gov.'],
    later: ['later', 'Not released yet', ''],
    watch: ['warn', 'Some nights are full', 'Keep this plan and watch for cancellations. People cancel often.'],
    unknown: ['warn', 'Released, not checked yet', 'TREKK hasn’t seen these nights yet. Check Recreation.gov or watch it.'],
    walkup: ['warn', 'Walk-up only', 'Online booking has closed for this start date.'],
    closed: ['warn', 'A night can’t be booked', 'A night is closed. Try another camp or date.']
  };
  function review() {
    var r = D.review;
    if (!r) return '<div class="b-none">This route doesn’t connect. Go back a step.</div>';
    var days = r.days.map(function (d, i) {
      return '<div class="b-day"><span class="b-dc" style="background:' + DAY[i % DAY.length] + '">Day ' + d.day + '</span><b>' + esc(d.name) + '</b><span>' + (d.miles ? mi(d.miles) + ' mi' : 'Rest') + '</span></div>';
    }).join('');
    var h = '<h2>' + esc(r.name) + '</h2>';
    if (D.exact) {
      h += '<p class="b-sub">' + fmt(r.start) + ' – ' + fmt(r.end_date) + ' · ' + plural(D.group, 'person').replace('persons', 'people') + ' · ' + mi(r.miles) + ' mi</p>';
      var nx = NEXT[r.permit] || NEXT.closed, sub = nx[2];
      if (r.permit === 'later' && r.release) sub = 'Opens to everyone ' + esc(r.release.public) + (r.release.lottery_text ? ' (' + esc(r.release.lottery_text) + ')' : '') + '. Plan it now, and we’ll remind you.';
      if (r.permit === 'book' && r.issues.length) sub = esc(r.issues[0]);
      h += '<div class="b-avail ' + nx[0] + '">' + (nx[0] === 'ok' ? '<span class="b-ok">' + ic('check', 16, '#fff', 3) + '</span>' : nx[0] === 'later' ? ic('clock', 24, '#1F5F7E') : ic('bell', 22, '#8A4F1C')) +
        '<span><b>' + nx[1] + '</b>' + sub + '</span></div>';
      h += nightRows(r);
      h += '<a class="b-cta" href="' + C.trip + '?' + qs({ p: r.key, t: r.start, from: 'plan' }) + '" data-ev="plan_done">See your permit plan ' + ic('chev-r', 16, '#fff', 2.6) + '</a>';
      return h;
    }
    var ds = r.dates || [];
    if (ds.length) {
      h += '<p class="b-sub">Start dates with every night open for ' + plural(D.group, 'person').replace('persons', 'people') + '</p>';
      if (!ui.pick || !ds.some(function (d) { return d.start === ui.pick; })) ui.pick = ds.slice().sort(function (a, b) { return b.few - a.few; })[0].start;
      var show = ui.dates ? ds : ds.slice(0, 4);
      h += '<div class="b-dates">' + show.map(function (d) {
        return '<button type="button" class="b-date' + (d.start === ui.pick ? ' on' : '') + '" data-date="' + d.start + '"><span>' + wd(d.start) + '</span><b>' + range(d.start, d.end) + '</b><em>' + d.few + '+ spots each night</em></button>';
      }).join('') + '</div>';
      if (ds.length > 4 && !ui.dates) h += '<button type="button" class="b-more" data-act="alldates">Show ' + (ds.length - 4) + ' more dates</button>';
    }
    var ld = r.later_dates || [];
    if (ld.length) {
      var rl = r.release || {};
      h += '<div class="b-cap">' + (ds.length ? 'Or plan ahead' : 'Not released yet') + '</div><p class="b-sub">' + esc(rl.month || 'These') + ' start dates open to everyone ' + esc(rl.public || '') +
        (rl.lottery_text ? ' (' + esc(rl.lottery_text) + ')' : '') + '. Pick one to plan it now.</p>';
      if (!ds.length && (!ui.pick || !ld.concat(ds).some(function (d) { return d.start === ui.pick; }))) ui.pick = ld[0].start;
      h += '<div class="b-dates">' + ld.map(function (d) {
        return '<button type="button" class="b-date later' + (d.start === ui.pick ? ' on' : '') + '" data-date="' + d.start + '"><span>' + wd(d.start) + '</span><b>' + range(d.start, d.end) + '</b><em>Opens ' + esc(d.opens) + '</em></button>';
      }).join('') + '</div>';
    }
    if (!ds.length && !ld.length) return h + '<div class="b-none">No start date in your window has every night open.</div>' + days +
      '<a class="b-more" href="' + C.edit + '">Change dates</a>';
    var pk = ds.concat(ld).filter(function (d) { return d.start === ui.pick; })[0];
    h += '<a class="b-cta" href="' + C.trip + '?' + qs({ p: r.key, t: pk.start, i: pk.start, o: pk.end, wm: 'exact', from: 'plan' }) + '" data-ev="plan_done">Use ' + range(pk.start, pk.end) + ' ' + ic('chev-r', 16, '#fff', 2.6) + '</a>';
    return h + days;
  }

  // ------------------------------------------------------------------ actions
  function pick(code) {
    sel = code; ui.more = false; ui.fix = null; leg = null; ui.search = false;
    var c = (D.candidates || []).filter(function (x) { return x.code === code; })[0];
    var f = (D.finishes || []).filter(function (x) { return x.code === code; })[0];
    render(); renderSheet();
    var p = PINS[code]; if (p) setTimeout(function () { panTo(p); }, 30);
    if ((c && !c.layover) || f) {
      fetch(C.api + '/leg?' + qs({ a: D.here, b: code, k: D.night })).then(function (r) { return r.json(); }).then(function (j) {
        if (sel !== code) return; leg = j; leg.code = code; render(); renderSheet();
        if (j.path && j.path.length > 1) setTimeout(function () { fit(j.path, -0.75); }, 30);
      }).catch(function () {});
    }
    if (c && !c.layover && c.status !== 'open' && c.status !== 'few' && c.status !== 'far') {
      fetch(C.api + '/fix?' + qs({ f: code })).then(function (r) { return r.json(); }).then(function (j) {
        if (sel !== code) return; ui.fix = j; renderSheet();
      }).catch(function () { ui.fix = {}; renderSheet(); });
    }
  }
  function panTo(p) {
    var pt = map.latLngToContainerPoint(ll([p.x, p.y])), topY = head.getBoundingClientRect().bottom + 30;
    var botY = app.clientHeight - sheet.offsetHeight - 30;
    if (pt.y < topY || pt.y > botY || pt.x < 30 || pt.x > app.clientWidth - 30) {
      var target = map.containerPointToLatLng([app.clientWidth / 2, (topY + botY) / 2]);
      var cur = map.getCenter(), dlat = target.lat - cur.lat, dlng = target.lng - cur.lng, at = L.latLng(-p.y, p.x);
      map.panTo([at.lat - dlat, at.lng - dlng]);
    }
  }
  function go(refit) {
    sel = null; leg = null; ui.fix = null; ui.more = false; ui.search = false; ui.query = '';
    history.replaceState(null, '', location.pathname + '?' + qs());
    body.innerHTML = body.innerHTML;          // keep old content while loading
    app.classList.add('busy');
    return fetch(C.api + '?' + qs()).then(function (r) { return r.json(); }).then(function (j) {
      D = j; app.classList.remove('busy');
      if (D.exact && !S.t) S.t = '';
      renderHead(); render(); renderSheet();
      if (refit !== false) setTimeout(frame, 40);
    }).catch(function () { app.classList.remove('busy'); body.innerHTML = '<div class="b-none">Couldn’t load. Check your connection and try again.</div>'; });
  }
  function toStep(i) {          // 0 = start, 1..n = nights
    if (i < 0) return;
    if (i === 0) { S.c = []; S.e = ''; S.w = []; }
    else { S.c = S.c.slice(0, i); S.e = ''; S.w = S.w.filter(function (x) { return x < i; }); }
    go();
  }
  document.addEventListener('click', function (ev) {
    var t = ev.target.closest('[data-act],[data-sugg],[data-pick],[data-finish],[data-step],[data-date]');
    if (!t || !app.contains(t)) return;
    var a = t.getAttribute('data-act');
    if (t.hasAttribute('data-step')) { toStep(+t.getAttribute('data-step')); return; }
    if (t.hasAttribute('data-pick')) { pick(t.getAttribute('data-pick')); return; }
    if (t.hasAttribute('data-date')) { ui.pick = t.getAttribute('data-date'); renderSheet(); return; }
    if (t.hasAttribute('data-finish')) { S.e = t.getAttribute('data-finish'); go(); return; }
    if (t.hasAttribute('data-sugg')) {
      var g = D.suggestions[+t.getAttribute('data-sugg')];
      S.s = g.stops[0]; S.c = g.stops.slice(1, -1); S.e = g.stops[g.stops.length - 1]; S.w = [];
      if (D.exact) S.t = g.start;
      go(); return;
    }
    if (a === 'start') { S.s = sel; S.c = []; S.e = ''; S.w = []; go(); }
    else if (a === 'camp') { S.c = S.c.concat([sel]); go(); }
    else if (a === 'finish') { S.e = sel; go(); }
    else if (a === 'close') { sel = null; leg = null; render(); renderSheet(); }
    else if (a === 'expok') { S.x = true; history.replaceState(null, '', location.pathname + '?' + qs()); renderSheet(); }
    else if (a === 'more') { ui.more = !ui.more; renderSheet(); }
    else if (a === 'alldates') { ui.dates = true; renderSheet(); }
    else if (a === 'closesearch') { ui.search = false; ui.query = ''; renderSheet(); }
    else if (a === 'shift' && ui.fix && ui.fix.shift) { S.t = ui.fix.shift.start; var keep = sel; go(false).then(function () { pick(keep); }); }
    else if (a === 'watch') { S.w = S.w.concat([S.c.length]); S.c = S.c.concat([sel]); go(); }
  });
  $('b-back').addEventListener('click', function (ev) {
    if (sel) { ev.preventDefault(); sel = null; leg = null; render(); renderSheet(); return; }
    if (ui.search) { ev.preventDefault(); ui.search = false; renderSheet(); return; }
    if (S.e) { ev.preventDefault(); S.e = ''; go(); return; }
    if (S.c.length) { ev.preventDefault(); S.c.pop(); S.w = S.w.filter(function (x) { return x < S.c.length; }); go(); return; }
    if (S.s) { ev.preventDefault(); S.s = ''; S.t = ''; go(); return; }
  });
  new ResizeObserver(function () { map.invalidateSize(); }).observe(app);
  go();
})();
