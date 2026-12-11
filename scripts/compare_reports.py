#!/usr/bin/env python3
"""Benchmark two EnergyPlus / DesignBuilder tabular reports input by input (skill rule: reconcile against an earlier model).
usage: compare_reports.py A.htm B.htm [--labels "Old,New"] [--md out.md] [--tol 5]
Reads the HTML tabular report (DesignBuilder 'Results' > html, or EnergyPlus eplustbl.htm) and compares:
  building / conditioned area, end uses by fuel and subcategory, zone summary (lighting W/m2, m2/person, plug W/m2),
  fans (type, pressure, flow, power - CAV vs VAV), average outdoor air in occupied hours, unmet hours, cooling coil loads.
Every difference above --tol % is flagged; the markdown is meant to go straight into the review message."""
import re, sys, html, argparse


def tables(path):
    t = open(path, encoding='latin1').read(); out = {}
    for m in re.finditer(r'<b>([^<]+)</b><br><br>\s*(?:<!--[^>]*-->\s*)?<table[^>]*>(.*?)</table>', t, re.S):
        rows = []
        for r in re.findall(r'<tr>(.*?)</tr>', m.group(2), re.S):
            rows.append([html.unescape(re.sub(r'<[^>]+>', '', c)).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>', r, re.S)])
        out.setdefault(m.group(1).strip(), []).append(rows)
    return out


def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None


def summary(path):
    T = tables(path); S = {}
    for r in T.get('Building Area', [[]])[0][1:]:
        S[f'Area | {r[0]}'] = num(r[1])
    eu = T.get('End Uses', [[]])[0]
    if eu:
        hdr = eu[0]
        for r in eu[1:]:
            for k in range(1, len(r)):
                v = num(r[k])
                if v and 'Water' not in hdr[k]: S[f'End use | {r[0]} | {hdr[k]}'] = v
    sub = T.get('End Uses By Subcategory', [[]])[0]
    if sub:
        hdr = sub[0]; cur = None
        for r in sub[1:]:
            cur = r[0] or cur
            for k in range(2, len(r)):
                v = num(r[k])
                if v and 'Water' not in hdr[k]: S[f'Subcategory | {cur} / {r[1]} | {hdr[k]}'] = v
    zs = T.get('Zone Summary', [[]])[0]
    if zs and 'Lighting' in ' '.join(zs[0]):
        hdr = zs[0]
        for r in zs[1:]:
            for name in ('Area [m2]', 'Lighting [W/m2]', 'People [m2 per person]', 'Plug and Process [W/m2]'):
                if name in hdr and num(r[hdr.index(name)]) is not None: S[f'Zone | {r[0]} | {name}'] = num(r[hdr.index(name)])
    fans = T.get('Fans', [[]])[0]
    if fans:
        hdr = fans[0]
        for r in fans[1:]:
            S[f'Fan | {r[0]} | type'] = r[1]
            for name in ('Delta Pressure [pa]', 'Max Air Flow Rate [m3/s]', 'Rated Electricity Rate [W]'):
                if name in hdr: S[f'Fan | {r[0]} | {name}'] = num(r[hdr.index(name)])
    oa = T.get('Average Outdoor Air During Occupied Hours', [[]])[0]
    if oa:
        hdr = oa[0]
        for r in oa[1:]:
            if 'Mechanical Ventilation [ach]' in hdr: S[f'OA | {r[0]} | mech vent ach (occupied)'] = num(r[hdr.index('Mechanical Ventilation [ach]')])
    for r in T.get('Time Setpoint Not Met', [[]])[0][1:]:
        if r and r[0] == 'Facility': S['Unmet | occupied cooling h'] = num(r[4]); S['Unmet | occupied heating h'] = num(r[3])
    cc = T.get('Cooling Coils', [[]])[0]
    if cc:
        for r in cc[1:]: S[f'Coil | {r[0]} | design load W'] = num(r[2])
    return S


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('a'); ap.add_argument('b'); ap.add_argument('--labels', default='A,B')
    ap.add_argument('--md'); ap.add_argument('--tol', type=float, default=5); x = ap.parse_args()
    la, lb = x.labels.split(','); A, B = summary(x.a), summary(x.b)
    lines = [f'| Item | {la} | {lb} | diff |', '|---|---|---|---|']; flagged = 0
    for k in sorted(set(A) | set(B), key=lambda s: (s.split(' | ')[0], s)):
        va, vb = A.get(k), B.get(k)
        if isinstance(va, str) or isinstance(vb, str):
            d = '' if va == vb else 'DIFFERENT'
        elif va is None or vb is None: d = 'only one'
        else:
            d = '' if max(abs(va), abs(vb)) < 1e-9 else f'{100 * (vb - va) / va:+.0f} %' if va else 'new'
            if va and abs(vb - va) / abs(va) * 100 <= x.tol: d = ''
        if d: flagged += 1
        fmt = lambda v: '' if v is None else (v if isinstance(v, str) else f'{v:,.2f}')
        lines.append(f'| {k} | {fmt(va)} | {fmt(vb)} | {"**" + d + "**" if d else ""} |')
    out = '\n'.join(lines) + f'\n\n{flagged} items differ by more than {x.tol:g} % (or exist in one model only).\n'
    if x.md: open(x.md, 'w').write(out)
    print(out)


if __name__ == '__main__':
    main()
