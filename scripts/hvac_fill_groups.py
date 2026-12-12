#!/usr/bin/env python3
"""Fill DB 7.3 Detailed-HVAC zone groups with zones, each group cloned from ITS OWN first zone (toolkit v7.6).
Works when groups differ (ADU only, fan coil, VRF, packaged terminal...), unlike hvac_transplant.py which clones one template.
usage: hvac_fill_groups.py export.xml plan.json out.xml [--dry-run]
plan.json: {"<zone already in the group (DB title)>": {"zones": ["GF Production 2a", ...], "flows_ls": {"GF Production 2a": 1234}}, ...}
The group is found by the zone the user put in it. Zones listed are added (the seed zone stays unless "drop_seed": true).
Per-zone records = every <HVACAttributeList buildingZoneHandle="seed"> inside the group, cloned with the new handle and the
zone label (BLOCKTITLE:ZONETITLE style label is replaced by the new zone's). MaximumAirFlowRate per zone from flows_ls (l/s).
Checks: zone titles exist, no zone in two groups. Only text inside the groups changes; CRLF and ISO-8859-15 kept."""
import re, sys, json, html
src, planf, out = sys.argv[1:4]; dry = '--dry-run' in sys.argv
x = open(src, encoding='iso-8859-15', newline='').read(); plan = json.load(open(planf))
Z = {}
for zm in re.finditer(r'<Zone parentZoneHandle="(\d+)"', x):
    seg = x[zm.start():x.find('</Zone>', zm.start())]
    t = re.findall(r'<Attribute key="Title">([^<]*)</Attribute>', seg)
    if t: Z[html.unescape(t[-1])] = zm.group(1)
H = {v: k for k, v in Z.items()}; ZU = {k.upper(): k for k in Z}
LAB = {}   # DB label of a zone in the HVAC network: BLOCKTITLE:ZONETITLE, spaces dropped, '-' -> 'X', upper case
for bm in re.finditer(r'<BuildingBlock [^>]*>', x):
    be = x.find('</BuildingBlock>', bm.end()); seg = x[bm.start():be]
    zs = [m.start() for m in re.finditer(r'<Zone parentZoneHandle=', seg)]
    tail = seg[zs[-1]:] if zs else seg
    bt = re.findall(r'<Attribute key="Title">([^<]*)</Attribute>', seg[seg.rfind('</Zones>'):] if '</Zones>' in seg else tail)
    if not bt: continue
    for zm in re.finditer(r'<Zone parentZoneHandle="(\d+)"', seg):
        z = H.get(zm.group(1))
        if z: LAB[z] = (html.unescape(bt[-1]).replace(' ', '').replace('-', 'X') + ':' + z.replace(' ', '')).upper()
lab = lambda z: html.escape(LAB.get(z, z.replace(' ', '').upper()), quote=False)
a = x.index('<HVACZoneGroups>'); b = x.index('</HVACZoneGroups>')
G = x[a:b]; groups = list(re.finditer(r'<HVACZoneGroup>.*?</HVACZoneGroup>', G, re.S))
seen = {}; fails = []; edits = []
for seed, p in plan.items():
    sz = ZU.get(seed.upper())
    if not sz: fails.append(f'seed zone {seed} not in model'); continue
    sh = Z[sz]
    gm = [g for g in groups if re.search(r'<BuildingZoneHandle>%s</BuildingZoneHandle>' % sh, g.group(0))]
    if len(gm) != 1: fails.append(f'seed {seed}: in {len(gm)} groups'); continue
    zs = []
    for z in p['zones']:
        t = ZU.get(z.upper())
        if not t: fails.append(f'{seed}: zone {z} not in model'); continue
        if t in seen and t != sz: fails.append(f'{t} in groups of {seen[t]} and {seed}'); continue
        if t == sz: continue
        seen[t] = seed; zs.append(t)
    edits.append((gm[0], sz, sh, zs, p.get('flows_ls', {}), p.get('drop_seed', False)))
if fails: print('\n'.join('FAIL ' + f for f in fails)); sys.exit(1)
for g, sz, sh, zs, fl, drop in sorted(edits, key=lambda e: -e[0].start()):
    s = g.group(0)
    lists = list(re.finditer(r'(\r\n\t*)<HVACAttributeList buildingZoneHandle="%s">.*?</HVACAttributeList>' % sh, s, re.S))
    lab0 = lab(sz) if any(lab(sz) in L.group(0) for L in lists) else None
    if lab0 is None: print(f'WARN {sz}: label {lab(sz)} not found in its records - titles keep the seed label')
    new = s
    for L in reversed(lists):
        add = ''
        for z in zs:
            c = L.group(0).replace('buildingZoneHandle="%s"' % sh, 'buildingZoneHandle="%s"' % Z[z])
            if lab0: c = c.replace(lab0, lab(z))
            if z in fl: c = re.sub(r'(<Attribute name="MaximumAirFlowRate">)[^<]*(<)', lambda m: m.group(1) + '%.4f' % (fl[z] / 1000) + m.group(2), c)
            add += c
        new = new[:L.end()] + add + new[L.end():]
        if drop: new = new[:L.start()] + new[L.end():]
    hl = re.search(r'(\r\n\t*)<BuildingZoneHandle>%s</BuildingZoneHandle>' % sh, new)
    new = new[:hl.end()] + ''.join('%s<BuildingZoneHandle>%s</BuildingZoneHandle>' % (hl.group(1), Z[z]) for z in zs) + new[hl.end():]
    if drop: new = new[:hl.start()] + new[hl.end():]
    print(f'{sz}: +{len(zs)} zones, {len(lists)} per-zone lists each' + (', seed dropped' if drop else ''))
    G = G[:g.start()] + new + G[g.end():]
if not dry: open(out, 'w', encoding='iso-8859-15', newline='').write(x[:a] + G + x[b:])
