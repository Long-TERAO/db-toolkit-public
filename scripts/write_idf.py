#!/usr/bin/env python3
"""Write an EnergyPlus 9.4 IDF (for DesignBuilder 7.3 'Import IDF model') with zones, windows, shading and loads.

Usage: python3 write_idf.py model.json input.xlsx out.idf [--glass glass.json] [--shading shading.json]
                            [--max-offset 1000] [--inset 25] [--validate /path/to/energyplus]
                            [--adiabatic walls,slab,roof,exposed | all]
- model.json  from build_zones.py
- input.xlsx  DB_model_input.xlsx (project, zone types, glass types, constructions, shading)
- glass.json  from elevation_glazing.py (windows are placed on exterior walls whose plane is within --max-offset mm
              of the outer facade line; recess return walls are left opaque)
- shading.json optional extra list [{name,type:Horizontal|Vertical|Box,x1,y1,x2,y2,z0,z1}] (plan mm, m) - same as Excel
Zone names in the IDF are "<level code> <zone name>"; zone groups (ZoneList) are "<project code> - <zone type>".
--adiabatic sets the listed outdoor/ground surfaces to Adiabatic (tenancy inside a mall, floor over/under conditioned
  space, party walls). Check after DB import that the surfaces show as Adiabatic.
--validate runs EnergyPlus on a copy with one design day + ideal loads (zones need a heat sink, otherwise adiabatic
  models fail warm-up convergence) and prints errors.
"""
import json, argparse, os, re, subprocess, tempfile, shutil
from shapely.geometry import box
import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from read_input import load_input

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('model'); ap.add_argument('xlsx'); ap.add_argument('out')
    ap.add_argument('--glass'); ap.add_argument('--shading'); ap.add_argument('--max-offset', type=float, default=1000)
    ap.add_argument('--inset', type=float, default=25); ap.add_argument('--validate')
    ap.add_argument('--adiabatic', default='', help='walls,slab,roof,exposed or all')
    a = ap.parse_args()
    adi = {x.strip().lower() for x in a.adiabatic.split(',') if x.strip()}
    if 'all' in adi: adi = {'walls', 'slab', 'roof', 'exposed'}
    M = json.load(open(a.model)); I = load_input(a.xlsx); P = I['project']
    code = str(P.get('Project code (template prefix)') or M.get('project') or 'PRJ')
    OX, OY = M['origin_mm']; sp = {s['id']: s for s in M['spaces']}
    o = []
    clean = lambda v: str(v).replace(',', ' -').replace(';', ' -').replace('!', '')
    def obj(t, *f): o.append(t + ',\n' + '\n'.join(f"    {clean(v)}{';' if i == len(f) - 1 else ','}" for i, v in enumerate(f)) + '\n')
    obj('Version', '9.4')
    obj('Building', P.get('Project name') or code, '0', 'City', '0.04', '0.4', 'FullExterior', '25', '6')
    obj('GlobalGeometryRules', 'UpperLeftCorner', 'Counterclockwise', 'World')
    obj('Site:Location', P.get('Location name') or 'Site', P.get('Latitude (°)') or 0, P.get('Longitude (°)') or 0, P.get('Time zone (h from UTC)') or 0, P.get('Site elevation (m)') or 0)
    obj('Timestep', '4'); obj('ShadowCalculation', 'PolygonClipping', 'Periodic', '20', '50000')
    obj('ScheduleTypeLimits', 'Fraction', '0', '1', 'Continuous'); obj('ScheduleTypeLimits', 'Any Number')
    # constructions
    U = I['constructions'].get('Curtain-wall spandrel / opaque panel', {}).get('u') or 0.43
    t_ins = max(0.01, (1 / float(U) - 0.356) * 0.035)
    for m in [('Concrete 200', 'Rough', '0.2', '1.13', '2000', '1000'), ('Plasterboard 13', 'Smooth', '0.013', '0.25', '900', '1000'),
              ('Insulation 50', 'Rough', '0.05', '0.04', '30', '1400'), ('Spandrel outer glass 6mm', 'VerySmooth', '0.006', '1.0', '2500', '840'),
              ('Spandrel mineral wool', 'Rough', f'{t_ins:.3f}', '0.035', '100', '1030'), ('Spandrel aluminium back pan 2mm', 'Smooth', '0.002', '160', '2800', '880')]:
        obj('Material', *m)
    obj('Material:AirGap', 'Spandrel air cavity', '0.18')
    EXT = f'{code} - Curtain wall spandrel (opaque)'
    obj('Construction', EXT, 'Spandrel outer glass 6mm', 'Spandrel air cavity', 'Spandrel mineral wool', 'Spandrel aluminium back pan 2mm')
    # opaque constructions from the Constructions sheet U-values (concrete + insulation sized to the target U)
    C = I['constructions']
    def mk(cname, row, base, rsurf, default):
        u = (C.get(row) or {}).get('u')
        if not u: obj('Construction', cname, *default); return f'{cname} (placeholder)'
        r_base = sum(t / k for t, k in base)
        t = max(0.005, (1 / float(u) - rsurf - r_base) * 0.035)
        obj('Material', f'{cname} insulation', 'Rough', f'{t:.3f}', '0.035', '30', '1400')
        obj('Construction', cname, 'Concrete 200', f'{cname} insulation'); return f'{cname} U={u}'
    notes = [mk('Ext Solid Wall', 'External solid wall', [(0.2, 1.13)], 0.17, ['Concrete 200']),
             mk('Roof', 'Roof', [(0.2, 1.13)], 0.14, ['Concrete 200', 'Insulation 50']),
             mk('Ground Slab', 'Ground floor slab', [(0.2, 1.13)], 0.17, ['Concrete 200']),
             mk('Int Floor', 'Internal floor', [(0.2, 1.13)], 0.34, ['Concrete 200'])]
    obj('Construction', 'Int Partition', 'Plasterboard 13')
    facade = str(P.get('Facade type') or 'Curtain wall').lower()
    if facade.startswith('solid') or facade.startswith('mixed'): EXT = 'Ext Solid Wall'
    print('constructions:', notes, '| exterior walls use', EXT)
    GLZ = {}
    for g, d in I['glass'].items():
        nm = f"{code} - {g} {d['description']}".replace(',', ' -').replace(';', ' -').strip()[:90]; GLZ[g] = nm
        obj('WindowMaterial:SimpleGlazingSystem', nm + ' glass', d['u'], d['shgc'], d['vt']); obj('Construction', nm, nm + ' glass')
    zn = lambda sid: sp[sid]['zone']
    from shapely.geometry import Polygon as _P
    # explicit volume (area x height): E+ cannot always compute it when neighbours split edges differently (Project F, Dec 2026)
    for s in M['spaces']: obj('Zone', s['zone'], '0', '0', '0', '0', '1', '1', s['h'], f"{_P(s['poly']).area * s['h']:.3f}", 'autocalculate')
    CT = {'ExteriorWall': ('Wall', EXT, 'Outdoors', '', 'SunExposed', 'WindExposed'), 'SlabOnGrade': ('Floor', 'Ground Slab', 'Ground', '', 'NoSun', 'NoWind'),
          'Roof': ('Roof', 'Roof', 'Outdoors', '', 'SunExposed', 'WindExposed'), 'ExposedFloor': ('Floor', 'Int Floor', 'Outdoors', '', 'NoSun', 'WindExposed')}
    for key, t in (('walls', 'ExteriorWall'), ('slab', 'SlabOnGrade'), ('roof', 'Roof'), ('exposed', 'ExposedFloor')):
        if key in adi: CT[t] = (CT[t][0], CT[t][1], 'Adiabatic', '', 'NoSun', 'NoWind')
    if adi: print('adiabatic:', sorted(adi), '(no windows are placed on adiabatic walls)')
    def emit(nm, typ, con, zone, obc, obo, sun, wind, Pts):
        f = [nm, typ, con, zone, obc, obo, sun, wind, 'autocalculate', str(len(Pts))]
        for x, y, z in Pts: f += [f"{x:.4f}", f"{y:.4f}", f"{z:.4f}"]
        obj('BuildingSurface:Detailed', *f)
    G = json.load(open(a.glass)) if a.glass else None
    env = G['envelope_mm'] if G else None
    nwin = 0; warea = 0
    for i, sf in enumerate(M['surfaces']):
        t = sf['type']; pts = sf['pts']
        if t in CT:
            typ, con, obc, obo, sun, wind = CT[t]; name = f"S{i+1} {zn(sf['adj'][0])} {typ}"
            emit(name, typ, con, zn(sf['adj'][0]), obc, obo, sun, wind, pts)
            if t == 'ExteriorWall' and G and 'walls' not in adi:
                (xa, ya, za), (xb, yb, _) = pts[0], pts[1]; zt = pts[2][2]
                nx, ny = yb - ya, -(xb - xa)
                fac = ('N' if ny > 0 else 'S') if abs(ny) > abs(nx) else ('E' if nx > 0 else 'W')
                if fac in 'NS': ua, ub = xa * 1000 + OX, xb * 1000 + OX; plane = ya * 1000 + OY; outer = env['y'][1] if fac == 'N' else env['y'][0]
                else: ua, ub = ya * 1000 + OY, yb * 1000 + OY; plane = xa * 1000 + OX; outer = env['x'][1] if fac == 'E' else env['x'][0]
                if abs(plane - outer) > a.max_offset or fac not in G['facades']: continue
                Lw = abs(ub - ua); sg = 1 if ub > ua else -1; dx, dy = (xb - xa) / (Lw / 1000), (yb - ya) / (Lw / 1000)
                wall = box(min(ua, ub) + a.inset, za * 1000 + a.inset, max(ua, ub) - a.inset, zt * 1000 - a.inset); k = 0
                for gt, rs in G['facades'][fac].items():
                    if gt not in GLZ: print('WARNING glass type', gt, 'not in Excel Glass types - skipped'); continue
                    for r in rs:
                        c = box(r[0] + 5, r[2] + 5, r[1] - 5, r[3] - 5).intersection(wall)
                        if c.is_empty or c.area < 1e4: continue
                        u0, z0, u1, z1 = c.bounds
                        if u1 - u0 < 100 or z1 - z0 < 100: continue
                        s0, s1 = sorted(((u0 - ua) * sg / 1000, (u1 - ua) * sg / 1000))
                        W = [(xa + dx * s0, ya + dy * s0, z0 / 1000), (xa + dx * s1, ya + dy * s1, z0 / 1000), (xa + dx * s1, ya + dy * s1, z1 / 1000), (xa + dx * s0, ya + dy * s0, z1 / 1000)]
                        k += 1; nwin += 1; warea += (s1 - s0) * (z1 - z0) / 1000
                        f = [f"{name} Win{k} {gt}", 'Window', GLZ[gt], name, '', 'autocalculate', '', '1', '4']
                        for x, y, z in W: f += [f"{x:.4f}", f"{y:.4f}", f"{z:.4f}"]
                        obj('FenestrationSurface:Detailed', *f)
        else:
            A_, B_ = sf['adj']
            ta, tb, con = ('Wall', 'Wall', 'Int Partition') if t == 'InteriorWall' else ('Floor', 'Ceiling', 'Int Floor')
            na, nb = f"S{i+1}a {zn(A_)}", f"S{i+1}b {zn(B_)}"
            emit(na, ta, con, zn(A_), 'Surface', nb, 'NoSun', 'NoWind', pts); emit(nb, tb, con, zn(B_), 'Surface', na, 'NoSun', 'NoWind', pts[::-1])
    # shading
    sh = list(I['shading']) + (json.load(open(a.shading)) if a.shading else [])
    L_ = lambda x, y, z: ((x - OX) / 1000, (y - OY) / 1000, z)
    def shade(nm, Pts):
        f = [nm, '', str(len(Pts))]
        for x, y, z in Pts: f += [f"{x:.4f}", f"{y:.4f}", f"{z:.4f}"]
        obj('Shading:Building:Detailed', *f)
    def vplane(nm, xa, ya, xb, yb, z0, z1): shade(nm, [L_(xa, ya, z1), L_(xa, ya, z0), L_(xb, yb, z0), L_(xb, yb, z1)])
    for e in sh:
        nm = f"{code} {e['name']}"
        if e['type'].lower().startswith('h'):
            x0, x1 = sorted((e['x1'], e['x2'])); y0, y1 = sorted((e['y1'], e['y2']))
            shade(nm, [L_(x0, y0, e['z0']), L_(x1, y0, e['z0']), L_(x1, y1, e['z0']), L_(x0, y1, e['z0'])])
        elif e['type'].lower().startswith('v'):
            vplane(nm, e['x1'], e['y1'], e['x2'], e['y2'], e['z0'], e['z1'])
        else:
            x0, x1 = sorted((e['x1'], e['x2'])); y0, y1 = sorted((e['y1'], e['y2']))
            for j, (p, q) in enumerate([((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]):
                vplane(f"{nm} face {j+1}", p[0], p[1], q[0], q[1], e['z0'], e['z1'])
    # zone groups + loads
    types = {}
    for s in M['spaces']: types.setdefault(s['type'], []).append(s['zone'])
    for t, zs in types.items():
        d = I['zone_types'].get(t)
        if not d: print('WARNING zone type', t, 'missing in Excel Zone types'); continue
        nm = f"{code} - {t}"; obj('ZoneList', nm, *zs)
        days = str(d['days']).lower()
        if days == 'none' or (d['occupancy'] == 0 and d['lpd'] == 0): continue
        if days.startswith('24'): obj('Schedule:Compact', nm + ' Occupancy', 'Fraction', 'Through: 12/31', 'For: AllDays', 'Until: 24:00', '1')
        else:
            s0, s1 = int(d['start']), int(d['end'])
            body = [f'Until: {s0:02d}:00', '0', f'Until: {s1:02d}:00', '1', 'Until: 24:00', '0']
            if days.startswith('all'): obj('Schedule:Compact', nm + ' Occupancy', 'Fraction', 'Through: 12/31', 'For: AllDays', *body)
            elif days.startswith('mon-sat'): obj('Schedule:Compact', nm + ' Occupancy', 'Fraction', 'Through: 12/31', 'For: Weekdays Saturday', *body, 'For: AllOtherDays', 'Until: 24:00', '0')
            else: obj('Schedule:Compact', nm + ' Occupancy', 'Fraction', 'Through: 12/31', 'For: Weekdays', *body, 'For: AllOtherDays', 'Until: 24:00', '0')
        if d['occupancy'] > 0:
            obj('Schedule:Compact', nm + ' Activity', 'Any Number', 'Through: 12/31', 'For: AllDays', 'Until: 24:00', '120')
            obj('People', nm + ' People', nm, nm + ' Occupancy', 'People/Area', '', f"{d['occupancy']:.4f}", '', '0.3', 'autocalculate', nm + ' Activity')
        if d['lpd'] > 0:
            obj('Lights', nm + ' Lights', nm, nm + ' Occupancy', 'Watts/Area', '', f"{d['lpd']:.2f}", '', '0', '0.42', '0.18', '1', 'General')
    open(a.out, 'w').write('\n'.join(o))
    print(f"IDF written: {a.out}  zones {len(M['spaces'])}  windows {nwin} ({warea:.1f} m2)  shading objects {len(sh)}")
    if a.validate: validate(a.out, a.validate)

def validate(idf, ep, ideal=True):
    d = tempfile.mkdtemp(); txt = open(idf).read()
    txt += '\nSimulationControl, No, No, No, Yes, No;\nSizingPeriod:DesignDay,Summer,7,21,SummerDesignDay,35,8,,,Wetbulb,27,,,,,101325,3,0,No,No,No,ASHRAEClearSky,,,,,1.0;\n'
    if ideal:   # heat sink per zone (HVACTemplate -> ExpandObjects), as DesignBuilder HVAC would provide
        zs = re.findall(r'\nZone,\n\s+([^,]+),', txt)
        txt += 'HVACTemplate:Thermostat,ValidateT,,20,,24;\n' + ''.join(f'HVACTemplate:Zone:IdealLoadsAirSystem,{z},ValidateT;\n' for z in zs)
    open(d + '/in.idf', 'w').write(txt); bindir = os.path.dirname(ep)
    shutil.copy(os.path.join(bindir, 'Energy+.idd'), d)
    subprocess.run([os.path.join(bindir, 'ExpandObjects')], cwd=d, capture_output=True)
    run = d + '/expanded.idf' if os.path.exists(d + '/expanded.idf') else d + '/in.idf'
    subprocess.run([ep, '-d', d + '/out', run], capture_output=True)
    err = open(d + '/out/eplusout.err', errors='replace').read()
    print([l.strip() for l in err.splitlines() if 'Completed' in l or 'Terminated' in l])
    sev = [l for l in err.splitlines() if '** Severe' in l or '**  Fatal' in l]
    for l in sev: print(l)
    eio = open(d + '/out/eplusout.eio', errors='replace').read() if os.path.exists(d + '/out/eplusout.eio') else ''
    fl = wall = win = 0
    for l in eio.splitlines():
        if l.startswith(' Zone Information,'):
            f = l.split(','); fl += float(f[22]); wall += float(f[23]); win += float(f[25])
    if wall: print(f"EnergyPlus check: floor {fl:.1f} m2, exterior wall {wall:.1f} m2, windows {win:.1f} m2, WWR {100*win/wall:.1f}%")
    ok = any('Completed Successfully' in l for l in err.splitlines())
    return dict(completed=ok, severe=len(sev), floor_m2=round(fl, 2), messages=sev[:20])

if __name__ == '__main__':
    main()
