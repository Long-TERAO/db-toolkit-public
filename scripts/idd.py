import re
IDD='/home/claude/tools/EnergyPlus-9.4.0-998c4b761e-Linux-Ubuntu20.04-x86_64/Energy+.idd'
_c={}
def fields(cls):
    if cls in _c: return _c[cls]
    t=open(IDD,encoding='latin1').read()
    m=re.search(r'\n%s,\s*\n(.*?)(?=\n\S[^\n]*,\s*\n)'%re.escape(cls),t,re.S)
    if not m: raise KeyError(cls)
    out=re.findall(r'\\field ([^\n]*)',m.group(1))
    _c[cls]=[f.strip() for f in out]; return _c[cls]
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
def named(cls, **kw):
    fl=fields(cls); nf=[norm(f) for f in fl]; vals=['']*len(fl); last=-1
    for k,v in kw.items():
        i=nf.index(norm(k)); vals[i]=v; last=max(last,i)
    return vals[:last+1]
