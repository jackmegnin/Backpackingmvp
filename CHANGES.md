# TREKK v7.1: test version polish

- **Where:** Grand Canyon is picked for you. "Anywhere" is greyed out (Coming soon), and a line under the heading
  says this is an early test version, so Grand Canyon is the only national park for now.
- **Who:** the "First time backpacking the Grand Canyon?" question is gone (nothing is filtered by it any more).
  In its place, a short note with the NPS advice: outside the Bright Angel and Kaibab trails, previous canyon
  experience is recommended (unmaintained trails, scarce water, dirt-road trailheads, a long steep climb out).
- **Map:** back to start trailhead → exit trailhead → campsites. Choosing the exit shows the suggested way as a dotted
  line, with the campsites on it ringed. Add a campsite for each night; clicking the exit trailhead makes the last
  one your last night (no "last night?" question). Your start again makes a loop.
- **Booking steps:** start with "TREKK can’t book permits for you, so follow these steps:".

---

# TREKK v7: one trip page, faster alerts, ready to host

## Map
- No more "last night?" question: after your nights, click a trailhead to finish there (your start trailhead
  makes a loop). Hovering a trailhead shows the miles from your last night and a dotted preview.

## One trip page (the map's "Review" opens it)
- The old Trip → Book / Alert pages are now one page: the next step on top, the itinerary below
  (each day, elevation, animals & food, parking & shuttle, cost, PDF).
- Every night open: what to tap on Recreation.gov, **Open Recreation.gov** and **I booked it**.
- A night full: **Wait, then book it all** or **Book now, swap it later**, one marked *Suggested*: book now when
  another night is down to 1 site, otherwise wait. Only *Book now* shows booking steps: an open campsite that fits
  the full night's day, and the refund deadline ($15/person/night back until 30 days before the start; the $10
  permit fee isn't). Then **Turn on alert**.
- After that the same page shows **Alert on** (with *Manage*). When the night you waited for opens, *Book now*
  alerts show **Swap it in** (Recreation.gov → My Reservations → Modify); *Wait* alerts show what to tap.
- Not released yet: **Get reminders**; how the release works is one tap away.
- Old `/book` and `/alert` links (in alerts already sent, bookmarks) open the trip page.
- Fewer words: no explanation under every heading; the flex-days and "any night" options left the form
  (alerts that have them keep working).

## Checks and alerts
- Quick checks: every 5 minutes, just the campsite-months someone is watching (a handful of requests, 2 a second
  at most) between the 30-minute full sweeps. A cancellation reaches the hiker in about 5 minutes.
- An alert nobody received (provider down) is retried on the next checks, up to 5 times, then the admin is told.
  Before, it was marked as sent and lost.
- Email through Resend (HTTPS) as well as SMTP. Text messages are offered only when Twilio is set up.
- Admin email after 3 failed checks in a row; `/healthz` says `stale` when there's been no good sweep for 2 hours.
- `POST /admin/test-alert` sends a test email/text; `POST /admin/scrape?quick=1` runs a quick check.
- `/privacy` and `/terms` (linked under the alert form), HELP replies to texts: what Twilio's toll-free
  verification asks for.

## Hosting
- `DEPLOY.md`: GitHub → Render (about $7.25/month with the disk), Resend, Twilio verification, a Cloudflare
  domain, and how to check it all works. `fly.toml` for Fly.io. `render.yaml` and `.env.example` updated.

---

# TREKK v6.2: built for the computer

## The questions (Where · When · How long · Who)
- On a computer (1000 px and wider) the screen splits in two, as in the wireframes: on the left, the TREKK trail —
  the title, the four questions as stops (answered ones show the answer and are links back), **Plan it on the map**
  and the canyon art. On the right, one question at a time, asked in full ("Where do you want to backpack?",
  "When can you go?", "How many nights?", "Who's going?"), with Back / Next / Search along the bottom.
- Where shows Anywhere · Grand Canyon · Browse on a map as three cards; the months sit in one row of six.
- How long: **Exact · Flexible**. The *Any* choice moved out of that switch and onto the Flexible page as an
  **Any length** switch, on by default (1 to 5 nights) with the At least / At most range greyed under it. Touch the
  range and Any turns off; flip the switch to turn it back on.
- On a phone nothing changed: it's still the 390 px wireframe.

