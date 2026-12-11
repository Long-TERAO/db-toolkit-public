#!/usr/bin/env python3
"""Cluster room tag text lines (L0x-NAME / continuation / 'NN m²') and attach leader-arrow anchors.
usage: tags.py info.json geom.pkl out.json [--prefix L0]"""
import json, pickle, re, sys, math
info, geom, out = sys.argv[1:4]
I = json.load(open(info)); G = pickle.load(open(geom, 'rb'))
texts = [t for t in I['texts'] if 'AREA-IDEN' in t['layer']]
tags = []; cur = None
for t in texts:
    s = t['text'].strip()
    m = re.match(r'^([\d.]+)\s*m', s)
    if re.match(r'^L0\d-', s) or (cur is None and not m):
        cur = dict(name=s, pts=[(t['x'], t['y'])], segs=[], area=None); tags.append(cur)
        cur['segs'].append((t['x'], t['y'], t['x'] + len(s) * (t['h'] or 250) * 0.7))
    elif m and cur is not None and cur['area'] is None:
        cur['area'] = float(m.group(1)); cur['pts'].append((t['x'], t['y'])); cur['segs'].append((t['x'], t['y'], t['x'] + len(s) * (t['h'] or 250) * 0.7))
    elif cur is not None and cur['area'] is None:
        cur['name'] += ' ' + s; cur['pts'].append((t['x'], t['y'])); cur['segs'].append((t['x'], t['y'], t['x'] + len(s) * (t['h'] or 250) * 0.7))
    else:
        cur = dict(name=s, pts=[(t['x'], t['y'])], segs=[], area=None); tags.append(cur)
        cur['segs'].append((t['x'], t['y'], t['x'] + len(s) * (t['h'] or 250) * 0.7))
# leaders: arrow triangles + line chains on AREA-IDEN layer
lines = [p for l, b, p in G if l == 'A-AREA-IDEN' and len(p) == 2]
tris = [p for l, b, p in G if l == 'A-AREA-IDEN' and len(p) >= 4 and p[0] == p[-1]]
def d(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])
leaders = []
for tr in tris:
    v = tr[:3]; c = (sum(p[0] for p in v) / 3, sum(p[1] for p in v) / 3)
    # tip: vertex farthest from the other two's midpoint
    tip = max(v, key=lambda p: min(d(p, q) for q in v if q != p))
    # follow chain of lines starting near the triangle
    end = None; pts = [c]; used = set()
    for _ in range(5):
        best = None
        for i, (p, q) in enumerate(lines):
            if i in used: continue
            for A, B in ((p, q), (q, p)):
                if d(A, pts[-1]) < 150: best = (i, B)
        if not best: break
        used.add(best[0]); pts.append(best[1])
    if len(pts) > 1: leaders.append((tip, pts[-1]))
def sd(f, sg):
    x0, y, x1 = sg; y -= 150
    return math.hypot(max(x0 - f[0], 0, f[0] - x1), f[1] - y)
pairs = sorted((min(sd(far, g) for g in t['segs']), ti, li) for ti, t in enumerate(tags) for li, (tip, far) in enumerate(leaders))
ut, ul = set(), set()
for dd, ti, li in pairs:
    if dd > 4000 or ti in ut or li in ul: continue
    ut.add(ti); ul.add(li); tags[ti]['anchor'] = list(leaders[li][0]); tags[ti]['leader'] = True
for t in tags:
    if 'anchor' not in t:
        xs = [p[0] for p in t['pts']]; ys = [p[1] for p in t['pts']]
        t['anchor'] = [sum(xs) / len(xs) + 600, sum(ys) / len(ys) - 300]; t['leader'] = False
    t['x'], t['y'] = t['pts'][0]; t.pop('segs', None)
    t['name'] = re.sub(r'\s+', ' ', t['name'])
json.dump(tags, open(out, 'w'), indent=0)
print(len(tags), 'tags,', sum(t['leader'] for t in tags), 'with leaders;', len(leaders), 'leaders found')
for t in tags:
    if t['area'] is None: print('  no area:', t['name'])
