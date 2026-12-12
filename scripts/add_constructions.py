#!/usr/bin/env python3
"""Add a project construction set (own constructions + own construction template, each with its own colour)
to a DB 7.3.1 dsbXML and assign it.  Usage: add_constructions.py in.xml spec.json out.xml
spec.json: {"prefix":"PRJF","template_name":"PRJF Construction Template","base_template":10001,
 "constructions":[{"key":"wall","name":"...","clone":10000,"colour":"#C8553D","layers":[[mat_id,thick_m],...]}...],
 "template":{"WallConstr":"wall",...},          # template + building-level keys -> construction key
 "surface_map":{"WallConstr":{"10027":"wall"},...},   # in-place remap of surface attribute values
 "rules":[{"attr":"InternalWallConstr","from":"10025","if_any_zone":"clean","to":"panel","else":"brick"},
          {"attr":"CombinedInternalFloorConstr","from":"10024","if_pair":["clean","void"],"to":"ceil","else":"slab"}],
 "zone_sets":{"clean":[zone titles], "void":"regex"}}
Only attribute VALUES are changed in place and library rows appended (safe in DB 7.3.1)."""
import re, sys, json, xml.etree.ElementTree as ET
src, specf, out = sys.argv[1:4]
x = open(src, encoding='iso-8859-15', newline='').read(); sp = json.load(open(specf))
def table(name):
    i = x.find('<Table name="%s"' % name); j = x.find('</Table>', i); return i, j
def fields(name):
    i, j = table(name); return [a.strip() for a in re.findall(r'<FieldName>([^<]*)</FieldName>', x[i:j])]
def rows(name):
    i, j = table(name); return [r[1:].split(' #') for r in re.findall(r'<Row>(.*?)</Row>', x[i:j], re.S)]
def append_rows(name, newrows):
    global x
    i, j = table(name); last = x.rfind('</Row>', i, j) + 6; ind = re.search(r'(\r\n\s*)<Row>', x[i:j]).group(1)
    x = x[:last] + ''.join(ind + '<Row>#' + ' #'.join(r) + '</Row>' for r in newrows) + x[last:]
def tcol(h):  # '#RRGGBB' -> Delphi TColor (R + 256 G + 65536 B)
    h = h.lstrip('#'); return str(int(h[0:2], 16) + 256 * int(h[2:4], 16) + 65536 * int(h[4:6], 16))
CF = fields('Constructions'); CR = rows('Constructions'); ix = {n: k for k, n in enumerate(CF)}
mats = {int(r[0]): r for r in rows('Materials')}; MF = fields('Materials'); kcol = MF.index('Conductivity (W/mK)')
nid = max(int(r[0]) for r in CR) + 1; ids = {}; new = []; report = []
for c in sp['constructions']:
    base = [r for r in CR if r[0] == str(c['clone'])][0][:]
    last_fill = base[ix['Mat 20']]
    for n in range(1, 21):
        base[ix['Mat %d' % n]] = last_fill; base[ix['Thick %d' % n]] = ''
    R = float(base[ix['SRO']]) + float(base[ix['SRI']]); T = 0
    for n, (m, t) in enumerate(c['layers'], 1):
        if m not in mats: sys.exit('material %s not in library' % m)
        base[ix['Mat %d' % n]] = str(m); base[ix['Thick %d' % n]] = '%.4f' % t
        R += t / float(mats[m][kcol]); T += t
    U = 1 / R; Rm = R - float(base[ix['SRO']]) - float(base[ix['SRI']])
    base[0] = str(nid); base[1] = c['name']; base[ix['NumberLayers']] = str(len(c['layers']))
    for k in ('U-Value', 'BSUValue', 'UValueSurfaceToSurface', 'BSUValueSurfaceToSurface'): base[ix[k]] = repr(U if 'Surface' not in k else 1 / Rm)
    for k in ('URL', 'LRL', 'RValue', 'BSRValue'): base[ix[k]] = repr(Rm)
    base[ix['Thickness']] = '%.4f' % T; base[ix['ParamSelected']] = '0'
    base[ix['Colour']] = tcol(c['colour']) + ' '
    ids[c['key']] = str(nid); new.append(base); report.append((nid, c['name'], round(U, 3), c['colour'])); nid += 1
