"""Remove the shade planes DB made from the IDF block prisms (they are replaced by solid component blocks).
A plane is removed when all its vertices lie inside a block's footprint (+0.15 m) and z-range (+0.02 m), in DB coordinates.
usage: python3 rm_block_planes.py in.xml component_blocks_all.json model.json out.xml"""
import re, sys, json
from shapely.geometry import Polygon, Point
src, cbj, mj, dst = sys.argv[1:5]
x = open(src, encoding='iso-8859-15', newline='').read(); M = json.load(open(mj)); B = json.load(open(cbj))
zp = []
for zm in re.finditer(r'<Zone [^>]*>', x):
    zb = x.find('<Vertices>', zm.start()); ze = x.find('</Vertices>', zb)
    zp += [[float(v) for v in p.split(';')] for p in re.findall(r'<Point3D>([^<]*)</Point3D>', x[zb:ze])]
mx = [p[0] for s in M['spaces'] for p in s['poly']]; my = [p[1] for s in M['spaces'] for p in s['poly']]
off = ((max(mx) + min(mx)) / 2 - (max(p[0] for p in zp) + min(p[0] for p in zp)) / 2,
       (max(my) + min(my)) / 2 - (max(p[1] for p in zp) + min(p[1] for p in zp)) / 2, min(s['z0'] for s in M['spaces']) - min(p[2] for p in zp))
blk = [(Polygon([(px - off[0], py - off[1]) for px, py in b['poly']]).buffer(0.15, join_style=2), b['z0'] - off[2], b['z1'] - off[2]) for b in B]
out = []; pos = 0; n = 0
for m in re.finditer(r'[ \t]*<Plane type="2">.*?</Plane>\r?\n', x, re.S):
    P = [[float(v) for v in p.split(';')] for p in re.findall(r'<Point3D>([^<]*)</Point3D>', m.group(0))]
    if P and all(any(g.contains(Point(p[0], p[1])) and z0 - 0.02 <= p[2] <= z1 + 0.02 for g, z0, z1 in blk) for p in P):   # every vertex on some block (DB merges coplanar faces of neighbouring blocks)
        out.append(x[pos:m.start()]); pos = m.end(); n += 1
out.append(x[pos:]); x = ''.join(out)
open(dst, 'w', encoding='iso-8859-15', newline='').write(x)
print('block shade planes removed', n, 'remaining shade planes', len(re.findall(r'<Plane type="2">', x)))
