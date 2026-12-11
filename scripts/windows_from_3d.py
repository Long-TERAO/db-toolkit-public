"""Exterior windows from the glass of the architect's 3D model (Project A v10, 9 Dec 2026).
The plan DWGs do not show windows above the plan cut (Revit hides them), and their sill/head heights were guesses. The
glass panes of the Revit 3D export (DWFx opened in a WebGL viewer, transparent meshes merged into rectangles per wall
plane - see README v7.2) give every glazed opening with its true position, sill and head.
Input glass.txt: 'AX,plane,a0,a1,y0,y1;...' with AX = X (pane in a plane x = const) or Z (plane y = -const), plane/a0/a1 in
units of --unit-xy mm (default 100), y0/y1 in units of --unit-z mm (default 50), heights measured from --ffl0 (raw units).
For every exterior wall of model.json: panes on the same line (<= --tol mm), clipped to the wall (10 mm end inset) and to
the storey (50 mm), >= 0.3 m wide and tall, become windows. Glass code: --clerestory-zone walls -> its code, a pane from
the floor (< 0.15 m) and <= 2.6 m tall -> GL03 (glazed door), else the code the previous IDF had on that wall (--ref-idf),
else --default. Car-park walls listed in --skip keep their holes from add_openings.
usage: python3 windows_from_3d.py model.json model.idf glass.txt --ffl0 654 [--ref-idf old.idf] [--skip "zone,..."]
       (run on an IDF written by write_idf + add_openings: it removes add_openings' plan-based windows GL01/GL02/GL04 first)"""
import json, re, sys, math, argparse, collections
ap = argparse.ArgumentParser(); ap.add_argument('model'); ap.add_argument('idf'); ap.add_argument('glass')
ap.add_argument('--ffl0', type=float, required=True); ap.add_argument('--unit-xy', type=float, default=100); ap.add_argument('--unit-z', type=float, default=50)
ap.add_argument('--tol', type=float, default=600); ap.add_argument('--ref-idf'); ap.add_argument('--skip', default='')
ap.add_argument('--clerestory-zone', default=''); ap.add_argument('--clerestory-code', default='GL04'); ap.add_argument('--default', default='GL02')
ap.add_argument('--shift', action='append', default=[], help='x0:dx mm - move panes east of plan x0 by dx (a block that moved between the 3D export and the DWGs; Project A Parking Block 7456000:4600)')
ap.add_argument('--keep', default='GL03', help='plan-based codes kept from add_openings (doors from the door blocks)')
a = ap.parse_args()
M = json.load(open(a.model)); OX, OY = M['origin_mm']; sp = {s['id']: s for s in M['spaces']}
P = []
for r in open(a.glass).read().strip().split(';'):
    f = r.split(',')
    if len(f) < 6 or 'NaN' in r: continue
    ax, pl, a0, a1, y0, y1 = f[0], *map(float, f[1:6])
    d = dict(ax=ax, pl=pl * a.unit_xy, a0=a0 * a.unit_xy, a1=a1 * a.unit_xy, z0=(y0 - a.ffl0) * a.unit_z / 1000, z1=(y1 - a.ffl0) * a.unit_z / 1000)
    for sh in a.shift:
        x0, dx = map(float, sh.split(':'))
        if ax == 'X' and d['pl'] > x0: d['pl'] += dx
        if ax == 'Z' and min(d['a0'], d['a1']) > x0: d['a0'] += dx; d['a1'] += dx
    P.append(d)
t = open(a.idf).read()
keep = set(a.keep.split(','))
cons = {g: n for n, g in re.findall(r'Construction,\n\s+([^\n,;]*? - (GL\d+)[^,;\n]*),\n\s+[^\n]* glass;', t)}
# drop plan-based exterior windows (not holes, not internal IWin, not kept codes)
def drop(m):
    name, code = m.group(1), m.group(2)
    return '' if (' Win' in name and 'IWin' not in name and code not in keep) else m.group(0)
t = re.sub(r'FenestrationSurface:Detailed,\n\s*([^,\n]*?) (GL\d+),\n.*?;\n', drop, t, flags=re.S)
ref = collections.defaultdict(collections.Counter)
if a.ref_idf:
    for nm, code in re.findall(r'FenestrationSurface:Detailed,\n\s*S\d+ ([^,\n]*?) Wall Win\d+ (GL\d+),', open(a.ref_idf).read()):
        ref[nm][code] += 1                          # by zone (surface numbers change between versions)
