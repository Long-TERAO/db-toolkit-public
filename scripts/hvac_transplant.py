#!/usr/bin/env python3
"""Generic Detailed-HVAC transplant (toolkit v7.1).

Takes the Detailed HVAC network the team built in DesignBuilder (an export of their own model of the project), puts it into
the final dbXML, refills every zone group with the CURRENT zones (copied networks carry stale zone handles), and writes the
design values of the HVAC sheet (DB_model_input.xlsx) onto the components - found by ComponentType inside each loop, not by
title, so any DB template / user-built network works.

usage:
  python3 hvac_transplant.py target.xml source.xml input.xlsx out.xml
         [--rename rename_map.json]      zone renames since the HVAC sheet was written ({"L5": {"OFFICE N": "Office 2"}})
         [--map map.json]                explicit loop -> sheet row / levels / zones (overrides the automatic match)
         [--fill-level]                  also put the other conditioned zones of the loop's levels on that loop
         [--plant plant.json]            plant values: {"<ComponentType or Title>": {"Attribute": "value", ...}, ...}
         [--schedule 6024]               availability schedule for AHUs and supply fans
         [--hr 0.70,0.65]                heat-recovery sensible,latent effectiveness (written when the OA system has HR keys)
         [--allow-empty]                 keep loops with no zones (default: warn)
         [--dry-run]                     print the plan only

Automatic loop <-> row match: floor numbers in the loop title ("AHU 2F", "AHU 5-13F", "AHU 17_19_21F") against the floor in the
row tag ("AHU-5F-01"); the loop's levels are the model level codes L<n> with n in the loop's floor set that exist in the
target. Zones on a loop = the zones listed in the row (after --rename) that are conditioned; with --fill-level also the other
conditioned zones of those levels. Anything ambiguous -> use --map:
  {"AHU 18_20F": {"row": "AHU-17F-01", "levels": ["L18"]}, "AHU 1F": {"zones": ["L1 Main Lobby", "L1 Bistro"]}}
Per-zone records are cloned from the first zone record found in any group of the source network (4 lists per zone in DB 7.3:
zone sizing, extract, ADU, ADU unit). Design values written (only where the component has the key):
  air loop      DesignSupplyAirFlowRate, DesignOutdoorAirFlowRate (m3/s)
  AHU           DesignSupplyAirFlowRate, AvailabilitySchedule, HeatRecovery=1 (with --hr)
  supply fan    PressureRise, MaximumFlowRate, FanEfficiency = Q*dp/motor kW (clipped 0.30-0.75), AvailabilitySchedule
  OA system     MinimumOutdoorAirFlowRate, HR effectiveness (--hr)
  electric heating coil  NominalCapacity / RatedCapacity (W)
  zone ADU      MaximumAirFlowRate per zone (m3/s) from the row's zone list
Checks before writing: every zone handle exists, no duplicate zone across groups, every row used once. Read the output back with
verify_final_xml.py.
"""
import re, sys, json, html, argparse

def load(p): return open(p, encoding='iso-8859-15', newline='').read()
def floors(title):
    t = title.upper(); out = set()
    for a, b in re.findall(r'(\d+)\s*-\s*(\d+)', t): out |= set(range(int(a), int(b) + 1))
    t2 = re.sub(r'(\d+)\s*-\s*(\d+)', ' ', t)
    out |= {int(n) for n in re.findall(r'(\d+)', t2)}
    return out

