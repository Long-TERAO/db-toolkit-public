"""Regularise a polygon: edge directions snapped to multiples of 45 deg, short chamfers / notches removed, corners rebuilt
from line intersections (no rounded or warped corners)."""
import math
from shapely.geometry import Polygon
def _ang(a, b): return math.atan2(b[1] - a[1], b[0] - a[0])
def regularize(p, short=450, chamfer=900):
    c = list(p.exterior.coords)[:-1]
    if len(c) < 4: return p
    E = []
    for i in range(len(c)):
        a, b = c[i], c[(i + 1) % len(c)]; L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 1: continue
        k = round(_ang(a, b) / (math.pi / 4)) % 8
        E.append(dict(k=k, L=L, m=((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), w=L))
    def drop(E):
        ch = True
        while ch and len(E) > 4:
            ch = False
            for i, e in enumerate(E):
                diag = e['k'] % 2 == 1
                if e['L'] < short or (diag and e['L'] < chamfer):
                    nb = [E[i - 1]['k'], E[(i + 1) % len(E)]['k']]
                    if diag and all(k % 2 == 1 for k in nb): continue   # part of a real diagonal run
                    del E[i]; ch = True; break
        return E
    E = drop(E)
    # merge consecutive edges with the same direction (length-weighted offset)
    M = []
    for e in E:
        if M and M[-1]['k'] == e['k']:
            f = M[-1]; W = f['w'] + e['w']
            f['m'] = ((f['m'][0] * f['w'] + e['m'][0] * e['w']) / W, (f['m'][1] * f['w'] + e['m'][1] * e['w']) / W); f['w'] = W
        else: M.append(dict(e))
    if len(M) > 1 and M[0]['k'] == M[-1]['k']:
        f, e = M[0], M.pop(); W = f['w'] + e['w']
        f['m'] = ((f['m'][0] * f['w'] + e['m'][0] * e['w']) / W, (f['m'][1] * f['w'] + e['m'][1] * e['w']) / W); f['w'] = W
    if len(M) < 3: return p
    V = []
    for i in range(len(M)):
        e, f = M[i], M[(i + 1) % len(M)]
        ta, tb = e['k'] * math.pi / 4, f['k'] * math.pi / 4
        d1 = (math.cos(ta), math.sin(ta)); d2 = (math.cos(tb), math.sin(tb))
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-9:   # parallel (a jog): perpendicular link
            n = (-d1[1], d1[0]); off = (f['m'][0] - e['m'][0]) * n[0] + (f['m'][1] - e['m'][1]) * n[1]
            # end of e projected, then step across
            t = (f['m'][0] - e['m'][0]) * d1[0] + (f['m'][1] - e['m'][1]) * d1[1]
            q = (e['m'][0] + d1[0] * t / 2, e['m'][1] + d1[1] * t / 2)
            V += [q, (q[0] + n[0] * off, q[1] + n[1] * off)]
            continue
        dx, dy = f['m'][0] - e['m'][0], f['m'][1] - e['m'][1]
        t = (dx * d2[1] - dy * d2[0]) / den
        V.append((e['m'][0] + d1[0] * t, e['m'][1] + d1[1] * t))
    q = Polygon([(round(x), round(y)) for x, y in V])
    if not q.is_valid or abs(q.area - p.area) > 0.08 * p.area + 1e6: return p
    return q

from shapely.geometry import LineString, Point
from shapely.ops import split as _split
import shapely
def _hit(p, start, u, D, skip):
    ray = LineString([start, (start[0] + u[0] * D, start[1] + u[1] * D)])
    best = None
    for ring in [p.exterior] + list(p.interiors):
        if ring.equals(skip): continue
        x = ray.intersection(ring)
        for g in getattr(x, 'geoms', [x]):
            if g.is_empty: continue
            for c in (g.coords if g.geom_type != 'Point' else [g.coords[0]]):
                d = Point(start).distance(Point(c))
                if d > 1 and (best is None or d < best[0]): best = (d, c)
    return best
def dehole_short(p, axes=(0, 1, 2, 3, 4, 5, 6, 7)):
    """Remove holes with the shortest straight cuts: a hole edge extended both ways to the first boundary it meets."""
    if not p.interiors: return [p]
    from shapely.geometry import MultiLineString
    b = p.bounds; D = (b[2] - b[0]) + (b[3] - b[1]); cands = []
    for h in p.interiors:
        c = list(h.coords)
        for a_, b_ in zip(c[:-1], c[1:]):
            L = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
            if L < 300: continue
            k = round(math.atan2(b_[1] - a_[1], b_[0] - a_[0]) / (math.pi / 4)) % 8
            if k not in axes: continue
            u = ((b_[0] - a_[0]) / L, (b_[1] - a_[1]) / L)
            h1 = _hit(p, b_, u, D, h); h2 = _hit(p, a_, (-u[0], -u[1]), D, h)
            if h1 and h2: cands.append((h1[0] + h2[0] + (1e9 if k % 2 else 0), a_, b_, u, h1, h2))
    e = 5; nh = len(p.interiors)
    for tot, a_, b_, u, h1, h2 in sorted(cands, key=lambda c: c[0]):
        cut = MultiLineString([[(h2[1][0] - u[0] * e, h2[1][1] - u[1] * e), (a_[0] + u[0] * e, a_[1] + u[1] * e)],
                               [(b_[0] - u[0] * e, b_[1] - u[1] * e), (h1[1][0] + u[0] * e, h1[1][1] + u[1] * e)]])
        parts = [q for q in _split(p, cut).geoms if q.area > 1]
        if len(parts) >= 2 or sum(len(q.interiors) for q in parts) < nh:
            return [x for q in parts for x in dehole_short(shapely.set_precision(q, 1), axes)]
    return [p]
