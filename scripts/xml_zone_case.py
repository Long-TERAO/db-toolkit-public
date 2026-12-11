"""Apply zone_case.title() to every zone name in a DB XML (zone titles + the '(Block n, ZONE)' labels of partitions).
usage: python3 xml_zone_case.py in.xml out.xml [--acr=PB,QC]"""
import re, sys, html
from zone_case import title
x = open(sys.argv[1], encoding='iso-8859-15', newline='').read()
names = set()
for zm in re.finditer(r'<Zone parentZoneHandle="\d+"', x):
    seg = x[zm.start():x.find('</Zone>', zm.start())]
    t = re.findall(r'<Attribute key="Title">([^<]*)</Attribute>', seg)
    if t: names.add(t[-1])
import zone_case
for _a in sys.argv[3:]:
    if _a.startswith('--acr='): zone_case.ACR |= set(_a[6:].upper().split(','))   # project acronyms, e.g. --acr=PB,QC,HR
def title_keep(n):
    # names already in mixed case (cased by the zone step) keep their all-caps tokens: they are acronyms the zone step
    # kept on purpose (Project A v8, 9 Dec 2026: 'L2 PB Kitchen' had become 'L2 Pb Kitchen' in DB)
    t = title(n)
    if any(c.islower() for c in n):
        tt, o = t.split(' '), n.split(' ')
        if len(tt) == len(o): return ' '.join(b if (b.isupper() and any(ch.isalpha() for ch in b)) else a for a, b in zip(tt, o))
    return t
mp = {n: html.escape(title_keep(html.unescape(n)), quote=False) for n in names}
n1 = n2 = 0
def r1(m):
    global n1
    v = m.group(1)
    if v in mp: n1 += 1; return f'<Attribute key="Title">{mp[v]}</Attribute>'
    return m.group(0)
x = re.sub(r'<Attribute key="Title">([^<]*)</Attribute>', r1, x)
def r2(m):
    global n2
    v = m.group(2)
    if v in mp: n2 += 1; return f'{m.group(1)}{mp[v]})'
    return m.group(0)
x = re.sub(r'(\(Block \d+, )([^()<]*(?:\([^()<]*\))?[^()<]*)\)', r2, x)
open(sys.argv[2], 'w', encoding='iso-8859-15', newline='').write(x)
print('zones', len(names), 'titles renamed', n1, 'partition labels', n2); print(sorted(mp.values())[:12])
