# 盤中可用版本:某根創當天新高(量倍1 ≥ V)→ 等 2 根:收盤比高點低 ≥ X%、高後回收比 ≤ R、價在 VWAP 下 → 做空點
# 看:這個高點最後真的是當天最高的比例;從訊號那根收盤做空,之後再創新高前最多跌多少、收盤時賺賠
import pandas as pd, numpy as np, sys
D=pd.read_pickle('all2.pkl')[['day','code','t','o','h','l','c','昨收','量倍1','高後回收比','離VWAP']].sort_values(['day','code','t'])
days=sorted(D.day.unique())
def run(V,X,R,K=2,vw=True):
    out=[]
    for (d,c),G in D.groupby(['day','code'],sort=False):
        h=G.h.values; l=G.l.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['高後回收比'].values; vwap=G['離VWAP'].values; y=G['昨收'].values[0]; t=G.t.values
        mx=np.maximum.accumulate(h); n=len(G); dh=h.max(); used=-1
        if y and (dh/y-1)*100>=7.0: continue   # 使用者:超過 +7% 不列入
        for i in range(1,n-K-1):
            if h[i]<mx[i] or h[i]<=mx[i-1] or v1[i]<V or i<=used: continue
            if y and (h[i]/y-1)*100>=7.0: continue
            k=i+K
            if h[i+1:k+1].max()>h[i]: continue          # 這 K 根裡又創新高 → 不是
            if (cl[k]/h[i]-1)*100>-X or not (rb[k]<=R) or (vw and not vwap[k]<0): continue
            later=h[k+1:]; brk=np.where(later>h[i])[0]; end=k+1+brk[0] if len(brk) else n
            dd=(1-l[k+1:end].min()/cl[k])*100 if end>k+1 else 0
            out.append((d,c,t[i],t[k],h[i]==dh,dd,(cl[k]-cl[-1])/cl[k]*100,len(brk)>0)); used=end
    return pd.DataFrame(out,columns=['day','code','高點','訊號','真最高','再創新高前最多跌%','做空抱到收盤%','之後被突破'])
for V in (2.0,3.0):
    for X in (0.5,0.8):
        for R in (0.2,0.34):
            for vw in (True,False):
                Q=run(V,X,R,vw=vw); a=Q[Q.day.isin(days[:14])]; b=Q[~Q.day.isin(days[:14])]
                print(f'量倍≥{V} 2根後低≥{X}% 回收≤{R} {"VWAP下" if vw else "不看VWAP"}: {len(Q)} 次 | 真最高 {Q["真最高"].mean():.0%}(前14天 {a["真最高"].mean():.0%} / 後6天 {b["真最高"].mean():.0%})| 沒被突破 {1-Q["之後被突破"].mean():.0%} | 抱到收盤 每筆 {Q["做空抱到收盤%"].mean():+.2f}% 賺 {(Q["做空抱到收盤%"]>0.22).mean():.0%}(後6天 {b["做空抱到收盤%"].mean():+.2f}%)',flush=True)
