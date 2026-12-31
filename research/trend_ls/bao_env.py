"""保利候選觸發點的盤況搜尋(照文件 2-3):觸發那根的大盤 + 個股參數(都換成「對單子方向有利為正」),
找「只有在這種盤況才出場」能留住變好、排除變差的單參數門檻(變差 ≤ 1 筆)。用法:GAP=1 python3 bao_env.py base.json bao.json"""
import sys, os, csv, glob, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import tl2
base, T = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
BW = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "breadth.json")))
def rows(pat):
    o = []
    for f in sorted(glob.glob(pat)): o += [(r["date"], r["time"], float(r["high"]), float(r["low"]), float(r["close"]), float(r["volume"]), float(r["open"])) for r in csv.DictReader(open(f))]
    return sorted(set(o))
IX = [r for r in rows("kline_index/TAIEX/2026-W*.csv") if "09:00" <= r[1] <= "13:30"]; TX = rows("kline_futures/TXF/2026-W*.csv")
def last(R, d, t):
    v = None
    for r in R:
        if r[0] == d and r[1] <= t: v = r[4]
        elif r[0] > d: break
    return v
def pc(R, d, cut="13:30"):
    p = [r for r in R if r[0] < d and r[1] <= cut]; return p[-1][4] if p else None
key = lambda x: (x["day"], x["code"], x["sd"], x["sig"], x["ent"])
CK = {}
for m in "AB":
    b = {key(x): x for x in base[m]}; P = []
    for x in T[m]:
        if not (x.get("bao") and key(x) in b): continue
        o = b[key(x)]; d, c, sd, t, te = x["day"], x["code"], x["sd"], x["ext"], x["ent"]
        if c not in CK: CK[c] = [r for r in rows(f"kline_yuanta/{c}/2026-W*.csv") if "09:00" <= r[1] <= "13:30"]
        R = CK[c]; L = tl2.lines(R, d); I = [i for i, r in enumerate(R) if r[0] == d]; i = max(j for j in I if R[j][1] <= t)
        ipc, tpc = pc(IX, d), pc(TX, d, "13:45"); ix, ixe, tx = last(IX, d, t), last(IX, d, te), last(TX, d, t)
        w, w15 = BW[d].get(t), BW[d].get(R[max(I[0], i - 15)][1])
        pv = [R[q][5] for q in range(max(0, i - 30), i)]
        ei = max(j for j in I if R[j][1] <= te); mfe = max(((R[j][2] - x["ep"]) if sd > 0 else (x["ep"] - R[j][3])) / x["ep"] * 100 for j in range(ei + 1, i + 1))
        f = {"浮盈": (R[i][4] - x["ep"]) / x["ep"] * 100 * sd, "浮盈最高": mfe, "吐回比": 1 - ((R[i][4] - x["ep"]) / x["ep"] * 100 * sd) / mfe if mfe else 0,
             "量倍": R[i][5] / (sum(pv) / len(pv) or 1), "GL順": (L["ka"][i] - L["kb"][i]) / L["kb"][i] * 100 * sd,
             "加權對昨收順": (ix / ipc - 1) * 100 * sd, "加權進場後順": (ix / ixe - 1) * 100 * sd,
             "台減加順": ((tx / tpc - 1) * 100 - (ix / ipc - 1) * 100) * sd if tx and tpc else None,
             "寬度順": (w if sd > 0 else 100 - w) if w is not None else None, "寬度近15順": ((w - w15) * sd) if w is not None and w15 is not None else None}
        P.append((x["net"] - o["net"], f, x))
    good = [p for p in P if p[0] > 0]; bad = [p for p in P if p[0] < 0]
    print(f"\n===== {m}:觸發 {len(P)}(變好 {len(good)} {sum(p[0] for p in good):+.1f}%、變差 {len(bad)} {sum(p[0] for p in bad):+.1f}%)")
    res = []
    for k in P[0][1]:
        for side in (1, -1):
            vb = sorted([p[1][k] * side for p in bad if p[1][k] is not None], reverse=True)
            for kk in (0, 1):
                if len(vb) <= kk: continue
                th = vb[kk]; keep = [p for p in P if p[1][k] is not None and p[1][k] * side > th]
                if len([p for p in keep if p[0] > 0]) < 3: continue
                res.append((sum(p[0] for p in keep), k, ">" if side > 0 else "<", th * side, kk, len([p for p in keep if p[0] > 0]), sorted({p[2]["day"][5:] for p in keep})))
    res.sort(reverse=True)
    print(" 只在這種盤況才出場:淨差% | 條件 | 變差 | 變好 | 天")
    for r in res[:8]: print(f"   {r[0]:+6.2f} | {r[1]}{r[2]}{r[3]:.3f} | {r[4]} | {r[5]} | {r[6]}")
