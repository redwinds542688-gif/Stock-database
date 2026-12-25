# 有把握的最高點 → 等反彈碰 Kb 壓住才空(國巨型);最低點 → 等拉回碰 Kb 守住才多;出場:浮賺≥2% 後整根反向K越過Ka / 收盤反向離Kb≥1% / 13:24
import sys, os, glob, re, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
exec(open('lh12.py',encoding='utf-8').read().split('for side,nm in')[0].replace("A=pd.concat","A=pd.concat"))   # 取 A 與 R
rows=[]
for side in (-1,1):
    X=A[A.side==side].reset_index(drop=True)
    def cm(c):
        k,op,th=re.match(r'(.+?)([≤≥])(.+)$',c).groups(); v=X[k].values.astype(float); th=float(th)
        return np.nan_to_num(v<=th if op=='≤' else v>=th).astype(bool)
    U=np.zeros(len(X),bool); which=np.array(['']*len(X),dtype=object)
    for rn,cs in R[side].items():
        m=np.logical_and.reduce([cm(c) for c in cs]); which[m&~U]=rn; U|=m
    S=X[U].assign(規則=which[U]).sort_values(['day','code','t']).drop_duplicates(['day','code'])
    rows.append(S[['day','code','side','t_ext','t','正解','規則','極點對昨收']])
S=pd.concat(rows); print('訊號(每檔每天每邊一次)',len(S))
KD,ARM,WRD=0.5,2.0,1.0
out=[]; TB={}
for r in S.itertuples():
    if r.day not in TB: TB={r.day:V.read_bars(r.day,{})}
    tb=TB[r.day][r.code]; T=[q[0] for q in tb]; pb=V._pbar(r.day,r.code)
    o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float); kb=np.array(V._ma(pc+list(c),28)[n:],dtype=float)
    i0=T.index(r.t); ie=T.index(r.t_ext); ext=h[ie] if r.side==-1 else l[ie]; end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1); sd=r.side
    def exit_from(ei):
        e=c[ei]
        for q in range(ei+1,end+1):
            fav=((e-l[ei+1:q+1].min())/e*100) if sd==-1 else ((h[ei+1:q+1].max()-e)/e*100)
            if fav>=ARM and ((sd==-1 and l[q]>ka[q] and c[q]>o[q]) or (sd==1 and h[q]<ka[q] and c[q]<o[q])): return q,c[q],'整根反向K越過Ka'
            if (sd==-1 and c[q]>kb[q]*(1+WRD/100)) or (sd==1 and c[q]<kb[q]*(1-WRD/100)): return q,c[q],'方向錯'
        return end,c[end],'13:24'
    pnl=lambda e,x:((e-x) if sd==-1 else (x-e))/e*100-0.22
    q,x,w=exit_from(i0); imm=pnl(c[i0],x)
    ent=None
    for i in range(i0+1,end):
        if T[i]>'12:30': break
        if (sd==-1 and h[i]>ext) or (sd==1 and l[i]<ext): break
        if sd==-1 and h[i]>=kb[i] and c[i]<kb[i] and (kb[i]/c[i]-1)*100<=KD: ent=i; break
        if sd==1 and l[i]<=kb[i] and c[i]>kb[i] and (c[i]/kb[i]-1)*100<=KD: ent=i; break
    row=dict(day=r.day,code=r.code,side='空' if sd==-1 else '多',規則=r.規則,正解=r.正解,訊號=r.t,訊號價=c[i0],馬上進=imm)
    if ent is not None:
        q,x,w=exit_from(ent); row.update(進場=T[ent],進場價=c[ent],出場=T[q],出場價=x,原因=w,等Kb=pnl(c[ent],x),價差=(c[ent]/c[i0]-1)*100*(-sd))
    out.append(row)
O=pd.DataFrame(out); O.to_pickle('lh13.pkl')
for sd in ('空','多'):
    Z=O[O.side==sd]; E=Z[Z.等Kb.notna()]
    print(f'\n== {"最高點→做空" if sd=="空" else "最低點→做多"}:訊號 {len(Z)}(真高低點 {Z.正解.mean():.0%})')
    print(f'  訊號一出就進:每筆 {Z.馬上進.mean():+.2f}% 賺 {(Z.馬上進>0).mean():.0%}')
    print(f'  等碰 Kb 才進:成交 {len(E)} 筆({len(E)/len(Z):.0%}),每筆 {E.等Kb.mean():+.2f}% 賺 {(E.等Kb>0).mean():.0%},進場價比訊號價{"高" if sd=="空" else "低"} {-E.價差.mean() if sd=="空" else E.價差.mean():+.2f}%(平均)')
    print('   出場原因',E.groupby('原因').等Kb.agg(['count','mean']).round(2).to_dict('index'))
    for rn,G in E.groupby('規則'): print(f'   {rn:8s} {len(G)} 筆 每筆 {G.等Kb.mean():+.2f}% 賺 {(G.等Kb>0).mean():.0%}')
    print('  每天:',E.groupby('day').等Kb.sum().describe()[['count','mean','min','max']].round(2).to_dict())
