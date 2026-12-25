# 盤中版(和最高點同一套反過來):某根爆量創當天新低(量倍1 ≥ V)→ 等 2 根:沒再破低、收盤比低點高 ≥ X%、低後回收比 ≤ R(彈上來沒吐回去)、站上 VWAP(可選)→ 做多點
import pandas as pd, numpy as np
D=pd.read_pickle('all2.pkl')[['day','code','t','o','h','l','c','昨收','量倍1','低後回收比','離VWAP']].sort_values(['day','code','t'])
days=sorted(D.day.unique())
def run(V,X,R,K=2,vw=True):
    out=[]
    for (d,c),G in D.groupby(['day','code'],sort=False):
        h=G.h.values; l=G.l.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['低後回收比'].values; vwap=G['離VWAP'].values; y=G['昨收'].values[0]; t=G.t.values
        mn=np.minimum.accumulate(l); n=len(G); dl=l.min(); used=-1
        if y and (dl/y-1)*100<=-7.0: continue   # 使用者:超過 −7% 不列入
        for i in range(1,n-K-1):
            if l[i]>mn[i] or l[i]>=mn[i-1] or v1[i]<V or i<=used: continue
            if y and (l[i]/y-1)*100<=-7.0: continue
            k=i+K
            if l[i+1:k+1].min()<l[i]: continue
            if (cl[k]/l[i]-1)*100<X or not (rb[k]<=R) or (vw and not vwap[k]>0): continue
            later=l[k+1:]; brk=np.where(later<l[i])[0]; end=k+1+brk[0] if len(brk) else n
            up=(h[k+1:end].max()/cl[k]-1)*100 if end>k+1 else 0
            out.append((d,c,t[i],t[k],l[i]==dl,up,(cl[-1]-cl[k])/cl[k]*100,len(brk)>0)); used=end
    return pd.DataFrame(out,columns=['day','code','低點','訊號','真最低','再破低前最多漲%','做多抱到收盤%','之後被跌破'])
for V in (2.0,3.0):
    for X in (0.5,0.8):
        for R in (0.2,0.34):
            for vw in (True,False):
                Q=run(V,X,R,vw=vw)
                if Q.empty: print(V,X,R,vw,'無'); continue
                a=Q[Q.day.isin(days[:14])]; b=Q[~Q.day.isin(days[:14])]
                print(f'量倍≥{V} 2根後高≥{X}% 吐回≤{R} {"VWAP上" if vw else "不看VWAP"}: {len(Q)} 次 | 真最低 {Q["真最低"].mean():.0%}(前14天 {a["真最低"].mean():.0%} / 後6天 {b["真最低"].mean():.0%})| 抱到收盤 每筆 {Q["做多抱到收盤%"].mean():+.2f}% 賺 {(Q["做多抱到收盤%"]>0.22).mean():.0%}(前14天 {a["做多抱到收盤%"].mean():+.2f}% / 後6天 {b["做多抱到收盤%"].mean():+.2f}%)',flush=True)
