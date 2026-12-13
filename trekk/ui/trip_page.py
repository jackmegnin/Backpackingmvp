"""v7: one trip page from the map to the permit.

The top of the page is the one next step for this trip; the itinerary is always below it.
  * every night open      -> what to tap on Recreation.gov (and "I booked it")
  * a night is full       -> two choices: wait for it, then book; or book now and swap it later.
                             Only "book now" shows booking steps. Both turn on an alert.
  * not released yet      -> a reminder
  * alert already on      -> its status (and, if you chose to book now, the booking steps)

Progressive disclosure (Nielsen Norman Group, "Progressive Disclosure"): the first view holds only what this trip
needs next; anything else is one clearly labelled click away, and never more than two levels deep.
"""
from __future__ import annotations

import datetime as dt
from html import escape

from .. import engine as E
from .. import knowledge as K
from .. import release as R
from . import flow_pages as FP
from .flow_pages import (BODY, FOREST, HEAD, INK, INK2, INK3, LINE, LINE2, OCHRE_BG, OCHRE_INK, SAGE_BG, SAGE_INK,
                         SKY_BG, SKY_INK, SUNK, SURF, TONES, U, ic, name_of, plural, tile, trip_href)

PAGE_CSS = f"""<style>
.t-next .t-onlybook{{display:none}}
.t-next:has(input[name=mode][value=book]:checked) .t-onlybook{{display:block}}
body:has(.t-next input[name=mode][value=book]:checked) .t-lbl-wait{{display:none}}
body:has(.t-next input[name=mode][value=wait]:checked) .t-lbl-book{{display:none}}
.t-rec{{display:inline-flex;align-items:center;height:22px;padding:0 9px;border-radius:11px;background:{FOREST};color:#fff;font:700 11px {BODY};margin-left:8px;vertical-align:2px}}
.t-steps{{list-style:none;margin:0;padding:0}}
.t-steps li{{display:flex;gap:10px;align-items:flex-start;padding:7px 0;font:500 14px/1.4 {BODY};color:{INK}}}
.t-steps .t-n{{flex:none;width:24px;height:24px;border-radius:12px;background:{FOREST};color:#fff;font:800 12px {HEAD};display:inline-flex;align-items:center;justify-content:center}}
.t-alt{{display:block;font:500 12.5px/1.4 {BODY};color:{INK2};margin-top:2px}}
.t-more{{margin-top:6px}}
.t-more summary{{list-style:none;cursor:pointer;font:700 13.5px {BODY};color:{FOREST};display:inline-flex;align-items:center;gap:4px}}
.t-more summary::-webkit-details-marker{{display:none}}
</style>"""


NO_BOOKING = (f'<div style="font: 500 13px/1.45 {BODY}; color: {INK2}; margin: 2px 0 4px">TREKK can’t book permits for you, '
              f'so follow these steps:</div>')


def _people(n):
    return plural(n, 'person').replace('persons', 'people')


def _date(d):
    return f'{d:%a %b} {d.day}'


def _md(d):
    return f'{d:%b} {d.day}'


def full_nights(trip):
    return [i for i, x in enumerate(trip.nights) if x.status != E.OPEN]


def tight_nights(trip):
    """Open nights with only one site left: the reason to book now."""
    return [i for i, x in enumerate(trip.nights) if x.status == E.OPEN and x.spots <= 1]


def refund_deadline(trip):
    """NPS: the per-person nightly charge is refundable until 30 days before the start (if the permit isn't printed)."""
    return trip.start - dt.timedelta(days=30)


def recommend_book_now(trip):
    return bool(tight_nights(trip))


