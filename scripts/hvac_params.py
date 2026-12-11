#!/usr/bin/env python3
"""Read and change HVAC parameters in a DesignBuilder XML (dbXML / dsbXML) - values only, never structure.

Learned on Project E (Dec 2026): DB's Detailed HVAC network stores every component, and every zone's copy of a
zone-level component, as an <Attributes> list of <Attribute name="...">value</Attribute> titled by "Title". Changing
values in place (airflows, capacities, pressures, schedules, coil design conditions) imports cleanly; nothing else
(handles, connections, diagram geometry) may be touched. Zone-group copies: a zone-level component appears once per zone
plus once as the group template, so a title can have 2 blocks - all of them are changed.

Usage
  # list components (one line per title: number of blocks); --keys shows the values of matching attributes
  python3 hvac_params.py model.xml list [--building Baseline] [--title "VRF Indoor Unit$"] [--keys "Flow|Capacity"]
  # building-level attributes (key="..."), e.g. HeatingOn / setpoints / ASHRAE901 settings
  python3 hvac_params.py model.xml list --building Proposed --bkeys "Heating|Cooling"
  # change values -> new file (input untouched)
  python3 hvac_params.py model.xml set out.xml --building Proposed \
      --set "STORE:ACCESSORY VRF Indoor Unit DX Cooling Coil::AvailabilitySchedule=10006" \
      --set "re:VRF Indoor Unit$::SupplyAirFlowRateWhenNoCoolingIsNeeded=0" \
      --bset HeatingOn=1 [--fix-box]
  # or a JSON spec: {"Proposed": {"set": {"<title or re:regex>": {"Attr": value}}, "bset": {"HeatingOn": 1}},
  #                  "Baseline": {...}}
  python3 hvac_params.py model.xml set out.xml --spec changes.json

Rules (enforced): the title must exist in that building's HVACNetwork; every attribute must exist exactly once in every
matched block (nothing is added - an attribute DB did not write is not a confirmed setting); --bset keys must already
exist in the building attribute list. After writing: same line count, well-formed, zone-group box check
(zone_group_box.py; --fix-box resets non-default boxes to 450 x 400). Values are written as given (DB writes .437 and
0.437 alike). Encoding (ISO-8859-15) and CRLF are preserved byte for byte.
Units: DB HVAC flows in m3/s, pressures in Pa, capacities in W, temperatures in C, schedules by library Id.
"""
import re, sys, json, argparse, os
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zone_group_box as zgb


def buildings(text):
    """[(title, start, end, attr_block_start, attr_block_end)] for each <Building>...</Building>."""
    out = []
    pos = 0
    while True:
        s = text.find('<Building ', pos)
        if s < 0:
            s = text.find('<Building>', pos)
        if s < 0:
            break
        e = text.find('</Building>', s)
        a1 = text.rfind('</Attributes>', s, e)
        a0 = text.rfind('<Attributes>', s, a1)
        t = re.search(r'<Attribute key="Title">([^<]*)</Attribute>', text[a0:a1])
        out.append((t.group(1) if t else f'building {len(out) + 1}', s, e, a0, a1))
        pos = e + 10
    return out


def pick(blds, name):
    if name is None:
        if len(blds) == 1:
            return blds[0]
        raise SystemExit('several buildings: ' + ', '.join(b[0] for b in blds) + ' - pass --building')
    for b in blds:
        if b[0] == name:
            return b
    if name.isdigit() and 1 <= int(name) <= len(blds):
        return blds[int(name) - 1]
    raise SystemExit(f'building "{name}" not found: ' + ', '.join(b[0] for b in blds))


def network(text, b):
    n0 = text.find('<HVACNetwork>', b[1], b[2])
    n1 = text.find('</HVACNetwork>', b[1], b[2])
    if n0 < 0:
        raise SystemExit(f'building "{b[0]}" has no HVACNetwork (Detailed HVAC)')
    return n0, n1


def blocks(text, n0, n1):
    """(title, a0, a1) for every titled HVAC attribute list in the network."""
    out = []
    for m in re.finditer(r'<Attribute name="Title">([^<]*)</Attribute>', text[n0:n1]):
        i = n0 + m.start()
        a0 = text.rfind('<Attributes>', n0, i)
        a1 = text.find('</Attributes>', i)
        out.append((m.group(1), a0, a1))
    return out


def match(title, pat):
    return re.search(pat[3:], title) is not None if pat.startswith('re:') else title == pat


