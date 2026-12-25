import json,csv,re,os
U='/mnt/user-data/uploads/'
mm=lambda t:int(t[:2])*60+int(t[3:5])
DAYS=['2026-11-27','2026-11-30','2026-12-01','2026-12-02','2026-12-03','2026-12-04','2026-12-07','2026-12-08','2026-12-09','2026-12-10','2026-12-11','2026-12-14','2026-12-15','2026-12-16','2026-12-17','2026-12-18','2026-12-21','2026-12-22','2026-12-23','2026-12-24']
_bc={}
def bars(day):
    if day in _bc: return _bc[day]
    D={}
    for r in csv.DictReader(open(U+f'bridge/bars_yuanta/{day}.csv',encoding='utf-8')):
        t=r['time'][:5]
        if '09:00'<=t<='13:30': D.setdefault(r['code'],{})[t]=(float(r['open']),float(r['high']),float(r['low']),float(r['close']),float(r['volume']))
    _bc[day]={c:sorted((t,)+v for t,v in d.items()) for c,d in D.items()}; return _bc[day]
def ix(day):
    j=json.load(open(U+f'engine_data/ix_live/{day}.json')); y=float(j['y']); return {t[:5]:(float(v)/y-1)*100 for t,v in j['m'].items()}
RX=re.compile(r'(\S+) (\d{4,6}[A-Z]?) (?:出場|停利|停損|移平|出)'); RB=re.compile(r'(\d\d:\d\d) 做(多|空) (\d\d:\d\d) 進 ([\d.]+) → 現價 ([\d.]+) · (\d+)張')
def trades(f):
    B=json.load(open(f,encoding='utf-8')); out=[]
    for d in DAYS:
        for x in B.get(d,[]):
            m=RX.search(x['title']); b=RB.search(x['body'])
            if not (m and b): continue
            sd=1 if b.group(2)=='多' else -1; pe,px,q=float(b.group(4)),float(b.group(5)),int(b.group(6))
            gross=(px-pe)*q*1000*sd
            out.append(dict(day=d,code=m.group(2),name=m.group(1),sd=sd,te=b.group(3),tx=b.group(1),pe=pe,px=px,q=q,vnet=x['vnet'],fee=gross-x['vnet'],typ=x.get('typ'),why=x.get('why')))
    return out
def eff(xs):
    p=sum(abs(xs[i]-xs[i-1]) for i in range(1,len(xs))); return abs(xs[-1]-xs[0])/p if p else None
