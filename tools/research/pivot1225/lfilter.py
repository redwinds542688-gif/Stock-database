# 低點規則(盤中版,和高點同一套反過來)的輸家:訊號亮之後又跌破低點 / 跌過 −7%。訊號當下的參數,找能擋掉輸家的條件
import pandas as pd, numpy as np, sys
from sklearn.metrics import roc_auc_score
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
days=sorted(D.day.unique()); TR=set(days[:14])
V,X,R,K=2.0,0.5,0.34,2
VW=len(sys.argv)>1 and sys.argv[1]=='vw'
sig=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    ix=G.index.values; h=G.h.values; l=G.l.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['低後回收比'].values; vw=G['離VWAP'].values; y=G['昨收'].values[0]
    mn=np.minimum.accumulate(l); n=len(G); used=-1
    for i in range(1,n-K-1):
        if l[i]>mn[i] or l[i]>=mn[i-1] or v1[i]<V or i<=used: continue
        if y and (l[i]/y-1)*100<=-7.0: continue
        k=i+K
        if l[i+1:k+1].min()<l[i] or (cl[k]/l[i]-1)*100<X or not (rb[k]<=R): continue
        if VW and not vw[k]>0: continue
        brk=np.where(l[k+1:]<l[i])[0]; end=k+1+brk[0] if len(brk) else n
        sig.append(dict(idx=ix[k],ihi=ix[i],day=d,code=c,ret=(cl[-1]-cl[k])/cl[k]*100-0.22,broke=len(brk)>0,over7=bool(y and (l.min()/y-1)*100<=-7.0),
                        maxup=(h[k+1:].max()/cl[k]-1)*100 if k+1<n else 0))
        used=end
S=pd.DataFrame(sig); print('訊號',len(S),'每筆(扣成本) %+.2f%%'%S.ret.mean(),'之後跌破低點',S.broke.mean().round(2),'之後跌過−7%',S.over7.mean().round(2))
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL','o','h','l','c','v','Ka','Kb','Oa','Ob','Oc','VWAP','昨收','開盤','今高','今低','均量30','族群檔數'}
F=[c for c in D.columns if c not in skip and D[c].dtype!=object]
Xs=D.loc[S.idx,F].reset_index(drop=True); Xh=D.loc[S.ihi,F].reset_index(drop=True).add_prefix('低點根·')
X=pd.concat([Xs,Xh],axis=1); S=pd.concat([S,X],axis=1)
S['輸']=(S.ret<0).astype(int)
res=[]
for f in X.columns:
    a=S[f]; ok=a.notna()
    if ok.mean()<.8 or a[ok].nunique()<5: continue
    res.append((f,roc_auc_score(S['輸'][ok],a[ok]),roc_auc_score(S.broke[ok],a[ok])))
R_=pd.DataFrame(res,columns=['參數','輸單AUC','被突破AUC']); R_['分']=(R_['輸單AUC']-.5).abs()
print(R_.sort_values('分',ascending=False).head(25).round(3).to_string(index=False))
S.to_pickle('lsig.pkl'); R_.to_csv('低點規則_輸家分辨.csv',index=False,encoding='utf-8-sig')
# 單一條件擋輸家:擋掉的單 原本合計多少(要負才好)、前 14 / 後 6 天
print('\n== 單一條件擋掉(擋掉的單原本賺賠合計;越負越好)')
out=[]
for f in R_.sort_values('分',ascending=False).head(25)['參數']:
    for q in (.1,.2,.3,.7,.8,.9):
        th=S[f].quantile(q)
        for op in ('>','<'):
            m=(S[f]>th) if op=='>' else (S[f]<th)
            if m.sum()<15: continue
            blk=S[m]; a=blk[blk.day.isin(TR)]; b=blk[~blk.day.isin(TR)]
            out.append((blk.ret.sum(),f,op,round(float(th),3),len(blk),(blk.ret>0).sum(),a.ret.sum(),b.ret.sum()))
O=pd.DataFrame(out,columns=['擋掉合計%','參數','比','門檻','擋幾筆','其中贏單','前14天合計','後6天合計']).sort_values('擋掉合計%')
print(O.head(25).round(2).to_string(index=False))
