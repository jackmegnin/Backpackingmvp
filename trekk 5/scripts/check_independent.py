"""Independent check: re-derive every shown trip straight from the spreadsheets (no TREKK code used).

usage: python -m trekk routes --network data/grand_canyon_network.xlsx --availability data/grand_canyon_availability.xlsx \
           --months 2026-11,2026-12,2027-01 --nights 3 --group 2 --difficulty Moderate --no-layovers --out results.json
       python scripts/check_independent.py results.json [network.xlsx] [availability.xlsx]
"""
import json, sys, openpyxl, datetime as dt
net = openpyxl.load_workbook(sys.argv[2] if len(sys.argv) > 2 else 'data/grand_canyon_network.xlsx', read_only=True, data_only=True)
av = openpyxl.load_workbook(sys.argv[3] if len(sys.argv) > 3 else 'data/grand_canyon_availability.xlsx', read_only=True, data_only=True)
links = {}
for r in list(net['Links'].iter_rows(values_only=True))[1:]:
    if r[0] and r[4] in ('Complete', 'Miles + camp elevations', 'River miles + camp elevations'):
        links[(r[1], r[2])] = (r[5], r[6], r[7]); links[(r[2], r[1])] = (r[5], r[7], r[6])
grid = list(av['Availability'].iter_rows(values_only=True)); hdr = grid[0]
groups = {}
for r in grid[2:]:
    if r[3]: groups[str(r[3])] = {hdr[i]: r[i] for i in range(4, len(hdr))}
people = {}
for r in list(av['Raw'].iter_rows(values_only=True))[1:]:
    if str(r[5]).startswith('People'): people[(str(r[0]), r[4][:10])] = r[7]
res = json.load(open(sys.argv[1])); group = res['query']['group']; bad = 0; n = 0
for tid, d in res['details'].items():
    n += 1
    codes = [p['code'] for p in d['permit']]
    s, e = tid.split('>')[0], tid.split('>')[-1].split('@')[0]
    stops = [s] + codes + [e]
    for i, (a, b) in enumerate(zip(stops, stops[1:])):
        row = d['itinerary'][i]
        if row.get('layover'):
            if a != b: bad += 1; print('layover mismatch', tid)
            continue
        if (a, b) not in links: bad += 1; print('no link', a, b, tid); continue
        mi, g, l = links[(a, b)]
        if (mi, g, l) != (row['miles'], row['elevation_gain_ft'], row['elevation_loss_ft']):
            bad += 1; print('numbers differ', a, b, (mi, g, l), row)
    for p in d['permit']:
        date = dt.date.fromisoformat(p['date']); key = f"{date.month}/{date.day}"
        gv = groups[p['division_id']].get(key); pv = people.get((p['division_id'], p['date']))
        is_open = isinstance(gv, int) and gv >= 1 and (pv or 0) >= group
        if p['status'] == 'open' and not (is_open and gv == p['spots']):
            bad += 1; print('night not open in grid', tid, p, gv, pv)
        if p['status'] == 'full' and is_open:
            bad += 1; print('night marked full but grid open', tid, p, gv)
    if round(sum(r.get('miles', 0) for r in d['itinerary']), 1) != d['stats']['miles']:
        bad += 1; print('total miles off', tid)
print(f'checked {n} trip pages against the raw sheets: {bad} problems')
