# 重做高低點研究:波段低(高)點候選 → 5 根沒破 → 判斷點 → 標記「先漲(跌)1.5% 才算」
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
TH=1.5; LOOK=10; K=5; HOR=90
FUT={'piv15','piv10','short_ok','long_ok','mfe_s','mfe_l'}
def day_rows(day):
    D=pd.read_pickle(f'build_cache/{day}.pkl'); D['code']=D.code.astype(str)
    num=[c for c in D.columns if c not in FUT and c not in ('code','t','day') and pd.api.types.is_numeric_dtype(D[c])]
    TB=V.read_bars(day,{}); f=f'tickmin/{day}.pkl'; TM=pd.read_pickle(f) if os.path.exists(f) else None
    if TM is not None: TM['code']=TM.code.astype(str)
    out=[]
    for code,G in D.groupby('code'):
        tb=TB.get(code)
        if not tb or len(tb)<60: continue
        T=[q[0] for q in tb]; o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb]); v=np.array([q[5] for q in tb])
        y=V._prev_close(day,code)
        if not y: continue
        pb=V._pbar(day,code); pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float); kb=np.array(V._ma(pc+list(c),28)[n:],dtype=float)
        if TM is not None:
            g=TM[TM.code==code].set_index('m').reindex(T).fillna(0); bv,sv,bbv,bsv=g.bv.values,g.sv.values,g.bbv.values,g.bsv.values
        else: bv=sv=bbv=bsv=np.zeros(len(T))
        Gi=G.set_index('t')
        end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1)
        for side in (1,-1):   # 1=低點(做多) -1=高點(做空)
            for i in range(LOOK,end-K-1):
                if side==1 and not (l[i]<=l[i-LOOK:i].min() and l[i+1:i+K+1].min()>=l[i]): continue
                if side==-1 and not (h[i]>=h[i-LOOK:i].max() and h[i+1:i+K+1].max()<=h[i]): continue
                j=i+K; p=c[j]
                if abs(p/y-1)*100>=7: continue
                ext=l[i] if side==1 else h[i]; lab=0; mfe=0
                for q in range(j+1,min(end,j+HOR)+1):
                    if side==1:
                        if l[q]<ext: break
                        mfe=max(mfe,(h[q]/p-1)*100)
                        if h[q]>=p*(1+TH/100): lab=1; break
                    else:
                        if h[q]>ext: break
                        mfe=max(mfe,(1-l[q]/p)*100)
                        if l[q]<=p*(1-TH/100): lab=1; break
                if T[j] not in Gi.index: continue
                row={k:Gi.at[T[j],k] for k in num}
                s5=slice(i+1,j+1); pre=slice(max(0,i-20),i-2)
                bs=sv[s5].sum(); bb=bv[s5].sum()
                row.update(day=day,code=code,side=side,t_ext=T[i],t=T[j],lab=lab,mfe=mfe,
                    後5主動比=(bb/max(bs,1)) if side==1 else (bs/max(bb,1)),
                    後5大單順=(bbv[s5].sum() if side==1 else bsv[s5].sum()),後5大單逆=(bsv[s5].sum() if side==1 else bbv[s5].sum()),
                    極點前3主動倍=((sv[i-2:i+1].mean()/max(sv[pre].mean(),1)) if side==1 else (bv[i-2:i+1].mean()/max(bv[pre].mean(),1))),
                    後5量比=v[s5].mean()/max(v[i-2:i+1].mean(),1),後5回升=side*(c[j]/ext-1)*100,
                    極點離Kb=(ext/kb[i]-1)*100,極點離Ka=(ext/ka[i]-1)*100,
                    KaKb差變化5=((ka[j]-kb[j])-(ka[i]-kb[i]))/p*100*side,Ka斜5=(ka[j]/ka[j-5]-1)*100*side,Kb斜5=(kb[j]/kb[j-5]-1)*100*side,
                    收過Ka=int(side*(c[j]-ka[j])>0),收過Kb=int(side*(c[j]-kb[j])>0),
                    極點對昨收=(ext/y-1)*100,打底根數=int((np.abs(l[max(0,i-10):i]/ext-1)*100<=0.5).sum()) if side==1 else int((np.abs(h[max(0,i-10):i]/ext-1)*100<=0.5).sum()),
                    是當天極值=int((l[i]<=l[:i].min()) if side==1 else (h[i]>=h[:i].max())))
                out.append(row)
    return pd.DataFrame(out)
if __name__=='__main__':
    os.makedirs('lh2',exist_ok=True)
    for d in sys.argv[1:]:
        f=f'lh2/{d}.pkl'
        if os.path.exists(f): continue
        R=day_rows(d); R.to_pickle(f); print(d,len(R),flush=True)
