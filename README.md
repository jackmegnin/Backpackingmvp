# TREKK — find a backpacking trip you can book

TREKK turns the Grand Canyon backcountry permit calendar (Recreation.gov permit 4675337) into trips
you can actually book: answer where, when and who, then plan on the TREKK map: take one of the trips that work for
your dates, or build your own one night at a time with every campsite coloured by its permit state for your dates
and group (see CHANGES.md, v6). It shows every route with campsites
open on every night, the best dates, the full itinerary, and exactly what to tap on Recreation.gov.
If nights are full it watches for cancellations and texts or emails you. It covers the whole park (all 20
trailheads, every campsite and use area), reads trail closures and water status from the NPS, and draws
every map on TREKK's own relief map, built from the NPS Backcountry Use Area map's terrain layer.

The screens are the TREKK wireframes (390 × 844 iPhone frames), served as a mobile web app with live data.

```
data/grand_canyon_network.xlsx        the map: campsites, trailheads, trail links, miles, elevation (filled "v3")
data/grand_canyon_availability.xlsx   the calendar: spots left per campsite per night (seed copy; the scraper refreshes it)
          │                    │
          ▼                    ▼
   trekk/engine.py  ◄── trekk/search.py ──►  trekk/ui/*  ──►  trekk/web.py (FastAPI)
   (verified route     (fast, cached,          (wireframe        every screen is a URL
    finder rules)       same answers)           markup)
                                                                    ▲
   trekk/scraper.py ── every 30 min ──► new workbook + JSON ── trekk/alerts.py ──► SMS / email
```

