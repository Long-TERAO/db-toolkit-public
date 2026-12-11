#!/usr/bin/env python3
"""Render extracted geometry for visual checking (Claude reads the PNG).

Usage: python3 render.py geom.pkl out.png x0 x1 y0 y1 [--layers A-WALL,I-WALL,...] [--grid 1000]
                         [--info info.json] [--zones zones.json|model.json --level "Level 1" --dx 0]
Colours by layer family; grid ticks in drawing units so coordinates can be read off the image.
"""
import argparse, pickle, json, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt, numpy as np
COL = {'WALL': 'k', 'I-WALL': 'b', 'STRS': 'saddlebrown', 'COLS': 'gray', 'GLAZ': 'c', 'DOOR': 'm', 'FLOR': 'g',
       'GENM': 'orange', 'ROOF': 'r', 'DETL': 'pink', 'AREA': 'gold'}
ap = argparse.ArgumentParser()
ap.add_argument('geom'); ap.add_argument('out'); ap.add_argument('x0', type=float); ap.add_argument('x1', type=float)
ap.add_argument('y0', type=float); ap.add_argument('y1', type=float)
ap.add_argument('--layers', default=''); ap.add_argument('--grid', type=float, default=1000)
ap.add_argument('--info'); ap.add_argument('--zones'); ap.add_argument('--level'); ap.add_argument('--dx', type=float, default=0)
ap.add_argument('--width', type=float, default=36)
a = ap.parse_args()
geom = pickle.load(open(a.geom, 'rb')); lay = set(filter(None, a.layers.split(',')))
fig = plt.figure(figsize=(a.width, a.width * (a.y1 - a.y0) / (a.x1 - a.x0)))
ax = fig.add_axes([0.03, 0.03, 0.96, 0.96])
for l, b, p in geom:
    if lay and l not in lay: continue
    xs = [q[0] for q in p]; ys = [q[1] for q in p]
    if max(xs) < a.x0 or min(xs) > a.x1 or max(ys) < a.y0 or min(ys) > a.y1: continue
    c = next((v for k, v in COL.items() if k in l), 'k')
    ax.plot(xs, ys, color=c, lw=0.6)
if a.info:
    info = json.load(open(a.info))
    for t in info['tags']:
        if a.x0 < t['x'] < a.x1 and a.y0 < t['y'] < a.y1:
            ax.text(t['x'], t['y'], t['text'].split(' | ')[0][:25] + (f"\n{t['area']} m²" if t['area'] else ''), fontsize=7, color='darkred')
            ax.plot(*t['anchor'], 'r.', ms=6)
if a.zones:
    m = json.load(open(a.zones))
    if 'spaces' in m:   # model.json from build_zones.py: back to drawing mm per level
        OX, OY = m['origin_mm']; lv = {}
        for sp in m['spaces']:
            lv.setdefault(sp['level'], []).append(dict(name=sp['name'], polygon=[(x * 1000 + OX, y * 1000 + OY) for x, y in sp['poly']]))
        m = dict(levels=[dict(name=k, zones=v) for k, v in lv.items()])
    for L in m['levels']:
        if a.level and L['name'] != a.level: continue
        for z in L['zones']:
            P = [(x + a.dx, y) for x, y in z['polygon']] + [(z['polygon'][0][0] + a.dx, z['polygon'][0][1])]
            ax.plot([p[0] for p in P], [p[1] for p in P], 'r-', lw=1.2)
            from shapely.geometry import Polygon as _P
            _r = _P(P[:-1]).buffer(0).representative_point(); cx, cy = _r.x, _r.y   # label inside non-convex zones
            ax.text(cx, cy, z['name'], fontsize=7, color='r', ha='center')
ax.set_xlim(a.x0, a.x1); ax.set_ylim(a.y0, a.y1); ax.set_aspect('equal')
ax.set_xticks(np.arange(np.ceil(a.x0 / a.grid) * a.grid, a.x1, a.grid)); ax.set_yticks(np.arange(np.ceil(a.y0 / a.grid) * a.grid, a.y1, a.grid))
ax.tick_params(labelsize=7); plt.setp(ax.get_xticklabels(), rotation=90); ax.grid(lw=0.2, alpha=0.5)
fig.savefig(a.out, dpi=55); print('saved', a.out)