def main():
    ap = argparse.ArgumentParser()
    for k in ('target', 'source', 'xlsx', 'out'): ap.add_argument(k)
    ap.add_argument('--rename'); ap.add_argument('--map'); ap.add_argument('--fill-level', action='store_true')
    ap.add_argument('--plant'); ap.add_argument('--schedule'); ap.add_argument('--hr'); ap.add_argument('--allow-empty', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    x = load(a.target); s = load(a.source); log = []; warn = []
    if '<HVACNetwork>' not in s: sys.exit('source has no <HVACNetwork>: export the model with Detailed HVAC loaded')
    N = s[s.index('<HVACNetwork>'):s.index('</HVACNetwork>') + len('</HVACNetwork>')]
    sbh = re.search(r'<Building [^>]*>\s*<ObjectIDs handle="(\d+)"', s).group(1)
    tbh = re.search(r'<Building [^>]*>\s*<ObjectIDs handle="(\d+)"', x).group(1)
    N = N.replace(f'buildingHandle="{sbh}"', f'buildingHandle="{tbh}"')
    # handle clash check (network handles must not exist in the target outside its own network)
    xt = x
    if '<HVACNetwork>' in x: xt = x[:x.index('<HVACNetwork>')] + x[x.index('</HVACNetwork>'):]
    clash = set(re.findall(r'handle="(\d+)"', N)) & set(re.findall(r'handle="(\d+)"', xt)) - {'-1'}
    if clash:
        off = max(int(h) for h in re.findall(r'handle="(\d+)"', xt)) + 1000 - min(int(h) for h in re.findall(r'handle="(\d+)"', N) if h != '-1')
        defs = set(re.findall(r'<ObjectIDs handle="(\d+)"', N))
        N = re.sub(r'(<ObjectIDs handle="|<ConnectingAirLoopHandle>|<ConnectingPlantLoopHandle>|<LoopHandle>|<ObjectHandle>)(\d+)',
                   lambda m: m.group(1) + (str(int(m.group(2)) + off) if m.group(2) in defs else m.group(2)), N)
        log.append(f'network handles shifted by {off} ({len(clash)} clashed)')
    # ---- target zones
    Z = {}
    for zm in re.finditer(r'<Zone parentZoneHandle="(\d+)"', x):
        seg = x[zm.start():x.find('</Zone>', zm.start())]
        t = re.findall(r'<Attribute key="Title">([^<]*)</Attribute>', seg)
        on = re.findall(r'<Attribute key="(?:HeatingOn|ActiveCoolingOn)">([^<]*)<', seg)
        if t: Z[html.unescape(t[-1])] = (zm.group(1), '1' in on)
    ZU = {k.upper(): k for k in Z}
    levels_present = {k.split(' ', 1)[0] for k in Z}
    # ---- HVAC sheet rows
    import openpyxl
    ws = openpyxl.load_workbook(a.xlsx, data_only=True)['HVAC']
    rows = {}
    for r in ws.iter_rows(values_only=True):
        if not (r and isinstance(r[0], str) and r[1] == 'Air loop'): continue
        tag = r[0].split()[0]; zl = {}
        for it in str(r[4] or '').split(';'):
            if '=' in it: k, v = it.rsplit('=', 1); zl[k.strip()] = float(v)
        num = lambda v: float(re.search(r'[\d.]+', str(v)).group(0)) if v not in (None, '') and re.search(r'[\d.]+', str(v)) else None
        kw = re.search(r'([\d.]+)\s*kW', str(r[8] or '')); hkw = re.search(r'([\d.]+)\s*kW', str(r[11] or ''))
        rows[tag] = dict(zones=zl, supply=num(r[5]), oa=num(r[6]), dp=num(r[7]), motor_kw=float(kw.group(1)) if kw else None,
                         heat_kw=float(hkw.group(1)) if hkw and 'electric' in str(r[11]).lower() else None, floors=floors(tag.split('-')[1] if '-' in tag else tag))
    rmap = json.load(open(a.rename)) if a.rename else {}
    def cur(name):            # sheet zone name -> current target zone title (case-insensitive)
        code, nm = name.split(' ', 1); new = f"{code} {rmap.get(code, {}).get(nm, nm)}"
        return ZU.get(new.upper())
    M = json.load(open(a.map)) if a.map else {}
    # ---- loops
    loops = {}
    for m in re.finditer(r'(\r\n\t+)<HVACLoop [^>]*>.*?\1</HVACLoop>', N, re.S):
        L = m.group(0); h = re.search(r'<ObjectIDs handle="(\d+)"', L).group(1)
        ts = re.findall(r'<Attribute name="Title">([^<]*)<', L); lt = re.findall(r'<Attribute name="LoopType">([^<]*)<', L)
        loops[h] = dict(title=ts[-1] if ts else '?', air=bool(lt) and 'Air' in lt[-1], start=m.start(), end=m.end())
    # ---- zone groups and the per-zone template
    gs = N.index('<HVACZoneGroups>')
    groups = list(re.finditer(r'(\r\n\t+)<HVACZoneGroup>.*?\1</HVACZoneGroup>', N[gs:], re.S))
    tmpl_g = next((g for g in groups if re.search(r'<BuildingZoneHandle>\d+<', g.group(0))), None)
    if tmpl_g is None: sys.exit('no zone group in the source has a zone: connect one zone in DB (any) and re-export')
    g0 = tmpl_g.group(0); tmpl_h = re.findall(r'<BuildingZoneHandle>(\d+)</BuildingZoneHandle>', g0)[0]
    blocks0 = list(re.finditer(r'<ZoneComponentAttributeList>(.*?)</ZoneComponentAttributeList>', g0, re.S))
    TPL = []
    for b in blocks0:
        t = re.search(r'(\r\n\t*)<HVACAttributeList buildingZoneHandle="%s">.*?</HVACAttributeList>' % tmpl_h, b.group(1), re.S)
        TPL.append(t.group(0) if t else None)
    tmpl_title = re.search(r'<Attribute name="Title">([^<]*)<', next(t for t in TPL if t)).group(1)
    stale = [h for h in re.findall(r'<BuildingZoneHandle>(\d+)<', N) if h not in {v[0] for v in Z.values()}]
    if stale: log.append(f'{len(stale)} stale zone handles in the source network replaced')
    plan = []; used_rows = set(); taken = {}
    for gm in groups:
        g = gm.group(0)
        lh = [h for h in re.findall(r'<ConnectingAirLoopHandle>(\d+)<', g) if h != '-1']
        lt = loops.get(lh[0], {}).get('title', '?') if lh else '?'
        cfg = M.get(lt, {})
        fl = floors(lt)
        row_tag = cfg.get('row') or next((t for t, r in rows.items() if r['floors'] & fl and t not in used_rows), None) \
                  or next((t for t, r in rows.items() if r['floors'] & fl), None)
        row = rows.get(row_tag)
        if row_tag: used_rows.add(row_tag)
        lv = cfg.get('levels') or sorted(c for c in levels_present if re.match(r'L(\d+)$', c) and int(c[1:]) in fl)
        zones, flows = [], {}
        if cfg.get('zones'): zones = [ZU[z.upper()] for z in cfg['zones'] if z.upper() in ZU]
        else:
            if row and set(lv) & {k.split(' ', 1)[0] for k in row['zones']}:
                for k, v in row['zones'].items():
                    c = cur(k)
                    if c: flows[c] = flows.get(c, 0) + v
                zones = [z for z in flows if Z[z][1]]
            if a.fill_level or not zones: zones = sorted(set(zones) | {z for z, (h, c) in Z.items() if c and z.split(' ', 1)[0] in lv})
        for z in zones:
            if z in taken: warn.append(f'{z} on {taken[z]} and {lt}: kept on {taken[z]}')
        zones = [z for z in zones if z not in taken]; taken.update({z: lt for z in zones})
        if not zones and not a.allow_empty: warn.append(f'{lt}: no zones (delete the loop in DB or use --map)')
        plan.append((gm, lt, row_tag, row, lv, zones, flows))
        log.append(f'{lt}: row {row_tag or "-"}, levels {lv}, {len(zones)} zones' + (f', {sum(1 for z in zones if z in flows)} VAV flows' if flows else ''))
    miss = sorted(z for z, (h, c) in Z.items() if c and z not in taken)
    log.append(f'conditioned zones on no loop ({len(miss)}): ' + ', '.join(miss[:15]) + (' ...' if len(miss) > 15 else ''))
    unused = sorted(set(rows) - used_rows)
    if unused: warn.append(f'sheet rows not used: {unused}')
    if a.dry_run: print('\n'.join(log + ['WARN ' + w for w in warn])); return
    # ---- rewrite groups (from the end so offsets stay valid)
    for gm, lt, row_tag, row, lv, zones, flows in reversed(plan):
        g = gm.group(0)
        blocks = list(re.finditer(r'<ZoneComponentAttributeList>(.*?)</ZoneComponentAttributeList>', g, re.S))
        if len(blocks) != len(blocks0): warn.append(f'{lt}: group structure differs from the template group - skipped'); continue
        new_g = g
        for bi in reversed(range(len(blocks))):
            b = blocks[bi]; content = ''
            if TPL[bi]:
                for zt in zones:
                    h = Z[zt][0]; label = html.escape(zt.replace(' ', '').upper(), quote=False)
                    c = TPL[bi].replace(f'buildingZoneHandle="{tmpl_h}"', f'buildingZoneHandle="{h}"').replace(tmpl_title, label)
                    if zt in flows: c = re.sub(r'(<Attribute name="MaximumAirFlowRate">)[^<]*(<)', lambda m: m.group(1) + f'{flows[zt] / 1000:.4f}' + m.group(2), c)
                    content += c
                content += '\r\n' + re.search(r'\r\n(\t*)<', TPL[bi]).group(1)[:-1]
            new_g = new_g[:b.start(1)] + content + new_g[b.end(1):]
        ind = re.search(r'\r\n(\t*)<BuildingZoneHandleList>', new_g); ind = (ind.group(1) if ind else '\t' * 8)
        hl = ''.join(f'\r\n{ind}\t<BuildingZoneHandle>{Z[zt][0]}</BuildingZoneHandle>' for zt in zones)
        new_g = re.sub(r'<BuildingZoneHandleList>.*?</BuildingZoneHandleList>',
                       lambda m: '<BuildingZoneHandleList>' + (hl + '\r\n' + ind if zones else '') + '</BuildingZoneHandleList>', new_g, count=1, flags=re.S)
        N = N[:gs + gm.start()] + new_g + N[gs + gm.end():]
    # ---- design values by ComponentType inside each air loop
    def edit(seg, pred, kv):
        out = seg; n = 0
        for m in reversed(list(re.finditer(r'<Attributes>.*?</Attributes>', seg, re.S))):
            blk = m.group(0); d = dict(re.findall(r'<Attribute name="([^"]+)">([^<]*)<', blk))
            if not pred(d): continue
            n += 1; nb = blk
            for k, v in kv.items():
                if v is None: continue
                nb = re.sub(r'(<Attribute name="%s">)[^<]*(<)' % re.escape(k), lambda q: q.group(1) + str(v) + q.group(2), nb, count=1)
            if nb != blk: out = out[:m.start()] + nb + out[m.end():]
        return out, n
    hr = [x_.strip() for x_ in a.hr.split(',')] if a.hr else None
    loopspans = [(m.start(), m.end()) for m in re.finditer(r'(\r\n\t+)<HVACLoop [^>]*>.*?\1</HVACLoop>', N, re.S)]
    for st, en in reversed(loopspans):
        L = N[st:en]; ts = re.findall(r'<Attribute name="Title">([^<]*)<', L); lt = ts[-1] if ts else '?'
        p = next((p for p in plan if p[1] == lt), None)
        if not p or not p[3]: continue
        r = p[3]; q = r['supply'] / 1000 if r['supply'] else None; oa = r['oa'] / 1000 if r['oa'] else None
        eff = round(min(max(q * r['dp'] / (r['motor_kw'] * 1000), 0.3), 0.75), 3) if (q and r['dp'] and r['motor_kw']) else None
        c = []
        L, n = edit(L, lambda d: d.get('LoopType', '').startswith('Air'), {'DesignSupplyAirFlowRate': f'{q:.3f}' if q else None, 'DesignOutdoorAirFlowRate': f'{oa:.3f}' if oa else None}); c.append(('loop', n))
        L, n = edit(L, lambda d: 'FanType' in d and 'DesignSupplyAirFlowRate' in d, {'DesignSupplyAirFlowRate': f'{q:.3f}' if q else None, 'AvailabilitySchedule': a.schedule, 'HeatRecovery': '1' if hr else None}); c.append(('AHU', n))
        L, n = edit(L, lambda d: d.get('ComponentType', '').startswith('Fan:') and 'xtract' not in d.get('Title', ''),
                    {'PressureRise': f'{r["dp"]:.0f}' if r['dp'] else None, 'MaximumFlowRate': f'{q:.3f}' if q else None, 'FanEfficiency': eff, 'AvailabilitySchedule': a.schedule}); c.append(('supply fan', n))
        kv = {'MinimumOutdoorAirFlowRate': f'{oa:.3f}' if oa else None}
        if hr:
            for pct, sl in (('OneHundred', (hr[0], hr[1])), ('SeventyFive', (f'{float(hr[0]) + .05:.2f}', f'{float(hr[1]) + .05:.2f}'))):
                for mode in ('Heating', 'Cooling'):
                    kv[f'SensibleEffectivenessAt{pct}Percent{mode}AirFlow'] = sl[0]; kv[f'LatentEffectivenessAt{pct}Percent{mode}AirFlow'] = sl[1]
        L, n = edit(L, lambda d: d.get('ComponentType') == 'AirLoopHVAC:OutdoorAirSystem', kv); c.append(('OA system', n))
        if r['heat_kw']:
            L, n = edit(L, lambda d: d.get('ComponentType') == 'Coil:Heating:Electric', {'NominalCapacity': f'{r["heat_kw"] * 1000:.0f}', 'RatedCapacity': f'{r["heat_kw"] * 1000:.0f}'}); c.append(('heating coil', n))
        N = N[:st] + L + N[en:]
        miss_c = [k for k, n in c if n == 0]
        if miss_c: warn.append(f'{lt}: no component found for {miss_c}')
    if a.plant:
        for key, kv in json.load(open(a.plant)).items():
            N, n = edit(N, lambda d, key=key: d.get('ComponentType') == key or d.get('Title') == key, kv)
            log.append(f'plant {key}: {n} component(s) matched' if n else f'plant {key}: NOT FOUND');
            if not n: warn.append(f'plant key {key} not found')
    # ---- write
    if '<DetailedHVACNetwork></DetailedHVACNetwork>' in x:
        i = x.index('<DetailedHVACNetwork></DetailedHVACNetwork>'); j = i + len('<DetailedHVACNetwork></DetailedHVACNetwork>')
    elif '<HVACNetwork>' in x:
        i = x.index('<HVACNetwork>'); j = x.index('</HVACNetwork>') + len('</HVACNetwork>')
    else: sys.exit('target has no (Detailed)HVACNetwork element')
    x = x[:i] + N + x[j:]
    open(a.out, 'w', encoding='iso-8859-15', newline='').write(x)
    print('\n'.join(log + ['WARN ' + w for w in warn])); print('written', a.out)

if __name__ == '__main__':
    main()
