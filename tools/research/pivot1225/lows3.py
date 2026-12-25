# 2026-12-25 11:53 使用者「三個都試」:最低點三種新思路。全部扣成本 0.22%,訊號當下已跌超過 −7% 的不做;WD=1 時另外把整天最低超過 −7% 的股票日拿掉(使用者要求,事後條件)
import pandas as pd, numpy as np, sys, itertools
D=pd.read_pickle('all2.pkl')[['day','code','t','o','h','l','c','v','昨收','量倍1','低後回收比','離VWAP','比加權15','m_加權','m_寬度對10前','m_寬度方向性']].sort_values(['day','code','t'])
ALL=sorted(D.day.unique()); TR=set(ALL[:14]); COST=0.22
WD=len(sys.argv)>2 and sys.argv[2]=='wd'
GR=[(k,G) for k,G in D.groupby(['day','code'],sort=False)]
MK={d:g.drop_duplicates('t').set_index('t')['m_加權'] for d,g in D.groupby('day')}
def exit_long(h,l,c,vw,k,stop,mode,TP=None,W=None):
    p=c[k]; n=len(c)
    for j in range(k+1,n):
        if l[j]<stop: return (stop/p-1)*100,j
        if TP and h[j]>=p*(1+TP/100): return TP,j
        if mode=='vwap' and vw[j]>=0: return (c[j]/p-1)*100,j
        if W and j-k>=W: return (c[j]/p-1)*100,j
    return (c[-1]/p-1)*100,n-1
def summ(name,R):
    if not R: print(name,'無'); return
    Q=pd.DataFrame(R,columns=['day','ret']); Q.ret-=COST; a=Q[Q.day.isin(TR)]; b=Q[~Q.day.isin(TR)]
    print(f'{name}: {len(Q)} 筆 {Q.day.nunique()} 天 每筆 {Q.ret.mean():+.2f}% 賺 {(Q.ret>0).mean():.0%} | 前14天 {len(a)} 筆 {a.ret.mean() if len(a) else 0:+.2f}% / 後6天 {len(b)} 筆 {b.ret.mean() if len(b) else 0:+.2f}% | 正天數 {(Q.groupby("day").ret.sum()>0).sum()}/{Q.day.nunique()}',flush=True)
def skipday(G,y): return WD and y and (G.l.min()/y-1)*100<=-7.0
# ① 雙底:第一個低點(創當天新低、量倍1≥1.5)→ 反彈 ≥B% → 回測到第一低點 0.3% 內但不破、回測那根量比第一低點小 → 收盤站上回測後的反彈高(5 根內)進場;停損:跌破兩個低點較低者;出場:抱到收盤 / 停利
def dbl(B,MODE,TP):
    R=[]
    for (d,c),G in GR:
        h=G.h.values; l=G.l.values; cl=G.c.values; v=G.v.values; v1=G['量倍1'].values; vw=G['離VWAP'].values; y=G['昨收'].values[0]
        if skipday(G,y): continue
        n=len(G); mn=np.minimum.accumulate(l); i=1
        while i<n-3:
            if not (l[i]<=mn[i] and l[i]<mn[i-1] and v1[i]>=1.5) or (y and (l[i]/y-1)*100<=-7.0): i+=1; continue
            L1=l[i]; j=i+1; top=h[i]; ok=False
            while j<n and l[j]>=L1:
                top=max(top,h[j])
                if (top/L1-1)*100>=B: ok=True; break
                j+=1
            if not ok: i=j if j>i else i+1; continue
            # 等回測
            k=j+1; ent=None
            while k<n:
                if l[k]<L1*(1-0.001): break
                top=max(top,h[k])
                if (l[k]/L1-1)*100<=0.3 and v[k]<v[i]:
                    # 回測到了:等 5 根內收盤站上回測後的最高
                    th=h[k]
                    for m in range(k+1,min(n,k+6)):
                        if l[m]<L1*(1-0.001): break
                        if cl[m]>th: ent=m; break
                        th=max(th,h[m])
                    break
                k+=1
            if ent is not None:
                r,jj=exit_long(h,l,cl,vw,ent,min(L1,l[k])*(1-0.001),MODE,TP); R.append((d,r)); i=jj+1
            else: i=max(k,i+1)
    return R
