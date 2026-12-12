"""Remove door notches, jamb bumps and small jogs from traced zones, level by level, keeping a gap-free / overlap-free tiling.
(Project A v8, 9 Dec 2026: raster-traced rooms kept 0.1-0.4 m notches where door openings were closed - they showed in
DesignBuilder as morphed walls around every door.)

Per zone: every orthogonal edge shorter than --short (default 450 mm) whose neighbours are parallel (a jog) is removed and
the two neighbours are merged onto the line of the LONGER one (the wall centre line), so a notch or bump of any width
whose sides are < --short disappears and both zones on the same wall land on the same line. Diagonal edges are kept.
Zones smaller than --min-area m2 or narrower than 2 x --short are left as they are (shafts, lifts).
Per level: coordinates are snapped level-wide (rectify.canon, 120 mm, heaviest-free median), the floor plate is
denotched the same way, overlaps go to the zone whose original polygon covered them, gaps to the neighbour sharing the
longest boundary. Prints every changed zone with its area change; run build_zones.py afterwards (must be RESULT: OK).
usage: python3 denotch.py zones.json zones_out.json [--short 450] [--min-area 1.5] [--report denotch.csv]"""
import json, sys, math, argparse, collections
import shapely
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union, polygonize
from shapely.geometry import LineString
sys.path.insert(0, __import__('os').path.dirname(__file__))
from rectify import canon

def _lines(c):
    L = []
    for i in range(len(c)):
        a, b = c[i], c[(i + 1) % len(c)]; dx, dy = b[0] - a[0], b[1] - a[1]; ln = math.hypot(dx, dy)
        if ln < 1: continue
        o = 'H' if abs(dy) < 1 else 'V' if abs(dx) < 1 else 'D'
        L.append(dict(o=o, a=a, b=b, L=ln, v=(a[1] + b[1]) / 2 if o == 'H' else (a[0] + b[0]) / 2 if o == 'V' else None))
    return L

def _merge(L):
    # merge consecutive collinear lines (unary_union keeps vertices on straight edges)
    M = []
    for e in L:
        if M and M[-1]['o'] == e['o'] != 'D' and abs(M[-1]['v'] - e['v']) < 1: M[-1] = dict(M[-1], L=M[-1]['L'] + e['L'], b=e['b'])
        else: M.append(dict(e))
    while len(M) > 1 and M[0]['o'] == M[-1]['o'] != 'D' and abs(M[0]['v'] - M[-1]['v']) < 1:
        M[0] = dict(M[0], a=M[-1]['a'], L=M[0]['L'] + M[-1]['L']); M.pop()
    return M

def _isect(e, f):
    if e['o'] == 'H' and f['o'] == 'V': return (f['v'], e['v'])
    if e['o'] == 'V' and f['o'] == 'H': return (e['v'], f['v'])
    # general line intersection (diagonals)
    def ln(g):
        if g['o'] == 'H': return (g['a'][0], g['v']), (1, 0)
        if g['o'] == 'V': return (g['v'], g['a'][1]), (0, 1)
        return g['a'], (g['b'][0] - g['a'][0], g['b'][1] - g['a'][1])
    (p, d1), (q, d2) = ln(e), ln(f); den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-9: return None
    t = ((q[0] - p[0]) * d2[1] - (q[1] - p[1]) * d2[0]) / den
    return (p[0] + d1[0] * t, p[1] + d1[1] * t)

