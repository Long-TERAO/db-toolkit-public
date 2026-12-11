#!/usr/bin/env python3
"""Upgrade a DB_model_input.xlsx (v2) to v3 - idempotent, keeps every value already filled in.
usage: upgrade_input_v3.py in.xlsx out.xlsx
Adds (only what is missing):
  * Modelling decisions sheet refreshed with the v3 team rules (column D answers kept)
  * Zone types v3 columns: display lighting, DB schedule Ids, DHW, include in calculations, load source
  * HVAC sheet (add_hvac_sheet.py layout, read by read_hvac.py)
  * 'Energy model & LEED' sheet (rating system, base building size, DES, weather, energy prices, benchmark model)
  * Checklist rows and READ ME notes for the above
Older v1 workbooks: run upgrade_input_xlsx.py first (v1 -> v2), then this script."""
import os, sys
from copy import copy
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from add_decisions_sheet import add as add_decisions

Y = PatternFill('solid', fgColor='FFF2CC'); G = PatternFill('solid', fgColor='E2EFDA'); GR = PatternFill('solid', fgColor='F2F2F2')
HDR = PatternFill('solid', fgColor='DDEBF7')

ZT_COLS = [('Display lighting (W/m²)', 14, 'Display / millwork / task lighting on its own schedule (DB TungstenLighting). Not included in column H.'),
           ('Display schedule (DB Id)', 12, 'Schedule Id from the team template file (project library >= 10000)'),
           ('Occupancy schedule (DB Id)', 12, ''), ('Lighting schedule (DB Id)', 12, ''), ('Equipment schedule (DB Id)', 12, ''),
           ('Fresh-air schedule (DB Id)', 12, 'Zone mechanical-ventilation schedule (DB templates often leave Off 24/7)'),
           ('DHW (l/m²/day)', 10, '0 unless a water heater on the plumbing drawings serves this space'),
           ('DHW schedule (DB Id)', 12, ''),
           ('Include in calculations', 12, 'No = VOID / cavity zone (unticks "Include zone in thermal calculations")'),
           ('Load source', 26, 'Owner template / nameplate / measured / diversified - never electrical connected kVA')]

LEED_ROWS = [('Rating system', '', 'e.g. LEED v4 ID+C: Retail / BD+C: New Construction'),
             ('LEED project ID', '', ''),
             ('Energy modeler', '', 'Name, company'),
             ('Base building gross floor area (m²)', '', 'ID+C: the baseline HVAC system type is chosen from the WHOLE building, not the tenancy'),
             ('Base building number of floors', '', 'e.g. mall: 6 floors, > 13,935 m² -> System 7/8'),
             ('Heating source (for baseline classification)', 'None', 'None / Electric / Fossil / Purchased heat'),
             ('District / campus energy', '', 'None / District cooling / District heating / both'),
             ('DES modelling path', 'Path 1. ASHRAE 90.1-2010 Appendix G', 'Path 1 / Path 2 / Path 3 (needs plant data)'),
             ('Weather file', '', "Same EPW as the team's DesignBuilder location (state IWEC or TMYx)"),
             ('Electricity rate (per kWh)', '', 'Currency and source (tariff or earlier LEED calculator)'),
             ('District cooling rate (per kWh)', '', ''),
             ('Other fuel rate', '', ''),
             ('Baseline rotations', '4 (0/90/180/270)', 'Report all four in the LEED calculator'),
             ('Unmet hours limit (occupied, h)', 300, 'Checked per zone'),
             ('Earlier model / report of this project', '', 'DB .htm reports, results summary, LEED calculator - Claude reconciles against it'),
             ("Team DesignBuilder template file", '', 'Schedules (Ids >= 10000), activity templates, constructions, HVAC patterns')]

CHECK_ROWS = [('HVAC equipment schedule + air/water-side schematics (MEP)', 'HVAC', 'Accuracy', 'Detailed HVAC: flows, fan pressure and control (VSD?), coils, OA'),
              ('Plumbing drawings: water heaters, type, fuel, rooms served', 'Zone types (DHW)', 'Accuracy', 'DHW only where a heater serves'),
              ("Team DesignBuilder template file or earlier model of the project", 'Energy model & LEED', 'Accuracy', 'Schedules, templates; benchmark for the results'),
              ('Rating system, base building size/floors, district energy', 'Energy model & LEED', 'Results', 'Baseline HVAC system type (ID+C: whole building)'),
              ('Energy prices (electricity, district cooling, fuels)', 'Energy model & LEED', 'Results', 'LEED v4 savings are cost-based')]

README_LINES = ['New in v3 (Project C, Nov 2026):',
                '11. HVAC - plant, schedules and one row per AHU / zone unit / exhaust fan (read_hvac.py checks it before any HVAC edit).',
                '12. Energy model & LEED - rating system, base building size (ID+C baseline system), district energy path, weather, energy prices, earlier model.',
                'Zone types columns V-AE: display lighting, DB schedule Ids, DHW, "Include in calculations" (No = void), load source.',
                'Modelling decisions: lighting in W/m2, voids excluded, unused HVAC components deleted, fan control from schedules, ID+C baseline rule.']


