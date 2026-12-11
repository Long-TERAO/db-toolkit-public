#!/usr/bin/env python3
"""Edit DesignBuilder Detailed HVAC in a DB XML export (never write the HVAC network from scratch).

Workflow (DesignBuilder 7.3):
 1. User: Model options > HVAC = Detailed; load the closest built-in Detailed HVAC template
    (e.g. 'Fan coil unit (4-pipe) with DOAS' or 'CAV ... chilled water'), put every zone in the air loop / zone groups
    roughly as in hvac_spec.json, then File > Export > XML.
 2. Claude:  python3 apply_db_hvac.py export.xml --inspect qa/<p>_hvac_inspect.md
    -> lists every element that carries an <Attributes> block inside HVAC-related sections (tag, Title/Name,
       attribute keys + current values), and the zone-level HVAC attribute keys. Read it, then write edits.json.
 3. Claude:  python3 apply_db_hvac.py export.xml --edits edits.json out.xml   (dry run first with --dry)
    edits.json = [{"select": {"tag": "regex", "title": "regex", "path": "regex on ancestor tags", "has": {"Key": "regex"}},
                   "set": {"Key": "value", ...}, "expect": 1}]
    Every edit must match exactly 'expect' elements (default: at least 1) or the run stops - no silent misses.
    Only existing attribute keys are changed unless "allow_new": true.
 4. User: File > New (same ASHRAE 90.1 setup) > Import model from XML; check the HVAC diagram and a zone's HVAC tab.
DB 7.3 writes both <Attribute key=..> (building/zones/surfaces) and <Attribute name=..> (site, HVAC): both are read and
the existing form is kept. Keeps ISO-8859-15 and CRLF like apply_db_templates.py. Run apply_db_templates.py first, then this script, so the
template step does not overwrite HVAC values.
"""
import argparse, html, json, re, sys, collections

HVAC_RX = re.compile(r'HVAC|Loop|Plant|AirHandling|Coil|Fan|Chiller|District|ZoneGroup|Terminal|Component|Node|Pump|Boiler|Unit', re.I)

def elements(x):
    """yield (start, end_of_attributes_block, tag, ancestors, attrs dict, attr_block_span) for every element that owns an <Attributes> block"""
    stack = []; out = []
    for m in re.finditer(r'<(/?)([A-Za-z_][\w.\-]*)([^>]*?)(/?)>', x):
        close, tag, rest, selfc = m.group(1), m.group(2), m.group(3), m.group(4)
        if tag == 'Attribute' or (close and tag == 'Attributes'): continue
        if close:
            if any(t == tag for t, _ in stack):
                while stack and stack[-1][0] != tag: stack.pop()
                stack.pop()
            continue
        if tag == 'Attributes':
            if not stack: continue
            end = x.find('</Attributes>', m.end())
            blk = x[m.start():end]
            attrs = {k: html.unescape(v) for k, v in re.findall(r'<Attribute (?:key|name)="([^"]+)">([^<]*)</Attribute>', blk)}
            owner = stack[-1]
            out.append(dict(tag=owner[0], head=owner[1], path='/'.join(s[0] for s in stack[:-1]), attrs=attrs, span=(m.start(), end)))
            continue
        if not selfc: stack.append((tag, (tag + rest).strip()))
    return out

def set_attrs(block, attrs, allow_new):
    for k, v in attrs.items():
        rx = re.compile(r'(<Attribute (?:key|name)="%s">)[^<]*(</Attribute>)' % re.escape(k))
        if rx.search(block): block = rx.sub(lambda m: m.group(1) + html.escape(str(v), quote=False) + m.group(2), block, count=1)
        elif allow_new:
            ind = re.search(r'\r?\n(\s*)<Attribute', block); ind = ind.group(1) if ind else '  '
            form = 'name' if '<Attribute name=' in block else 'key'
            block = block.rstrip() + f'\r\n{ind}<Attribute {form}="{k}">{html.escape(str(v), quote=False)}</Attribute>'
        else: raise SystemExit(f'key {k} not present in the selected element (use "allow_new": true only if DB documents it)')
    return block

