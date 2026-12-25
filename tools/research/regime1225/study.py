import sig,lib,json,sys
from collections import defaultdict
DE={'2026-11-27':.01,'2026-11-30':.10,'2026-12-01':.05,'2026-12-02':.17,'2026-12-03':.12,'2026-12-04':.18,'2026-12-07':.10,'2026-12-08':.06,'2026-12-09':.02,'2026-12-10':.04,'2026-12-11':.07,'2026-12-14':.07,'2026-12-15':.02,'2026-12-16':.12,'2026-12-17':.10,'2026-12-18':.12,'2026-12-21':.08,'2026-12-22':.05,'2026-12-23':.14,'2026-12-24':.03}
typ=lambda d:'震盪' if DE[d]<=.04 else ('趨勢' if DE[d]>=.12 else '中間')
cache={}
def sigs(day,code):
    k=(day,code)
    if k not in cache:
        B=lib.bars(day).get(code); MX=lib.ix(day)
        cache[k]=(B,sig.turns(B,MX) if B else [],sig.exh(B) if B else [])
    return cache[k]
RULES={'R1 逆向轉折(大盤同步)':lambda sd,ev:ev[0]=='t' and ev[2]==-sd and ev[3],
       'R2 順向衰竭(獲利段量縮)':lambda sd,ev:ev[0]=='e' and ev[2]==sd,
       'R3 = R1 或 R2':lambda sd,ev:(ev[0]=='t' and ev[2]==-sd and ev[3]) or (ev[0]=='e' and ev[2]==sd),
       'R4 逆向轉折(含候選)':lambda sd,ev:ev[0]=='t' and ev[2]==-sd}
def run(f):
    T=lib.trades(f); res={r:defaultdict(lambda:[0,0,0,0]) for r in RULES}; det={r:[] for r in RULES}
    for t in T:
        B,TP,EX=sigs(t['day'],t['code'])
        if not B: continue
        ts=[b[0] for b in B]
        evs=sorted([(i,'t',sd,s) for i,sd,s in TP]+[(i,'e',k,None) for i,k in EX])
        for r,fn in RULES.items():
            new=t['vnet']; hit=None
            for i,kd,a,b in evs:
                if ts[i]<=t['te'] or ts[i]>=t['tx']: continue
                if fn(t['sd'],(kd,i,a,b)):
                    px=B[i][4]; new=(px-t['pe'])*t['q']*1000*t['sd']-t['fee']; hit=ts[i]; break
            g=res[r][typ(t['day'])]; g[0]+=1; g[1]+=t['vnet']; g[2]+=new; g[3]+=hit is not None
            if hit: det[r].append((t['day'],t['name'],t['typ'],'多' if t['sd']>0 else '空',t['te'],t['tx'],t['vnet'],hit,round(new)))
    return res,det
f=sys.argv[1]; res,det=run(f)
for r in RULES:
    print(r)
    for k in ('震盪','中間','趨勢'):
        n,a,b,h=res[r][k]; print(f'   {k}: {n} 筆 觸發 {h} 原 {a:+,} → 新 {b:+,.0f}  差 {b-a:+,.0f}')
json.dump(det,open(f.split('/')[-1]+'.det.json','w'),ensure_ascii=False)

def run_be(f, need_strong=True, buf=0.0):
    """R5:逆向轉折(大盤同步)出現後,停損移到進場價(保本);之後收盤回到進場價(多 ≤ / 空 ≥)就出"""
    T=lib.trades(f); g=defaultdict(lambda:[0,0,0,0]); det=[]
    for t in T:
        B,TP,EX=sigs(t['day'],t['code'])
        if not B: continue
        ts=[b[0] for b in B]; new=t['vnet']; hit=None
        arm=[i for i,sd,s in TP if sd==-t['sd'] and (s or not need_strong) and t['te']<ts[i]<t['tx']]
        if arm:
            for k in range(arm[0],len(B)):
                if ts[k]>=t['tx']: break
                c=B[k][4]
                if (c-t['pe'])*t['sd']<=-buf*t['pe']/100:
                    new=(c-t['pe'])*t['q']*1000*t['sd']-t['fee']; hit=ts[k]; break
        x=g[typ(t['day'])]; x[0]+=1; x[1]+=t['vnet']; x[2]+=new; x[3]+=hit is not None
        if hit: det.append((t['day'],t['name'],t['typ'],'多' if t['sd']>0 else '空',t['te'],t['tx'],t['vnet'],ts[arm[0]],hit,round(new),round(new-t['vnet'])))
    return g,det
if len(sys.argv)>2:
    for ns in (True,False):
        g,det=run_be(f,ns)
        print('R5 保本', '大盤同步' if ns else '含候選')
        for k in ('震盪','中間','趨勢'):
            n,a,b,h=g[k]; print(f'   {k}: {n} 筆 觸發 {h} 原 {a:+,} → 新 {b:+,.0f}  差 {b-a:+,.0f}')
        if ns: json.dump(det,open(f.split('/')[-1]+'.be.json','w'),ensure_ascii=False)
