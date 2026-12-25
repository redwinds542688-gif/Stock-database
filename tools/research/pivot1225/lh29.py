# 同一天的贏單 vs 輸單:為什麼贏/輸、參數差異、輸贏界限
import glob, re, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',250); pd.set_option('display.max_columns',30)
X=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh17/*.pkl'))],ignore_index=True).sort_values(['day','code','t']).reset_index(drop=True)
def cm(c):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
R={"H1b":['m_台指≤-0.621','低後回收比≥0.4','m_加權對60前_Δ5≤-0.541'],
 "H2b":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥7','m_台指近30創新低≥2'],
 "H3c":['離Kb≤-0.041','m_寬度≤40.8','第1根主動比≥5','m_加權近30創新高_Δ5≤0','Ka斜變化5≤-0.629'],
 "H3b":['離Kb≤-0.041','m_寬度≤40.8','m_加權近30創新高_Δ5≤0','Kb斜變化5≤-0.0931','m_台指近5≤-0.489'],
 "N2b":['m_加權同向數≤-2','方向性_Δ5≤-0.202','極點離Ka≥1.06','K振幅≥0.637'],
 "N5a":['離今低_Δ5≤-1.49','m_加權對30前_Δ5≥0.149','K長度倍≤0.831','後5主動比≥1.53']}
E=cm('是當天極值≥1'); U=np.zeros(len(X),bool); wh=np.array(['']*len(X),dtype=object)
for k,cs in R.items():
    m=np.logical_and.reduce([cm(c) for c in cs])&E; wh[m&~U]=k; U|=m
S=X[U].assign(規則=wh[U]).drop_duplicates(['day','code']).reset_index(drop=True)
T=pd.read_pickle('lh28b_all.pkl')[['day','code','t','xt','e','x','why']]
S=S.merge(T,on=['day','code'],how='left',suffixes=('','_進'))
S['期']=np.where(S.day<='2026-11-24','驗證','開發')
print('訊號(不限額)',len(S),'贏',S.贏.sum(),'輸',(~S.贏.astype(bool)).sum())
print('\n輸單出場原因:',S[S.贏==0].why.value_counts().to_dict(),' 輸單平均',f'{S[S.贏==0].r.mean():+.2f}%','| 贏單出場:',S[S.贏==1].why.value_counts().to_dict(),f'平均 {S[S.贏==1].r.mean():+.2f}%')
mix=S.groupby('day').贏.agg(['sum','size']); mix=mix[(mix['sum']>0)&(mix['sum']<mix['size'])].index
M=S[S.day.isin(mix)]
print('同天有贏有輸的日子',len(mix),'天,',len(M),'筆(贏',M.贏.sum(),'輸',(M.贏==0).sum(),')')
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解','r','贏','規則','xt','e','x','why','期','t_進'}
ABS={'v','均量30','開盤','c','h','l','o','VWAP','Ka','Kb','今高','今低','昨收'}
def bad(c):
    b=c.replace('_Δ5','')
    return (any(x in c for x in ('Oa','Ob','Oc','OBV')) and '比' not in c.replace('比加權','')) or ('族群' in c) or b in ABS
F=[c for c in S.columns if c not in SKIP and not bad(c) and pd.api.types.is_numeric_dtype(S[c]) and S[c].notna().mean()>0.9 and S[c].std()>0]
# 同一天內:贏單平均 − 輸單平均(除以全體標準差),看幾天方向一致
rows=[]
for f in F:
    sd=S[f].std(); d=[]
    for day,G in M.groupby('day'):
        w=G[G.贏==1][f].mean(); l=G[G.贏==0][f].mean()
        if pd.notna(w) and pd.notna(l): d.append((w-l)/sd)
    d=np.array(d); rows.append((f,d.mean(),(np.sign(d)==np.sign(d.mean())).mean(),len(d)))
D=pd.DataFrame(rows,columns=['參數','同天差(標準差)','方向一致天數比','天']).assign(a=lambda z:z['同天差(標準差)'].abs()).sort_values('a',ascending=False)
D=D[D.方向一致天數比>=0.65].head(25)
print('\n同一天 贏單 vs 輸單 差最多的參數(正=贏單較大):')
for r in D.itertuples():
    f=r.參數; w=M[M.贏==1][f]; l=M[M.贏==0][f]
    print(f'  {f:28s} 差 {r[2]:+.2f}σ  一致 {r.方向一致天數比:.0%}  贏中位 {w.median():.3g}  輸中位 {l.median():.3g}')
# 界限:每個參數找門檻,砍掉最多輸單、留最多贏單;兩期各自檢查
print('\n輸贏界限(單一參數門檻;兩期都要改善):')
y=S.贏.values.astype(bool); P={'驗證':(S.期=='驗證').values,'開發':(S.期=='開發').values}
out=[]
for f in D.參數:
    v=S[f].values.astype(float); sign=1 if D.set_index('參數').loc[f,'同天差(標準差)']>0 else -1
    for q in np.nanquantile(v,np.linspace(0.05,0.5,10) if sign>0 else np.linspace(0.5,0.95,10)):
        keep=np.nan_to_num(v>=q if sign>0 else v<=q).astype(bool)
        st={}
        for pn,p in P.items(): st[pn]=(keep&p).sum(),y[keep&p].mean(),(~keep&p&~y).sum(),(~keep&p&y).sum()
        if min(st[p][1] for p in P)<=max(y[P[p]].mean() for p in P): continue
        sc=sum(st[p][2]-1.5*st[p][3] for p in P)
        out.append((sc,f,('≥' if sign>0 else '≤')+f'{q:.3g}',st))
out.sort(key=lambda z:-z[0]); seen=set()
for sc,f,th,st in out:
    if f in seen: continue
    seen.add(f)
    print(f'  {f}{th:10s}  驗證:留 {st["驗證"][0]} 勝 {st["驗證"][1]:.0%}(砍輸 {st["驗證"][2]}/砍贏 {st["驗證"][3]})  開發:留 {st["開發"][0]} 勝 {st["開發"][1]:.0%}(砍輸 {st["開發"][2]}/砍贏 {st["開發"][3]})')
    if len(seen)>=10: break
for pn,p in P.items(): print(f'  基準 {pn}: {p.sum()} 筆 勝 {y[p].mean():.0%}')
S.to_pickle('lh29_sig.pkl')
# 舉一天
day=M.groupby('day').size().idxmax(); G=M[M.day==day]
print(f'\n例:{day}');
print(G[['code','規則','t','e','x','why','r','贏']+list(D.參數[:6])].round(2).to_string(index=False))
