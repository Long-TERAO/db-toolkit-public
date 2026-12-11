#!/usr/bin/env python3
"""Save DB-written HVAC component elements as reusable patterns (templates/db_hvac_patterns/<type>.xml + index.json).
usage: extract_hvac_patterns.py db_export.xml out_dir [--types "District cooling,Zone exhaust fan,..."] [--source "note"]
Each pattern = the first <HVACComponent type=..> / <HVACZoneComponent type=..> element of that type, verbatim (ISO-8859-15,
CRLF), with its ComponentType code, DB version and the handles it references, so the next project can copy it instead of
asking the user to add the component in DB. Only patterns from the same DB version are safe to insert."""
import sys, re, json, os, argparse

def elem_span(s, start):
    tag = re.match(r'<(\w+)', s[start:]).group(1); depth = 0
    for mm in re.finditer(r'<(/?)%s[ >]' % tag, s[start:]):
        depth += -1 if mm.group(1) else 1
        if depth == 0: return start, start + mm.start() + len(f'</{tag}>')
    raise SystemExit('unbalanced ' + tag)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('xml'); ap.add_argument('out'); ap.add_argument('--types'); ap.add_argument('--source', default='')
    a = ap.parse_args()
    x = open(a.xml, encoding='iso-8859-15', newline='').read()
    ver = re.search(r'<d\w*XML[^>]*version\s*=\s*"([^"]+)"', x)
    ver = ver.group(1) if ver else '?'
    want = [t.strip() for t in a.types.split(',')] if a.types else None
    os.makedirs(a.out, exist_ok=True); idxp = os.path.join(a.out, 'index.json')
    idx = json.load(open(idxp)) if os.path.exists(idxp) else {}
    seen = set()
    for m in re.finditer(r'<(HVACComponent|HVACZoneComponent) type="([^"]+)"', x):
        t = m.group(2)
        if t in seen or (want and t not in want) or t in ('Sub-loop node',): continue
        seen.add(t); s, e = elem_span(x, m.start()); el = x[s:e]
        code = re.search(r'<ComponentType>(\d+)</ComponentType>', el) or re.search(r'"ComponentType">([^<]*)<', el)
        fn = re.sub(r'[^A-Za-z0-9]+', '_', t).strip('_') + '.xml'
        open(os.path.join(a.out, fn), 'w', encoding='iso-8859-15', newline='').write(el)
        idx[t] = {"file": fn, "element": m.group(1), "component_code": code.group(1) if code else None, "db_version": ver,
                  "source": a.source or os.path.basename(a.xml), "handles": sorted(set(re.findall(r'[Hh]andle[^>]*>(-?\d+)<', el)))[:20]}
        print(f'{t:45s} -> {fn}  code {idx[t]["component_code"]}')
    json.dump(idx, open(idxp, 'w'), indent=1)

if __name__ == '__main__': main()
