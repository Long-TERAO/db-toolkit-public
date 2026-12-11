"""Zone tidy (v11 request):
 1. adjacent zones with the same function become one zone with a generic name (Male WC + Female WC -> WC, car park pieces -> CAR PARK)
    only when the union is a single polygon without holes (DesignBuilder cannot take holes);
 2. numbering left to right (by centroid x, then y) instead of N/E/W: OFFICE N, OFFICE W -> OFFICE 1, OFFICE 2.
usage: python3 zone_tidy.py zones.json  (in place; writes rename_map.json  {"L5": {"OFFICE N": "OFFICE 2", ...}})"""
import json, re, sys
from zone_case import title as _title
import shapely
from shapely.geometry import Polygon
NOMERGE = {'Lobby', 'Void', 'Stair', 'Restaurant'}
NOMERGE_G = {'OFFICE', 'CANTEEN'}   # open-plan pieces already joined by virtual partitions; stairs keep their IDs
GROUPS = [  # (type, regex on name, generic name)
    ('Toilet', r'BATHROOM', 'BATHROOM'), ('Toilet', r'.*', 'WC'),
    ('Car park', r'.*', 'CAR PARK'), (None, r'^BUFFER RM', 'BUFFER RM'), ('Meeting', r'.*', 'MEETING ROOM'),
    (None, r'^SERVICE CORRIDOR', 'SERVICE CORRIDOR'), (None, r'^LIFT SHAFT|^LIFT PIT', None), (None, r'^STORAGE|^STORE\.?$', 'STORAGE'),
    ('Office', r'^OFFICE', 'OFFICE'), ('Canteen', r'.*', 'CANTEEN'), (None, r'^OFFCIE AREA$', 'OFFICE AREA'), (None, r'^FAN ROOM$', 'FAN ROOM'),
]
DIR = re.compile(r'(\s+(N|S|E|W|NE|NW|SE|SW))?(\s+\d+|\s+0\d|-\d+)?$')
def generic(n, t):
    n = n.upper().strip()
    if not n.startswith(('STAIR', 'LIFT')): n = DIR.sub('', n).strip() or n
    for gt, rx, g in GROUPS:
        if (gt is None or gt == t) and re.search(rx, n):
            if g: return g
            break
    if n.startswith('STAIR'): return n
    b = DIR.sub('', n).strip()
    return b or n
def tidy(Z):
    rmap = {}
    for L in Z['levels']:
        code = L['code']; zs = L['zones']
        for z in zs: z['_old'] = [z['name']]; z['_g'] = generic(z['name'], z['type'])
        P = [Polygon(z['polygon']) for z in zs]
        for k, z in enumerate(zs): z['_id'] = k
        failed = set()
        while True:
            best = None
            for i in range(len(zs)):
                if zs[i]['type'] in NOMERGE or zs[i]['_g'] in NOMERGE_G: continue
                for j in range(i + 1, len(zs)):
                    if zs[j]['_g'] != zs[i]['_g'] or zs[j]['type'] != zs[i]['type']: continue
                    if (zs[i]['_id'], zs[j]['_id']) in failed or not P[i].intersects(P[j]): continue
                    sh = P[i].boundary.intersection(P[j].boundary).length
                    if sh < 500: continue
                    if best is None or sh > best[0]: best = (sh, i, j)
            if not best: break
            _, i, j = best
            u = shapely.union(P[i], P[j], grid_size=1)
            if u.geom_type == 'Polygon' and not u.interiors:
                u = shapely.simplify(u, 0.5)   # drop the collinear vertices left on the removed partition
                P[i] = u; zs[i]['polygon'] = [[round(x), round(y)] for x, y in list(u.exterior.coords)[:-1]]
                zs[i]['_old'] += zs[j]['_old']; zs[i]['tag_area'] = None
                del zs[j]; del P[j]
            else: failed.add((zs[i]['_id'], zs[j]['_id']))
        # micro gaps left by merged outlines -> neighbour; then snap shared vertices
        U = shapely.union_all(P)
        for h in [Polygon(h) for g_ in getattr(U, 'geoms', [U]) for h in g_.interiors if Polygon(h).area < 1e6]:
            j = max(range(len(P)), key=lambda k: P[k].buffer(2).intersection(h).area)
            u = shapely.union(P[j], h, grid_size=1)
            if u.geom_type == 'Polygon' and not u.interiors: P[j] = u; zs[j]['polygon'] = [[round(x), round(y)] for x, y in list(u.exterior.coords)[:-1]]
        allv = shapely.MultiPoint([c for p in P for c in p.exterior.coords])
        for k, z in enumerate(zs):
            q = shapely.snap(P[k], allv, 1)
            if q.is_valid and q.geom_type == 'Polygon': P[k] = q; z['polygon'] = [[round(x), round(y)] for x, y in list(q.exterior.coords)[:-1]]
        # numbering left to right
        groups = {}
        for k, z in enumerate(zs): groups.setdefault(z['_g'], []).append(k)
        m = rmap.setdefault(code, {})
        for g, ks in groups.items():
            ks.sort(key=lambda k: (round(P[k].centroid.x / 1000), P[k].centroid.y))
            for n_, k in enumerate(ks, 1):
                new = g if len(ks) == 1 else f'{g} {n_}'
                for o in zs[k]['_old']: m[o] = new
                zs[k]['name'] = new
        for z in zs:
            for k in ('_old', '_g', '_id'): z.pop(k, None)
    # user rule (27 Nov 2026): zone names capitalise only the first letter of each word
    for L in Z['levels']:
        code = L['code']
        for z in L['zones']: z['name'] = _title(f"{code} {z['name']}").split(' ', 1)[1]
        rmap[code] = {o: _title(f"{code} {n}").split(' ', 1)[1] for o, n in rmap.get(code, {}).items()}
    # air boundaries follow the renames
    Z['air_boundaries'] = [[f"{a.split(' ', 1)[0]} {rmap[a.split(' ', 1)[0]].get(a.split(' ', 1)[1], a.split(' ', 1)[1])}" for a in pair] for pair in Z.get('air_boundaries', [])]
    return rmap
if __name__ == '__main__':
    Z = json.load(open(sys.argv[1])); rmap = tidy(Z)
    json.dump(Z, open(sys.argv[1], 'w'), indent=1); json.dump(rmap, open('rename_map.json', 'w'), indent=1)
    for L in Z['levels']:
        print(L['code'], len(L['zones']), sorted(z['name'] for z in L['zones']))
    print('air', Z['air_boundaries'])
