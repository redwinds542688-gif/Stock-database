# 隨意多空版 一天循環(研究):空 → 反漲訊號平倉(並當做多啟動)→ 拉回碰 Kb 守住做多 → 要跌訊號平倉(並當做空啟動)→ …
import sys, os, numpy as np, pandas as pd, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
plt.rcParams['font.family']='Noto Sans CJK JP'; plt.rcParams['axes.unicode_minus']=False
KD, BODY, KBX = 0.5, float(os.environ.get('BODY','0.0')), 1.2
ARM=float(os.environ.get('ARM','0.0')); WR=os.environ.get('WR','1')=='1'; WRD=float(os.environ.get('WRD','0.5')); ENT=os.environ.get('ENT','kb'); ENTS=os.environ.get('ENTS',ENT); ENTL=os.environ.get('ENTL',ENT); PB=int(os.environ.get('PB','3')); ACC=os.environ.get('ACC','1')=='1'; RS=os.environ.get('RS','1')=='1'; NEAR=float(os.environ.get('NEAR','0.2')); MINW=float(os.environ.get('MINW','0.015')); ENTL2=os.environ.get('ENTL2',''); MKT=os.environ.get('MKT','0')=='1'; STN=int(os.environ.get('STN','0')); NB=os.environ.get('NB','09:00'); AUTO=os.environ.get('AUTO','0')=='1'; AMKT=os.environ.get('AMKT','0')=='1'; HLD=os.environ.get('HLD','0')=='1'; LREQ=os.environ.get('LREQ','0')=='1'; LWIN=int(os.environ.get('LWIN','30')); STL=os.environ.get('STL','0')=='1'; MKTD=float(os.environ.get('MKTD','1.0')); MKTT=os.environ.get('MKTT','1')=='1'; BASEN=int(os.environ.get('BASEN','10')); BASER=float(os.environ.get('BASER','0.8')); OBVC=os.environ.get('OBVC','1')=='1'; WID2=os.environ.get('WID2','1')=='1'; NOLOW=os.environ.get('NOLOW','0')=='1'
_C={}
def run(day, code, sig):
    if _C.get('d')!=day: _C.clear(); _C.update(d=day,tb=V.read_bars(day,{}),tm=pd.read_pickle(f'tickmin/{day}.pkl'))
    if 'ix' not in _C:
        D=pd.read_pickle(f'build_cache/{day}.pkl'); sx=D.groupby('t')['m_加權'].first().dropna().sort_index()
        xv=list(sx.values); _C['ix']=dict(zip(sx.index,xv)); _C['ixo']=xv[0] if xv else 0
        xka=V._ma(xv,10); xkb=V._ma(xv,28); _C['ixk']={t:(xka[j],xkb[j],xka[j-1] if j else None,xkb[j-1] if j else None) for j,t in enumerate(sx.index)}
    tb=_C['tb'][code]; T=[q[0] for q in tb]; pb=V._pbar(day,code)
    o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb]); v=np.array([q[5] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float); kb=np.array(V._ma(pc+list(c),28)[n:],dtype=float)
    tm=_C['tm']; g=tm[tm.code.astype(str)==code].set_index('m').reindex(T).fillna(0)
    bv,sv,bbv,bsv=g.bv.values,g.sv.values,g.bbv.values,g.bsv.values
    end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1); body=(c-o)/o*100
    CA=np.array([q[4] for q in pb]+list(c)); VA=np.array([q[5] for q in pb]+list(v))/1000; OB=np.cumsum(np.sign(np.diff(CA,prepend=CA[0]))*VA)
    n1=len(pb); o10=np.array(V._ma(list(OB),10),dtype=float)[n1:]; o28=np.array(V._ma(list(OB),28),dtype=float)[n1:]; OB=OB[n1:]
    def rev_up(i,i0,e=None,st=False):   # 反漲訊號:(空單已浮賺 ≥ARM%)紅K站上Ka;或 低點(i-5)後五根
        if not st and l[i]>ka[i] and c[i]>o[i] and body[i]>=BODY and (e is None or ((e-l[i0:i+1].min())/e*100>=ARM and (c[i0+1:i]<ka[i0+1:i]).any())): return '整根紅K在Ka上'
        j=i-5
        if (st or not NOLOW) and j>i0 and l[j]<=l[i0:j].min() and l[j+1:i+1].min()>=l[j]:
            if bv[j+1:i+1].sum()>=1.5*max(sv[j+1:i+1].sum(),1) and bsv[j+1:i+1].sum()==0 and c[i]>ka[i] and ka[i]>ka[i-1] and (c[j]/kb[j]-1)*100>=-KBX: return '低點後五根'
        return None
    def rev_dn(i,i0,e=None,st=False):   # 要跌訊號:(多單已浮賺 ≥ARM%)黑K跌破Ka;或 高點(i-5)後五根
        if not st and h[i]<ka[i] and c[i]<o[i] and body[i]<=-BODY and (e is None or ((h[i0:i+1].max()-e)/e*100>=ARM and (c[i0+1:i]>ka[i0+1:i]).any())): return '整根黑K在Ka下'
        j=i-5
        if (st or not NOLOW) and j>i0 and h[j]>=h[i0:j].max() and h[j+1:i+1].max()<=h[j]:
            if sv[j+1:i+1].sum()>=1.5*max(bv[j+1:i+1].sum(),1) and bbv[j+1:i+1].sum()==0 and c[i]<ka[i] and ka[i]<ka[i-1] and (c[j]/kb[j]-1)*100<=KBX: return '高點後五根'
        return None
    def mkt(i,sd):
        if not MKT: return True
        t=T[i]; ks=[k for k in _C['ix'] if k<=t]
        if not ks: return True
        k=ks[-1]; now=_C['ix'][k]-_C['ixo']; a,b,a0,b0=_C['ixk'][k]
        upx=None not in (a,b,a0,b0) and a>a0 and b>b0; dnx=None not in (a,b,a0,b0) and a<a0 and b<b0
        if sd<0: return now>=-MKTD and not (MKTT and upx)
        return now<=MKTD and not (MKTT and dnx)
    def stS(i):
        if not STN: return True
        a=i-STN+1
        if a<1: return False
        return all(kb[j]<kb[j-1] and ka[j]<kb[j] for j in range(a,i+1))
    def stL(i):
        if not STN: return True
        a=i-STN+1
        if a<1: return False
        return all(kb[j]>kb[j-1] and ka[j]>kb[j] for j in range(a,i+1)) if STL else all(kb[j]>kb[j-1] for j in range(a,i+1))
    if AUTO:
        armi=next((j for j,t in enumerate(T) if t>=NB),len(T)-1); arm=0; ev=[]; pos=0; e=None; ei=None
    else:
        ev=[]; pos=0; e=None; ei=None; arm=-1; armi=T.index(sig); ev.append((armi,'啟動空',c[armi],'藍點'))
    def ixdir(i):
        ks=[k for k in _C['ix'] if k<=T[i]]
        if not ks: return 0
        a,b,a0,b0=_C['ixk'][ks[-1]]
        if None in (a,b,a0,b0): return 0
        return 1 if (a>a0 and b>b0) else -1 if (a<a0 and b<b0) else 0
    hl=None
    for i in range(armi+1,end+1):
        if AUTO and pos==0:
            d=1 if (ka[i]>ka[i-1] and kb[i]>kb[i-1]) else -1 if (ka[i]<ka[i-1] and kb[i]<kb[i-1]) else 0
            if AMKT and d and ixdir(i)==-d: d=0
            if HLD or LREQ:
                if rev_dn(i,max(armi,i-30),st=True): hl=(-1,i); ev.append((i,'高點後五根',c[i],'轉空'))
                elif rev_up(i,max(armi,i-30),st=True): hl=(1,i); ev.append((i,'低點後五根',c[i],'轉多'))
                if hl and i-hl[1]<=10: d=hl[0]
            if LREQ and d==1 and not (hl and hl[0]==1 and i-hl[1]<=LWIN): d=0
            if d and d!=arm: arm=d; ev.append((i,'啟動多' if d>0 else '啟動空',c[i],'個股KaKb'+('向上' if d>0 else '向下')))
        if pos==0 and T[i]<='12:30' and T[i]>=NB and ((arm==-1 and mkt(i,-1) and stS(i)) or (arm==1 and mkt(i,1) and stL(i))):
            gd=(ka[i]/kb[i]-1)*100; gd0=(ka[i-1]/kb[i-1]-1)*100; gd00=(ka[i-2]/kb[i-2]-1)*100
            accS=(not ACC) or ((gd-gd0)<0 and (gd0-gd00)>0 if RS else (gd-gd0)<=(gd0-gd00)); accL=(not ACC) or ((gd-gd0)>0 and (gd0-gd00)<0 if RS else (gd-gd0)>=(gd0-gd00))
            if arm==-1 and ENTS=='user5' and h[max(0,i-PB):i+1].max()>=kb[max(0,i-PB):i+1].min() and c[i]<kb[i] and c[i]<o[i] and ka[i]<ka[i-1] and kb[i]<kb[i-1] and gd0-gd>=MINW: pos=-1; e=c[i]; ei=i; ev.append((i,'空',c[i],'碰Kb+KaKb向下+Ka往Kb下方靠')); continue
            if arm==-1 and ENTS=='user3' and ka[i]<kb[i] and kb[i]<kb[i-1] and h[max(0,i-5):i+1].max()>=kb[max(0,i-5):i+1].min() and c[i]<o[i] and c[i]<ka[i] and ka[i]<=ka[i-1] and OB[i]<o10[i] and OB[i-1]>=o10[i-1] and OB[i]<o28[i]: pos=-1; e=c[i]; ei=i; ev.append((i,'空',c[i],'反彈碰Kb後帶量跌回Ka+OBV翻下')); continue
            if arm==-1 and ENTS=='user2' and h[i]>=kb[i]*(1-NEAR/100) and c[i]<kb[i] and c[i]<o[i] and ka[i]<kb[i] and ka[i]<ka[i-1] and kb[i]<kb[i-1] and gd<gd0 and (gd0<=gd00 or not WID2) and (not OBVC or (OB[i]<o10[i] and OB[i]<o28[i])): pos=-1; e=c[i]; ei=i; ev.append((i,'空',c[i],'近Kb+KaKb向下+乖離變大')); continue
            if arm==-1 and ENTS=='user' and h[max(0,i-PB):i+1].max()>=kb[max(0,i-PB):i+1].min() and c[i]<kb[i] and ka[i]<kb[i] and ka[i]<ka[i-1] and kb[i]<kb[i-1] and gd<gd0: pos=-1; e=c[i]; ei=i; ev.append((i,'空',c[i],'碰Kb+KaKb向下+乖離變大')); continue
            if arm==-1 and ENTS=='combo' and accS and ka[i]<kb[i] and kb[i]<kb[i-1] and ka[i]<ka[i-1] and gd<gd0 and c[i]<o[i] and c[i]<ka[i] and h[max(0,i-PB):i+1].max()>=ka[max(0,i-PB):i+1].min(): pos=-1; e=c[i]; ei=i; ev.append((i,'空',c[i],'反彈碰Ka後乖離擴大')); continue
            if arm==-1 and ENTS=='gap' and ka[i]<kb[i] and gd<gd0 and c[i]<o[i] and c[i]<ka[i] and kb[i]<kb[i-1]: pos=-1; e=c[i]; ei=i; ev.append((i,'空',c[i],'乖離擴大')); continue
            if arm==-1 and ENTS=='kb' and h[i]>=kb[i] and c[i]<kb[i] and (kb[i]/c[i]-1)*100<=KD: pos=-1; e=c[i]; ei=i; ev.append((i,'空',c[i],'壓Kb')); continue
            if arm==1 and ENTL=='user5' and l[max(0,i-PB):i+1].min()<=kb[max(0,i-PB):i+1].max() and c[i]>kb[i] and c[i]>o[i] and ka[i]>ka[i-1] and kb[i]>kb[i-1] and gd-gd0>=MINW: pos=1; e=c[i]; ei=i; ev.append((i,'多',c[i],'碰Kb+KaKb向上+Ka往Kb上方靠')); continue
            if arm==1 and ENTL2=='base' and c[i]>o[i] and c[i]>ka[i] and c[i]>kb[i] and c[i-1]<=max(ka[i-1],kb[i-1]) and kb[i]>kb[i-1] and OB[i]>o10[i] and OB[i]>o28[i] and (OB[i-1]<=o10[i-1] or OB[i-1]<=o28[i-1]) and (h[max(0,i-BASEN):i].max()/l[max(0,i-BASEN):i].min()-1)*100<=BASER: pos=1; e=c[i]; ei=i; ev.append((i,'多',c[i],'打底翻多(站上KaKb+OBV)')); continue
            if arm==1 and ENTL=='user3' and ka[i]>kb[i] and kb[i]>kb[i-1] and l[max(0,i-5):i+1].min()<=kb[max(0,i-5):i+1].max() and c[i]>o[i] and c[i]>ka[i] and ka[i]>=ka[i-1] and OB[i]>o10[i] and OB[i-1]<=o10[i-1] and OB[i]>o28[i]: pos=1; e=c[i]; ei=i; ev.append((i,'多',c[i],'拉回碰Kb後帶量站回Ka+OBV翻上')); continue
            if arm==1 and ENTL=='user2' and l[i]<=kb[i]*(1+NEAR/100) and c[i]>kb[i] and c[i]>o[i] and ka[i]>kb[i] and ka[i]>ka[i-1] and kb[i]>kb[i-1] and gd>gd0 and (gd0>=gd00 or not WID2) and (not OBVC or (OB[i]>o10[i] and OB[i]>o28[i])): pos=1; e=c[i]; ei=i; ev.append((i,'多',c[i],'近Kb+KaKb向上+乖離變大+OBV')); continue
            if arm==1 and ENTL=='user' and l[max(0,i-PB):i+1].min()<=kb[max(0,i-PB):i+1].max() and c[i]>kb[i] and ka[i]>kb[i] and gd0>0 and gd0<gd00 and ka[i]>ka[i-1] and kb[i]>kb[i-1] and gd-gd0>=MINW: pos=1; e=c[i]; ei=i; ev.append((i,'多',c[i],'碰Kb+KaKb向上+乖離變大')); continue
            if arm==1 and ENTL=='combo' and accL and ka[i]>kb[i] and kb[i]>kb[i-1] and ka[i]>ka[i-1] and gd>gd0 and c[i]>o[i] and c[i]>ka[i] and l[max(0,i-PB):i+1].min()<=ka[max(0,i-PB):i+1].max(): pos=1; e=c[i]; ei=i; ev.append((i,'多',c[i],'拉回碰Ka後乖離擴大')); continue
            if arm==1 and ENTL=='gap' and ka[i]>kb[i] and gd>gd0 and c[i]>o[i] and c[i]>ka[i] and kb[i]>kb[i-1]: pos=1; e=c[i]; ei=i; ev.append((i,'多',c[i],'乖離擴大')); continue
            if arm==1 and ENTL=='kb' and l[i]<=kb[i] and c[i]>kb[i] and (c[i]/kb[i]-1)*100<=KD: pos=1; e=c[i]; ei=i; ev.append((i,'多',c[i],'守Kb')); continue
        if pos==-1:
            w=rev_up(i,ei,e) or ('紅K站上Kb(方向錯)' if WR and c[i]>kb[i]*(1+WRD/100) and c[i]>o[i] and ka[i]>ka[i-1] else None)
            if w: ev.append((i,'平空',c[i],w)); pos=0; arm=1; continue
        if pos==1:
            w=rev_dn(i,ei,e) or ('黑K跌破Kb(方向錯)' if WR and c[i]<kb[i]*(1-WRD/100) and c[i]<o[i] and ka[i]<ka[i-1] else None)
            if w: ev.append((i,'平多',c[i],w)); pos=0; arm=-1; continue
        if pos==0:   # 沒部位時,反向訊號只換「啟動方向」
            if arm==-1 and rev_up(i,max(armi,i-30),st=True): arm=1; ev.append((i,'啟動多',c[i],'反漲訊號'))
            elif arm==1 and rev_dn(i,max(armi,i-30),st=True): arm=-1; ev.append((i,'啟動空',c[i],'要跌訊號'))
    if pos: ev.append((end,'平空' if pos<0 else '平多',c[end],'13:24'))
    tr=[]; op=None
    for i,k,p,w in ev:
        if k in ('空','多'): op=(i,k,p)
        elif k.startswith('平') and op: r=((op[2]-p) if op[1]=='空' else (p-op[2]))/op[2]*100-0.22; tr.append((op,(i,p,w),r)); op=None
    return dict(T=T,o=o,h=h,l=l,c=c,v=v,ka=ka,kb=kb,ev=ev,tr=tr,y=V._prev_close(day,code))
