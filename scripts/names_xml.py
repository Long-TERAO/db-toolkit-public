"""Building and block names (as the user named them in CL.xml): building 'Project B Proposed', floor blocks 'Project B Office Tower - <level>'
(second block on a level: '... <level> 2'). usage: python3 names_xml.py in.xml out.xml [building title]"""
import re, sys, html
x = open(sys.argv[1], encoding='iso-8859-15', newline='').read(); BT = sys.argv[3] if len(sys.argv) > 3 else 'Project B Proposed'
# building title: depth-4 Attributes right before </Building>
ms = [m for m in re.finditer(r'\r?\n\t\t\t\t<Attributes>(.*?)\r?\n\t\t\t\t</Attributes>', x, re.S) if re.match(r'\s*</Building>', x[m.end():m.end() + 40])]
m = ms[-1]; blk = re.sub(r'(<Attribute key="Title">)[^<]*(<)', lambda q: q.group(1) + BT + q.group(2), m.group(1), count=1)
x = x[:m.start(1)] + blk + x[m.end(1):]
bb = x.index('<BuildingBlocks>'); be = x.index('</BuildingBlocks>')
starts = [mm.start() + bb for mm in re.finditer(r'<BuildingBlock ', x[bb:be])] + [be]
edits = []; seen = {}
for a, b in zip(starts[:-1], starts[1:]):
    seg = x[a:b]; zi = seg.rfind('</Zones>')
    if zi < 0: continue
    z = re.search(r'<Zone parentZoneHandle', seg)
    zs = seg[z.start():seg.find('</Zone>', z.start())]; zt = html.unescape(re.findall(r'<Attribute key="Title">([^<]*)<', zs)[-1])
    lv = zt.split(' ')[0]; seen[lv] = seen.get(lv, 0) + 1
    name = f'Project B Office Tower - {lv}' + ('' if seen[lv] == 1 else f' {seen[lv]}')
    tm = re.search(r'(<Attribute key="Title">)([^<]*)(<)', seg[zi:])
    if tm: edits.append((a + zi + tm.start(2), a + zi + tm.end(2), name))
for s_, e_, n in reversed(edits): x = x[:s_] + n + x[e_:]
open(sys.argv[2], 'w', encoding='iso-8859-15', newline='').write(x)
print('building ->', BT, '| blocks:', ', '.join(n for _, _, n in edits))
