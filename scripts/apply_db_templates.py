#!/usr/bin/env python3
"""Add editable, coloured DesignBuilder templates to a DB XML export and assign them to zones and windows.

Usage: python3 apply_db_templates.py db_export.xml input.xlsx model.json model.idf out.xml

- db_export.xml : DesignBuilder File > Export > XML of the model imported from model.idf
- input.xlsx    : Zone types (base Activity/Lighting Ids, colours) and Glass types (U, SHGC, VT, colour)
- model.json    : from build_zones.py (zone name -> zone type; DB zone titles are "<level code> <name>")
- model.idf     : from write_idf.py (window -> glass type, read from the window name suffix " GLxx")
Creates per zone type: Activity + Lighting template "<code> - <type>"; per glass type: Glazing (Simple definition)
+ Glazing template "<code> - <GL> <description>". Re-running updates templates with the same name.
DesignBuilder rules respected: custom component Ids >= 10000 (lower Ids are dropped on import), ISO-8859-15 + CRLF kept,
template values copied into each zone (otherwise the zone keeps generic values).
Import the result with File > Import > Import model from XML into a NEW empty model.
"""
import re, sys, os, html, json, argparse, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from read_input import load_input

SKIP = {'Id', 'Name', 'CategoryId', 'Default', 'RegionId', 'AllGainsEP', 'Source', 'Locked', 'Scratch', 'IsSystem', 'Description',
        'ParamSelected', 'HideInLists', 'ExternalId', 'Colour'}

class DBX:
    def __init__(self, path):
        self.x = open(path, encoding='iso-8859-15', newline='').read()
    def table(self, name):
        i = self.x.find(f'<Table name="{name}"'); j = self.x.find('</Table>', i)
        if i < 0: raise SystemExit(f'table {name} not found in export')
        t = self.x[i:j]; f = [s.strip() for s in re.findall(r'<FieldName>([^<]*)</FieldName>', t)]
        return i, j, t, f
    def rows(self, name):
        i, j, t, f = self.table(name); out = []
        for raw in re.findall(r'<Row>(.*?)</Row>', t, re.S):
            p = raw.split(' #'); p[0] = p[0].lstrip('#'); out.append(p)
        return f, out
    def upsert(self, name, base_id, new_name, overrides):
        """copy row base_id into a new row (Id>=10000) called new_name, or update the existing row with that name"""
        i, j, t, f = self.table(name)
        rows = re.findall(r'<Row>(.*?)</Row>', t, re.S)
        parsed = []
        for raw in rows:
            p = raw.split(' #'); p[0] = p[0].lstrip('#'); parsed.append(p)
        byid = {p[0].strip(): p for p in parsed}
        if str(base_id) not in byid: raise SystemExit(f'{name}: base Id {base_id} not found')
        existing = [p for p in parsed if html.unescape(p[1].strip()) == new_name]
        ids = [int(p[0]) for p in parsed if p[0].strip().isdigit()]
        nid = existing[0][0].strip() if existing else str(max(10001, max(ids) + 1))
        p = list(byid[str(base_id)])
        ov = dict(overrides); ov['Id'] = nid; ov['Name'] = html.escape(new_name.replace('#', 'No.'), quote=False)
        ov.setdefault('Locked', '0'); ov.setdefault('IsSystem', '0'); ov.setdefault('Default', 'False')
        for k, v in ov.items():
            if k in f:
                v = str(v) if k == 'Name' else html.escape(str(v), quote=False).replace('#', 'No.')
                idx = f.index(k); p[idx] = v + (' ' if p[idx].endswith(' ') else '')
        newrow = '<Row>#' + ' #'.join(p) + '</Row>'
        if existing:
            old = '<Row>#' + ' #'.join(existing[0]) + '</Row>'; t2 = t.replace(old, newrow, 1)
        else:
            ind = re.search(r'(\r\n\s*)<Row>', t).group(1); last = t.rfind('</Row>') + 6
            t2 = t[:last] + ind + newrow + t[last:]
        self.x = self.x[:i] + t2 + self.x[j:]
        return nid, dict(zip(f, [html.unescape(v.strip()) for v in byid[str(base_id)]]))

