"""Partial floor openings (Project A v10, 9 Dec 2026): an atrium floor with galleries is SLAB with a hole the shape of the void
(railing outline), not a fully open Air floor. For every entry of zones.json "floor_holes"
({upper, lower, polygon_mm}) the void is cut into convex strips (vertical cuts at its vertices; EnergyPlus and DB openings
need <= 4 vertices), each strip is clipped to the interzone floor of upper/lower and written as a HOLE window pair
(floor of the upper zone + ceiling of the lower zone, linked, 20 mm inset) - apply_db_templates turns them into
<Opening type="Hole">. Remove the zone pair from air_boundaries so build_zones writes a normal InteriorFloor.
usage: python3 add_floor_holes.py zones.json model.json model.idf"""
import json, re, sys
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
zj, mj, idf = sys.argv[1:4]
Z = json.load(open(zj)); M = json.load(open(mj)); OX, OY = M['origin_mm']
t = open(idf).read()
S = {}
for o in re.findall(r'BuildingSurface:Detailed,\n(.*?);', t, re.S):
    fl = [x.split('!')[0].strip().rstrip(',') for x in o.split('\n')]
    nv = int(fl[9]); v = [float(x) for x in fl[10:10 + 3 * nv]]
    S[fl[0]] = dict(typ=fl[1], zone=fl[3], bc=fl[4], obj=fl[5], P=[v[i:i + 3] for i in range(0, 3 * nv, 3)])
HOLE = re.search(r'Construction,\n\s+([^\n,;]*HOLE[^\n,;]*),', t).group(1)
def newell(V):
    n = [0.0, 0.0, 0.0]
    for i in range(len(V)):
        a, b = V[i], V[(i + 1) % len(V)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2]); n[1] += (a[2] - b[2]) * (a[0] + b[0]); n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n
def strips(V):
    xs = sorted({round(x, 4) for x, y in V.exterior.coords})
    out = []
    for x0, x1 in zip(xs, xs[1:]):
        g = V.intersection(box(x0, -1e9, x1, 1e9))
        for q in getattr(g, 'geoms', [g]):
            if q.geom_type == 'Polygon' and q.area > 0.05:
                q = q.simplify(0.001)
                if len(q.exterior.coords) - 1 <= 4: out.append(q)
                else: out.append(q.minimum_rotated_rectangle.intersection(q).simplify(0.001))
    return out
def fen(name, base, W, obo):
    return (f"FenestrationSurface:Detailed,\n    {name},\n    Window,\n    {HOLE},\n    {base},\n    {obo},\n    autocalculate,\n    ,\n    1,\n    {len(W)},\n" +
            ',\n'.join(f"    {x:.4f},\n    {y:.4f},\n    {z:.4f}" for x, y, z in W) + ';\n')
out = []; tot = 0
for fh in Z.get('floor_holes', []):
    V = Polygon([((x - OX) / 1000, (y - OY) / 1000) for x, y in fh['polygon_mm']])
    for n, s in S.items():
        if s['typ'] != 'Floor' or s['bc'] != 'Surface' or not s['zone'].endswith(fh['upper']) or s['obj'] not in S: continue
        c = S[s['obj']]
        if not c['zone'].endswith(fh['lower']): continue
        z = s['P'][0][2]; base = Polygon([p[:2] for p in s['P']])
        for k, q in enumerate(strips(V.intersection(base.buffer(-0.02, join_style=2)))):
            q = q.buffer(-0.01, join_style=2)
            if q.is_empty or q.geom_type != 'Polygon' or q.area < 0.05: continue
            pts = [(x, y, z) for x, y in list(q.exterior.coords)[:-1]]
            Wf = pts if sum(a * b for a, b in zip(newell(pts), newell(s['P']))) > 0 else pts[::-1]
            Wc = pts if sum(a * b for a, b in zip(newell(pts), newell(c['P']))) > 0 else pts[::-1]
            nf, nc = f'{n} V{k + 1} HOLE', f'{s["obj"]} V{k + 1} HOLE'
            out += [fen(nf, n, Wf, nc), fen(nc, s['obj'], Wc, nf)]; tot += q.area
open(idf, 'a').write('\n' + '\n'.join(out))
print(len(out) // 2, 'floor hole pairs,', round(tot, 1), 'm2 open')
