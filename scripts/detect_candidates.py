#!/usr/bin/env python3
"""List project-specific modelling cases found in the drawings, so they are asked ONCE before tracing.

Usage: python3 detect_candidates.py qa/<p> --level L1=gf_geom.pkl:gf_info.json [--level L2=...]
                                    [--section s1_info.json] [--section-geom s1_geom.pkl] [--top-level-m 7.2]
Writes qa/<p>_candidates.json and qa/<p>_candidates.md and prints the questions (with team defaults from the
Modelling decisions sheet). Detects:
  * tenancy inside a larger building (LEASE / MALL / TENANT / SHOPFRONT layers or text) -> adiabatic boundary?
  * separate buildings (disconnected wall clusters per level)
  * voids / atria / open-to-below, stairs (layers, blocks, text, tread arrays), lifts
  * open-air areas (car park, walkway, open corridor, canopy, court) and site huts / guard houses
  * levels from section markers (+3.620, FFL +4.50, +3620 / ±0.00 pairs): blocks with own levels, raised roofs
    (markers above the top modelled level) and several ceiling heights on one level
  * missing room tags (names must come from PDFs / furniture)
Heuristics only: every item is a question for the user, not a decision.
"""
import argparse, json, pickle, re, math, os, collections
from shapely.geometry import LineString
from shapely.ops import unary_union

KW = {
 'tenancy':  r'\bLEASE\b|\bMALL\b|\bTENAN|SHOP ?FRONT|SHOPFRONT|\bLANDLORD',
 'void':     r'\bVOID\b|ATRIUM|OPEN TO BELOW|DOUBLE[- ]HEIGHT|THÔNG TẦNG',
 'stair':    r'\bSTAIRS?\b|\bST-\d|STAIRCASE|THANG BỘ|\bESCALATOR',
 'lift':     r'\bLIFT\b|ELEVATOR|THANG MÁY',
 'open_air': r'CAR ?PARK|PARKING|WALKWAY|OPEN CORRIDOR|COVERED WAY|CANOPY|COURTYARD|\bCOURT\b|TERRACE|BALCONY|LOADING BAY',
 'hut':      r'GUARD ?HOUSE|SECURITY (HUT|HOUSE)|\bHUT\b|GATE ?HOUSE|BIN STORE',
}
LAYER_KW = {'tenancy': r'LEASE|TENAN|MALL|EXISTING', 'stair': r'STR|STAIR', 'void': r'VOID|ATRIUM|OPNG', 'open_air': r'PRKG|PARK|CANOPY|ROOF'}
LEVEL_RX = re.compile(r'(?:FFL|SSL|FL|EL\.?|LEVEL[^+\-±\d]{0,12})?\s*([+±])\s?(\d{1,2}[.,]\d{2,3}|\d{3,5})\b')

def seglen(p): return sum(math.dist(a, b) for a, b in zip(p, p[1:]))

def tread_arrays(geom):
    """>=6 parallel equal-length short lines at 230-330 mm spacing (stair treads)"""
    hs = collections.defaultdict(list)
    for l, b, p in geom:
        if len(p) != 2: continue
        (x1, y1), (x2, y2) = p; L = math.dist(p[0], p[1])
        if not 700 < L < 2600: continue
        if abs(y1 - y2) < 2: hs[('H', round(min(x1, x2) / 50), round(L / 50))].append(y1)
        elif abs(x1 - x2) < 2: hs[('V', round(min(y1, y2) / 50), round(L / 50))].append(x1)
    out = []
    for k, vs in hs.items():
        vs = sorted(set(round(v) for v in vs)); run = [vs[0]] if vs else []
        for v in vs[1:]:
            if 230 <= v - run[-1] <= 330: run.append(v)
            else:
                if len(run) >= 6: out.append((k, run))
                run = [v]
        if len(run) >= 6: out.append((k, run))
    return out

