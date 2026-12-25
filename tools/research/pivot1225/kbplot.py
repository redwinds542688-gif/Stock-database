import sys, os, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
plt.rcParams['font.family']='Noto Sans CJK JP'; plt.rcParams['axes.unicode_minus']=False
day,code,sig=sys.argv[1],sys.argv[2],sys.argv[3]
tb=V.read_bars(day,{})[code]; T=[r[0] for r in tb]; pb=V._pbar(day,code); y=V._prev_close(day,code)
o=np.array([r[1] for r in tb]); h=np.array([r[2] for r in tb]); l=np.array([r[3] for r in tb]); c=np.array([r[4] for r in tb]); v=np.array([r[5] for r in tb])
pc=[r[4] for r in pb][-40:]; n0=len(pc); ka=np.array([np.nan if x is None else x for x in V._ma(pc+list(c),10)[n0:]]); kb=np.array([np.nan if x is None else x for x in V._ma(pc+list(c),28)[n0:]])
vw=np.cumsum((h+l+c)/3*v)/np.cumsum(v); U=(h.max()-l.min())/26.5; k=T.index(sig); dh=h[:k+1].max()
up=[]; far=[]; ent=None
for i in range(k+1,len(tb)-1):
    if T[i]>'12:30' or h[i]>=dh: break
    if h[i]<kb[i]: continue
    if c[i]>=kb[i]: up.append(i); continue
    if (kb[i]/c[i]-1)*100>0.5: far.append(i); continue
    ent=i; break
xt,x,why=V.imp_sim(tb,ent,-1,c[ent],day,y,ns=True,pbr=pb); ix=T.index(xt); ret=(c[ent]-x)/c[ent]*100-0.22
xA,xpA,wA=V.imp_sim(tb,k,-1,c[k],day,y,ns=True,pbr=pb)
# --- 低點 + 後五根:找回補點 ---
import pandas as pd
from low5k import feats
F=feats(day,code,ent,ix,{code:tb},pd.read_pickle(f'tickmin/{day}.pkl'))
cov=next((f for f in F if f['後5買賣比']>=1.5 and f['後5大賣']<=0 and f['收上Ka'] and f['Ka拐上'] and f['離Kb低']>=-1.2),None)
sys_xt,sys_x,sys_ret=xt,x,ret
if cov: ix=T.index(cov['確認']); xt=cov['確認']; x=cov['確認價']; why='低點後五根回補'; ret=(c[ent]-x)/c[ent]*100-0.22

fig,(ax,av)=plt.subplots(2,1,figsize=(15,8.5),sharex=True,gridspec_kw=dict(height_ratios=[3.2,1]))
for i in range(len(tb)):
    col='#d62728' if c[i]>=o[i] else '#2ca02c'
    ax.vlines(i,l[i],h[i],color=col,lw=1); ax.add_patch(plt.Rectangle((i-0.35,min(o[i],c[i])),0.7,max(abs(c[i]-o[i]),0.05),color=col))
    av.bar(i,v[i]/1000,color=col,width=0.7)
X=np.arange(len(tb))
ax.plot(X,ka,color='#1f77b4',lw=1.3,label='Ka(10)'); ax.plot(X,kb,color='#9467bd',lw=1.8,label='Kb(28)'); ax.plot(X,vw,color='#ff9f1c',lw=1.2,ls='--',label='VWAP')
ax.scatter(k,c[k],s=170,marker='v',color='#4dabf7',edgecolors='k',zorder=6)
ax.annotate(f'① 藍點 {sig} 啟動訊號（{c[k]:g}）\n準備做空，先不進場，等股價回到 Kb',(k,c[k]),xytext=(k+18,c[k]-4.5*U),fontsize=10.5,color='#1971c2',arrowprops=dict(arrowstyle='->',color='#1971c2'))
for j in up: ax.scatter(j,h[j],s=70,marker='x',color='gray',zorder=6)
if up: ax.annotate(f'② {T[up[0]]}～{T[up[-1]]} 碰 Kb 收在 Kb 上\n（往上衝）不進，繼續等',(up[-1],h[up[-1]]),xytext=(up[-1]+18,h[up[-1]]+1.5*U),fontsize=10.5,color='dimgray',arrowprops=dict(arrowstyle='->',color='gray'))
for j in far:
    ax.scatter(j,c[j],s=90,marker='x',color='#e8590c',zorder=6)
    ax.annotate(f'{T[j]} 碰 Kb 收在下，但收 {c[j]:g} 離 Kb {(c[j]/kb[j]-1)*100:.1f}%\n太遠 → 不進，等下一根',(j,c[j]),xytext=(j+60,c[j]-6.2*U),fontsize=9.5,color='#e8590c',bbox=dict(fc='white',ec='#e8590c',alpha=0.9),arrowprops=dict(arrowstyle='->',color='#e8590c'))
