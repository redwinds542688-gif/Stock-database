# 盤中版(和最高點同一套反過來):某根爆量創當天新低(量倍1 ≥ V)→ 等 2 根:沒再破低、收盤比低點高 ≥ X%、低後回收比 ≤ R(彈上來沒吐回去)、站上 VWAP(可選)→ 做多點
import pandas as pd, numpy as np
D=pd.read_pickle('all2.pkl')[['day','code','t','o','h','l','c','昨收','量倍1','低後回收比','離VWAP','m_寬度近30','m_寬度對10前']].sort_values(['day','code','t'])
days=sorted(D.day.unique())
def run(V,X,R,K=2,vw=True,BW=None,BT=None):
    out=[]
    for (d,c),G in D.groupby(['day','code'],sort=False):
        h=G.h.values; l=G.l.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['低後回收比'].values; vwap=G['離VWAP'].values; bw=G['m_寬度近30'].values; bt=G['m_寬度對10前'].values; y=G['昨收'].values[0]; t=G.t.values
        mn=np.minimum.accumulate(l); n=len(G); dl=l.min(); used=-1
        for i in range(1,n-K-1):
            if l[i]>mn[i] or l[i]>=mn[i-1] or v1[i]<V or i<=used: continue
            if y and (l[i]/y-1)*100<=-9.4: continue
            k=i+K
            if l[i+1:k+1].min()<l[i]: continue
            if BW is not None and not (bw[i]>BW): continue
            if BT is not None and not (bt[k]>BT): continue
            if (cl[k]/l[i]-1)*100<X or not (rb[k]<=R) or (vw and not vwap[k]>0): continue
            later=l[k+1:]; brk=np.where(later<l[i])[0]; end=k+1+brk[0] if len(brk) else n
            up=(h[k+1:end].max()/cl[k]-1)*100 if end>k+1 else 0
            out.append((d,c,t[i],t[k],l[i]==dl,up,(cl[-1]-cl[k])/cl[k]*100,len(brk)>0)); used=end
    return pd.DataFrame(out,columns=['day','code','低點','訊號','真最低','再破低前最多漲%','做多抱到收盤%','之後被跌破'])
import itertools
for V,X,R,vw,BW,BT in itertools.product((2.0,3.0),(0.5,),(0.34,),(False,True),(None,-10,-5,0),(None,0)):
    Q=run(V,X,R,vw=vw,BW=BW,BT=BT)
    if len(Q)<30: print(V,BW,BT,vw,'太少',len(Q)); continue
    a=Q[Q.day.isin(days[:14])]; b=Q[~Q.day.isin(days[:14])]
    print(f'量倍≥{V} {"VWAP上" if vw else "不看VWAP"} 寬度近30>{BW} 寬度對10前>{BT}: {len(Q)} 次 {Q.day.nunique()} 天 | 真最低 {Q["真最低"].mean():.0%} | 抱到收盤 每筆 {Q["做多抱到收盤%"].mean():+.2f}% 賺 {(Q["做多抱到收盤%"]>0.22).mean():.0%}(前14天 {a["做多抱到收盤%"].mean():+.2f}% / 後6天 {b["做多抱到收盤%"].mean():+.2f}%)| 再破低前最多漲 {Q["再破低前最多漲%"].mean():.2f}%',flush=True)
