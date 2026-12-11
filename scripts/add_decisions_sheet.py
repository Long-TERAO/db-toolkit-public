#!/usr/bin/env python3
"""Add the 'Modelling decisions' sheet (team conventions + QA targets) to a DB_model_input.xlsx.

Usage: python3 add_decisions_sheet.py in.xlsx out.xlsx [--force]
Columns: A Key | B Question | C Team default | D This project (fill to override) | E Notes.
Claude uses column D where filled, else C. check_model.py reads the QA rows (keys starting with 'qa_') and 'boundary'.
Existing sheet is kept (values in column D preserved) unless --force.
"""
import sys, argparse
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment

ROWS = [
 # key, question, team default, notes
 ('ashrae_mode', 'DesignBuilder data option template', 'ASHRAE 90.1 (+ project location)', 'Zone type list 1-Conditioned 2-Unconditioned 5-Semiheated depends on it'),
 ('doors', 'Doors in walls', 'Flat wall (opening closed on the door insert line)', 'Never fill the door bounding box'),
 ('atrium', 'Atrium / multi-storey void', 'One zone per level, floors between atrium levels open (HOLE)', ''),
 ('raised_roof', 'Raised roof / clerestory over a space', 'Separate zone on top (same footprint, own height) + floor HOLE', 'A taller zone splits the DB floor block'),
 ('stairs', 'Stairs, shafts, risers', 'Own zones; open stair gets virtual partitions', 'Every detected stair needs a zone or a stated exclusion'),
 ('vestibules', 'Small rooms with a door at each end', 'Zone type VESTIBULE', ''),
 ('names', 'Unnamed rooms', 'Plain names: CORRIDOR 03, STAIR 02, TECHNICAL ROOM 05', 'No "(untagged)"'),
 ('names_inferred', 'Rooms with no label anywhere', 'Name from furniture/equipment, flag as inferred in the review', 'e.g. safe -> STORE ROOM'),
 ('huts', 'Site huts, guard houses', 'Excluded', ''),
 ('open_air', 'Open-air car parks / walkways / open corridors', 'Zones with wall HOLEs (car park), walkways as zones', 'Never as shading'),
 ('levels', 'Block floor levels', 'Exact values from the section, per block (never round)', ''),
 ('blocks', 'DesignBuilder block naming', '<Building> Block - L01', 'rename_blocks.py'),
 ('boundary', 'Surfaces with no outside exposure (tenancy in a mall, party walls, floors over conditioned space)', 'None (all exterior)', 'Values: None / all / walls,slab,roof,exposed -> write_idf.py --adiabatic'),
 ('cavities', 'Gaps between interior linings and the shell wall / thick walls', 'VOID zones: unconditioned AND excluded from thermal calculations (IncludeZone 0)', 'Or merged into the adjacent room if the team prefers gross room areas'),
 ('zone_height', 'Zone height', 'Floor-to-floor (multi-storey); rooms to the false ceiling + return-air plenum zone above for fit-outs', 'A facade/shopfront elevation height is not a room height'),
 ('lighting_units', 'DesignBuilder lighting units', '1-Watts per m2 (general = FluorescentLighting, display/millwork = TungstenLighting on its own schedule)', 'Not "Absolute zone power", even if the template file uses it'),
 ('schedules', 'Schedules', "Project schedule library of the team's DB template file (Ids >= 10000) on every template", 'DB templates default to library or 24/7 schedules'),
 ('loads_source', 'Equipment / occupancy source', "Owner activity templates or nameplate/diversified values", 'Never electrical connected kVA or a cooling-load total as continuous W/m2'),
 ('dhw', 'Domestic hot water', 'Only in rooms a water heater serves (plumbing drawings), heater type and fuel as drawn', 'No heater on the drawings = DHW off everywhere'),
 ('mech_vent', 'Zone fresh-air schedule', 'Project fresh-air schedule on every served zone; 24/7 units -> On 24/7', 'DB templates often leave Off 24/7'),
 ('hvac_unused', 'HVAC components the project does not have', 'Deleted from the DB model (loops, boilers, reheat terminals); mandatory coils electric, unplugged, Off', 'Switching them off is not enough'),
 ('fan_control', 'AHU / FCU fan control', 'From the equipment schedule: CAV unless a VSD/EC/inverter is shown', 'A VAV fan on a single-speed AHU overstates savings'),
 ('idc_baseline', 'ID+C baseline HVAC type', 'From the WHOLE base building area and floors (mall > 13,935 m2 or > 5 floors -> System 7/8), purchased CHW per G3.1.1.3', 'Not from the tenancy area'),
 ('weather', 'Weather file', "Same file as the team's DesignBuilder location; name it in the LEED calculator", 'IWEC vs TMYx change cooling noticeably'),
 ('rotations', 'Baseline orientations', '4 rotations (0/90/180/270) reported in the LEED calculator', 'Even when identical (adiabatic tenancy)'),
 ('benchmark', 'Earlier model of the project', 'Reconcile input by input before reporting (end uses, W/m2, m2/person, fans, OA)', 'Explain every difference over 5 %'),
 ('unmet_hours', 'Unmet load hours', '<= 300 occupied hours (facility), checked per zone', 'Pantries / IT rooms with small supply air are the usual failures'),
 ('qa_tag_tol', 'QA: zone area vs tag tolerance (%)', 10, ''),
 ('qa_tag_share', 'QA: share of tagged zones within tolerance (%)', 90, ''),
 ('qa_level_tol', 'QA: level total vs drawing total tolerance (%)', 3, ''),
 ('qa_dim_tol', 'QA: overall dimension tolerance (mm)', 100, ''),
 ('qa_min_zone', 'QA: minimum zone area (m2)', 1.0, 'Smaller zones are flagged (merge?)'),
]

