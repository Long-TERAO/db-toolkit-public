#!/usr/bin/env python3
"""Automatic room polygons from wall linework by rasterisation (plans with many rooms - Project A: 130 rooms/floor).
usage: raster_zones.py geom.pkl info.json tags.json out.json x0 x1 y0 y1 --layers A-WALL,A-WALL-PATT#H,A-GLAZ-CURT,...
       --doors-json plan_doors.json [--extra lines.json] [--addtags tags2.json] [--px 50] [--erode 100] [--png out.png]
- barriers: polylines of --layers (hatches filled) + each door closed by a straight 200 mm wall on its insert line
  (extract_doors.py) + optional --extra virtual partitions (list of polylines, mm)
- each free region becomes a zone; a region with several tags is split by nearest tag anchor (check these!);
  regions without tag are 'UNTAGGED n'; walls are shared out to the nearest region; outside = region touching the frame
- output: list of {name, tag_area, area, polygon(mm)}; exact tiling (coverage-simplified); a zone wrapping a core
  (polygon with a hole) is split in two by a vertical cut through the hole
- bbox x0..y1 must contain only the building(s) to model (crop away site huts, landscape)
Then: rectify.py (orthogonal corners, joint snapping across levels) before build_zones.py.
"""
import argparse, pickle, json, numpy as np, cv2
from scipy import ndimage
import rasterio.features, rasterio.transform
from shapely.geometry import shape, Polygon, Point
import shapely

ap = argparse.ArgumentParser()
for k in ['geom', 'info', 'tags', 'out']: ap.add_argument(k)
for k in ['x0', 'x1', 'y0', 'y1']: ap.add_argument(k, type=float)
ap.add_argument('--layers', required=True); ap.add_argument('--px', type=float, default=50)
ap.add_argument('--erode', type=float, default=100); ap.add_argument('--doors', default='A-DOOR')
ap.add_argument('--png'); ap.add_argument('--minroom', type=float, default=0.6)
ap.add_argument('--open-px', dest='open_px', type=int, default=24)
ap.add_argument('--addtags')
ap.add_argument('--doors-json', dest='doors_json')
ap.add_argument('--extra', help='json list of extra barrier polylines (mm)')
ap.add_argument('--keep', help='json list of polygons (mm): only keep pixels inside (floor plate clip)')
a = ap.parse_args()
P = a.px; W = int((a.x1 - a.x0) / P) + 1; H = int((a.y1 - a.y0) / P) + 1
def pix(pts): return np.array([[(x - a.x0) / P, (a.y1 - y) / P] for x, y in pts], dtype=np.int32)
B = np.zeros((H, W), np.uint8)
lays = set(a.layers.split(','))
for l, b, pts in pickle.load(open(a.geom, 'rb')):
    if l not in lays or len(pts) < 2: continue
    q = pix(pts)
    if l.endswith('#H') and len(pts) > 2: cv2.fillPoly(B, [q], 1)
    cv2.polylines(B, [q], False, 1, thickness=2)
info = json.load(open(a.info))
# doors: close the wall opening with a straight wall (flat wall), along the wall direction only
if a.doors_json:   # close each door opening with a straight wall on the door's wall line (insert point + rotation)
    for d in json.load(open(a.doors_json)):
        r = round(d['rot']) % 180; bx0, by0, bx1, by1 = d['bb']
        if r == 0: seg = [(bx0 - 100, d['y']), (bx1 + 100, d['y'])]
        elif r == 90: seg = [(d['x'], by0 - 100), (d['x'], by1 + 100)]
        else: continue
        cv2.polylines(B, [pix(seg)], False, 1, thickness=4)
else:
    print('WARNING: no --doors-json: door openings stay open and rooms will leak into each other')

if a.extra:
    for pl in json.load(open(a.extra)): cv2.polylines(B, [pix(pl)], False, 1, thickness=3)
B = ndimage.binary_closing(B, structure=np.ones((8, 8))).astype(np.uint8)
pass
free = B == 0
lab, n = ndimage.label(free)
outside = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
sizes = ndimage.sum(np.ones_like(lab), lab, range(n + 1))
tags = json.load(open(a.tags)) + (json.load(open(a.addtags)) if a.addtags else [])
comp_tags = {}
for t in tags:
    x, y = t['anchor'] if t.get('anchor') else (t['x'], t['y'])
    c, r = int((x - a.x0) / P), int((a.y1 - y) / P)
    if not (0 <= r < H and 0 <= c < W): continue
    L = lab[r, c]
    if L == 0:  # on a wall/door: search nearest free pixel
        rr, cc = np.nonzero(lab[max(r-20,0):r+21, max(c-20,0):c+21]);
        if len(rr) == 0: continue
        k = np.argmin((rr - min(r,20))**2 + (cc - min(c,20))**2); L = lab[max(r-20,0)+rr[k], max(c-20,0)+cc[k]]
    if L in outside: print('tag outside building:', t['name']); continue
    comp_tags.setdefault(L, []).append(t)
# interior = everything not outside, holes filled
inside = ~np.isin(lab, list(outside))
inside = ndimage.binary_fill_holes(inside)
if a.keep:
    K = np.zeros_like(B); [cv2.fillPoly(K, [pix(p)], 1) for p in json.load(open(a.keep))]; inside &= K.astype(bool)