skip = set(filter(None, a.skip.split(',')))
# kept windows (plan doors) per base surface, as (xmin,xmax,ymin,ymax,zmin,zmax) boxes, so 3D panes do not overlap them
kept = collections.defaultdict(list)
for base, nums in re.findall(r'FenestrationSurface:Detailed,\n\s*[^,\n]*,\n\s*Window,\n\s*[^,\n]*,\n\s*([^,\n]*),\n(?:.*?\n){5}((?:\s*-?\d+\.\d+,?;?\n){12})', t):
    v = [float(x) for x in re.findall(r'-?\d+\.\d+', nums)]
    xs, ys, zs = v[0::3], v[1::3], v[2::3]; kept[base].append((min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))
def overlaps(base, W):
    xs, ys, zs = [w[0] for w in W], [w[1] for w in W], [w[2] for w in W]
    for b in kept.get(base, []):
        dz = min(max(zs), b[5]) - max(min(zs), b[4]); dh = max(min(max(xs), b[1]) - max(min(xs), b[0]), min(max(ys), b[3]) - max(min(ys), b[2]))
        if dz > 0.05 and dh > 0.05: return True
    return False
def fen(name, surf, cons_, W):
    return (f"FenestrationSurface:Detailed,\n    {name},\n    Window,\n    {cons_},\n    {surf},\n    ,\n    autocalculate,\n    ,\n    1,\n    4,\n" +
            ',\n'.join(f"    {x:.4f},\n    {y:.4f},\n    {z:.4f}" for x, y, z in W) + ';\n')
out = []; rep = collections.Counter(); area = collections.Counter()
for i, sf in enumerate(M['surfaces']):
    if sf['type'] != 'ExteriorWall': continue
    s = sp[sf['adj'][0]]
    if s['zone'] in skip: continue
    (xa, ya, za), (xb, yb, _) = sf['pts'][0], sf['pts'][1]; zt = sf['pts'][2][2]
    A = (xa * 1000 + OX, ya * 1000 + OY); B = (xb * 1000 + OX, yb * 1000 + OY)
    Lw = math.hypot(B[0] - A[0], B[1] - A[1])
    if Lw < 400: continue
    ux, uy = (B[0] - A[0]) / Lw, (B[1] - A[1]) / Lw
    if abs(uy) < 0.02: ax, line = 'Z', -A[1]          # wall along x: panes in plane y = -pl
    elif abs(ux) < 0.02: ax, line = 'X', A[0]
    else: continue                                      # diagonal walls: none on Project A
    wname = f"S{i+1} {s['zone']} Wall"
    k = 0
    code_wall = ('GL04' if s['zone'] == a.clerestory_zone else (next((c for c, _ in ref[s['zone']].most_common() if c != 'GL03'), a.default)))
    if code_wall == 'GL03': code_wall = a.default
    for p in P:
        if p['ax'] != ax or abs(p['pl'] - line) > a.tol: continue
        # along-wall parameter of the pane ends
        if ax == 'Z': t0, t1 = ((p['a0'] - A[0]) * ux, (p['a1'] - A[0]) * ux)
        else: t0, t1 = ((-p['a0'] - A[1]) * uy, (-p['a1'] - A[1]) * uy)
        t0, t1 = sorted((t0, t1)); s0, s1 = max(t0, 10), min(t1, Lw - 10)
        z0, z1 = max(p['z0'] - za, 0.05), min(p['z1'] - za, zt - za - 0.05)
        if s1 - s0 < 300 or z1 - z0 < 0.3: continue
        code = a.clerestory_code if s['zone'] == a.clerestory_zone else ('GL03' if z0 < 0.15 and z1 - z0 <= 2.6 else code_wall)
        f0, f1 = s0 / Lw, s1 / Lw
        Q = lambda f, z: (xa + (xb - xa) * f, ya + (yb - ya) * f, za + z)
        W = [Q(f0, z0), Q(f1, z0), Q(f1, z1), Q(f0, z1)]
        if overlaps(wname, W): continue
        k += 1
        out.append(fen(f"{wname} Win3D{k} {code}", wname, cons[code], [Q(f0, z0), Q(f1, z0), Q(f1, z1), Q(f0, z1)]))
        grp = s['zone'].split()[0] + (' PB' if ' PB ' in s['zone'] else ''); rep[(grp, code)] += 1; area[(grp, code)] += (s1 - s0) / 1000 * (z1 - z0)
open(a.idf, 'w').write(t + '\n' + '\n'.join(out))
print('3D windows:', dict(rep)); print('area m2:', {k_: round(v, 1) for k_, v in area.items()}, 'total', round(sum(area.values()), 1))
