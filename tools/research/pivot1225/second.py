# 第二空點(使用者:國巨 12/23 最好是 09:22~09:23):做空訊號後 → 曾反彈 ≥R%、反彈高點沒過當天高 → 現在 收 < VWAP 且 收 < Kb、Ka 拐頭往下、近 3 根均量 ≤ VR × 開盤到訊號的均量 → 第一次成立就空;套改進版出場(新空 / 原空)
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
S=pd.read_pickle('short_sigs.pkl'); ALL=[(0.5,0.5,0.5),(0.5,0.5,0.3),(0.5,0.5,1.0),(0.5,0.5,99),(0.5,0.3,0.5),(0.5,0.7,0.5),(0.5,9,0.5),(0.3,0.5,0.5),(1.0,0.5,0.5)]
P=[ALL[int(x)] for x in sys.argv[1].split(',')]
R=[]
for day,G0 in S.groupby('day'):
    TB=V.read_bars(day,{})
    for s in G0.itertuples():
        code=str(s.code); tb=TB.get(code) or []; T=[r[0] for r in tb]
        if s.t not in T: continue
        k=T.index(s.t); y=V._prev_close(day,code); pb=V._pbar(day,code)
        c=np.array([r[4] for r in tb]); h=np.array([r[2] for r in tb]); l=np.array([r[3] for r in tb]); v=np.array([r[5] for r in tb])
        pc=[r[4] for r in pb][-40:]; n0=len(pc); cc=pc+list(c); ka=V._ma(cc,10)[n0:]; kb=V._ma(cc,28)[n0:]
        vw=np.cumsum((h+l+c)/3*v)/np.maximum(np.cumsum(v),1); v0=v[:k+1].mean(); dh=h[:k+1].max()
        out=dict(day=day,code=code,t=s.t,A=s.ret)
        for (rr,vr,kd) in P:
            e2=None
            for i in range(k+2,min(len(tb)-1,k+91)):
                if h[k+1:i+1].max()>=dh: break                       # 反彈過當天高 → 這筆放棄
                if (h[k+1:i+1].max()/s.px-1)*100<rr: continue          # 還沒反彈過
                if ka[i] is None or kb[i] is None or ka[i-1] is None: continue
                if c[i]<vw[i] and c[i]<kb[i] and (kb[i]/c[i]-1)*100<=kd and ka[i]<ka[i-1] and v[i-2:i+1].mean()<=vr*v0: e2=i; break
            key=f'R{rr}V{vr}K{kd}'
            if e2 is None: continue
            out[key+'_t']=T[e2]
            for tag,ns in (('新',True),('原',False)):
                try: xt,x,why=V.imp_sim(tb,e2,-1,c[e2],day,y,ns=ns,pbr=pb if ns else None,osr=(not ns and bool(V.IMP_OS_REV)))
                except Exception: continue
                out[f'{key}_{tag}']=(c[e2]-x)/c[e2]*100-0.22; out[f'{key}_{tag}why']=why
            out[key+'_收']=(c[e2]-c[-1])/c[e2]*100-0.22
        R.append(out)
R=pd.DataFrame(R); R.to_pickle(f'short_second_{sys.argv[1]}.pkl')
g=R[(R.code=='2327')&(R.day=='2026-12-23')]
if len(g): print('國巨:',{k:v for k,v in g.iloc[0].items() if str(k).endswith('_t')})
for (rr,vr,kd) in P:
    key=f'R{rr}V{vr}K{kd}'
    if key+'_新' not in R: continue
    line=f'反彈≥{rr}% 量≤{vr}倍 離Kb≤{kd}%: '
    for nm,X in (('≤11/24',R[R.day<='2026-11-24']),('≥11/25',R[R.day>'2026-11-24'])):
        a=X[key+'_新'].dropna(); b=X[key+'_原'].dropna(); cl=X[key+'_收'].dropna()
        line+=f'| {nm} {len(a)} 筆 新空出場 {a.mean():+.2f}%({(a>0).mean():.0%}) 原空出場 {b.mean():+.2f}% 抱收盤 {cl.mean():+.2f}% '
    print(line)