inside = ndimage.binary_opening(inside, structure=np.ones((a.open_px, a.open_px)))
e = int(round(a.erode / P))
if e: inside = ndimage.binary_erosion(inside, iterations=e)
# seed labels: components (tagged or big untagged)
seed = np.zeros_like(lab); names = {}; nid = 0
for L in range(1, n + 1):
    if L in outside: continue
    ts = comp_tags.get(L, [])
    if not ts and sizes[L] * P * P / 1e6 < a.minroom: continue
    nid += 1; seed[lab == L] = nid; names[nid] = ts
# multi-tag components: split by nearest tag anchor
for k, ts in list(names.items()):
    if len(ts) < 2: continue
    rr, cc = np.nonzero(seed == k)
    A = np.array([[(a.y1 - (t['anchor'] or [t['x'], t['y']])[1]) / P, ((t['anchor'] or [t['x'], t['y']])[0] - a.x0) / P] for t in ts])
    d = (rr[:, None] - A[None, :, 0])**2 + (cc[:, None] - A[None, :, 1])**2; j = d.argmin(1)
    names[k] = [ts[0]]
    for i in range(1, len(ts)):
        nid += 1; m = j == i; seed[rr[m], cc[m]] = nid; names[nid] = [ts[i]]
    print('split component among', [t['name'] for t in ts])
seed[~inside] = 0
# expand seeds into walls (nearest seed) inside the plate
dist, (ir, ic) = ndimage.distance_transform_edt(seed == 0, return_indices=True)
full = seed[ir, ic]; full[~inside] = 0
for it in range(4):   # keep only the largest 4-connected piece of each zone; refill the rest from neighbours
    changed = 0
    objs = ndimage.find_objects(full)
    for k, sl in enumerate(objs, 1):
        if sl is None: continue
        sub = full[sl] == k; pl, pn = ndimage.label(sub)
        if pn < 2: continue
        sz = ndimage.sum(sub, pl, range(1, pn + 1)); keep = 1 + int(np.argmax(sz))
        v = full[sl]; v[(pl > 0) & (pl != keep)] = 0; changed += 1
    if not changed: break
    hole = (full == 0) & inside
    _, (ir, ic) = ndimage.distance_transform_edt(full == 0, return_indices=True)
    f2 = full[ir, ic]; full[hole] = f2[hole]
# drop tiny fragments by relabelling disconnected pieces to neighbours handled by vectorising largest part only
tr = rasterio.transform.Affine(P, 0, a.x0, 0, -P, a.y1)
polys = {}
for geom, val in rasterio.features.shapes(full.astype(np.int32), mask=full > 0, transform=tr, connectivity=4):
    polys.setdefault(int(val), []).append(shape(geom))
ids = sorted(polys)
from shapely.ops import unary_union
merged = [unary_union(polys[i]) for i in ids]
simp = shapely.coverage_simplify(np.array(merged, dtype=object), P * 1.5, simplify_boundary=True)
out = []; unl = 0
for i, g in zip(ids, simp):
    parts = list(getattr(g, 'geoms', [g]))
    parts.sort(key=lambda p: -p.area)
    if len(parts) > 1 and parts[1].area > 1e6: print('WARNING multipart', names[i][0]['name'] if names[i] else i, [round(p.area/1e6,1) for p in parts])
    poly = parts[0]
    t = names[i][0] if names[i] else None
    if t is None: unl += 1
    nm = t['name'] if t else f'UNTAGGED {unl}'
    pieces = [poly]
    if poly.interiors:
        from shapely.ops import split
        from shapely.geometry import LineString
        hx = Polygon(poly.interiors[0]).centroid.x; b = poly.bounds
        pieces = sorted(split(poly, LineString([(hx, b[1] - 10), (hx, b[3] + 10)])).geoms, key=lambda p: -p.area)
        print('hole in', nm, '-> split in', len(pieces))
    for k, pc in enumerate(pieces):
        out.append(dict(name=nm + (f' {k+1}' if k else ''), tag_area=(t['area'] if t else None) if not k else None,
                    area=round(pc.area / 1e6, 1), polygon=[[round(x), round(y)] for x, y in list(pc.exterior.coords)[:-1]],
                    parts=[]))
json.dump(out, open(a.out, 'w'), indent=0)
print(len(out), 'zones;', unl, 'untagged; plate', round(sum(z['area'] for z in out), 1), 'm2')
if a.png:
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(40, 40 * (a.y1 - a.y0) / (a.x1 - a.x0))); ax = fig.add_axes([0.01, 0.01, 0.98, 0.98])
    rng = np.random.default_rng(1)
    for z in out:
        p = Polygon(z['polygon']); x, y = p.exterior.xy
        ax.fill(x, y, color=rng.random(3) * 0.5 + 0.5, ec='k', lw=0.6)
        c = p.representative_point(); ax.text(c.x, c.y, f"{z['name']}\n{z['area']} / {z['tag_area']}", fontsize=6, ha='center', va='center',
            color='r' if z['tag_area'] is None or abs(z['area'] - z['tag_area']) > max(3, 0.15 * z['tag_area']) else 'k')
    ax.set_xlim(a.x0, a.x1); ax.set_ylim(a.y0, a.y1); ax.set_aspect('equal'); fig.savefig(a.png, dpi=60)