## Trip, Book, Alerts, Your trip
- On a computer the trip sits on the left (Back, Share, the trip name, dates and group, **Open map**, and the
  route map filling the panel); the page itself (Each day, campsite status, Animals & food, Parking & shuttle,
  the tap guide, alerts) is a centred column on the right with its footer under it. Same functions as before.
- The map planner (`/plan`) is unchanged.

---

# TREKK v6.1

## First page (Where · When · Time on trail · Who)
- Looks right on a computer as well as a phone: a wider column (620 px) over the full-window canyon backdrop,
  a larger title, and the footer as a sheet the width of the column. On a phone it's the 390 px wireframe.
- The questions sit in the middle of the free space under the title instead of right under it.
- Footer: **Back** on the left from the second question on (nothing on the first), **Next** on the right;
  the last question (Who) has **Search**, which opens the map.
- Time on trail: **Any · Exact · Flexible**. Any is the default (the row opens it), searches 1–5 nights, and
  just says so; pick Exact or Flexible to narrow it down.

## Trip page
- The map at the top shows the trip's colours, trailheads and numbered nights, and no words.
- The Plan · Book it · Go tracker is gone from this page.
- *Ready to book* and *Your permit request* are replaced by **Each day**: one short row a day (where you sleep, the
  date, the miles); tap a day for the climb, the campsite's permit, water and sights. A dot marks a night that
  isn't open.
- Under it, one line about the campsites: *All 3 campsites are open* · *Hermit Creek is full on night 1 — set a
  notification* (the footer button is **Set a notification**) · *Not released yet · opens Jan 1 — set a reminder*.
- Animals & food: unchanged. **Getting there → Parking & shuttle**: one line per trailhead and the NPS links;
  the long paragraphs stay on the Book page.

---

# TREKK v6: the full trip planner, on the TREKK map

One flow, built for the three ways people use TREKK:
**1** last-minute trips and site/permit alerts · **2** planning which permits to get before they're released ·
**3** you got a permit but not every campsite you wanted, so you watch for the ones you're missing.

**Where · When · Who → the map → the permit plan → book, alert, download.**