if __name__=='__main__':
    day,code,sig=sys.argv[1:4]; R=run(day,code,sig); T,o,h,l,c,v,ka,kb=[R[k] for k in ('T','o','h','l','c','v','ka','kb')]
    U=(h.max()-l.min())/26.5
    fig,(ax,av)=plt.subplots(2,1,figsize=(15,8.5),sharex=True,gridspec_kw=dict(height_ratios=[3.2,1]))
    for i in range(len(T)):
        col='#d62728' if c[i]>=o[i] else '#2ca02c'
        ax.vlines(i,l[i],h[i],color=col,lw=1); ax.add_patch(plt.Rectangle((i-0.35,min(o[i],c[i])),0.7,max(abs(c[i]-o[i]),0.02*U),color=col)); av.bar(i,v[i]/1000,color=col,width=0.7)
    X=np.arange(len(T)); ax.plot(X,ka,color='#1f77b4',lw=1.3,label='Ka(10)'); ax.plot(X,kb,color='#9467bd',lw=1.8,label='Kb(28)')
    for (oi,k,op),(xi,xp,w),r in R['tr']:
        ax.axvspan(oi,xi,color='#ffe066' if k=='空' else '#a5d8ff',alpha=0.3)
    sty={'高點後五根':('X','purple',120),'低點後五根':('P','orange',120),'啟動空':('v','#4dabf7',120),'啟動多':('^','#ffa94d',120),'空':('v','red',240),'多':('^','#2b8a3e',240),'平空':('s','black',150),'平多':('s','black',150)}
    for n_,(i,k,p,w) in enumerate(R['ev']):
        m,cl,s=sty[k]; ax.scatter(i,p,marker=m,s=s,color=cl,edgecolors='k',zorder=7)
        dy=(-3.5 if k in ('空','啟動空','平多') else 3.0)*U*(1+0.35*(n_%3))
        ax.annotate(f'{k} {T[i]} {p:g}\n{w}',(i,p),xytext=(i+6,p+dy),fontsize=9.5,color=cl if cl!='black' else 'k',arrowprops=dict(arrowstyle='->',color='gray'),bbox=dict(fc='white',ec='none',alpha=0.8))
    tot=sum(r for *_,r in R['tr'])
    lines=[f"{k} {T[oi]} {op:g} → {T[xi]} {xp:g}（{w}）{r:+.2f}%" for (oi,k,op),(xi,xp,w),r in R['tr']]
    av.text(0.30,0.95,'\n'.join(lines)+f'\n合計 {tot:+.2f}%（每筆已扣成本 0.22%）',transform=av.transAxes,fontsize=10,va='top',bbox=dict(fc='white',ec='gray'))
    ax.axhline(R['y'],color='gray',ls=':',lw=1); ax.set_ylim(l.min()-4*U,h.max()+4*U)
    ax.set_title(f'{code}  {day}  隨意多空版（研究）：黃底=空單、藍底=多單；全靠訊號，無固定停利停損',fontsize=13); ax.legend(loc='upper right'); ax.grid(alpha=0.25)
    tk=list(range(0,len(T),15)); av.set_xticks(tk); av.set_xticklabels([T[i] for i in tk]); av.set_ylabel('張'); av.grid(alpha=0.25)
    plt.tight_layout(); f=f'fv_{code}_{day}.png'; plt.savefig(f,dpi=110); print(f); print('\n'.join(lines)); print('合計',round(tot,2))
