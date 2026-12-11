#!/usr/bin/env python3
"""Read the HVAC sheet (add_hvac_sheet.py layout) -> hvac_spec.json and check it against model.json.
usage: read_hvac.py input.xlsx model.json hvac_spec.json
Checks (FAIL stops): every zone served exists in model.json; each zone served once by an air loop/zone unit; zone l/s sum =
Supply l/s (+-2 %); schedules filled; Heating source None -> no HW terminals.
WARN: zone (not VOID/PLENUM) without a system, missing fan pressure / cooling kW (DB autosizes), outdoor air 0 on an air loop."""
import sys, json, re, openpyxl

def num(v):
    if v in (None, ""): return None
    m = re.search(r'-?\d+(\.\d+)?', str(v)); return float(m.group()) if m else None

def main(xlsx, model, out):
    ws = openpyxl.load_workbook(xlsx, data_only=True)["HVAC"]
    rows = [[c for c in r] for r in ws.iter_rows(values_only=True)]
    plant = {}; i = 3
    while i < len(rows) and rows[i][0] and not str(rows[i][0]).startswith("Systems"):
        plant[str(rows[i][0]).strip()] = rows[i][1]; i += 1
    while i < len(rows) and not (rows[i][0] == "Unit"): i += 1
    hdr = [str(h) for h in rows[i] if h]; i += 2
    systems = []
    for r in rows[i:]:
        if r[0] and str(r[0]).startswith("Open points"): break
        if not r[0]: continue
        d = dict(zip(hdr, r)); zones = {}
        for part in re.split(r'[;\n]', str(d.get("Zones served (zone=l/s; ...)") or "")):
            if "=" in part: z, q = part.rsplit("=", 1); zones[z.strip()] = num(q)
            elif part.strip(): zones[part.strip()] = None
        systems.append({"unit": d["Unit"], "role": d["Role"], "system": d["System / component"], "terminal": d.get("Terminal"),
                        "zones_ls": zones, "supply_ls": num(d["Supply l/s"]), "outdoor_air_ls": num(d["Outdoor air l/s"]) or 0,
                        "fan_pressure_Pa": num(d["Fan total pressure Pa"]), "fan_motor": d["Fan motor kW / efficiency"],
                        "cooling_total_kW": num(d["Cooling total kW"]), "cooling_sensible_kW": num(d["Cooling sensible kW"]),
                        "heating": d.get("Heating") or "None", "availability": d.get("Availability schedule") or plant.get("Operating (availability) schedule"),
                        "exhaust_ls": num(d["Exhaust/extract l/s"]), "notes": d.get("Notes / source")})
    m = json.load(open(model))
    zs = m.get("spaces") or m.get("zones") or [] if isinstance(m, dict) else m
    names = {(z.get("zone") or z.get("name")): z for z in zs}
    fails, warns, served = [], [], {}
    for s in systems:
        for z, q in s["zones_ls"].items():
            if z not in names: fails.append(f"{s['unit']}: zone '{z}' not in model.json")
            if s["role"] != "Exhaust":
                if z in served: fails.append(f"zone '{z}' served by {served[z]} and {s['unit']}")
                served[z] = s["unit"]
        qs = [q for q in s["zones_ls"].values() if q]
        if s["role"] == "Air loop" and s["supply_ls"] and qs and abs(sum(qs) - s["supply_ls"]) > 0.02 * s["supply_ls"]:
            fails.append(f"{s['unit']}: zone flows {sum(qs):.0f} l/s != supply {s['supply_ls']:.0f}")
        if s["role"] == "Air loop" and not s["outdoor_air_ls"]: warns.append(f"{s['unit']}: outdoor air 0")
        if s["role"] != "Exhaust" and not s["fan_pressure_Pa"]: warns.append(f"{s['unit']}: fan pressure missing (DB default)")
        if str(plant.get("Heating source", "None")).startswith("None") and s.get("terminal") and "reheat" in str(s["terminal"]).lower() and "no reheat" not in str(s["terminal"]).lower():
            fails.append(f"{s['unit']}: reheat terminal but Heating source = None")
    for z in names.values():
        n = z.get("zone") or z.get("name")
        if n not in served and "VOID" not in n.upper() and "PLENUM" not in n.upper():
            warns.append(f"zone '{n}' not served by any system (unconditioned? say so in Zone types)")
    for k in ("Cooling source", "Heating source", "Operating (availability) schedule"):
        if not plant.get(k): fails.append(f"plant: '{k}' empty")
    spec = {"plant": plant, "systems": systems, "fails": fails, "warns": warns}
    json.dump(spec, open(out, "w"), indent=1, default=str)
    for w in warns: print("WARN", w)
    for f in fails: print("FAIL", f)
    print("RESULT:", "OK" if not fails else "FIX HVAC SHEET", "-", len(systems), "systems ->", out)
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    if len(sys.argv) != 4: sys.exit(__doc__)
    main(*sys.argv[1:])
