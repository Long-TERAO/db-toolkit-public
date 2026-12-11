#!/usr/bin/env python3
"""Measure the zone model against the drawings and write the QA workbook used by check_model.py.

Usage: python3 qa_report.py model.json input.xlsx qa/<p>
          [--total GF=182]                       drawing total per level (m2, area schedule / plan table)
          [--group "FOH=MAIN SALES,LOUNGE,VIC 2:149"]  sum of zones vs a drawing figure (several allowed)
          [--dims "GF=15247x12857"]              overall plan dimensions from the drawing (mm, x by y)
          [--section-levels "GF=0.0"]            FFL from section markers (m)
          [--explain "VIC 2=gross incl. cavities"]  note shown next to a zone
Writes qa/<p>_QA.xlsx (Zones, Levels, Groups, Dimensions) and qa/<p>_qa.json (numbers for check_model.py).
Tolerances come from the Modelling decisions sheet (qa_tag_tol, qa_level_tol, qa_dim_tol, qa_min_zone).
"""
import argparse, json, os, sys
from shapely.geometry import Polygon
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from add_decisions_sheet import read_decisions

FILL = {'PASS': 'C6EFCE', 'WARN': 'FFEB9C', 'FAIL': 'FFC7CE'}

def kv(lst):
    out = {}
    for s in lst or []:
        k, v = s.split('=', 1); out[k.strip()] = v.strip()
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('model'); ap.add_argument('xlsx'); ap.add_argument('prefix')
    for o in ('--total', '--group', '--dims', '--section-levels', '--explain'): ap.add_argument(o, action='append', default=[])
    a = ap.parse_args()
    M = json.load(open(a.model)); D = read_decisions(a.xlsx)
    tt, lt, dt, mz = float(D.get('qa_tag_tol', 10)), float(D.get('qa_level_tol', 3)), float(D.get('qa_dim_tol', 100)), float(D.get('qa_min_zone', 1))
    expl = kv(a.explain); R = dict(zones=[], levels=[], groups=[], dims=[], tol=dict(tag=tt, level=lt, dim=dt, min_zone=mz))
    codes = {L['name']: L.get('code', L['name']) for L in M['levels']}
    for s in M['spaces']:
        ar = Polygon(s['poly']).area; t = s.get('tag'); d = 100 * (ar - t) / t if t else None
        st = 'n/a' if t is None else ('PASS' if abs(d) <= tt else 'WARN')
        if ar < mz: st = 'WARN'
        R['zones'].append(dict(zone=s['zone'], type=s['type'], level=codes[s['level']], area=round(ar, 2), tag=t, diff=None if d is None else round(d, 1),
                               height=s['h'], status=st, note=expl.get(s['name'], expl.get(s['zone'], '')) + (' (very small zone)' if ar < mz else '')))
    tot = kv(a.total)
    for L in M['levels']:
        c = L.get('code', L['name']); ar = sum(z['area'] for z in R['zones'] if z['level'] == c); ref = float(tot[c]) if c in tot else None
        d = 100 * (ar - ref) / ref if ref else None
        R['levels'].append(dict(level=c, area=round(ar, 2), drawing=ref, diff=None if d is None else round(d, 1),
                                status='n/a' if d is None else ('PASS' if abs(d) <= lt else 'FAIL')))
    for g in a.group:
        nm, rest = g.split('=', 1); zs, ref = rest.rsplit(':', 1); zs = [z.strip().upper() for z in zs.split(',')]
        ar = sum(z['area'] for z in R['zones'] if z['zone'].upper().split(' ', 1)[-1] in zs or z['zone'].upper() in zs); ref = float(ref)
        d = 100 * (ar - ref) / ref
        R['groups'].append(dict(group=nm, zones=', '.join(zs), area=round(ar, 2), drawing=ref, diff=round(d, 1), status='PASS' if abs(d) <= tt else 'WARN'))
    OX, OY = M['origin_mm']
    for c, v in kv(a.dims).items():
        w, h = [float(x) for x in v.lower().split('x')]
        lv = [L['name'] for L in M['levels'] if L.get('code') == c]
        pts = [p for s in M['spaces'] if s['level'] in lv for p in s['poly']]
        mw = (max(p[0] for p in pts) - min(p[0] for p in pts)) * 1000; mh = (max(p[1] for p in pts) - min(p[1] for p in pts)) * 1000
        st = 'PASS' if abs(mw - w) <= dt and abs(mh - h) <= dt else 'FAIL'
        R['dims'].append(dict(level=c, model=f'{mw:.0f} x {mh:.0f}', drawing=f'{w:.0f} x {h:.0f}', status=st))
    for c, v in kv(a.section_levels).items():
        z = [L['z0'] for L in M['levels'] if L.get('code') == c]
        if z: R['dims'].append(dict(level=c, model=f'FFL {z[0]:g} m', drawing=f'FFL {float(v):g} m', status='PASS' if abs(z[0] - float(v)) < 0.005 else 'FAIL'))
    wb = Workbook(); first = True
    for sheet, rows in (('Zones', R['zones']), ('Levels', R['levels']), ('Groups', R['groups']), ('Dimensions', R['dims'])):
        ws = wb.active if first else wb.create_sheet(); ws.title = sheet; first = False
        if not rows: ws.append(['(none)']); continue
        ws.append(list(rows[0])); [setattr(c, 'font', Font(bold=True)) for c in ws[1]]
        for r in rows:
            ws.append(list(r.values()))
            if r.get('status') in FILL: ws.cell(ws.max_row, list(r).index('status') + 1).fill = PatternFill('solid', fgColor=FILL[r['status']])
        for i in range(1, len(rows[0]) + 1): ws.column_dimensions[chr(64 + i)].width = 22 if i > 1 else 32
    os.makedirs(os.path.dirname(a.prefix) or '.', exist_ok=True)
    wb.save(a.prefix + '_QA.xlsx'); json.dump(R, open(a.prefix + '_qa.json', 'w'), indent=1)
    tagged = [z for z in R['zones'] if z['tag']]; ok = [z for z in tagged if z['status'] == 'PASS']
    print(f"zones {len(R['zones'])}, tagged {len(tagged)}, within {tt:g}%: {len(ok)}")
    for L in R['levels']: print('level', L)
    for g in R['groups']: print('group', g)
    for d in R['dims']: print('dims', d)
    print('written', a.prefix + '_QA.xlsx')

if __name__ == '__main__':
    main()
