#!/usr/bin/env python3
"""Per-zone equipment / process gain overrides in a DB dsbXML (toolkit v7.7, Project F).
usage: zone_loads_xml.py in.xml loads.json out.xml [--key MiscellaneousValue]
loads.json: {"<DB zone title>": W/m2, ...}. Changes only the zone's own attribute value (in place) and sets
MiscellaneousOn 1. Use it for loads taken from the MEP calculations (machine heat lists, electrical rooms);
keep template loads where the MEP figure is only a sizing allowance (W/m2 rules of thumb include fresh air and margin)."""
import re, sys, json, html
src, lf, out = sys.argv[1:4]; key = sys.argv[sys.argv.index('--key') + 1] if '--key' in sys.argv else 'MiscellaneousValue'
x = open(src, encoding='iso-8859-15', newline='').read(); L = json.load(open(lf)); n = 0
for z, v in L.items():
    i = x.find('<Attribute key="Title">%s</Attribute>' % html.escape(z, quote=False))
    if i < 0: print('FAIL zone not found:', z); continue
    a = x.rfind('<Attributes>', 0, i); b = x.find('</Attributes>', i); seg = x[a:b]
    seg, k = re.subn(r'(<Attribute key="%s">)[^<]*(<)' % key, lambda m: m.group(1) + '%.2f' % v + m.group(2), seg, count=1)
    if key.startswith('Miscellaneous'): seg = re.sub(r'(<Attribute key="MiscellaneousOn">)[^<]*(<)', r'\g<1>1\2', seg, count=1)
    x = x[:a] + seg + x[b:]; n += k
print(f'{n}/{len(L)} zones set'); open(out, 'w', encoding='iso-8859-15', newline='').write(x)
