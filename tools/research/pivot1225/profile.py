# 高點 / 低點長什麼樣子:①典型樣子(中位數,和全部 K 比)②真高點 vs 假高點(同樣剛創 15 根新高、之後沒有回 1.5% 的)
import pandas as pd, numpy as np
from sklearn.metrics import roc_auc_score
exec(open('model.py').read().split("days=sorted")[0])
NAME={'K振幅':'這根 K 振幅%','比加權15':'近15分 比加權強弱','離Kb':'離 Kb%','離Ka':'離 Ka%','Ka斜':'Ka 斜率','前10':'近10分漲跌%','前30':'近30分漲跌%','量倍5':'近5分量 / 前30分均量','量倍1':'這根量 / 均量','族群近15':'族群近15分%','族群上漲比15':'族群上漲比','對10前':'對10分前%','對30前':'對30分前%','對60前':'對60分前%','方向性':'方向性','同向數':'同向數','高後回收比':'高後回收比','低後回收比':'低後回收比','實體比':'實體比','K實體':'K 實體%','帶量漲跌':'帶量漲跌','離VWAP':'離 VWAP%','區間位置':'今日區間位置','離今高':'離今高%','離今低':'離今低%','跟動15':'跟動15','契合度15':'契合度15'}
out=[]
for kind,v,cand in (('高點',1,'candH'),('低點',-1,'candL')):
    P=D[D.piv15==v]; C=D[D[cand]&(D.piv15!=v)]
    # 假的:同樣創新高 / 新低,但前後 ±2 根都不是圓圈
    near='nearH' if v==1 else 'nearL'; F2=D[D[cand]&(~D[near])]
    res=[]
    for f in F:
        a=P[f].dropna(); b=F2[f].dropna(); z=D[f].dropna()
        if len(a)<1000 or len(b)<1000 or a.nunique()<3: continue
        y=np.r_[np.ones(len(a)),np.zeros(len(b))]; s=np.r_[a.values,b.values]
        auc=roc_auc_score(y,s)
        res.append((f,NAME.get(f,f),a.median(),b.median(),z.median(),auc))
    R=pd.DataFrame(res,columns=['參數','說明',f'真{kind}中位','假{kind}中位','全部K中位','真假AUC']); R['分辨']=(R['真假AUC']-.5).abs()
    R=R.sort_values('分辨',ascending=False); R.to_csv(f'{kind}_樣子.csv',index=False,encoding='utf-8-sig')
    print(f'===== {kind}:真 {len(P)} 個 vs 假(同樣剛創15根新{"高" if v==1 else "低"}但不是圓圈){len(F2)} 根')
    print(R.head(30).round(3).to_string(index=False))
