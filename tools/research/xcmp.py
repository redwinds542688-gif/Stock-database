# 交叉比對:贏比贏(贏單共同點 = 分布集中)、輸比輸(輸單共同點)、贏比輸(輸單全部落在贏單哪一側、偏多遠)
import sys, statistics as st
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
W = [t for t in TR if t['raw'] > 0]; L = [t for t in TR if t['raw'] <= 0]
print(f'{TYP} 贏 {len(W)} 筆 / 輸 {len(L)} 筆:', ' '.join(f"{t['d'][5:]}{t['nm']}{t['raw']:+.2f}" for t in L))
def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]
for b in [int(x) for x in sys.argv[3].split(',')]:
    rows = []
    for k in KEYS:
        if k in ('帳面', '最有利至今', '回吐'): continue
        wv = [t['X'][b].get(k) for t in W if len(t['X']) > b]; wv = [v for v in wv if isinstance(v, (int, float))]
        lv = [t['X'][b].get(k) for t in L if len(t['X']) > b]; lv = [v for v in lv if isinstance(v, (int, float))]
        if len(wv) < 10 or len(lv) < len(L): continue
        w10, w50, w90 = q(wv, .1), q(wv, .5), q(wv, .9); iqr = (q(wv, .75) - q(wv, .25)) or 1e-9
        lsp = (max(lv) - min(lv)) / iqr   # 輸比輸:輸單彼此差多少(相對贏單 IQR)
        below = sum(v < w10 for v in lv); above = sum(v > w90 for v in lv)
        side = '低' if all(v < w50 for v in lv) else '高' if all(v > w50 for v in lv) else ''
        nw = sum((v <= max(lv)) if side == '低' else (v >= min(lv)) for v in wv) if side else 99   # 贏單有幾筆跟輸單一樣極端
        rows.append((nw, k, side, w10, w50, w90, lv, lsp, below, above))
    rows.sort(key=lambda r: (r[0], r[7]))
    print(f'\n== 第 {b} 根(0 = 進場後第一根)  贏比輸:輸單全在贏單中位數同一側、且贏單裡一樣極端的筆數最少')
    for nw, k, side, w10, w50, w90, lv, lsp, be, ab in rows[:14]:
        print(f"  {k:14s} 輸單全{side}  輸 {' '.join(f'{v:+.2f}' for v in lv):24s} | 贏 p10 {w10:+.2f} 中 {w50:+.2f} p90 {w90:+.2f} | 贏單一樣極端 {nw}/{len(W)} 筆 | 輸比輸 差距 {lsp:.1f}×IQR")
