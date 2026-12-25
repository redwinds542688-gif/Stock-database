# 分析:①高點後 5 根的典型樣子 ②當天最高點 vs 其他波段高點(之後又被突破的假頭),在第 0~5 根各參數的分辨力 ③大回落 vs 小回落
import pandas as pd, numpy as np
from sklearn.metrics import roc_auc_score
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','族群檔數'}
F=[c for c in D.columns if c not in skip and D[c].dtype!=object and not c.startswith(('m_加權K','m_台指K','m_寬度K')) and c not in ('m_加權','m_台指','m_寬度','m_寬度今高','m_寬度今低')]
TOP=[];FAKE=[];info=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    ix=G.index.values; h=G.l.values; y=float(G['昨收'].iloc[0]); i=int(np.argmin(h))
    lim=y and (h[i]/y-1)*100<=-7.0
    if lim: continue   # 2026-12-25 使用者「超過的不列入紀錄跟比較」:當天最低超過 −7% 整天不比
    for j in np.where(G.piv15.values==-1)[0]:
        if j+5>=len(G): continue
        if j==i and not lim: TOP.append(ix[j])
        elif j!=i and h[j]<=h[:j+1].min() and h[j]>h[i]: FAKE.append(ix[j])   # 當時也是創當天新低,但之後被跌破 → 假底
import sys
if len(sys.argv)>1:   # 只看某時間之後的(拿掉開盤段的時間干擾,只是分析用,不當條件)
    TOP=[x for x in TOP if D.at[x,'t']>=sys.argv[1]]; FAKE=[x for x in FAKE if D.at[x,'t']>=sys.argv[1]]
print('當天最低點',len(TOP),'假底(當時創新低、之後被跌破)',len(FAKE))
# ① 典型樣子
for name,S in (('當天最低',TOP),('假底',FAKE)):
    S=np.array(S); rows=[]
    for k in range(6):
        X=D.loc[S+k]; H=D.loc[S,'l'].values
        rows.append((k,np.median((X.c.values/H-1)*100),np.median(X['量倍1']),np.mean(X.c.values>X.o.values),np.median(X['離Ka']),np.median(X['離VWAP'])))
    print(name,'第k根: 收盤對低點% 中位 / 量倍1 中位 / 紅K比例 / 離Ka中位 / 離VWAP中位'); [print('   ',k,round(a,2),round(b,2),round(cc,2),round(e,2),round(g,2)) for k,a,b,cc,e,g in rows]
# ② 每個參數在第 k 根:當天最高 vs 其他高點
res=[]
T=np.array(TOP); Fk=np.array(FAKE)
for k in range(6):
    A=D.loc[T+k,F]; B=D.loc[Fk+k,F]
    for f in F:
        a=A[f].dropna(); b=B[f].dropna()
        if len(a)<150 or len(b)<150 or a.nunique()<3: continue
        auc=roc_auc_score(np.r_[np.ones(len(a)),np.zeros(len(b))],np.r_[a.values,b.values])
        res.append((k,f,a.median(),b.median(),auc))
R=pd.DataFrame(res,columns=['第k根','參數','當天最低中位','假底中位','AUC']); R['分辨']=(R.AUC-.5).abs()
R.sort_values('分辨',ascending=False).to_csv(f'最低點vs假底_分辨{sys.argv[1].replace(":","") if len(sys.argv)>1 else ""}.csv',index=False,encoding='utf-8-sig')
for k in range(6):
    print(f'== 第 {k} 根 最能分辨「當天最低 vs 假底」的參數'); print(R[R['第k根']==k].sort_values('分辨',ascending=False).head(8).round(3).to_string(index=False))
