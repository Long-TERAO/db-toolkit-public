#!/usr/bin/env python3
"""Make DB's extra zone-unit "Air Loop" a fresh-air (100 % OA) system (toolkit v7.7, Project F 12 Dec 2026).
DB hangs FCU / VRF / PTAC zone groups on an extra CAV "Air Loop" that autosizes to the zone cooling loads
(Project F: 27.8 m3/s, double cooling). This sets each zone terminal to the zone's outdoor air and the loop to the sum.
usage: fresh_air_loop.py final.xml Proposed.idf eplusout.eio out.xml [--loop "Air Loop"]
  Proposed.idf = the user's DB export of final.xml; eplusout.eio from any run of it (design days are enough).
Zone OA = DesignSpecification:OutdoorAir per person x occupants (eio People Internal Gains) + per area x floor area
(eio Zone Information) + per zone. Writes the terminal MaximumAirFlowRate per zone (min 0.001 m3/s), then prints the
apply_db_hvac edits for loop / AHU (Recirculation 0) / OA system / supply fan; apply them with apply_db_hvac.py --edits."""
import re, sys, json, html
xf, idf, eio, out = sys.argv[1:5]; loop = sys.argv[sys.argv.index('--loop') + 1] if '--loop' in sys.argv else 'Air Loop'
s = open(idf, encoding='latin-1').read().replace('\r', '')
fld = lambda o: [re.sub(r'!.*', '', l).strip().rstrip(',').rstrip(';').strip() for l in o.split('\n') if re.sub(r'!.*', '', l).strip()]
area, occ, oa = {}, {}, {}
for l in open(eio):
    p = [q.strip() for q in l.split(',')]
    if l.startswith(' Zone Information,') and len(p) > 22 and p[1] != 'Zone Name': area[p[1].upper()] = float(p[22])
    if l.startswith(' People Internal Gains Nominal,') and p[1] != 'Name': occ[p[3].upper()] = occ.get(p[3].upper(), 0) + float(p[5])
for o in re.findall(r'^DesignSpecification:OutdoorAir,\n(.*?);', s, re.S | re.M):
    f = fld(o); oa[f[0].upper().replace(' DESIGN SPECIFICATION OUTDOOR AIR OBJECT', '')] = [float(v or 0) for v in f[2:5]]
e2t = {m.group(2).upper(): m.group(1).strip() for m in re.finditer(r'^! [^\n]* - ([^\n]+)\nZone, ([^,]+),', s, re.M)}
q = {}
for o in re.split(r'\n(?=\S)', s):
    if o.startswith('AirTerminal:SingleDuct') and re.search(r'%s Zone Splitter Outlet Node \d+' % re.escape(loop), o):
        z = o.split('\n')[1].strip().split(',')[0].replace(' Single Duct CAV No Reheat', '').upper()
        pp, pa, pz = oa.get(z, [0, 0, 0]); q[e2t.get(z, z)] = max(0.001, pp * occ.get(z, 0) + pa * area.get(z, 0) + pz)
x = open(xf, encoding='iso-8859-15', newline='').read()
Z = {}
for zm in re.finditer(r'<Zone parentZoneHandle="(\d+)"', x):
    t = re.findall(r'<Attribute key="Title">([^<]*)</Attribute>', x[zm.start():x.find('</Zone>', zm.start())])
    if t: Z[zm.group(1)] = html.unescape(t[-1])
N0 = x.index('<HVACNetwork>'); N1 = x.index('</HVACNetwork>'); n = [0]
def adu(m):
    z = Z.get(m.group(1)); s_ = m.group(0)
    if z in q and 'Single Duct CAV No Reheat' in s_ and 'name="MaximumAirFlowRate"' in s_:
        n[0] += 1; s_ = re.sub(r'(<Attribute name="MaximumAirFlowRate">)[^<]*(<)', lambda k: k.group(1) + '%.4f' % q[z] + k.group(2), s_, count=1)
    return s_
x = x[:N0] + re.sub(r'<HVACAttributeList buildingZoneHandle="(\d+)">.*?</HVACAttributeList>', adu, x[N0:N1], flags=re.S) + x[N1:]
tot = round(sum(q.values()), 3)
open(out, 'w', encoding='iso-8859-15', newline='').write(x)
print(f'{len(q)} zones on "{loop}", {n[0]} terminal records set, total OA {tot} m3/s')
E = [{"select": {"tag": "^HVACLoop$", "title": "^%s$" % loop}, "set": {"DesignSupplyAirFlowRate": str(tot), "DesignOutdoorAirFlowRate": str(tot)}, "expect": 1},
     {"select": {"tag": "^HVACComponent$", "title": "^%s AHU$" % loop}, "set": {"DesignSupplyAirFlowRate": str(tot), "Recirculation": "0", "HeatRecovery": "0"}, "expect": 1},
     {"select": {"tag": "OutdoorAirSystem", "title": "^%s AHU Outdoor air system$" % loop}, "set": {"MinimumOutdoorAirFlowRate": str(tot)}, "expect": 1},
     {"select": {"tag": "AirHandlingUnitHVACComponent", "title": "^%s AHU Supply Fan$" % loop}, "set": {"MaximumFlowRate": str(tot)}, "expect": 1}]
json.dump(E, open(out + '.edits.json', 'w'), indent=1); print('edits ->', out + '.edits.json')
