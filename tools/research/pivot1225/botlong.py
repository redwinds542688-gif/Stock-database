# 見底訊號之後「等它轉強才買」:見底訊號亮 → 之後(還沒破低)收盤站上 VWAP(或站上開盤價 / 比加權轉強)那根買;停損破低,抱到收盤 / 停利
import pandas as pd, numpy as np, itertools
E=pd.read_pickle('bot_events.pkl'); E=E[E.K==5]
D=pd.read_pickle('all2.pkl')[['day','code','t','o','h','l','c','開盤','離VWAP','比加權15']].sort_values(['day','code','t'])
GR={k:G for k,G in D.groupby(['day','code'],sort=False)}
ALL=sorted(D.day.unique()); TR=set(ALL[:14])
def run(S,trig,TP):
    out=[]
    for r in S.sort_values('t').groupby(['day','code']).head(1).itertuples():
        G=GR[(r.day,r.code)]; T=G.t.values; h=G.h.values; l=G.l.values; c=G.c.values; vw=G['離VWAP'].values; op=G['開盤'].values; rs=G['比加權15'].values
        k0=int(np.searchsorted(T,r.t)); e=None
        for k in range(k0,len(G)-1):
            if l[k]<r.lowp: break
            ok={'vwap':vw[k]>0,'open':c[k]>op[k],'rs':rs[k]>0,'now':True}[trig]
            if ok: e=k; break
        if e is None or T[e]>'13:15': continue
        p=c[e]; ret=None
        for j in range(e+1,len(G)):
            if l[j]<r.lowp: ret=(r.lowp/p-1)*100; break
            if TP and h[j]>=p*(1+TP/100): ret=TP; break
        if ret is None: ret=(c[-1]/p-1)*100
        out.append((r.day,ret-0.22,(p/r.lowp-1)*100))
    return pd.DataFrame(out,columns=['day','ret','離低點'])
for (vol,sv,svaft,w30,mv) in ((1.5,1.5,0.5,-12,0.9),(1.5,1.5,0.5,-12,None),(1.5,1.5,0.5,-99,None)):
    S=E[(E.vol>=vol)&(E.sv>=sv)&(E.svaft<=svaft)&(E.bvaft>=1.0)&(E.w30>=w30)]
    if mv: S=S[S.mv>=mv]
    for trig,TP in itertools.product(('now','vwap','open','rs'),(None,1.5,3.0)):
        Q=run(S,trig,TP)
        if len(Q)<15: continue
        a=Q[Q.day.isin(TR)]; b=Q[~Q.day.isin(TR)]
        print(f'見底(寬度30≥{w30} 大盤量≥{mv}) 進場={ {"now":"訊號亮就買","vwap":"等站上VWAP","open":"等站上開盤價","rs":"等比加權轉強"}[trig]} {"停利"+str(TP)+"%" if TP else "抱到收盤"}: {len(Q)} 筆 每筆 {Q.ret.mean():+.2f}% 賺 {(Q.ret>0).mean():.0%} 進場離低點 {Q["離低點"].median():.2f}% | 前14天 {a.ret.mean():+.2f}% / 後6天 {b.ret.mean():+.2f}%',flush=True)