for B,(MODE,TP) in itertools.product((0.8,1.2,1.6),(('close',None),('tp',1.5),('tp',2.5))):
    summ(f'①雙底 反彈≥{B}% {"抱到收盤" if MODE=="close" else f"停利{TP}%"}',dbl(B,MODE,TP))
# ② 大盤先見底:加權從當天(到目前)最低回升 ≥MR 點、寬度對10前 >0 → 個股:這段沒有再破自己當天低點(個股低點在大盤低點之前或同時)、離低點 ≥0.5%、比加權15 >0 → 進場(每檔每天一次)
def mkt_first(MR,RS,MODE,TP):
    R=[]
    for (d,c),G in GR:
        h=G.h.values; l=G.l.values; cl=G.c.values; vw=G['離VWAP'].values; y=G['昨收'].values[0]; t=G.t.values
        if skipday(G,y): continue
        mk=G['m_加權'].values; bt=G['m_寬度對10前'].values; rs=G['比加權15'].values; n=len(G)
        mkm=np.fmin.accumulate(np.where(np.isnan(mk),np.inf,mk)); mki=[int(np.argmin(np.where(np.isnan(mk[:i+1]),np.inf,mk[:i+1]))) for i in range(n)]
        for i in range(15,n-5):
            if not np.isfinite(mkm[i]) or np.isnan(mk[i]) or mk[i]-mkm[i]<MR or not bt[i]>0: continue
            jm=mki[i]; lo_i=int(np.argmin(l[:i+1]))
            if lo_i>jm: continue                      # 個股在大盤見底之後又破低 → 不要
            if y and (l[lo_i]/y-1)*100<=-7.0: continue
            if (cl[i]/l[lo_i]-1)*100<0.5 or not rs[i]>RS: continue
            r,_=exit_long(h,l,cl,vw,i,l[lo_i]*(1-0.001),MODE,TP); R.append((d,r)); break
    return R
for MR,RS,(MODE,TP) in itertools.product((0.3,0.5,0.8),(0.0,0.3),(('close',None),('tp',1.5))):
    summ(f'②大盤先見底 加權回升≥{MR} 比加權15>{RS} {"抱到收盤" if MODE=="close" else f"停利{TP}%"}',mkt_first(MR,RS,MODE,TP))
# ③ 只做反彈:鏡像低點訊號(爆量新低→2根不破、彈≥0.5%、吐回≤1/3),出場改 停利 / 碰 VWAP / 限時,停損破低
def bounce(MODE,TP,W):
    R=[]
    for (d,c),G in GR:
        h=G.h.values; l=G.l.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['低後回收比'].values; vw=G['離VWAP'].values; y=G['昨收'].values[0]
        if skipday(G,y): continue
        mn=np.minimum.accumulate(l); n=len(G); used=-1
        for i in range(1,n-3):
            if l[i]>mn[i] or l[i]>=mn[i-1] or v1[i]<2.0 or i<=used: continue
            if y and (l[i]/y-1)*100<=-7.0: continue
            k=i+2
            if l[i+1:k+1].min()<l[i] or (cl[k]/l[i]-1)*100<0.5 or not (rb[k]<=0.34): continue
            if MODE=='vwap' and vw[k]>=0: continue    # 已經在 VWAP 上就沒有「碰 VWAP」的空間
            r,j=exit_long(h,l,cl,vw,k,l[i]*(1-0.001),MODE,TP,W); R.append((d,r)); used=j
    return R
for MODE,TP,W in (('tp',0.8,None),('tp',1.2,None),('tp',1.5,None),('vwap',None,None),('vwap',2.0,None),('time',None,15),('time',None,30),('time',None,60),('tp',1.2,30)):
    nm={'tp':f'停利{TP}%','vwap':'碰VWAP出'+(f'(或停利{TP}%)' if TP else ''),'time':f'抱{W}分'}[MODE]+(f' 最多{W}分' if MODE=='tp' and W else '')
    summ(f'③只做反彈 {nm}',bounce('vwap' if MODE=='vwap' else ('tp' if MODE=='tp' else 'time'),TP,W))
