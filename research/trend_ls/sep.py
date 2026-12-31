"""趨勢多空 特例漏洞 進場搜尋(照 特例漏洞究極檢討_進場與保利.md 1-3):
同系統(A / B)、同種類(原 / 乙)、同方向分組;輸單只拿「進場錯誤」那類,跟同組所有贏單比
單參數:某一邊贏單 ≤ 1 筆,看擋掉多少進場錯誤輸單;間距 = 最後一筆被擋贏單 到 最近被擋輸單 ÷ (p95−p5)
雙參數:分位數網格,兩個都成立才擋,贏單 ≤ 1,且兩個門檻各往內移一格也 ≤ 1(不是懸崖)
用法:python3 sep.py feat_all.json [最少擋幾筆輸單=3]"""
import sys, json, itertools
import numpy as np
F = json.load(open(sys.argv[1])); MINL = int(sys.argv[2]) if len(sys.argv) > 2 else 3
QS = [3, 5, 10, 15, 20, 30, 70, 80, 85, 90, 95, 97]
for m in F:
    for kind in ("原", "乙"):
        for sd in (-1, 1):
            G = [x for x in F[m] if x["kind"] == kind and x["sd"] == sd and x["cls"] in ("贏", "進場錯誤")]
            if not G: continue
            win = np.array([x["cls"] == "贏" for x in G]); los = ~win
            keys = [k for k in G[0]["f"] if sum(x["f"].get(k) is None for x in G) < len(G) * 0.1]
            V = np.array([[x["f"][k] if x["f"].get(k) is not None else np.nan for k in keys] for x in G], dtype=float)
            loss = np.array([-x["net"] for x in G]); gainw = np.array([x["net"] for x in G])
            print(f"\n===== {m} {kind}{'空' if sd < 0 else '多'}:贏 {win.sum()}、進場錯誤輸 {los.sum()}(保利類另外看)")
            # 單參數
            res = []
            for j, k in enumerate(keys):
                v = V[:, j]; ok = ~np.isnan(v); span = np.nanpercentile(v, 95) - np.nanpercentile(v, 5) or 1
                for side in (1, -1):
                    w = np.sort(v[win & ok] * side)[::-1]; lv = v[los & ok] * side
                    for kk in (0, 1):
                        if len(w) <= kk: continue
                        th = w[kk]; bl = lv > th
                        if bl.sum() < MINL: continue
                        gap = (lv[bl].min() - th) / span
                        saved = (loss[los & ok][bl]).sum() - (gainw[win & ok][(v[win & ok] * side) > th]).sum()
                        res.append((saved, k, "≥" if side > 0 else "≤", th * side, kk, int(bl.sum()), gap))
            res.sort(reverse=True)
            print(" 單參數(前 8):淨省% | 參數 | 門檻 | 誤擋贏 | 擋輸 | 間距")
            for r in res[:8]: print(f"   {r[0]:+6.2f} | {r[1]}{r[2]}{r[3]:.3f} | 誤擋 {r[4]} | 擋 {r[5]} | 間距 {r[6]*100:.1f}%")
            # 雙參數
            masks, desc = [], []
            for j, k in enumerate(keys):
                v = V[:, j]
                for qi, q in enumerate(QS):
                    th = np.nanpercentile(v, q); side = -1 if q < 50 else 1
                    mk = (v <= th) if side < 0 else (v >= th); mk &= ~np.isnan(v)
                    masks.append(mk); desc.append((j, qi, k, "≤" if side < 0 else "≥", th))
            M = np.array(masks, dtype=np.int32); Wm = M * win; Lm = M * los
            WW = Wm @ Wm.T; LL = Lm @ Lm.T; SL = (M * (loss * los)) @ M.T; SW = (M * (gainw * win)) @ M.T
            def nb(a):   # 同參數、同一邊、往內(較寬鬆)一格
                j, qi = desc[a][0], desc[a][1]; q = QS[qi]
                return [b for b in range(len(desc)) if desc[b][0] == j and (QS[desc[b][1]] < 50) == (q < 50) and abs(desc[b][1] - qi) == 1 and abs(50 - QS[desc[b][1]]) < abs(50 - q)]
            inner = [nb(a) for a in range(len(desc))]   # 往內(較寬鬆)一格
            out = []
            for a, b in itertools.combinations(range(len(desc)), 2):
                if desc[a][0] == desc[b][0] or WW[a, b] > 1 or LL[a, b] < MINL: continue
                stable = all(WW[a2, b] <= 1 for a2 in inner[a]) and all(WW[a, b2] <= 1 for b2 in inner[b])
                out.append((SL[a, b] - SW[a, b], stable, a, b))
            out.sort(key=lambda r: (r[1], r[0]), reverse=True)
            print(" 雙參數(穩定的前 8):淨省% | 條件 | 誤擋贏 | 擋輸")
            for s, st, a, b in [r for r in out if r[1]][:8]:
                print(f"   {s:+6.2f} | {desc[a][2]}{desc[a][3]}{desc[a][4]:.3f} 且 {desc[b][2]}{desc[b][3]}{desc[b][4]:.3f} | 誤擋 {WW[a,b]} | 擋 {LL[a,b]}")
