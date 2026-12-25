import sys, os, pandas as pd, time
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); import v1zk_live as V
part,N=int(sys.argv[1]),int(sys.argv[2]); PFX=sys.argv[3]; E=pd.read_pickle(PFX+'_E.pkl').drop_duplicates(['day','code','i']).sort_values(['day','code','i']).reset_index(drop=True)
U=E[E.index%N==part]; f=f'{PFX}_sim_{part}.pkl'; done=pd.read_pickle(f) if os.path.exists(f) else pd.DataFrame(columns=['day','code','i','x','xt','why'])
old=pd.concat([pd.read_pickle(f'{q}_sim_{p}.pkl') for q in ('sec','kb') if q!=PFX for p in range(4) if os.path.exists(f'{q}_sim_{p}.pkl')]) if PFX!='sec' else done
old=old.merge(U[['day','code','i']],on=['day','code','i']); done=pd.concat([done,old]).drop_duplicates(['day','code','i'])
key=set(zip(done.day,done.code,done.i)); out=done.to_dict('records'); t0=time.time(); TB={}
for r in U.itertuples():
    if (r.day,r.code,r.i) in key: continue
    if time.time()-t0>150: break
    if r.day not in TB: TB={r.day:V.read_bars(r.day,{})}
    tb=TB[r.day][r.code]; y=V._prev_close(r.day,r.code); pb=V._pbar(r.day,r.code)
    try: xt,x,why=V.imp_sim(tb,int(r.i),-1,r.e,r.day,y,ns=True,pbr=pb)
    except Exception as ex: xt,x,why=None,None,'err'
    out.append(dict(day=r.day,code=r.code,i=r.i,x=x,xt=xt,why=why))
pd.DataFrame(out).to_pickle(f); print(part,len(out),'/',len(U))
