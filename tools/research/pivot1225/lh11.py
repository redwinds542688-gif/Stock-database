# L 系列套用 H 系列的鏡像條件
import glob, re, pandas as pd, numpy as np
A=pd.concat([pd.read_pickle(f) for f in sorted(glob.glob('lh5/*.pkl'))],ignore_index=True); X=A[A.side==1].reset_index(drop=True); del A
y=X.正解.values.astype(bool); H=(X.day<='2026-12-09').values; DI=pd.factorize(X.day)[0]; ND=DI.max()+1
def cm(nm):
    k,op,th=re.match(r'(.+?)([≤≥])(.+)$',nm).groups(); v=X[k].values.astype(float); th=float(th)
    return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
def sc(m):
    nh=(m&H).sum(); nn=(m&~H).sum(); ph=(m&H&y).sum(); pn=(m&~H&y).sum(); dc=np.bincount(DI[m],minlength=ND)
    return f'{min(ph/max(nh,1),pn/max(nn,1)):.1%}({ph/max(nh,1):.1%}/{pn/max(nn,1):.1%}) 喊{m.sum()} 對{ph+pn} {(dc>0).sum()}天 單日最多{dc.max()/max(m.sum(),1):.0%}'
L={'L1':['Ka離Kb≥0.0375','是當天極值≥1','m_大盤量近15倍≥1.12','m_台指近30創新高≤0'],
   'L2':['離Kb≥0.195','m_大盤量近15倍≥1.12','是當天極值≥1','離今高≤1.93','連線斜率≥-0.321'],
   'L3':['m_大盤量近15倍≥1.24','收過Kb≥1','是當天極值≥1','Ka離Kb≥-0.0318','m_大盤量近15倍_Δ5≤0.14'],
   'L4':['m_寬度Ka在上_Δ5≤0','m_寬度離Kb≤-0.845','是當天極值≥1','離VWAP≥-0.157']}
MIR=['後5大單逆≤0','第1根主動比≥5','第1根主動比≥7','後5主動比≥2.43','後5主動比≥3.83','m_加權近30創新低_Δ5≤0','m_台指近30創新低_Δ5≤0','m_寬度今低_Δ5≥0','後5大單順≥40']
print('基準:所有新低候選',sc(cm('是當天極值≥1')))
for m_ in MIR: print('  只加在「當天新低」上:',m_,sc(cm('是當天極值≥1')&cm(m_)))
for n,cs in L.items():
    b=np.logical_and.reduce([cm(c) for c in cs]); print(f'\n{n} 原本 {sc(b)}')
    for m_ in MIR: print(f'   + {m_:24s} {sc(b&cm(m_))}')
    print(f'   + 沒大單賣 且 加權沒再創新低   {sc(b&cm("後5大單逆≤0")&cm("m_加權近30創新低_Δ5≤0"))}')
