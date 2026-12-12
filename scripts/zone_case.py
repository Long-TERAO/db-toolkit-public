"""Zone names: capitalise the first letter of each word only (user rule, 27 Nov 2026): 'L5 OFFICE 2' -> 'L5 Office 2'.
Kept as written: the level code, tokens with digits (HZ1-HZ2, ST-01, LZ1-LZ3, FL5), and true acronyms (AHU, WC, MEP, VIP, ...)."""
import re
ACR = {'AHU', 'WC', 'MEP', 'VIP', 'FF', 'CCTV', 'MDF', 'IBS', 'IT', 'FCC', 'TCB', 'CEO', 'BOD', 'BOM', 'CM', 'VCM', 'SSL', 'PL', 'HCAP', 'TUM', 'DHW', 'LZ', 'HZ', 'FL', 'SL', 'PKL', 'OA', 'RT'}
def tok(w):
    if not w: return w
    if any(c.isdigit() for c in w) or w.upper() in ACR: return w.upper() if w.upper() in ACR else w
    # keep punctuation inside a word: SER.LIFT -> Ser.Lift, (MUSEUM) -> (Museum), RECIVING -> Reciving
    return re.sub(r"[A-Za-z]+", lambda m: m.group(0)[0].upper() + m.group(0)[1:].lower(), w)
def title(name):
    parts = name.split(' ')
    if re.match(r'^(B\d+|L\d+|GF|LG|UG|RF|M\d*)$', parts[0]): return parts[0] + ' ' + ' '.join(tok(p) for p in parts[1:])   # GF added (Project F)
    return ' '.join(tok(p) for p in parts)
if __name__ == '__main__':
    for n in ['L5 OFFICE 2', 'B2 SER.LIFT LOBBY HOTEL', 'L5 LIFT SHAFT HZ1-HZ2', 'B2 RAW WATER TANK (MUSEUM)', 'L1 WC', 'B2 MDF & IBS', 'L22 BOM OFFICE (20 SEATS)', 'L2 MEETING ROOM 1', 'L5 PL RM', 'B2 VIP & FF LIFT LOBBY', 'L3 STAIR ST-01', 'B2 2D GALLERY STORAGE']:
        print(n, '->', title(n))