def clusters(geom, min_len=1000, gap=600):
    segs = [LineString(p) for l, b, p in geom if len(p) >= 2 and seglen(p) >= min_len and not re.search(r'DIM|ANNO|GRID|TEXT|#H', l, re.I)]
    if not segs: return []
    u = unary_union([s.buffer(gap / 2) for s in segs])
    parts = [g for g in getattr(u, 'geoms', [u]) if g.convex_hull.area > 20e6]
    return sorted(parts, key=lambda g: -g.area)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('prefix')
    ap.add_argument('--level', action='append', default=[], help='CODE=geom.pkl:info.json')
    ap.add_argument('--section', action='append', default=[]); ap.add_argument('--section-geom', action='append', default=[])
    ap.add_argument('--top-level-m', type=float, help='top of the highest modelled zone (m) - markers above = raised roof?')
    ap.add_argument('--xlsx', help='input workbook (team defaults from the Modelling decisions sheet)')
    a = ap.parse_args()
    dflt = {}
    if a.xlsx:
        import sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from add_decisions_sheet import read_decisions; dflt = read_decisions(a.xlsx)
    C = []
    def cand(kind, level, evidence, question, default, where=None):
        C.append(dict(kind=kind, level=level, evidence=evidence[:400], question=question, default=default, where=where))
    for spec in a.level:
        code, files = spec.split('=', 1); gpk, inf = files.split(':')
        G = pickle.load(open(gpk, 'rb')); I = json.load(open(inf))
        texts = I.get('texts', []); layers = collections.Counter(l for l, b, p in G)
        blocks = collections.Counter(b for l, b, p in G if b)
        hits = collections.defaultdict(list)
        for t in texts + [dict(text=t['text'], x=t['x'], y=t['y'], layer='TAG') for t in I.get('tags', [])]:
            for k, rx in KW.items():
                if re.search(rx, t['text'] or '', re.I): hits[k].append(f"text '{t['text'][:40]}' @({t['x']:.0f},{t['y']:.0f})")
        for k, rx in LAYER_KW.items():
            for l in layers:
                if re.search(rx, l, re.I): hits[k].append(f'layer {l} ({layers[l]} items)')
        for bname in blocks:
            for k in ('stair', 'lift'):
                if re.search(KW[k], bname, re.I): hits[k].append(f'block {bname}')
        tr = tread_arrays(G)
        for k, run in tr: hits['stair'].append(f"{len(run)} parallel treads ({k[0]}) from {run[0]} to {run[-1]} mm")
        if hits['tenancy']:
            cand('tenancy', code, '; '.join(hits['tenancy'][:6]), 'Tenancy inside a larger (conditioned) building: which boundary surfaces are adiabatic?',
                 dflt.get('boundary', 'None (all exterior)'))
        if hits['void']: cand('void', code, '; '.join(hits['void'][:6]), 'Voids/atria: one zone per level with floor HOLEs? Raised roof on top?', dflt.get('atrium', 'One zone per level + holes'))
        if hits['stair']: cand('stair', code, '; '.join(hits['stair'][:6]), 'Stairs found: each its own zone (open stair with virtual partitions)? External stairs excluded?', dflt.get('stairs', 'Own zones'))
        if hits['lift']: cand('lift', code, '; '.join(hits['lift'][:6]), 'Lift shafts as own unconditioned zones?', 'Own zones (Lift shaft type)')
        if hits['open_air']: cand('open_air', code, '; '.join(hits['open_air'][:6]), 'Open-air areas: zones with wall holes / exclude / shading?', dflt.get('open_air', 'Zones with wall holes'))
        if hits['hut']: cand('hut', code, '; '.join(hits['hut'][:6]), 'Site huts / guard houses: exclude?', dflt.get('huts', 'Excluded'))
        cl = clusters(G)
        if len(cl) > 1:
            cand('buildings', code, '; '.join(f"cluster {i+1}: bbox {[round(v) for v in g.bounds]}, ~{g.convex_hull.area/1e6:.0f} m2" for i, g in enumerate(cl[:6])),
                 'Several separate wall clusters: which buildings/blocks to model?', 'Main building only; huts excluded')
        if not I.get('tags'):
            cand('no_tags', code, f"0 room tags; texts on plan: {[t['text'][:20] for t in texts][:12]}",
                 'No room tags in the DWG: take names from PDF prints / area schedules, and name unlabelled rooms from furniture (flagged)?',
                 dflt.get('names_inferred', 'Name from furniture, flag as inferred'))
        # ceiling / level markers on plans (+3320 next to ±0.00)
        mk = sorted({m.group(2) for t in texts for m in LEVEL_RX.finditer(t['text'] or '') if m.group(1) == '+'})
        if len(mk) > 1: cand('ceilings', code, 'level/ceiling markers on plan: ' + ', '.join(mk), 'Several ceiling heights on this level: uniform zone height or per-zone heights?', dflt.get('zone_height', 'Floor-to-floor'))
    # sections
    for inf in a.section:
        I = json.load(open(inf)); vals = []
        for t in I.get('texts', []):
            for m in LEVEL_RX.finditer(t['text'] or ''):
                v = m.group(2).replace(',', '.'); v = float(v) if '.' in v else float(v) / 1000
                vals.append((round(v, 3), t['text'][:30]))
        lv = sorted(set(v for v, _ in vals))
        if lv:
            cand('section_levels', os.path.basename(inf), 'section level markers (m): ' + ', '.join(f'{v:g}' for v in lv),
                 'Use these exact levels per block (no rounding)? Any block with its own floor levels?', dflt.get('levels', 'Exact values per block'))
            if a.top_level_m and any(v > a.top_level_m + 0.3 for v in lv):
                cand('raised_roof', os.path.basename(inf), 'markers above top modelled level: ' + ', '.join(f'{v:g}' for v in lv if v > a.top_level_m + 0.3),
                     'Raised roof / clerestory: model as a separate zone on top with floor HOLE?', dflt.get('raised_roof', 'Separate zone on top'))
    os.makedirs(os.path.dirname(a.prefix) or '.', exist_ok=True)
    json.dump(C, open(a.prefix + '_candidates.json', 'w'), indent=1, ensure_ascii=False)
    md = ['# Candidates to settle before tracing', '', '| # | Kind | Level | Question | Default (team or recorded) | Evidence |', '|---|---|---|---|---|---|']
    md += [f"| {i+1} | {c['kind']} | {c['level']} | {c['question']} | {c['default']} | {c['evidence'][:160]} |" for i, c in enumerate(C)]
    open(a.prefix + '_candidates.md', 'w').write('\n'.join(md) + '\n')
    print('\n'.join(md)); print(f'\n{len(C)} candidates -> ask them in ONE AskUserQuestion round, record answers in Modelling decisions column D')

if __name__ == '__main__':
    main()
