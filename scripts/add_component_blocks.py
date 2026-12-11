"""Insert solid ADIABATIC component blocks (B1, typical-floor stacks) into a DesignBuilder XML export.
DB's IDF import turns Shading:Building:Detailed into hollow 'Shade plane' objects, so the blocks are written here as real
<ComponentBlock> bodies (closed prisms) in the building's <ComponentBlocks> list, type 3-Adiabatic.
usage: python3 add_component_blocks.py in.xml component_blocks.json model.json out.xml
Block 'type' (default 3-Adiabatic, confirmed by the user in DB 7.3): 1-Standard | 2-Ground | 3-Adiabatic. Blocks whose title already exists are skipped."""
import re, sys, json, math
src, cbj, mj, dst = sys.argv[1:5]
x = open(src, encoding='iso-8859-15', newline='').read()
BH = re.search(r'<Building [^>]*>\s*<ObjectIDs handle="(\d+)"', x).group(1)   # blocks must point at this building (was hard-coded 0)
M = json.load(open(mj)); B = json.load(open(cbj))
# DB recentres the model (x, y) and drops the lowest floor to z = 0: offset from zone body vertices
zp = []
for zm in re.finditer(r'<Zone [^>]*>', x):
    zb = x.find('<Vertices>', zm.start()); ze = x.find('</Vertices>', zb)
    zp += [[float(v) for v in p.split(';')] for p in re.findall(r'<Point3D>([^<]*)</Point3D>', x[zb:ze])]
mx = [p[0] for s in M['spaces'] for p in s['poly']]; my = [p[1] for s in M['spaces'] for p in s['poly']]
off = ((max(mx) + min(mx)) / 2 - (max(p[0] for p in zp) + min(p[0] for p in zp)) / 2,
       (max(my) + min(my)) / 2 - (max(p[1] for p in zp) + min(p[1] for p in zp)) / 2,
       min(s['z0'] for s in M['spaces']) - min(p[2] for p in zp))
h0 = max(int(v) for v in re.findall(r'handle="(\d+)"', x)) + 1000
def area2(P): return sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P))) / 2
# DB 7.3 stores the block type TWICE: the element attribute <ComponentBlock type="Normal|Ground|Adiabatic"> (this is what DB
# reads - confirmed on Project B CL.xml, 27 Nov 2026) and the ComponentBlockType attribute on the body and every surface.
ELEM = {'1-Standard': 'Normal', '2-Ground': 'Ground', '3-Adiabatic': 'Adiabatic', '5-Solar Collector': 'Solar collector'}
# PV plates (Project A, 9 Dec 2026 - read back from the user's hand-made export, DB 7.3.1): element type "Solar collector",
# ComponentBlockType 5-Solar Collector, SolarCollectorType 2-Photovoltaic, active face 1, PV material 4246, SBEM PV area =
# plan area, 25 mm plate sitting directly on the roof (z0 = roof top); surfaces carry no attributes.
SOLAR = lambda A: [('SolarCollectorType', '2-Photovoltaic'), ('SolarComponentActiveFace', '1'), ('ComponentMaterial', '4246'),
                   ('SBEMPVSArea', f'{A:g}'), ('SBEMPVSOrientation', '5-South'), ('SBEMPVSInclination', '0')]
def body_attrs(b, P, hgt, T):
    # same attribute set / order DB writes on a component block body (DB 7.3 export of user-edited blocks); type last
    xs = [p[0] for p in P]; ys = [p[1] for p in P]; d = min(max(xs) - min(xs), max(ys) - min(ys), hgt)
    if T == '5-Solar Collector': d = 0.5          # DB writes 0.625/0.5/0.375/0.25 on its own PV plates
    idf = re.sub(r'[^A-Z0-9]', '', b['name'].upper())[:18] + str(abs(hash(b['name'])) % 100)
    return [('CFDCavityRefinementThresholdDimension', '0.3'), ('Title', b['name'].replace('&', '&amp;')),
            ('CFDRefinementRegionLevel3Distance', f'{0.75 * d:.3f}'), ('CFDRefinementRegionLevel4', '0.0'), ('CFDCavityRefinement', '1'),
            ('CFDRefinementRegionLevel1', '1'), ('CFDRefinementRegionLevel2Distance', f'{d:.3f}'), ('CFDRefinementRegionLevel3', '0.0'),
            ('CFDRefinementRegionLevel4Distance', f'{0.5 * d:.3f}'), ('CFDRefinementRegionLevel2', '1'), ('IDFName', idf),
            ('CFDRefinementRegionLevel1Distance', f'{1.25 * d:.3f}')] + \
           (SOLAR(round(abs(area2(P)), 2)) if T == '5-Solar Collector' else []) + list(b.get('attrs', {}).items()) + [('ComponentBlockType', T)]
