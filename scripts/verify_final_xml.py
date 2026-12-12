"""Gate for a final dbXML before it goes to the user (Project B lessons, 27 Nov 2026). Every check reads the XML back - nothing
is assumed from what a script printed. Prints PASS/FAIL per check and RESULT: OK only when all pass.
usage: python3 verify_final_xml.py final.xml [--source CL.xml] [--mult "L5=9,L17=3,L18=2"] [--building "Project B Proposed"]
                                   [--block-prefix "Project B Office Tower - "]"""
import re, sys, argparse, html, xml.etree.ElementTree as ET
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from zone_case import title as tcase
ap = argparse.ArgumentParser(); ap.add_argument('xml'); ap.add_argument('--source'); ap.add_argument('--mult', default='')
ap.add_argument('--building'); ap.add_argument('--block-prefix', default=None)
ap.add_argument('--no-blocks-ok', action='store_true', help='project has no component blocks (Project A v7)')
ap.add_argument('--no-virtual-ok', action='store_true', help='project has no virtual partitions')
ap.add_argument('--own-constructions', action='store_true', help='project construction set added by add_constructions.py: check ids exist instead of = source')
ap.add_argument('--acr', default='', help='project acronyms kept upper case, e.g. PB,MSB,QC')
a = ap.parse_args()
x = open(a.xml, encoding='iso-8859-15', newline='').read(); R = []
def res(name, ok, detail=''): R.append(ok); print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
try: ET.parse(a.xml); res('well-formed XML', True)
except Exception as e: res('well-formed XML', False, str(e)[:120])
res('dbXML header (not gbXML)', x.lstrip().startswith('<?xml') and ('<dbXML' in x[:400] or '<dsbXML' in x[:400]))  # DB 7.3.1 writes <dsbXML
res('CRLF only', x.count('\n') == x.count('\r\n'), f"bare LF {x.count(chr(10)) - x.count(chr(13) + chr(10))}")
vc = re.findall(r'<Attribute (?:key|name)="VersionCreated">([^<]*)<', x); res('VersionCreated set', bool(vc and vc[0]), str(vc[:1]))
# building attribute list = the depth-4 <Attributes> right before </Building>
ms = [m for m in re.finditer(r'\r?\n\t\t\t\t<Attributes>(.*?)\r?\n\t\t\t\t</Attributes>', x, re.S) if re.match(r'\s*</Building>', x[m.end():m.end() + 40])]
B = dict(re.findall(r'<Attribute key="([^"]+)">([^<]*)<', ms[-1].group(1))) if ms else {}
bh = re.search(r'<Building [^>]*>\s*<ObjectIDs handle="(\d+)"', x).group(1)
mode = B.get('DataOptionTemplateId'); res('ASHRAE 90.1 data mode (DataOptionTemplateId 5)', mode == '5', f'= {mode}')
if a.building: res('building title', B.get('Title') == a.building, repr(B.get('Title')))
if a.source:
    s = open(a.source, encoding='iso-8859-15', newline='').read()
    ms2 = [m for m in re.finditer(r'\r?\n\t\t\t\t<Attributes>(.*?)\r?\n\t\t\t\t</Attributes>', s, re.S) if re.match(r'\s*</Building>', s[m.end():m.end() + 40])]
    S = dict(re.findall(r'<Attribute key="([^"]+)">([^<]*)<', ms2[-1].group(1)))
    keys = [k for k in S if k.endswith('Constr')] + ['ConstructionTemplateId', 'InfiltrationValue']
    if a.own_constructions:
        ti = x.find('<Table name="Constructions"'); cids = set(re.findall(r'<Row>#(\d+) #', x[ti:x.find('</Table>', ti)]))
        ti = x.find('<Table name="ConstructionTemplates"'); tids = set(re.findall(r'<Row>#(\d+) #', x[ti:x.find('</Table>', ti)]))
        bad = [k for k in keys if k.endswith('Constr') and B.get(k) and B.get(k) not in cids] + ([] if B.get('ConstructionTemplateId') in tids else ['ConstructionTemplateId'])
        used = set(re.findall(r'<Attribute key="\w*Constr">(\d+)<', x)); bad += ['surface->%s' % u for u in used - cids]
        res('own construction set: every id exists', not bad, f'missing: {bad[:6]}')
    else:
        bad = [k for k in keys if B.get(k) != S.get(k)]
        res('building construction data = source', not bad, f'{len(keys)} keys; differ: {bad[:6]}')
    # construction data must not sit on any other depth-4 list (assembly-library items)
    stray = [m for m in re.finditer(r'\r?\n\t\t\t\t<Attributes>(.*?)\r?\n\t\t\t\t</Attributes>', x, re.S) if 'WallConstr' in m.group(1) and m.start() != ms[-1].start()]
    res('no construction data on library items', not stray, f'{len(stray)} stray lists')
# component blocks (building level, after </BuildingBlocks>)
ELEM = {'1-Standard': 'Normal', '2-Ground': 'Ground', '3-Adiabatic': 'Adiabatic', '5-Solar Collector': 'Solar collector'}
i = x.find('<ComponentBlocks>', x.index('</BuildingBlocks>')); C = x[i:x.find('</ComponentBlocks>', i)]
bad = []; n = 0
for el, b in re.findall(r'<ComponentBlock type="([^"]*)">(.*?)</ComponentBlock>', C, re.S):
    n += 1; A = b[b.rfind('<Attributes>'):]
    t = re.findall(r'key="Title">([^<]*)<', A)[0]; T = re.findall(r'key="ComponentBlockType">([^<]*)<', A)
    surf = set(re.findall(r'ComponentBlockType">([^<]*)<', b)); hs = set(re.findall(r'<ObjectIDs handle="\d+" buildingHandle="(-?\d+)"', b))
    if not T or ELEM.get(T[0]) != el or len(surf) != 1 or hs != {bh}: bad.append((t[:30], el, T, surf, hs))
    if el == 'Solar collector':   # PV plate: PV settings present, sits on a roof (z0 = some zone roof height checked below)
        if 'SolarCollectorType">2-Photovoltaic' not in A: bad.append((t[:30], 'no PV type'))
