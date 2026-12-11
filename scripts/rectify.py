import json, sys
import numpy as np
from shapely.geometry import Polygon
def canon(vals, tol=120):
    v = np.sort(np.unique(vals)); m = {}; grp = [v[0]]
    for a in v[1:]:
        if a - grp[-1] <= tol: grp.append(a)
        else:
            c = round(float(np.median(grp))); m.update({g: c for g in grp}); grp = [a]
    c = round(float(np.median(grp))); m.update({g: c for g in grp}); return m
def rectify(zones, maxdiag=450, maps=None):
    if maps: mx, my = maps
    else:
        xs = [p[0] for z in zones for p in z['polygon']]; ys = [p[1] for z in zones for p in z['polygon']]
        mx, my = canon(xs), canon(ys)
    bad = 0
    for z in zones:
        P = [(mx[x], my[y]) for x, y in z['polygon']]
        out = []
        for i in range(len(P)):
            p, q = P[i], P[(i + 1) % len(P)]
            out.append(p)
            dx, dy = abs(q[0] - p[0]), abs(q[1] - p[1])
            if 0 < dx <= maxdiag and 0 < dy <= maxdiag:
                a, b = sorted([p, q]); out.append((a[0], b[1]))     # canonical corner, same for both neighbours
        # drop duplicates / collinear
        o = []
        for v in out:
            if not o or v != o[-1]: o.append(v)
        if o[0] == o[-1]: o.pop()
        g = Polygon(o).simplify(0)
        if not g.is_valid or g.geom_type != 'Polygon':
            bad += 1; g = Polygon(P).buffer(0)
            g = max(getattr(g, 'geoms', [g]), key=lambda x: x.area).simplify(0)
        z['polygon'] = [[int(x), int(y)] for x, y in list(g.exterior.coords)[:-1]]
    return bad
if __name__ == '__main__':
    Z = json.load(open(sys.argv[1]))
    allz = [z for L in Z['levels'] for z in L['zones']]
    maps = (canon([p[0] for z in allz for p in z['polygon']]), canon([p[1] for z in allz for p in z['polygon']]))
    for L in Z['levels']:
        n0 = sum(len(z['polygon']) for z in L['zones']); b = rectify(L['zones'], maps=maps)
        print(L['code'], 'vertices', n0, '->', sum(len(z['polygon']) for z in L['zones']), 'invalid kept', b)
    json.dump(Z, open(sys.argv[2], 'w'))