# ---------------------------------------------------------------- pieces
def status_card(net, trip, group, asof, today):
    """One line: where this trip stands right now."""
    state = R.permit_state(trip, today)
    sc = R.schedule(trip.start)
    n = len(trip.nights)
    full = full_nights(trip)
    tight = tight_nights(trip)
    if state == 'book':
        t = 'Your campsite is open' if n == 1 else f'All {n} campsites are open'
        sub = (f'Night {tight[0] + 1} has 1 site left · book soon' if len(tight) == 1 else
               f'{len(tight)} nights have 1 site left · book soon' if tight else f'For {_people(group)} · checked {asof}')
        tone, icon_ = ('low' if tight else 'open'), 'check'
    elif state == 'watch':
        t = (f'{name_of(net, trip.nights[full[0]].place)} is full on night {full[0] + 1}' if len(full) == 1
             else f'{len(full)} campsites are full')
        sub, tone, icon_ = f'For {_people(group)} · checked {asof}', 'full', 'bell'
    elif state == 'later':
        t, sub, tone, icon_ = f'Opens {_md(sc.public)}', 'Not released yet', 'later', 'clock'
    elif state == 'unknown':
        t, sub, tone, icon_ = f'Released {_md(sc.public)}', 'Not checked yet', 'later', 'info'
    elif state == 'walkup':
        t, sub, tone, icon_ = 'Walk-up permits only', 'Starts in the next 4 days: book in person at the Backcountry Information Center.', 'off', 'info'
    else:
        t, sub, tone, icon_ = 'A campsite can’t be booked', 'Pick another campsite on the map, or other dates.', 'off', 'info'
    bg, fg = TONES[tone]
    return (f'<div id="permit" style="display: flex; gap: 12px; align-items: center; padding: 13px 15px; border-radius: 18px; background: {bg}">'
            f'<span style="width: 36px; height: 36px; border-radius: 18px; background: {fg}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic(icon_, 19, "#FFFFFF", 2.6)}</span>'
            f'<div style="flex: 1 1 auto; min-width: 0"><div style="font: 800 15.5px/1.3 {BODY}">{t}</div><div style="font: 600 12.5px/1.4 {BODY}; color: {fg}">{sub}</div></div></div>')


def booking_steps(net, trip, group, det, subs=None, title='On Recreation.gov'):
    """Exactly what to tap. A full night gets the open campsites that fit that day instead."""
    subs = subs or {}
    g = det['booking_guide']
    hint = '' if g['starting_area_confirmed'] else '<span class="t-alt">Not there? Try the other starting areas.</span>'
    items = [f'Starting area: <b>{escape(FP.short_area(g["starting_area"]))}</b>{hint}', f'Group size: <b>{group}</b>']
    for i, x in enumerate(trip.nights):
        d = trip.start + dt.timedelta(days=i)
        nm = escape(name_of(net, x.place))
        if x.status == E.OPEN:
            big = 'large group' in (x.division_name or '').lower()
            extra = f'<span class="t-alt">Use the {escape(FP.row_label(x.division_name))} row (7+ people).</span>' if big else ''
            items.append(f'Night {i + 1}, {_date(d)}: <b>{nm}</b>{extra}')
        elif x.status == E.WALKUP:
            items.append(f'Night {i + 1}, {_date(d)}: {nm} is walk-up only')
        else:
            alts = subs.get(i) or []
            alt = (f'<span class="t-alt">Open that night: {", ".join(escape(a) for a in alts)}.</span>' if alts else
                   '<span class="t-alt">Pick any open campsite that night.</span>')
            items.append(f'Night {i + 1}, {_date(d)}: {nm} is full, so book another campsite for now{alt}')
    items.append('Tap <b>Book Now</b> and log in')
    lis = ''.join(f'<li><span class="t-n">{k + 1}</span><span>{t}</span></li>' for k, t in enumerate(items))
    return (f'<div style="font: 800 16px {HEAD}; margin-bottom: 2px">{title}</div>{NO_BOOKING}<ol class="t-steps">{lis}</ol>')


def swap_steps(net, trip, nights):
    """The night you waited for opened: change it on the permit you already hold."""
    rows = []
    for i in nights:
        d = trip.start + dt.timedelta(days=i)
        rows.append(f'Night {i + 1}, {_date(d)}: change it to <b>{escape(name_of(net, trip.nights[i].place))}</b>')
    items = ['On Recreation.gov, open <b>My Reservations</b> and pick this permit', 'Tap <b>Modify</b>'] + rows + [
        'Save the change before you print your permit']
    lis = ''.join(f'<li><span class="t-n">{k + 1}</span><span>{t}</span></li>' for k, t in enumerate(items))
    return f'<div style="font: 800 16px {HEAD}; margin-bottom: 2px">Swap it in</div>{NO_BOOKING}<ol class="t-steps">{lis}</ol>'


