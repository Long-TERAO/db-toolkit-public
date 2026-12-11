"""Upgrade DB_model_input.xlsx to v2 (new inputs learned on Project A). usage: upgrade_xlsx.py in.xlsx out.xlsx [--prefill]"""
import sys, openpyxl
from copy import copy
from openpyxl.styles import PatternFill, Font, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
src, dst = sys.argv[1:3]; PREFILL = '--prefill' in sys.argv
wb = openpyxl.load_workbook(src)
Y, G, GR = PatternFill('solid', fgColor='FFF2CC'), PatternFill('solid', fgColor='E2EFDA'), PatternFill('solid', fgColor='F2F2F2')
RED = PatternFill('solid', fgColor='F8CBAD')
def hdr(ws, col, text, width=16):
    c = ws.cell(4, col); c.value = text; c._style = copy(ws.cell(4, 1)._style); ws.column_dimensions[c.column_letter].width = width
def put(ws, r, c, v, fill=G, italic=False):
    x = ws.cell(r, c); x.value = v; x.fill = fill; x.alignment = Alignment(wrap_text=True, vertical='top')
    if italic: x.font = Font(italic=True, color='808080')
def new_sheet(name, title, intro, heads, widths):
    ws = wb.create_sheet(name); ws['A1'] = title; ws['A1'].font = Font(bold=True, size=14); ws['A2'] = intro
    ws['A2'].alignment = Alignment(wrap_text=True); ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(heads)); ws.row_dimensions[2].height = 60
    ref = wb['Levels']
    for i, (h, w) in enumerate(zip(heads, widths), 1):
        c = ws.cell(4, i); c.value = h; c._style = copy(ref.cell(4, 1)._style); ws.column_dimensions[c.column_letter].width = w
    return ws

# ---- Project: new rows
P = wb['Project']
last = max(r for r in range(1, P.max_row + 1) if P.cell(r, 1).value)
new_rows = [('Weather file / climate station', None, 'Name of the EPW or DB location to use (e.g. Ho Chi Minh City Tan Son Nhat). Required for results.', Y),
            ('Facade type', 'Curtain wall', 'Curtain wall / Solid wall with windows / Mixed. Sets the exterior wall construction.', Y),
            ('Infiltration (ac/h)', None, 'Air-tightness assumption, e.g. 0.3 ac/h sealed, 0.7 ac/h typical factory.', G),
            ('HVAC system', None, 'Short description per area (VRF, chilled water + AHU, split units, exhaust only...).', G),
            ('Operating pattern / shifts', None, 'e.g. 1 shift 7-17 Mon-Sat; production 2 shifts; 24 h server/vault.', G),
            ('Model open-air areas as', 'Holes', 'Holes (open sides drawn as holes) / Exclude / Unconditioned zones', G)]
for i, (k, v, n, f) in enumerate(new_rows):
    r = last + 1 + i
    for c, val in enumerate((k, v, n), 1):
        P.cell(r, c).value = val; P.cell(r, c)._style = copy(P.cell(last, c)._style)
    P.cell(r, 2).fill = f
# ---- Levels: block column + upper floor / raised roof hints
L = wb['Levels']; hdr(L, 7, 'Block (blank = whole building)', 26)
for r in range(5, 20): put(L, r, 7, L.cell(r, 7).value, G)
# ---- Zone types: extra columns
Z = wb['Zone types']
extra = [('Regularly occupied (daylighting)', 16, 'Yes/No: Yes = include zone in Radiance daylighting'),
         ('Equipment (W/m²)', 12, ''), ('Process load (W/m²)', 12, 'furnaces, compressors, kitchen'), ('Process fuel', 16, ''),
         ('Heating setpoint (°C)', 12, ''), ('Cooling setpoint (°C)', 12, ''), ('Fresh air (L/s/person)', 12, ''), ('Fresh air (L/s/m²)', 12, '')]
for i, (h, w, _) in enumerate(extra):
    hdr(Z, 14 + i, h, w)
    for r in range(5, 30): Z.cell(r, 14 + i).fill = G