def block(b, hnd):
    T = b.get('type', '3-Adiabatic')
    P = [(px - off[0], py - off[1]) for px, py in b['poly']]
    if area2(P) < 0: P = P[::-1]                                   # ccw in plan
    z0, z1 = b['z0'] - off[2], b['z1'] - off[2]; n = len(P); A = area2(P); hgt = z1 - z0
    V = [(px, py, z1) for px, py in P] + [(px, py, z0) for px, py in P]
    surfs = [('Flat roof', list(range(n)), A, math.pi, math.pi / 2), ('Floor', list(range(2 * n - 1, n - 1, -1)), A, 0.0, -math.pi / 2)]
    for i in range(n):
        j = (i + 1) % n; (ax, ay), (bx, by) = P[i], P[j]; L = math.hypot(bx - ax, by - ay)
        nx, ny = (by - ay) / L, -(bx - ax) / L                      # outward normal (right of a ccw edge)
        surfs.append(('Wall', [n + i, n + j, j, i], L * hgt, math.atan2(nx, ny) % (2 * math.pi), 0.0))
    t = '\t' * 5
    o = [f'{t}<ComponentBlock type="{ELEM[T]}">\r\n', f'{t}\t<Body volume="{A * hgt:20.10f}" extrusionHeight="{hgt:10.4f}">\r\n',
         f'{t}\t\t<ObjectIDs handle="{hnd}" buildingHandle="{BH}" buildingBlockHandle="-1" zoneHandle="-1" surfaceIndex="-1" openingIndex="-1"></ObjectIDs>\r\n',
         f'{t}\t\t<Vertices>\r\n'] + [f'{t}\t\t\t<Point3D>{a:25.16f};{c:25.16f};{d:25.16f}</Point3D>\r\n' for a, c, d in V] + [f'{t}\t\t</Vertices>\r\n', f'{t}\t\t<Surfaces>\r\n']
    for k, (st, idx, ar, al, ph) in enumerate(surfs):
        o += [f'{t}\t\t<Surface type= "{st}" area="{ar:22.12f}" alpha="{al:.20f}" phi="{ph:.20f}" defaultOpenings="True" adjacentPartitionHandle="-1" thickness="  0.100000">\r\n',
              f'{t}\t\t\t<ObjectIDs handle="{hnd + 1 + k}" buildingHandle="{BH}" buildingBlockHandle="-1" zoneHandle="-1" surfaceIndex="-1" openingIndex="-1"></ObjectIDs>\r\n',
              f'{t}\t\t\t<VertexIndices>{"; ".join(map(str, idx))}; </VertexIndices>\r\n', f'{t}\t\t\t<HoleIndices></HoleIndices>\r\n',
              f'{t}\t\t\t<Openings></Openings>\r\n', f'{t}\t\t\t<Adjacencies></Adjacencies>\r\n'] + \
             ([f'{t}\t\t\t<Attributes></Attributes>\r\n'] if T == '5-Solar Collector' else
              [f'{t}\t\t\t<Attributes>\r\n', f'{t}\t\t\t\t<Attribute key="Title">Surface {k + 1}</Attribute>\r\n',
               f'{t}\t\t\t\t<Attribute key="ComponentBlockType">{T}</Attribute>\r\n', f'{t}\t\t\t</Attributes>\r\n']) + [f'{t}\t\t</Surface>\r\n']
    o += [f'{t}\t\t</Surfaces>\r\n', f'{t}\t\t<VoidPerimeterList></VoidPerimeterList>\r\n', f'{t}\t\t<Attributes>\r\n',
          ] + [f'{t}\t\t\t<Attribute key="{k_}">{v_}</Attribute>\r\n' for k_, v_ in body_attrs(b, P, hgt, T)] + [f'{t}\t\t</Attributes>\r\n',
          f'{t}\t</Body>\r\n', f'{t}</ComponentBlock>\r\n']
    return ''.join(o), len(surfs) + 2
# remove shade planes that the IDF import made from earlier block prisms (titles kept by DB? match by z-range and size)
body = ''; h = h0
import html as _h
have = set(_h.unescape(t) for t in re.findall(r'<Attribute key="Title">([^<]*)</Attribute>', x))
added = []
def rects(poly):
    # DesignBuilder models PV (Solar collector blocks) only as RECTANGLES (user rule, Project A 9 Dec 2026): any other footprint
    # is cut into axis-aligned rectangles (vertical slices at every vertex x, merged where neighbours have the same y span)
    from shapely.geometry import Polygon, box
    P = Polygon(poly)
    if abs(P.area - P.minimum_rotated_rectangle.area) < 1e-6 * max(P.area, 1): return [poly]
    xs = sorted({round(x, 6) for x, y in poly}); out = []
    for x0, x1 in zip(xs, xs[1:]):
        g = P.intersection(box(x0, -1e9, x1, 1e9))
        for q in (getattr(g, 'geoms', [g])):
            if q.geom_type != 'Polygon' or q.area < 1e-6: continue
            bx = q.bounds
            if out and abs(out[-1][1] - bx[1]) < 1e-6 and abs(out[-1][3] - bx[3]) < 1e-6 and abs(out[-1][2] - bx[0]) < 1e-6: out[-1][2] = bx[2]
            else: out.append(list(bx))
    return [[[a, c], [b_, c], [b_, d], [a, d]] for a, c, b_, d in out]
B2 = []
for b in B:
    if b.get('type') == '5-Solar Collector':
        R = rects(b['poly'])
        if len(R) > 1: print(f"  {b['name']}: not a rectangle -> {len(R)} rectangles")
        B2 += [dict(b, poly=r, name=b['name'] if len(R) == 1 else f"{b['name']}{chr(97 + k)}") for k, r in enumerate(R)]
    else: B2.append(b)
B = B2
for b in B:
    if b['name'] in have: continue
    s, used = block(b, h); body += s; h += used + 10; added.append(b['name'])
k = x.find('</BuildingBlocks>'); i = x.find('<ComponentBlocks>', k)
if x.startswith('<ComponentBlocks></ComponentBlocks>', i):
    x = x[:i] + '<ComponentBlocks>\r\n' + body + '\t\t\t\t</ComponentBlocks>' + x[i + len('<ComponentBlocks></ComponentBlocks>'):]
else:
    j = x.find('</ComponentBlocks>', i); x = x[:j] + body + x[j:]
B = [b for b in B if b['name'] in added]
open(dst, 'w', encoding='iso-8859-15', newline='').write(x)
print('offset', [round(v, 3) for v in off], 'component blocks', len(B), [b['name'] for b in B])
