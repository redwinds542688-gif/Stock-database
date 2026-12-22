# 新多:台指期比加權弱 連續 N 根(從進場那根起)→ 註記;之後 A~B 根內回到成本 → 成本出
import sys, json, glob
src = open('chk_vw.py', encoding='utf-8').read().split('CH = json.loads')[0]; exec(src)
P = {}
for f in sorted(glob.glob('時時監控版/軌跡_2026-*.json')):
    for t in json.load(open(f, encoding='utf-8')):
        if t['typ'] == TYP: P[(t['d'], t['nm'], round(t['原始損益'], 3))] = t['軌跡']
for th in (0.0, -0.1, -0.2, -0.3):
    for NB, A, B in ((20, 21, 25), (20, 21, 60), (20, 21, 999)):
        tot = 0; n = 0; bad = 0; ex = []
        for tr in TR:
            X = tr['X']
            if tr['cut'] < A: continue
            if not all(isinstance(X[i].get('盤台指減加權'), (int, float)) and X[i]['盤台指減加權'] <= th for i in range(NB)): continue
            path = P.get((tr['d'], tr['nm'], round(tr['raw'], 3)))
            hit = next((i for i in range(A, min(B, tr['cut']) + 1) if path[i]['最有利'] >= 0), None)
            if hit is None: continue
            xv = max(0.0, X[hit - 1]['帳面']) if X[hit - 1]['帳面'] >= 0 else 0.0
            d = xv - tr['raw']; tot += d; n += 1; ex.append(f"{tr['d'][5:]}{tr['nm']}@{hit}({d:+.2f})")
            if d < -0.3: bad += 1
        print(f'台指減加權≤{th} 連{NB}根 → 第{A}~{B}根回成本出: {n}筆 總差{tot:+.2f}% 誤{bad}', ' '.join(ex))
