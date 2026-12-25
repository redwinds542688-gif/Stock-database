# 2026-12-25 使用者「把圓圈的地方 所有的數值記錄起來 20天 每一檔監控 都從頭跑到尾 … 高點做一份研究 低點做另外一份研究」
# 圓圈 = zigzag 1.5% 波段高點 / 低點(和南亞圖同一套)。每個圓圈記錄那一根 K 當下的全部參數(個股 / 環境 m_ / 族群 / 時間過程),
# 另外附:前一段(進到這個圓圈的那一段)漲跌 % / 分鐘、後一段(事後才知道)漲跌 % / 分鐘、當天第幾個圓圈
import pandas as pd, numpy as np, json
D=pd.read_pickle('all2.pkl')
for _c in D.columns:
    if D[_c].dtype==np.float64: D[_c]=D[_c].astype(np.float32)
N={k:v.rstrip('*') for k,v in json.load(open('names.json',encoding='utf-8')).items()}
D=D.sort_values(['day','code','t']).reset_index(drop=True)
rows=[]
for (d,c),G in D.groupby(['day','code'],sort=False):
    idx=G.index[G.piv15!=0].tolist()
    if not idx: continue
    for n,i in enumerate(idx):
        r=D.loc[i]; kind='高點' if r.piv15==1 else '低點'; price=float(r.h if kind=='高點' else r.l)
        def pp(j): x=D.loc[j]; return float(x.h if x.piv15==1 else x.l)
        prev=idx[n-1] if n>0 else G.index[0]; nxt=idx[n+1] if n+1<len(idx) else None
        p_prev=pp(prev) if n>0 else float(D.loc[prev,'o'])
        rec={'日期':d,'代碼':c,'名稱':N.get(c,''),'時間':r.t,'類型':kind,'價':price,'當天第幾個圓圈':n+1,
             '前段漲跌%':round((price/p_prev-1)*100,3),'前段分鐘':int(i-prev),
             '後段漲跌%(事後)':round((pp(nxt)/price-1)*100,3) if nxt is not None else None,'後段分鐘(事後)':int(nxt-i) if nxt is not None else None}
        rows.append((rec,i))
skip={'code','t','day','piv15','piv10','short_ok','long_ok','mfe_s','mfe_l','nearH','nearL'}
cols=[c for c in D.columns if c not in skip]
out=[]
for rec,i in rows:
    v=D.loc[i,cols].to_dict(); rec.update({('環境·'+k[2:] if k.startswith('m_') else k):(None if pd.isna(x) else (round(float(x),4) if isinstance(x,(float,np.floating)) else x)) for k,x in v.items()})
    out.append(rec)
R=pd.DataFrame(out)
H=R[R['類型']=='高點']; L=R[R['類型']=='低點']
H.to_csv('高點資料庫_20天.csv',index=False,encoding='utf-8-sig'); L.to_csv('低點資料庫_20天.csv',index=False,encoding='utf-8-sig')
print('高點',len(H),'低點',len(L),'欄位',R.shape[1],'股票',R['代碼'].nunique(),'天數',R['日期'].nunique())
print(R.groupby('日期')['類型'].value_counts().unstack().to_string())
print(H.iloc[0][:14].to_dict())