def colref(rgb): return str(rgb[0] + rgb[1] * 256 + rgb[2] * 65536)

def set_attrs(block, attrs):
    ind = re.search(r'\r\n(\s*)<Attribute', block).group(1)
    block = re.sub(r'\s*<Attribute key="(%s)">[^<]*</Attribute>' % '|'.join(map(re.escape, attrs)), '', block).rstrip()
    return block + ''.join(f'\r\n{ind}<Attribute key="{k}">{html.escape(str(v), quote=False)}</Attribute>' for k, v in attrs.items()) + '\r\n' + ind[:-1]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('dbxml'); ap.add_argument('xlsx'); ap.add_argument('model'); ap.add_argument('idf'); ap.add_argument('out')
    a = ap.parse_args()
    I = load_input(a.xlsx); M = json.load(open(a.model)); D = DBX(a.dbxml)
    global MODE901
    MODE901 = bool(re.search(r'key="DataOptionTemplateId">5<', D.x))   # ASHRAE 90.1 data option (confirmed Project B, 27 Nov 2026)
    code = str(I['project'].get('Project code (template prefix)') or M.get('project') or 'PRJ')
    # building-level attribute keys (valid zone attribute names)
    p = D.x.find('<Attribute key="ActivityTemplateId">'); s = D.x.rfind('<Attributes>', 0, p); e = D.x.find('</Attributes>', p)
    known = set(re.findall(r'<Attribute key="([^"]+)">', D.x[s:e]))
    ztype = {sp['zone'].upper(): sp['type'] for sp in M['spaces']}
    used = sorted(set(ztype.values())); tmpl = {}
    for t in used:
        d = I['zone_types'].get(t)
        if not d or not d['activity_id'] or not d['lighting_id']: print('WARNING: no base templates for zone type', t); continue
        nm = f'{code} - {t}'
        aov = {'Colour': colref(d['colour']), 'Source': f'{code} custom', 'OccupancyValue': f"{d['occupancy']:.4f}"}
        if d.get('equip') is not None: aov.update(MiscellaneousOn='1' if d['equip'] > 0 else '0', MiscellaneousValue=f"{d['equip']:.2f}")
        if d.get('process') is not None: aov.update(ProcessOn='1' if d['process'] > 0 else '0', ProcessValue=f"{d['process']:.2f}")
        if d.get('fuel'): aov['ProcessFuel'] = d['fuel']
        # a heating setpoint is only written when it is a real one; 0 / blank keeps the base template default
        # (Project F: 0 meant 'no heating' and broke the model). Turn heating off with zone HeatingOn=0 instead.
        if d.get('heat_sp'): aov['HeatingDesignSetPointTemperature'] = f"{d['heat_sp']:g}"
        if d.get('cool_sp') is not None: aov['ActiveCoolingDesignSetPointTemperature'] = f"{d['cool_sp']:g}"
        if d.get('cool_sp') is not None and d['cool_sp'] > 28: aov['CoolingSetBackSetPointTemperature'] = f"{d['cool_sp']:g}"
        if d.get('oa_pp') is not None: aov['MinFreshAir'] = f"{d['oa_pp']:g}"
        if d.get('oa_pa') is not None: aov['MinFreshAirPerArea'] = f"{d['oa_pa']:g}"
        # v3: project schedule library (DB Ids >= 10000), DHW only where a heater serves (plumbing drawings)
        for key, col_ in (('OccupancySchedule', 'sch_occ'), ('FluorescentLightingSchedule', 'sch_light'), ('MiscellaneousSchedule', 'sch_eq'),
                          ('MechanicalVentilationSchedule', 'sch_oa'), ('DHWSchedule', 'sch_dhw')):
            if d.get(col_): aov[key] = d[col_]
        if d.get('dhw') is not None:
            aov.update(DHWOn='1' if d['dhw'] > 0 else '0', DHWValue=f"{d['dhw']:.3f}")
            if not d['dhw']: aov['DHWSchedule'] = '7'
        if d.get('oa_pa') or d.get('oa_pp'): aov['MechanicalVentilationOn'] = '1'
        aid, abase = D.upsert('ActivityTemplates', d['activity_id'], nm, {**aov,
                              'Description': f'Custom template for {t} zones (based on {d["activity_name"]}; occupancy {d["occupancy"]} p/m2 from input sheet)'})
        lf, lrows = D.rows('LightingTemplates'); lb = {r[0].strip(): dict(zip(lf, [v.strip() for v in r])) for r in lrows}[str(d['lighting_id'])]
        try: ratio = float(lb['FluorescentLightingWattsPerM2Per100Lux']) / float(lb['FluorescentLightingValue'])
        except Exception: ratio = 1 / 3
        lov = {'Source': f'{code} custom', 'Description': f'Custom template for {t} zones (based on {d["lighting_name"]}; {d["lpd"]} W/m2 from input sheet)',
               'FluorescentLightingValue': f"{d['lpd']:.3f}", 'FluorescentLightingWattsPerM2Per100Lux': f"{d['lpd'] * ratio:.4f}", 'FluorescentLightingOn': '1' if d['lpd'] > 0 else '0'}
        if d.get('display') is not None:   # display / millwork / task lighting on its own schedule (TungstenLighting in DB)
            lov.update(TungstenLightingOn='1' if d['display'] > 0 else '0', TungstenLightingValue=f"{d['display']:.3f}")
            if d.get('sch_disp'): lov['TungstenLightingSchedule'] = d['sch_disp']
        lid, lbase = D.upsert('LightingTemplates', d['lighting_id'], nm, lov)
        abase = dict(abase, **{k: v for k, v in aov.items() if k not in ('Colour', 'Source')}); lbase = dict(lbase, **{k: v for k, v in lov.items() if k.startswith(('Fluor', 'Tungsten'))})
        za = {k: v for k, v in abase.items() if k in known and k not in SKIP}; za.update({k: v for k, v in lbase.items() if k in known and k not in SKIP})
        za['ActivityTemplateId'] = aid; za['LightingTemplateId'] = lid
        cond = str(d['conditioned'] or '').strip().lower()
        cond = cond.startswith('yes') or cond.startswith('same')          # void over a conditioned space = conditioned
        za['HeatingOn'] = '1' if cond else '0'; za['ActiveCoolingOn'] = '1' if cond else '0'
        # Zone type (ASHRAE 90.1 data option list: 1-Conditioned 2-Unconditioned 3-Cavity 4-Plenum 5-Semiheated;
        # in the Default list 2 = Semi-exterior unconditioned)
        # Zone type list depends on the model data option: ASHRAE 90.1 mode (DataOptionTemplateId 5) lists 1-Conditioned/2-Unconditioned/5-Semiheated,
        # the default mode lists 1-Standard/2-Semi-exterior unconditioned/3-Cavity/4-Plenum (conditioning then only via HeatingOn/ActiveCoolingOn + zone group)
        za['ZoneType'] = ('1-Conditioned' if cond else '2-Unconditioned') if MODE901 else '1-Standard'
        # VOID / cavity zones: unticked "Include zone in thermal calculations" (DB treats surfaces to included zones as adiabatic)
        excl = d.get('include') is False or (d.get('include') is None and ('cavity' in t.lower() or (t.strip().lower() == 'void' and not cond)))
        if excl: za['IncludeZone'] = '0'
        occ = d.get('regular') if d.get('regular') is not None else (d['occupancy'] > 0 and t not in ('Toilet',))
        za['IncludeZoneDaylighting'] = '1' if occ else '0'
        print(f"   {t}: {'conditioned' if cond else 'UNconditioned'}{', EXCLUDED from thermal calculations' if excl else ''}, Radiance daylighting {'on' if occ else 'off'}")
        tmpl[t] = za; print(f'{nm}: activity {aid}, lighting {lid}')
    # glazing
    fg, G = D.rows('Glazing'); base_g = '10000' if any(r[0].strip() == '10000' for r in G) else G[0][0].strip()
    ftg, GT = D.rows('GlazingTemplates'); base_gt = '10000' if any(r[0].strip() == '10000' for r in GT) else GT[0][0].strip()
    gmap = {}
    for g, d in I['glass'].items():
        nm = f"{code} - {g} {d['description']}".strip()[:90]
        gid, _ = D.upsert('Glazing', base_g, nm, {'DefinitionMethod': '2-Simple', 'U-Value': d['u'], 'TransSolar': d['shgc'], 'TransLight': d['vt'],
                          'TransDirectSolar': f"{d['shgc']*0.9:.3f}", 'EN673U-Value': d['u'], 'Colour': colref(d['colour']), 'Source': f'{code} facade spec',
                          'Description': f"U={d['u']} SHGC={d['shgc']} VT={d['vt']}"})
        gtid, _ = D.upsert('GlazingTemplates', base_gt, nm, {'GlazingType': gid})
        gmap[g] = (gtid, gid); print(f'{nm}: glazing {gid}, template {gtid}')
    x = D.x
    lu = '1-Watts per m2'
    try:
        from add_decisions_sheet import read_decisions
        lu = str(read_decisions(a.xlsx).get('lighting_units') or lu)
    except Exception: pass
    m_ = re.search(r'(<Attribute key="LightingUnits">)[^<]*(<)', x)
    if m_ and lu.startswith('1'):
        x = x[:m_.start()] + m_.group(1) + '1-Watts per m2' + m_.group(2) + x[m_.end():]; print('building LightingUnits -> 1-Watts per m2')
    # zones
    out = []; pos = 0; nz = 0; miss = []
    for zm in re.finditer(r'<Zone ', x):
        zs = zm.start(); ze = x.find('</Zone>', zs); hit = None
        for mm in re.finditer(r'<Attribute key="Title">([^<]*)<', x[zs:ze]):
            if html.unescape(mm.group(1)).upper() in ztype: hit = (zs + mm.start(), html.unescape(mm.group(1)).upper())
        if not hit: continue
        t = ztype[hit[1]]
        if t not in tmpl: miss.append(hit[1]); continue
        bs = x.rfind('<Attributes>', zs, hit[0]); be = x.find('</Attributes>', hit[0])
        out.append(x[pos:bs]); out.append(set_attrs(x[bs:be], tmpl[t])); pos = be; nz += 1
    out.append(x[pos:]); x = ''.join(out)
    print('zones assigned', nz, 'of', len(ztype), ('missing: ' + str(miss)) if miss else '')
    # windows: glass type from IDF window names, matched by centroid (DB recentres the model)
    idf = open(a.idf).read(); wins = []
    for m in re.finditer(r'FenestrationSurface:Detailed,\n\s*([^,]*) (GL\w+|HOLE\d*),(.*?);', idf, re.S):
        nums = [float(v) for v in re.findall(r'(-?\d+\.\d+)', m.group(3))][-12:]
        wins.append(([sum(nums[k::3]) / 4 for k in range(3)], 'HOLE' if m.group(2).startswith('HOLE') else m.group(2)))
    zp = []   # zone body vertices only (library component blocks etc. would bias the offset)
    for zm_ in re.finditer(r'<Zone [^>]*>', x):
        zb = x.find('<Vertices>', zm_.start()); ze_ = x.find('</Vertices>', zb)
        zp += [[float(v) for v in p.split(';')] for p in re.findall(r'<Point3D>([^<]*)</Point3D>', x[zb:ze_])]
    mx = [p[0] for s_ in M['spaces'] for p in s_['poly']]; my = [p[1] for s_ in M['spaces'] for p in s_['poly']]
    zx = [p[0] for p in zp]; zy = [p[1] for p in zp]
    off = ((max(mx) + min(mx)) / 2 - (max(zx) + min(zx)) / 2, (max(my) + min(my)) / 2 - (max(zy) + min(zy)) / 2,
           min(s_['z0'] for s_ in M['spaces']) - min(p[2] for p in zp))   # DB also drops the lowest floor to z = 0 (basements)
    # refine the offset on the windows themselves (bbox centres differ by ~0.1-0.3 m when DB trims slivers; Project A v7, 9 Dec 2026)
    if wins:
        dbw = []
        for m_ in re.finditer(r'<Opening type="Window">.*?</Opening>', x, re.S):
            pts = [[float(v) for v in p.split(';')] for p in re.findall(r'<Point3D>([^<]*)</Point3D>', m_.group(0))[:4]]
            dbw.append([sum(p[k] for p in pts) / len(pts) for k in range(3)])
        for _ in range(3):
            ds = []
            for c in dbw:
                c2 = [c[k] + off[k] for k in range(3)]
                b = min(wins, key=lambda w: sum((w[0][k] - c2[k]) ** 2 for k in range(3)))
                if sum((b[0][k] - c2[k]) ** 2 for k in range(3)) ** .5 < 0.6: ds.append([b[0][k] - c[k] for k in range(3)])
            if ds: off = tuple(sorted(d[k] for d in ds)[len(ds) // 2] for k in range(3))
        print('DB offset (x, y, z):', [round(v, 3) for v in off])
    cnt = collections.Counter(); far = 0
    def fix(m):
        nonlocal far
        seg = m.group(0)
        pts = [[float(v) for v in p.split(';')] for p in re.findall(r'<Point3D>([^<]*)</Point3D>', seg)[:4]]
        c = [sum(p[k] for p in pts) / len(pts) for k in range(3)]; c[0] += off[0]; c[1] += off[1]; c[2] += off[2]
        best = min(wins, key=lambda w: sum((w[0][k] - c[k]) ** 2 for k in range(3)))
        if sum((best[0][k] - c[k]) ** 2 for k in range(3)) ** .5 > 0.1: far += 1
        g = best[1]
        if g == 'HOLE':
            cnt['HOLE'] += 1
            return seg.replace('<Opening type="Window">', '<Opening type="Hole">', 1)
        if g not in gmap: return seg
        cnt[g] += 1
        # Openings: change ONLY the GlazingType value, in place. Adding GlazingTemplateId to an <Opening> or moving GlazingType
        # to the end of its list made DB 7.3.1 drop the whole building on XML import ("converting from version 2", empty
        # model; Project F 11 Dec 2026, isolated by import tests). The glazing template goes on the wall (wallfix) and zone.
        if '<Attribute key="GlazingType">' in seg:
            return re.sub(r'(<Attribute key="GlazingType">)[^<]*(<)', lambda q: q.group(1) + str(gmap[g][1]) + q.group(2), seg, count=1)
        a_ = seg.find('<Attributes>'); b_ = seg.find('</Attributes>', a_)
        return seg[:a_] + set_attrs(seg[a_:b_], {'GlazingType': gmap[g][1]}) + seg[b_:]
    if wins: x = re.sub(r'<Opening type="Window">.*?</Opening>', fix, x, flags=re.S)
    print('windows assigned', dict(cnt), 'poorly matched', far)
    def wallfix(m):
        seg = m.group(0); o1 = seg.find('</Openings>')
        ts = re.findall(r'<Attribute key="GlazingTemplateId">([^<]*)<', seg[:o1])
        if not ts: return seg
        gt = collections.Counter(ts).most_common(1)[0][0]; gy = [v[1] for v in gmap.values() if v[0] == gt]
        a_ = seg.rfind('<Attributes>'); b_ = seg.find('</Attributes>', a_)
        if a_ < o1 or not gy: return seg
        return seg[:a_] + set_attrs(seg[a_:b_], {'GlazingTemplateId': gt, 'GlazingType': gy[0]}) + seg[b_:]
    x = re.sub(r'<Surface type= "Wall".*?</Surface>', wallfix, x, flags=re.S)
    open(a.out, 'w', encoding='iso-8859-15', newline='').write(x)
    print('written', a.out)

if __name__ == '__main__':
    main()