def denotch_poly(P, short=450):
    c = [tuple(p) for p in (list(P.exterior.coords)[:-1] if hasattr(P, 'exterior') else P)]
    L = _merge(_lines(c))
    # runs of short edges (any direction: door notches, jamb bumps, arcs drawn as segments, small chamfers) between two
    # long edges: parallel long edges -> one line on the longer one's line; otherwise -> their intersection (corner)
    for _ in range(500):
        n = len(L)
        if n <= 4: break
        done = False
        def sh(e):   # short edge, or a shallow diagonal (offset < short across its run: drawn facade kinks, fins)
            return e['L'] < short or e['o'] == 'D' and min(abs(e['b'][0] - e['a'][0]), abs(e['b'][1] - e['a'][1])) <= short
        for i in range(n):
            if sh(L[i]) or not sh(L[(i + 1) % n]): continue
            k = i + 1
            while sh(L[k % n]) and k - i < n: k += 1
            if k - i >= n - 1: break
            e, f = L[i], L[k % n]
            run = [L[j % n] for j in range(i + 1, k)]
            R = L[i:] + L[:i]                      # rotate: e first, run, f
            rest = R[k - i + 1:]
            if e['o'] == f['o'] != 'D':
                keep = e if e['L'] >= f['L'] else f
                m = dict(o=e['o'], a=e['a'], b=f['b'], L=e['L'] + f['L'], v=keep['v'])
                L = _merge([m] + rest)
            elif e['o'] != 'D' and f['o'] != 'D' or all(sh(r) for r in run):
                if _isect(e, f) is None: continue
                L = _merge([e, f] + rest)
            else: continue
            done = True; break
        if not done: break
    M = _merge(L)
    V = []
    for i in range(len(M)):
        q = _isect(M[i], M[(i + 1) % len(M)])
        if q is None: return None
        V.append((round(q[0]), round(q[1])))
    if len(V) < 3: return None
    Q = Polygon(V)
    return Q if Q.is_valid and Q.area > 0 else shapely.make_valid(Q)

def _poly(g):
    if g.geom_type == 'Polygon': return g
    ps = [p for p in getattr(g, 'geoms', []) if p.geom_type == 'Polygon']
    return max(ps, key=lambda p: p.area) if ps else None

def clean(g):
    g = shapely.simplify(g, 1)
    return g