append_rows('Constructions', new)
# construction template
TF = fields('ConstructionTemplates'); TR = rows('ConstructionTemplates'); tix = {n: k for k, n in enumerate(TF)}
t = [r for r in TR if r[0] == str(sp['base_template'])][0][:]
tid = max(int(r[0]) for r in TR) + 1; t[0] = str(tid); t[1] = sp['template_name']
for k, v in sp['template'].items(): t[tix[k]] = ids[v] + (' ' if tix[k] == len(t) - 1 else '')
append_rows('ConstructionTemplates', [t])
# building-level attributes (in place, value only)
b0 = x.find('<Building '); be = x.find('</Building>', b0); bat = x.rfind('<Attributes>', b0, be); bat_e = x.find('</Attributes>', bat)
seg = x[bat:bat_e]
seg = re.sub(r'(<Attribute key="ConstructionTemplateId">)[^<]*', lambda m: m.group(1) + str(tid), seg)
for k, v in sp['template'].items():
    seg = re.sub(r'(<Attribute key="%s">)[^<]*' % k, lambda m: m.group(1) + ids[v], seg)
x = x[:bat] + seg + x[bat_e:]
# zone handle -> title
root = ET.fromstring(x.encode('iso-8859-15')); zt = {}; bz = {}
for z in root.iter('Zone'):
    o = z.find('Body/ObjectIDs'); h = o.get('handle'); ttl = [a.text for a in z.find('Body/Attributes') if a.get('key') == 'Title'][0]; zt[h] = ttl
    bz.setdefault(o.get('buildingBlockHandle'), []).append(ttl)
sets = {}
for k, v in sp['zone_sets'].items():
    sets[k] = (lambda t, rx=v: re.search(rx, t, re.I) is not None) if isinstance(v, str) else (lambda t, s=set(n.lower() for n in v): t.lower() in s)
cnt = {}
def fix(m):
    s = m.group(0)
    own = re.search(r'<Attribute key="Title">[^<]*\(Block [^,]*, ([^<]*)\)</Attribute>', s); own = own.group(1) if own else ''
    adj = []; 
    for am in re.finditer(r'<Adjacency [^>]*>\s*<ObjectIDs [^>]*zoneHandle="(-?\d+)".*?</Adjacency>', s, re.S):
        pts = [tuple(map(float, p.split(';'))) for p in re.findall(r'<Point3D>([^<]*)</Point3D>', am.group(0))]
        nx = ny = nz = 0
        for i in range(len(pts)):
            (x1, y1, z1), (x2, y2, z2) = pts[i], pts[(i + 1) % len(pts)]
            nx += (y1 - y2) * (z1 + z2); ny += (z1 - z2) * (x1 + x2); nz += (x1 - x2) * (y1 + y2)
        adj.append((zt.get(am.group(1), ''), 0.5 * (nx * nx + ny * ny + nz * nz) ** 0.5))
    bb = re.search(r'<ObjectIDs [^>]*buildingBlockHandle="(-?\d+)"', s).group(1)
    ownset = [own] if own else bz.get(bb, [])
    zs = ownset + [a for a, _ in adj]
    for attr, mp in sp.get('surface_map', {}).items():
        for frm, key in mp.items():
            s2 = s.replace('<Attribute key="%s">%s<' % (attr, frm), '<Attribute key="%s">%s<' % (attr, ids[key]))
            if s2 != s: cnt[key] = cnt.get(key, 0) + 1; s = s2
    for r in sp.get('rules', []):
        tag = '<Attribute key="%s">%s<' % (r['attr'], r['from'])
        if tag not in s: continue
        if 'if_any_zone' in r: hit = any(sets[r['if_any_zone']](z) for z in zs if z)
        else:
            a, b = r['if_pair']   # majority (by adjacency area) of a, with b on the other side
            tot = sum(ar for _, ar in adj) or 1
            if own and sets[a](own): fa = 1.0; other = [z for z, _ in adj]
            else: fa = sum(ar for z, ar in adj if sets[a](z)) / tot; other = ownset
            hit = fa > 0.5 and any(sets[b](z) for z in other if z)
        key = r['to'] if hit else r['else']; cnt[key] = cnt.get(key, 0) + 1
        s = s.replace(tag, '<Attribute key="%s">%s<' % (r['attr'], ids[key]))
    return s
x = re.sub(r'<Surface .*?</Surface>', fix, x, flags=re.S)
open(out, 'w', encoding='iso-8859-15', newline='').write(x)
print('template', tid, sp['template_name'])
for r in report: print('  %s %-45s U=%.3f %s surfaces=%d' % (r[0], r[1], r[2], r[3], cnt.get([k for k, v in ids.items() if v == str(r[0])][0], 0)))
