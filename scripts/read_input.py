"""Read DB_model_input.xlsx into plain dicts. Import from other scripts: from read_input import load_input"""
from openpyxl import load_workbook

def _rows(ws, ncol):
    out = []
    for r in ws.iter_rows(min_row=5, max_col=ncol, values_only=True):
        if r[0] in (None, '') : continue
        out.append(r)
    return out

def hex2rgb(h, default=(160, 160, 160)):
    try:
        h = str(h).strip().lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default

def load_input(path):
    wb = load_workbook(path, data_only=True)
    proj = {str(r[0]).strip(): r[1] for r in _rows(wb['Project'], 2)}
    levels = [dict(name=r[0], code=r[1], ffl=float(r[2]), height=float(r[3]), include=str(r[4]).lower().startswith('y'))
              for r in _rows(wb['Levels'], 5)]
    zt = {}
    ws = wb['Zone types']; hdr = [str(c.value or '').strip().lower() for c in ws[4]]
    def col(*keys):
        for i, h in enumerate(hdr):
            if all(k in h for k in keys): return i
        return None
    X = dict(regular=col('regularly occupied'), equip=col('equipment'), process=col('process load'), fuel=col('process fuel'),
             heat_sp=col('heating setpoint'), cool_sp=col('cooling setpoint'), oa_pp=col('fresh air', 'person'), oa_pa=col('fresh air', 'm²'),
             # v3 columns (optional): display/task lighting, DHW, DB schedule Ids, include in thermal calculations, load source
             display=col('display lighting'), dhw=col('dhw'), sch_occ=col('occupancy schedule'), sch_light=col('lighting schedule'),
             sch_disp=col('display schedule'), sch_eq=col('equipment schedule'), sch_oa=col('fresh-air schedule'), sch_dhw=col('dhw schedule'),
             include=col('include in calculations'), source=col('load source'))
    def num(v):
        try: return float(v)
        except (TypeError, ValueError): return None
    for r in _rows(ws, max(len(hdr), 13)):
        zt[r[0]] = dict(activity_name=r[1], activity_id=str(int(r[2])) if r[2] not in (None, '') else None,
                        lighting_name=r[3], lighting_id=str(int(r[4])) if r[4] not in (None, '') else None,
                        colour=hex2rgb(r[5]), occupancy=float(r[6] or 0), lpd=float(r[7] or 0), days=r[8] or 'None',
                        start=r[9], end=r[10], conditioned=r[11], keywords=[k.strip().upper() for k in str(r[12] or '').split(',') if k.strip()])
        d = zt[r[0]]
        for k, i in X.items():
            v = r[i] if i is not None and i < len(r) else None
            if k == 'regular': d[k] = None if v in (None, '') else str(v).strip().lower().startswith('y')
            elif k == 'include': d[k] = None if v in (None, '') else not str(v).strip().lower().startswith('n')
            elif k in ('fuel', 'source'): d[k] = v or None
            elif k == 'dhw' and i is not None: d[k] = num(v) or 0.0      # v3 rule: DHW off unless a heater serves the space
            elif k.startswith('sch_'): d[k] = None if v in (None, '') else str(int(float(v))) if str(v).replace('.', '', 1).isdigit() else str(v)
            else: d[k] = num(v)
    gl = {}
    for r in _rows(wb['Glass types'], 8):
        if r[2] in (None, ''): continue
        gl[str(r[0]).strip()] = dict(description=r[1] or '', u=float(r[2]), shgc=float(r[3]), vt=float(r[4]), colour=hex2rgb(r[5]), where=r[6], notes=r[7])
    cons = {r[0]: dict(u=r[1], makeup=r[2]) for r in _rows(wb['Constructions'], 4)}
    shading = []
    for r in _rows(wb['Shading'], 9):
        if r[1] in (None, '') or r[2] in (None, '') or str(r[8] or '').lower().startswith('example'): continue
        shading.append(dict(name=r[0], type=r[1], x1=float(r[2]), y1=float(r[3]), x2=float(r[4]), y2=float(r[5]), z0=float(r[6]), z1=float(r[7] if r[7] not in (None, '') else r[6])))
    over = [dict(level=r[0], room=r[1], new=r[2], type=r[3], action=r[4]) for r in _rows(wb['Room overrides'], 6) if not str(r[5] or '').lower().startswith('example')]
    wtypes = []
    if 'Window types' in wb.sheetnames:
        for r in _rows(wb['Window types'], 6):
            if str(r[5] or '').lower().startswith('example'): continue
            wtypes.append(dict(pattern=r[0], glass=r[1], sill=num(r[2]), head=num(r[3]), head_below_ceiling=num(r[4])))
    voids = []
    if 'Voids & openings' in wb.sheetnames:
        for r in _rows(wb['Voids & openings'], 7):
            if str(r[6] or '').lower().startswith('example'): continue
            voids.append(dict(zone=r[0], type=r[1], levels=r[2], z0=num(r[3]), z1=num(r[4]), glass=r[5], notes=r[6]))
    hvac = {}
    if 'HVAC' in wb.sheetnames:
        ws = wb['HVAC']
        for r in ws.iter_rows(min_row=4, max_row=14, max_col=2, values_only=True):
            if r[0] and str(r[0]).strip() not in ('Systems', 'Unit'): hvac[str(r[0]).strip()] = r[1]
    leed = {}
    if 'Energy model & LEED' in wb.sheetnames:
        leed = {str(r[0]).strip(): r[1] for r in _rows(wb['Energy model & LEED'], 2)}
    return dict(hvac_plant=hvac, leed=leed, window_types=wtypes, voids=voids, project=proj, levels=levels, zone_types=zt, glass=gl, constructions=cons, shading=shading, overrides=over)

if __name__ == '__main__':
    import sys, json
    d = load_input(sys.argv[1]); print(json.dumps(d, indent=1, default=str, ensure_ascii=False)[:3000])
