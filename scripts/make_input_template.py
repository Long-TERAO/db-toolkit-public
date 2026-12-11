from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter
F=lambda **k: Font(**{'name':'Arial','size':10,**k})
HEAD=PatternFill('solid',fgColor='1F4E78'); INP=PatternFill('solid',fgColor='FFF2CC'); OPT=PatternFill('solid',fgColor='E2EFDA'); EX=PatternFill('solid',fgColor='F2F2F2')
thin=Side(style='thin',color='BFBFBF'); B=Border(left=thin,right=thin,top=thin,bottom=thin)
wb=Workbook()
def sheet(name,title,note,hdr,widths,rows,fill=INP,nrows=25,example_first=False):
    ws=wb.create_sheet(name)
    ws['A1']=title; ws['A1'].font=F(bold=True,size=13)
    ws['A2']=note; ws['A2'].font=F(italic=True,color='595959'); ws['A2'].alignment=Alignment(wrap_text=True,vertical='top')
    ws.merge_cells(start_row=2,start_column=1,end_row=2,end_column=len(hdr)); ws.row_dimensions[2].height=48
    for j,h in enumerate(hdr,1):
        c=ws.cell(4,j,h); c.font=F(bold=True,color='FFFFFF'); c.fill=HEAD; c.alignment=Alignment(wrap_text=True,vertical='center'); c.border=B
        ws.column_dimensions[get_column_letter(j)].width=widths[j-1]
    ws.row_dimensions[4].height=36
    for i in range(nrows):
        for j in range(1,len(hdr)+1):
            c=ws.cell(5+i,j); c.border=B; c.font=F(); c.fill=fill
    for i,r in enumerate(rows):
        for j,v in enumerate(r,1):
            c=ws.cell(5+i,j,v)
            if example_first and i==0: c.fill=EX; c.font=F(italic=True,color='7F7F7F')
    ws.freeze_panes='A5'
    return ws
ws=wb.active; ws.title='READ ME'
lines=[('DWG → DesignBuilder model: project input sheet',dict(bold=True,size=14)),
('Fill this workbook and send it with the drawings. Claude reads it to build the zones, templates, glazing and shading.',{}),
('',{}),
('Cell colours',dict(bold=True)),
('Yellow = required input   •   Green = optional (Claude fills it from the drawings if left blank)   •   Grey italic row = example, overwrite or delete it',{}),
('',{}),
('Sheets',dict(bold=True)),
('1. Project – name, code (prefix for template names), location, DesignBuilder version, how to draw zone boundaries.',{}),
('2. Drawings – list every DWG you provide (plans, elevations, sections, facade details).',{}),
('3. Levels – which floors to model, finished floor level and floor-to-floor height.',{}),
('4. Zone types – one row per space type: DesignBuilder base templates, colour, loads, schedule, room-name keywords. Pre-filled with office defaults: edit or add rows.',{}),
('5. Glass types – one row per glass code on the drawings (GL21…): U-value, SHGC, VT, colour.',{}),
('6. Constructions – target U-values for opaque elements (optional).',{}),
('7. Shading – canopies, fins, frames (optional: Claude takes them from plans/elevations).',{}),
('8. Room overrides – correct a name or zone type, or merge/split rooms (optional).',{}),
('',{}),
('Colours',dict(bold=True)),
('Enter colours as hex, e.g. #4285F4. Each zone type and each glass type should have a different colour (used for the DesignBuilder templates).',{}),
('DesignBuilder template Ids',dict(bold=True)),
('Base template Ids refer to the DesignBuilder 7.3 library (ASHRAE 62.1 activity / ASHRAE 90.1 lighting). Claude copies each base into an editable project template named "<Project code> - <Zone type>". If unsure, leave the default.',{}),]
for i,(t,f) in enumerate(lines,1):
    c=ws.cell(i,1,t); c.font=F(**f); c.alignment=Alignment(wrap_text=True)
