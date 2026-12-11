import re, sys, collections
import argparse
ap = argparse.ArgumentParser(description='Title DB blocks per building and level. Default = Project A convention (Production/Parking Block - L0x); '
                             'give --building for any other project: "<building> - <level code>"')
ap.add_argument('src'); ap.add_argument('dst'); ap.add_argument('--building')
_a = ap.parse_args(); src, dst = _a.src, _a.dst
x = open(src, encoding='iso-8859-15', newline='').read()
bl = [m.start() for m in re.finditer(r'<BuildingBlock ', x)]
out = []; pos = 0; names = collections.Counter()
for k, b in enumerate(bl):
    e = x.find('</BuildingBlock>', b)
    seg = x[b:e]; titles = []
    for m in re.finditer(r'<Zone [^>]*>', seg):
        ze = seg.find('</Zone>', m.start()); t = re.findall(r'<Attribute key="Title">([^<]*)<', seg[m.start():ze]); titles.append(t[-1] if t else '')
    if not titles: continue
    lv = collections.Counter(t.split()[0] for t in titles).most_common(1)[0][0]
    pb = sum(1 for t in titles if ' PB ' in t); prod = len(titles) - pb
    nm = ('Parking Block' if pb >= prod else 'Production Block') + f' - L0{lv[1:]}'
    if all(t.startswith('L2R ') for t in titles): nm = 'Production Block - L02 Atrium roof'
    if _a.building: nm = f'{_a.building} - {lv}'
    elif pb and prod: nm += ' (incl. ' + ', '.join(sorted(set(re.sub(r' \d+$', '', t.split(' ', 1)[1]).title() for t in titles if ' PB ' not in t))) + ')' if pb >= prod else ''
    names[nm] += 1
    if names[nm] > 1: nm += f' {names[nm]}'
    a_ = seg.rfind('<Attribute key="Title">')
    out.append(x[pos:b + a_]); out.append(f'<Attribute key="Title">{nm}</Attribute>')
    pos = b + seg.find('</Attribute>', a_) + len('</Attribute>')
    print(f'{nm}: {len(titles)} zones')
out.append(x[pos:]); open(dst, 'w', encoding='iso-8859-15', newline='').write(''.join(out))