## Run it locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
TREKK_STATE_DIR=./state TREKK_SCRAPE_INTERVAL_MIN=0 python -m trekk serve --port 8000
# open http://localhost:8000 (on your phone: http://<your computer's IP>:8000)
python -m pytest          # 139 tests, about 4 minutes
```

With `TREKK_SCRAPE_INTERVAL_MIN=0` the app uses the availability workbook in `data/` and never calls
Recreation.gov. Text and email alerts are printed to the log until you add SMTP / Twilio settings.

## Screens (every one is a link, so any screen can be shared or bookmarked)

| Wireframe | URL |
|---|---|
| Where · When · Who (the first page: one card open, the other questions as rows, Skip / Next and Search) | `/` (= `/where`), `/when`, `/when/exact`, `/length`, `/who` |
| **Trip planner map** (Search opens it): trips for your dates on the left, campsites coloured by permit state, build or pick a trip, then the permit plan | `/plan` (`bs` start, `bc` camps, `be` finish, `bt` start date reopen a trip); data: `/api/map/avail`, `/api/map/trips` |
| Browse on a map (pan, pinch, tap) | `/where/map` (`?c=TH-HER` opens a trailhead's card) |
| Trip page: the next step (book / alert / reminders) on top, the itinerary below | `/trip?…` (`alert=<token>` shows that alert's status); `/book` and `/alert` (old links) open it |
| Test funnel | `/admin/funnel?token=…` |
| Route builder (after Search): build the trip on the map | `/plan?…` (`bs` start, `bc` camps, `be` finish, `bt` start date, `bw` watched nights, `bx=1` experience OK) |
| SearchWhen (months) / SearchWhenDates / SearchWhenExact | `/when`, `/when/dates`, `/when/exact` |
| SearchLength / SearchLengthRange / SearchWho | `/length`, `/length/range`, `/who` |
| Results (+ NoResults when nothing fits) / Filters | `/results`, `/filters` |
| Options ("Ways to camp it") | `/route?r=TH-HER>TH-BA` |
| Detail | `/trip?p=TH-HER>BM7-BL7-CIG>TH-BA&t=2026-12-15` |
| Privacy · Terms (linked under the alert form; Twilio asks for them) | `/privacy`, `/terms` |
| Watching | `/watch/<private token>` (the link in every alert) |
| Download itinerary (PDF) | `/trip.pdf?p=…&t=…` (NPS-map style: route map, NPS key, day table, booking steps) |
| Water report (one tap per campsite) | `/water?p=…&t=…` (also on Watching, and linked in the last alert email) |
| Trail conditions (admin) | `/admin/conditions?token=…` |

The search lives in the query string: `w` (gc), `wm` (months / range / exact), `m`, `f`, `u`, `i`, `o`,
`lm` (exact / flex), `n`, `nmin`, `nmax`, `g` (group), `d` (one or more of Easy,Moderate,Hard),
`sh` (loop / oab / p2p), `av` (all = show all trips), `s` (spots / shortest / easiest),
`st` / `fi` (start / finish trailhead, e.g. TH-HER), `sy` (stay at: `BL7` any night or `BL7:2` night 2, comma list),
`x` (experience: new / gc / expert).

**iPhone layout.** Pages declare `<meta name="viewport" content="width=390">`, so iOS scales the 390 px
wireframe to the exact width of any iPhone (SE through Pro Max). Bottom bars are pinned above the home
indicator (safe area). On a desktop the 390 px column is centred.

## How the numbers are made

1. **Verify** every link in the network against its trail segments and node elevations (`engine.verify_links`).
   142 of 275 links are usable; the rest have no trail data or are river-only. Closures are **not** in the
   workbook any more: they come from the NPS (see *Trail conditions*).
2. **Plans**: every campsite sequence from all 20 trailheads, max 16 mi and effort 9.5 a day,
   no revisits, NPS next-night rules (`engine.enumerate_plans`), over every campsite and use area
   (`settings.trailheads` / `settings.camps` empty = everything; list codes to limit it).
3. **Nights**: for the group size, each campsite's best Recreation.gov division per night is open (groups ≥ 1
   and people ≥ group), full, walk-up, closed or not released (`engine.NightLookup`).
4. **Dates**: plans slide across the search window; the first start is today + 5 days (online cutoff).
   *Show only available* = every night open. *Show all trips* = every night open, full or walk-up, sorted
   by the most open nights; alerts fire when all the watched nights open.
5. **Closures**: plans that walk a closed trail section or stay at a closed campsite (per the NPS) are hidden;
   Results says how many and why.
6. **Rate / shape / group / sort**: hardest day sets Easy (< 5.5) / Moderate (5.5–7.5) / Hard (unchanged).
   Shape: different trailheads = *point to point*; same trailhead = split the hike at half its miles — if at
   least half of the way back walks trail already walked it's an *out and back*, otherwise a *loop*.
   Folders are the start + finish trailheads (out-and-backs get their own folder, with no direction arrows).
7. **Best match** (`knowledge.score`): water every night, campsite quality (water, views, shade, toilet,
   river camp, from `data/source/campsites.csv`), expert picks (Wildland Trekking and The Big Outside lists,
   `expert_routes.csv`), popularity (share of released nights already booked) and logistics. Open trips
   first, then this score. Reason chips ("Water every night", "Expert pick", "River camp", "Big views")
   show why.
8. **Experience**: each campsite's NPS zone (Corridor / Threshold / Primitive / Wild) gives the trip's badge
   (First canyon trip OK / Grand Canyon experience recommended / Highly experienced / Expert: route-finding),
   with a summer heat warning for Primitive and Wild trips in June–August. The optional Who question
   ("Backpacked in the Grand Canyon before?") hides trips beyond the group.

`trekk/search.py` does steps 2–8 with caching and numpy (the first whole-park search after start-up takes
about 3 s and is warmed in the background; later searches take well under 0.1 s). `tests/test_search.py`
checks every plan's dated trips and best trip are **exactly** the engine's (and a brute-force check for
*Show all trips*) for ten searches, and `scripts/check_independent.py` re-derives every trip straight from
the spreadsheets without any TREKK code (CI runs it: 0 problems).

At the original MVP scope (the four South Rim trailheads and 16 campsites, as in the tests), the wireframe
search (Nov–Jan, 3 nights, 2 people, Moderate) gives 9 routes; Hermit to Bright Angel has
39 ways to camp it, 24.8–36.5 mi, 3,865–5,440 ft, hardest day 7.3–11.7 mi up to 3,310 ft, best trip
Tue Dec 15 – Fri Dec 18 (BM7 · BL7 · CIG, 27.2 mi, 4,175 ft, $100) — the wireframe's numbers.
With the whole park the same search finds 15 routes.

## Booking (what TREKK can and can't do)

Recreation.gov has no public booking API and its terms don't allow booking for someone else, so TREKK
never books or logs in. "Open Recreation.gov" opens the permit's detailed-availability grid with the
start date filled in (`…/registration/detailed-availability?date=YYYY-MM-DD`), and the trip page lists
exactly what to tap:

1. Starting area: *Requires Prev GC Experience* (from the first night's campsite)
2. Set group size to 2
3. Night 1, Tue Dec 15: tap Hermit Creek … one line per night (large groups get a note about the LARGE GROUP row)
4. Tap Book Now, then log in

Starting areas confirmed on the live grid: CIG, CBG (Classic via South Rim), CCG (via North Rim),
BM7, BL4–BL7, AK9, BJ9 (Requires Prev GC Experience). Other campsites use the NPS zone and the page
adds "Not there? Try the other starting areas". The "Date not bookable online?" card appears only when it
applies: a start in the next 4 days (in person at the Backcountry Information Center), or a walk-up /
not-online night on the itinerary 5+ days out (Hiker Information Form to grca_bic@nps.gov).
The trip page also has parking and shuttle advice for each trailhead with NPS links
(`data/source/trailhead_access.csv`; the Hermit Road gate code, the Hikers' Express to South Kaibab, the Rim
Trail back to Hermits Rest), the cost per person, and a *Split the cost* button (coming soon: it only says so).

## Where: trailheads, campsites and routes you already know

Type in the Where box and suggestions appear as you type (no round trips): trailheads, campsites (with old
names like Indian Garden), trails, and expert routes. A trailhead asks *Start here / Finish here / Start and
finish here*; a campsite becomes *Stay at …* (any night, or tap a night number); a route sets both trailheads.
`/where/map` does the same on the NPS map: tap a campsite to see its water, views and open nights in the next
30 days. Results then say e.g. "12 routes that stay at Hermit Creek" and add **Closest options** — other
dates, swapping one campsite, one night more or less, or the reverse direction. Every question before Who has
only *Skip* (and *Next* once something is picked); *Search* is on Who.

## Trail conditions: closures and water (nothing hard-coded)

`trekk/conditions.py` reads the NPS **Key Hiking Messages** page
(<https://www.nps.gov/grca/planyourvisit/key-messages.htm>) and, with a free `NPS_API_KEY`, the NPS API alerts
for Grand Canyon, every `TREKK_CONDITIONS_INTERVAL_MIN` (3 hours):

1. Notices are split into statements and matched against a gazetteer: every place, trailhead, named point and
   trail in the network workbook, plus `data/source/gazetteer.csv` (Indian Garden = Havasupai Gardens, Black
   and Silver Bridges, Phantom Ranch, water stations, names to ignore like Boat Beach).
2. "Closed" statements block what they name: a campsite, a bridge (a trail step), a trail "from X to Y" /
   "between X and Y", or a whole trail; "through *date*" ends the closure. Stock-only closures are skipped.
3. Clear statements apply at once ("N trips hidden: … closed (NPS)" on Results). Anything TREKK can't map
   with confidence is **not** applied: trips stay visible, the Detail page shows the notice, and the admin is
   emailed (`TREKK_ADMIN_EMAIL`) and can apply or ignore it on `/admin/conditions`.
4. If the NPS can't be read, the last good result stays in use, `/healthz` shows when it was last checked,
   and the admin is emailed after repeated failures. TREKK never assumes a trail is open because a check failed.
5. Water: piped stations are set on / off from the same page (dated); natural sources and reliability come
   from the NPS trail guides (`data/source/campsites.csv`), and hikers add one-tap reports (flowing / low / dry)
   that show for 3 weeks. Every day of a trip shows "Water: Monument Creek · flows year-round · treat it",
   dry camps get a warning, and the Book page says to confirm with the Backcountry Information Center.

`data/conditions_seed.json` holds the page's text as read on Nov 18 2026 (last updated Nov 13: Black and
Silver Bridges, Phantom Ranch and the whole North Kaibab Trail closed) so a fresh install isn't blind;
the first live check replaces it.

## Maps

Every map uses the same four layers (see "How TREKK draws a map" in the v4 wireframes):

1. **Relief**: the NPS use-area map's own terrain layer (hillshade, contours, plant cover). Inside the PDF it is
   113 image strips; `scripts/build_relief.py` flips them, places each one where the PDF places it, softens the
   colours and cuts tiles (`trekk/static/map/relief/{level}/{x}_{y}.jpg`, 4 levels, 512 px). No NPS labels,
   codes or boundaries.
2. **Context**: every trail as a thin dashed brown line, roads in white, the river in blue, from the PDF's own
   vector lines (`data/map/lines.json`), baked into the same tiles.
3. **Your trip**: each day its own colour, traced along the real trail (`data/map/geometry.json`).
4. **Markers**: camps, trailheads, water, sights; only your places get labels, never overlapping.

The route builder and Browse on a map are interactive (Leaflet, BSD-2, vendored): pan, pinch-zoom, tap. A tap
near a pin counts as a tap on it. Cards, the trip page and the PDF use the same tiles as static pictures.
`scripts/build_locations.py` places every trailhead, campsite and route point (georeferenced from the PDF;
`data/source/location_overrides.csv` fixes a few by hand) and traces the day lines along the map's trail lines
(straight lines where it can't; see `data/map/placement_report.txt`).

## Route builder

After Search, `/plan` opens the map. Tap a trailhead to start, then the trailhead you'll finish at (the suggested
way shows dotted, with the campsites on it ringed), then a camp for each night; tapping the finish again makes the
last one your last night:

- The line follows the trail network: the engine's day links, chained along the shortest path when two stops
  have no direct link (never through a trailhead). No freehand drawing, because permits are booked by camp.
- Pins show the night you're picking: open (3+ sites for your group), few left (1–2), full or closed, too far
  (over a day's hike, 16 mi). Flexible dates: a pin is open if some start date in your window works with
  every night picked so far.
- Permit checks on every tap: canyon-experience zones (first trip: Primitive and Wild camps warn first),
  nights-per-camp limits, NPS closures.
- Full camp: shift the trip a few days, the nearest open camp, or keep it and get an alert.
- Suggestions ("Trips that work for your dates", "Suggested from Hermit Creek") come from the same search
  engine and make the same itinerary. A route built on the map opens like any other trip (`/trip`, `/book`, PDF).
- Flexible dates: build the route first, then pick from the start dates where every night is open.

## Alerts

* Set on the trip page. A night is full → two choices (the suggested one is marked):
  **Wait, then book it all** (one alert when every night is open) or **Book now, swap it later** (book the open
  nights today, with an open campsite suggested for the full night; one alert when the full night opens, then
  *Swap it in* steps for Recreation.gov's Modify). *Book now* is suggested when another night has 1 site left.
  It shows the refund deadline: the $15/person/night is refundable until 30 days before the start (the $10 permit
  fee isn't). Booking steps appear only if you choose *Book now*. Not released yet → reminders.
* Text, email or both. Texts are offered only once Twilio is set up.
* Stored in SQLite (`TREKK_STATE_DIR/trekk.sqlite3`): trip, group, mode, phone (E.164), email, consent time,
  status, last state, alert history. No accounts: each watch has a private link (`/watch/<token>`) to view,
  edit or stop it; alert links open the trip page with `&alert=<token>`.
* After every check `alerts.check_all` compares each watch to the new data: newly open → one SMS/email
  with a link straight to the trip page; taken again → a "still watching" line in Recent alerts;
  start date inside the 4-day walk-up window → a last message and the watch ends. If nothing could be
  delivered, it tries again on the next checks (up to 5 times) and then emails `TREKK_ADMIN_EMAIL`.
* Privacy: contact details are used only for that trip's alerts, the confirmation says how to stop
  (texts: reply STOP — `/twilio/inbound` ends the watches; HELP gets a help reply), and phone/email are
  erased `TREKK_CONTACT_RETENTION_DAYS` (30) after a watch ends. Limits: 10 new alerts per device per hour,
  10 active alerts per phone/email.
* Email: Resend (`RESEND_API_KEY`, HTTPS) or any SMTP provider (`SMTP_*`), from `TREKK_EMAIL_FROM`.
  SMS: Twilio (`TWILIO_*`) with a verified toll-free number. Step by step: **DEPLOY.md**.

## Recreation.gov data (please read)

The scraper reads the same JSON the Recreation.gov permit page uses:
`GET https://www.recreation.gov/api/permititinerary/4675337/division/{division}/availability/month?month=M&year=YYYY`
(checked Nov 18 2026; months not released yet come back empty). It is **not an official API**.
Recreation.gov's terms prohibit automated access that puts unreasonable load on the site and integrating
the site into another service without Recreation One Stop's consent. Before going public:

