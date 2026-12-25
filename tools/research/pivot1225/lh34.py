# 隨意多(買強):盤中「收盤創當天新高」的突破 → 下一根開盤買;破突破那根低點平、浮賺≥3%後整根K在Ka下黑K平、13:24
# 每個突破記 build_cache 該分鐘全部參數 + 量能倍數(這根量 ÷ 前 20 根均量)、前 5 根量倍;已漲 ≥7% 不做
import sys, os, pandas as pd, numpy as np
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
FUT={'piv15','piv10','short_ok','long_ok','mfe_s','mfe_l'}
os.makedirs('lh34',exist_ok=True)
for day in sys.argv[1:]:
    out=f'lh34/{day}.pkl'
    if os.path.exists(out): continue
    D=pd.read_pickle(f'build_cache/{day}.pkl'); D['code']=D.code.astype(str)
    D=D[[c for c in D.columns if c not in FUT]].set_index(['code','t'])
    TB=V.read_bars(day,{}); rows=[]
    for code,tb in TB.items():
        if (code,tb[0][0]) not in D.index and code not in D.index.get_level_values(0): continue
        T=[q[0] for q in tb]; o=np.array([q[1] for q in tb]); h=np.array([q[2] for q in tb]); l=np.array([q[3] for q in tb]); c=np.array([q[4] for q in tb]); v=np.array([q[5] for q in tb],float)
        y=V._prev_close(day,code)
        if not y: continue
        pb=V._pbar(day,code); pc=[q[4] for q in pb][-40:]; n=len(pc); ka=np.array(V._ma(pc+list(c),10)[n:],dtype=float)
        end=next((j for j,t in enumerate(T) if t>='13:24'),len(T)-1)
        for i in range(5,end):
            if c[i]<=h[:i].max() or T[i+1]>'13:10': continue
            if (c[i]/y-1)*100>=7: continue
            av=max(v[max(0,i-20):i].mean(),1)
            e=o[i+1]; sl=l[i]; x=None
            for q in range(i+1,end+1):
                if l[q]<sl: x,w=sl,'破低'; break
                if (h[i+1:q+1].max()-e)/e*100>=3 and h[q]<ka[q] and c[q]<o[q]: x,w=c[q],'整根K在Ka下'; break
            if x is None: x,w=c[end],'13:24'
            row=dict(day=day,code=code,t=T[i],量能倍=v[i]/av,前5量倍=v[i-5:i+1].mean()/av,突破幅=(c[i]/h[:i].max()-1)*100,K實體幅=(c[i]/o[i]-1)*100,停損距=(e-sl)/e*100,why=w,r=(x-e)/e*100-0.22)
            try: row.update(D.loc[(code,T[i])].to_dict())
            except KeyError: pass
            rows.append(row)
    R=pd.DataFrame(rows); R['贏']=(R.r>0).astype('int8')
    for col in R.columns:
        if R[col].dtype=='float64': R[col]=R[col].astype('float32')
    R.to_pickle(out); print(day,len(R),f'{R.贏.mean():.0%}',f'{R.r.mean():+.2f}%',flush=True)
