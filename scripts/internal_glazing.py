"""Internal glazed partitions (Project A v8, user 9 Dec 2026: "rooms next to the atrium need their glazing modelled").
For every interzone wall on a traced level, the drawn internal glazing (A-GLAZ-CWMG / A-GLAZ-CURT / A-GLAZ lines) under the
wall is measured along the wall; each glazed run >= 0.6 m becomes an interior window PAIR (one on each side, linked) with the
internal glass construction. Take sill / head from the section (glass hatch z range per level; Project A Section 1: 0.2-3.8 m on
both levels, opaque band above); defaults sill 0.1 m, head = zone height - 0.4 m only when no section shows the glass.
Run it with no --only to glaze every internal wall that has glass in the plans (Project A v11: all internal curtain walls);
for a block that moved after the DWGs (e.g. --shift in windows_from_3d) pass plan pickles shifted the same way.
usage: python3 internal_glazing.py model.json model.idf "<glass construction name>" L1=gf_geom.pkl L2=f2_geom.pkl [--sill=0.2] [--head=3.8] [--only=<zone regex, e.g. " Atrium$">]"""
import json, re, sys, pickle, collections
from shapely.geometry import LineString
from shapely.ops import unary_union
mj, idf, CONS = sys.argv[1:4]
lv_src = dict(a.split('=') for a in sys.argv[4:] if '=' in a and not a.startswith('--'))
GCODE = next((a.split('=', 1)[1] for a in sys.argv[4:] if a.startswith('--code=')), 'GL05')   # glass code in the window names
SILL = float(next((a.split('=', 1)[1] for a in sys.argv[4:] if a.startswith('--sill=')), 0.1))   # m above the zone floor
HEAD = float(next((a.split('=', 1)[1] for a in sys.argv[4:] if a.startswith('--head=')), 0))    # m above the zone floor (0 = height - 0.4)
ONLY = next((a.split('=', 1)[1] for a in sys.argv[4:] if a.startswith('--only=')), None)   # regex on either zone name
M = json.load(open(mj)); OX, OY = M['origin_mm']
LAY = {'A-GLAZ-CWMG', 'A-GLAZ-CWMG#H', 'A-GLAZ-CURT', 'A-GLAZ-CURT#H', 'A-GLAZ', 'A-GLAZ#H'}
GL = {}
for code, f in lv_src.items():
    G = pickle.load(open(f if f.endswith('.pkl') else f'{f}_geom.pkl', 'rb'))
    GL[code] = unary_union([LineString([((x - OX) / 1000, (y - OY) / 1000) for x, y in p]).buffer(0.25) for l, b, p in G if l in LAY and 'LOUVER' not in b.upper() and len(p) > 1])   # louvers sit on A-GLAZ but are not glass
t = open(idf).read()
S = {}
for o in re.findall(r'BuildingSurface:Detailed,\n(.*?);', t, re.S):
    fl = [x.split('!')[0].strip().rstrip(',') for x in o.split('\n')]
    name, typ, cons, zone, bc, obj = fl[:6]; nv = int(fl[9]); v = [float(x) for x in fl[10:10 + 3 * nv]]
    S[name] = dict(typ=typ, zone=zone, bc=bc, obj=obj, P=[v[i:i + 3] for i in range(0, 3 * nv, 3)])
has_vp = set(re.findall(r'FenestrationSurface:Detailed,\n\s*[^,]*,\n\s*\w+,\n\s*[^,]*,\n\s*([^,]+),', t))
out = []; done = set(); summ = collections.Counter(); area = collections.Counter()
def win(P, a, b, s0, s1):
    """sub-rectangle of the 4-point vertical wall P between fractions a..b along it and heights s0..s1 above its base"""
    xy = []
    for p in P:
        if (round(p[0], 4), round(p[1], 4)) not in [(round(q[0], 4), round(q[1], 4)) for q in xy]: xy.append(p)
    (x0, y0), (x1, y1) = xy[0][:2], xy[1][:2]; zb = min(p[2] for p in P)
    pa = (x0 + (x1 - x0) * a, y0 + (y1 - y0) * a); pb = (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)
    # keep the wall's vertex order (outward normal): P[0] is top or bottom? follow the wall: upper-left, lower-left, lower-right, upper-right
    W = [(pa[0], pa[1], zb + s1), (pa[0], pa[1], zb + s0), (pb[0], pb[1], zb + s0), (pb[0], pb[1], zb + s1)]
    if sum(a_ * b_ for a_, b_ in zip(newell(W), newell(P))) < 0: W = W[::-1]   # same outward normal as the wall
    return W
