"""Append the component blocks (component_blocks_all.json, local metres) to an IDF as closed shading prisms for a visual
check (DB imports these as shade planes; the final XML replaces them with solid typed component blocks).
usage: python3 idf_blocks.py in.idf out.idf"""
import json, sys
from shapely.geometry import Polygon
sys.path.insert(0, '/home/claude/tk/scripts'); from build_zones import convex_parts
src, dst = sys.argv[1:3]; t = open(src).read(); out = []
def surf(nm, pts): out.append('Shading:Building:Detailed,\n    ' + nm + ',\n    ,\n    ' + str(len(pts)) + ',\n' + ',\n'.join(f"    {x:.4f},\n    {y:.4f},\n    {z:.4f}" for x, y, z in pts) + ';\n')
for b in json.load(open('component_blocks_all.json')):
    P = b['poly']; p = Polygon(P)
    if not p.exterior.is_ccw: P = P[::-1]
    name = b['name'].replace(',', ' ').replace(';', ' ')[:60]; z0, z1 = b['z0'], b['z1']
    for k, g in enumerate(convex_parts(Polygon(P).simplify(0))):
        Q = list(g.exterior.coords)[:-1]
        if not g.exterior.is_ccw: Q = Q[::-1]
        surf(f'{name} Top{k+1}', [(x, y, z1) for x, y in Q]); surf(f'{name} Bottom{k+1}', [(x, y, z0) for x, y in Q[::-1]])
    for i in range(len(P)):
        a, c = P[i], P[(i + 1) % len(P)]
        surf(f'{name} Side{i+1}', [(a[0], a[1], z0), (c[0], c[1], z0), (c[0], c[1], z1), (a[0], a[1], z1)])
open(dst, 'w').write(t + '\n' + ''.join(out)); print('block shading surfaces', len(out))
