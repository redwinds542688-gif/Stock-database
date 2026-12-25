# 2026-12-25 12:28 使用者「重點是要看個股參數變化 大環境變化 小環境變化 綜合算一個判定 到底了沒有」
# 見底判定:創當天新低後,每一根(到破低為止、最多 15 根)都算三個分數:個股分 / 大環境分 / 小環境(族群)分 → 綜合分
# 每一塊只用「變化」類參數(從低點到現在變了多少、斜率有沒有轉),用邏輯迴歸算權重(看得懂每項是加分還扣分),20 天輪流驗證
import pandas as pd, numpy as np, sys, json
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
ALL=sorted(D.day.unique()); MAXK=15
STK=['連線斜率變化5','Ka斜變化5','Kb斜變化5','比加權斜5','比加權15變化5','量倍5','帶量漲跌','低後回收比','前5','K實體']
BIG=['m_加權近5','m_加權Ka斜變化5','m_台指近5','m_台指減加權斜5','m_寬度近5','m_寬度Ka斜變化5','m_寬度近30','m_大盤量近15倍','m_大盤委買賣比15','m_加權連線斜率變化5','m_寬度連線斜率變化5']
GRP=['族群近15','族群上漲比15','比族群15','族群方向性']
rows=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    ix=G.index.values; l=G.l.values; h=G.h.values; o=G.o.values; cl=G.c.values; v1=G['量倍1'].values; y=G['昨收'].values[0]; n=len(G)
    if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
    mk=G['m_加權'].values; wd=G['m_寬度'].values; gp=G['族群近15'].values; gu=G['族群上漲比15'].values
    run=np.minimum.accumulate(l); suf=np.minimum.accumulate(l[::-1])[::-1]
    for i in range(1,n-2):
        if not (l[i]<=run[i] and l[i]<run[i-1]): continue
        for K in range(1,MAXK+1):
            k=i+K
            if k>=n-1 or l[k]<l[i]: break
            true=suf[k+1]>=l[i]
            e=dict(idx=ix[k],day=d,code=c,K=K,真=bool(true),離低點=(cl[k]/l[i]-1)*100,
                   個股_反包=float(cl[k]>h[i]),個股_回頭紅K=float(np.mean(cl[i+1:k+1]>o[i+1:k+1])),個股_低點根量倍=float(v1[i]),個股_低後量倍=float(np.nanmean(v1[i+1:k+1])),
                   大環境_加權從低點變化=float(mk[k]-mk[i]) if not np.isnan(mk[k]-mk[i]) else np.nan,
                   大環境_加權離自己這段低=float(mk[k]-np.nanmin(mk[max(0,i-15):k+1])) if np.any(~np.isnan(mk[max(0,i-15):k+1])) else np.nan,
                   大環境_寬度從低點變化=float(wd[k]-wd[i]) if not np.isnan(wd[k]-wd[i]) else np.nan,
                   小環境_族群從低點變化=float(gp[k]-gp[i]) if not np.isnan(gp[k]-gp[i]) else np.nan,
                   小環境_族群上漲比變化=float(gu[k]-gu[i]) if not np.isnan(gu[k]-gu[i]) else np.nan)
            rows.append(e)
R=pd.DataFrame(rows); X=D.loc[R.idx,STK+BIG+GRP].reset_index(drop=True)
X.columns=['個股_'+c for c in STK]+['大環境_'+c[2:] for c in BIG]+['小環境_'+c for c in GRP]
R=pd.concat([R.reset_index(drop=True),X],axis=1)
B={'個股':[c for c in R.columns if c.startswith('個股_')]+['離低點'],'大環境':[c for c in R.columns if c.startswith('大環境_')],'小環境':[c for c in R.columns if c.startswith('小環境_')]}
for b,cs in B.items(): R[cs]=R[cs].fillna(R[cs].median())
print('候選(新低後還沒破的每一根)',len(R),'基準 真最低',f'{R["真"].mean():.0%}')
sc={b:np.zeros(len(R)) for b in B}; tot=np.zeros(len(R)); coefs={b:[] for b in B}
for f in range(5):
    te=set(ALL[f*4:(f+1)*4]); m=R.day.isin(te).values
    Ztr={};Zte={}
    for b,cs in B.items():
        mdl=make_pipeline(StandardScaler(),LogisticRegression(C=0.5,max_iter=500)).fit(R.loc[~m,cs],R.loc[~m,'真'])
        Ztr[b]=mdl.decision_function(R.loc[~m,cs]); Zte[b]=mdl.decision_function(R.loc[m,cs]); sc[b][m]=Zte[b]
        coefs[b].append(dict(zip(cs,mdl[-1].coef_[0])))
    top=LogisticRegression().fit(np.c_[[Ztr[b] for b in B]].T,R.loc[~m,'真'])
    tot[m]=top.decision_function(np.c_[[Zte[b] for b in B]].T)
for b in B: R[b+'分']=sc[b]
R['綜合分']=tot; R.to_pickle('bottom_scores.pkl')
from sklearn.metrics import roc_auc_score
print('各塊單獨的分辨力(AUC,0.5=沒用):',{b:round(roc_auc_score(R['真'],R[b+'分']),3) for b in B},'綜合',round(roc_auc_score(R['真'],R['綜合分']),3))
for b in B:
    cm=pd.DataFrame(coefs[b]).mean().sort_values(); print(f'  {b} 權重(正=越像見底):',' '.join(f'{k.split("_",1)[-1]} {v:+.2f}' for k,v in cm.items()))
# 判定:每個股票日、每個低點,綜合分第一次超過門檻那根 = 「到底了」
print('\n判定「到底了」= 新低後綜合分第一次超過門檻(每個低點只看第一次)')
for q in (0.5,0.7,0.8,0.9,0.95,0.98):
    th=np.quantile(R['綜合分'],q); S=R[R['綜合分']>=th].sort_values('idx')
    S['low']=S.idx-S.K; first=S.groupby(['day','code','low']).head(1); fd=first.groupby(['day','code']).head(1)
    print(f'  門檻=前{100-int(q*100)}%: 每檔每天第一個判定 {len(fd)} 個 準 {fd["真"].mean():.0%} | 離真低點中位 {fd["離低點"].median():.2f}% 晚 {fd["K"].median():.0f} 分 | 全部判定 {len(first)} 個 準 {first["真"].mean():.0%}')
