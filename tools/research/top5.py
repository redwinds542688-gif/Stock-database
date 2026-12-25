# 2026-12-25 使用者「現在 20天 所以有監控的股票 找出每一檔股票的最高點 包含最高點後面五根k 但不含最高漲停的股票 每檔應該只有一個最高點
#   然後記錄下高點跟其後五根 然後找出高度回落的點位」「用究極檢討裡 所有可以動用的參數」
# 最高點 = 每檔每天 1 分 K 最高價那根(同價取第一次);當天最高價碰到漲停價的整檔當天排除;高點後面不到 5 根的(13:2x 才創高)另外算、不進分析
# 參數 = featdb4 個股 + 大盤(環境·)全部可用欄位(時間 / 位置 / 原始價量不用,照 params4 規則)
# 輸出:高點後五根_20天.csv(每個高點 6 列:第 0 根 = 高點、1~5 = 之後)+ 畫面摘要
#   ① 回落點位:之後 1~5 根收盤離高點多少 %、第幾根開始跌破高點 0.5% / 1%
#   ② 回落記號:哪些參數在「高點後 1~5 根」跟「高點前 5 根(還在漲)」分得最開(AUC),中位數怎麼走
# 用法:python3 top5.py <featdb4 資料夾> [輸出資料夾]
import sys, os, math, pandas as pd, numpy as np
U = sys.argv[1].rstrip('/') + '/'; OUT = sys.argv[2] if len(sys.argv) > 2 else '.'
DAYS = [d for d in sorted(os.listdir(U)) if d.startswith('2026-') and os.path.exists(U + d + '/stocks.csv.gz')][-20:]
print('天數', len(DAYS), DAYS[0], '~', DAYS[-1], flush=True)
DROP = {'code', 't', 'day', 'o', 'h', 'l', 'c', 'v', 'Ka', 'Kb', 'Oa', 'Ob', 'Oc', 'VWAP', '昨收', '開盤', '今高', '今低', '均量30', '族群檔數',
        'm_加權', 'm_台指', 'm_加權Ka', 'm_加權Kb', 'm_台指Ka', 'm_台指Kb', 'm_寬度', 'm_寬度Ka', 'm_寬度Kb', 'm_寬度今高', 'm_寬度今低'}
BADW = ('第幾', '分鐘', '持有', '延後', '時間', '根數')
def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0
def limup(pc):
    x = pc * 1.1; t = tick(x); return math.floor(x / t + 1e-9) * t
rows = []; nlim = nlate = nall = 0; F = None; base = []
for d in DAYS:
    S = pd.read_csv(U + f'{d}/stocks.csv.gz', dtype={'code': str}); M = pd.read_csv(U + f'{d}/market.csv.gz')
    S = S.merge(M.add_prefix('m_').rename(columns={'m_t': 't'}), on='t', how='left')
    if F is None:
        F = [c for c in S.columns if c not in DROP and not any(w in c for w in BADW) and pd.api.types.is_numeric_dtype(S[c])]
    for code, g in S.groupby('code', sort=False):
        g = g.sort_values('t').reset_index(drop=True)
        if len(g) < 30: continue
        nall += 1; pc = g['昨收'].dropna(); hi = g['h'].max(); i = int(g['h'].values.argmax())
        if len(pc) and hi >= limup(float(pc.iloc[0])) - 1e-6: nlim += 1; continue
        if i + 5 >= len(g): nlate += 1; continue
        for k in range(-5, 6):
            j = i + k
            if j < 0: continue
            r = g.loc[j]; rec = {'日期': d, '代碼': code, '高點時間': g.loc[i, 't'], '第幾根(0=高點)': k, '時間': r['t'],
                                 '收離高點%': round((r['c'] / hi - 1) * 100, 3), '低離高點%': round((r['l'] / hi - 1) * 100, 3)}
            rec.update({('環境·' + c[2:] if c.startswith('m_') else c): r[c] for c in F}); rows.append(rec)
    print(d, '完成', flush=True)
