"""Learn from a user-corrected DesignBuilder export: compare two dbXML files object by object and print EVERY difference -
element attributes (e.g. <ComponentBlock type=...>), Attribute keys/values, child-tag structure - for objects matched by
Title. Use it whenever the user fixes something by hand in DB and re-exports, before writing any rule into a script.
usage: python3 dbxml_diff.py mine.xml user.xml [--kind ComponentBlock|Zone|BuildingBlock|InternalPartition|Building] [--title REGEX]"""
import re, sys, argparse, html
ap = argparse.ArgumentParser(); ap.add_argument('a'); ap.add_argument('b')
ap.add_argument('--kind', default='ComponentBlock'); ap.add_argument('--title', default='.*'); ap.add_argument('--max', type=int, default=40)
a = ap.parse_args()
def objs(path, kind):
    x = open(path, encoding='iso-8859-15', newline='').read()
    if kind == 'Building':
        ms = [m for m in re.finditer(r'\r?\n\t\t\t\t<Attributes>(.*?)\r?\n\t\t\t\t</Attributes>', x, re.S) if re.match(r'\s*</Building>', x[m.end():m.end() + 40])]
        return {'BUILDING': ('<Building>', ms[-1].group(0))}
    out = {}
    for m in re.finditer(r'<%s(\s[^>]*)?>(.*?)</%s>' % (kind, kind), x, re.S):
        body = m.group(2); head = m.group(1) or ''
        tail = body[body.rfind('<Attributes>'):] if kind != 'Zone' else body
        t = re.findall(r'<Attribute key="Title">([^<]*)<', tail)
        t = html.unescape(t[-1] if kind == 'Zone' and t else (t[0] if t else f'#{len(out)}'))
        out[t] = (head.strip(), body)
    return out
def attrs(body): return dict(re.findall(r'<Attribute (?:key|name)="([^"]+)">([^<]*)<', body))
def tags(body): return sorted(set(re.findall(r'<([A-Za-z][A-Za-z0-9]*)[\s>]', body)))
A, B = objs(a.a, a.kind), objs(a.b, a.kind)
rx = re.compile(a.title, re.I); n = 0
for t in sorted(set(A) | set(B)):
    if not rx.search(t): continue
    if t not in A or t not in B: print(f'[{t}] only in', 'mine' if t in A else 'user'); continue
    (ha, ba), (hb, bb) = A[t], B[t]; diffs = []
    if ha != hb: diffs.append(f'element attributes: mine <{a.kind} {ha}>  user <{a.kind} {hb}>')
    da, db = attrs(ba), attrs(bb)
    for k in sorted(set(da) | set(db)):
        if da.get(k) != db.get(k): diffs.append(f'{k}: mine={da.get(k)!r} user={db.get(k)!r}')
    ta, tb = tags(ba), tags(bb)
    if ta != tb: diffs.append(f'child tags only mine {sorted(set(ta) - set(tb))} only user {sorted(set(tb) - set(ta))}')
    if diffs:
        n += 1; print(f'[{t}]'); [print('   ', d) for d in diffs[:a.max]]
print(f'{n} object(s) differ ({a.kind}, {len(A)} mine / {len(B)} user)')
