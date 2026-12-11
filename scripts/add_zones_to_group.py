#!/usr/bin/env python3
"""Add zones to an existing DesignBuilder Detailed HVAC zone group in a DB XML export (DB 7.3).

Usage: python3 add_zones_to_group.py in.xml out.xml --group "BLOCK1:GFBOHOFFICE" --zones "GF MAIN SALES,GF LOUNGE,..."
                                     [--keep-zone-attrs HeatingOn,ActiveCoolingOn]

Why: loading a DB HVAC template connects only ONE zone to the zone group. DB stores a multi-zone group as
  <BuildingZoneHandleList> (one <BuildingZoneHandle> per zone) + inside every component's <ZoneComponentAttributeList>
  one <HVACAttributeList buildingZoneHandle=".."> per zone (zone sizing, ADU, reheat coil, extract ...).
This script clones the template zone's entries for each new zone: new handle, titles/IDF names from the zone's IDFName
(e.g. BLOCK1:GFMAINSALES), unique internal node names (Block1:ZoneN ..., Air Loop Zone Splitter Outlet Node N), and copies
the HVAC attributes DB wrote on the template zone's own record (HVACTemplateId etc.) to the new zones, except --keep-zone-attrs.
Zones already in the group are skipped. Untested in DB until a project confirms it: the user checks the HVAC diagram
(zone group lists all zones) and that the simulation runs; fallback = add zones in DB by hand.
"""
import argparse, re, html, sys

def zone_body(x, title):
    i = x.find(f'<Attribute key="Title">{html.escape(title, quote=False)}</Attribute>')
    if i < 0: raise SystemExit(f'zone {title} not found')
    s = x.rfind('<Attributes>', 0, i); e = x.find('</Attributes>', i)
    return s, e, dict(re.findall(r'<Attribute key="([^"]+)">([^<]*)<', x[s:e]))

def zone_handle(x, title):
    s, e, _ = zone_body(x, title)
    m = None
    for m in re.finditer(r'<Zone parentZoneHandle="(\d+)"', x[:s]): pass
    return m.group(1)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('inp'); ap.add_argument('out')
    ap.add_argument('--group', required=True, help='Title of the zone group (as in the export, e.g. BLOCK1:GFBOHOFFICE)')
    ap.add_argument('--zones', required=True); ap.add_argument('--keep-zone-attrs', default='HeatingOn,ActiveCoolingOn')
    a = ap.parse_args()
    x = open(a.inp, encoding='iso-8859-15', newline='').read()
    gs = x.find('<HVACZoneGroups>'); ge = x.find('</HVACZoneGroups>')
    groups = [(m.start(), x.find('</HVACZoneGroup>', m.start()) + len('</HVACZoneGroup>')) for m in re.finditer(r'<HVACZoneGroup>', x[gs:ge])]
    groups = [(gs + s, gs + e) for s, e in groups]
    G = [g for g in groups if re.search(r'<Attribute (?:key|name)="Title">%s</Attribute>' % re.escape(a.group), x[g[0]:g[1]])]
    if len(G) != 1: raise SystemExit(f'zone group {a.group}: found {len(G)}')
    g0, g1 = G[0]; g = x[g0:g1]
    have = re.findall(r'<BuildingZoneHandle>(\d+)</BuildingZoneHandle>', g)
    tmpl_h = have[0]
    lists = list(re.finditer(r'(\r\n\s*)<HVACAttributeList buildingZoneHandle="%s">.*?</HVACAttributeList>' % tmpl_h, g, re.S))
    # template labels
    tmpl_title = re.search(r'<Attribute (?:key|name)="Title">([^<]*)<', lists[0].group(0)).group(1)      # BLOCK1:GFBOHOFFICE
    net = x[x.find('<HVACNetwork>'):x.find('</HVACNetwork>')]
    nmax = max([int(n) for n in re.findall(r'Zone Splitter Outlet Node (\d+)', net)] + [0])
    zmax = max([int(n) for n in re.findall(r'Block1:Zone(\d+)', net)] + [0])
    keep = {k.strip() for k in a.keep_zone_attrs.split(',') if k.strip()}
    # find template zone title via IDFName
    m = re.search(r'<Attribute key="IDFName">%s</Attribute>' % re.escape(tmpl_title), x, re.I)
    s_ = x.rfind('<Attributes>', 0, m.start()); e_ = x.find('</Attributes>', m.start())
    tattrs = dict(re.findall(r'<Attribute key="([^"]+)">([^<]*)<', x[s_:e_]))
    new_g = g; added = []
    for k, zt in enumerate([z.strip() for z in a.zones.split(',') if z.strip()], 1):
        h = zone_handle(x, zt)
        if h in have: print('already in group:', zt); continue
        _, _, za = zone_body(x, zt); label = za.get('IDFName') or ('BLOCK1:' + zt.replace(' ', '').upper())
        nmax += 1; zmax += 1; ztag = f'Block1:Zone{zmax}'
        def clone(seg):
            seg = seg.replace(f'buildingZoneHandle="{tmpl_h}"', f'buildingZoneHandle="{h}"')
            seg = re.sub(re.escape(tmpl_title), label, seg, flags=re.I)
            seg = re.sub(r'Block1:Zone\d+', ztag, seg)
            seg = re.sub(r'Zone Splitter Outlet Node \d+', f'Zone Splitter Outlet Node {nmax}', seg)
            return seg
        # insert a clone after each template list (process from the end so offsets stay valid)
        cur = list(re.finditer(r'(\r\n\s*)<HVACAttributeList buildingZoneHandle="%s">.*?</HVACAttributeList>' % tmpl_h, new_g, re.S))
        for mm in reversed(cur):
            new_g = new_g[:mm.end()] + clone(mm.group(0)) + new_g[mm.end():]
        hl = re.search(r'(\r\n\s*)<BuildingZoneHandle>', new_g).group(1)            # same indentation as the existing handle
        new_g = re.sub(r'(</BuildingZoneHandle>)(\s*</BuildingZoneHandleList>)', lambda mm: mm.group(1) + f'{hl}<BuildingZoneHandle>{h}</BuildingZoneHandle>' + mm.group(2), new_g, count=1)
        added.append((zt, h, label, ztag, nmax))
    # fix indentation of appended handles: keep simple CRLF/tab layout
    x2 = x[:g0] + new_g + x[g1:]
    # copy template zone HVAC attributes to new zones' records
    for zt, h, label, ztag, n in added:
        s, e, za = zone_body(x2, zt)
        blk = x2[s:e]; ind = re.search(r'\r\n(\s*)<Attribute', blk).group(1)
        add = {k: v for k, v in tattrs.items() if k not in za and k not in keep and k not in ('Title', 'ID', 'IDFName')}
        blk = blk.rstrip() + ''.join(f'\r\n{ind}<Attribute key="{k}">{v}</Attribute>' for k, v in add.items()) + '\r\n' + ind[:-1]
        x2 = x2[:s] + blk + x2[e:]
        print(f'added {zt} (handle {h}, {label}, {ztag}, splitter outlet {n}); +{len(add)} zone HVAC attributes')
    open(a.out, 'w', encoding='iso-8859-15', newline='').write(x2)
    gg = x2[x2.find('<HVACZoneGroups>'):x2.find('</HVACZoneGroups>')]
    print('zone group now lists', len(re.findall(r'<BuildingZoneHandle>', gg)), 'zones;', len(re.findall(r'<HVACAttributeList ', gg)), 'per-zone attribute lists')

if __name__ == '__main__':
    main()
