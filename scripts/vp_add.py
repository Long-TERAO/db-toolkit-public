"""Virtual partitions (skill v7.1): interzone walls between open / circulation zones with no drawn wall, door or
railing under them get a full-size HOLE window pair named '... VP HOLE' (DB import -> Hole openings; vp_to_virtual.py
then makes the DB partition type Virtual and removes the holes).
usage: python3 vp_add.py model.json model.idf wall_cov.json"""
import json, re, sys, collections
mj, idf, covf = sys.argv[1:4]
M = json.load(open(mj)); T = {s['zone']: s['type'] for s in M['spaces']}
OPEN = {'Corridor', 'Lobby', 'Void', 'Car park'}
def is_open(z): return T[z] in OPEN or (T[z] == 'Stair' and 'Fire' not in z)
pairs = collections.defaultdict(lambda: [0, 0])
for cov, L, za, ta, zb, tb in json.load(open(covf)):
    k = frozenset((za, zb)); pairs[k][0] += L; pairs[k][1] += L * cov
VP = {k for k, (L, c) in pairs.items() if L > 1 and c / L < 0.35 and all(is_open(z) for z in k)}
# parking floors (no wall raster): car park <-> ramp is open by nature
for s in M['surfaces']:
    if s['type'] == 'InteriorWall':
        a, b = [x for x in s['name'].split(' / ')]
        if T.get(a) == 'Car park' and T.get(b) == 'Car park': VP.add(frozenset((a, b)))
t = open(idf).read()
objs = re.findall(r'BuildingSurface:Detailed,\n(.*?);', t, re.S)
S = {}
for o in objs:
    fl = [x.split('!')[0].strip().rstrip(',') for x in o.split('\n')]
    name, typ, cons, zone, bc, obj = fl[:6]
    nv = int(fl[9]); v = [float(x) for x in fl[10:10 + 3 * nv]]
    S[name] = dict(typ=typ, zone=zone, bc=bc, obj=obj, P=[v[i:i + 3] for i in range(0, 3 * nv, 3)])
def inset(P, d=0.05):
    xs = [p for p in P]; zmin = min(p[2] for p in P); zmax = max(p[2] for p in P)
    xy = []
    for p in P:
        if (p[0], p[1]) not in xy: xy.append((p[0], p[1]))
    (x0, y0), (x1, y1) = xy[:2]; L = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5; ux, uy = (x1 - x0) / L, (y1 - y0) / L
    Q = []
    for x, y, z in P:
        sgn = 1 if abs(x - x0) + abs(y - y0) < 1e-6 else -1
        Q.append((x + sgn * ux * d, y + sgn * uy * d, z + (d if z == zmin else -d)))
    return Q
out = []; done = set(); used = collections.Counter()
for n, s in S.items():
    if s['typ'] != 'Wall' or s['bc'] != 'Surface' or n in done or s['obj'] not in S: continue
    m = S[s['obj']]; done.update({n, s['obj']})
    if frozenset((s['zone'], m['zone'])) not in VP or len(s['P']) != 4 or len(m['P']) != 4: continue
    if len({(round(p[0], 4), round(p[1], 4)) for p in s['P']}) != 2: continue
    used[tuple(sorted((s['zone'], m['zone'])))] += 1
    W1 = inset(s['P']); W2 = inset(m['P'])
    for nm, surf, W, obo in ((n + ' VP HOLE', n, W1, s['obj'] + ' VP HOLE'), (s['obj'] + ' VP HOLE', s['obj'], W2, n + ' VP HOLE')):
        out.append(f"FenestrationSurface:Detailed,\n    {nm},\n    Window,\n    HOLE open,\n    {surf},\n    {obo},\n    autocalculate,\n    ,\n    1,\n    4,\n" +
                   ',\n'.join(f"    {x:.4f},\n    {y:.4f},\n    {z:.4f}" for x, y, z in W) + ';\n')
open(idf, 'a').write('\n' + '\n'.join(out))
for k, v in sorted(used.items()): print(f'VP {k[0]} | {k[1]}: {v} wall(s)')
print(len(out), 'VP HOLE windows;', 'pairs without walls:', [tuple(k) for k in VP if tuple(sorted(k)) not in used])