dv = DataValidation(type='list', formula1='"Yes,No"', allow_blank=True); Z.add_data_validation(dv); dv.add('N5:N29')
dv2 = DataValidation(type='list', formula1='"1-Electricity from grid,2-Natural gas,3-LPG,4-Oil"', allow_blank=True); Z.add_data_validation(dv2); dv2.add('Q5:Q29')
defaults = {'Office': ('Yes', 10, 0, None, None, 24, 10, 0.3), 'Retail': ('Yes', 5, 0, None, None, 24, 7.5, 0.3), 'Lobby': ('Yes', 2, 0, None, None, 25, 2.5, 0.3),
            'Restaurant': ('Yes', 5, 0, None, None, 24, 3.8, 0.9), 'Lift lobby': ('No', 0, 0, None, None, 26, 0, 0.3), 'Corridor': ('No', 0, 0, None, None, 26, 0, 0.3),
            'Toilet': ('No', 0, 0, None, None, None, 0, 0), 'Stair': ('No', 0, 0, None, None, None, 0, 0), 'Plant': ('No', 5, 0, None, None, None, 0, 0),
            'Electrical': ('No', 10, 0, None, None, None, 0, 0), 'FCC': ('Yes', 15, 0, None, None, 24, 2.5, 0.3), 'Lift shaft': ('No', 0, 0, None, None, None, 0, 0),
            'Void': ('No', 0, 0, None, None, None, 0, 0), 'Production': ('Yes', 15, None, '1-Electricity from grid', None, 25, 5, 0.9),
            'Meeting': ('Yes', 5, 0, None, None, 24, 2.5, 0.3), 'Canteen': ('Yes', 5, 0, None, None, 25, 3.8, 0.9),
            'Kitchen': ('Yes', 5, None, '2-Natural gas', None, 26, 3.8, 0.9), 'Storage': ('No', 0, 0, None, None, None, 0, 0.06),
            'Car park': ('No', 0, 0, None, None, None, 0, 0)}
for r in range(5, 30):
    t = Z.cell(r, 1).value
    if t in defaults:
        for i, v in enumerate(defaults[t]):
            if Z.cell(r, 14 + i).value is None: Z.cell(r, 14 + i).value = v
            if PREFILL and t in ('Production', 'Kitchen') and i == 2: Z.cell(r, 14 + i).fill = RED
# ---- Glass types: frame + door glazing hint
GT = wb['Glass types']; hdr(GT, 9, 'Frame (material, % of opening)', 22)
for r in range(5, 17): GT.cell(r, 9).fill = G
# ---- Constructions: extra rows/column
C = wb['Constructions']; hdr(C, 5, 'Roof solar absorptance / colour', 18)
lastc = max(r for r in range(1, C.max_row + 1) if C.cell(r, 1).value)
for i, k in enumerate(['External glazed door frame / opaque door', 'Raised roof / skylight upstand']):
    for c in range(1, 5): C.cell(lastc + 1 + i, c)._style = copy(C.cell(lastc, c)._style)
    C.cell(lastc + 1 + i, 1).value = k
# ---- new sheet: Window types (when there are no elevations)
W = new_sheet('Window types', 'Window and door types (needed when no elevations are provided)',
              'One row per window / glazed-door family found in the plans (block name text). Claude places the window on the facade from the plan block and uses these heights. '
              'Sill/head in m above the floor of the storey. Leave head blank to use "head below ceiling".',
              ['Block name contains', 'Glass code', 'Sill (m)', 'Head (m)', 'Head below ceiling (m)', 'Notes'], [40, 12, 10, 10, 18, 40])
ex = [('IGA_WINDOW_SINGLE', 'GL01', 0.9, None, None, 'Example: head = sill + height in block name'),
      ('System Panel - Glazed', 'GL02', 0.9, None, 0.7, 'Example: curtain-panel windows'),
      ('SLIDING_GLASS / Curtain_Glass / GLASS_DOUBLE_LEAF', 'GL03', 0.0, 2.2, None, 'Example: external glazed doors only')]
for i, row in enumerate(ex):
    for c, v in enumerate(row, 1): put(W, 5 + i, c, v, GR, italic=True)
if PREFILL:
    for i, row in enumerate(ex):
        for c, v in enumerate(row[:5], 1): put(W, 5 + i, c, v, G)
        put(W, 5 + i, 6, 'Used for Project A (estimated from Section 2) - please confirm', RED)
# ---- new sheet: Voids & openings
V = new_sheet('Voids & openings', 'Atria, voids, raised roofs and open-air areas',
              'Tell Claude which spaces are open to each other or to outside. Type: Atrium / Double-height void / Raised roof (clerestory) / Open-air walls (car park) / Roof light. '
              'Heights in m above ground floor FFL.',
              ['Zone / area', 'Type', 'Levels', 'From (m)', 'To (m)', 'Glass code', 'Notes'], [28, 22, 12, 10, 10, 12, 50])
dv3 = DataValidation(type='list', formula1='"Atrium,Double-height void,Raised roof (clerestory),Open-air walls,Roof light,Open court"', allow_blank=True)
V.add_data_validation(dv3); dv3.add('B5:B30')
rows = [('Atrium', 'Atrium', 'L1-L2', 0, 10, None, 'Example: floor between levels drawn as hole'),
        ('Atrium roof', 'Raised roof (clerestory)', 'L2', 10.4, 11.6, 'GL04', 'Example: glazing band on the upstand'),
        ('Car park', 'Open-air walls', 'L3-L5', 1.0, None, None, 'Example: hole from 1.0 m to 0.3 m below slab')]
