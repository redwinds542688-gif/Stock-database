# 「超出贏單規範」= 到第 k 根,最有利至今還低於贏單在第 k 根的 p 分位(贏單多半已經發動,它還沒)且帳面 ≤ 0 → 出
import sys
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
def qtl(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))] if v else None
for p in (0.03, 0.05, 0.1):
    for K0 in (10, 20, 30, 45):
        ms = []
        for j, tr in enumerate(TR):
            m = 0
            for i in range(K0, min(len(tr['X']), 120)):
                W = [t['X'][i]['最有利至今'] for jj, t in enumerate(TR) if jj != j and t['raw'] > 0 and len(t['X']) > i]
                th = qtl(W, p)
                if th is not None and tr['X'][i]['最有利至今'] < th and tr['X'][i]['帳面'] <= 0: m |= 1 << i
            ms.append(m)
        r = ev_exit(ms)
        hits = [(TR[j]['d'][5:] + TR[j]['nm'], first(m), round(TR[j]['X'][first(m)]['帳面'] - TR[j]['raw'], 2)) for j, m in enumerate(ms) if first(m) is not None and first(m) <= TR[j]['cut']]
        print(f'p{p} 從第{K0}根 → {r[1]}筆 總差{r[0]:+.2f}% 誤{r[2]}', ' '.join(f'{a}@{b}({c:+})' for a, b, c in hits[:8]))
