# 第二輪:以第一輪最好的組合為底,在底裡面再找能提高準度的條件(門檻在底裡重算;兩半都要成立)
import sys, pandas as pd, numpy as np, itertools, warnings; warnings.filterwarnings('ignore')
A=pd.read_pickle('lh3_all.pkl')
SKIP={'day','code','side','t_ext','t','lab','mfe','半','dH','dL','正解'}
BASES={-1:{'H1:新高+比加權斜5≤-0.65+寬度擺幅30≥25.8':lambda X:(X.是當天極值>=1)&(X.比加權斜5<=-0.653)&(X.m_寬度擺幅30>=25.8),
           'H2:新高+寬度近5≤-6.03':lambda X:(X.是當天極值>=1)&(X.m_寬度近5<=-6.03),
           'H3:新高+後5回升≥0.94':lambda X:(X.是當天極值>=1)&(X.後5回升>=0.943)},
       1:{'L1:VWAP斜≤-0.047+大盤量15≥1.44+加權近30創新低≥6':lambda X:(X.VWAP斜<=-0.0467)&(X.m_大盤量近15倍>=1.44)&(X.m_加權近30創新低>=6),
          'L2:新低+大盤量15≥1.44':lambda X:(X.是當天極值>=1)&(X.m_大盤量近15倍>=1.44),
          'L3:VWAP斜≤-0.047+大盤量15≥1.44':lambda X:(X.VWAP斜<=-0.0467)&(X.m_大盤量近15倍>=1.44)}}
MINP=int(sys.argv[1]) if len(sys.argv)>1 else 20
for side,nm in ((-1,'最高點'),(1,'最低點')):
    X0=A[A.side==side].reset_index(drop=True)
    feats=[c for c in X0.columns if c not in SKIP and pd.api.types.is_numeric_dtype(X0[c]) and X0[c].notna().mean()>0.9]
    for bn,bf in BASES[side].items():
        X=X0[bf(X0).values].reset_index(drop=True); y=X.正解.values.astype(bool); H=(X.半=='前半').values
        b1=y[H].mean(); b2=y[~H].mean()
        print(f'\n=== {nm} 底 {bn}:{len(X)} 個 準 {b1:.1%}/{b2:.1%} 命中 {y.sum()}')
        def sc(m):
            a=y[m&H].mean() if (m&H).sum()>=5 else 0; b=y[m&~H].mean() if (m&~H).sum()>=5 else 0
            return min(a,b),a,b,int((y&m).sum()),int(m.sum())
        conds=[]
        for k in feats:
            v=X[k].values.astype(float)
            if np.nanstd(v)==0: continue
            for qq in (0.2,0.3,0.4,0.6,0.7,0.8):
                th=np.nanquantile(v,qq); m=np.nan_to_num((v<=th) if qq<0.5 else (v>=th)).astype(bool)
                if (y&m).sum()<MINP: continue
                conds.append((sc(m),f'{k}{"≤" if qq<0.5 else "≥"}{th:.3g}',m))
        conds.sort(key=lambda r:-r[0][0])
        print('  加一個條件:')
        for (s,a,b,p,n),cn,_ in conds[:6]: print(f'    + {cn:26s} 準 {s:.1%}({a:.1%}/{b:.1%}) 命中 {p}/{n}')
        top=conds[:50]; pr=[]
        for (s1,n1,m1),(s2,n2,m2) in itertools.combinations(top,2):
            if n1.split('≤')[0].split('≥')[0]==n2.split('≤')[0].split('≥')[0]: continue
            m=m1&m2
            if (y&m).sum()<MINP: continue
            pr.append((sc(m),f'{n1} 且 {n2}'))
        pr.sort(key=lambda r:-r[0][0])
        print('  加兩個條件:')
        for (s,a,b,p,n),cn in pr[:6]: print(f'    + {cn:52s} 準 {s:.1%}({a:.1%}/{b:.1%}) 命中 {p}/{n}')
