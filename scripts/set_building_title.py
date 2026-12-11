"""Set the building title (depth-4 Attributes right before </Building>, as names_xml.py) without touching block titles.
usage: python3 set_building_title.py in.xml out.xml "Project A Proposed" """
import re, sys
x = open(sys.argv[1], encoding='iso-8859-15', newline='').read(); BT = sys.argv[3]
ms = [m for m in re.finditer(r'\r?\n\t\t\t\t<Attributes>(.*?)\r?\n\t\t\t\t</Attributes>', x, re.S) if re.match(r'\s*</Building>', x[m.end():m.end() + 40])]
m = ms[-1]; blk = re.sub(r'(<Attribute key="Title">)[^<]*(<)', lambda q: q.group(1) + BT + q.group(2), m.group(1), count=1)
x = x[:m.start(1)] + blk + x[m.end(1):]
open(sys.argv[2], 'w', encoding='iso-8859-15', newline='').write(x); print('building title ->', BT)
