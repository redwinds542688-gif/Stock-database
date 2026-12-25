# 空單期間的低點候選:創新低(進場後)且之後 5 根沒破 → 第 5 根收完時確認;列出後五根的變化
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
def feats(day,code,i0,xi,TB,tm):
    tb=TB[code]; T=[q[0] for q in tb]; pb=V._pbar(day,code)
    o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb]); v=np.array([q[5] for q in tb])
    pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float); kb=np.array(V._ma(pc+list(c),28)[n:],dtype=float)
    g=tm[tm.code.astype(str)==code].set_index('m').reindex(T).fillna(0); bv=g.bv.values; sv=g.sv.values; bbv=g.bbv.values; bsv=g.bsv.values
    y=V._prev_close(day,code); out=[]; mn=l[i0]
    for i in range(i0+1,min(xi,len(tb)-5)):
        if l[i]>=mn: continue
        mn=l[i]
        if l[i+1:i+6].min()<l[i]: continue
        j=i+5; pre=slice(max(0,i-20),i-1)
        out.append(dict(低點=T[i],確認=T[j],低=l[i],確認價=c[j],跌幅昨收=(l[i]/y-1)*100,離Kb低=(c[i]/kb[i]-1)*100,
            低前3根賣倍=sv[i-2:i+1].mean()/max(sv[pre].mean(),1),後5賣倍=sv[i+1:j+1].mean()/max(sv[i-2:i+1].mean(),1),後5買賣比=bv[i+1:j+1].sum()/max(sv[i+1:j+1].sum(),1),
            後5大賣=bsv[i+1:j+1].sum(),後5大買=bbv[i+1:j+1].sum(),後5漲=(c[j]/l[i]-1)*100,收上Ka=c[j]>ka[j],Ka拐上=ka[j]>ka[j-1],後5量比=v[i+1:j+1].mean()/max(v[i-2:i+1].mean(),1)))
    return out
if __name__=='__main__':
    d='2026-12-23'; TB=V.read_bars(d,{}); tm=pd.read_pickle(f'tickmin/{d}.pkl'); T=[q[0] for q in TB['2327']]
    F=pd.DataFrame(feats(d,'2327',T.index('09:22'),T.index('13:24'),TB,tm)); pd.set_option('display.width',250); print(F.round(2).to_string(index=False))
