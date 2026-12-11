"""Per-floor glazing check of an IDF (Project B lesson: L18 facets lost glass and nobody looked). Window-to-wall ratio per level and
facade side; FAIL when a level differs from the median of the tower levels by more than --tol (default 0.05).
usage: python3 facade_check.py model.idf model.json [--levels L3-L24] [--tol 0.05]"""
import re, sys, json, numpy as np, collections, argparse
ap = argparse.ArgumentParser(); ap.add_argument('idf'); ap.add_argument('model'); ap.add_argument('--tol', type=float, default=0.05)
ap.add_argument('--skip', default='B2,L1,L2,L25'); a = ap.parse_args()
t = open(a.idf).read(); walls = {}; fen = collections.defaultdict(float)
for body in re.findall(r'BuildingSurface:Detailed,(.*?);', t, re.S):
    f = [l.split('!')[0].strip().rstrip(',') for l in body.split('\n') if l.strip()]
    if f[1] != 'Wall' or f[4] != 'Outdoors': continue
    nv = int(f[9]); walls[f[0]] = (f[3].split()[0], np.array([float(v) for v in f[10:10 + 3 * nv]]).reshape(-1, 3))
for body in re.findall(r'FenestrationSurface:Detailed,(.*?);', t, re.S):
    f = [l.split('!')[0].strip().rstrip(',') for l in body.split('\n') if l.strip()]
    if 'HOLE' in f[0]: continue
    P = np.array([float(v) for v in f[-12:]]).reshape(4, 3); fen[f[3]] += np.linalg.norm(np.cross(P[1] - P[0], P[3] - P[0]))
def area(P):
    n = np.zeros(3)
    for i in range(len(P)): n += np.cross(P[i], P[(i + 1) % len(P)])
    return np.linalg.norm(n) / 2, n
R = collections.defaultdict(lambda: [0.0, 0.0])
for w, (lv, P) in walls.items():
    A, n = area(P); ang = (np.degrees(np.arctan2(n[0], n[1])) + 360) % 360
    side = 'NESW'[int(((ang + 45) % 360) // 90)]
    R[(lv, side)][0] += A; R[(lv, side)][1] += fen.get(w, 0)
skip = set(a.skip.split(',')); lvls = sorted({k[0] for k in R if k[0] not in skip}, key=lambda s: int(s[1:]) if s[1:].isdigit() else 0)
bad = 0
for side in 'NESW':
    v = {lv: R[(lv, side)][1] / R[(lv, side)][0] for lv in lvls if R[(lv, side)][0] > 1}
    if not v: continue
    med = float(np.median(list(v.values())))
    off = {lv: round(r, 2) for lv, r in v.items() if abs(r - med) > a.tol}; bad += len(off)
    print(f"{side}: median WWR {med:.2f}; " + (f'OUTLIERS {off}' if off else 'all levels within tolerance'))
print('RESULT:', 'OK' if not bad else f'CHECK {bad} level/side outliers (explain each: lobby, plant floor, recess ...)')
