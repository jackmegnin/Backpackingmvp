"""
Fill unrated links in the Grand Canyon network from verified sources.

Builds data/grand_canyon_network.xlsx (the filled "v3" network) from data/source/grand_canyon_network_original.xlsx.

Rules
-----
* Miles come from a published source (NPS first; Recreation.gov's own number is kept
  when it is the larger, the same rule as the workbook's Conflicts tab).
* Gain / loss on these links = elevation of tonight's camp minus last night's camp (or
  the trailhead). Ups and downs in between are not counted, so difficulty is a floor.
* Every elevation has a primary source and, where one exists, a second source that agrees.
* Two new statuses:
    'Miles + camp elevations'        a real trail/route with published miles
    'River miles + camp elevations'  camp-to-camp along the Colorado River, distance = river
                                     miles from the NPS river campsite list. No source publishes
                                     a walking distance, and the shoreline may not be passable.
                                     The route finder ignores these unless asked.
"""
import sys
from pathlib import Path

import openpyxl
from collections import Counter
from copy import copy
from openpyxl.styles import Font, PatternFill, Alignment

DATA = Path(__file__).resolve().parent.parent / "data"
# usage: python scripts/fill_network.py [original.xlsx] [output.xlsx]
SRC_IN = sys.argv[1] if len(sys.argv) > 1 else str(DATA / "source" / "grand_canyon_network_original.xlsx")
SRC_OUT = sys.argv[2] if len(sys.argv) > 2 else str(DATA / "grand_canyon_network.xlsx")
TRAIL, RIVER = "Miles + camp elevations", "River miles + camp elevations"

S = {  # sources
    "nps_south_canyon": "https://www.nps.gov/grca/planyourvisit/upload/South_Canyon.pdf",
    "nps_kanab": "https://www.nps.gov/grca/planyourvisit/upload/Kanab_Creek.pdf",
    "nps_clear_creek": "https://www.nps.gov/grca/planyourvisit/upload/Clear_Creek.pdf",
    "nps_north_kaibab": "https://www.nps.gov/grca/planyourvisit/upload/North_Kaibab_Trail.pdf",
    "nps_rider": "https://www.nps.gov/grca/planyourvisit/upload/Rider_Canyon.pdf",
    "nps_soap": "https://www.nps.gov/grca/planyourvisit/upload/Soap_Canyon.pdf",
    "nps_powell": "https://www.nps.gov/grca/planyourvisit/upload/Powell_Plateau.pdf",
    "nps_north_bass": "https://www.nps.gov/grca/planyourvisit/upload/North_Bass.pdf",
    "nps_cape_final": "https://www.nps.gov/places/000/cape-final-trail.htm",
    "nps_day_hiking": "https://www.nps.gov/grca/planyourvisit/day-hiking.htm",
    "nps_river_camps": "https://www.nps.gov/grca/learn/management/upload/2011campsitelist.pdf",
    "nps_nankoweap": "https://www.nps.gov/grca/planyourvisit/upload/nankoweap_trail.pdf",
    "nps_tanner": "https://www.nps.gov/grca/planyourvisit/upload/Tanner_Trail.pdf",
    "nps_escalante": "https://www.nps.gov/grca/planyourvisit/upload/Escalante_Route.pdf",
    "wiki_rapids": "https://en.wikipedia.org/wiki/List_of_Grand_Canyon_rapids_and_features",
    "wiki_cape_final": "https://en.wikipedia.org/wiki/Cape_Final_Trail",
    "haz_rider": "https://www.hikearizona.com/decoder.php?ZTN=958",
    "haz_soap": "https://www.hikearizona.com/decoder.php?ZTN=399",
    "haz_cape_final": "https://www.hikearizona.com/decoder.php?ZTN=601",
    "haz_waldron": "https://www.hikearizona.com/decoder.php?ZTN=1007",
    "trailforks_cape_final": "https://www.trailforks.com/trails/cape-final/",
    "allhikers_waldron": "https://www.allhikers.com/Hiking/Trail-Descriptions/Waldron-Trail/Waldron-Trail.htm",
    "richoward": "http://richoward.com/Grand.Canyon/index.html",
}
usgs = lambda lat, lon: f"https://epqs.nationalmap.gov/v1/json?x={lon}&y={lat}&units=Feet&wkid=4326"