for i, row in enumerate(rows):
    for c, v in enumerate(row, 1): put(V, 5 + i, c, v, G if PREFILL else GR, italic=not PREFILL)
if PREFILL:
    put(V, 8, 1, 'Entrance void over reception', G); put(V, 8, 2, 'Double-height void', G); put(V, 8, 3, 'L1-L2', G); put(V, 8, 4, 0, G); put(V, 8, 5, 10, G)
    for r in range(5, 9): put(V, r, 7, 'Used for Project A - confirm', RED)
# ---- READ ME
R = wb['READ ME']
lines = ['9. Window types – heights of each window/door family (only needed when there are no elevations).',
         '10. Voids & openings – atria, double-height voids, raised roofs with clerestory, open-air car parks.',
         'New in v2: Project rows (weather, facade type, infiltration, HVAC, shifts), Levels "Block" column (blocks with their own floor levels),',
         'Zone types columns N–U (regularly occupied → Radiance daylighting, equipment/process loads, setpoints, fresh air), Glass frame, roof absorptance.']
lr = max(r for r in range(1, R.max_row + 1) if R.cell(r, 1).value)
for i, t in enumerate(lines): R.cell(lr + 1 + i, 1).value = t
# ---- Project A: open questions
if PREFILL:
    Q = new_sheet('Open questions', 'Project A – information still needed for an accurate model',
                  'Red cells elsewhere in this workbook are estimates Claude made from the drawings. Answer here or directly in the sheets.',
                  ['#', 'Topic', 'Question', 'Current assumption in the model', 'Impact', 'Answer'], [4, 18, 60, 45, 10, 40])
    qs = [('Site', 'Exact site location / weather file and true north angle?', 'Ho Chi Minh City, drawing up = north', 'High'),
          ('Glazing', 'Glass spec (U, SHGC, VT) for windows GL01, window system GL02, glazed doors GL03, clerestory GL04 + frame type', 'Single clear, U 5.7 / SHGC 0.7 / VT 0.8 for all', 'High'),
          ('Constructions', 'External wall, roof (incl. PV-covered roof), ground slab, internal floor make-ups or U-values; roof colour', 'Placeholders (200 mm concrete, 50 mm insulation roof)', 'High'),
          ('Process loads', 'Production equipment and process loads per area: casting/burnout furnaces (kW, fuel), polishing, laser, plating, compressors, kitchen equipment', 'Production 15 W/m² misc., no process load', 'High'),
          ('HVAC', 'Which areas are air-conditioned, setpoints, system type, fresh-air rates / exhaust (plating, casting, kitchen, toilets)', 'Conditioned per Zone types sheet, 25 °C cooling', 'High'),
          ('Schedules', 'Working days and shifts per area (production, office, canteen, vault/server 24 h?)', 'Weekdays 7-17 production, canteen 10-14', 'High'),
          ('Window heights', 'Elevation DWGs (or confirm Window types sheet sill/head heights)', 'Sill 0.9, head 4.3 (curtain panels) from Section 2', 'Medium'),
          ('Atrium', 'Atrium roof: height of the clerestory band and whether it is openable (natural ventilation) or louvred', '+10.4 to +11.6 m fixed glazing, roof slab +11.8', 'Medium'),
          ('Car park', 'Car park L03-L05: open area % of facade, railing/parapet height; is the GF parking fully open?', 'Open from 1.0 m to 0.3 m below slab; GF parking not modelled', 'Medium'),
          ('Walkways', 'L02 walkways: enclosed and conditioned? Height and roof level?', 'Enclosed, conditioned corridor, 4.1 m high', 'Medium'),
          ('Excluded areas', 'L02 open corridors east of the production block and the space between walkways: open-air?', 'Open-air (not modelled, roof shading only)', 'Low'),
          ('Infiltration', 'Air-tightness assumption (ac/h)', 'DesignBuilder default', 'Medium'),
          ('Site huts', 'Guard house and driver room: should they be modelled?', 'Not modelled', 'Low'),
          ('Shading', 'External shading devices, canopies, PV array on roof (shades roof)', 'Only walkway/corridor roofs as shading', 'Low')]
    for i, (t, q, a, imp) in enumerate(qs):
        for c, v in enumerate((i + 1, t, q, a, imp), 1): put(Q, 5 + i, c, v, G if c < 5 else (RED if v == 'High' else Y))
        put(Q, 5 + i, 6, None, Y)
    wb.move_sheet('Open questions', offset=-(len(wb.sheetnames) - 2))
import os, sys as _s; _s.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from add_decisions_sheet import add as _add_decisions
_add_decisions(wb)   # v3: Modelling decisions sheet (keeps column D values)
wb.save(dst); print('saved', dst, wb.sheetnames)
