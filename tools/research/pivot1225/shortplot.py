import pandas as pd, numpy as np, sys, os, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
plt.rcParams['font.family']='Noto Sans CJK JP'; plt.rcParams['axes.unicode_minus']=False
def sigs(D):
    out=[]
    for c,G in D.sort_values(['code','t']).groupby('code',sort=False):
        h=G.h.values; cl=G.c.values; v1=G['量倍1'].values; rb=G['高後回收比'].values; vw=G['離VWAP'].values; y=G['昨收'].values[0]; wd=G['m_寬度方向性'].values; t=G.t.values
        mx=np.maximum.accumulate(h); n=len(G); used=-1
        for i in range(1,n-3):
            if h[i]<mx[i] or h[i]<=mx[i-1] or v1[i]<2.0 or i<=used: continue
            if y and (h[i]/y-1)*100>=7.0: continue
            k=i+2
            if h[i+1:k+1].max()>h[i] or (cl[k]/h[i]-1)*100>-0.5 or not (rb[k]<=0.34) or not vw[k]<0: continue
            brk=np.where(h[k+1:]>h[i])[0]; used=k+1+brk[0] if len(brk) else n
            if wd[k]>-0.1: continue
            out.append(dict(code=c,i=i,k=k,th=t[i],t=t[k],hi=float(h[i]),px=float(cl[k]),close=float(cl[-1]),ret=(cl[k]-cl[-1])/cl[k]*100-0.22))
    return out
day=sys.argv[1]; D=pd.read_pickle(f'build_cache/{day}.pkl'); print([x for x in D.columns if x in('o','v','vwap','VWAP','名稱','name')])
S=pd.DataFrame(sigs(D)); print(S.sort_values('ret').to_string())
# --- 全期間訊號時間分佈 ---
if len(sys.argv)>2 and sys.argv[2]=='dist':
    A=[]
    for f in sorted(os.listdir('build_cache')):
        X=pd.DataFrame(sigs(pd.read_pickle('build_cache/'+f))); X['day']=f[:10]; A.append(X)
    A=pd.concat(A); A['bk']=pd.cut(A.t.str[:2].astype(int)*60+A.t.str[3:].astype(int),[0,544,555,570,600,660,800],labels=['~09:04','09:05-15','09:16-30','09:31-10:00','10:01-11:00','11:01~'])
    print(A.groupby('bk').ret.agg(['count','mean',lambda s:(s>0).mean()]).round(2))
    A.to_pickle('short_sigs.pkl')
# --- 畫圖 ---
if len(sys.argv)>3 and sys.argv[2]=='plot':
    code=sys.argv[3]; s=S[S.code.astype(str)==code].iloc[0]
    B=pd.read_csv(os.path.expanduser(f'~/mnt/bridge/bars_yuanta/{day}.csv')); B=B[B.code.astype(str)==code].reset_index(drop=True)
    tp=(B.high+B.low+B.close)/3; B['vwap']=(tp*B.volume).cumsum()/B.volume.cumsum()
    y=D[D.code.astype(str)==code]['昨收'].iloc[0]
    fig,(ax,av)=plt.subplots(2,1,figsize=(15,8),sharex=True,gridspec_kw=dict(height_ratios=[3,1]))
    x=np.arange(len(B))
    for i,r in B.iterrows():
        col='#d62728' if r.close>=r.open else '#2ca02c'
        ax.vlines(i,r.low,r.high,color=col,lw=1); ax.add_patch(plt.Rectangle((i-0.35,min(r.open,r.close)),0.7,max(abs(r.close-r.open),0.001),color=col))
        av.bar(i,r.volume/1000,color=col,width=0.7)
    ax.plot(x,B.vwap,color='#ff9f1c',lw=1.6,label='VWAP')
    ax.axhline(y,color='gray',ls=':',lw=1); ax.text(len(B)-1,y,' 昨收',va='center',color='gray')
    ih=B.index[B.time==s.th][0]; ik=B.index[B.time==s.t][0]
    ax.scatter(ih,B.high[ih],s=260,facecolors='none',edgecolors='purple',lw=2.5,zorder=5)
    ax.annotate(f'① 爆量創新高 {s.th}\n{B.high[ih]:g}（量 ≥2 倍）',(ih,B.high[ih]),xytext=(ih+12,B.high[ih]),fontsize=11,color='purple',arrowprops=dict(arrowstyle='->',color='purple'))
    ax.scatter(ik,s.px,s=200,marker='v',color='blue',zorder=6)
    ax.annotate(f'② 做空 {s.t} @ {s.px:g}\n2 根沒再高、回落 ≥0.5%、拉不回 1/3、\n破 VWAP、大盤寬度轉弱',(ik,s.px),xytext=(ik+25,s.px-(s.hi-s.close)*0.25),fontsize=11,color='blue',arrowprops=dict(arrowstyle='->',color='blue'))
    ax.scatter(len(B)-1,s.close,s=200,marker='s',color='black',zorder=6)
    ax.annotate(f'③ 收盤平倉 {s.close:g}\n扣成本 {s.ret:+.2f}%',(len(B)-1,s.close),xytext=(len(B)-60,s.close+(s.hi-s.close)*0.15),fontsize=11,arrowprops=dict(arrowstyle='->'))
    ax.axvspan(ik,len(B)-1,color='#ffe066',alpha=0.25)
    ax.set_title(f'{code}  {day}  最高點做空規則（盤中版）',fontsize=14); ax.legend(loc='upper right'); ax.grid(alpha=0.25)
    tk=list(range(0,len(B),15)); av.set_xticks(tk); av.set_xticklabels(B.time[tk],rotation=0); av.set_ylabel('張'); av.grid(alpha=0.25)
    plt.tight_layout(); plt.savefig(f'short_{code}_{day}.png',dpi=110); print('saved')