def add(wb, force=False):
    old = {}
    if 'Modelling decisions' in wb.sheetnames:
        ws = wb['Modelling decisions']
        old = {r[0]: r[3] for r in ws.iter_rows(min_row=5, values_only=True) if r[0]}
        if not force: wb.remove(ws)
        else: wb.remove(ws); old = {}
    ws = wb.create_sheet('Modelling decisions', 1 if len(wb.sheetnames) > 1 else None)
    ws['A1'] = 'Modelling decisions'; ws['A1'].font = Font(bold=True, size=14)
    ws['A2'] = 'Team conventions. Fill column D only where this project differs; Claude asks about project-specific cases (detect_candidates.py) once, before tracing, and records the answers here.'
    hdr = ['Key', 'Question', 'Team default', 'This project', 'Notes']
    for i, h in enumerate(hdr): c = ws.cell(4, i + 1, h); c.font = Font(bold=True); c.fill = PatternFill('solid', fgColor='D9E1F2')
    for r, (k, q, d, n) in enumerate(ROWS, start=5):
        for i, v in enumerate([k, q, d, old.get(k), n]): ws.cell(r, i + 1, v).alignment = Alignment(wrap_text=True, vertical='top')
        ws.cell(r, 4).fill = PatternFill('solid', fgColor='FFF2CC')
    for col, w in zip('ABCDE', [16, 48, 50, 40, 50]): ws.column_dimensions[col].width = w
    return wb

def read_decisions(path):
    """{key: value} with column D overriding C (import from other scripts)"""
    wb = load_workbook(path, data_only=True)
    if 'Modelling decisions' not in wb.sheetnames: return {k: d for k, q, d, n in ROWS}
    out = {}
    for r in wb['Modelling decisions'].iter_rows(min_row=5, values_only=True):
        if r[0]: out[r[0]] = r[3] if r[3] not in (None, '') else r[2]
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('inp'); ap.add_argument('out'); ap.add_argument('--force', action='store_true')
    a = ap.parse_args(); wb = load_workbook(a.inp); add(wb, a.force); wb.save(a.out); print('Modelling decisions sheet written:', a.out)
