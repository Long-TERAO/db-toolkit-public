#!/usr/bin/env python3
"""ASHRAE 90.1 values for HVAC inputs the drawings do not give (toolkit v7.7, Project F 12 Dec 2026).
User rule: when the MEP data has no value, model the ASHRAE 90.1 value (minimum efficiency / baseline fan power).
usage: ashrae901_defaults.py spec.json [--edits edits.json]
spec.json:
 {"edition": "2010",
  "fans": [{"loop": "AHU 01_02", "flow_m3s": 94.4, "units": 2, "kind": "CV|VAV", "credits_inwc": 0, "return_fan": true,
            "eff": 0.65, "return_pa": 250}],
  "zone_fans": {"title_regex": "(VRF Indoor Unit|Fan Coil Unit|PTAC) Supply Fan$", "eff": 0.7},
  "dx": [{"title_regex": "PTAC DX Cooling Coil$", "seer": 13}, {"title_regex": "LVMSBRM PTAC DX Cooling Coil$", "eer": 11.0, "cap_kw": 66.9, "expect": 2}],
  "vrf": {"title": "VRF Outdoor Unit", "eer": 10.0, "cap_kw": 390},
  "chiller": {"title": "Chiller", "eer": 9.562}}            (or "kw_per_ton" for water-cooled)
Values (90.1-2010 unless noted): air-cooled chiller >=150 t Path A 9.562 EER; split AC <65 kBtu/h 13 SEER, >=65k<135k 11.2 EER,
>=135k<240k 11.0 EER, >=240k<760k 10.0 EER; VRF (90.1-2013 Table 6.8.1-8) >=240k 10.0 EER.
COPnf (fan removed, G3.1.2.1 method): <65k: -0.0076 SEER^2 + 0.3796 SEER; >=65k: 7.84e-8 EER Q + 0.338 EER (Q Btu/h, capped 760k).
Fans G3.1.2.10: CV bhp = 0.00094 cfm + A, VAV 0.0013 cfm + A (A = sum PD x cfm / 4131, credits only with proposed data);
P = bhp x 746 / motor eff of the next motor size (Table 10.8B, 4-pole enclosed); zone units (Systems 1-2, 9-10): 0.3 W/cfm.
E+ total fan efficiency e: PressureRise = P / flow x e. The baseline covers supply + return: return fan gets return_pa, supply the rest."""
import json, sys
MOTOR = [(1, .855), (1.5, .865), (2, .865), (3, .895), (5, .895), (7.5, .917), (10, .917), (15, .924), (20, .930), (25, .936),
         (30, .936), (40, .941), (50, .945), (60, .950), (75, .954), (100, .954), (125, .954), (150, .958), (200, .962), (250, .962)]
def motor(bhp):
    for hp, e in MOTOR:
        if hp >= bhp: return e
    return .962
def copnf(eer=None, seer=None, cap_kw=None):
    if seer: return -0.0076 * seer ** 2 + 0.3796 * seer
    q = min(cap_kw * 3412.14, 760000); return 7.84e-8 * eer * q + 0.338 * eer
S = json.load(open(sys.argv[1])); E = []; rep = []
for f in S.get('fans', []):
    cfm = f['flow_m3s'] * 2118.88 / f.get('units', 1)
    bhp = cfm * (0.00094 if f.get('kind', 'CV') == 'CV' else 0.0013) + f.get('credits_inwc', 0) * cfm / 4131
    P = bhp * 746 / motor(bhp) * f.get('units', 1); w = P / f['flow_m3s']; e = f.get('eff', 0.65)
    tot = w * e; ret = f.get('return_pa', 250) if f.get('return_fan', True) else 0
    rep.append(f"{f['loop']:12s} {f['flow_m3s']:7.2f} m3/s  {P/1000:7.1f} kW  {w:6.0f} W/(m3/s)  supply {tot-ret:5.0f} Pa + return {ret} Pa @ eff {e}")
    E.append({"select": {"tag": "AirHandlingUnitHVACComponent", "title": "^%s AHU Supply Fan$" % f['loop']}, "set": {"PressureRise": str(round(tot - ret)), "FanEfficiency": str(e)}, "expect": 1})
    if ret: E.append({"select": {"tag": "AirHandlingUnitHVACComponent", "title": "^%s AHU Extract Fan$" % f['loop']}, "set": {"PressureRise": str(ret), "FanEfficiency": str(e)}, "expect": 1})
if 'zone_fans' in S:
    z = S['zone_fans']; pr = round(0.3 * 2118.88 * z.get('eff', 0.7))
    rep.append(f"zone fans 0.3 W/cfm = 636 W/(m3/s) -> {pr} Pa @ eff {z.get('eff', 0.7)}")
    E.append({"select": {"tag": ".", "title": z['title_regex'], "has": {"PressureRise": ".*"}}, "set": {"PressureRise": str(pr), "FanEfficiency": str(z.get('eff', 0.7))}})
KEYS = ["RatedCOP", "NormalModeStage1RatedCOP", "NormalModeStage1And2RatedCOP", "DeHumidificationModeStage1RatedCOP", "DeHumidificationModeStage1And2RatedCOP"]
for d in S.get('dx', []):
    c = round(copnf(d.get('eer'), d.get('seer'), d.get('cap_kw')), 3); rep.append(f"DX {d['title_regex']}: COPnf {c}")
    e = {"select": {"tag": ".", "title": d['title_regex'], "has": {"RatedCOP": ".*"}}, "set": {k: str(c) for k in KEYS}}
    if 'expect' in d: e['expect'] = d['expect']
    E.append(e)
if 'vrf' in S:
    v = S['vrf']; c = round(copnf(v['eer'], None, v['cap_kw']), 3); rep.append(f"VRF COPnf {c}")
    E.append({"select": {"tag": ".", "title": "^%s$" % v['title'], "has": {"GrossRatedCoolingCOP": ".*"}}, "set": {"GrossRatedCoolingCOP": str(c)}, "expect": 1})
if 'chiller' in S:
    ch = S['chiller']; c = round(ch['eer'] / 3.41214, 3) if 'eer' in ch else round(3.51685 / ch['kw_per_ton'], 3)
    rep.append(f"Chiller COP {c}")
    E.append({"select": {"tag": ".", "title": "^%s$" % ch['title'], "has": {"ReferenceCOP": ".*"}}, "set": {"ReferenceCOP": str(c), "NominalCOP": str(c)}, "expect": 1})
print('\n'.join(rep))
if '--edits' in sys.argv: json.dump(E, open(sys.argv[sys.argv.index('--edits') + 1], 'w'), indent=1); print('edits ->', sys.argv[sys.argv.index('--edits') + 1], '(apply with apply_db_hvac.py --edits)')
