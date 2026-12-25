# 2026-12-25 12:29~12:30 使用者:「找出所有股票的最低點 就是要看最低點的時候 大環境 / 小環境 / 個股 變化 … 再統合」「最低點之後後面五根變化 就是很關鍵的節點」
# 真最低(當天最低、不含 ±7%)vs 假底(當時也創新低、之後被跌破):低點那根 → 後面第 1~5 根,三塊(個股 / 大環境 / 小環境)各自「變了多少」
# 最後用第 5 根時的變化量統合成見底判定(三塊各自算分再合,20 天輪流驗證)
import pandas as pd, numpy as np
from sklearn.metrics import roc_auc_score
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
D=D.sort_values(['day','code','t']).reset_index(drop=True)
ALL=sorted(D.day.unique())
TOP=[];FAKE=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    ix=G.index.values; l=G.l.values; h=G.h.values; y=float(G['昨收'].iloc[0])
    if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
    i0=int(np.argmin(l))
    for j in np.where(G.piv15.values==-1)[0]:
        if j+5>=len(G): continue
        if j==i0: TOP.append(ix[j])
        elif l[j]<=l[:j+1].min() and l[j]>l[i0]: FAKE.append(ix[j])
def feats(i0,k):
    a=D.loc[i0]; b=D.loc[i0+k]; seg=D.loc[i0+1:i0+k]
    g=lambda r,c: float(r[c]) if pd.notna(r[c]) else np.nan
    return {
     '個股·離低點%':(g(b,'c')/g(a,'l')-1)*100,
     '個股·紅K比例':float((seg.c>seg.o).mean()),
     '個股·反包低點那根':float(g(b,'c')>g(a,'h')),
     '個股·低點根量倍':g(a,'量倍1'),
     '個股·後面平均量倍':float(seg['量倍1'].mean()),
     '個股·量:後面÷低點根':float(seg['量倍1'].mean()/max(g(a,'量倍1'),0.01)),
     '個股·Ka斜變化':g(b,'Ka斜')-g(a,'Ka斜'),
     '個股·比加權15變化':g(b,'比加權15')-g(a,'比加權15'),
     '個股·站回VWAP距離變化':g(b,'離VWAP')-g(a,'離VWAP'),
     '大環境·加權變化':g(b,'m_加權')-g(a,'m_加權'),
     '大環境·台指變化':g(b,'m_台指')-g(a,'m_台指'),
     '大環境·寬度變化':g(b,'m_寬度')-g(a,'m_寬度'),
     '大環境·加權Ka斜變化':g(b,'m_加權Ka斜')-g(a,'m_加權Ka斜'),
     '大環境·低點時寬度近30':g(a,'m_寬度近30'),
     '大環境·低點時加權離今低':g(a,'m_加權離今低'),
     '大環境·大盤量近15倍':g(b,'m_大盤量近15倍'),
     '大環境·委買賣比變化':g(b,'m_大盤委買賣比15')-g(a,'m_大盤委買賣比15'),
     '小環境·族群近15變化':g(b,'族群近15')-g(a,'族群近15'),
     '小環境·族群上漲比變化':g(b,'族群上漲比15')-g(a,'族群上漲比15'),
     '小環境·比族群15變化':g(b,'比族群15')-g(a,'比族群15'),
     '小環境·低點時族群近15':g(a,'族群近15'),
    }
print('真最低',len(TOP),'假底',len(FAKE))
tabs=[]
for k in range(1,6):
    T=pd.DataFrame([feats(i,k) for i in TOP]); Fk=pd.DataFrame([feats(i,k) for i in FAKE])
    for col in T.columns:
        a=T[col].dropna(); b=Fk[col].dropna()
        if len(a)<100 or len(b)<100: continue
        tabs.append((k,col,a.median(),b.median(),roc_auc_score(np.r_[np.ones(len(a)),np.zeros(len(b))],np.r_[a,b])))
    if k==5: T5=T.assign(真=1,day=D.loc[TOP,'day'].values); F5=Fk.assign(真=0,day=D.loc[FAKE,'day'].values)
TB=pd.DataFrame(tabs,columns=['第k根','參數','真最低中位','假底中位','AUC']); TB.to_csv('低點後5根_三塊變化.csv',index=False,encoding='utf-8-sig')
for blk in ('個股','大環境','小環境'):
    print(f'\n===== {blk}(真最低 vs 假底;AUC 離 0.5 越遠越能分)')
    P=TB[TB['參數'].str.startswith(blk)]
    for col in P['參數'].unique():
        r=P[P['參數']==col].set_index('第k根')
        print(f'  {col.split("·")[1]:<14}'+' | '.join(f'第{k}根 真{r.loc[k,"真最低中位"]:+.2f}/假{r.loc[k,"假底中位"]:+.2f} ({r.loc[k,"AUC"]:.2f})' for k in (1,3,5) if k in r.index))
# 統合(第 5 根)
A=pd.concat([T5,F5],ignore_index=True)
B={b:[c for c in A.columns if c.startswith(b)] for b in ('個股','大環境','小環境')}
for cs in B.values(): A[cs]=A[cs].fillna(A[cs].median())
sc={b:np.zeros(len(A)) for b in B}; tot=np.zeros(len(A))
for f in range(5):
    te=set(ALL[f*4:(f+1)*4]); m=A.day.isin(te).values; Ztr={};Zte={}
    for b,cs in B.items():
        mdl=make_pipeline(StandardScaler(),LogisticRegression(C=0.5,max_iter=500)).fit(A.loc[~m,cs],A.loc[~m,'真'])
        Ztr[b]=mdl.decision_function(A.loc[~m,cs]); Zte[b]=mdl.decision_function(A.loc[m,cs]); sc[b][m]=Zte[b]
    top=LogisticRegression().fit(np.c_[[Ztr[b] for b in B]].T,A.loc[~m,'真']); tot[m]=top.decision_function(np.c_[[Zte[b] for b in B]].T)
print('\n===== 統合(低點後第 5 根,20 天輪流驗證)基準 真最低比例',f'{A["真"].mean():.0%}')
print('  單塊 AUC:',{b:round(roc_auc_score(A['真'],sc[b]),3) for b in B},' 三塊統合 AUC',round(roc_auc_score(A['真'],tot),3))
A['綜合']=tot
for q in (0.5,0.3,0.2,0.1,0.05):
    th=A['綜合'].quantile(1-q); S=A[A['綜合']>=th]; print(f'  綜合分前 {int(q*100)}%: {len(S)} 個 準 {S["真"].mean():.0%}  離低點中位 {S["個股·離低點%"].median():.2f}%')
# 三塊都同意
for b in B: A[b+'分']=sc[b]
for q in (0.5,0.3):
    m=np.ones(len(A),bool)
    for b in B: m&=A[b+'分']>=A[b+'分'].quantile(1-q)
    print(f'  三塊都在前 {int(q*100)}%: {m.sum()} 個 準 {A.loc[m,"真"].mean():.0%}')
