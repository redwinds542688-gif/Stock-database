# 兩條規則當進場,接出場算損益(成本來回 0.22%,和 App 虛擬單的手續費 + 稅比例相近)
import pandas as pd, numpy as np
exec(open('model.py').read().split("days=sorted")[0])
days=sorted(D.day.unique()); tr=set(days[:14]); COST=0.22
D['ruleS']=D.candH&(D['離Ka']>0.187)&(D['m_寬度對開盤']<=-18)&(D['m_加權離Kb']>0.155)
D['ruleL']=D.candL&(D['離Ka']<=-0.298)&(D['m_加權近30創新低']>10.5)
def sim(rule,sd,TP,SL,W):
    out=[]
    for (d,c),G in D.groupby(['day','code'],sort=False):
        if not G[rule].any(): continue
        G=G.sort_values('t'); T=G.t.values; h=G.h.values; l=G.l.values; cl=G.c.values; R=G[rule].values
        i=0; n=len(G)
        while i<n:
            if not R[i] or T[i]>'13:20': i+=1; continue
            p=cl[i]; ex=None
            for k in range(i+1,n):
                fav=((p-l[k]) if sd<0 else (h[k]-p))/p*100; adv=((h[k]-p) if sd<0 else (p-l[k]))/p*100
                if SL and adv>=SL: ex=(k,-SL); break
                if TP and fav>=TP: ex=(k,TP); break
                if (W and k-i>=W) or T[k]>='13:24': ex=(k,(cl[k]-p)/p*100*sd); break
            if ex is None: ex=(n-1,(cl[-1]-p)/p*100*sd)
            out.append((d,c,T[i],T[ex[0]],ex[1]-COST)); i=ex[0]+1
    return pd.DataFrame(out,columns=['day','code','te','tx','ret'])
for rule,sd,name in (('ruleS',-1,'做空規則'),('ruleL',1,'做多規則')):
    for TP,SL,W in ((1.0,0.5,60),(1.5,0.75,60),(2.0,1.0,0),(0,1.0,0),(0,1.5,0)):
        R=sim(rule,sd,TP,SL,W)
        if R.empty: print(name,'無'); continue
        a=R[R.day.isin(tr)]; b=R[~R.day.isin(tr)]
        lab=f'停利 {TP}% 停損 {SL}% '+(f'最多 {W} 分' if W else '否則抱到 13:24')
        print(f'{name} {lab}: 訓練 {len(a)} 筆 每筆 {a.ret.mean():+.2f}% 勝率 {(a.ret>0).mean():.0%} | 驗證 {len(b)} 筆 每筆 {b.ret.mean():+.2f}% 勝率 {(b.ret>0).mean():.0%} | 每天 {R.groupby("day").ret.sum().round(1).to_dict()}')
