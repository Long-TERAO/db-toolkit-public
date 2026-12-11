#!/usr/bin/env python3
"""Set the DesignBuilder surface Adjacency (Constructions tab) on outer surfaces in a DB XML export.

Usage: python3 set_adjacency.py in.xml out.xml [--value 4-Adiabatic] [--types "Wall,Floor,Flat roof"] [--zones REGEX]
Values (DB 7.3 help, Adjacency): 1-Auto, 2-Not adjacent to ground, 3-Adjacent to ground, 4-Adiabatic.
Why: DB's IDF import does not keep EnergyPlus Adiabatic boundaries. Outer surfaces are the zone-body surfaces whose every
<Adjacency> points to the exterior (zoneHandle="-1"); surfaces shared with another zone and the InnerSurfaceBody copies
(no adjacencies) are left alone. Writes <Attribute key="AdjacentCondition"> on each selected surface.
"""
import argparse, re, html, collections

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('inp'); ap.add_argument('out')
    ap.add_argument('--value', default='4-Adiabatic'); ap.add_argument('--types', default='Wall,Floor,Flat roof'); ap.add_argument('--zones', default='.')
    a = ap.parse_args()
    types = {t.strip() for t in a.types.split(',')}
    x = open(a.inp, encoding='iso-8859-15', newline='').read()
    edits = []; cnt = collections.Counter()
    for zm in re.finditer(r'<Zone parentZoneHandle="(\d+)"', x):
        zs = zm.start(); ze = x.find('</Zone>', zs); z = x[zs:ze]
        titles = re.findall(r'<Attribute key="Title">([^<]*)</Attribute>', z); zt = titles[-1] if titles else ''
        if not re.search(a.zones, zt): continue
        for m in re.finditer(r'<Surface type= ?"([^"]+)"[^>]*>', z):
            if m.group(1) not in types: continue
            s = zs + m.start(); se = x.find('</Surface>', s); seg = x[s:se]
            adj = re.findall(r'<Adjacency type="[^"]*"[^>]*>\s*<ObjectIDs[^>]*zoneHandle="(-?\d+)"', seg)
            if not adj or any(h != '-1' for h in adj): continue
            i = seg.rfind('<Attributes>'); j = seg.find('</Attributes>', i)
            if i < 0: raise SystemExit(f'no <Attributes> on an outer surface of {zt}')
            edits.append((s + i, s + j, zt, m.group(1))); cnt[m.group(1)] += 1
    for s, e, zt, t in sorted(edits, reverse=True):
        blk = x[s:e]
        if re.search(r'<Attribute key="AdjacentCondition">', blk):
            blk = re.sub(r'(<Attribute key="AdjacentCondition">)[^<]*', lambda mm: mm.group(1) + html.escape(a.value), blk)
        else:
            ind = re.search(r'\r\n(\s*)<Attribute', blk); ind = ind.group(1) if ind else '\t'
            blk = blk.rstrip() + f'\r\n{ind}<Attribute key="AdjacentCondition">{html.escape(a.value)}</Attribute>\r\n' + ind[:-1]
        x = x[:s] + blk + x[e:]
    open(a.out, 'w', encoding='iso-8859-15', newline='').write(x)
    print(f'AdjacentCondition = {a.value} on {len(edits)} outer surfaces: {dict(cnt)}')
    for zt, n in collections.Counter(e[2] for e in edits).items(): print(f'   {zt}: {n}')

if __name__ == '__main__':
    main()
