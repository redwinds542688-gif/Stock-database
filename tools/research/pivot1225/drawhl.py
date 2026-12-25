# 畫一檔:當天真正最高 / 最低(事後),高點規則訊號(盤中),新低點訊號(等 K 根 + 分數前 10%,盤中)
import pandas as pd, numpy as np, json, sys, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams['font.family']='Noto Sans CJK JP'; plt.rcParams['axes.unicode_minus']=False
D=pd.read_pickle('all2.pkl')[['day','code','t','o','h','l','c','v','昨收','量倍1','高後回收比','離VWAP','m_寬度方向性','VWAP']].sort_values(['day','code','t']).reset_index(drop=True)
N={k:v.rstrip('*') for k,v in json.load(open('names.json',encoding='utf-8')).items()}
LS={}
for K in (10,20,30):
    S=pd.read_pickle(f'truelow_K{K}.pkl'); th=S.p.quantile(0.9); S=S[S.p>=th]
    for r in S.itertuples(): LS.setdefault((r.day,r.code),[]).append((r.idx,K,r.ilo,r.真最低))
def hsig(G):
    h=G.h.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['高後回收比'].values; vw=G['離VWAP'].values; y=G['昨收'].values[0]; wd=G['m_寬度方向性'].values
    mx=np.maximum.accumulate(h); n=len(G); out=[]; used=-1
    for i in range(1,n-3):
        if h[i]<mx[i] or h[i]<=mx[i-1] or v1[i]<2.0 or i<=used: continue
        if y and (h[i]/y-1)*100>=7.0: continue
        k=i+2
        if h[i+1:k+1].max()>h[i] or (cl[k]/h[i]-1)*100>-0.5 or not (rb[k]<=0.34) or not vw[k]<0: continue
        out.append((i,k,wd[k]<=-0.1)); brk=np.where(h[k+1:]>h[i])[0]; used=k+1+brk[0] if len(brk) else n
    return out
G_={k:G for k,G in D.groupby(['day','code'],sort=False)}
if len(sys.argv)>2: picks=[(sys.argv[1],sys.argv[2])]
else:
    picks=[]
    for key,L in LS.items():
        G=G_[key]; y=G['昨收'].values[0]
        if y and ((G.h.max()/y-1)*100>=7 or (G.l.min()/y-1)*100<=-7): continue
        hs=hsig(G)
        if any(x[2] for x in hs) and any(t for _,K,_,t in L if K==20): picks.append(key)
    print('候選',len(picks),picks[:15])
    picks=picks[:1] if not len(sys.argv)>1 else [picks[int(sys.argv[1])]]
for key in picks:
    G=G_[key].reset_index(drop=True); base=G_[key].index[0]; T=G.t.tolist(); x=np.arange(len(G))
    fig,(a1,a2)=plt.subplots(2,1,figsize=(16,9),sharex=True,gridspec_kw={'height_ratios':[3.2,1]})
    for i in x:
        col='#c0392b' if G.c[i]>=G.o[i] else '#1e8449'; a1.vlines(i,G.l[i],G.h[i],color=col,lw=.7); a1.vlines(i,min(G.o[i],G.c[i]),max(G.o[i],G.c[i])+G.c[i]*1e-4,color=col,lw=2.4)
    a1.plot(x,G.VWAP,color='#8e44ad',lw=1,alpha=.7,label='VWAP')
    rg=G.h.max()-G.l.min(); ih=int(G.h.idxmax()); il=int(G.l.idxmin())
    a1.plot(ih,G.h[ih]+rg*.03,'o',ms=16,mfc='none',mec='#c0392b',mew=2.5); a1.text(ih,G.h[ih]+rg*.07,f'真正最高 {T[ih]} {G.h[ih]:g}',ha='center',color='#c0392b',fontweight='bold')
    a1.plot(il,G.l[il]-rg*.03,'o',ms=16,mfc='none',mec='#1e8449',mew=2.5); a1.text(il,G.l[il]-rg*.09,f'真正最低 {T[il]} {G.l[il]:g}',ha='center',color='#1e8449',fontweight='bold')
    for i,k,ok in hsig(G):
        col='#922b21' if ok else '#aaa'
        a1.plot(k,G.h[k]+rg*.02,'v',ms=13,color=col); a1.annotate(f'高點訊號 {T[k]}\n(高點 {T[i]} {G.h[i]:g}){"" if ok else " 大盤沒轉弱"}',(k,G.h[k]+rg*.02),(k+3,G.h[k]+rg*.12),fontsize=9,color=col,arrowprops=dict(arrowstyle='->',color=col))
    seen=set()
    for idx,K,ilo,tru in sorted(LS.get(key,[]),key=lambda z:z[1]):
        k=idx-base; i=ilo-base
        if (i,K) in seen: continue
        seen.add((i,K)); col='#117a65' if tru else '#e67e22'
        a1.plot(k,G.l[k]-rg*.02,'^',ms=11,color=col); a1.text(k,G.l[k]-rg*(.06+.035*(K//10)),f'低點訊號 等{K}根 {T[k]}\n(低點 {T[i]} {G.l[i]:g}){"" if tru else " ✗之後破低"}',ha='center',fontsize=8,color=col)
    a1.set_ylim(G.l.min()-rg*.3,G.h.max()+rg*.2); a1.grid(alpha=.25); a1.legend(loc='upper right')
    a1.set_title(f'{key[0]} {N.get(key[1],"")} {key[1]} 真正最高 / 最低(圓圈,事後)vs 盤中訊號(▼高點訊號 ▲低點訊號)',fontsize=13,loc='left')
    a2.bar(x,G.v/1000,color='#aab7c4'); a2.set_ylabel('量(張)'); a2b=a2.twinx(); a2b.plot(x,G['m_寬度方向性'],color='#34495e',lw=1); a2b.axhline(-0.1,color='#922b21',ls='--',lw=.8); a2b.set_ylabel('寬度方向性')
    tk=[i for i,t in enumerate(T) if t[3:] in ('00','30')]; a2.set_xticks(tk); a2.set_xticklabels([T[i] for i in tk])
    fn=f'高低點訊號_{key[1]}_{key[0]}.png'; plt.savefig(fn,dpi=105,bbox_inches='tight'); print(fn)