R = pd.DataFrame(rows); FF = [('環境·' + c[2:] if c.startswith('m_') else c) for c in F]
os.makedirs(OUT, exist_ok=True)
R[R['第幾根(0=高點)'] >= 0].round(4).to_csv(os.path.join(OUT, '高點後五根_20天.csv'), index=False, encoding='utf-8-sig')
R.round(4).to_csv(os.path.join(OUT, '高點前後五根_20天.csv'), index=False, encoding='utf-8-sig')
H = R[R['第幾根(0=高點)'] == 0]
print(f'\n== 樣本:{nall} 檔次(檔×天),碰漲停排除 {nlim},13:2x 才創高(後面不到 5 根)排除 {nlate},分析 {len(H)} 個高點')
tm = H['高點時間'].str[:2] + ':' + (H['高點時間'].str[3:5].astype(int) // 30 * 30).astype(str).str.zfill(2)
print('高點出現時段:', ' '.join(f'{k} {v}' for k, v in tm.value_counts().sort_index().items()))
print('\n== ① 回落點位(收盤離高點 %,中位數 / 25% / 10%)')
for k in range(0, 6):
    x = R[R['第幾根(0=高點)'] == k]['收離高點%']
    print(f'  高點後第 {k} 根:中位 {x.median():.2f}  25% {x.quantile(.25):.2f}  10% {x.quantile(.1):.2f}')
P = R[R['第幾根(0=高點)'] >= 0].pivot_table(index=['日期', '代碼'], columns='第幾根(0=高點)', values='收離高點%')
for th in (0.3, 0.5, 1.0):
    first = P.apply(lambda s: next((k for k in range(0, 6) if s.get(k, 0) <= -th), None), axis=1)
    vc = first.value_counts(dropna=False)
    print(f'  收盤第一次跌破高點 {th}%:' + ' '.join(f'第{int(k)}根 {vc.get(k, 0)}' for k in range(0, 6)) + f'  5 根內沒破 {int(first.isna().sum())}(共 {len(first)})')
def auc(a, b):
    a = a.dropna().values; b = b.dropna().values
    if len(a) < 50 or len(b) < 50: return None
    x = np.concatenate([a, b]); rk = pd.Series(x).rank().values
    return (rk[:len(a)].sum() - len(a) * (len(a) + 1) / 2) / (len(a) * len(b))
pre = R[R['第幾根(0=高點)'].between(-5, -1)]; at = R[R['第幾根(0=高點)'] == 0]; post = R[R['第幾根(0=高點)'].between(1, 5)]
p1 = R[R['第幾根(0=高點)'] == 1]; p2 = R[R['第幾根(0=高點)'] == 2]
res = []
for c in FF:
    a1 = auc(post[c], pre[c]); a0 = auc(at[c], pre[c]); a2 = auc(p1[c], at[c])
    if a1 is None: continue
    res.append((c, a1, a0, a2))
def med(df, c): v = df[c].dropna(); return v.median() if len(v) else float('nan')
print(f'\n== ② 回落記號:高點後 1~5 根 vs 高點前 5 根(AUC,0.5 = 分不出;>0.5 = 高點後比較大)可用參數 {len(FF)} 個,列分得最開的 30 個')
print('  參數 | 後vs前 AUC | 高點vs前 | 後1vs高點 | 中位數:前5~前1 → 高點 → 後1 後2 後3 後5')
for c, a1, a0, a2 in sorted(res, key=lambda x: -abs(x[1] - 0.5))[:30]:
    tr = [med(R[R['第幾根(0=高點)'] == k], c) for k in (-5, -3, -1, 0, 1, 2, 3, 5)]
    print(f'  {c} | {a1:.3f} | {a0:.3f} | {a2:.3f} | ' + ' '.join(f'{v:.3g}' for v in tr))
print(f'\n== ③ 高點那根自己就和前面不同的參數(高點 vs 前 5 根 AUC,列 15 個)')
for c, a1, a0, a2 in sorted(res, key=lambda x: -abs(x[2] - 0.5))[:15]:
    print(f'  {c} | 高點vs前 {a0:.3f} | 前1 {med(R[R["第幾根(0=高點)"] == -1], c):.3g} → 高點 {med(at, c):.3g} → 後1 {med(p1, c):.3g}')
print(f'\n== ④ 高點後第 1 根就翻轉的參數(後1 vs 高點 AUC,列 15 個;最早的回落記號)')
for c, a1, a0, a2 in sorted(res, key=lambda x: -abs(x[3] - 0.5))[:15]:
    print(f'  {c} | 後1vs高點 {a2:.3f} | 高點 {med(at, c):.3g} → 後1 {med(p1, c):.3g} → 後2 {med(p2, c):.3g}')
pd.DataFrame(res, columns=['參數', '後1~5vs前5_AUC', '高點vs前5_AUC', '後1vs高點_AUC']).sort_values('後1~5vs前5_AUC').to_csv(
    os.path.join(OUT, '高點回落記號_AUC.csv'), index=False, encoding='utf-8-sig')
print('\n檔案:', OUT, '高點後五根_20天.csv / 高點前後五根_20天.csv / 高點回落記號_AUC.csv')
