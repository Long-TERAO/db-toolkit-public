"""Every level named on a GA sheet title must be modelled, multiplied or inside a component block (Project B lesson: the OT_1017
sheet 'LEVEL 17,19,21 & 18,20' holds two different plans; only the first was read).
usage: python3 sheet_levels_check.py zones.json "<sheet title 1>" "<sheet title 2>" ...  (titles = DWG file names or title blocks)"""
import re, sys, json
Z = json.load(open(sys.argv[1])); cover = {}
for L in Z['levels']:
    c = L['code']
    if not re.match(r'L\d+$', c): continue
    n = int(c[1:]); m = int(L.get('multiplier', 1)); cover[n] = f'{c} (modelled)'
    nm = L.get('name', '')
    for a_ in re.findall(r'L(\d+)', nm.split('(')[-1]) if '(' in nm else []: cover.setdefault(int(a_), f'{c} x{m}')
    b = L.get('block_above')
    if b:
        r = re.search(r'L(\d+)-L(\d+)', b['name'])
        if r:
            for k in range(int(r.group(1)), int(r.group(2)) + 1): cover.setdefault(k, f"block '{b['name']}'")
bad = 0
for title in sys.argv[2:]:
    t = title.upper().split('LEVEL', 1)[-1]
    groups = [g.strip() for g in re.split(r'&', t)]
    print(f'{title}: {len(groups)} plan(s): {groups}')
    for g in groups:
        nums = []
        for p in re.split(r'[,\s]+', g):
            r = re.match(r'(\d+)-(\d+)$', p)
            if r: nums += list(range(int(r.group(1)), int(r.group(2)) + 1))
            elif p.isdigit(): nums.append(int(p))
        miss = [k for k in nums if k not in cover]
        if miss: bad += 1; print(f'   NOT COVERED {miss}')
        own = sorted({cover[k] for k in nums if k in cover}); print(f'   {g} -> {own}')
        if len(groups) > 1 and own and all('block' in o for o in own): print('   WARN: this plan only reaches the model through a block - is it really identical?')
print('RESULT:', 'OK' if not bad else 'levels missing')
