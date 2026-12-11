#!/usr/bin/env python3
"""Append windows, glazed external doors and HOLE openings to an IDF written by write_idf.py.
usage: add_openings.py model.json model.idf --blocks L1=gf_info.json L2=f2_info.json --doors L1=gf_doors.json L2=f2_doors.json
        [--holes-air] [--roof-holes "L2 ATRIUM"] [--wall-holes "L3 PB CAR PARK,..."] [--hole-sill 1.0 --hole-head-gap 0.3]
- windows: IGA_WINDOW_SINGLE WxH (GL01, sill 0.9), System Panel - Glazed (GL02, 0.9 .. h-0.7)
- glazed external doors (curtain-wall glass doors, sliding glass, glass double leaf): GL03, 0.02 .. 2.2 m (cut out of GL02)
- HOLE openings (named '... HOLE', construction 'HOLE open'): to be converted to DesignBuilder holes in the XML step
  * every Air floor pair (interior window pair), * roofs of the listed zones, * exterior walls of the listed zones
"""
import json, re, math, argparse, collections
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
ap = argparse.ArgumentParser(); ap.add_argument('model'); ap.add_argument('idf')
ap.add_argument('--blocks', nargs='*', default=[]); ap.add_argument('--doors', nargs='*', default=[])
ap.add_argument('--xlsx', help='input workbook: use its Window types sheet instead of the built-in Project A rules')
ap.add_argument('--holes-air', action='store_true'); ap.add_argument('--roof-holes', default=''); ap.add_argument('--wall-holes', default='')
ap.add_argument('--clerestory', default='', help='zone:sill_abs:head_abs:GL;...')
ap.add_argument('--hole-sill', type=float, default=1.0); ap.add_argument('--hole-head-gap', type=float, default=0.3)
a = ap.parse_args()
M = json.load(open(a.model)); OX, OY = M['origin_mm']; sp = {s['id']: s for s in M['spaces']}
blk = dict(x.split('=') for x in a.blocks); drs = dict(x.split('=') for x in a.doors)
HOLE = 'HOLE open'

def rects(poly, inset=0.025, minA=0.3):
    """rectangle decomposition of a (mostly rectilinear) polygon in metres"""
    xs = sorted(set(round(x, 4) for x, y in poly.exterior.coords)); ys = sorted(set(round(y, 4) for x, y in poly.exterior.coords))
    P = poly.buffer(1e-4); cells = {}
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            c = box(xs[i], ys[j], xs[i + 1], ys[j + 1])
            if c.area > 1e-6 and c.within(P): cells[(i, j)] = True
    out = []; used = set()
    for j in range(len(ys) - 1):
        i = 0
        while i < len(xs) - 1:
            if (i, j) in cells and (i, j) not in used:
                i1 = i
                while (i1 + 1, j) in cells and (i1 + 1, j) not in used: i1 += 1
                j1 = j
                while all((k, j1 + 1) in cells and (k, j1 + 1) not in used for k in range(i, i1 + 1)): j1 += 1
                for k in range(i, i1 + 1):
                    for l in range(j, j1 + 1): used.add((k, l))
                r = (xs[i] + inset, ys[j] + inset, xs[i1 + 1] - inset, ys[j1 + 1] - inset)
                if (r[2] - r[0]) * (r[3] - r[1]) >= minA and r[2] > r[0] and r[3] > r[1]: out.append(r)
                i = i1 + 1
            else: i += 1
    return out

def fen(name, surf, cons, W, obo=''):
    return (f"FenestrationSurface:Detailed,\n    {name},\n    Window,\n    {cons},\n    {surf},\n    {obo},\n    autocalculate,\n    ,\n    1,\n    4,\n" +
            ',\n'.join(f"    {x:.4f},\n    {y:.4f},\n    {z:.4f}" for x, y, z in W) + ';\n')

WT = None
if a.xlsx:
    import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
    from read_input import load_input
    WT = load_input(a.xlsx).get('window_types') or None
def kind_xlsx(b):
    for w in WT:
        if any(p.strip().upper() in b.upper() for p in str(w['pattern']).split('/')):
            m = re.search(r'(\d{3,4})\s*[xX]\s*(\d{4})', b)
            head = w['head'] if w['head'] is not None else ((w['sill'] or 0) + int(m.group(2)) / 1000 if m and w['head_below_ceiling'] is None else None)
            return (w['glass'], w['sill'] or 0.0, head if head is not None else -(w['head_below_ceiling'] or 0.7))
    return None
def kind(b, layer):
    if WT: return kind_xlsx(b)
    m = re.search(r'WINDOW_SINGLE - (\d+)x(\d+)', b)
    if m and layer == 'A-GLAZ': return ('GL01', 0.9, 0.9 + int(m.group(2)) / 1000)
    if 'System Panel - Glazed' in b: return ('GL02', 0.9, None)
    return None