def run_level(zones, short=450, min_area=1.5, rep=None, lvl=''):
    orig = [Polygon(z['polygon']) for z in zones]
    plate0 = unary_union(orig)
    newp = []
    for z, P in zip(zones, orig):
        mrr = P.minimum_rotated_rectangle; e = list(mrr.exterior.coords)
        w = min(math.dist(e[0], e[1]), math.dist(e[1], e[2]))
        Q = None if P.area < min_area * 1e6 or w < 2 * short else denotch_poly(P, short)
        q = _poly(Q) if Q is not None else None
        newp.append(q if q is not None else P)
    # level-wide snap
    xs = [x for p in newp for x, y in p.exterior.coords]; ys = [y for p in newp for x, y in p.exterior.coords]
    mx, my = canon(xs), canon(ys)
    snapped = [Polygon([(mx[x], my[y]) for x, y in p.exterior.coords]) for p in newp]
    # a thin zone (shaft) can collapse when its sides snap to one line: keep it unsnapped then (Project F, Dec 2026)
    newp = [(s if s.is_valid else _poly(shapely.make_valid(s))) or p for s, p in zip(snapped, newp)]
    newp = [s if s.area > 0.3 * p.area else p for s, p in zip(newp, orig)]
    # plate
    parts = list(plate0.geoms) if plate0.geom_type == 'MultiPolygon' else [plate0]
    plate = []
    for pp in parts:
        q = denotch_poly(Polygon(pp.exterior.coords), short) if pp.area > 20e6 else Polygon(pp.exterior.coords)
        q = _poly(q) if q is not None else Polygon(pp.exterior.coords)
        q = Polygon([(mx.get(x, x), my.get(y, y)) for x, y in q.exterior.coords])
        for h in pp.interiors: q = q.difference(Polygon(h))
        plate.append(q)
    plate = unary_union(plate)
    Q = [p.intersection(plate) for p in newp]
    # overlaps and gaps: each piece goes where the two zones end up with the fewest corners (a sliver along a wall goes
    # to the zone it squares off); ties -> the zone whose original polygon covered it
    def nv(g):
        g = shapely.simplify(shapely.set_precision(g, 1), 1)
        ps = [p for p in (g.geoms if hasattr(g, 'geoms') else [g]) if p.geom_type == 'Polygon' and not p.is_empty]
        return sum(len(p.exterior.coords) - 1 + 500 * len(p.interiors) for p in ps) + (50 if g.geom_type != 'Polygon' else 0)
    n = len(Q)
    tree = shapely.STRtree(Q)
    for i in range(n):
        for j in tree.query(Q[i]):
            j = int(j)
            if j <= i: continue
            I = Q[i].intersection(Q[j])
            if I.area < 1e3: continue
            c1 = nv(Q[i].difference(I)) + nv(Q[j]); c2 = nv(Q[i]) + nv(Q[j].difference(I))
            if c1 < c2 or c1 == c2 and orig[j].intersection(I).area > orig[i].intersection(I).area: Q[i] = Q[i].difference(I)
            else: Q[j] = Q[j].difference(I)
    G = plate.difference(unary_union(Q))
    # cut gap strips at every neighbouring zone corner, so a strip along a facade is shared out zone by zone
    pieces = []
    for g in (list(G.geoms) if hasattr(G, 'geoms') else [G]):
        if g.geom_type != 'Polygon' or g.area < 1e3: continue
        x0, y0, x1, y1 = g.bounds; cuts = []
        for j in tree.query(g.buffer(50)):
            for x, y in Q[int(j)].exterior.coords if Q[int(j)].geom_type == 'Polygon' else []:
                if x0 < x < x1: cuts.append(LineString([(x, y0 - 1), (x, y1 + 1)]))
                if y0 < y < y1: cuts.append(LineString([(x0 - 1, y), (x1 + 1, y)]))
        if cuts:
            parts = [q for q in polygonize(unary_union([g.boundary] + cuts)) if g.contains(q.representative_point())]
            pieces += parts or [g]
        else: pieces.append(g)
    for g in sorted(pieces, key=lambda q: -q.area):
        if g.area < 1e3: continue
        best, bc = None, None
        for j in tree.query(g.buffer(5)):
            j = int(j); l = Q[j].buffer(5).intersection(g.boundary).length
            if l < 10: continue
            u = unary_union([Q[j], g]).intersection(plate)
            c = (nv(u) - nv(Q[j]), -l)
            if bc is None or c < bc: best, bc = j, c
        if best is not None: Q[best] = unary_union([Q[best], g]).intersection(plate)
    # final: clean coordinates to the mm and remove any leftover overlap (later zone yields)
    Q = [shapely.set_precision(q, 1) for q in Q]
    for i in range(n):
        for j in range(i + 1, n):
            if Q[i].intersects(Q[j]) and Q[i].intersection(Q[j]).area > 0: Q[j] = shapely.set_precision(Q[j].difference(Q[i]), 1)
    out = []
    for z, P, q in zip(zones, orig, Q):
        q = _poly(shapely.make_valid(clean(shapely.set_precision(q, 1))))
        if q is None or q.area < 0.2 * P.area: q = P; print(f'  kept original {lvl} {z["name"]}')
        q = Polygon(q.exterior.coords)    # zones carry no holes
        nv0, nv1 = len(P.exterior.coords) - 1, len(q.exterior.coords) - 1
        if rep is not None and (nv0 != nv1 or abs(q.area - P.area) > 1e4):
            rep.append((lvl, z['name'], nv0, nv1, round(P.area / 1e6, 2), round(q.area / 1e6, 2)))
        z = dict(z); z['polygon'] = [[int(round(x)), int(round(y))] for x, y in list(q.exterior.coords)[:-1]]; out.append(z)
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('inp'); ap.add_argument('out')
    ap.add_argument('--short', type=float, default=450); ap.add_argument('--min-area', type=float, default=1.5)
    ap.add_argument('--report'); a = ap.parse_args()
    Z = json.load(open(a.inp)); rep = []
    for L in Z['levels']:
        L['zones'] = run_level(L['zones'], a.short, a.min_area, rep, L.get('name', L.get('code')))
    json.dump(Z, open(a.out, 'w'), indent=1)
    for r in rep: print('  %-22s %-32s vertices %3d -> %3d  area %8.2f -> %8.2f m2' % r)
    print(len(rep), 'zones changed')
    if a.report:
        import csv
        with open(a.report, 'w', newline='') as f: csv.writer(f).writerows([('level', 'zone', 'vertices_before', 'vertices_after', 'm2_before', 'm2_after')] + rep)