* ask Recreation One Stop (recreation.gov → Contact Us / the RIDB team) for permission or an official feed;
* keep the defaults: scope `app` (now the whole park: ≈ 155 divisions × 7 months ≈ 1,085 requests per run,
  about 5 minutes at 4 requests/second),
  4 requests/second max, every 30 minutes, a User-Agent with your contact email;
* quick checks between sweeps fetch only the campsite-months someone is watching (usually under 20 requests,
  at most 2 a second, every 5 minutes); `TREKK_HOT_INTERVAL_MIN=0` turns them off;
* if they ask you to stop, set `TREKK_SCRAPE_INTERVAL_MIN=0` — the app keeps working on the last data.

Compared with the original scraper (1,085 requests one by one, 39 minutes): async with keep-alive,
4 in flight, global rate limit, retries with back-off that honour `Retry-After`, only released months,
and a failed request keeps the previous numbers instead of wiping them. Output is the same workbook
(`Availability` / `Raw` / `Run Log`, byte-for-byte the same layout — `tests/test_availability.py`) plus
`availability.json`, which the app reads in milliseconds. Run it on its own with `python -m trekk scrape`
(`--scope all` for every division).

## Deploy

Step by step (GitHub → Render, email, texts, your domain on Cloudflare, checks): **[DEPLOY.md](DEPLOY.md)**.