# ---------------------------------------------------------------------------------------
# Elevations (ft). key -> (value, what the point is, primary source, confirmation or None)
# key may be a place code, trailhead id or node id; it is written to Nodes and, for
# places/trailheads, to their own tab too.
# ---------------------------------------------------------------------------------------
E = {
    # --- from round 1 (NPS) ---
    "TH-SC": (5300, "South Canyon rim", S["nps_south_canyon"], None),
    "AC9": (2850, "South Canyon at the river", S["nps_south_canyon"], f"USGS 2,890 ft at the Recreation.gov point {usgs(36.503238, -111.857993)}"),
    "TH-SOW": (6200, "Sowats Point", S["nps_kanab"], None),
    "LA9-KH": (4200, "Kwagunt Hollow", S["nps_kanab"], None),
    "LA9-RV": (1920, "Kanab Creek at the river", S["nps_kanab"], None),
    "LA9-SH": (3000, "Scotty's Hollow", S["nps_kanab"], None),
    "AK9-CC": (3600, "Clear Creek", S["nps_clear_creek"], None),
    "AJ9": (4875, "Cheyava Falls", S["nps_clear_creek"], None),
    # --- miles-only links ---
    "TH-RID": (4560, "Rider Canyon trailhead", S["nps_rider"], f"HikeArizona 4,638 ft {S['haz_rider']}"),
    "AB9": (3010, "Rider Canyon at the river (House Rock)", S["nps_rider"], f"USGS 3,018 ft {usgs(36.67383, -111.741187)}; richoward.com 3,000 ft"),
    "TH-SOAP": (4220, "Soap Canyon rim trailhead", S["nps_soap"], f"HikeArizona 4,197 ft {S['haz_soap']}"),
    "AB0": (3050, "Soap Creek at the river", S["nps_soap"], f"USGS 3,077 ft {usgs(36.739131, -111.69587)}"),
    "AT9": (7650, "Powell Plateau (where the trail tops out)", S["nps_powell"], f"USGS 7,311 ft at the Recreation.gov marker inside the area {usgs(36.299235, -112.389534)} (lower: plateau interior)"),
    "WP-MUAVN": (6700, "Muav Saddle", S["nps_north_bass"], f"NPS Powell Plateau brochure 6,711 ft {S['nps_powell']}"),
    "TH-CF": (7857, "Cape Final trailhead", S["haz_cape_final"], f"Trailforks 7,857 ft {S['trailforks_cape_final']}"),
    "NA1": (7886, "Cape Final campsite", usgs(36.142536, -111.908478), f"Trailforks trail end 7,890 ft; Wikipedia 7,916 ft {S['wiki_cape_final']}"),
    "TH-ER": (6430, "Waldron / Eremita Mesa trailhead parking", S["haz_waldron"], f"AllHikers 6,420 ft {S['allhikers_waldron']}"),
    "SC9": (6539, "Eremita Mesa (Recreation.gov point)", usgs(36.083188, -112.285251), None),
    # --- river-level camps (Recreation.gov point is at the river; USGS) ---
    "AA9": (3103, "Badger camp at the river", usgs(36.774372, -111.658356), "richoward.com 3,075 ft at Badger Creek Rapid"),
    "SI9": (3084, "Jackass camp at the river", usgs(36.771766, -111.655883), None),
    "SH9": (3085, "Saltwater Wash camp at the river", usgs(36.728892, -111.693939), None),
    "SF9": (2841, "Eminence camp at the river", usgs(36.386803, -111.849081), None),
    "AD9": (2857, "Saddle Canyon mouth at the river", usgs(36.36896, -111.88912), "coordinates from richoward.com mile 47.4"),
    # --- river camps whose Recreation.gov point is high in the area: river level interpolated ---
    "SG9": (2876, "Shinumo Wash camp (river level, interpolated)", "interpolated: House Rock 3,010 ft (mile 17.2) to South Canyon 2,850 ft (mile 31.9), NPS", None),
    "AF9": (2668, "Lava Canyon / Chuar camp (river level, interpolated)", "interpolated: Nankoweap river 2,760 ft (mile 52.4) to Tanner Beach 2,650 ft (mile 68.5), NPS", None),
    "AG9": (2605, "Unkar camp (river level, interpolated)", "interpolated: Tanner Beach 2,650 ft (mile 68.5) to Hance Rapids 2,550 ft (mile 77.1), NPS", None),
}
PLACE_POINT = {"AC9": "AC9", "LA9": "LA9-KH", "AJ9": "AJ9", "AB9": "AB9", "AB0": "AB0", "AT9": "AT9",
               "NA1": "NA1", "SC9": "SC9", "AA9": "AA9", "SI9": "SI9", "SH9": "SH9", "SF9": "SF9",
               "AD9": "AD9", "SG9": "SG9", "AF9": "AF9", "AG9": "AG9"}