def newell(V):
    n = [0.0, 0.0, 0.0]
    for i in range(len(V)):
        a, b = V[i], V[(i + 1) % len(V)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2]); n[1] += (a[2] - b[2]) * (a[0] + b[0]); n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n
for n, s in S.items():
    if s['typ'] != 'Wall' or s['bc'] != 'Surface' or n in done or s['obj'] not in S: continue
    m = S[s['obj']]; done.update({n, s['obj']})
    if n in has_vp or s['obj'] in has_vp or len(s['P']) != 4: continue
    if ONLY and not any(re.search(ONLY, z) for z in (s['zone'], m['zone'])): continue
    code = s['zone'].split()[0]
    if code not in GL: continue
    xy = []
    for p in s['P']:
        if (round(p[0], 4), round(p[1], 4)) not in [(round(q[0], 4), round(q[1], 4)) for q in xy]: xy.append(p)
    if len(xy) != 2: continue
    seg = LineString([xy[0][:2], xy[1][:2]]); L = seg.length
    if L < 0.6: continue
    I = seg.intersection(GL[code])
    parts = [g for g in (getattr(I, 'geoms', [I])) if g.geom_type == 'LineString' and g.length >= 0.6]
    zb = min(p[2] for p in s['P']); h = max(p[2] for p in s['P']) - zb
    s0 = SILL; s1 = min(HEAD, h - 0.05) if HEAD else h - 0.4
    for k, g in enumerate(parts):
        a = seg.project(g.boundary.geoms[0]) / L; b = seg.project(g.boundary.geoms[1]) / L
        a, b = sorted((a, b)); a = max(a, 0.05 / L); b = min(b, 1 - 0.05 / L)
        if (b - a) * L < 0.6: continue
        W1 = win(s['P'], a, b, s0, s1)
        # the partner wall runs the other way: same plan interval, own vertex order
        xy2 = []
        for p in m['P']:
            if (round(p[0], 4), round(p[1], 4)) not in [(round(q[0], 4), round(q[1], 4)) for q in xy2]: xy2.append(p)
        same = abs(xy2[0][0] - xy[0][0]) + abs(xy2[0][1] - xy[0][1]) < 1e-3
        W2 = win(m['P'], a, b, s0, s1) if same else win(m['P'], 1 - b, 1 - a, s0, s1)
        n1, n2 = f'{n} IWin{k + 1} {GCODE}', f'{s["obj"]} IWin{k + 1} {GCODE}'
        for nm, surf, W, obo in ((n1, n, W1, n2), (n2, s['obj'], W2, n1)):
            out.append(f"FenestrationSurface:Detailed,\n    {nm},\n    Window,\n    {CONS},\n    {surf},\n    {obo},\n    autocalculate,\n    ,\n    1,\n    4,\n" +
                       ',\n'.join(f"    {x:.4f},\n    {y:.4f},\n    {z:.4f}" for x, y, z in W) + ';\n')
        pair = tuple(sorted((s['zone'], m['zone']))); summ[pair] += 1; area[pair] += (b - a) * L * (s1 - s0)
open(idf, 'a').write('\n' + '\n'.join(out))
atr = sum(v for k, v in area.items() if any('Atrium' in z for z in k))
for k in sorted(summ): print(f'  {k[0]} | {k[1]}: {summ[k]} pane(s), {area[k]:.1f} m2')
print(len(out) // 2, 'internal glazed panes,', round(sum(area.values()), 1), 'm2 (', round(atr, 1), 'm2 facing the atrium)')
