#!/usr/bin/env python3
"""ASHRAE 90.1-2010 G3.1.2.10 baseline fan power from a design-day sizing run.
usage: appg_fanpower.py eplusout.eio fan.json [--system 3-4|5-8] [--A <bhp>] [--prefix 'SYS4 ']
Systems 3-4 (CV): bhp = CFMs x 0.00094 + A;  Systems 5-8 (VAV): bhp = CFMs x 0.0013 + A;  Pfan = bhp x 746 / motor eff
(motor efficiency of the next motor size up, Table 10.8B enclosed). E+ input: dP = Pfan x total_eff(0.6) / Q.
Writes {fan zone: dP} and fan_detail.json. ID+C: choose the system from the WHOLE base building (mall -> System 7/8)."""
import re, json, sys, argparse
ap = argparse.ArgumentParser(); ap.add_argument('eio'); ap.add_argument('out'); ap.add_argument('--system', default='3-4')
ap.add_argument('--A', type=float, default=0.0); ap.add_argument('--prefix', default='SYS4 ')
a = ap.parse_args(); eio = open(a.eio).read(); out = a.out
K = 0.00094 if a.system == '3-4' else 0.0013
MOT = [(1, .855), (1.5, .865), (2, .865), (3, .895), (5, .895), (7.5, .917), (10, .917), (15, .924), (20, .93)]
res = {}
for z, q in re.findall(r'Fan:(?:ConstantVolume|VariableVolume), %s(.*?) SUPPLY FAN, Design Size Maximum Flow Rate \[m3/s\], ([\d.E+-]+)' % re.escape(a.prefix), eio):
    q = float(q); cfm = q * 2118.88; bhp = cfm * K + a.A
    eff = next(e for hp, e in MOT if hp >= bhp)
    p = bhp * 746 / eff
    res[z] = {'flow_m3s': q, 'bhp': bhp, 'motor_eff': eff, 'P_fan_W': p, 'pressure': round(p * 0.6 / q, 1)}
json.dump({z: v['pressure'] for z, v in res.items()}, open(out, 'w'), indent=1)
json.dump(res, open(out.replace('.json', '_detail.json'), 'w'), indent=1)
for z, v in res.items(): print(f"{z:20s} {v['flow_m3s']:.4f} m3/s  {v['P_fan_W']:.0f} W  dP {v['pressure']} Pa")
print('total', round(sum(v['P_fan_W'] for v in res.values())), 'W')
