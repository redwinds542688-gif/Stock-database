# 2026-12-25 12:22 使用者「再找 能否找出更接近的」:低點 / 高點訊號要更快、離真正的點更近。
# 候選:創當天新低(新高)後 K 根沒破(K=1/2/3/5);加「從低點以來的過程」特徵 + 大盤同步特徵;模型 20 天輪流驗證
# 報告:準確率、離真正最低(最高)多少 %、晚幾分鐘、有多少股票日抓到
import pandas as pd, numpy as np, sys
from sklearn.ensemble import HistGradientBoostingClassifier
side=sys.argv[1]   # L / H
Ks=[int(x) for x in sys.argv[2:]]
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','族群檔數'}
F=[c for c in D.columns if c not in skip and D[c].dtype!=object]
ALL=sorted(D.day.unique()); sg=1 if side=='H' else -1
rows=[]; extra=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    ix=G.index.values; h=G.h.values; l=G.l.values; o=G.o.values; cl=G.c.values; v1=G['量倍1'].values; kz=G['K振幅'].values
    mk=G['m_加權'].values; wd=G['m_寬度'].values if 'm_寬度' in G else np.full(len(G),np.nan); y=G['昨收'].values[0]; n=len(G)
    if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
    P=h if side=='H' else l
    run=np.maximum.accumulate(P) if side=='H' else np.minimum.accumulate(P)
    suf=(np.maximum.accumulate(P[::-1])[::-1] if side=='H' else np.minimum.accumulate(P[::-1])[::-1])
    ext=P.max() if side=='H' else P.min()
    mkf=np.where(np.isnan(mk),np.nan,mk)
    for i in range(1,n-2):
        if side=='H' and not (P[i]>=run[i] and P[i]>run[i-1]): continue
        if side=='L' and not (P[i]<=run[i] and P[i]<run[i-1]): continue
        for K in Ks:
            k=i+K
            if k>=n-1: continue
            seg=P[i+1:k+1]
            if (side=='H' and seg.max()>P[i]) or (side=='L' and seg.min()<P[i]): continue
            true=(suf[k+1]<=P[i]) if side=='H' else (suf[k+1]>=P[i])
            # 從極值以來的過程
            mv=(cl[k]/P[i]-1)*100*(-sg)                           # 已經離開極值多少%(順著回頭方向為正)
            red=np.mean((cl[i+1:k+1]>o[i+1:k+1]) if side=='L' else (cl[i+1:k+1]<o[i+1:k+1]))
            back=(cl[k]>h[i]) if side=='L' else (cl[k]<l[i])        # 反包極值那根
            vmax_after=np.nanmax(v1[i+1:k+1]); v_ext=v1[i]; kz_ext=kz[i]
            # 大盤:加權在這段的極值時間 vs 個股極值時間;加權離它自己這段極值回頭多少
            mw=mkf[max(0,i-15):k+1]
            if np.all(np.isnan(mw)): mlag=np.nan; mrb=np.nan; mmv=np.nan
            else:
                j=int(np.nanargmax(mw) if side=='H' else np.nanargmin(mw)); mlag=(max(0,i-15)+j)-i
                mrb=(mkf[k]-mw[j])*(-sg); mmv=(mkf[k]-mkf[i])*(-sg)
            rows.append((ix[k],ix[i],d,c,K,bool(true),mv,red,int(back),vmax_after,v_ext,kz_ext,mlag,mrb,mmv,abs(P[i]/ext-1)*100))
R=pd.DataFrame(rows,columns=['idx','iext','day','code','K','真','離極值%','回頭K比例','反包','極值後最大量倍','極值根量倍','極值根振幅','大盤極值時差','大盤回頭','大盤同段走','極值離真正%'])
EX=['離極值%','回頭K比例','反包','極值後最大量倍','極值根量倍','極值根振幅','大盤極值時差','大盤回頭','大盤同段走']
X=D.loc[R.idx,F].reset_index(drop=True); R=pd.concat([R.reset_index(drop=True),X],axis=1)
FF=F+EX
print(f'===== {"最高點(做空 / 多單停利)" if side=="H" else "最低點(空單停利 / 做多)"}')
for K in Ks:
    S=R[R.K==K].reset_index(drop=True); Pp=np.zeros(len(S))
    for f in range(5):
        te=set(ALL[f*4:(f+1)*4]); m=S.day.isin(te).values
        mdl=HistGradientBoostingClassifier(max_depth=5,max_iter=300,learning_rate=.05,min_samples_leaf=80,l2_regularization=1.0).fit(S.loc[~m,FF],S.loc[~m,'真'])
        Pp[m]=mdl.predict_proba(S.loc[m,FF])[:,1]
    S['p']=Pp; S.to_pickle(f'closer_{side}_K{K}.pkl')
    ndays=S.groupby(['day','code']).ngroups
    out=[]
    for q in (0.02,0.05,0.1,0.2):
        th=S.p.quantile(1-q); T=S[S.p>=th]; tt=T[T['真']]
        # 每個股票日只算第一個亮的訊號
        first=T.sort_values('idx').groupby(['day','code']).head(1)
        out.append(f'前{int(q*100)}%: 準 {first["真"].mean():.0%}(第一個訊號,{len(first)} 個股票日)離極值 {first["離極值%"].median():.2f}% 晚 {K} 分')
    print(f'等 {K} 根(基準 真 {S["真"].mean():.0%},{ndays} 個股票日有候選):\n   '+'\n   '.join(out),flush=True)