## The first page (back to the original)
- One page with the title, the open question as a card and the other questions as rows (Where · When · Who;
  Time on trail once you've picked when). Tap a row to open it.
- Footer: **Skip** (with what skipping means: "Anywhere", "Any time in the next 6 months", "Any length") or **Next**
  once you've answered, and **Search** on every screen (full width on Who). Search opens the map.
- Where: Suggested · Anywhere ("Every trip with open campsites") · Grand Canyon National Park · Browse on a map
  (opens the map straight away).

## The map (`/plan`): the TREKK map, unchanged, now with your dates and group
- The same map (`trekk/static/planner/index.html`, also the standalone map): MapTiler trail map, NPS trails,
  every trailhead and campsite, routes along the trails, other ways, elevation, the route strip and its guide.
- **Trips for your dates** opens on the left: the search's trips from the same engine as Results, in three groups:
  *Open for your dates* (every night bookable, best dates and spots), *Full nights · set an alert*, and
  *Plan ahead · April* (not released yet, with when it opens). Filters: show only open, trip style
  (loop / out and back / point to point), nights, distance, start rim, corridor campgrounds. Open a trip to see each
  night's campsite and permit state, then **Review & book** or **Change it on the map**.
- **Build your own with real permits**: every campsite is coloured for the night you're picking: 2+ open, 1 left,
  full, not released yet (blue), closed. Hover a campsite (or add it, on a phone) for that night's date and state,
  water, and a canyon-experience warning on a first trip. Each night in the route strip and on the map carries a dot.
- **Flexible dates**: the campsites show the best start dates that still work with the nights you've picked;
  *Change dates* lists every start date with one dot per night (All open · 1 night full · Opens Jan 1).
- **NPS closures** apply on the map exactly as in search: routing never walks a closed trail or bridge, and a
  closed campsite says why.
- **The next step**: when the trip is planned, a card shows your dates, what the permit looks like and one button:
  *Review & book* (all open) · *Review & set alert* (full nights) · *Plan it · get reminders* (not released) ·
  walk-up guidance (starts in under 5 days). It opens the permit plan; *Back* and *Open map* there return to the
  map with your trip.
- Phones: the trips panel is a full sheet, the next step a bottom sheet, and the route strip keeps the stops.

## After the map: the wireframes (unchanged)
Permit plan (`/trip`) → **Book this trip** → tap guide on Recreation.gov, cost, parking, **Download itinerary (PDF)**,
*I booked it* → Your trip (countdown, checklist). Or **Watch for cancellations** / **Get release reminders** →
review the alert (whole trip, or *any of these nights opens* for the nights you still need) → Watching.

## New code
- `trekk/mapapp.py`: the map's data. `/api/map/avail` (every campsite, every night of the window, one letter a night,
  for the group: the engine's own night answer; release dates; NPS closures; zones; water) and `/api/map/trips`.
- `web.py`: `/plan` serves the map with the search (`window.TREKK_APP`); the old builder API is kept.
- `tests/test_planner_map.py`: 14 tests (the first page, the map page, availability = the engine's nights,
  group size, release dates, closures, trips = search results, and the three uses end to end).

---

# TREKK v5: built for the MVP test

What we're testing, and how the app now follows one progression for it — **Plan → Permit → Go**:

| Test | What the hiker sees | What we count |
|---|---|---|
| 1. Do people plan a trip before getting a permit, so they know what to get? | Trip page = your permit plan: each night, the camp and its code, and "Ready to book" → Book this trip → tap guide → Open Recreation.gov → I booked it | saw a bookable plan → started booking → opened Recreation.gov → booked |
| 2. Do people plan around campsites that aren't open yet? | Builder and results let you plan nights that aren't released ("Opens Feb 1"); the permit plan shows the lottery and release dates → Get release reminders | saw a not-released plan → reviewed reminders → turned them on |
| 3. Do people build a trip that needs a cancelled permit? | Builder lets you keep a full night ("Keep it · watch for cancellations"); the permit plan says which nights are full → Watch for cancellations | saw a plan with full nights → reviewed the watch → turned it on → booked |

## Permit release schedule (new, `trekk/release.py`)
- From the NPS: the early access lottery for a start month opens about the 16th five months before and closes
  the 1st four months before; everyone can book what's left from the 1st three months before; online booking
  ends 5 days before the start date; cancelled space comes back at a random time within 24 hours.
- Every trip gets one state: **book** (all open), **later** (not released yet), **watch** (released, some nights
  full), **unknown** (released but TREKK hasn't seen it yet), **walk-up**, **closed**. Each night gets a precise
  label: Open now · Opens Feb 1 · Full · cancellations possible · Not checked yet · Walk-up only · Closed.

## Plan
- Builder: nights that aren't released yet are blue pins ("Opens Feb 1") you can camp at; the camp card says
  when the lottery and public release are. A full night can be kept with "Keep it · watch for cancellations".
- When nothing is open yet, the builder suggests popular routes (expert lists, then how fast camps book up).
- Your route (builder) shows each night's state and one button: See your permit plan.
- Flexible dates that aren't released yet: pick a start date (Thu–Sat first) and plan it now.
- Results add "Plan ahead · April dates" with routes for dates not released yet.

## Permit (the trip page)
- Tracker: Plan ✓ → Permit (Book it / Wait for release / Watch it) → Go.
- "Your permit request": night by night, the camp and its code and its state — what to ask for.
- Not released: how to get it (lottery → open to everyone → last day online).
- One next step in the footer: Book this trip · Get release reminders · Watch for cancellations.

## Reviewed alerts (`/alert`)
- Before an alert is on, you see exactly what we'll watch: every night and its state.
- Release reminders: the day before the lottery opens and the day before public release, then a note on release
  day, then the watch takes over.
- Cancellations: alert when the whole trip can be booked, or when any full night opens.
- "Also check a day earlier or later" (same camps).
- Plain words: an alert isn't a reservation; everyone watching gets one; cancelled space returns at a random time.
- The Watching page shows the tracker, the release steps and what we alert on.

## Measuring the test (`/admin/funnel?token=…`)
- Anonymous counts per step and per permit state (book / later / watch), plus active alerts by kind.
- A random id in a session cookie; no names, phone numbers, emails or IP addresses are stored with the counts.
- "Open Recreation.gov" goes through `/go/recgov` (counted, then redirected; only ever to recreation.gov).

## Also
- Python 3.11 compatibility (two f-strings).
- 120 tests (14 new for the three paths and the counts).

---

# TREKK v4: what changed

Built to the "TREKK Trip Planner — MVP screens v4" wireframes, on top of the v2 app (v3 was wireframes only;
its changes are in here too). The engine, its rules, the difficulty formula, the data and the alerts are unchanged.

## The map (new)
- One map style everywhere, built by TREKK, not a copy of the NPS map: the NPS map's own terrain layer
  (relief), every trail as a dashed line, roads and the river, then your trip and your places on top.
  `scripts/build_relief.py` builds the tiles from `data/source/useAreaMap.pdf` (the terrain strips are
  placed exactly where the PDF puts them, so trails line up with the canyons).
- Interactive maps (route builder, Browse on a map): pan, pinch-zoom, tap. Tapping near a pin snaps to it.
- Cards, the trip page and the itinerary PDF use the same tiles. The old NPS-map tiles are gone.

## Route builder (new, p10–p19): `/plan`, opened by Search
- Pick where to start: three "Trips that work for your dates" drawn on the map (Use = take it whole), or tap
  any trailhead. "See all N routes" opens Results.
- Night by night: pins coloured for that night (Open / Few left / Full / Too far), your nights numbered,
  each day's line in its own colour along the real trail. Stepper at the top; tap a done step to go back.
- Tap a camp: name, availability, day miles and climb, water, "Camp here for Night N", "More about …".
- Search camps: list for that night with status and miles; "Too far for one day" at the bottom.
- Full camp: shift the trip a day (or a few), the nearest open camp, or "Alert me if a spot opens".
- First canyon trip + Primitive/Wild camp: "Needs canyon experience" first, with "I've hiked the canyon before".
- Rest days where the NPS allows them (tap tonight's camp again), nights-per-camp limits, NPS closures.
- Hike out: trailheads within a day, then "Your route" with every night's status and Review trip.
- Flexible dates: build first, then "When is this route open?" lists start dates with every night open.
- State lives in the URL, so Back, reload and sharing work. Trips built here open like any other trip.

## Search flow (p1–p9)
- One question per screen; the summary rows are gone (the builder header shows the whole search).
- Where: search box, Anywhere, Browse on a map. Grand Canyon shows when you type it.
- Browse on a map is the interactive park map with a Start here / Finish here / Start and finish here card.
- When: Flexible (months) or Exact days. How long: exact or flexible. Who: group size and
  "First time backpacking the Grand Canyon?" (first trips sort to the top; nothing is hidden).
- Footer: Back on the left, Next (Search on Who) on the right.

## After search (p20–p27)
- Results: search + filter button with a count; "N routes"; closures note (tap for which); lighter cards
  (route map, name, trailheads, days/miles/difficulty, best dates, See all plans); experience-heavy routes
  folded under "Needs canyon experience".
- Sort & filter: Sort by (Most popular, Earliest start, Most spots open, Shortest, Easiest), Difficulty,
  Availability, Trip shape. Most popular = on expert lists + how fast its camps book up.
- No trips: "Try loosening one thing" with the trips and routes each change opens up, and Change nights or dates.
- Route plans: map, filter chips, plan cards with the camps and an elevation-by-day graphic.
- Trip: availability, one "at a glance" graphic (elevation by day with camps, water and sights), then folded
  Each day (each row opens its day), Animals & food (deer mice, ravens, rock squirrels; animal-proof bag yes,
  bear canister not needed, don't hang food — NPS), Getting there, and Do your own research. Open map
  takes the trip into the interactive map.
- Book: 1 Book → 2 Get ready → 3 Go; tap guide; cost and parking folded; Save your itinerary; I booked it →
  Your trip: countdown, get-ready checklist, route watch, water report after the trip.

## Tests
- 107 tests (11 new for the builder). Tests for v2 texts that the v4 screens changed were updated to the
  v4 screens; no engine or data test changed.

---

# TREKK v2: what changed

Only the changes asked for. Every other screen, number and behaviour is the same as v1. I checked this with a
pixel diff of v1 against v2 on the same URLs: the When, Dates, Who and BookWatch screens differ only where a
change was asked for. The tests pin the wireframe numbers at the original 4-trailhead / 16-campsite scope.

## Search flow
- The first screen is Where, already open. The "Not sure where to start?" card is gone.
- Where has type-ahead for trailheads, campsites (old names too, e.g. Indian Garden), trails and expert routes.
  - A trailhead asks Start here / Finish here / Start and finish here.
  - A campsite becomes "Stay at …" for any night; tap a night number to fix it to that night.
  - A route sets both trailheads.
- New `/where/map`: tap trailheads and campsites on the NPS map. A campsite's card shows its water, views and
  open nights over the next 30 days, with Stay here / Start here / Finish here buttons.
- Where, When and Length show only Skip, plus Next once something is picked. Search appears only on Who.
- On the parks map, picking Grand Canyon now gives Next, which goes to When.
- Trail graphic: the moons have more room under the title, and the line runs through the middle of the circles.
- Flexible length: every day is green or grey. The earliest hike-out day is green.
- Who has one optional question: "Backpacked in the Grand Canyon before?" (No / Yes / Yes, off-trail too).

## Results, filters and detail
- Shape follows your definitions.
  - Same trailhead: if at least half of the way back (by miles) walks trail already walked, it's an Out and back.
    Otherwise it's a Loop.
  - Out-and-backs have their own folder and no direction arrows.
- Difficulty is multi-select.
- Availability is now "Show only available" or "Show all trips". Show all includes trips with any number of
  full or walk-up nights, sorted by most open nights. Alerts fire when every watched night opens.
- The Filters grab handle is removed.
- Lengths read "4 days / 3 nights".
- Each day line reads "Day 1 · Hermit Creek · 8.2 mi", then "↑0 ft · ↓3,740 ft · 3 sites left".
  The "3 · 3 · 13 spots" header is gone.
- Best match ranks open trips first. Within them it scores:
  - water every night
  - campsite quality (water, views, shade, toilet, river camp)
  - expert picks (Wildland Trekking, The Big Outside)
  - popularity
  - logistics

  Reason chips show why.
- Experience badges come from the NPS zones, with a summer heat warning for Primitive and Wild trips.
- When you've picked trailheads or campsites, Results says e.g. "12 routes / that stay at Hermit Creek" and adds
  Closest options:
  - other dates
  - swap one campsite
  - one night more or less
  - reverse direction
- Sights are marked on the maps and listed as "You'll see: …" for each day.
- Water is shown for each night, with dry-camp warnings and a water plan.
- The difficulty formula is unchanged.

## Booking
- Short steps: "Starting area: Requires Prev GC Experience", "Set group size to 2", "Night 1, Tue Dec 15: tap
  Hermit Creek". Only large groups get a note about which row to use.
- "Date not bookable online?" appears only when it applies:
  - a start within 4 days: book in person at the Backcountry Information Center
  - a walk-up night on a trip 5+ days out: Hiker Information Form to grca_bic@nps.gov
- Parking and shuttle advice for each trailhead, with NPS links, on the Book page only.
- Cost per person, plus a Split the cost button. The button only says "coming soon".
- The itinerary PDF is restyled like the NPS map:
  - black title band
  - route drawn on the NPS map
  - the NPS key beside the trip key
  - day table with water and sights
  - booking steps and cost

## Whole park, maps, conditions, water
- All 20 trailheads and every campsite / use area.
- Every map is drawn on the full NPS Backcountry Use Area map, using tiles plus placed locations and traced trails.
- Closures are not hard-coded. The hard-coded "CLOSED 2026" rule is gone.
  - TREKK reads the NPS Key Hiking Messages page, plus NPS API alerts if you set `NPS_API_KEY`, every 3 hours.
  - It maps notices onto the network through a gazetteer and hides closed trips, saying how many and why.
  - Unclear notices are not applied. Instead you get a warning, an admin email, and a line on `/admin/conditions`.
  - If the NPS can't be read, TREKK keeps the last good result and never assumes a trail is open.
- Piped water on/off comes from the NPS. Natural sources come from the NPS trail guides. Hikers can add one-tap
  water reports from the Watching page, `/water`, and the last alert email.

## Choices I made where you hadn't decided
- Experience: one optional question on Who (option A).
- Partly retraced loops: classified by the 50% rule above.
- Rim Trail: listed on the Book page as the way to walk or shuttle back to Hermits Rest, not as a trip trailhead.
- Trailheads with no trail data (Desert View, Rider, Soap Creek) show no trips yet.
- Water reports are included.
- The NPS API key is optional (`NPS_API_KEY`); the Key Hiking Messages page works without it.
