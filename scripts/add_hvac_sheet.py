#!/usr/bin/env python3
"""Add the machine-readable "HVAC" sheet to DB_model_input.xlsx (what the user provides for Detailed HVAC).
usage: add_hvac_sheet.py in.xlsx out.xlsx   (replaces an existing HVAC sheet; old one kept as "HVAC (old)")
Read back with read_hvac.py -> hvac_spec.json."""
import sys, openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation

PLANT = [("Cooling source", "", "District cooling | Air-cooled chiller | Water-cooled chiller | DX (unitary) | None"),
         ("CHW supply / return C", "", "from the equipment schedule"),
         ("Heating source", "", "None | Electric | HW boiler (gas) | HW boiler (electric) | Heat pump - None removes the HW loop and every reheat terminal"),
         ("HW supply / return C", "", "only if a HW loop exists"),
         ("Cooling setpoint schedule", "", "DB schedule Id or name (project library Id >= 10000), e.g. 10001"),
         ("Heating setpoint schedule", "", "DB schedule Id or name; leave empty when Heating source = None"),
         ("Operating (availability) schedule", "", "DB schedule Id or name for AHUs/fans, e.g. 10000 store hours"),
         ("Fresh air schedule", "", "DB schedule Id or name (DCV / fresh air), e.g. 10010"),
         ("DB template to load", "", "built-in Detailed HVAC template the user loads before the export, e.g. 45 CAV, Air-cooled Chiller"),
         ("Source drawings", "", "e.g. as-built MS-02 equipment schedule, MS-05 air side schematic")]
COLS = [("Unit", 12, "tag on the drawings, e.g. AHU-01"),
        ("Role", 12, "Air loop | Zone unit | Exhaust"),
        ("System / component", 26, "Air loop: CAV | VAV | Unitary DX | DOAS. Zone unit: Fan coil 4-pipe | Fan coil 2-pipe | Split DX | VRF. Exhaust: Zone exhaust fan"),
        ("Terminal", 18, "Air loop only: CAV no reheat | VAV no reheat | CAV reheat | VAV reheat | PIU"),
        ("Zones served (zone=l/s; ...)", 40, "DB zone names from model.json with supply l/s each; one zone for zone units"),
        ("Supply l/s", 10, "total; must equal the zone sum"),
        ("Outdoor air l/s", 10, "0 if none"),
        ("Fan total pressure Pa", 11, "ESP + internal losses; mark estimates"),
        ("Fan motor kW / efficiency", 14, "e.g. 4.4 kW or 0.6"),
        ("Cooling total kW", 10, ""),
        ("Cooling sensible kW", 10, ""),
        ("Heating", 12, "None | Electric | HW | Gas - None = coil electric, unplugged, Off if DB needs one"),
        ("Availability schedule", 14, "blank = Operating schedule; 24/7 = On 24/7"),
        ("Exhaust/extract l/s", 10, "Exhaust rows: flow; air loops: extract fan if any"),
        ("Notes / source", 40, "sheet and item on the drawings; assumptions")]

def main(src, dst):
    wb = openpyxl.load_workbook(src)
    if "HVAC" in wb.sheetnames:
        wb["HVAC"].title = "HVAC (old)"
    ws = wb.create_sheet("HVAC")
    b = Font(bold=True); hdr = PatternFill("solid", fgColor="DDEBF7"); inp = PatternFill("solid", fgColor="FFF2CC")
    ws["A1"] = "HVAC - DesignBuilder Detailed HVAC input (read by read_hvac.py). Yellow = fill in. Every component not listed here is REMOVED from the DB model."; ws["A1"].font = b
    ws["A3"] = "Plant and schedules"; ws["A3"].font = b
    for i, (k, v, h) in enumerate(PLANT):
        r = 4 + i; ws.cell(r, 1, k).font = b; c = ws.cell(r, 2, v); c.fill = inp; ws.cell(r, 3, h)
    r0 = 4 + len(PLANT) + 1
    ws.cell(r0, 1, "Systems (one row per air loop / zone unit / exhaust fan; identical AHUs on one schedule may share a row)").font = b
    for j, (n, w, h) in enumerate(COLS, 1):
        c = ws.cell(r0 + 1, j, n); c.font = b; c.fill = hdr; c.alignment = Alignment(wrap_text=True)
        ws.cell(r0 + 2, j, h).alignment = Alignment(wrap_text=True)
        ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = max(w, 14 if j < 4 else w)
        for r in range(r0 + 3, r0 + 23): ws.cell(r, j).fill = inp
    dv = DataValidation(type="list", formula1='"Air loop,Zone unit,Exhaust"'); ws.add_data_validation(dv); dv.add(f"B{r0+3}:B{r0+22}")
    ws.column_dimensions["A"].width = 30; ws.column_dimensions["B"].width = 22; ws.column_dimensions["C"].width = 34
    ws.cell(r0 + 24, 1, "Open points (assumptions to confirm)").font = b
    wb.save(dst); print("HVAC sheet written:", dst, "systems header row", r0 + 1)

if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(*sys.argv[1:])