def title(e): return e['attrs'].get('Title') or e['attrs'].get('Name') or ''

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('xml'); ap.add_argument('out', nargs='?')
    ap.add_argument('--inspect'); ap.add_argument('--edits'); ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    x = open(a.xml, encoding='iso-8859-15', newline='').read(); E = elements(x)
    if a.inspect:
        hv = [e for e in E if HVAC_RX.search(e['tag'] + ' ' + e['path'] + ' ' + e['head'])]
        zone_keys = collections.Counter(k for e in E if e['tag'] == 'Zone' for k in e['attrs'] if HVAC_RX.search(k) or re.search(r'Cool|Heat|FreshAir|Vent|Setpoint|SetPoint|Mech', k))
        L = [f'# HVAC inspection of {a.xml}', '', f'{len(E)} elements with attributes, {len(hv)} HVAC-related', '',
             '## Element types (tag @ path: count)', '']
        for (t, p), n in collections.Counter((e['tag'], e['path'][-80:]) for e in hv).most_common(): L.append(f'- {t} @ {p}: {n}')
        L += ['', '## HVAC elements (title, then all attributes)', '']
        for i, e in enumerate(hv):
            L.append(f"### {i+1}. <{e['head'][:120]}> title='{title(e)}' path={e['path'][-100:]}")
            L.append('    ' + '; '.join(f'{k}={v[:40]}' for k, v in e['attrs'].items()))
        L += ['', '## Zone-level HVAC keys (count of zones)', ''] + [f'- {k}: {n}' for k, n in zone_keys.most_common()]
        open(a.inspect, 'w').write('\n'.join(L) + '\n'); print(f'inspect: {len(hv)} HVAC elements -> {a.inspect}'); return
    if not a.edits or not (a.out or a.dry): raise SystemExit('need --inspect, or --edits with out.xml / --dry')
    edits = json.load(open(a.edits)); merged = {}   # span -> (settings, keys allowed to be new, messages)
    for n, ed in enumerate(edits, 1):
        s = ed.get('select', {})
        hits = [e for e in E if (not s.get('tag') or re.search(s['tag'], e['tag'])) and (not s.get('title') or re.search(s['title'], title(e), re.I))
                and (not s.get('path') or re.search(s['path'], e['path'])) and all(re.search(v, e['attrs'].get(k, '')) for k, v in s.get('has', {}).items())]
        exp = ed.get('expect')
        if (exp is not None and len(hits) != exp) or not hits:
            raise SystemExit(f"edit {n} {s}: matched {len(hits)} elements (expected {exp if exp is not None else '>=1'}) - nothing written")
        for e in hits:
            st, new_ok, msgs = merged.setdefault(e['span'], ({}, set(), []))
            st.update(ed['set'])
            if ed.get('allow_new'): new_ok.update(ed['set'])
            msgs.append(f"edit {n}: <{e['tag']}> '{title(e)}' {ed['set']}")
    changes = sorted(merged.items(), key=lambda kv: -kv[0][0])      # apply from the end: earlier spans stay valid
    for (s0, s1), (st, new_ok, msgs) in changes:
        blk = x[s0:s1]
        blk = set_attrs(blk, {k: v for k, v in st.items() if k not in new_ok}, False)
        blk = set_attrs(blk, {k: v for k, v in st.items() if k in new_ok}, True)
        x = x[:s0] + blk + x[s1:]
    for (s0, s1), (st, new_ok, msgs) in sorted(merged.items()):
        for m in msgs: print(m)
    print(f'{len(changes)} element(s) changed')
    if not a.dry: open(a.out, 'w', encoding='iso-8859-15', newline='').write(x); print('written', a.out)

if __name__ == '__main__':
    main()