def refund_line(trip, group, today):
    nightly = E.FEE_PER_PERSON_NIGHT * group * len(trip.nights)
    dl = refund_deadline(trip)
    if today <= dl:
        return (f'Not the trip you wanted? Cancel by {_md(dl)} and get ${nightly:,} back '
                f'(the ${E.FEE_PER_PERMIT} permit fee isn’t refunded).')
    return f'Too late for a refund: the nightly fee (${nightly:,}) was refundable until {_md(dl)}.'


def choice_card(value, title, sub, on, recommended=False):
    rec = '<span class="t-rec">Suggested</span>' if recommended else ''
    return (f'<label class="t-choice"><input class="t-sr" type="radio" name="mode" value="{value}"{" checked" if on else ""}><span class="t-dot"></span>'
            f'<span style="display: flex; flex-direction: column; gap: 3px"><span style="font: 700 15.5px {BODY}; color: {INK}">{title}{rec}</span>'
            f'<span style="font: 500 13px/1.45 {BODY}; color: {INK2}">{sub}</span></span></label>')


def alert_on_card(net, trip, w):
    """The alert you already turned on for this trip."""
    to = []
    if w.get('sms_on') and w.get('phone'):
        from ..notify import pretty_phone
        to.append(f'text {pretty_phone(w["phone"])}')
    if w.get('email_on') and w.get('email'):
        to.append(f'email {escape(w["email"])}')
    later = (w.get('kind') or 'cancel') == 'later'
    if later:
        what = 'before permits open, then when your trip can be booked'
    else:
        names = [name_of(net, trip.nights[i].place) for i in full_nights(trip)]
        what = (f'when {escape(FP._and(names))} opens' if names else None)
    return (f'<div style="display: flex; gap: 12px; align-items: center; padding: 13px 15px; border-radius: 18px; background: {SKY_BG}">'
            f'<span style="width: 36px; height: 36px; border-radius: 18px; background: {SKY_INK}; display: inline-flex; align-items: center; justify-content: center; flex: none">{ic("bell", 19, "#FFFFFF", 2.6)}</span>'
            f'<div style="flex: 1 1 auto; min-width: 0"><div style="font: 800 15.5px/1.3 {BODY}">Alert on</div>'
            f'<div style="font: 600 12.5px/1.4 {BODY}; color: {SKY_INK}">'
            + (f'We’ll {" and ".join(to) or "message you"} {what}.' if what else 'It’s open now. Book it before someone else does.')
            + '</div></div>'
            f'<a href="/watch/{w["token"]}" style="font: 700 13.5px {BODY}; color: {SKY_INK}; flex: none">Manage</a></div>')


def flash_bar(text):
    return (f'<div role="status" style="padding: 11px 14px; border-radius: 14px; background: {SAGE_BG}; color: {SAGE_INK}; font: 700 13.5px {BODY}">{escape(text)}</div>') if text else ''


