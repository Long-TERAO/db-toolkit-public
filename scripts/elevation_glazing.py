#!/usr/bin/env python3
"""Measure glazing (and opaque panels) on each facade from elevation drawings.

Usage: python3 elevation_glazing.py config.json glass.json [--png facades.png]

config.json:
{
 "envelope_mm": {"x": [18868, 73568], "y": [247735, 266985]},   # OUTER facade lines in plan (Level-1 frame)
 "z_range_mm": [0, 10000],                                        # heights to keep (FFL L1 .. top of modelled levels)
 "plan_grids": {"O1": 23306, "O6": 68306, "OA": 269664, "OD": 249464},  # plan coordinate of grid labels (x for numbered, y for lettered)
 "elevations": [
   {"facade": "N", "info": "e12_info.json", "x_range": [-96000, -5000], "grids": {"O1": -24542, "O6": -69542}},
   {"facade": "E", "info": "e12_info.json", "x_range": [17000, 75000], "grids": {"OA": 64865, "OD": 44636}}
 ],
 "rules": {   # optional overrides (regex on block name)
   "vision": "Vision Panel|Glazing_Clear|CurtainPanel", "exclude": "Canopy",
   "spandrel": "Spandrel", "opaque": "System Panel", "type": "(GL\\\\d+)"
 }
}
- elevation 'grids': x position of two grid labels in the elevation drawing (get them from *_info.json 'grids');
  the map elevation-x -> plan coordinate is linear through these two points (handles mirrored views).
- N/S facades map to plan x, E/W facades map to plan y.
Output glass.json: {"facades": {"N": {"GL23": [[u0,z0,u1,z1],...]}, ...}, "summary": {...}} in plan mm / height mm,
already clipped to the envelope and z range and merged (no overlaps).
"""
import json, re, argparse, collections
from shapely.geometry import box
from shapely.ops import unary_union

DEF = dict(vision=r'Vision Panel|Glazing_Clear|CurtainPanel', exclude=r'Canopy', spandrel=r'Spandrel', opaque=r'System Panel', type=r'(GL\d+)')

