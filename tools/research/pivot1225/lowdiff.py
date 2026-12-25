# 空單期間候選低點(853 個):真低 vs 假低 差在哪;補特徵:進場後跌幅、離 VWAP、低點前跌了幾根、離昨低
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
C=pd.read_pickle('low5k_cand.pkl'); B=pd.read_pickle('kb_result.pkl'); B=B[B.combo=='V0_cont_t0'][['day','code','e','t']]
C=C.merge(B,on=['day','code'],how='left'); TBd={}; ex=[]
for r in C.itertuples():
    if r.day not in TBd: TBd={r.day:V.read_bars(r.day,{})}
    tb=TBd[r.day][r.code]; T=[q[0] for q in tb]; i=T.index(r.低點); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb]); v=np.array([q[5] for q in tb])
    vw=(np.cumsum((h+l+c)/3*v)/np.cumsum(v))[i]; pb=V._pbar(r.day,r.code); yl=min(q[3] for q in pb) if pb else np.nan
    ex.append(dict(進場後跌幅=(r.e-r.低)/r.e*100,離VWAP=(r.低/vw-1)*100,離昨低=(r.低/yl-1)*100 if yl==yl else np.nan,進場後幾根=i-T.index(r.t),當天最低=r.低<=l[:i].min()))
C=pd.concat([C.reset_index(drop=True),pd.DataFrame(ex)],axis=1); C.to_pickle('lowdiff.pkl')
cols=['跌幅昨收','進場後跌幅','離Kb低','離VWAP','離昨低','進場後幾根','低前3根賣倍','後5賣倍','後5買賣比','後5大賣','後5大買','後5漲','後5量比']
print('真低',C.真低.sum(),'/',len(C)); print(C.groupby('真低')[cols].median().T.round(2).to_string())
print('\n各特徵分組 真低比例(四分位):')
for k in cols:
    try: q=pd.qcut(C[k],4,duplicates='drop'); print(k, C.groupby(q,observed=True).真低.agg(['mean','size']).round(2).values.tolist())
    except Exception as e: pass
print('\n強茂 / 國巨:'); print(C[((C.code=='2481')|(C.code=='2327'))&(C.day=='2026-12-23')][['code','低點','真低']+cols].round(2).to_string(index=False))