ax.scatter(ent,c[ent],s=240,marker='v',color='red',edgecolors='k',zorder=7)
ax.annotate(f'③ 做空 {T[ent]} @ {c[ent]:g}\n最高 {h[ent]:g} 碰 Kb {kb[ent]:.1f}，收 {c[ent]:g} 壓在 Kb 下（離 {(c[ent]/kb[ent]-1)*100:.1f}%）',(ent,c[ent]),xytext=(ent+20,c[ent]-1*U),fontsize=11,color='red',arrowprops=dict(arrowstyle='->',color='red'))
ax.scatter(ix,x,s=180,marker='s',color='black',zorder=9)
if cov: ax.scatter(T.index(sys_xt),sys_x,s=90,marker='s',color='gray',zorder=7)
if cov: ax.annotate(f'（對照：抱到 {sys_xt} @ {sys_x:g}，{sys_ret:+.2f}%）',(T.index(sys_xt),sys_x),xytext=(max(5,T.index(sys_xt)-120),sys_x+5.5*U),fontsize=9.5,color='gray',arrowprops=dict(arrowstyle='->',color='gray'))
lab4=('低點後五根確認' if cov else f'沒有符合的低點 → 系統{why}')
ax.annotate(f'④ 平倉 {xt} @ {x:g}（{lab4}）\n扣成本 {ret:+.2f}%',(ix,x),xytext=(min(ix+30,len(tb)-175),min(x+9*U,h.max()-2.5*U)),fontsize=11,arrowprops=dict(arrowstyle='->'))
ax.axvspan(ent,ix,color='#ffe066',alpha=0.25)
av.text(0.30,0.42,f'對照：藍點 {sig} 直接進 {c[k]:g} → {xA} {wA} @ {xpA:g}（{(c[k]-xpA)/c[k]*100-0.22:+.2f}%）',transform=av.transAxes,fontsize=9.5,color='#1971c2',va='top')

# --- 低點 + 後五根 ---
for f in F:
    i=T.index(f['低點']); ok=f['後5買賣比']>=1.5 and f['後5大賣']<=0 and f['收上Ka'] and f['Ka拐上'] and f['離Kb低']>=-1.2
    if ok:
        j=T.index(f['確認'])
        ax.scatter(i,f['低'],s=320,facecolors='none',edgecolors='#2b8a3e',lw=2.8,zorder=8)
        ax.scatter(j,f['確認價'],s=200,marker='^',color='#2b8a3e',edgecolors='k',zorder=8)
        ax.axvspan(i+0.5,j+0.5,color='#8ce99a',alpha=0.35)
        ax.annotate(f"⑤ 低點 {f['低點']} {f['低']:g}，後五根確認 {f['確認']} {f['確認價']:g}\n主動買/賣 {f['後5買賣比']:.2f}、大單賣 0、站上 Ka、Ka 拐上、離 Kb {f['離Kb低']:.1f}%\n",(j,f['確認價']),xytext=(j+30,f['確認價']-3.4*U),fontsize=10.5,color='#2b8a3e',arrowprops=dict(arrowstyle='->',color='#2b8a3e'))
    else:
        ax.scatter(i,f['低'],s=110,facecolors='none',edgecolors='gray',lw=1.5,zorder=7)
        rs=[]
        if f['後5買賣比']<1.5: rs.append(f"買/賣{f['後5買賣比']:.1f}")
        if f['後5大賣']>0: rs.append(f"大賣{f['後5大賣']:.0f}")
        if not f['收上Ka']: rs.append('沒站上Ka')
        if not f['Ka拐上']: rs.append('Ka沒拐上')
        if f['離Kb低']<-1.2: rs.append(f"離Kb{f['離Kb低']:.1f}%")
        ax.text(i,f['低']-0.9*U,f"{f['低點']}\n"+'\n'.join(rs),fontsize=7.5,color='dimgray',ha='center',va='top')
av.text(0.30,0.80,'灰圈＝候選低點（創新低、後 5 根沒破）但後五根不符合\n綠圈＝符合（主動買/賣 ≥1.5、無大單賣、站上 Ka、Ka 拐上、低點離 Kb ≥ −1.2%）',transform=av.transAxes,fontsize=9.5,color='#2b8a3e',va='top')
ax.axhline(y,color='gray',ls=':',lw=1); ax.text(len(tb)-1,y,' 昨收',va='center',color='gray')
ax.set_ylim(l.min()-6.5*U,h.max()+1.5*U); ax.set_title(f'{code}  {day}  藍點啟動 → 等碰 Kb 收 K → 收在 Kb 下才空 ＋ 低點後五根',fontsize=14); ax.legend(loc='upper right'); ax.grid(alpha=0.25)
tk=list(range(0,len(tb),15)); av.set_xticks(tk); av.set_xticklabels([T[i] for i in tk]); av.set_ylabel('張'); av.grid(alpha=0.25)
plt.tight_layout(); f=f'kbplot_{code}_{day}.png'; plt.savefig(f,dpi=110); print(f, T[ent], c[ent], xt, x, why, round(ret,2), [T[j] for j in up])
