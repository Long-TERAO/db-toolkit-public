#!/usr/bin/env python3
"""Internal review gate: the model is shown to the user only when this prints RESULT: READY.

Usage: python3 check_model.py model.json model.idf input.xlsx qa/<p> [--qa qa/<p>_QA.xlsx] [--candidates qa/<p>_candidates.json]
                              [--energyplus /path/energyplus] [--explained "VIC 2,LOUNGE"]
Reads qa/<p>_qa.json (from qa_report.py; --qa is accepted for the xlsx path, the json next to it is used).
Checks (FAIL blocks delivery, WARN must be explained in the review message):
  QA targets      tagged zones within tolerance (share from Modelling decisions), level totals, dimensions/levels
  names/types     unique, no '(untagged)', no commas, every zone type in the Excel Zone types sheet
  blocks          predicted DesignBuilder blocks (contiguous zones with equal floor level + height); single-zone blocks
  holes           Voids & openings rows / Air floors vs HOLE openings in the IDF
  glass           every glass code used by IDF windows exists in Glass types
  stairs          each detected stair candidate has a Stair zone on that level or is in --explained
  boundary        Modelling decisions 'boundary' vs Adiabatic surfaces in the IDF; tenancy candidates
  energyplus      0 Severe with a heat sink per zone (write_idf.validate)
Writes qa/<p>_check.md and prints RESULT: READY / NOT READY.
"""
import argparse, json, os, re, sys, collections
from shapely.geometry import Polygon
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from read_input import load_input
from add_decisions_sheet import read_decisions

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('model'); ap.add_argument('idf'); ap.add_argument('xlsx'); ap.add_argument('prefix')
    ap.add_argument('--qa'); ap.add_argument('--candidates'); ap.add_argument('--energyplus'); ap.add_argument('--explained', default='')
    a = ap.parse_args()
    M = json.load(open(a.model)); idf = open(a.idf).read(); I = load_input(a.xlsx); D = read_decisions(a.xlsx)
    expl = {x.strip().upper() for x in a.explained.split(',') if x.strip()}
    out = []
    def res(check, status, detail): out.append((check, status, detail))
    is_expl = lambda zone: zone.upper() in expl or zone.upper().split(' ', 1)[-1] in expl
    # --- QA targets
    qj = (a.qa[:-len('_QA.xlsx')] + '_qa.json') if a.qa and a.qa.endswith('_QA.xlsx') else a.prefix + '_qa.json'
    if os.path.exists(qj):
        Q = json.load(open(qj)); share = float(D.get('qa_tag_share', 90))
        tagged = [z for z in Q['zones'] if z['tag']]; ok = [z for z in tagged if z['status'] == 'PASS']
        miss = [z for z in tagged if z['status'] != 'PASS']; unexpl = [z for z in miss if not is_expl(z['zone'])]
        pct = 100 * len(ok) / len(tagged) if tagged else 100
        st = 'PASS' if pct >= share else ('WARN' if not unexpl else 'FAIL')
        res('Tagged zones within tolerance', st, f"{len(ok)}/{len(tagged)} ({pct:.0f}%, target {share:g}%)" + (f"; explained: {[z['zone'] for z in miss if is_expl(z['zone'])]}" if miss else '') + (f"; UNEXPLAINED: {[(z['zone'], z['diff']) for z in unexpl]}" if unexpl else ''))
        for L in Q['levels']: res(f"Level total {L['level']}", {'n/a': 'WARN'}.get(L['status'], L['status']), f"model {L['area']} m2 vs drawing {L['drawing']} ({L['diff']}%)" if L['drawing'] else 'no drawing total given (--total)')
        for g in Q['groups']: res(f"Group {g['group']}", g['status'], f"{g['area']} vs {g['drawing']} m2 ({g['diff']:+}%)")
        for d in Q['dims']: res(f"Dimension/level {d['level']}", d['status'], f"model {d['model']} vs drawing {d['drawing']}")
        small = [z['zone'] for z in Q['zones'] if z['area'] < Q['tol']['min_zone']]
        if small: res('Very small zones', 'WARN', ', '.join(small))
    else: res('QA measurements', 'FAIL', f'{qj} missing - run qa_report.py first')
    # --- names / types
    names = [s['zone'] for s in M['spaces']]; dup = [n for n, c in collections.Counter(names).items() if c > 1]
    bad = [n for n in names if '(untagged)' in n.lower() or ',' in n or ';' in n]
    notype = sorted({s['type'] for s in M['spaces'] if s['type'] not in I['zone_types']})
    res('Zone names', 'FAIL' if dup or bad else 'PASS', f"{len(names)} zones" + (f'; duplicates {dup}' if dup else '') + (f'; bad names {bad}' if bad else ''))
    res('Zone types in Excel', 'FAIL' if notype else 'PASS', f'missing: {notype}' if notype else f"{len({s['type'] for s in M['spaces']})} types used")
    # --- predicted DB blocks
    sp = M['spaces']; parent = list(range(len(sp)))
    def f(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    P = [Polygon(s['poly']) for s in sp]
    for i in range(len(sp)):
        for j in range(i + 1, len(sp)):
            if abs(sp[i]['z0'] - sp[j]['z0']) < 1e-3 and abs(sp[i]['h'] - sp[j]['h']) < 1e-3 and P[i].intersection(P[j]).length > 0.05:
                parent[f(i)] = f(j)
    blocks = collections.defaultdict(list)
    for i, s in enumerate(sp): blocks[f(i)].append(s['zone'])
    single = [v[0] for v in blocks.values() if len(v) == 1 and len(sp) > 1]
    res('Predicted DesignBuilder blocks', 'WARN' if single else 'PASS', f'{len(blocks)} blocks' + (f'; single-zone blocks: {single}' if single else ''))
    # --- holes
    holes = len(re.findall(r'FenestrationSurface:Detailed,\n\s*[^,]* HOLE\d*,', idf)); air = sum(1 for s in M['surfaces'] if s['type'] == 'Air')
    need = len(I.get('voids', []))
    st = 'PASS' if (need == 0 and air == 0) or holes > 0 else 'FAIL'
    res('Floor/wall holes', st, f'Voids & openings rows {need}, Air floors {air}, HOLE openings in IDF {holes}' + ('' if st == 'PASS' else ' - run add_openings.py'))
    # --- glass
    used = set(re.findall(r'FenestrationSurface:Detailed,\n\s*[^,]* (GL\w+),', idf)); miss = sorted(used - set(I['glass']))
    res('Glass codes', 'FAIL' if miss else 'PASS', f'missing in Glass types: {miss}' if miss else f'{len(used)} codes used')
    # --- candidates: stairs, tenancy
    C = json.load(open(a.candidates)) if a.candidates and os.path.exists(a.candidates) else []
    codes = {L['name']: L.get('code') for L in M['levels']}
    for c in [c for c in C if c['kind'] == 'stair']:
        has = [s['zone'] for s in sp if codes.get(s['level']) == c['level'] and 'stair' in s['type'].lower()]
        ok = has or any(e in c['evidence'].upper() for e in expl) or f"STAIR {c['level']}" in expl or 'STAIRS' in expl
        res(f"Stair candidate {c['level']}", 'PASS' if ok else 'FAIL', (f'zones {has}' if has else 'explained' if ok else 'no Stair zone and no exclusion: ') + ('' if ok else c['evidence'][:120]))
    adi = len(re.findall(r'\n\s*Adiabatic,', idf)); outd = len(re.findall(r'\n\s*(Outdoors|Ground),', idf))
    bdec = str(D.get('boundary') or 'None').strip().lower()
    if bdec.startswith('none'):
        ten = [c for c in C if c['kind'] == 'tenancy']
        res('Boundary conditions', 'WARN' if ten else 'PASS', f'exterior {outd}, adiabatic {adi}' + ('; tenancy detected but no adiabatic decision recorded' if ten else ''))
    else:
        res('Boundary conditions', 'PASS' if adi > 0 else 'FAIL', f"decision '{D.get('boundary')}': adiabatic {adi}, outdoor/ground {outd}" + ('' if adi else ' - rerun write_idf.py --adiabatic'))
    # --- EnergyPlus
    if a.energyplus:
        import write_idf, io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): r = write_idf.validate(a.idf, a.energyplus)
        res('EnergyPlus 9.4 (design day, ideal loads)', 'PASS' if r and r['completed'] and r['severe'] == 0 else 'FAIL',
            f"severe {r['severe'] if r else '?'}, floor {r['floor_m2'] if r else '?'} m2" + (f"; {r['messages'][:3]}" if r and r['severe'] else ''))
    else: res('EnergyPlus run', 'FAIL', 'pass --energyplus')
    md = ['| Check | Result | Detail |', '|---|---|---|'] + [f'| {c} | {s} | {d} |' for c, s, d in out]
    open(a.prefix + '_check.md', 'w').write('\n'.join(md) + '\n'); print('\n'.join(md))
    nf = sum(s == 'FAIL' for _, s, _ in out); nw = sum(s == 'WARN' for _, s, _ in out)
    print(f'\n{nf} FAIL, {nw} WARN'); print('RESULT:', 'READY' if nf == 0 else 'NOT READY (fix every FAIL and rerun; never show this model)')
    sys.exit(0 if nf == 0 else 1)

if __name__ == '__main__':
    main()
