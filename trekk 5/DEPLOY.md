# Putting TREKK online

TREKK is one Python web app. It checks Recreation.gov on a timer, stores alerts in a small database file,
and sends texts and emails, all from the same always-on process. So it needs a host that:

* runs a Docker container **all the time** (no sleeping, or alerts stop), and
* keeps a **disk** between deploys (the alerts database and the latest availability live there).

**Recommended: Render Starter + a 1 GB disk, about $7.25 a month.** Fly.io works too (`fly.toml` is included).
Cloudflare is great for your **domain name and DNS**, but it can't run this app by itself: its containers
start each time with a fresh disk, so the alerts database would be lost. Point your domain at Render through
Cloudflare instead (step 5).

Render's free instance won't work: it sleeps when nobody visits, can't have a disk, and blocks email ports.

---

## 1. Put the code on GitHub

1. Create a **private** repository on github.com (New → name it `trekk` → Private → Create).
2. Upload the contents of this folder (the files, not the folder around them), or from a terminal:
   ```bash
   cd trekk
   git init && git add . && git commit -m "TREKK"
   git branch -M main
   git remote add origin https://github.com/<you>/trekk.git
   git push -u origin main
   ```
   `.gitignore` keeps live data and your `.env` out of git. Never commit API keys.
3. GitHub runs the tests on every push (`.github/workflows/ci.yml`). A green check means it's safe to deploy.

## 2. Email alerts (Resend, recommended)

Email goes over HTTPS, so it works on any host.

1. Sign up at resend.com and **add your domain** (Domains → Add). It gives you a few DNS records; add them
   where your domain's DNS lives (Cloudflare: DNS → Records). Wait until Resend says *Verified*.
2. API Keys → Create (permission: *Sending access*). Copy it; you'll paste it into Render as `RESEND_API_KEY`.
3. Pick the sender, e.g. `alerts@yourdomain.com` → `TREKK_EMAIL_FROM`.

Prefer another provider? Leave `RESEND_API_KEY` empty and fill in `SMTP_HOST`, `SMTP_PORT` (587),
`SMTP_USER`, `SMTP_PASSWORD`. Paid Render instances allow ports 587/465.

## 3. Text alerts (Twilio), optional

Until this is set up, TREKK simply doesn't offer texts; email alerts work on their own.

1. Create a Twilio account and **upgrade** it (verification needs a paid account).
2. Buy a **toll-free number** (Phone Numbers → Buy → Toll-free, SMS capable).
3. Submit **toll-free verification** for it (Phone Numbers → Manage → Active numbers → the number →
   Messaging → Toll-Free Verification). You'll need:
   * your site's **Privacy Policy** URL: `https://yourdomain.com/privacy`
   * your **Terms** URL: `https://yourdomain.com/terms`
   * how people opt in: on the trip page they type their own number and tap *Turn on alert*; the consent text
     and Privacy/Terms links sit right under the number (take a screenshot of that for the form);
   * a sample message, e.g. `TREKK: Hermit to Bright Angel, Jan 15–18: Monument Creek for Sat Jan 16 just opened. Book: https://yourdomain.com/trip?...`
   * use case: *Account notifications / alerts*, a few messages per trip.
   Approval usually takes days to a couple of weeks. Texts to US numbers are blocked until it's approved.
4. Copy **Account SID** and **Auth Token** (Console home) and the number in `+18885550100` form
   → `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`.
5. On the number's Messaging settings, set *A message comes in* → Webhook → `https://yourdomain.com/twilio/inbound`
   (POST). Replies of STOP end that number's alerts; HELP gets a short help message.

## 4. Deploy on Render

1. render.com → sign in with GitHub → **New → Blueprint** → pick your `trekk` repo. Render reads `render.yaml`:
   one web service (Starter) with a 1 GB disk at `/var/data`.
