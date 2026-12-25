import sys, os, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
plt.rcParams['font.family']='Noto Sans CJK JP'; plt.rcParams['axes.unicode_minus']=False
day,code,sig=sys.argv[1],sys.argv[2],sys.argv[3]
tb=V.read_bars(day,{})[code]; T=[r[0] for r in tb]; pb=V._pbar(day,code); y=V._prev_close(day,code)
o=np.array([r[1] for r in tb]); h=np.array([r[2] for r in tb]); l=np.array([r[3] for r in tb]); c=np.array([r[4] for r in tb]); v=np.array([r[5] for r in tb])
pc=[r[4] for r in pb][-40:]; n0=len(pc); ka=np.array([np.nan if x is None else x for x in V._ma(pc+list(c),10)[n0:]]); kb=np.array([np.nan if x is None else x for x in V._ma(pc+list(c),28)[n0:]])
vw=np.cumsum((h+l+c)/3*v)/np.cumsum(v); k=T.index(sig); dh=h[:k+1].max()
up=[]; ent=None
for i in range(k+1,len(tb)-1):
    if T[i]>'12:30' or h[i]>=dh: break
    if h[i]<kb[i]: continue
    if c[i]>=kb[i]: up.append(i); continue
    ent=i; break
xt,x,why=V.imp_sim(tb,ent,-1,c[ent],day,y,ns=True,pbr=pb); ix=T.index(xt); ret=(c[ent]-x)/c[ent]*100-0.22
xA,xpA,wA=V.imp_sim(tb,k,-1,c[k],day,y,ns=True,pbr=pb)
fig,(ax,av)=plt.subplots(2,1,figsize=(15,8.5),sharex=True,gridspec_kw=dict(height_ratios=[3.2,1]))
for i in range(len(tb)):
    col='#d62728' if c[i]>=o[i] else '#2ca02c'
    ax.vlines(i,l[i],h[i],color=col,lw=1); ax.add_patch(plt.Rectangle((i-0.35,min(o[i],c[i])),0.7,max(abs(c[i]-o[i]),0.05),color=col))
    av.bar(i,v[i]/1000,color=col,width=0.7)
X=np.arange(len(tb))
ax.plot(X,ka,color='#1f77b4',lw=1.3,label='Ka(10)'); ax.plot(X,kb,color='#9467bd',lw=1.8,label='Kb(28)'); ax.plot(X,vw,color='#ff9f1c',lw=1.2,ls='--',label='VWAP')
ax.scatter(k,c[k],s=170,marker='v',color='#4dabf7',edgecolors='k',zorder=6)
ax.annotate(f'① 藍點 {sig} 啟動訊號（{c[k]:g}）\n準備做空，先不進場，等股價回到 Kb',(k,c[k]),xytext=(k+18,c[k]-4.5),fontsize=10.5,color='#1971c2',arrowprops=dict(arrowstyle='->',color='#1971c2'))
for j in up: ax.scatter(j,h[j],s=70,marker='x',color='gray',zorder=6)
if up: ax.annotate(f'② {T[up[0]]}～{T[up[-1]]} 碰 Kb 收在 Kb 上\n（往上衝）不進，繼續等',(up[-1],h[up[-1]]),xytext=(up[-1]+18,h[up[-1]]+1.5),fontsize=10.5,color='dimgray',arrowprops=dict(arrowstyle='->',color='gray'))
ax.scatter(ent,c[ent],s=240,marker='v',color='red',edgecolors='k',zorder=7)
ax.annotate(f'③ 做空 {T[ent]} @ {c[ent]:g}\n最高 {h[ent]:g} 碰 Kb {kb[ent]:.1f}，收 {c[ent]:g} 被壓回 Kb 下',(ent,c[ent]),xytext=(ent+20,c[ent]-1),fontsize=11,color='red',arrowprops=dict(arrowstyle='->',color='red'))
ax.scatter(ix,x,s=180,marker='s',color='black',zorder=7)
ax.annotate(f'④ {("收盤" if why==xt else why)}出場 {xt} @ {x:g}\n扣成本 {ret:+.2f}%',(ix,x),xytext=(ix-95,x+7),fontsize=11,arrowprops=dict(arrowstyle='->'))
ax.axvspan(ent,ix,color='#ffe066',alpha=0.25)
ax.text(0.01,0.02,f'對照：藍點 {sig} 直接進 {c[k]:g} → {xA} {wA} @ {xpA:g}（{(c[k]-xpA)/c[k]*100-0.22:+.2f}%）',transform=ax.transAxes,fontsize=10,color='#1971c2')
ax.axhline(y,color='gray',ls=':',lw=1); ax.text(len(tb)-1,y,' 昨收',va='center',color='gray')
ax.set_title(f'{code}  {day}  藍點啟動 → 等碰 Kb 收 K → 收在 Kb 下才空',fontsize=14); ax.legend(loc='upper right'); ax.grid(alpha=0.25)
tk=list(range(0,len(tb),15)); av.set_xticks(tk); av.set_xticklabels([T[i] for i in tk]); av.set_ylabel('張'); av.grid(alpha=0.25)
plt.tight_layout(); f=f'kbplot_{code}_{day}.png'; plt.savefig(f,dpi=110); print(f, T[ent], c[ent], xt, x, why, round(ret,2), [T[j] for j in up])
