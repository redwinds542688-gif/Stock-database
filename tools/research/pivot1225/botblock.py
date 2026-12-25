# 見底訊號當「別再追空」:系統空單(虛擬 A / B)進場前,同一檔已經亮見底訊號、而且到進場時還沒破那個低點 → 這種空單成績?
import pandas as pd, numpy as np, json, re
E=pd.read_pickle('bot_events.pkl'); E=E[E.K==5]
CF=dict(vol=1.5,sv=1.5,svaft=0.5,bvaft=1.0,w30=-12,mv=0.9)
S=E[(E.vol>=CF['vol'])&(E.sv>=CF['sv'])&(E.svaft<=CF['svaft'])&(E.bvaft>=CF['bvaft'])&(E.w30>=CF['w30'])&(E.mv>=CF['mv'])]
D=pd.read_pickle('all2.pkl')[['day','code','t','l']].sort_values(['day','code','t'])
GR={k:G for k,G in D.groupby(['day','code'],sort=False)}
SIG={}
for r in S.itertuples(): SIG.setdefault((r.day,r.code),[]).append((r.t,r.lowp,r.真))
RX=re.compile(r'(\S+) (\d{4,6}[A-Z]?) (?:出場|停利|停損|移平|出)'); RB=re.compile(r'(\d\d:\d\d) 做(多|空) (\d\d:\d\d) 進 ([\d.]+) → 現價 ([\d.]+) · (\d+)張')
ALL=sorted(D.day.unique()); TR=set(ALL[:14])
for f,nm in (('app/bt_fill.json','虛擬A'),('app/bt_fill_a.json','虛擬B')):
    B=json.load(open(f,encoding='utf-8')); rows=[]
    for d in ALL:
        for x in B.get(d,[]):
            m=RX.search(x['title']); b=RB.search(x['body'])
            if not (m and b): continue
            c=m.group(2); te=b.group(3); sd=b.group(2); G=GR.get((d,c)); flag=None
            if G is not None:
                for ts,lp,tru in sorted(SIG.get((d,c),[])):
                    if ts<te:
                        seg=G[(G.t>ts)&(G.t<=te)]
                        if len(seg) and seg.l.min()>=lp: flag=tru   # 到進場時還沒破見底那個低點
            rows.append(dict(day=d,code=c,side=sd,te=te,vnet=x['vnet'],typ=x.get('typ'),flag=flag))
    R=pd.DataFrame(rows)
    for sd in ('空','多'):
        X=R[R.side==sd]; A=X[X.flag.notna()]; Bn=X[X.flag.isna()]
        print(f'{nm} {sd}單 {len(X)} 筆:進場前已亮見底(還沒破)的 {len(A)} 筆 合計 {A.vnet.sum():+,} 每筆 {A.vnet.mean() if len(A) else 0:+,.0f} 勝率 {(A.vnet>0).mean() if len(A) else 0:.0%}(前14天 {A[A.day.isin(TR)].vnet.sum():+,} / 後6天 {A[~A.day.isin(TR)].vnet.sum():+,})| 其他 {len(Bn)} 筆 每筆 {Bn.vnet.mean():+,.0f} 勝率 {(Bn.vnet>0).mean():.0%}')
        if len(A): print('    明細:',A[['day','code','typ','te','vnet']].to_dict('records')[:12])