GLASS_DOOR = re.compile(r'Curtain_Glass|SLIDING_GLASS|GLASS_DOUBLE_LEAF', re.I)

txt = open(a.idf).read()
cons = {g: n for n, g in re.findall(r'Construction,\n\s+([^\n,;]*? - (GL\d+)[^,;\n]*),\n\s+[^\n]* glass;', txt)}
out = [f"WindowMaterial:SimpleGlazingSystem,\n    {HOLE} glass,\n    5.8,\n    0.95,\n    0.95;\n", f"Construction,\n    {HOLE},\n    {HOLE} glass;\n"]
rep = collections.Counter(); area = collections.Counter()
items = {}
for code, f in blk.items():
    items[code] = [(kind(p['block'], p['layer']), (p['xmin'], p['ymin'], p['xmax'], p['ymax'])) for p in json.load(open(f))['panels']]
    items[code] = [x for x in items[code] if x[0]]
for code, f in drs.items():
    for d in json.load(open(f)):
        k = kind_xlsx(d['block']) if WT else (('GL03', 0.02, 2.2) if GLASS_DOOR.search(d['block']) else None)
        if k: items.setdefault(code, []).append((k, tuple(d['bb']), d))
wall_holes = set(filter(None, a.wall_holes.split(','))); roof_holes = set(filter(None, a.roof_holes.split(',')))
# facade junctions: wall ends shared with a collinear exterior wall of the same storey (a zone boundary on a straight
# facade). Windows run through them (10 mm inset) so a panel is not lost or shortened where two zones meet.
JN = set()
_ew = {}
for sf in M['surfaces']:
    if sf['type'] != 'ExteriorWall': continue
    (xa, ya, za), (xb, yb, _) = sf['pts'][0], sf['pts'][1]
    L_ = math.hypot(xb - xa, yb - ya)
    if L_ < 1e-6: continue
    d = (round((xb - xa) / L_, 2), round((yb - ya) / L_, 2))
    for p in ((xa, ya), (xb, yb)): _ew.setdefault((round(p[0], 3), round(p[1], 3), round(za, 2)), []).append(d)
for k, ds in _ew.items():
    if len(ds) >= 2 and any(abs(a[0] * b[1] - a[1] * b[0]) < 0.02 for i_, a in enumerate(ds) for b in ds[i_ + 1:]): JN.add(k)
