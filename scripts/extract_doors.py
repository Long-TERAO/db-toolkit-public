#!/usr/bin/env python3
"""Door inserts (insert point, rotation, bounding box) from a plan DXF - used to close door openings on the
true wall line when tracing rooms (raster_zones.py --doors-json) and to place glazed external doors (add_openings.py).
usage: extract_doors.py plan.dxf out_doors.json [--layer-prefix A-DOOR]"""
import sys, json, argparse
from ezdxf import recover, bbox
ap = argparse.ArgumentParser(); ap.add_argument('dxf'); ap.add_argument('out'); ap.add_argument('--layer-prefix', default='A-DOOR')
a = ap.parse_args()
doc, _ = recover.readfile(a.dxf); out = []
for e in doc.modelspace().query('INSERT'):
    if not e.dxf.layer.startswith(a.layer_prefix): continue
    try: b = bbox.extents(e.virtual_entities(), fast=True)
    except Exception: continue
    if not b.has_data: continue
    out.append(dict(layer=e.dxf.layer, block=e.dxf.name, x=e.dxf.insert.x, y=e.dxf.insert.y, rot=e.dxf.rotation,
                    bb=[b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y]))
json.dump(out, open(a.out, 'w'))
print(len(out), 'door inserts ->', a.out)
