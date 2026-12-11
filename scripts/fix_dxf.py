#!/usr/bin/env python3
"""Repair LibreDWG DXF defects: MTEXT values with raw line breaks (ezdxf: 'Invalid group code ...') and
POLYLINEs without SEQEND (ezdxf: 'Expected DXF entity SPLINE or SEQEND').

Usage: python3 fix_dxf.py in.dxf [out.dxf]      (default: repair in place)
DXF is read as (group code, value) line pairs; a 'code' line that is not an integer is a broken-off part of the
previous value and is joined back to it. Also reports whether the file has an ENTITIES section with entities
(LibreDWG 0.13 drops the model space of some AutoCAD 2010 (AC1024) files: only BLOCKS survive).
Exit code 2 = no model-space entities.
"""
import re, sys
src = sys.argv[1]; dst = sys.argv[2] if len(sys.argv) > 2 else src
raw = open(src, 'rb').read(); nl = b'\r\n' if b'\r\n' in raw[:4000] else b'\n'
L = raw.split(nl); out = []; i = 0; n = 0; isint = re.compile(rb'^\s*-?\d+\s*$')
while i < len(L) - 1:
    code, val = L[i], L[i + 1]; i += 2
    while i < len(L) and L[i] and not isint.match(L[i]):
        val += b' ' + L[i]; i += 1; n += 1
    out += [code, val]
# 2) POLYLINE/INSERT-with-attribs sequences cut short: insert the missing SEQEND before the next non-VERTEX entity
fixed = []; inseq = False; m = 0
for k in range(0, len(out) - 1, 2):
    c, v = out[k].strip(), out[k + 1].strip()
    if c == b'0':
        if inseq and v not in (b'VERTEX', b'SEQEND'):
            fixed += [b'  0', b'SEQEND']; m += 1; inseq = False
        if v == b'POLYLINE': inseq = True
        elif v == b'SEQEND': inseq = False
    fixed += [out[k], out[k + 1]]
out = fixed
open(dst, 'wb').write(nl.join(out) + nl)
ents = 0; in_ent = False
for k in range(0, len(out) - 1, 2):
    c, v = out[k].strip(), out[k + 1].strip()
    if c == b'2' and v == b'ENTITIES': in_ent = True
    elif c == b'0' and v == b'ENDSEC' and in_ent: break
    elif c == b'0' and in_ent: ents += 1
print(f'fix_dxf: joined {n} broken lines; added {m} missing SEQEND; model-space entities: {ents}')
if ents == 0:
    print('WARNING: no ENTITIES in DXF - the converter lost the model space. Try another DWG of the same plan '
          '(e.g. the xref/base layout), or ask for an AutoCAD 2018 DWG / DXF export.'); sys.exit(2)
