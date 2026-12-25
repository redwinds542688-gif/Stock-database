# 最低點規則改出場:停利 TP% / 停損 = 跌破那個低點 / 否則收盤出(扣成本 0.22%)
import pandas as pd, numpy as np, itertools
D=pd.read_pickle('all2.pkl')[['day','code','t','o','h','l','c','昨收','量倍1','低後回收比','離VWAP']].sort_values(['day','code','t'])
days=sorted(D.day.unique()); TR=set(days[:14])
def run(V,X,R,TP,vw,K=2):
    out=[]
    for (d,c),G in D.groupby(['day','code'],sort=False):
        h=G.h.values; l=G.l.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['低後回收比'].values; vwap=G['離VWAP'].values; y=G['昨收'].values[0]
        mn=np.minimum.accumulate(l); n=len(G); used=-1
        if y and (l.min()/y-1)*100<=-7.0: continue   # 使用者:超過 −7% 不列入
        for i in range(1,n-K-1):
            if l[i]>mn[i] or l[i]>=mn[i-1] or v1[i]<V or i<=used: continue
            if y and (l[i]/y-1)*100<=-7.0: continue
            k=i+K
            if l[i+1:k+1].min()<l[i] or (cl[k]/l[i]-1)*100<X or not (rb[k]<=R) or (vw and not vwap[k]>0): continue
            p=cl[k]; r=None
            for j in range(k+1,n):
                if l[j]<l[i]: r=(l[i]/p-1)*100; break
                if h[j]>=p*(1+TP/100): r=TP; break
            if r is None: r=(cl[-1]/p-1)*100; j=n-1
            out.append((d,r-0.22)); used=j
    return pd.DataFrame(out,columns=['day','ret'])
for V,TP,vw in itertools.product((2.0,3.0),(0.8,1.0,1.5,2.0),(False,True)):
    Q=run(V,0.5,0.34,TP,vw); a=Q[Q.day.isin(TR)]; b=Q[~Q.day.isin(TR)]
    print(f'量倍≥{V} 停利{TP}% {"VWAP上" if vw else "不看VWAP"}: {len(Q)} 次 每筆 {Q.ret.mean():+.2f}% 賺 {(Q.ret>0).mean():.0%} | 前14天 {a.ret.mean():+.2f}% / 後6天 {b.ret.mean():+.2f}%',flush=True)