ws.column_dimensions['A'].width=140
# Project
p=sheet('Project','Project','Key project data. Yellow cells are required.',['Item','Value','Notes / allowed values'],[34,40,70],[
('Project name','Project D Office tower','Free text'),
('Project code (template prefix)','Project D','Short code; custom templates are named "<code> - <type>"'),
('Location name','Ha Noi, Viet Nam',''),
('Latitude (°)',21.03,'North positive'),
('Longitude (°)',105.85,'East positive'),
('Time zone (h from UTC)',7,''),
('Site elevation (m)',10,''),
('DesignBuilder version','7.3','7.3 uses EnergyPlus 9.4'),
('Zone boundary','Internal face of facade','Internal face of facade / Outer facade line / Wall centre-line'),
('Facade system depth (mm)','','Optional: glass line to inner face of mullions. Blank = measured from drawings (typ. 250)'),
('Plan north','Drawing up = North','Or give the angle from drawing-up to true north (° clockwise)'),
('Model floors above as shading?','No','Yes = add the tower above the modelled levels as a shading block (height in Notes)'),
('Notes','','Anything Claude should know (phasing, areas to exclude, double-height spaces…)'),],nrows=13)
dv=DataValidation(type='list',formula1='"Internal face of facade,Outer facade line,Wall centre-line"'); p.add_data_validation(dv); dv.add('B13')
dv=DataValidation(type='list',formula1='"Yes,No"'); p.add_data_validation(dv); dv.add('B16')
# Drawings
d=sheet('Drawings','Drawings provided','One row per file. Plans must show room tags (name + area). Elevations give glazing heights and canopies. Save DWGs as AutoCAD 2018 (AutoCAD 2007 files lose text when converted).',
 ['File name','Drawing type','Levels shown','Facade (elevations)','DWG version','Notes'],[60,18,16,16,16,50],[
 ('24020-Project D - GENERAL ARRANGEMENT PLAN - LEVEL 1 & 2.dwg','Floor plan','L1, L2','','AutoCAD 2018','Example row'),
 ('24020-TEN-PW-2201 - BUILDING ELEVATION 1 & 2.dwg','Elevation','All','N, E','AutoCAD 2018','Elevation 1 = North, 2 = East'),],example_first=True)
dv=DataValidation(type='list',formula1='"Floor plan,Elevation,Section,Facade detail,Other"'); d.add_data_validation(dv); dv.add('B5:B29')
dv=DataValidation(type='list',formula1='"AutoCAD 2018,AutoCAD 2013,AutoCAD 2010,AutoCAD 2007,Unknown"'); d.add_data_validation(dv); dv.add('E5:E29')
# Levels
l=sheet('Levels','Levels to model','One row per floor. FFL = finished floor level. Height = floor-to-floor (used as zone height).',
 ['Level name (as on drawing)','Code','FFL (m)','Floor-to-floor height (m)','Include in model','Notes'],[28,10,10,16,14,50],[
 ('Level 1','L1',0.0,6.0,'Yes',''),('Level 2','L2',6.0,4.0,'Yes','')],nrows=15)
dv=DataValidation(type='list',formula1='"Yes,No"'); l.add_data_validation(dv); dv.add('E5:E19')
# Zone types
ZT=[('Office','Office Buildings - Office--Open Plan',5002,'Common Space, Office - Open plan',3350,'#4285F4',0.054,10.55,'Weekdays',8,18,'Yes','OFFICE, VĂN PHÒNG, WORK'),
('Retail','Retail - Sales (other)',5063,'Common Space, Sales Area',3355,'#FB8C00',0.161,15.50,'All days',9,22,'Yes','RETAIL, SHOP, KINH DOANH'),
('Lobby','Office Buildings - Lobby Main Entry - Office',5049,'Common Space, Lobby - All others',3344,'#FFD600',0.108,9.69,'Weekdays',7,20,'Yes','LOBBY, SẢNH, RECEPTION'),
('Restaurant','Food and Beverage Service - Restaurant dining room',5062,'Common Space, Dining Area - Family dining',3329,'#E53935',0.753,9.58,'All days',10,22,'Yes','RESTAURANT, NHÀ HÀNG, CAFE, DINING'),
('Lift lobby','General - Corridor (used regularly)',5022,'Common Space, Lobby - Elevator',3340,'#7CB342',0,6.89,'Weekdays',7,20,'Yes','LIFT LOBBY, THANG MÁY'),
('Corridor','General - Corridor (used regularly)',5022,'Common Space, Corridor - All others',3322,'#CDDC39',0,7.10,'Weekdays',7,20,'Yes','CORRIDOR, HÀNH LANG'),
('Toilet','Exh/w Assumed Occ/Rp/Ra - WC-public (Scheduled operation<50%)',5090,'Common Space, Restroom - All others',3354,'#00ACC1',0.2,10.55,'Weekdays',8,18,'No (exhaust only)','WC, TOILET, VỆ SINH'),
('Stair','General - Corridor (used irregularly)',5023,'Common Space, Stairwell',3357,'#8E24AA',0,7.43,'Weekdays',7,20,'No','STAIR, THANG, ST-'),
('Plant','Misc. Spaces - Electrical equipment room',5031,'Common Space, Electrical/Mechanical Room',3331,'#8D6E63',0,4.52,'Weekdays',7,20,'No','AHU, PLANT, PL RM, PUMP, EQUIP'),
('Electrical','Misc. Spaces - Electrical equipment room',5031,'Common Space, Electrical/Mechanical Room',3331,'#FF7043',0,4.52,'Weekdays',7,20,'No','ELEC, ĐIỆN, MEP, TEL, DATA'),
('FCC','Office Buildings - Office--Enclosed',5001,'Common Space, Office - Enclosed and <= 250 ft2',3348,'#D81B60',0.054,11.95,'24 h',0,24,'Yes','FCC, CONTROL, SECURITY'),
('Lift shaft','<Unoccupied>',64,'<None>',17,'#9E9E9E',0,0,'None','','','No','SHAFT, LZ, HZ, SL, PKL, FL'),
('Void','<Unoccupied>',64,'<None>',17,'#E0E0E0',0,0,'None','','','Same as space below','VOID, THÔNG TẦNG')]
z=sheet('Zone types','Zone types and templates','One row per space type. Claude creates one editable Activity and one Lighting template per row ("<code> - <Zone type>") from the base templates and gives it the colour. Loads are used in the IDF and are copied from the base template in DesignBuilder. Keywords (comma separated) map drawing room names to the type.',
 ['Zone type','Base Activity template (DesignBuilder)','Activity Id','Base Lighting template (DesignBuilder)','Lighting Id','Colour (hex)','Occupancy (people/m²)','Lighting (W/m²)','Occupied days','From (h)','To (h)','Conditioned','Room-name keywords'],
 [14,44,10,40,10,12,12,11,12,8,8,16,40],ZT,nrows=25)
