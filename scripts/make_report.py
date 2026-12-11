#!/usr/bin/env python3
"""Zone schedule / QA workbook for the user.

Usage: python3 make_report.py model.json input.xlsx report.xlsx [--glass glass.json]
Sheets: Zones (area vs drawing tag, height, volume, template names, loads), Facades (vision/spandrel/opaque areas, WWR).
"""
import json, sys, os, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from read_input import load_input
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from shapely.geometry import Polygon
ap = argparse.ArgumentParser(); ap.add_argument('model'); ap.add_argument('xlsx'); ap.add_argument('out'); ap.add_argument('--glass'); a = ap.parse_args()
M = json.load(open(a.model)); I = load_input(a.xlsx); code = str(I['project'].get('Project code (template prefix)') or 'PRJ')
F = lambda **k: Font(**{'name': 'Arial', 'size': 10, **k}); H = PatternFill('solid', fgColor='1F4E78')
th = Side(style='thin', color='BFBFBF'); B = Border(left=th, right=th, top=th, bottom=th)
wb = Workbook(); ws = wb.active; ws.title = 'Zones'
hdr = ['Level', 'Zone (DesignBuilder name)', 'Zone type', 'Model area (m²)', 'Drawing tag (m²)', 'Difference', 'Height (m)', 'Volume (m³)',
       'Activity template', 'Lighting template', 'Occupancy (p/m²)', 'Lighting (W/m²)']
for j, h in enumerate(hdr, 1):
    c = ws.cell(1, j, h); c.font = F(bold=True, color='FFFFFF'); c.fill = H; c.alignment = Alignment(wrap_text=True); c.border = B
r = 2
for s in M['spaces']:
    d = I['zone_types'].get(s['type'], {})
    vals = [s['level'], s['zone'], s['type'], round(Polygon(s['poly']).area, 2), s.get('tag'), f'=IF(E{r}="","",D{r}/E{r}-1)', s['h'], f'=D{r}*G{r}',
            f"{code} - {s['type']}", f"{code} - {s['type']}", d.get('occupancy'), d.get('lpd')]
    for j, v in enumerate(vals, 1):
        c = ws.cell(r, j, v); c.font = F(); c.border = B
    ws.cell(r, 6).number_format = '0%'; ws.cell(r, 8).number_format = '#,##0'; r += 1
ws.cell(r, 2, 'TOTAL').font = F(bold=True); ws.cell(r, 4, f'=SUM(D2:D{r-1})').font = F(bold=True); ws.cell(r, 8, f'=SUM(H2:H{r-1})').font = F(bold=True)
for j, w in enumerate([10, 32, 14, 12, 12, 11, 9, 11, 26, 26, 12, 12], 1): ws.column_dimensions[get_column_letter(j)].width = w
ws.freeze_panes = 'C2'
if a.glass:
    G = json.load(open(a.glass)); fs = wb.create_sheet('Facades')
    keys = sorted({k for v in G['summary'].values() for k in v})
    for j, h in enumerate(['Facade'] + keys, 1):
        c = fs.cell(1, j, h); c.font = F(bold=True, color='FFFFFF'); c.fill = H; c.border = B; fs.column_dimensions[get_column_letter(j)].width = 15
    for i, (fac, v) in enumerate(G['summary'].items(), 2):
        fs.cell(i, 1, fac).font = F(bold=True)
        for j, k in enumerate(keys, 2): c = fs.cell(i, j, v.get(k)); c.font = F(); c.border = B
wb.save(a.out); print('saved', a.out)
