"""Merge windows that touch end to end on the same wall (same construction, same sill/head): DesignBuilder's IDF
import drops one of each touching pair (Project A v12: 4 of 28 GL01 lost). usage: merge_windows.py model.idf"""
import re, sys
f = sys.argv[1]; t = open(f).read()
pat = re.compile(r'FenestrationSurface:Detailed,\n(.*?);\n', re.S)
W = []
for m in pat.finditer(t):
    fl = [x.split('!')[0].strip().rstrip(',') for x in m.group(1).split('\n')]
    if 'HOLE' in fl[0] or 'IWin' in fl[0] or fl[1] != 'Window': continue
    v = [float(x) for x in fl[9:21]]; P = [v[i:i + 3] for i in range(0, 12, 3)]
    W.append(dict(m=m, fl=fl, P=P, surf=fl[3], con=fl[2], z=(round(min(p[2] for p in P), 3), round(max(p[2] for p in P), 3))))
def ends(w):   # the two distinct plan points (top-left/bottom-right order kept)
    xy = []
    for p in w['P']:
        q = (round(p[0], 3), round(p[1], 3))
        if q not in xy: xy.append(q)
    return xy
groups = {}
for w in W: groups.setdefault((w['surf'], w['con'], w['z']), []).append(w)
drop = set(); repl = {}; n = 0
for k, ws in groups.items():
    if len(ws) < 2: continue
    # order along the wall
    e0 = ends(ws[0]); d = (e0[1][0] - e0[0][0], e0[1][1] - e0[0][1]); L = (d[0] ** 2 + d[1] ** 2) ** .5; d = (d[0] / L, d[1] / L)
    def s(q): return q[0] * d[0] + q[1] * d[1]
    for w in ws: w['s'] = sorted(s(q) for q in ends(w))
    ws.sort(key=lambda w: w['s'][0])
    run = [ws[0]]
    def flush(run):
        global n
        if len(run) < 2: return
        a = run[0]; s0 = a['s'][0]; s1 = max(r['s'][1] for r in run)
        # rebuild the 4 vertices of the first window stretched over s0..s1 (keep its vertex order)
        P = []
        for p in a['P']:
            sp = s((p[0], p[1])); tgt = s0 if abs(sp - a['s'][0]) < abs(sp - a['s'][1]) else s1
            dl = tgt - sp; P.append([p[0] + d[0] * dl, p[1] + d[1] * dl, p[2]])
        fl = list(a['fl']); txt = a['m'].group(0)
        vals = [f'{c:.4f}' for p in P for c in p]
        lines = txt.rstrip('\n').split('\n')
        ind = re.match(r'\s*', lines[10]).group(0)
        vl = [f'{ind}{v},' for v in vals]; vl[-1] = vl[-1][:-1] + ';'
        tail = '\n'.join(vl) + '\n'
        repl[a['m'].start()] = '\n'.join(lines[:10]) + '\n' + tail
        for r in run[1:]: drop.add(r['m'].start())
        n += len(run) - 1
    for w in ws[1:]:
        if abs(w['s'][0] - run[-1]['s'][1]) < 0.005: run.append(w)
        else: flush(run); run = [w]
    flush(run)
out = []; last = 0
for m in pat.finditer(t):
    out.append(t[last:m.start()])
    if m.start() in drop: pass
    elif m.start() in repl: out.append(repl[m.start()])
    else: out.append(m.group(0))
    last = m.end()
out.append(t[last:])
open(f, 'w').write(''.join(out)); print('merged', n, 'touching windows into their neighbours')
