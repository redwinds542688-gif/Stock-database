# 2026-12-25 13:24 使用者「大環境參數 也要看 個股最高點前 / 最低點前 是怎樣、訊號出現時又是怎樣、第四五根後又是怎麼」
# 以個股真最高 / 真最低那根為 0,往前 20 根、往後 5 根,大環境(加權 / 台指 / 寬度 / 大盤量 / 委買賣比)+ 小環境(族群)的平均路徑:真 vs 假
import pandas as pd, numpy as np, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams['font.family']='Noto Sans CJK JP'; plt.rcParams['axes.unicode_minus']=False
D=pd.read_pickle('all2.pkl')[['day','code','t','h','l','昨收','piv15','m_加權','m_台指','m_寬度','m_大盤量倍1','m_大盤委買賣比15','族群近15','族群上漲比15']].sort_values(['day','code','t']).reset_index(drop=True)
OFF=list(range(-20,6))
V=[('m_加權','加權(對昨收%,以0根為基準的變化)',True),('m_台指','台指(變化)',True),('m_寬度','寬度(變化)',True),('m_大盤量倍1','大盤每分鐘量倍',False),('m_大盤委買賣比15','大盤委買賣比15',False),('族群近15','族群近15分%',False)]
res={}
for side in ('L','H'):
    TOP=[];FAKE=[]
    for (d,c),G in D.groupby(['day','code'],sort=False):
        ix=G.index.values; l=G.l.values; h=G.h.values; y=float(G['昨收'].iloc[0])
        if y and ((h.max()/y-1)*100>=7.0 or (l.min()/y-1)*100<=-7.0): continue
        P=l if side=='L' else h; i0=int(np.argmin(P) if side=='L' else np.argmax(P)); v=-1 if side=='L' else 1
        for j in np.where(G.piv15.values==v)[0]:
            if j<20 or j+5>=len(G): continue
            if j==i0: TOP.append(ix[j])
            elif (side=='L' and P[j]<=P[:j+1].min() and P[j]>P[i0]) or (side=='H' and P[j]>=P[:j+1].max() and P[j]<P[i0]): FAKE.append(ix[j])
    out={}
    for col,nm,rel in V:
        for tag,S in (('真',np.array(TOP)),('假',np.array(FAKE))):
            M=np.stack([D[col].values[S+o] for o in OFF],axis=1).astype(float)
            if rel: M=M-M[:,[OFF.index(0)]]
            out[(col,tag)]=np.nanmedian(M,axis=0)
    res[side]=(out,len(TOP),len(FAKE))
fig,axes=plt.subplots(len(V),2,figsize=(15,3.1*len(V)),sharex=True)
for ci,side in enumerate(('L','H')):
    out,nt,nf=res[side]
    for ri,(col,nm,rel) in enumerate(V):
        ax=axes[ri,ci]
        ax.plot(OFF,out[(col,'真')],color='#117a65' if side=='L' else '#922b21',lw=2.2,label=f'真{"最低" if side=="L" else "最高"}({nt})')
        ax.plot(OFF,out[(col,'假')],color='#999',lw=1.6,ls='--',label=f'假{"底" if side=="L" else "頭"}({nf})')
        ax.axvline(0,color='#333',lw=.8); ax.axvspan(2.5,5.5,color='#fdebd0',alpha=.6,lw=0); ax.grid(alpha=.25)
        ax.set_title(nm,fontsize=10,loc='left')
        if ri==0: ax.legend(fontsize=9,loc='upper left'); ax.text(0.5,1.25,('個股最低點' if side=='L' else '個股最高點')+':前 20 根 → 0 → 後 5 根',transform=ax.transAxes,ha='center',fontsize=13,fontweight='bold')
for ax in axes[-1]: ax.set_xlabel('相對個股高 / 低點的根數(0 = 高 / 低點那根;橘底 = 第 3~5 根)')
plt.tight_layout(); plt.savefig('大環境路徑_高低點前後.png',dpi=100,bbox_inches='tight')
# 數字表
rows=[]
for side in ('L','H'):
    out,_,_=res[side]
    for col,nm,rel in V:
        for o in (-20,-10,-5,-2,0,2,4,5):
            k=OFF.index(o); rows.append((('最低' if side=='L' else '最高'),nm,o,round(out[(col,'真')][k],3),round(out[(col,'假')][k],3)))
pd.DataFrame(rows,columns=['點','參數','第幾根','真','假']).to_csv('大環境路徑_高低點前後.csv',index=False,encoding='utf-8-sig')
for side in ('L','H'):
    out,nt,nf=res[side]; print('=====', '最低點' if side=='L' else '最高點', nt, nf)
    for col,nm,rel in V:
        print(f'  {nm[:12]:<12} 真 '+' '.join(f'{o:+d}:{out[(col,"真")][OFF.index(o)]:+.2f}' for o in (-20,-10,-5,0,2,5))+' | 假 '+' '.join(f'{o:+d}:{out[(col,"假")][OFF.index(o)]:+.2f}' for o in (-20,-10,-5,0,2,5)))