2. Fill in the settings it asks for:

   | Setting | What to put |
   |---|---|
   | `TREKK_BASE_URL` | `https://yourdomain.com` (or the `https://trekk-xxxx.onrender.com` address Render gives you). Used in alert links. |
   | `TREKK_CONTACT_EMAIL` | your email. Sent to Recreation.gov in the User-Agent so they can reach you. |
   | `TREKK_ADMIN_EMAIL` | your email. Gets a message if checks or alerts keep failing. |
   | `TREKK_EMAIL_FROM`, `RESEND_API_KEY` | from step 2 |
   | `TWILIO_*` | from step 3 (leave empty for now if you're not set up yet) |

   `TREKK_ADMIN_TOKEN` is generated for you (Environment tab → reveal it when you need it).
3. **Apply**. The first deploy takes a few minutes; the first full availability check starts right away
   (`TREKK_SCRAPE_ON_START=true`) and takes about 5 minutes.
4. Every `git push` to `main` redeploys automatically.

## 5. Your domain through Cloudflare (optional)

1. Buy or move the domain to Cloudflare (Registrar sells at cost).
2. Render → your service → Settings → **Custom Domains** → add `yourdomain.com` (and `www`).
   Render shows a CNAME target like `trekk-xxxx.onrender.com`.
3. Cloudflare → DNS → add a **CNAME** `@` (and `www`) → that target. Start with the cloud **grey (DNS only)**
   until Render shows the certificate as issued; then you can switch it to orange (proxied) with
   SSL/TLS mode **Full (strict)**.
4. Set `TREKK_BASE_URL` to `https://yourdomain.com` in Render and redeploy.

## 6. Lock the map key to your domain

The planner map uses the MapTiler key that's built into `trekk/static/planner/index.html`. Browser map keys are
always visible to visitors, so in MapTiler → Account → Keys, open that key and add your domain (and the
`onrender.com` address) under *Allowed HTTP origins*. Then nobody else can use it on their site.

## 7. Check that everything works

```bash
# 1. Health: data age, last full check, last quick check, which channels are set up
curl https://yourdomain.com/healthz

# 2. Send yourself a test email and text (use your admin token)
curl -X POST https://yourdomain.com/admin/test-alert \
  -H "Authorization: Bearer $TREKK_ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "phone": "+16025550143"}'
# -> {"delivered": ["sms", "email"], "errors": [], ...}

# 3. Run a check now (add ?quick=1 for just the watched months)
curl -X POST https://yourdomain.com/admin/scrape -H "Authorization: Bearer $TREKK_ADMIN_TOKEN"
```

In `/healthz`, `"stale": true` means no good full check for 2+ hours: look at Render's Logs. You'll also get
an email at `TREKK_ADMIN_EMAIL` after 3 failed checks in a row.

Free uptime monitor: point UptimeRobot (or Better Stack) at `https://yourdomain.com/healthz` every 5 minutes
with a keyword check for `"stale":false`.

## How often it checks Recreation.gov

| What | How often | Requests | Setting |
|---|---|---|---|
| Full sweep: every campsite, the next 7 months | every 30 min | ~1,060, at most 4 a second (about 5 min) | `TREKK_SCRAPE_INTERVAL_MIN` |
| Quick check: only the campsites and months someone is watching | every 5 min between sweeps | usually under 20, at most 2 a second | `TREKK_HOT_INTERVAL_MIN` |

So a cancellation on a watched night reaches the hiker within about 5 minutes. Each request carries your
contact email. Recreation.gov's API for permit availability isn't an official public API, so keep these
polite defaults and read "Recreation.gov data" in the README; if they ask you to slow down or stop, set
`TREKK_SCRAPE_INTERVAL_MIN=0` (the site keeps working on the last data).

An alert that can't be delivered (email or SMS provider down) is tried again on the next checks, up to 5
times, and then you get an email about it.

## Fly.io instead of Render

```bash
fly launch --no-deploy --copy-config      # unique app name; no databases
fly volumes create trekk_data --size 1    # same region as the app
fly secrets set TREKK_BASE_URL=https://<app>.fly.dev TREKK_CONTACT_EMAIL=you@example.com \
  TREKK_ADMIN_TOKEN=$(openssl rand -hex 24) TREKK_ADMIN_EMAIL=you@example.com \
  TREKK_EMAIL_FROM=alerts@yourdomain.com RESEND_API_KEY=re_...
fly deploy
```
`fly.toml` keeps one machine always running (`auto_stop_machines = "off"`). Run only one machine: the
database is a file on its volume.

## Backups

The alerts database is `/var/data/trekk.sqlite3`. Render: Disks → Snapshots are taken daily. To copy it
yourself, open Render's Shell and run:
```bash
python -c "import sqlite3; sqlite3.connect('/var/data/trekk.sqlite3').backup(sqlite3.connect('/var/data/backup.sqlite3'))"
```
Everything else on the disk (availability) rebuilds itself on the next check.
