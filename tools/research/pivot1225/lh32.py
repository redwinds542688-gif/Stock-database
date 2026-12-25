# 隨意空 主導$:同時 ≤12 檔、500 萬(當日買賣成交 + 未平倉漲停預留 + 新單(進場+漲停)×張)、20 萬分級張數、一分一檔(規則優先序)
import sys, os, re, math, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
exec(open('lh12.py',encoding='utf-8').read().split('for side,nm in')[0].replace("A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True)","A=pd.concat([(lambda d:d[(d.side==-1)&(d.是當天極值>=1)])(pd.read_pickle(f)) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True)"))
R[-1]={"H1b":['m_台指≤-0.621','低後回收比≥0.4','m_加權對60前_Δ5≤-0.541','是當天極值≥1'],
 "H2b":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥7','m_台指近30創新低≥2','是當天極值≥1'],
 "H3c":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥5','m_加權近30創新高_Δ5≤0','Ka斜變化5≤-0.629','是當天極值≥1'],
 "H3b":['離Kb≤-0.041','m_寬度≤40.8','m_加權近30創新高_Δ5≤0','Kb斜變化5≤-0.0931','m_台指近5≤-0.489','是當天極值≥1'],
 "N2b":['m_加權同向數≤-2','方向性_Δ5≤-0.202','極點離Ka≥1.06','K振幅≥0.637','是當天極值≥1'],
 "N5a":['離今低_Δ5≤-1.49','m_加權對30前_Δ5≥0.149','K長度倍≤0.831','後5主動比≥1.53','是當天極值≥1'],
}
X=A[A.side==-1].reset_index(drop=True)
def cm(c):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
PRI={"H2b":0,"H1b":1,"H3c":2,"H3b":3,"N2a":5,"N2b":5,"N5a":6,"H4b":4,**{f'N{i}':3+i for i in range(1,30)}}
U=np.zeros(len(X),bool); which=np.array(['']*len(X),dtype=object)
for rn,cs in R[-1].items():
    m=np.logical_and.reduce([cm(c) for c in cs]); which[m&~U]=rn; U|=m
S=X[U].assign(規則=which[U]).sort_values(['day','code','t']).drop_duplicates(['day','code']).reset_index(drop=True)
ARM,SLOTS,AMT=3.0,12,5_000_000
def lim_up(y): v=y*1.1; t=V.tick(v); return math.floor(v/t+1e-9)*t
trades=[]; TB={}
for r in S.itertuples():
    if r.day not in TB: TB={r.day:V.read_bars(r.day,{})}
    tb=TB[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code); y=V._prev_close(r.day,r.code)
    o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float)
    end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1); i0=T.index(r.t); ie=T.index(r.t_ext); hi=h[ie]; ei=i0+1
    if ei>end or T[ei]>'13:10': continue
    e=o[ei]; x=None
    for q in range(ei,end+1):
        if h[q]>hi: x,xt,w=hi,T[q],'破高'; break
        if (e-l[ei:q+1].min())/e*100>=ARM and l[q]>ka[q] and c[q]>o[q]: x,xt,w=c[q],T[q],'整根K在Ka上'; break
    if x is None: x,xt,w=c[end],T[end],'13:24'
    trades.append(dict(day=r.day,code=r.code,t=T[ei],xt=xt,e=e,x=x,why=w,規則=r.規則,pri=PRI[r.規則],lu=lim_up(y),正解=r.正解,A=bool((r.後5主動比>=1.78) and (r.m_加權對10前>=-0.625))))
Tr=pd.DataFrame(trades)
def lots_of(e): return V.NEW(e) or 1
def net(e,x,n): return V.vnet_short(e,x,n)
Tr['張']=Tr.e.map(lots_of); Tr['不限額$']=[net(a,b,n) for a,b,n in zip(Tr.e,Tr.x,Tr.張)]

def sim(KA,KB):
    rows=[]
    for d,G in Tr.groupby('day'):
        G=G.sort_values(['t','pri']); held=[]; turnover=0.0
        for r in G.itertuples():
            for hh in [z for z in held if z['xt']<=r.t]: held.remove(hh)
            nov=any(z['ov'] for z in held)
            if len(held)>=SLOTS-(1 if nov else 0): continue
            reserve=sum(z['n']*z['lu']*1000 for z in held)
            n=V.NEW(r.e); ov=False
            if n: n=max(1,int(round(n*(KA if r.A else KB))))
            else:
                if r.e*1000<=400000 and len(held)<4 and not nov: n,ov=1,True
                else: continue
            while n>=1 and turnover+reserve+(r.e+r.lu)*1000*n>AMT: n-=1
            if n<1: continue
            turnover+=(r.e+r.x)*1000*n; held.append(dict(xt=r.xt,n=n,lu=r.lu,ov=ov))
            rows.append(dict(day=d,code=r.code,t=r.t,e=r.e,x=r.x,張=n,A=r.A,主導=net(r.e,r.x,n)))
    return pd.DataFrame(rows)
print('A 級 = 後5主動比≥1.78 且 m_加權對10前≥-0.625;A 級張數×KA,其他×KB')
for KA,KB in ((1,1),(1.5,1),(2,1),(3,1),(2,0.5),(3,0.5),(1,0)):
    M=sim(KA,KB); dd=M.groupby('day').主導.sum()
    a=M[M.A]; b=M[~M.A]
    pp=[M[M.day<='2026-11-24'],M[M.day>='2026-11-25']]
    print(f'KA {KA} KB {KB}: {len(M)} 筆 合計 {M.主導.sum():+,.0f} 勝 {(M.主導>0).mean():.0%} | A級 {len(a)} 筆 {a.主導.sum():+,.0f} 勝 {(a.主導>0).mean():.0%} | 其他 {len(b)} 筆 {b.主導.sum():+,.0f} 勝 {(b.主導>0).mean():.0%} | 驗證 {pp[0].主導.sum():+,.0f} 開發 {pp[1].主導.sum():+,.0f} | 輸天 {(dd<0).sum()}/{len(dd)} 最差 {dd.min():+,.0f} 最好 {dd.max():+,.0f}',flush=True)