def style_like(dst, src):
    dst._style = copy(src._style)


def main(src, dst):
    wb = openpyxl.load_workbook(src)
    add_decisions(wb)
    # ---- Zone types v3 columns
    ws = wb['Zone types']
    heads = [str(c.value or '').strip() for c in ws[4]]
    last = max(i for i, h in enumerate(heads, 1) if h)
    for name, w, note in ZT_COLS:
        if name in heads: continue
        last += 1
        c = ws.cell(4, last, name); style_like(c, ws.cell(4, 1)); c.alignment = Alignment(wrap_text=True, vertical='top')
        ws.column_dimensions[c.column_letter].width = w
        ws.cell(3, last, note).font = Font(italic=True, color='808080', size=8)
        for r in range(5, max(ws.max_row, 30) + 1):
            if ws.cell(r, 1).value not in (None, ''): ws.cell(r, last).fill = G
        if name == 'Include in calculations':
            for r in range(5, ws.max_row + 1):
                t = str(ws.cell(r, 1).value or '').strip().lower(); cond = str(ws.cell(r, 12).value or '').strip().lower()
                # lining cavities are excluded; an atrium / double-height void ("Same as space below") stays in the calculation
                if 'cavity' in t or (t == 'void' and cond.startswith(('no', 'un'))): ws.cell(r, last, 'No')
    # ---- example row for lining cavities / thick shell walls (excluded from calculations)
    names = [str(ws.cell(r, 1).value or '').strip().lower() for r in range(5, ws.max_row + 1)]
    if 'cavity' not in names:
        lr = 4 + max(i for i, n in enumerate(names, 1) if n)
        r = lr + 1; heads = [str(c.value or '').strip() for c in ws[4]]
        vals = {1: 'Cavity', 2: '<Unoccupied>', 3: 64, 4: '<None>', 5: 17, 6: '#D7CCC8', 7: 0, 8: 0, 9: 'None', 12: 'No', 13: 'CAVITY, LINING, VOID'}
        for col in range(1, len(heads) + 1):
            c = ws.cell(r, col); style_like(c, ws.cell(lr, col))
            if col in vals: c.value = vals[col]
            if heads[col - 1] == 'Include in calculations': c.value = 'No'
    # ---- HVAC sheet
    if 'HVAC' not in wb.sheetnames:
        import add_hvac_sheet
        tmp = dst + '.tmp.xlsx'; wb.save(tmp); add_hvac_sheet.main(tmp, tmp); wb = openpyxl.load_workbook(tmp); os.remove(tmp)
    # ---- Energy model & LEED sheet
    if 'Energy model & LEED' not in wb.sheetnames:
        L = wb.create_sheet('Energy model & LEED')
        L['A1'] = 'Energy model & LEED'; L['A1'].font = Font(bold=True, size=14)
        L['A2'] = 'Needed for the ASHRAE 90.1 Appendix G baseline, the simulation runs and the LEED Minimum Energy Performance Calculator.'
        for i, h in enumerate(['Item', 'Value', 'Notes'], 1):
            c = L.cell(4, i, h); c.font = Font(bold=True); c.fill = HDR
        for r, (k, v, n) in enumerate(LEED_ROWS, 5):
            L.cell(r, 1, k).font = Font(bold=True); c = L.cell(r, 2, v if v != '' else None); c.fill = Y; L.cell(r, 3, n)
        for col, w in zip('ABC', [42, 40, 80]): L.column_dimensions[col].width = w
    # ---- Checklist rows
    if 'Checklist' in wb.sheetnames:
        C = wb['Checklist']; items = {str(C.cell(r, 2).value) for r in range(5, C.max_row + 1)}
        last = max(r for r in range(1, C.max_row + 1) if C.cell(r, 1).value not in (None, ''))
        n = int(C.cell(last, 1).value) if str(C.cell(last, 1).value).isdigit() else last - 4
        for item, where, prio, why in CHECK_ROWS:
            if item in items: continue
            last += 1; n += 1
            for col, v in enumerate((n, item, where, prio, why), 1):
                c = C.cell(last, col, v); style_like(c, C.cell(last - 1, col))
    # ---- READ ME
    R = wb['READ ME']; have = {str(R.cell(r, 1).value) for r in range(1, R.max_row + 1)}
    lr = max(r for r in range(1, R.max_row + 1) if R.cell(r, 1).value)
    for t in README_LINES:
        if t not in have: lr += 1; R.cell(lr, 1, t)
    # sheet order: Energy model & LEED after Project, HVAC after Voids
    order = ['READ ME', 'Modelling decisions', 'Checklist', 'Project', 'Energy model & LEED', 'Drawings', 'Levels', 'Zone types', 'Glass types',
             'Constructions', 'Shading', 'Room overrides', 'Window types', 'Voids & openings', 'HVAC']
    wb._sheets = [wb[n] for n in order if n in wb.sheetnames] + [s for s in wb._sheets if s.title not in order]
    wb.save(dst); print('v3 workbook:', dst, wb.sheetnames)


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(*sys.argv[1:])