# ---------------------------------------------------------------------------------------
# Links. link_id -> (status, miles, from_key, to_key, route_node_ids or None (keep),
#                    miles source, confirmation, note, closed_2026)
# ---------------------------------------------------------------------------------------
L = {
    "TH-SC__AC9": (TRAIL, 6.5, "TH-SC", "AC9", "TH-SC,AC9", S["nps_south_canyon"], "Recreation.gov 6.5 mi",
                   "NPS: Rim (5300 ft) to Colorado River (2850 ft) 6.5 mi", False),
    "TH-SOW__LA9": (TRAIL, 5.0, "TH-SOW", "LA9-KH", "TH-SOW,LA9-KH", S["nps_kanab"], "Recreation.gov 4.8 mi (to Mountain Sheep Spring)",
                    "NPS: Kwagunt Hollow (4200 ft) to Sowats Point (6200 ft) 5 mi; larger distance kept", False),
    "AJ9__AK9": (TRAIL, 5.0, "AJ9", "AK9-CC", "AJ9,AK9-CC", S["nps_clear_creek"], None,
                 "NPS: Clear Creek (3600 ft) to Cheyava Falls (4875 ft) 5.0 mi up the creek bed", False),
    "CCG__NC9": (TRAIL, 6.8, "CCG", "TH-NK", "CCG,TH-NK", S["nps_north_kaibab"], None,
                 "NPS: North Kaibab trailhead (8241 ft) to Cottonwood (4080 ft) 6.8 mi; Ken Patrick area starts at the "
                 "trailhead. Ken Patrick (west) CLOSED in 2026.", True),
    "TH-RID__AB9": (TRAIL, 4.0, "TH-RID", "AB9", None, S["nps_rider"], "Recreation.gov 4.0 mi; HikeArizona 7.1 mi round trip",
                    "NPS: Trailhead (4560 ft) to Colorado River (3010 ft) 4 mi", False),
    "TH-SOAP__AB0": (TRAIL, 4.5, "TH-SOAP", "AB0", None, S["nps_soap"], "Recreation.gov 4.5 mi; HikeArizona 8 mi round trip",
                     "NPS: Rim (4220 ft) to Colorado River (3050 ft) approximately 4.5 mi", False),
    "TH-SWP__AT9": (TRAIL, 2.0, "TH-SWP", "AT9", None, "Recreation.gov 2.0 mi", f"NPS 1.5 mi Swamp Point to Powell Plateau {S['nps_powell']}",
                    "Larger distance kept. Real profile: about 800 ft down to Muav Saddle, then about 950 ft up; "
                    "camp-to-camp shows only +150 ft.", False),
    "AS9__AT9": (TRAIL, 10.3, "AS9-SC", "AT9", None, "Recreation.gov 10.3 mi",
                 f"NPS: Swamp Point to Shinumo Creek 10.3 mi, Swamp Point to Muav Saddle 1.0 mi, to Powell Plateau 1.5 mi "
                 f"-> Shinumo Creek to Powell Plateau about 9.8 mi {S['nps_north_bass']}",
                 "Shinumo Creek (2800 ft) up to Powell Plateau (7650 ft)", False),
    "TH-CF__NA1": (TRAIL, 2.1, "TH-CF", "NA1", None, S["nps_cape_final"], "HikeArizona 2.1 mi; Trailforks 2.1 mi",
                   "NPS: 'Elevation change: 465 feet'; HikeArizona accumulated gain 292 ft; camp-to-camp +29 ft", False),
    "TH-ER__SC9": (TRAIL, 3.5, "TH-ER", "SC9", None, "Recreation.gov 3.5 mi (walk on closed Boundary Road)", None,
                   "Trailhead elevation from guidebooks; Eremita Mesa from USGS at the Recreation.gov point", False),
}
# River pairs: (from, to) -> (river mile from, river mile to, side) from the NPS river campsite list
RIVER_PAIRS = {
    "AA9__AB0": (8.1, 11.3, "R"), "AA9__AB9": (8.1, 17.2, "R"), "AB0__AB9": (11.3, 17.2, "R"),
    "AB0__AC9": (11.3, 31.9, "R"), "AB9__AC9": (17.2, 31.9, "R"), "AC9__AD9": (31.9, 47.5, "R"),
    "AD9__AE9": (47.5, 53.4, "R"), "AE9__AF9": (53.4, 65.9, "R"), "AF9__AG9": (65.9, 72.4, "R"),
    "SH9__SI9": (8.1, 12.1, "L"), "SG9__SH9": (12.1, 29.5, "L"), "SF9__SG9": (29.5, 44.5, "L"),
}
for lid, (m1, m2, side) in RIVER_PAIRS.items():
    a, b = lid.split("__")
    L[lid] = (RIVER, round(abs(m2 - m1), 1), a, b, f"{a},{b}", S["nps_river_camps"],
              f"Wikipedia river miles agree within 0.4 mi {S['wiki_rapids']}",
              f"Both camps on river {'right' if side == 'R' else 'left'}; river miles {m1} to {m2}. "
              "No source publishes a walking distance; shoreline travel may need scrambling, swims or a packraft.", False)