for i, sf in enumerate(M['surfaces']):
    t = sf['type']; s = sp[sf['adj'][0]]
    if t == 'ExteriorWall':
        code = s['zone'].split()[0]
        (xa, ya, za), (xb, yb, _) = sf['pts'][0], sf['pts'][1]; zt = sf['pts'][2][2]; h = zt - za
        A = (xa * 1000 + OX, ya * 1000 + OY); B = (xb * 1000 + OX, yb * 1000 + OY)
        Lw = math.hypot(B[0] - A[0], B[1] - A[1])
        if Lw < 400: continue
        ux, uy = (B[0] - A[0]) / Lw, (B[1] - A[1]) / Lw
        wname = f"S{i+1} {s['zone']} Wall"
        P = lambda f, z: (xa + (xb - xa) * f, ya + (yb - ya) * f, za + z)
        cl = dict((c.split(':')[0], c.split(':')[1:]) for c in a.clerestory.split(';') if c)
        if s['zone'] in cl and za >= float(cl[s['zone']][0]) - 1.0:   # clerestory band above the neighbouring roofs
            s0a, s1a, glc = float(cl[s['zone']][0]) - za, float(cl[s['zone']][1]) - za, cl[s['zone']][2]
            if Lw > 600 and s1a - s0a > 0.2:
                f0, f1 = 100 / Lw, 1 - 100 / Lw
                out.append(fen(f"{wname} Win1 {glc}", wname, cons[glc], [P(f0, s0a), P(f1, s0a), P(f1, s1a), P(f0, s1a)])); rep[(code, glc)] += 1; area[(code, glc)] += (Lw - 200) / 1000 * (s1a - s0a)
            continue
        if s['zone'] in wall_holes:                       # open-air car park: one hole per wall
            z0, z1 = a.hole_sill, h - a.hole_head_gap
            if Lw > 600 and z1 - z0 > 0.3:
                f0, f1 = 100 / Lw, 1 - 100 / Lw
                out.append(fen(f"{wname} HOLE", wname, HOLE, [P(f0, z0), P(f1, z0), P(f1, z1), P(f0, z1)])); rep[(code, 'HOLE wall')] += 1; area[(code, 'HOLE wall')] += (Lw - 200) / 1000 * (z1 - z0)
            continue
        recs = collections.defaultdict(list)
        for k, bb, *rest in items.get(code, []):
            cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2; dx, dy = bb[2] - bb[0], bb[3] - bb[1]
            if rest: cx, cy = rest[0]['x'] if abs(uy) > abs(ux) else cx, rest[0]['y'] if abs(ux) >= abs(uy) else cy
            thick = dx if abs(uy) > abs(ux) else dy
            if not rest and thick > 800: continue
            perp = abs((cx - A[0]) * uy - (cy - A[1]) * ux)
            if perp > 450: continue
            half = (dy if abs(uy) > abs(ux) else dx) / 2; tt = (cx - A[0]) * ux + (cy - A[1]) * uy
            ja = (round(xa, 3), round(ya, 3), round(za, 2)) in JN; jb = (round(xb, 3), round(yb, 3), round(za, 2)) in JN
            s0, s1 = max(tt - half, 10 if ja else 60), min(tt + half, Lw - (10 if jb else 60))
            if s1 - s0 < (50 if (ja and tt - half < 10) or (jb and tt + half > Lw - 10) else 150): continue
            gl, z0, z1 = k
            if z1 is None: z1 = h - 0.7
            elif z1 < 0: z1 = h + z1
            z1 = min(z1, h - 0.1)
            recs[gl].append(box(s0, z0 * 1000, s1, z1 * 1000))
        if not recs: continue
        door_codes = {k[0] for k, bb, *r in items.get(code, []) if r} or {'GL03'}
        dl = [g for c_ in door_codes for g in recs.get(c_, [])]
        doors = unary_union(dl) if dl else None
        n = 0
        for gl, L in recs.items():
            U = unary_union(L)
            if gl not in door_codes and doors is not None: U = U.difference(doors.buffer(60, join_style=2))
            for g in getattr(U, 'geoms', [U]):
                if g.is_empty or g.area < 1e4: continue
                for r in rects(g, inset=0, minA=0.04e6):
                    s0, z0, s1, z1 = r
                    if s1 - s0 < 100 or z1 - z0 < 100: continue
                    n += 1; f0, f1 = s0 / Lw, s1 / Lw
                    out.append(fen(f"{wname} Win{n} {gl}", wname, cons[gl], [P(f0, z0 / 1000), P(f1, z0 / 1000), P(f1, z1 / 1000), P(f0, z1 / 1000)]))
                    rep[(code, gl)] += 1; area[(code, gl)] += (s1 - s0) * (z1 - z0) / 1e6
    elif t == 'Roof' and s['zone'] in roof_holes:
        z = sf['pts'][0][2]; poly = Polygon([(p[0], p[1]) for p in sf['pts']])
        ccw = poly.exterior.is_ccw if False else (sum(sf['pts'][k][0] * sf['pts'][k - 1][1] - sf['pts'][k - 1][0] * sf['pts'][k][1] for k in range(len(sf['pts']))) < 0)
        rname = f"S{i+1} {s['zone']} Roof"
        for k, (x0, y0, x1, y1) in enumerate(rects(Polygon([(p[0], p[1]) for p in sf['pts']]), inset=0.05)):
            W = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
            if not ccw: W = W[::-1]
            out.append(fen(f"{rname} HOLE{k+1}", rname, HOLE, W)); rep[('roof', 'HOLE')] += 1; area[('roof', 'HOLE')] += (x1 - x0) * (y1 - y0)
    elif t == 'Air' and a.holes_air:
        A_, B_ = sf['adj']; na, nb = f"S{i+1}a {sp[A_]['zone']}", f"S{i+1}b {sp[B_]['zone']}"
        pts = sf['pts']; z = pts[0][2]
        sgn = sum(pts[k][0] * pts[k - 1][1] - pts[k - 1][0] * pts[k][1] for k in range(len(pts)))
        for k, (x0, y0, x1, y1) in enumerate(rects(Polygon([(p[0], p[1]) for p in pts]), inset=0.05)):
            W = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]   # this order has sgn < 0 (ccw)
            Wa = W if sgn < 0 else W[::-1]
            wa, wb = f"{na} HOLE{k+1}", f"{nb} HOLE{k+1}"
            out.append(fen(wa, na, HOLE, Wa, wb)); out.append(fen(wb, nb, HOLE, Wa[::-1], wa))
            rep[('floor', 'HOLE')] += 1; area[('floor', 'HOLE')] += (x1 - x0) * (y1 - y0)
open(a.idf, 'w').write(txt + '\n' + '\n'.join(out))
print('openings:', dict(rep)); print('area m2:', {k: round(v, 1) for k, v in area.items()})
