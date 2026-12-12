#!/usr/bin/env python3
"""Validate a zone layout and build the 3D surface model.

Usage: python3 build_zones.py zones.json model.json [--png prefix]

zones.json (written by Claude after reading the plan; coordinates in drawing mm, Level-1 frame):
{
 "project": "Project D",
 "levels": [
   {"name": "Level 1", "code": "L1", "z0": 0.0, "height": 6.0,
    "zones": [{"name": "RETAIL", "type": "Retail", "tag_area": 191.3, "polygon": [[x,y], ...]}, ...]},
   {"name": "Level 2", "code": "L2", "z0": 6.0, "height": 4.0, "zones": [...]}
 ],
 "air_boundaries": [["L1 LOBBY", "L2 VOID"]]        # optional: floor between these zones is open (Air)
}
Rules: every level must be tiled exactly (no gaps/overlaps); zone 'type' must exist in the Excel 'Zone types' sheet.

model.json: spaces (local metres, origin = min corner of all zones) and surfaces (ExteriorWall, InteriorWall,
SlabOnGrade, InteriorFloor, Air, Roof, ExposedFloor) with outward-from-first-space vertex order.
"""
import json, sys, argparse
from shapely.geometry import Polygon
from shapely.ops import unary_union

def ccw(pts):
    a = sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts)))
    return pts if a < 0 else pts[::-1]

def onseg(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    if abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) > 1e-6: return False
    return min(x1, x2) - 1e-9 <= x <= max(x1, x2) + 1e-9 and min(y1, y2) - 1e-9 <= y <= max(y1, y2) + 1e-9 and p != a and p != b


def convex_parts(g):
    """split a polygon into convex pieces (constrained triangulation + greedy merge)"""
    import shapely
    if g.convex_hull.area - g.area < 1e-4: return [g]
    tris = list(shapely.constrained_delaunay_triangles(g).geoms)
    parts = []
    while tris:
        cur = tris.pop(0); grown = True
        while grown:
            grown = False
            for t in list(tris):
                if cur.touches(t) and cur.intersection(t).length > 1e-6:
                    u = cur.union(t)
                    if u.geom_type == 'Polygon' and u.convex_hull.area - u.area < 1e-6:
                        cur = u.simplify(0); tris.remove(t); grown = True
        parts.append(cur)
    return parts

def ok_piece(g):
    return g.geom_type == 'Polygon' and g.area > 1e-3 and not g.buffer(-0.02).is_empty