```bash
docker build -t trekk .
docker run -p 8000:8000 -v trekk-data:/var/data --env-file .env trekk
```

Run **one** process: the checks and alerts run inside it on a timer — a full sweep every
`TREKK_SCRAPE_INTERVAL_MIN` (30) and, in between, a quick check of just the watched campsite-months every
`TREKK_HOT_INTERVAL_MIN` (5). For more web processes, set both to 0 on them and run `python -m trekk scrape`
from one cron job; the web processes notice the new `availability.json` on disk automatically.

Ops: `GET /healthz` (data age, last full and quick check, `stale`, which channels are set up);
`POST /admin/scrape` (`?quick=1` for the watched months) and `POST /admin/test-alert` with
`Authorization: Bearer $TREKK_ADMIN_TOKEN`; `/admin/conditions?token=$TREKK_ADMIN_TOKEN` shows every NPS
statement and what TREKK did with it.

## Configuration

See `.env.example` for every setting. The most important: `TREKK_BASE_URL`, `TREKK_STATE_DIR`,
`TREKK_CONTACT_EMAIL`, `TREKK_SCRAPE_INTERVAL_MIN`, SMTP and Twilio, `NPS_API_KEY`, `TREKK_ADMIN_EMAIL`.

## Repo layout

```
trekk/engine.py        route finder (load, verify, plans, nights, dates, rating, screens) + `python -m trekk routes`
trekk/search.py        Query (the URL) + SearchService (cached, vectorised, engine-identical)
trekk/availability.py  read/write the availability workbook, JSON cache, live reload
trekk/scraper.py       async Recreation.gov scraper
trekk/store.py         SQLite: watches + alert history, privacy purge
trekk/alerts.py        watch checks and messages        trekk/notify.py  Resend / SMTP + Twilio (+ console)
trekk/pdf.py           itinerary PDF (NPS-map style)    trekk/web.py     FastAPI routes, scheduler
trekk/conditions.py    NPS closures + water status      trekk/knowledge.py campsites, water, sights, experts, ranking
trekk/release.py       NPS permit release schedule, trip permit state, night labels, reminders
trekk/builder.py       route builder: legs along the trails, night status, checks, fixes, suggestions, review
trekk/ui/              wireframe components: kit (tokens, icons, maps), geo + mapsvg (map drawing),
                       art (logo, backdrop), shell (iPhone page), search_pages, flow_pages, builder_page,
                       trip_page (v7: the one trip page)
trekk/static/          map/relief (TREKK map tiles), builder.js (route builder), vendor/leaflet (BSD-2),
                       parks_map.html (US map), icons
data/                  network (filled v3), availability seed, conditions seed, map/ (placed locations, traced lines,
                       landmarks, NPS key), source/ (NPS map + trail guides, campsites, gazetteer, access, experts)
scripts/build_relief.py      rebuild the map tiles (relief + trails) from data/source/useAreaMap.pdf
scripts/build_map.py, build_locations.py   NPS-map render (used by the PDF) / place locations from data/source
scripts/fill_network.py      rebuilds the filled network from data/source (USGS / NPS sources in its tabs)
scripts/check_independent.py independent check of route-finder output against the raw sheets
tests/                 157 tests (pytest)
```

## Known limits

* Grand Canyon only; other parks on the US map say "Coming soon".
* Trailheads with no trail data in the network (Desert View / Cape Solitude, Rider and Soap Creeks) show no
  trips yet. About 35 route steps are drawn as straight lines where the NPS map's trail couldn't be traced.
* Rest days (layovers) are off, as in the wireframes (`allow_layovers` in `SearchService`).
* "Book now, swap it later" can't hold a night on Recreation.gov for you; the page suggests an open campsite
  for the full night, and the swap is done on Recreation.gov (Modify) while the permit isn't printed.
* The parks map's "Tell me when … opens" button is a placeholder (nothing is stored).
* Spots change fast; the app always shows when the data was checked and Recreation.gov has the final say.
