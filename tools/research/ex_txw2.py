# 新多:台指期比加權弱 連 NB 根 → 註記;之後 W 根內沒回到成本 → 第 NB+W 根收盤立刻平;有回到 → 照原本抱
import sys, json, glob
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
P = {}
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')):
    for t in json.load(open(f, encoding='utf-8')):
        if t['typ'] == TYP: P[(t['d'], t['nm'], round(t['原始損益'], 3))] = t['軌跡']
for th in (0.0, -0.1, -0.2, -0.3):
    for NB, W in ((20, 8), (20, 5), (20, 10), (15, 8), (25, 8)):
        tot = 0; n = 0; bad = 0; ex = []
        for tr in TR:
            X = tr['X']; e_ = NB + W
            if tr['cut'] < e_ or (tr['cut'] == e_ and tr['stop']): continue
            if not all(isinstance(X[i].get('盤台指減加權'), (int, float)) and X[i]['盤台指減加權'] <= th for i in range(NB)): continue
            path = P[(tr['d'], tr['nm'], round(tr['raw'], 3))]
            if any(path[i]['最有利'] >= 0 for i in range(NB, e_ + 1)): continue
            d = X[e_]['帳面'] - tr['raw']; tot += d; n += 1; ex.append(f"{tr['d'][5:]}{tr['nm']}({X[e_]['帳面']:+.2f}←{tr['raw']:+.2f})")
            if d < -0.3: bad += 1
        print(f'弱≤{th} 連{NB}根 → {W}根內沒回本 第{NB+W}根平: {n}筆 總差{tot:+.2f}% 誤{bad}', ' '.join(ex))
