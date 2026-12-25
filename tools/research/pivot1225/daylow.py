# 2026-12-25 11:28 使用者「換最低點 同樣邏輯 包含最低點後面五根 再找」:當天唯一最低點(不含跌停)+ 後 5 根
import pandas as pd, numpy as np, json
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
N={k:v.rstrip('*') for k,v in json.load(open('names.json',encoding='utf-8')).items()}
D=D.sort_values(['day','code','t']).reset_index(drop=True)
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL'}
cols=[c for c in D.columns if c not in skip]
out=[]; meta=[]; n_lim=n_late=0
for (d,c),G in D.groupby(['day','code'],sort=False):
    h=G.l.values; i=int(np.argmin(h)); hp=float(h[i]); y=float(G['昨收'].iloc[i])
    if y and (hp/y-1)*100<=-7.0: n_lim+=1; continue          # 跌停(或幾乎跌停)不算
    if i+5>=len(G): n_late+=1; continue                       # 高點後不到 5 根
    after=G.iloc[i+1:]; lo=float(after.h.max()); klo=int(np.argmax(after.h.values))+1
    m={'日期':d,'代碼':c,'名稱':N.get(c,''),'低點時間':G.t.iloc[i],'低點價':hp,'低點對昨收%':round((hp/y-1)*100,2) if y else None,
       '之後最大反彈%':round((lo/hp-1)*100,3),'反彈到最高花幾分':klo,'反彈最高時間':after.t.iloc[klo-1],'收盤對低點%':round((float(G.c.iloc[-1])/hp-1)*100,3),
       '低點前跌幅%(對當天最高)':round((hp/float(G.h.iloc[:i+1].max())-1)*100,3)}
    meta.append(m)
    for k in range(6):
        r=G.iloc[i+k]; rec=dict(m); rec['第幾根(0=低點)']=k; rec['時間']=r.t
        rec['這根收盤對低點%']=round((float(r.c)/hp-1)*100,3); rec['這根最高對低點%']=round((float(r.h)/hp-1)*100,3)
        for cc in cols:
            x=r[cc]; rec[('環境·'+cc[2:]) if cc.startswith('m_') else cc]=None if pd.isna(x) else (round(float(x),4) if isinstance(x,(float,np.floating)) else x)
        out.append(rec)
R=pd.DataFrame(out); M=pd.DataFrame(meta)
R.to_csv('每日最低點_含後5根_20天.csv',index=False,encoding='utf-8-sig'); M.to_csv('每日最低點_摘要_20天.csv',index=False,encoding='utf-8-sig')
print('股票日',len(M),'(排除跌停',n_lim,'低點太晚',n_late,')','列',len(R))
print('之後最大回落%分布',M['之後最大反彈%'].describe(percentiles=[.1,.25,.5,.75,.9]).round(2).to_dict())
t=M['低點時間'].str[:2].astype(int)*60+M['低點時間'].str[3:].astype(int)
print('低點時間分布',pd.cut(t,[539,545,560,570,600,660,720,811],labels=['09:00~05','09:06~20','09:21~30','09:31~10:00','10~11','11~12','12~13:30']).value_counts(sort=False).to_dict())