def match_cross_level_walls(EXT, add):
    """Exterior wall candidates from all levels: parts that face another zone's candidate on the same wall line with an
    overlapping height become InteriorWall (a tall zone next to a room on an upper level: Project F, Dec 2026); the rest
    stays ExteriorWall. Walls are rectangles in (u along the line, z)."""
    from shapely.geometry import box as _box
    from shapely.ops import unary_union as _uu
    import math as _m
    n = len(EXT); used = [[] for _ in range(n)]
    def frame(c):
        s, p, q, z0, z1 = c; L = _m.dist(p, q); d = ((q[0] - p[0]) / L, (q[1] - p[1]) / L); return p, d, L
    def on_line(p, d, v): return abs((v[0] - p[0]) * d[1] - (v[1] - p[1]) * d[0]) < 1e-4
    keyed = {}
    for i, c in enumerate(EXT):    # bucket by line (direction-free) to keep it fast
        p, d, L = frame(c)
        if d[0] < 0 or (abs(d[0]) < 1e-9 and d[1] < 0): d = (-d[0], -d[1])
        off = round(p[0] * d[1] - p[1] * d[0], 3); keyed.setdefault((round(d[0], 4), round(d[1], 4), off), []).append(i)
    for idx in keyed.values():
        for a in range(len(idx)):
            i = idx[a]; si, pi, qi, a0, a1 = EXT[i]; p, d, L = frame(EXT[i])
            for j in idx[a + 1:]:
                sj, pj, qj, b0, b1 = EXT[j]
                if sj['id'] == si['id']: continue
                if not (on_line(p, d, pj) and on_line(p, d, qj)): continue
                u = lambda v: (v[0] - p[0]) * d[0] + (v[1] - p[1]) * d[1]
                if u(qj) - u(pj) > 0: continue          # same orientation = same side, not facing each other
                u0, u1 = max(0, min(u(pj), u(qj))), min(L, max(u(pj), u(qj))); z0, z1 = max(a0, b0), min(a1, b1)
                if u1 - u0 < 1e-3 or z1 - z0 < 1e-3: continue
                P0 = (p[0] + d[0] * u0, p[1] + d[1] * u0); P1 = (p[0] + d[0] * u1, p[1] + d[1] * u1)
                add('InteriorWall', [(P0[0], P0[1], z0), (P1[0], P1[1], z0), (P1[0], P1[1], z1), (P0[0], P0[1], z1)], [si['id'], sj['id']], si['zone'] + ' / ' + sj['zone'])
                used[i].append(_box(u0, z0, u1, z1))
                pj_, dj, Lj = frame(EXT[j]); uj = lambda v: (v[0] - pj_[0]) * dj[0] + (v[1] - pj_[1]) * dj[1]
                w0, w1 = sorted((uj(P0), uj(P1))); used[j].append(_box(w0, z0, w1, z1))
    for i, c in enumerate(EXT):
        s, p, q, z0, z1 = c; _, d, L = frame(c)
        R = _box(0, z0, L, z1)
        if used[i]: R = R.difference(_uu(used[i]))
        for g in (R.geoms if hasattr(R, 'geoms') else [R]):
            if g.is_empty or g.area < 1e-4: continue
            us = sorted(set(round(x, 6) for x, y in g.exterior.coords)); zs = sorted(set(round(y, 6) for x, y in g.exterior.coords))
            for k in range(len(zs) - 1):          # rows of rectangles
                run = None
                for m in range(len(us) - 1):
                    cell = _box(us[m], zs[k], us[m + 1], zs[k + 1])
                    inside = cell.area > 1e-9 and g.buffer(1e-7).contains(cell)
                    if inside and run is None: run = us[m]
                    if (not inside or m == len(us) - 2) and run is not None:
                        e = us[m + 1] if inside else us[m]
                        A = (p[0] + d[0] * run, p[1] + d[1] * run); B = (p[0] + d[0] * e, p[1] + d[1] * e)
                        add('ExteriorWall', [(A[0], A[1], zs[k]), (B[0], B[1], zs[k]), (B[0], B[1], zs[k + 1]), (A[0], A[1], zs[k + 1])], [s['id']], s['zone'])
                        run = None

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('zones'); ap.add_argument('model'); ap.add_argument('--png')
    a = ap.parse_args()
    Z = json.load(open(a.zones))
    allpts = [p for L in Z['levels'] for z in L['zones'] for p in z['polygon']]
    OX = min(p[0] for p in allpts); OY = min(p[1] for p in allpts)
    ok = True; spaces = []
    print(f"origin (drawing mm) = {OX:.0f}, {OY:.0f}")
    for li, L in enumerate(Z['levels']):
        ps = [Polygon(z['polygon']) for z in L['zones']]
        bad = [z['name'] for z, p in zip(L['zones'], ps) if not p.is_valid]
        u = unary_union(ps); s = sum(p.area for p in ps)
        print(f"\n{L['name']}: {len(ps)} zones, sum {s/1e6:.2f} m2, union {u.area/1e6:.2f} m2, outline parts {len(getattr(u,'geoms',[u]))}")
        if bad: print('  INVALID polygons:', bad); ok = False
        if abs(s - u.area) > 1e4: print('  OVERLAP between zones of', round((s - u.area) / 1e6, 2), 'm2'); ok = False
        if u.geom_type == 'Polygon' and len(u.interiors):
            hs = [round(Polygon(h).area/1e6,2) for h in u.interiors]; allowed = L.get('open_courts_m2', [])
            bad = [h for h in hs if not any(abs(h - x) < 1 for x in allowed)]
            print('  GAPS (holes) inside floor plate:', hs, '(declared open courts:', allowed, ')')
            if bad: ok = False
        for z, p in zip(L['zones'], ps):
            t = z.get('tag_area'); d = f"  tag {t}  diff {100*(p.area/1e6-t)/t:+.0f}%" if t else ''
            print(f"  {z['name']:<30} {z['type']:<14} {p.area/1e6:8.1f} m2{d}")
            pts = ccw([(round((x - OX) / 1000, 4), round((y - OY) / 1000, 4)) for x, y in z['polygon']])
            spaces.append(dict(id=f"sp{len(spaces)+1}", name=z['name'], zone=(z['name'] if L.get('prefix') is False or z['name'].startswith(L.get('code', '') + ' ') else f"{L.get('code','L'+str(li+1))} {z['name']}"),
                               type=z['type'], lvl=li, level=L['name'], z0=L['z0'], h=z.get('height', L['height']), poly=pts, tag=t))
    surfs = []
    def add(t, pts, adj, nm): surfs.append(dict(type=t, pts=pts, adj=adj, name=nm))
    EXT = []
    for li in range(len(Z['levels'])):
        sps = [s for s in spaces if s['lvl'] == li]
        allv = set(v for s in sps for v in s['poly']); segs = {}
        for s in sps:
            P = s['poly']
            for i in range(len(P)):
                a_, b_ = P[i], P[(i + 1) % len(P)]
                ins = sorted([v for v in allv if onseg(v, a_, b_)], key=lambda v: (v[0]-a_[0])**2 + (v[1]-a_[1])**2)
                ch = [a_] + ins + [b_]
                for p, q in zip(ch, ch[1:]): segs.setdefault(frozenset((p, q)), []).append((s, p, q))
        for k, lst in segs.items():
            s, p, q = lst[0]; z0 = s['z0']; z1 = z0 + s['h']
            pts = [(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)]
            if len(lst) == 1: EXT.append((s, p, q, z0, z1))
            elif len(lst) == 2:
                t2 = lst[1][0]; a0, a1 = s['z0'], s['z0'] + s['h']; b0, b1 = t2['z0'], t2['z0'] + t2['h']
                lo_, hi_ = max(a0, b0), min(a1, b1)
                wp = lambda z0_, z1_: [(p[0], p[1], z0_), (q[0], q[1], z0_), (q[0], q[1], z1_), (p[0], p[1], z1_)]
                if hi_ - lo_ > 1e-3: add('InteriorWall', wp(lo_, hi_), [s['id'], t2['id']], s['zone'] + ' / ' + t2['zone'])
                for zz, c0, c1, pp, qq in ((s, a0, a1, p, q), (t2, b0, b1, q, p)):   # parts of the taller zone above/below the neighbour
                    for e0, e1 in ((c0, min(c1, lo_)), (max(c0, hi_), c1)):
                        if e1 - e0 > 1e-3: EXT.append((zz, pp, qq, e0, e1))
            else: print('WARNING: edge shared by >2 zones', [x[0]['zone'] for x in lst]); ok = False
    match_cross_level_walls(EXT, add)
    air = {tuple(x) for x in Z.get('air_boundaries', [])}
    nlev = len(Z['levels'])
    for li in range(nlev):
        lo = [s for s in spaces if s['lvl'] == li]; up = [s for s in spaces if s['lvl'] != li]   # any level whose floor meets this ceiling
        for s in lo:
            P = Polygon(s['poly'])
            if li == 0: add('SlabOnGrade', [(x, y, s['z0']) for x, y in s['poly'][::-1]], [s['id']], s['zone'])
            covered = []
            for u in up:
                if abs(u['z0'] - (s['z0'] + s['h'])) > 1e-3: continue
                I = P.intersection(Polygon(u['poly']))
                for g in getattr(I, 'geoms', [I]):
                    if not ok_piece(g): continue
                    covered.append(g); r = ccw([(round(x, 4), round(y, 4)) for x, y in list(g.simplify(1e-4).exterior.coords)[:-1]])
                    t = 'Air' if (s['zone'], u['zone']) in air or (u['zone'], s['zone']) in air else 'InteriorFloor'
                    add(t, [(x, y, u['z0']) for x, y in r[::-1]], [u['id'], s['id']], u['zone'] + ' / ' + s['zone'])
            rest = P.difference(unary_union(covered)) if covered else P
            for g0 in getattr(rest, 'geoms', [rest]):
                for g in (convex_parts(g0) if ok_piece(g0) and covered else [g0]):   # partly covered roofs: convex pieces (E+ shading)
                    if ok_piece(g):
                        r = ccw([(round(x, 4), round(y, 4)) for x, y in list(g.exterior.coords)[:-1]])
                        add('Roof', [(x, y, s['z0'] + s['h']) for x, y in r], [s['id']], s['zone'])
    for u in spaces:   # floors not resting on any zone below (and not on ground) -> exposed floor
        if u['lvl'] == 0: continue
        below = [Polygon(s['poly']) for s in spaces if abs(s['z0'] + s['h'] - u['z0']) < 1e-3]
        rest = Polygon(u['poly']).difference(unary_union(below)) if below else Polygon(u['poly'])
        for g0 in getattr(rest, 'geoms', [rest]):
            for g in (convex_parts(g0) if ok_piece(g0) else []):
                if ok_piece(g):
                    r = ccw([(round(x, 4), round(y, 4)) for x, y in list(g.exterior.coords)[:-1]])
                    add('ExposedFloor', [(x, y, u['z0']) for x, y in r[::-1]], [u['id']], u['zone'])
    import collections
    print('\nsurfaces', dict(collections.Counter(s['type'] for s in surfs)))
    json.dump(dict(project=Z.get('project', ''), origin_mm=[OX, OY], levels=[{k: v for k, v in L.items() if k != 'zones'} for L in Z['levels']],
                   spaces=spaces, surfaces=surfs), open(a.model, 'w'), indent=1)
    if a.png: preview(spaces, a.png)
    print('\nRESULT:', 'OK' if ok else 'FIX THE ISSUES ABOVE')

