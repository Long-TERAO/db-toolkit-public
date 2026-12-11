#!/usr/bin/env python3
"""Extract everything needed for zoning from a plan or elevation DXF (Revit/AutoCAD export).

Usage: python3 dxf_extract.py drawing.dxf out_prefix [--skip-layers L1,L2]

Writes:
  out_prefix_geom.pkl   list of (layer, block_name, [(x,y),...]) polylines (lines, arcs, polylines, hatch boundaries
                        flattened through all nested blocks; hatch layers get suffix '#H')
  out_prefix_info.json  {texts:[{layer,text,x,y,h}], grids:[{label,x,y}], tags:[{text,area,x,y,anchor}],
                         panels:[{layer,block,xmin,xmax,ymin,ymax}], extents:[xmin,ymin,xmax,ymax]}
Notes:
  * Room tags: MTEXT/TEXT on layers containing 'AREA-IDEN' or 'ROOM' are clustered into tags; a leader
    (lines on the tag layer) ending in a small circle gives the anchor point inside small rooms.
  * panels: block instances whose name matches curtain-wall / door / mullion / frame / canopy keywords,
    with their bounding box (used for glazing and shading takeoff).
"""
import sys, re, json, pickle, math, argparse
from ezdxf import recover, bbox

PANEL_PAT = re.compile(r'Vision Panel|Spandrel|System Panel|CurtainPanel|Door|DR_Swing|Mullion|Feature Frame|Canopy|Roofs? \d|Window', re.I)
SKIP_DEFAULT = {'G-ANNO-DIMS', 'A-ANNO-DIMS', 'S-GRID-IDEN', 'A-DETL-GENF'}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('dxf'); ap.add_argument('out')
    ap.add_argument('--skip-layers', default='', help='comma list of INSERT layers to ignore (xrefs: furniture, landscape)')
    ap.add_argument('--skip-substr', default='', help='comma list of substrings: nested INSERTs/entities on matching layers are ignored (e.g. Furniture,LANDSCAPE)')
    a = ap.parse_args()
    skip = SKIP_DEFAULT | set(filter(None, a.skip_layers.split(',')))
    subs = [x.upper() for x in a.skip_substr.split(',') if x]
    doc, aud = recover.readfile(a.dxf); msp = doc.modelspace()
    geom, texts, panels = [], [], []

    def add_text(e, lay):
        try:
            t = e.plain_text() if e.dxftype() == 'MTEXT' else e.dxf.text
            p = e.dxf.insert
            h = e.dxf.get('char_height', None) or e.dxf.get('height', 0)
            texts.append(dict(layer=lay, text=t.strip(), x=p.x, y=p.y, h=h))
        except Exception:
            pass

    def walk(ents, pl=None, bn='', depth=0):
        for e in ents:
            t = e.dxftype(); lay = e.dxf.layer
            if lay == '0' and pl: lay = pl
            if subs and any(x in lay.upper() for x in subs): continue
            if t == 'INSERT':
                if e.dxf.layer in skip: continue
                n = e.dxf.name
                if PANEL_PAT.search(n) and 'rvt' not in n:
                    try:
                        b = bbox.extents(e.virtual_entities())
                        if b.has_data:
                            panels.append(dict(layer=lay, block=n, xmin=b.extmin.x, xmax=b.extmax.x, ymin=b.extmin.y, ymax=b.extmax.y))
                    except Exception: pass
                try: walk(e.virtual_entities(), lay if lay != '0' else pl, n, depth + 1)
                except Exception: pass
            elif t in ('MTEXT', 'TEXT'):
                add_text(e, lay)
            elif t == 'LINE':
                geom.append((lay, bn, [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]))
            elif t == 'LWPOLYLINE':
                pts = [(p[0], p[1]) for p in e.get_points('xy')]
                if e.closed and pts: pts.append(pts[0])
                geom.append((lay, bn, pts))
            elif t in ('ARC', 'CIRCLE', 'POLYLINE', 'SPLINE', 'ELLIPSE'):
                try:
                    pts = []
                    for i, p in enumerate(e.flattening(50)):
                        if i > 400: break                      # huge arcs/splines (site, landscape) blew memory
                        pts.append((p.x, p.y))
                    geom.append((lay, bn, pts))
                except Exception: pass
            elif t == 'HATCH':
                for p in e.paths:
                    try:
                        if hasattr(p, 'vertices'):
                            v = [(q[0], q[1]) for q in p.vertices]; v.append(v[0])
                        else:
                            v = [(ed.start[0], ed.start[1]) for ed in p.edges if hasattr(ed, 'start')]
                        if v: geom.append((lay + '#H', bn, v))
                    except Exception: pass
    walk(msp)

    grids = [dict(label=t['text'], x=t['x'], y=t['y']) for t in texts if 'GRID' in t['layer'].upper()]
    # ---- room tags
    tagl = [t for t in texts if re.search(r'AREA-IDEN|ROOM', t['layer'], re.I) and t['text']]
    used = [False] * len(tagl); tags = []
    for i, t in enumerate(tagl):
        if used[i]: continue
        cl = [t]; used[i] = True; changed = True
        while changed:
            changed = False
            for j, u in enumerate(tagl):
                if used[j]: continue
                if any(abs(u['x'] - c['x']) < 1600 and abs(u['y'] - c['y']) < 1.5 * max(c['h'] or 300, 300) for c in cl):
                    cl.append(u); used[j] = True; changed = True
        cl.sort(key=lambda c: (-round(c['y'] / 50), c['x']))
        # join fragments on the same line (Revit splits accented characters)
        lines = {}
        for c in cl: lines.setdefault(round(c['y'] / 50), []).append(c)
        txt = [''.join(c['text'] for c in sorted(v, key=lambda c: c['x'])) for k, v in sorted(lines.items(), key=lambda kv: -kv[0])]
        area = None
        for s in txt:
            m = re.search(r'([\d.,]+)\s*m²|([\d.,]+)\s*m2', s)
            if m:
                try: area = float((m.group(1) or m.group(2)).replace(',', ''))
                except ValueError: area = None
        cx = sum(c['x'] for c in cl) / len(cl); cy = sum(c['y'] for c in cl) / len(cl)
        tags.append(dict(text=' | '.join(txt), area=area, x=cx, y=cy, anchor=[cx, cy]))
    # leaders: lines on tag layers; dots = small circles on tag layers
    tl = [g for g in geom if re.search(r'AREA-IDEN|ROOM', g[0], re.I)]
    dots = [g for g in tl if len(g[2]) >= 3 and max(p[0] for p in g[2]) - min(p[0] for p in g[2]) < 400 and max(p[1] for p in g[2]) - min(p[1] for p in g[2]) < 400]
    segs = [g[2] for g in tl if len(g[2]) == 2]
    for d in dots:
        dc = (sum(p[0] for p in d[2]) / len(d[2]), sum(p[1] for p in d[2]) / len(d[2]))
        # follow leader chain from the dot
        cur = dc; seen = set()
        for _ in range(6):
            nxt = None
            for k, s in enumerate(segs):
                if k in seen: continue
                for a_, b_ in ((s[0], s[1]), (s[1], s[0])):
                    if math.dist(a_, cur) < 120: nxt = b_; seen.add(k); break
                if nxt: break
            if not nxt: break
            cur = nxt
        if cur == dc: continue
        best = min(tags, key=lambda tg: math.dist((tg['x'], tg['y']), cur))
        if math.dist((best['x'], best['y']), cur) < 2500: best['anchor'] = list(dc)
    allx = [p[0] for g in geom for p in g[2]]; ally = [p[1] for g in geom for p in g[2]]
    info = dict(texts=texts, grids=grids, tags=tags, panels=panels, extents=[min(allx), min(ally), max(allx), max(ally)] if allx else None)
    pickle.dump(geom, open(a.out + '_geom.pkl', 'wb'))
    json.dump(info, open(a.out + '_info.json', 'w'), indent=1, ensure_ascii=False)
    import collections
    print('geometry', len(geom), 'texts', len(texts), 'grid labels', len(grids), 'room tags', len(tags), 'panels', len(panels))
    print('layers:', dict(collections.Counter(g[0] for g in geom).most_common(25)))
    for tg in tags: print('TAG', round(tg['x']), round(tg['y']), tg['area'], tg['text'][:70], 'anchor', [round(v) for v in tg['anchor']])

if __name__ == '__main__':
    main()
