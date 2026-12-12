"""Zone area list with the FINAL DesignBuilder zone names (user request, Project A 10 Dec 2026).
usage: python3 zone_areas.py final.xml zone_schedule.xlsx out.xlsx [--block "PB=Parking Block" ...] [--default-block "Production Block"]
zone_schedule.xlsx = make_report.py output (Zones sheet: Level, Zone, Zone type, Model area, ..., Height in col G).
Sheets: Zones (level, block, zone, type, floor area, height, volume = formula) + Summary (SUMIF by level, block, zone type).
Run the xlsx skill's recalc.py on the result."""
import re,openpyxl,sys
from openpyxl.styles import Font,PatternFill,Alignment
args=sys.argv[4:]; BM=[]; DEF='Building'
for i,a in enumerate(args):
    if a=='--block': k,v=args[i+1].split('=',1); BM.append((k,v))
    if a=='--default-block': DEF=args[i+1]
def BLK(n):
    for k,v in BM:
        if f' {k} ' in f' {n} ': return v
    return DEF
x=open(sys.argv[1],encoding='iso-8859-15').read()
_k=lambda t: re.sub(r'[^a-z0-9]', '', t.lower())   # tolerant match: case / punctuation changed by the naming steps
import html as _h
fin={_k(_h.unescape(t)):_h.unescape(t) for t in set(re.findall(r'key="Title">((?:L\d+R?|GF|B\d+|LG|UG|RF|INTERSTITIAL) [^<]*)<',x))}
src=openpyxl.load_workbook(sys.argv[2])['Zones']
rows=[]
for r in src.iter_rows(min_row=2,values_only=True):
    if not r[1] or r[1]=='TOTAL': continue
    n=fin.get(_k(r[1])) or fin.get(_k('L1 '+r[1])) or fin.get(_k(r[1].split(' ',1)[-1]))
    if n is None: print('  not in final XML:', r[1]); continue
    p=n.split()[0]
    m=re.match(r'([A-Z]+)(\d+)(R?)$',p); lvl=(m.group(1)+m.group(2).zfill(2)+(' Roof zone' if m.group(3) else '')) if m else p
    rows.append([lvl,BLK(n),n,r[2],r[3],r[6]])
order={l:i for i,l in enumerate(sorted({r[0] for r in rows},key=lambda l:(l.split()[0],len(l))))}
rows.sort(key=lambda r:(order[r[0]],r[1],r[2]))
F='Arial'; hf=Font(name=F,bold=True,color='FFFFFF'); fill=PatternFill('solid',fgColor='1F4E78'); b=Font(name=F,bold=True); n_=Font(name=F)
wb=openpyxl.Workbook(); ws=wb.active; ws.title='Zones'
ws.append(['Level','Block','Zone','Zone type','Floor area (m²)','Height (m)','Volume (m³)'])
for r in rows: ws.append(r)
N=len(rows)+1
for i in range(2,N+1): ws[f'G{i}']=f'=E{i}*F{i}'
ws.append([]); ws.append(['Total','','','',f'=SUM(E2:E{N})','',f'=SUM(G2:G{N})']); T=N+2
for c in ws[1]: c.font=hf; c.fill=fill; c.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
for row in ws.iter_rows(min_row=2):
    for c in row: c.font=n_
for c in ws[T]: c.font=b
for i in range(2,T+1): ws[f'E{i}'].number_format='#,##0.00'; ws[f'F{i}'].number_format='0.00'; ws[f'G{i}'].number_format='#,##0'
for col,w in zip('ABCDEFG',[16,18,34,14,15,11,14]): ws.column_dimensions[col].width=w
ws.freeze_panes='A2'; ws.auto_filter.ref=f'A1:G{N}'
ws[f'A{T+2}']='Zone floor areas of the final DesignBuilder XML, from the model plan polygons. Height is the zone height (floor to floor).'
ws[f'A{T+2}'].font=Font(name=F,italic=True,color='595959')
s=wb.create_sheet('Summary'); r=1
def table(title,col,keys):
    global r
    s.cell(r,1,title).font=Font(name=F,bold=True,size=12); r+=1
    for j,l in enumerate([title.replace('By ','').capitalize(),'Zones','Floor area (m²)'],1):
        c=s.cell(r,j,l); c.font=hf; c.fill=fill; c.alignment=Alignment(horizontal='center')
    r+=1; a=r
    for k in keys:
        s.cell(r,1,k).font=n_
        s.cell(r,2,f'=COUNTIF(Zones!${col}$2:${col}${N},A{r})').font=n_
        c=s.cell(r,3,f'=SUMIF(Zones!${col}$2:${col}${N},A{r},Zones!$E$2:$E${N})'); c.font=n_; c.number_format='#,##0.00'; r+=1
    s.cell(r,1,'Total'); s.cell(r,2,f'=SUM(B{a}:B{r-1})'); s.cell(r,3,f'=SUM(C{a}:C{r-1})').number_format='#,##0.00'
    for j in (1,2,3): s.cell(r,j).font=b
    r+=2
table('By level','A',list(order)); table('By block','B',sorted({x[1] for x in rows})); table('By zone type','D',sorted({x[3] for x in rows}))
s.column_dimensions['A'].width=20; s.column_dimensions['B'].width=9; s.column_dimensions['C'].width=16
wb.save(sys.argv[3]); print(len(rows))