def preview(spaces, prefix):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    types = sorted(set(s['type'] for s in spaces)); cmap = plt.get_cmap('tab20')
    C = {t: cmap(i % 20) for i, t in enumerate(types)}
    levs = sorted(set(s['lvl'] for s in spaces))
    fig, axs = plt.subplots(len(levs), 1, figsize=(20, 7 * len(levs)), squeeze=False)
    for ax, li in zip(axs[:, 0], levs):
        for s in [s for s in spaces if s['lvl'] == li]:
            P = Polygon(s['poly']); x, y = P.exterior.xy; ax.fill(x, y, color=C[s['type']], ec='k', lw=0.8)
            c = P.representative_point(); b = P.bounds
            ax.text(c.x, c.y, f"{s['name']}\n{P.area:.1f} m²", ha='center', va='center', fontsize=7,
                    rotation=90 if (b[2]-b[0]) < 3.5 and (b[3]-b[1]) > 5 else 0)
        ax.set_aspect('equal'); ax.set_title(f"{[s for s in spaces if s['lvl']==li][0]['level']}")
    fig.tight_layout(); fig.savefig(prefix + '_plans.png', dpi=90)
    fig = plt.figure(figsize=(18, 11)); ax = fig.add_subplot(111, projection='3d')
    for s in spaces:
        z0, z1, P = s['z0'], s['z0'] + s['h'], s['poly']
        faces = [[(x, y, z1) for x, y in P]] + [[(P[i][0], P[i][1], z0), (P[i-1][0], P[i-1][1], z0), (P[i-1][0], P[i-1][1], z1), (P[i][0], P[i][1], z1)] for i in range(len(P))]
        ax.add_collection3d(Poly3DCollection(faces, facecolor=C[s['type']], edgecolor='k', linewidths=0.3, alpha=0.5))
    xs = [p[0] for s in spaces for p in s['poly']]; ys = [p[1] for s in spaces for p in s['poly']]; zt = max(s['z0'] + s['h'] for s in spaces)
    r = max(max(xs), max(ys)); ax.set_xlim(0, r); ax.set_ylim(0, r); ax.set_zlim(0, max(zt, r / 3)); ax.set_axis_off(); ax.view_init(35, -60)
    fig.savefig(prefix + '_3d.png', dpi=80, bbox_inches='tight')

if __name__ == '__main__':
    main()