# ---------------------------------------------------------------- the page
def trip_page(net, q, trip, *, back_href, asof, share_url, ctx, pdf_href, watch=None, values=None, errors=None,
              flash=None, subs=None):
    ctx = ctx or {}
    plan, group = trip.plan, q.group_size
    today = ctx.get('today') or dt.date.today()
    det = E.detail(net, trip, group)
    state = R.permit_state(trip, today)
    v, errors = values or {}, errors or {}
    recgov = trip_href(q, plan.key, trip.start, '/go/recgov')
    after = trip_href(q, plan.key, trip.start, '/yourtrip')
    w = watch if watch and watch.get('status') == 'active' else None

    # ---- the next step ----------------------------------------------------------------------------------
    nxt, foot = [], ''
    nxt.append(flash_bar(flash))
    book_foot = FP.bar(FP.btn_primary('Open Recreation.gov', recgov, 'ext', attrs=FP.NEW_TAB)
                       + f'<a href="{after}" style="flex: none; font: 700 14.5px {BODY}; color: {FOREST}; text-decoration: none; padding: 0 4px">I booked it</a>')
    share_foot = FP.bar(f'<button type="button" data-share="{escape(share_url)}" data-title="{escape(det["name"])}" style="height: 52px; padding: 0 24px; border-radius: 26px; '
                        f'border: 1.5px solid {LINE2}; background: {SURF}; color: {INK}; font: 700 16px {BODY}; display: inline-flex; align-items: center; justify-content: center; gap: 10px; flex: 1 1 auto; cursor: pointer">'
                        f'{ic("share", 20, INK, 2.2)}<span>Share with your group</span></button>')
    if w:
        nxt.append(alert_on_card(net, trip, w))
        watched = [int(k) - 1 for k in (w.get('watch_nights') or '').split(',') if k.strip().isdigit()]
        swap = (w.get('mode') == 'part' and state == 'book' and watched
                and all(k < len(trip.nights) and trip.nights[k].status == E.OPEN for k in watched))
        if swap:
            nxt.append(FP.ccard(swap_steps(net, trip, watched) +
                                f'<details class="t-more"><summary>Haven’t booked yet? {ic("chev-d", 14, FOREST, 2.4)}</summary>'
                                f'<div style="padding-top: 6px">{booking_steps(net, trip, group, det, title="Book it all now")}</div></details>', 16))
            foot = book_foot
        elif w.get('mode') == 'part' and state in ('book', 'watch'):
            nxt.append(FP.ccard(booking_steps(net, trip, group, det, subs, 'Book it now') +
                                f'<div style="margin-top: 8px; font: 500 12.5px/1.45 {BODY}; color: {INK2}">{escape(refund_line(trip, group, today))}</div>', 16))
            foot = book_foot
        elif state == 'book':
            nxt.append(status_card(net, trip, group, asof, today))
            nxt.append(FP.ccard(booking_steps(net, trip, group, det), 16))
            foot = book_foot
        else:
            foot = share_foot
    elif state == 'book':
        nxt.append(status_card(net, trip, group, asof, today))
        nxt.append(FP.ccard(booking_steps(net, trip, group, det), 16))
        foot = book_foot
    elif state in ('watch', 'later', 'unknown'):
        nxt.append(status_card(net, trip, group, asof, today))
        kind = 'later' if state == 'later' else 'cancel'
        hidden = ''.join(f'<input type="hidden" name="{a}" value="{escape(str(b))}">' for a, b in
                         (('p', plan.key), ('t', trip.start.isoformat()), ('g', group), ('qs', q.qs()), ('kind', kind)))
        body = ''
        if state == 'watch':
            full = full_nights(trip)
            names = FP._and([name_of(net, trip.nights[i].place) for i in full])
            rec_book = recommend_book_now(trip)
            mode = v.get('mode') or ('book' if rec_book else 'wait')
            tight = tight_nights(trip)
            why = (f' Night {tight[0] + 1} has only 1 site left.' if len(tight) == 1 else
                   f' {len(tight)} nights have only 1 site left.' if tight else '')
            body += ('<div role="radiogroup" aria-label="When to book" style="display: flex; flex-direction: column; gap: 8px">'
                     + choice_card('wait', 'Wait, then book it all', f'We alert you when {escape(names)} opens.', mode == 'wait', not rec_book)
                     + choice_card('book', 'Book now, swap it later', f'Hold the other campsites today. We alert you when {escape(names)} opens.{why}',
                                   mode == 'book', rec_book)
                     + '</div>')
            body += (f'<div class="t-onlybook">' + FP.ccard(booking_steps(net, trip, group, det, subs, 'What you’ll book')
                     + f'<div style="margin-top: 8px; font: 500 12.5px/1.45 {BODY}; color: {INK2}">{escape(refund_line(trip, group, today))}</div>', 16) + '</div>')
        else:
            body += ('<input type="hidden" name="mode" value="wait">'
                     f'<details class="t-more"><summary>How the release works {ic("chev-d", 14, FOREST, 2.4)}</summary>'
                     f'<div style="padding-top: 6px">{FP.release_steps(trip, today)}</div></details>')
        body += (f'<div style="font: 800 16px {HEAD}; padding: 6px 2px 0">{"Remind me by" if state == "later" else "Alert me by"}</div>'
                 + FP.alert_block(v, errors))
        nxt.append(f'<form id="watchform" method="post" action="/watch" novalidate style="display: flex; flex-direction: column; gap: 10px; margin: 0">{hidden}{body}</form>')
        if state == 'watch':
            foot = FP.bar(f'<button type="submit" form="watchform" style="height: 52px; padding: 0 24px; border-radius: 26px; border: none; background: {FOREST}; color: #FFFFFF; '
                          f'font: 700 16px {BODY}; display: inline-flex; align-items: center; justify-content: center; gap: 10px; cursor: pointer; box-sizing: border-box; flex: 1 1 auto">'
                          f'{ic("bell", 20, "#FFFFFF", 2.4)}<span class="t-lbl-wait">Turn on alert</span><span class="t-lbl-book">Turn on alert, then book</span></button>')
        else:
            foot = FP.bar(FP.btn_submit('Get reminders' if state == 'later' else 'Turn on alert', 'watchform'))
    else:
        nxt.append(status_card(net, trip, group, asof, today))
        if state == 'closed' and any(x.status == E.WALKUP for x in trip.nights):
            nxt.append(FP.walkup_block(trip, today))
        foot = FP.bar(FP.btn_primary('Find other dates', U('/route', q, r=FP.folder_id(plan)), 'cal'))

    # ---- the itinerary ----------------------------------------------------------------------------------
    opened = set(ctx.get('open') or ())
    here = lambda sec: trip_href(q, plan.key, trip.start, '/trip') + f'&open={sec}#{sec}'
    wl = K.wildlife()
    a_ = K.access_for(plan.start)
    total = det['cost']['total']
    folds = (f'<div id="animals">{FP.fold("info", OCHRE_BG, OCHRE_INK, "Animals &amp; food", " and ".join(a["name"].lower() for a in wl["animals"][:2]).capitalize() + " · animal-proof bag", here("animals"), "animals" in opened, FP.animals_inner())}</div>'
             + f'<div id="access">{FP.fold("bus", SUNK, INK, "Parking &amp; shuttle", escape(a_["short"]) if a_ else "Parking and roads", here("access"), "access" in opened, FP.access_compact(net, plan))}</div>'
             + f'<div id="cost">{FP.fold("tag", SUNK, INK, f"${total:,} for {_people(group)}", "Permit and camping fees", here("cost"), "cost" in opened, FP.cost_rows(det, group, len(trip.nights)))}</div>')
    explore = U('/plan', q, bs=plan.start, bc=','.join(plan.camps), be=plan.end, bt=trip.start.isoformat())
    hero = FP.detail_map_plain(plan, back_href, share_url)
    open_map = (f'<a href="{explore}" style="height: 36px; padding: 0 13px; border-radius: 18px; border: 1.5px solid {LINE2}; background: {SURF}; '
                f'display: inline-flex; align-items: center; gap: 6px; font: 700 13px {BODY}; color: {INK}; text-decoration: none; flex: none">{ic("map", 16, INK, 2.2)}Open map</a>')
    pdf = (f'<a href="{pdf_href}" download style="align-self: flex-start; display: inline-flex; align-items: center; gap: 6px; font: 700 13.5px {BODY}; color: {FOREST}; '
           f'text-decoration: none; padding: 4px 2px">{ic("copy", 16, FOREST, 2.2)}Download itinerary (PDF)</a>')
    content = (f'{FP.DAYS_CSS}{PAGE_CSS}<div class="t-hero">{hero}</div>'
               f'<div class="t-ttl" style="padding: 16px 16px 0; display: flex; flex-direction: column; gap: 4px">'
               f'<div style="display: flex; align-items: flex-start; justify-content: space-between; gap: 10px"><h1 style="margin: 0; font: 800 27px/1.1 {HEAD}; letter-spacing: -0.02em">{det["name"]}</h1>{open_map}</div>'
               f'<div style="font: 600 14px {BODY}; color: {INK2}">{FP.long_range(trip.start, trip.end)} · {_people(group)}</div></div>'
               f'<div class="t-first t-next" id="next" style="padding: 14px 16px 0; display: flex; flex-direction: column; gap: 10px">{"".join(nxt)}</div>'
               f'<div style="padding: 18px 16px 0; display: flex; flex-direction: column; gap: 10px">'
               f'{FP.trip_days(net, plan, trip, ctx, today)}{FP.conditions_boxes(net, plan, ctx)}{FP.glance_card(net, plan, trip, ctx, det)}</div>'
               f'<div style="padding: 10px 16px 28px; display: flex; flex-direction: column; gap: 10px">{folds}{pdf}{FP.research_card()}</div>')
    return FP.phone(f'TREKK · {det["name"]}', '', content, foot)