res('component blocks: element type = ComponentBlockType, one type per block, buildingHandle', not bad and (n > 0 or a.no_blocks_ok), f'{n} blocks; bad {bad[:3]}')
# zones
Z = []
for zm in re.finditer(r'<Zone parentZoneHandle="(\d+)"', x):
    seg = x[zm.start():x.find('</Zone>', zm.start())]
    t = re.findall(r'<Attribute key="Title">([^<]*)</Attribute>', seg)
    zt = re.findall(r'<Attribute key="ZoneType">([^<]*)<', seg)
    on = re.findall(r'<Attribute key="(?:HeatingOn|ActiveCoolingOn)">([^<]*)<', seg)
    Z.append((zm.group(1), html.unescape(t[-1]) if t else '', zt[-1] if zt else None, '1' in on))
names = [z[1] for z in Z if not z[1].startswith('Unnamed')]
res('zone names ASCII, no #', all(n_.isascii() and '#' not in n_ for n_ in names))
import zone_case as _zc; _zc.ACR |= {a_.strip().upper() for a_ in a.acr.split(',') if a_.strip()}
res('zone names title case (user rule)', all(tcase(n_) == n_ for n_ in names), str([n_ for n_ in names if tcase(n_) != n_][:5]))
okz = {'1-Conditioned', '2-Unconditioned', '5-Semiheated'} if mode == '5' else {'1-Standard', '2-Semi-exterior unconditioned', '3-Cavity', '4-Plenum'}
badz = [z[1] for z in Z if z[2] and z[2] not in okz]
res('ZoneType values fit the data mode', not badz, f'{len(badz)} bad, e.g. {badz[:3]}')
# blocks: titles + multipliers
bb = x.index('<BuildingBlocks>'); be = x.index('</BuildingBlocks>')
st = [m.start() + bb for m in re.finditer(r'<BuildingBlock ', x[bb:be])] + [be]; blk = {}
for p_, q_ in zip(st[:-1], st[1:]):
    seg = x[p_:q_]; zi = seg.rfind('</Zones>')
    if zi < 0: continue
    t = re.findall(r'<Attribute key="Title">([^<]*)<', seg[zi:])[:1]; mu = re.findall(r'key="ZoneMultiplier">([^<]*)<', seg[zi:])
    z1 = re.search(r'<Zone parentZoneHandle', seg); zs = seg[z1.start():seg.find('</Zone>', z1.start())]
    lv = re.findall(r'<Attribute key="Title">([^<]*)<', zs)[-1].split(' ')[0]
    blk.setdefault(lv, []).append((t[0] if t else '', mu[0] if mu else '1'))
if a.block_prefix: res('block titles', all(t.startswith(a.block_prefix) for v in blk.values() for t, _ in v), str([t for v in blk.values() for t, _ in v if not t.startswith(a.block_prefix)][:4]))
for kv in filter(None, a.mult.split(',')):
    lv, m_ = kv.split('='); got = [mu for _, mu in blk.get(lv, [])]
    res(f'zone multiplier {lv} = {m_}', got and all(g == m_ for g in got), str(got))
# partitions / holes
nv = x.count('<InternalPartition type="Virtual"'); res('virtual partitions present', nv > 0 or a.no_virtual_ok, f'{nv}')
# Project A v7: Hole openings in EXTERIOR walls are intended (open-air car park sides); only interzone walls must not carry holes
wh = len(re.findall(r'<Surface type= "Wall"[^>]*adjacentPartitionHandle="(?!-1")\d+"[^>]*>(?:(?!</Surface>).)*?<Opening type="Hole">', x, re.S))
we = len(re.findall(r'<Surface type= "Wall"[^>]*adjacentPartitionHandle="-1"[^>]*>(?:(?!</Surface>).)*?<Opening type="Hole">', x, re.S))
res('no Hole openings in interzone walls (virtual partitions are partition types)', wh == 0, f'{wh} interzone; {we} exterior walls with holes (open-air, allowed)')
# HVAC
H = x[x.find('<HVACNetwork>'):x.find('</HVACNetwork>')]
if H:
    zh = {z[0] for z in Z}; bz = re.findall(r'<BuildingZoneHandle>(\d+)<', H)
    res('HVAC zone handles exist', all(b_ in zh for b_ in bz), f'{len(bz)} zones in groups')
    groups = re.findall(r'<HVACZoneGroup>.*?</HVACZoneGroup>', H, re.S)
    empty = sum(1 for g in groups if not re.search(r'<BuildingZoneHandle>', g)); res('no empty zone groups', empty == 0, f'{empty} empty of {len(groups)}')
    cond_off = [z[1] for z in Z if z[3] and z[0] not in bz]
    print(f'INFO  conditioned zones not on any HVAC system: {len(cond_off)} {cond_off[:6]}')
print('RESULT:', 'OK' if all(R) else 'FIX THE FAILS ABOVE')