def cmd_list(text, a):
    blds = buildings(text)
    targets = blds if a.building is None else [pick(blds, a.building)]
    for b in targets:
        print(f'=== {b[0]}')
        if a.bkeys:
            for k, v in re.findall(r'<Attribute key="([^"]*)">([^<]*)<', text[b[3]:b[4]]):
                if re.search(a.bkeys, k):
                    print(f'  [building] {k} = {v}')
        try:
            n0, n1 = network(text, b)
        except SystemExit as e:
            print(' ', e); continue
        seen = {}
        for t, a0, a1 in blocks(text, n0, n1):
            if t == 'UNKNOWN' or (a.title and not re.search(a.title, t)):
                continue
            d = seen.setdefault(t, {'n': 0, 'type': None, 'vals': {}})
            d['n'] += 1
            for k, v in re.findall(r'<Attribute name="([^"]*)">([^<]*)<', text[a0:a1]):
                if k == 'ComponentType' and d['type'] is None:
                    d['type'] = v
                if a.keys and re.search(a.keys, k):
                    d['vals'].setdefault(k, [])
                    if v not in d['vals'][k]:
                        d['vals'][k].append(v)
        for t, d in seen.items():
            print(f'  {t}  [{d["type"] or "-"}]  blocks={d["n"]}')
            for k, vs in d['vals'].items():
                print(f'      {k} = {" | ".join(vs)}')
    return 0


def apply(text, b, sets, bsets, log):
    n0, n1 = network(text, b) if sets else (None, None)
    for pat, vals in sets.items():
        hits = [x for x in blocks(text, n0, n1) if match(x[0], pat)] if sets else []
        if not hits:
            raise SystemExit(f'[{b[0]}] no HVAC component titled "{pat}"')
        # edit from the end so earlier offsets stay valid
        for t, a0, a1 in sorted(hits, key=lambda x: -x[1]):
            blk = text[a0:a1]
            for k, v in vals.items():
                old = re.findall(r'<Attribute name="%s">([^<]*)<' % re.escape(k), blk)
                if len(old) != 1:
                    raise SystemExit(f'[{b[0]}] "{t}": attribute {k} found {len(old)}x (must be exactly 1; nothing is added)')
                blk = re.sub(r'(<Attribute name="%s">)[^<]*(<)' % re.escape(k), lambda m: m.group(1) + str(v) + m.group(2), blk)
                log.append(f'[{b[0]}] {t} :: {k}: {old[0]} -> {v}')
            text = text[:a0] + blk + text[a1:]
            n1 += len(blk) - (a1 - a0)
    if bsets:
        bl = buildings(text)
        b = [x for x in bl if x[0] == b[0]][0]
        blk = text[b[3]:b[4]]
        for k, v in bsets.items():
            old = re.findall(r'<Attribute key="%s">([^<]*)<' % re.escape(k), blk)
            if len(old) != 1:
                raise SystemExit(f'[{b[0]}] building attribute {k} found {len(old)}x (must exist exactly once)')
            blk = re.sub(r'(<Attribute key="%s">)[^<]*(<)' % re.escape(k), lambda m: m.group(1) + str(v) + m.group(2), blk)
            log.append(f'[{b[0]}] building :: {k}: {old[0]} -> {v}')
        text = text[:b[3]] + blk + text[b[4]:]
    return text


def cmd_set(text, a):
    plan = {}
    if a.spec:
        for bname, d in json.load(open(a.spec)).items():
            plan[bname] = (d.get('set', {}), d.get('bset', {}))
    if a.set or a.bset:
        sets = {}
        for s in a.set or []:
            t, kv = s.split('::', 1); k, v = kv.split('=', 1)
            sets.setdefault(t, {})[k] = v
        bsets = dict(x.split('=', 1) for x in (a.bset or []))
        plan[a.building] = (sets, bsets)
    if not plan:
        raise SystemExit('nothing to set')
    orig_lines = text.count('\n')
    log = []
    for bname, (sets, bsets) in plan.items():
        b = pick(buildings(text), bname)
        text = apply(text, b, sets, bsets, log)
    assert text.count('\n') == orig_lines, 'line count changed - structure touched?'
    if a.fix_box:
        text = zgb.PAT.sub(lambda m: m.group(1) + '450.0000' + m.group(3) + '400.0000' + m.group(5), text)
    open(a.out, 'wb').write(text.encode('latin-1'))
    ET.parse(a.out)
    print('\n'.join(log))
    print(f'{len(log)} value(s) changed -> {a.out} (well-formed, line count unchanged)')
    bad = 0
    for m, bi, t in zgb.group_titles(text):
        if (m.group(2), m.group(4)) != ('450.0000', '400.0000'):
            bad += 1
            print(f'WARNING zone group "{t}" (building {bi + 1}) box {m.group(2)} x {m.group(4)} - non-default; '
                  'rerun with --fix-box or reset in DB (connections drawn to it may be lost on import)')
    print('RESULT: OK' if bad == 0 else f'RESULT: {bad} non-default zone-group box(es)')
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('xml')
    sub = ap.add_subparsers(dest='cmd', required=True)
    l = sub.add_parser('list'); l.add_argument('--building'); l.add_argument('--title'); l.add_argument('--keys')
    l.add_argument('--bkeys')
    s = sub.add_parser('set'); s.add_argument('out'); s.add_argument('--building'); s.add_argument('--set', action='append')
    s.add_argument('--bset', action='append'); s.add_argument('--spec'); s.add_argument('--fix-box', action='store_true')
    a = ap.parse_args()
    text = open(a.xml, 'rb').read().decode('latin-1')
    return cmd_list(text, a) if a.cmd == 'list' else cmd_set(text, a)


if __name__ == '__main__':
    sys.exit(main())
