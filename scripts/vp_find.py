"""Measure how much of every interzone wall has a drawn wall / door / railing / glazing line under it (Project A v7).
Output wall_cov.json for vp_add.py (virtual partitions where both zones are open types and coverage < 35 %).
usage: python3 vp_find.py model.json wall_cov.json L01=gf L02=f2   (level name = <prefix>_geom.pkl + <prefix>_doors.json)"""
import json, pickle, sys, collections
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree
M = json.load(open(sys.argv[1])); OX, OY = M['origin_mm']
LAY = {'A-WALL', 'A-WALL-PATT#H', 'A-GLAZ-CURT', 'A-GLAZ-CURT#H', 'A-GLAZ', 'A-GLAZ#H', 'A-GLAZ-CWMG', 'A-GLAZ-CWMG#H', 'I-WALL', 'A-DOOR', 'A-FLOR-HRAL'}
bar = {}
for lv, f in [a.split('=') for a in sys.argv[3:]]:
    G = pickle.load(open(f'{f}_geom.pkl', 'rb'))
    gs = [LineString(p).buffer(60) for l, b, p in G if l in LAY and len(p) > 1]
    for d in json.load(open(f'{f}_doors.json')):
        bb = d.get('bb')
        if bb: gs.append(box(*bb))
    bar[lv] = unary_union(gs)
    print(lv, 'barrier ready', file=sys.stderr)
sp = {s['id']: s for s in M['spaces']}
res = []
for s in M['surfaces']:
    if s['type'] != 'InteriorWall': continue
    a, b = s['adj'][:2]; A, B = sp[a], sp[b]
    lv = A['level'] if A['level'] in bar else None
    if lv is None or B['level'] != A['level']: continue
    xy = sorted({(round(p[0], 3), round(p[1], 3)) for p in s['pts']})
    if len(xy) != 2: continue
    seg = LineString([(x * 1000 + OX, y * 1000 + OY) for x, y in xy])
    cov = seg.intersection(bar[lv].buffer(200)).length / seg.length if seg.length else 1
    res.append((round(cov, 2), round(seg.length / 1000, 2), A['zone'], A['type'], B['zone'], B['type']))
json.dump(res, open(sys.argv[2], 'w'))
pairs = collections.defaultdict(lambda: [0, 0])
for cov, L, za, ta, zb, tb in res:
    k = tuple(sorted([(za, ta), (zb, tb)])); pairs[k][0] += L; pairs[k][1] += L * cov
for k, (L, c) in sorted(pairs.items(), key=lambda kv: kv[1][1] / kv[1][0]):
    if c / L < 0.5 and L > 0.4: print(f'{c/L:.2f} {L:6.1f} m  {k[0][0]} [{k[0][1]}] | {k[1][0]} [{k[1][1]}]')
