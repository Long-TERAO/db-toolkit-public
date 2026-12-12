#!/usr/bin/env python3
"""Turn heating off in a DB 7.3 dsbXML the safe way (toolkit v7.7, Project F 12 Dec 2026).
usage: heating_off.py in.xml out.xml [--base "PRJF - Office=6024,..."] [--keep-hw]
- Never writes a 0 C heating setpoint (DB: 'Invalid heating setpoint temperatures (setback > setpoint)').
  Project Activity rows (Id >= 10000) with a heating setpoint < 5 C get the setpoint AND setback of their base
  library row back: --base maps template title -> base Id (default: matched by the row's name in the sheet is not
  available here, so pass --base; rows without a base are reported, not changed).
- Every zone HeatingOn 1 -> 0.
- Removes the HW loop (title 'HW Loop' or any HVACLoop that holds a Boiler) and turns every water heating coil that
  referenced it - in components AND in the per-zone <HVACAttributeList> records of zone groups - into an electric
  coil, unconnected (ConnectingPlantLoopHandle -1, Water* 0) with AvailabilitySchedule 7 (Off 24/7).
Checks: no Coil:Heating:Water left, no reference to the removed loop handle."""
import re, sys
a = sys.argv; src, out = a[1], a[2]
base = {}
if '--base' in a:
    for kv in a[a.index('--base') + 1].split(','):
        k, v = kv.rsplit('=', 1); base[k.strip()] = v.strip()
x = open(src, encoding='iso-8859-15', newline='').read()
i = x.find('<Table name="ActivityTemplates"'); j = x.find('</Table>', i); s = x[i:j]
f = [q.strip() for q in re.findall(r'<FieldName>([^<]*)</FieldName>', s)]
H, HB = f.index('HeatingDesignSetPointTemperature'), f.index('HeatingSetBackSetPointTemperature')
rows = {r[1:].split(' #')[0]: r[1:].split(' #') for r in re.findall(r'<Row>(.*?)</Row>', s, re.S)}
def fixrow(m):
    v = m.group(1)[1:].split(' #')
    if int(v[0]) >= 10000 and float(v[H] or 0) < 5:
        b = base.get(v[1])
        if b and b in rows: print('setpoint', v[1], v[H], '->', rows[b][H], '/ setback', rows[b][HB]); v[H] = rows[b][H]; v[HB] = rows[b][HB]
        else: print('WARN no base for', v[1], '- heating setpoint', v[H], 'left (pass --base)')
    return '<Row>#' + ' #'.join(v) + '</Row>'
x = x[:i] + re.sub(r'<Row>(.*?)</Row>', fixrow, s, flags=re.S) + x[j:]
x, n = re.subn(r'(<Attribute key="HeatingOn">)1<', r'\g<1>0<', x); print('zones HeatingOn -> 0:', n)
if '--keep-hw' not in a:
    N0 = x.index('<HVACNetwork>'); N1 = x.index('</HVACNetwork>'); N = x[N0:N1]; hw = None
    for m in re.finditer(r'(\r\n\t*)<HVACLoop [^>]*>', N):
        ind = m.group(1); e = N.find(ind + '</HVACLoop>', m.end()) + len(ind) + 11; L = N[m.start():e]
        t = re.findall(r'<Attribute name="Title">([^<]*)<', L)
        if t[-1:] == ['HW Loop'] or 'type="Boiler' in L or 'name="ComponentType">Boiler' in L:
            hw = re.search(r'<ObjectIDs handle="(\d+)"', L).group(1); N = N[:m.start()] + N[e:]; print('removed loop', t[-1:], hw); break
    def coil(s):
        for k, v in [('ConnectingPlantLoopHandle', '-1'), ('WaterInConnection', '0'), ('WaterOutConnection', '0'), ('WaterInConnected', '0'), ('WaterOutConnected', '0')]:
            s = re.sub(r'(<%s>)[^<]*(<)' % k, r'\g<1>%s\2' % v, s, count=1)
        for k, v in [('Type', '2-Electric'), ('ComponentType', 'Coil:Heating:Electric'), ('AvailabilitySchedule', '7')]:
            s = re.sub(r'(<Attribute name="%s">)[^<]*(<)' % k, r'\g<1>%s\2' % v, s, count=1)
        return s
    if hw: N = re.sub(r'type="Generic heating coil">.*?</Attributes>', lambda m: coil(m.group(0)) if '<ConnectingPlantLoopHandle>%s<' % hw in m.group(0) else m.group(0), N, flags=re.S)
    N = re.sub(r'<HVACAttributeList [^>]*>.*?</HVACAttributeList>', lambda m: coil(m.group(0)) if 'name="ComponentType">Coil:Heating:Water<' in m.group(0) else m.group(0), N, flags=re.S)
    x = x[:N0] + N + x[N1:]
    left = x.count('Coil:Heating:Water'); refs = x.count('>%s<' % hw) if hw else 0
    print('Coil:Heating:Water left:', left, '| refs to removed loop:', refs, '->', 'RESULT: OK' if not left and not refs else 'RESULT: FAIL')
open(out, 'w', encoding='iso-8859-15', newline='').write(x)
