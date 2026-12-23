import json,glob,itertools,sys
T=[]
for f in sorted(glob.glob('*_軌跡.json')):
    for r in json.load(open(f)):
        if r['類型']!='新空': continue
        e=r['進場價']; xt=r['出場時間']; xp=r['出場價']
        bars=[b for b in r['根'] if b['相對訊號根']>=1 and b['t']<=xt]
        T.append(dict(id=(r['日期'][5:],r['名稱']),e=e,xp=xp,win=r['結果']=='贏',bars=bars))
def feat(b,e):
    s=b['個股']; m=b['盤']
    g=lambda d,k:d.get(k) if isinstance(d.get(k),(int,float)) else None
    return {'虧':(s['c']/e-1)*100,'離Kb':g(s,'離Kb'),'Ka斜':g(s,'Ka斜'),'比加權15':g(s,'比加權15'),'量倍5':g(s,'量倍5'),'OBV減Oc':g(s,'OBV減Oc'),
            '加權近15':g(m,'加權近15'),'台指近15':g(m,'台指近15'),'寬度近15':g(m,'寬度近15'),'離VWAP':g(s,'離VWAP')}
for t in T: t['F']=[feat(b,t['e']) for b in t['bars']]
def sim(t,cond,N,mode):
    run=0
    for i,(b,F) in enumerate(zip(t['bars'],t['F'])):
        run=run+1 if cond(F) else 0
        if run>=N:
            if mode=='即出': return b['個股']['c']
            # 回本出:之後回到進場價就出(做空:價格 <= e 時出在 max(e, 開盤)… 這裡註記時價在成本上方 → 跌回進場價出;在下方 → 漲回進場價出)
            above=b['個股']['c']>t['e']
            for b2 in t['bars'][i+1:]:
                s=b2['個股']
                if above and s['l']<=t['e']: return max(t['e'],s['o']) if s['o']<t['e'] else t['e']
                if not above and s['h']>=t['e']: return t['e'] if s['o']<t['e'] else s['o']
            return None
    return None
K=['虧','離Kb','Ka斜','比加權15','量倍5','OBV減Oc','加權近15','台指近15','寬度近15','離VWAP']
import statistics
qs={k:sorted(set(round(v,2) for t in T for F in t['F'] for v in [F[k]] if v is not None)) for k in K}
def grid(k):
    v=qs[k]; return [v[int(len(v)*p)] for p in (0.5,0.6,0.7,0.8,0.9,0.95)]
out=[]
for k1,k2 in itertools.combinations(K,2):
    for a in grid(k1):
        for b in grid(k2):
            cond=lambda F,a=a,b=b,k1=k1,k2=k2: F[k1] is not None and F[k2] is not None and F[k1]>=a and F[k2]>=b
            for N in (1,2,3):
                for mode in ('即出','回本出'):
                    gain=0; hurt=0; hit=[]
                    for t in T:
                        x=sim(t,cond,N,mode)
                        if x is None: continue
                        d=(t['xp']-x)/t['e']*100   # 做空:新出場價低於原出場價 = 多賺
                        gain+=d
                        if t['win'] and d<-1e-9: hurt+=1
                        hit.append((t['id'],round(d,2)))
                    if hurt==0 and gain>0: out.append((round(gain,2),k1,a,k2,b,N,mode,hit))
out.sort(key=lambda z:-z[0])
for o in out[:15]: print(o)
print('總共',len(out))