dv=DataValidation(type='list',formula1='"Weekdays,All days,24 h,None"'); z.add_data_validation(dv); dv.add('I5:I29')
# Glass types
g=sheet('Glass types','Glass types','One row per glass code shown on the drawings/elevations. Values from the facade specification (centre-of-glass or whole-window, say which in Notes). Claude creates a glazing type + glazing template per row.',
 ['Glass code','Description','U-value (W/m²K)','SHGC','VT','Colour (hex)','Where used','Notes'],[12,36,14,10,10,12,30,40],[
 ('GL21','Tower vision glass, laminated insulating',1.3,0.25,0.40,'#1E88E5','Tower facade, L1–L2 S/E/W',''),
 ('GL22','Gap facade dark glass',1.3,0.20,0.30,'#3949AB','Gap facade (south)',''),
 ('GL23','Lobby curtain wall glass',3.0,0.45,0.70,'#43A047','Lobby facade (north) and L1–L2','')],nrows=12)
# Constructions
c=sheet('Constructions','Opaque constructions (optional)','Target U-values. Blank = Claude uses a typical construction and flags it as a placeholder.',
 ['Element','U-value (W/m²K)','Make-up / description','Notes'],[34,16,60,40],[
 ('Curtain-wall spandrel / opaque panel',0.43,'6 mm glass, air cavity, 75 mm mineral wool, 2 mm aluminium back pan','Placeholder used if blank'),
 ('External solid wall','','',''),('Roof','','',''),('Ground floor slab','','',''),('Internal floor','','',''),('Internal partition','','','')],fill=OPT,nrows=8)
# Shading
s=sheet('Shading','Shading elements (optional)','Leave blank and Claude takes canopies, fins and frames from the plans/elevations. Coordinates in drawing mm (Level-1 plan frame), heights in m above Level 1 FFL. Horizontal = flat rectangle X1..X2 × Y1..Y2 at Z bottom. Vertical = plane from (X1,Y1) to (X2,Y2) between Z bottom and Z top. Box = 4 vertical faces of the rectangle.',
 ['Element name','Type','X1 (mm)','Y1 (mm)','X2 (mm)','Y2 (mm)','Z bottom (m)','Z top (m)','Notes'],[34,14,12,12,12,12,12,12,40],[
 ('North glass canopy','Horizontal',15869,266985,76569,275491,6.0,6.0,'Example row')],fill=OPT,example_first=True,nrows=40)
dv=DataValidation(type='list',formula1='"Horizontal,Vertical,Box"'); s.add_data_validation(dv); dv.add('B5:B44')
# Room overrides
r=sheet('Room overrides','Room overrides (optional)','Use to correct what Claude reads from the drawing: rename a room, force a zone type, merge rooms (same New name) or exclude a room.',
 ['Level code','Room name on drawing','New zone name','Zone type','Action','Notes'],[10,30,30,14,14,40],[
 ('L1','P. FCC','FCC','FCC','Keep','Example row')],fill=OPT,example_first=True)
dv=DataValidation(type='list',formula1='"Keep,Rename,Merge,Exclude"'); r.add_data_validation(dv); dv.add('E5:E29')
import os; wb.save(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','templates','DB_model_input.xlsx')); print('ok')
