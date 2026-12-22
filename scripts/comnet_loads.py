"""Read COMNET Appendix B (Modeling Data) and print / export the default loads per space type in SI units.
usage: python3 comnet_loads.py COMNET_AppendixB.xlsx [--space REGEX] [--json out.json]
Per space type: receptacle W/m2, occupancy m2/person, sensible + latent W/person, ventilation L/s-m2,
process gas W/m2 (interior gas appliances), process refrigeration W/m2, Appendix C schedule.
'UWBD' (use whole-building default) and 'n.a.' are kept as text. Project A 22 Dec 2026."""
import sys, re, json, argparse
import openpyxl
ap = argparse.ArgumentParser(); ap.add_argument('xlsx'); ap.add_argument('--space', default=''); ap.add_argument('--json')
a = ap.parse_args()
ws = openpyxl.load_workbook(a.xlsx, read_only=True, data_only=True).worksheets[0]
BTU = 0.29307107            # W per Btu/h
FT2 = 0.09290304            # m2 per ft2
def num(v, f=1.0, nd=2):
    return round(v * f, nd) if isinstance(v, (int, float)) else (str(v).strip() if v is not None else None)
out = []
for r in ws.iter_rows(min_row=4, values_only=True):
    n = (r[0] or '').strip()
    if not n or not re.search(a.space, n, re.I) or len(r) < 30: continue
    if all(v is None for v in r[1:]): continue
    out.append(dict(space=re.sub(r'\s*,\s*$', '', re.sub(r'\s+', ' ', n)),
                    receptacle_W_m2=num(r[11]), occ_m2_per_person=num(r[18]),
                    sensible_W_person=num(r[20], BTU, 1), latent_W_person=num(r[21], BTU, 1),
                    vent_L_s_m2=num(r[22], 0.47194745 / FT2, 3),
                    process_gas_W_m2=num(r[26], BTU / FT2), process_refrig_W_m2=num(r[27], 1 / FT2),
                    dhw_W_person=num(r[25], BTU, 1), schedule=num(r[29])))
for o in out:
    print(f"{o['space'][:60]:60s} rec {o['receptacle_W_m2']!s:>6} | occ {o['occ_m2_per_person']!s:>6} m2/p | "
          f"gas {o['process_gas_W_m2']!s:>6} | refr {o['process_refrig_W_m2']!s:>6} W/m2 | {o['schedule']}")
if a.json: json.dump(out, open(a.json, 'w'), indent=1); print('wrote', len(out), 'space types to', a.json)
