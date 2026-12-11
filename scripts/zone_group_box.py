#!/usr/bin/env python3
"""Check / reset the size of HVAC zone-group boxes in a DesignBuilder XML (dbXML / dsbXML).

Why (Project E, 11 Dec 2026): the "Sale" zone group was stored 450 x 594 (resized by hand in DB) while every
other group was the default 450 x 400. After an XML round trip DB lost exactly the 5 connections drawn to that box
(CHW to the fan-coil coil, OU-1 refrigerant line, 2 PAU ducts) -> "Component disconnected" before simulation.
After the user reconnected, DB saved the box at 400 and redrew those lines. Keep every box at the default before
delivering an XML. NOTE: whether resetting the number alone (without DB redrawing the lines) is enough has not
been confirmed yet - if DB still reports a disconnection, reconnect in DB and re-export.

Usage:
  python3 zone_group_box.py model.xml                     # report every zone group box, exit 1 if any is non-default
  python3 zone_group_box.py model.xml --fix out.xml       # write a copy with every box reset to 450 x 400
  python3 zone_group_box.py model.xml --fix out.xml --width 450 --height 400
Only the Width/Height that directly follow <ValidZoneGroup> are touched (the group box); unit icons are not.
Encoding (ISO-8859-15) and CRLF line endings are preserved byte for byte.
"""
import re, sys, argparse

PAT = re.compile(r'(<ValidZoneGroup>\d</ValidZoneGroup>\s*<Width>)([^<]*)(</Width>\s*<Height>)([^<]*)(</Height>)')


def group_titles(text):
    """Return (match, building index, group title) for every zone-group box."""
    ends = [m.end() for m in re.finditer(r'</Building>', text)]
    out = []
    for m in PAT.finditer(text):
        z0 = text.find('<ZoneGroupAttributes>', m.end())
        z1 = text.find('</ZoneGroupAttributes>', z0)
        t = re.search(r'<Attribute name="Title">([^<]*)</Attribute>', text[z0:z1]) if z0 > 0 else None
        b = sum(1 for e in ends if e < m.start())
        out.append((m, b, t.group(1) if t else '?'))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('xml')
    ap.add_argument('--fix', metavar='OUT')
    ap.add_argument('--width', default='450')
    ap.add_argument('--height', default='400')
    a = ap.parse_args()
    raw = open(a.xml, 'rb').read()
    text = raw.decode('latin-1')
    rows = group_titles(text)
    bad = 0
    for m, b, t in rows:
        w, h = float(m.group(2)), float(m.group(4))
        ok = abs(w - float(a.width)) < 1e-6 and abs(h - float(a.height)) < 1e-6
        bad += not ok
        print(f"building {b + 1}  zone group '{t}': {m.group(2)} x {m.group(4)}  {'OK' if ok else 'NON-DEFAULT'}")
    if not rows:
        print('no HVAC zone groups found')
    if a.fix:
        w = f'{float(a.width):.4f}'; h = f'{float(a.height):.4f}'
        new = PAT.sub(lambda m: m.group(1) + w + m.group(3) + h + m.group(5), text)
        assert new.count('\n') == text.count('\n')
        open(a.fix, 'wb').write(new.encode('latin-1'))
        print(f'wrote {a.fix}: {bad} box(es) reset to {w} x {h}')
        if bad:
            print('Ask the user to check the HVAC diagram of these groups after import (connections drawn to them).')
        return 0
    print('RESULT: OK' if bad == 0 else f'RESULT: {bad} NON-DEFAULT box(es) - run with --fix, or have the user reset in DB')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
