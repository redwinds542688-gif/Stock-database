# 2026-12-25 12:50「繼續」:看得懂的見底規則(盤中可用),全部創新低的點都當候選(不是只有圓圈),20 天驗證
# 低點 j = 創當天新低那根;到第 K 根(K=3/5)還沒破,且:
#  ① 低點那根量 ≥ A × 前 20 根均量   ② 低點那根主動賣 ≥ B × 前 20 根均主動賣
#  ③ 低點後 K 根平均主動賣 ≤ C × 低點那根主動賣   ④ 低點後 K 根平均主動買 ≥ D × 前 20 根均主動買
#  ⑤ 低點那根 寬度近30 ≥ E   ⑥ 第 K 根 大盤量近15倍 ≥ F
import pandas as pd, numpy as np, os, itertools, sys
D=pd.read_pickle('all2.pkl')[['day','code','t','o','h','l','c','v','昨收','m_寬度近30','m_大盤量近15倍']].sort_values(['day','code','t'])
ALL=sorted(D.day.unique()); TR=set(ALL[:14])
TM={}
for d in ALL:
    f=f'tickmin/{d}.pkl'
    if os.path.exists(f):
        for (c,),g in pd.read_pickle(f).groupby(['code']): TM[(d,c)]=g.set_index('m')
EV=[]   # 先把每個創新低點的量能數字算好,再套不同門檻
for (d,c),G in D.groupby(['day','code'],sort=False):
    tm=TM.get((d,c))
    if tm is None: continue
    l=G.l.values; h=G.h.values; cl=G.c.values; v=G.v.values.astype(float); y=float(G['昨收'].iloc[0]); n=len(G); t=G.t.values
    if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
    A=tm.reindex(t).fillna(0); bv=A.bv.values; sv=A.sv.values
    w30=G['m_寬度近30'].values; mv=G['m_大盤量近15倍'].values
    run=np.minimum.accumulate(l); suf=np.minimum.accumulate(l[::-1])[::-1]; dl=l.min()
    for j in range(10,n-2):
        if not (l[j]<=run[j] and l[j]<run[j-1]): continue
        for K in (3,5):
            k=j+K
            if k>=n-1 or l[j+1:k+1].min()<l[j]: continue
            EV.append(dict(day=d,code=c,K=K,t=t[k],真=bool(suf[k+1]>=l[j]),離低點=(cl[k]/l[j]-1)*100,離真低=(cl[k]/dl-1)*100,
                vol=v[j]/(v[j-20:j].mean()+1e-9),sv=sv[j]/(sv[j-20:j].mean()+1e-9),svaft=sv[j+1:k+1].mean()/(sv[j]+1e-9),bvaft=bv[j+1:k+1].mean()/(bv[j-20:j].mean()+1e-9),
                w30=w30[j],mv=mv[k],ret=(cl[-1]/cl[k]-1)*100-0.22))
E=pd.DataFrame(EV); print('候選(創新低後 K 根沒破)',len(E),' K=3 真',f"{E[E.K==3]['真'].mean():.0%}",' K=5 真',f"{E[E.K==5]['真'].mean():.0%}",flush=True)
def rep(S,name):
    if len(S)<20: return
    a=S[S.day.isin(TR)]; b=S[~S.day.isin(TR)]
    fd=S.sort_values('t').groupby(['day','code']).head(1)
    print(f'{name}: {len(S)} 次 {S.day.nunique()} 天 準 {S["真"].mean():.0%}(前14天 {a["真"].mean():.0%} / 後6天 {b["真"].mean() if len(b) else float("nan"):.0%})| 每檔每天第一次 {len(fd)} 個 準 {fd["真"].mean():.0%} 離真低 {fd["離真低"].median():.2f}% | 做多抱到收盤 {S.ret.mean():+.2f}%',flush=True)
for K in (3,5):
    S=E[E.K==K]
    rep(S,f'K={K} 不加條件')
    for A_,B_,C_,D_,E_,F_ in itertools.product((1.5,2.0),(1.5,2.0),(0.3,0.5),(1.0,),(-12,-20),(0.9,None)):
        m=(S.vol>=A_)&(S.sv>=B_)&(S.svaft<=C_)&(S.bvaft>=D_)&(S.w30>=E_)
        if F_ is not None: m&=S.mv>=F_
        rep(S[m],f'K={K} 量≥{A_} 主動賣爆≥{B_} 後賣≤{C_} 後買≥{D_} 寬度30≥{E_} 大盤量≥{F_}')
