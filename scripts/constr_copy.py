"""Copy the Construction-tab data (building level) from the user's model export into the final XML and drop the per-surface
construction overrides written by the IDF import, so every surface inherits the user's building-level constructions.
usage: python3 constr_copy.py target.xml source.xml out.xml"""
import re, sys
tgt, src, dst = sys.argv[1:4]
x = open(tgt, encoding='iso-8859-15', newline='').read(); s = open(src, encoding='iso-8859-15', newline='').read()
def bblock(t):
    # the BUILDING's own attribute list = the depth-4 <Attributes> directly before </Building> (assembly-library items have
    # depth-4 lists too, and come first in exports that carry an assembly library)
    ms = [m for m in re.finditer(r'\r?\n\t\t\t\t<Attributes>(.*?)\r?\n\t\t\t\t</Attributes>', t, re.S) if re.match(r'\s*</Building>', t[m.end():m.end() + 40])]
    return ms[-1]
mb = bblock(s); src_attrs = dict(re.findall(r'<Attribute key="([^"]*)">([^<]*)<', mb.group(1)))
KEYS = [k for k in src_attrs if k.endswith('Constr') or k.startswith('Fixed') and k.endswith('Thickness')] + \
       ['ConstructionTemplateId', 'InfiltrationDataLevel', 'InfiltrationValue', 'SealingQuality', 'UKNCMQ50INF']
mt = bblock(x); blk = mt.group(1); ch = []
for k in KEYS:
    if k not in src_attrs: continue
    v = src_attrs[k]; pat = re.compile(r'(<Attribute key="%s">)[^<]*(<)' % re.escape(k))
    if pat.search(blk):
        old = pat.search(blk).group(0); blk = pat.sub(lambda m: m.group(1) + v + m.group(2), blk, count=1)
    else:
        blk += f'\r\n\t\t\t\t\t<Attribute key="{k}">{v}</Attribute>'
    ch.append(f'{k}={v}')
x = x[:mt.start(1)] + blk + x[mt.end(1):]
# per-surface / opening / zone construction overrides (from the IDF import) -> removed (inherit the building level)
bstart = x.find('<BuildingBlocks>'); bend = x.find('</BuildingBlocks>')
seg = x[bstart:bend]
n = len(re.findall(r'[ \t]*<Attribute key="[A-Za-z]*Constr">[^<]*</Attribute>\r?\n', seg))
seg = re.sub(r'[ \t]*<Attribute key="[A-Za-z]*Constr">[^<]*</Attribute>\r?\n', '', seg)
x = x[:bstart] + seg + x[bend:]
open(dst, 'w', encoding='iso-8859-15', newline='').write(x)
print('building construction data:', ', '.join(ch)); print('surface/opening/zone construction overrides removed:', n)