def rects(geom):
    out = []
    for p in getattr(geom, 'geoms', [geom]):
        if p.geom_type != 'Polygon' or p.area < 1e4: continue
        xs = sorted(set(round(c[0]) for c in p.exterior.coords)); zs = sorted(set(round(c[1]) for c in p.exterior.coords))
        merged = []
        for z0, z1 in zip(zs, zs[1:]):
            row = []
            for x0, x1 in zip(xs, xs[1:]):
                if p.contains(box(x0, z0, x1, z1).centroid):
                    if row and row[-1][1] == x0: row[-1][1] = x1
                    else: row.append([x0, x1])
            for x0, x1 in row:
                hit = [m for m in merged if m[0] == x0 and m[1] == x1 and m[3] == z0]
                if hit: hit[0][3] = z1
                else: merged.append([x0, x1, z0, z1])
        out += merged
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('config'); ap.add_argument('out'); ap.add_argument('--png')
    a = ap.parse_args(); C = json.load(open(a.config)); R = dict(DEF, **C.get('rules', {}))
    zlo, zhi = C['z_range_mm']; res = {}; summ = {}; draw = {}
    for E in C['elevations']:
        fac = E['facade']; info = json.load(open(E['info']))
        (g1, e1), (g2, e2) = list(E['grids'].items())[:2]
        p1, p2 = C['plan_grids'][g1], C['plan_grids'][g2]
        k = (p2 - p1) / (e2 - e1); mp = lambda xe: p1 + (xe - e1) * k
        lo, hi = C['envelope_mm']['x'] if fac in 'NS' else C['envelope_mm']['y']
        cats = collections.defaultdict(list)
        for pnl in info['panels']:
            b = pnl['block']; L = pnl['layer']
            if not (E['x_range'][0] < pnl['xmin'] < E['x_range'][1]): continue
            if pnl['ymax'] - pnl['ymin'] < 100 or pnl['xmax'] - pnl['xmin'] < 100: continue   # edge-on panels
            if pnl['ymin'] >= zhi or pnl['ymax'] <= zlo: continue
            if re.search(R['exclude'], b): continue
            u0, u1 = sorted((mp(pnl['xmin']), mp(pnl['xmax'])))
            if u1 <= lo or u0 >= hi: continue
            r = box(max(u0, lo), max(pnl['ymin'], zlo), min(u1, hi), min(pnl['ymax'], zhi))
            if re.search(R['vision'], b) and ('DOOR' not in L.upper() or 'CurtainPanel' in b):
                m = re.search(R['type'], b); cats['vision:' + (m.group(1) if m else 'GL?')].append(r)
            elif re.search(R['spandrel'], b): cats['spandrel'].append(r)
            elif re.search(R['opaque'], b): cats['opaque panel'].append(r)
            elif 'DOOR' in L.upper(): cats['door (solid)'].append(r)
        # vision types: later types don't overlap earlier ones
        out = {}; taken = None
        for c in sorted([c for c in cats if c.startswith('vision:')], key=lambda c: -unary_union(cats[c]).area):
            g = unary_union(cats[c]); g = g.difference(taken) if taken else g
            taken = unary_union([taken, g]) if taken else g
            out[c.split(':')[1]] = rects(g)
        res[fac] = out
        wall = (hi - lo) * (zhi - zlo)
        summ[fac] = dict(wall_m2=round(wall / 1e6, 1), **{c: round(unary_union(v).area / 1e6, 1) for c, v in cats.items()})
        summ[fac]['vision_total_m2'] = round(sum((r[1]-r[0])*(r[3]-r[2]) for v in out.values() for r in v) / 1e6, 1)
        summ[fac]['WWR'] = round(summ[fac]['vision_total_m2'] / summ[fac]['wall_m2'], 3)
        draw[fac] = (lo, hi, cats)
        print(fac, summ[fac])
    json.dump(dict(facades=res, summary=summ, envelope_mm=C['envelope_mm'], z_range_mm=C['z_range_mm']), open(a.out, 'w'), indent=1)
    if a.png:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
        from matplotlib.patches import Patch
        col = {'spandrel': '#9c7fd1', 'opaque panel': '#b5b5b5', 'door (solid)': '#d9a066'}
        vcols = ['#5aa0e6', '#2f6fb5', '#7fd17f', '#e6a85a', '#c75a5a']
        fig, axs = plt.subplots(len(draw), 1, figsize=(22, 4.5 * len(draw)), squeeze=False); legend = {}
        for ax, (fac, (lo, hi, cats)) in zip(axs[:, 0], draw.items()):
            vi = 0
            for c, rs in sorted(cats.items()):
                fc = col.get(c) or vcols[sorted(x for x in cats if x.startswith('vision')).index(c) % 5]
                legend[c] = fc
                for r in rs:
                    x0, z0, x1, z1 = r.bounds; ax.add_patch(plt.Rectangle((x0, z0), x1 - x0, z1 - z0, fc=fc, ec='k', lw=0.2, alpha=0.85))
            ax.plot([lo, hi, hi, lo, lo], [zlo, zlo, zhi, zhi, zlo], 'k-'); ax.set_xlim(lo - 300, hi + 300); ax.set_ylim(zlo - 200, zhi + 200)
            ax.set_aspect('equal'); ax.set_title(f"{fac}: WWR {summ[fac]['WWR']*100:.0f}% (plan coordinate along facade; N and E are mirrored views)", loc='left')
        fig.legend(handles=[Patch(color=v, label=k) for k, v in legend.items()], loc='lower center', ncol=6)
        fig.tight_layout(rect=(0, 0.04, 1, 1)); fig.savefig(a.png, dpi=70)

if __name__ == '__main__':
    main()
