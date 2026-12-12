#!/usr/bin/env python3
"""Set DB <InternalPartition> type="Virtual" directly in a DB XML export, without HOLE pairs in the IDF (no extra import round).
Each partition (StartPoint/EndPoint at the block floor + height, DB coordinates) is matched to the model's InteriorWall
surfaces (model.json, local m; model = DB + offset). A partition is made Virtual when the zone pair on it is in the VP set:
 - both zones are void types (Plenum / Roof void / Interstitial / Void), or
 - the pair is listed in wall_cov.json (vp_find.py) with drawn-wall coverage < 35 % AND (same room split in pieces, or an
   explicitly open pair given with --open "A|B" (zone names, may be repeated)).
usage: vp_xml.py in.xml out.xml model.json wall_cov.json --offset 78.3,52.95 [--open "GF X|GF Y" ...]"""
import re, sys, json, argparse, collections, math
ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('dst'); ap.add_argument('model'); ap.add_argument('cov')
ap.add_argument('--offset', required=True); ap.add_argument('--open', action='append', default=[])
a = ap.parse_args()
ox, oy = map(float, a.offset.split(','))
M = json.load(open(a.model)); sp = {s['id']: s for s in M['spaces']}; T = {s['zone']: s['type'] for s in M['spaces']}
VOID = {'Plenum', 'Roof void', 'Interstitial', 'Void'}
base = lambda z: re.sub(r'( \d+[a-z]?)+$', '', z)
cov = collections.defaultdict(lambda: [0.0, 0.0])
for c, L, za, ta, zb, tb in json.load(open(a.cov)):
    k = frozenset((za, zb)); cov[k][0] += L; cov[k][1] += L * c
OPEN = {frozenset(p.split('|')) for p in a.open}
def is_vp(za, zb):
    if T.get(za) in VOID and T.get(zb) in VOID: return True
    k = frozenset((za, zb)); L, c = cov.get(k, (0, 0))
    if L < 1 or c / L >= 0.35: return False
    return base(za) == base(zb) or k in OPEN
walls = []
for s in M['surfaces']:
    if s['type'] != 'InteriorWall' or len(s['adj']) < 2: continue
    xy = sorted({(round(p[0], 3), round(p[1], 3)) for p in s['pts']}); zs = [p[2] for p in s['pts']]
    if len(xy) != 2: continue
    walls.append((xy[0], xy[1], min(zs), max(zs), sp[s['adj'][0]]['zone'], sp[s['adj'][1]]['zone']))
def match(p, q, z0, h):
    """walls collinear with p-q overlapping it, at an overlapping height; returns [(overlap, za, zb)]"""
    L = math.dist(p, q); d = ((q[0] - p[0]) / L, (q[1] - p[1]) / L); out = []
    for a_, b_, w0, w1, za, zb in walls:
        if min(w1, z0 + h) - max(w0, z0) < 0.05: continue
        if any(abs((v[0] - p[0]) * d[1] - (v[1] - p[1]) * d[0]) > 0.03 for v in (a_, b_)): continue
        u = lambda v: (v[0] - p[0]) * d[0] + (v[1] - p[1]) * d[1]
        ov = min(L, max(u(a_), u(b_))) - max(0, min(u(a_), u(b_)))
        if ov > 0.05: out.append((ov, za, zb))
    return out
x = open(a.src, encoding='iso-8859-15', newline='').read()
num = r'\s*([-\d.eE]+);\s*([-\d.eE]+);\s*([-\d.eE]+)\s*'
stat = collections.Counter(); made = collections.Counter()
def fix(m):
    blk = m.group(0)
    if 'type="Solid"' not in blk[:40]: return blk
    h = float(re.search(r'height="\s*([-\d.]+)"', blk).group(1))
    S = [float(v) for v in re.search(r'<StartPoint>\s*<Point3D>' + num + '</Point3D>', blk).groups()]
    E = [float(v) for v in re.search(r'<EndPoint>\s*<Point3D>' + num + '</Point3D>', blk).groups()]
    p, q = (S[0] + ox, S[1] + oy), (E[0] + ox, E[1] + oy)
    if math.dist(p, q) < 0.05: return blk
    hits = match(p, q, S[2], h)
    if not hits: stat['unmatched'] += 1; return blk
    best = collections.Counter()
    for ov, za, zb in hits: best[frozenset((za, zb))] += ov
    pair, ov = best.most_common(1)[0]; za, zb = sorted(pair)
    stat['matched'] += 1
    if is_vp(za, zb):
        made[f'{za} | {zb}'] += 1
        return blk.replace('type="Solid"', 'type="Virtual"', 1)
    return blk
x = re.sub(r'<InternalPartition type="[^"]*".*?</InternalPartition>', fix, x, flags=re.S)
open(a.dst, 'w', encoding='iso-8859-15', newline='').write(x)
print('partitions:', dict(stat), '| set Virtual:', sum(made.values()))
for k, n in sorted(made.items()): print('  ', n, k)