# Links left out on purpose, with evidence
EXPLAIN = {
    "AA9__SI9": ("River crossing", "Badger is river right (mile 8.1), Jackass river left (mile 8.1): needs a boat."),
}
RIM = set("NA0 NA1 NB9 NC9 ND9 NF9 NG9 NH1 NJ0 NJ1 NJ2 NK9 NL9 NM9 NN9 NRH NRR NCG "
          "SA9 SB9 SC9 SE0 SE1 SE2 SE3 TCG LC9 LB9 LI9".split())
HIGH_MARKER = {"AF9": 6534, "AG9": 5550, "AH9": 5278, "SG9": 3486, "AD9": 3457, "AU9": 4975, "BS9": 4200,
               "BT9": 2849, "BU9": 3264, "AZ9": 3394}  # USGS at the Recreation.gov point


def effort(miles, gain, loss, e):
    a = 20.897 / (8e-21 * e**5 - 2e-16 * e**4 + 2e-12 * e**3 + 4e-9 * e**2 - 0.0008 * e + 20.897)
    return miles**1.5 / 7.3 + (2 / 3 * gain * a**3 + 1 / 3 * loss) * 0.001


def main():
    wb = openpyxl.load_workbook(SRC_IN)
    H = lambda ws: {c.value: i + 1 for i, c in enumerate(ws[1])}
    places, links, nodes, ths = wb["Places"], wb["Links"], wb["Nodes"], wb["Trailheads"]
    Hp, Hl, Hn, Ht = H(places), H(links), H(nodes), H(ths)
    rows = lambda ws, H, col: {ws.cell(r, H[col]).value: r for r in range(2, ws.max_row + 1) if ws.cell(r, H[col]).value}
    prow, nrow, trow = rows(places, Hp, "place_code"), rows(nodes, Hn, "node_id"), rows(ths, Ht, "trailhead_id")
    values = []

    def put_node(key, v, what, src):
        if key not in nrow:  # new node
            r = nodes.max_row + 1
            for k in Hn:
                nodes.cell(r, Hn[k])._style = copy(nodes.cell(r - 1, Hn[k])._style)
            nodes.cell(r, Hn["node_id"]).value = key
            nodes.cell(r, Hn["name"]).value = what
            nodes.cell(r, Hn["type"]).value = "trailhead" if key.startswith("TH-") else "camp"
            if key in prow:
                nodes.cell(r, Hn["place_code"]).value = key
                if key in ("AA9", "SI9", "SH9", "SF9"):
                    nodes.cell(r, Hn["lat"]).value = places.cell(prow[key], Hp["lat"]).value
                    nodes.cell(r, Hn["lon"]).value = places.cell(prow[key], Hp["lon"]).value
                if key == "AD9":
                    nodes.cell(r, Hn["lat"]).value, nodes.cell(r, Hn["lon"]).value = 36.36896, -111.88912
            nrow[key] = r
        r = nrow[key]
        if nodes.cell(r, Hn["elevation_ft"]).value in (None, ""):
            nodes.cell(r, Hn["elevation_ft"]).value = v
            nodes.cell(r, Hn["elevation_source"]).value = src if len(src) < 120 else src[:117] + "..."

    for key, (v, what, src, conf) in E.items():
        put_node(key, v, what, src)
        if key in trow and not ths.cell(trow[key], Ht["elevation_ft"]).value:
            ths.cell(trow[key], Ht["elevation_ft"]).value = v
        values.append((key, v, what, src, conf or ""))
    for pc, key in PLACE_POINT.items():
        if not places.cell(prow[pc], Hp["elevation_ft"]).value:
            places.cell(prow[pc], Hp["elevation_ft"]).value = E[key][0]

    def elev(key):
        if key in E:
            return E[key][0]
        if key in nrow and nodes.cell(nrow[key], Hn["elevation_ft"]).value:
            return nodes.cell(nrow[key], Hn["elevation_ft"]).value
        if key in trow and ths.cell(trow[key], Ht["elevation_ft"]).value:
            return ths.cell(trow[key], Ht["elevation_ft"]).value
        return places.cell(prow[key], Hp["elevation_ft"]).value

    filled, left = [], []
    for r in range(2, links.max_row + 1):
        lid = links.cell(r, Hl["link_id"]).value
        st = links.cell(r, Hl["status"]).value
        if not lid or st == "Complete":
            continue
        a, b = links.cell(r, Hl["from_id"]).value, links.cell(r, Hl["to_id"]).value
        if lid in L:
            status, mi, ka, kb, route, src, conf, note, closed = L[lid]
            ea, eb = elev(ka), elev(kb)
            gain, loss, avg = max(eb - ea, 0), max(ea - eb, 0), round((ea + eb) / 2)
            if route is None:
                route = links.cell(r, Hl["route_node_ids"]).value
                ids = route.split(",")
                ids[0], ids[-1] = ka, kb          # endpoints carry the camp elevations
                route = ",".join(ids)
            vals = dict(status=status, miles=mi, gain_ft=gain, loss_ft=loss, avg_elev_ft=avg, low_ft=min(ea, eb),
                        high_ft=max(ea, eb), effort_forward=round(effort(mi, gain, loss, avg), 2),
                        effort_reverse=round(effort(mi, loss, gain, avg), 2), route_node_ids=route,
                        distance_sources=f"{mi} | {src}" + (" | CLOSED 2026" if closed else ""))
            for k, v in vals.items():
                links.cell(r, Hl[k]).value = v
            filled.append((lid, status, mi, ea, eb, gain, loss, vals["effort_forward"], "yes" if closed else "",
                           note, src, conf or ""))
        else:
            if lid in EXPLAIN:
                cat, why = EXPLAIN[lid]
            elif {a, b} & {"CBG", "CCG"}:
                cat, why = ("North Kaibab to a North Rim area",
                            "Miles published only to the North Kaibab trailhead; North Rim developed area, Widforss, "
                            "Uncle Jim and Ken Patrick (west) closed in 2026.")
            elif a in RIM and b in RIM:
                cat, why = ("Rim to rim (usually a drive)",
                            "Both rim-top areas on park dirt roads; the move is normally a drive. Needs driving "
                            "distances, not hiking miles.")
            else:
                hi = [f"{x} USGS {HIGH_MARKER[x]:,} ft" for x in (a, b) if x in HIGH_MARKER]
                cat, why = ("Off-trail route, no published distance",
                            "Wild/Primitive cross-country or lower-canyon river corridor. No NPS, guidebook or "
                            "trail-app distance found." + (" Recreation.gov point sits high inside the area ("
                                                            + "; ".join(hi) + "), so camp elevation is unknown." if hi else ""))
            left.append((lid, a, b, st, cat, why))

    for name in ("NPS fill", "Not filled", "NPS values"):
        if name in wb.sheetnames:
            del wb[name]
    hf, hb = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A2E")

    def tab(name, cols, data, widths):
        ws = wb.create_sheet(name)
        ws.append(cols)
        for c in ws[1]:
            c.font, c.fill = hf, hb
        for d in data:
            ws.append(list(d))
        for i, w in enumerate(widths):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i + 1)].width = w
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "B2"

    tab("Fill log", ["link_id", "status", "miles", "from_elev_ft", "to_elev_ft", "gain_ft", "loss_ft",
                     "effort_forward", "closed_2026", "note", "miles source", "confirmed by"],
        filled, [14, 26, 7, 11, 10, 8, 8, 12, 10, 60, 50, 50])
    tab("Elevation sources", ["node / place", "elevation_ft", "what", "primary source", "confirmed by"],
        values, [12, 12, 40, 60, 60])
    tab("Not filled", ["link_id", "from_id", "to_id", "status", "category", "why"], left, [14, 9, 9, 14, 34, 100])

    rd = wb["README"]
    rd.append([None])
    rd.append(["V3 (2026-11-18): FILLED FROM VERIFIED SOURCES"])
    rd.append([f"'{TRAIL}': published trail/route miles; gain/loss = tonight's camp minus last night's camp."])
    rd.append([f"'{RIVER}': camp-to-camp along the river; distance = NPS river-campsite-list river miles. "
               "Not a walking distance; the route finder skips these unless asked."])
    rd.append(["Tabs: 'Fill log' (each filled link, sources, second source), 'Elevation sources' (every elevation "
               "added), 'Not filled' (every link still unrated, with reason)."])
    wb.save(SRC_OUT)
    print(f"filled {len(filled)}:", Counter(f[1] for f in filled))
    print(f"not filled {len(left)}:", Counter(x[4] for x in left))


if __name__ == "__main__":
    main()
