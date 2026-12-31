"""趨勢多空 保利檢討(照 特例漏洞究極檢討_進場與保利.md 第 2 節):保利類輸單(浮盈最高 ≥1.5% 後吐回 ≥70%)逐根列
欄:時 開高低收 浮盈% 量倍 GL GT PR PL PT 離VWAP 比族群15 族群上漲比15 加權% 寬度 台減加
PR = 量倍 ÷ (價動檔數 + 1),依前 10 根方向帶正負;PL = PR 的 MA10 − MA28;PT = PL 的 10 根平均(接前一天 K)
用法:GAP=1 python3 bao.py feat.json out.txt"""
import sys, os, csv, glob, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import tl2
F = json.load(open(sys.argv[1])); OUT = open(sys.argv[2], "w")
IND = json.load(open("tools/research/industry_map.json")); BW = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "breadth.json")))
def rows(pat):
    o = []
    for f in sorted(glob.glob(pat)): o += [(r["date"], r["time"], float(r["high"]), float(r["low"]), float(r["close"]), float(r["volume"]), float(r["open"])) for r in csv.DictReader(open(f))]
    return sorted(set(o))
def tick(p): return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1 if p < 1000 else 5
CK = {}
def K(c):
    if c not in CK: CK[c] = [r for r in rows(f"kline_yuanta/{c}/2026-W*.csv") if "09:00" <= r[1] <= "13:30"]
    return CK[c]
IX = [r for r in rows("kline_index/TAIEX/2026-W*.csv") if "09:00" <= r[1] <= "13:30"]; TX = rows("kline_futures/TXF/2026-W*.csv")
def last(R, d, t):
    v = None
    for r in R:
        if r[0] == d and r[1] <= t: v = r[4]
        elif r[0] > d: break
    return v
def pclose(R, d, cut="13:30"):
    p = [r for r in R if r[0] < d and r[1] <= cut]; return p[-1][4] if p else None
mn = lambda t: int(t[:2]) * 60 + int(t[3:])
for m in F:
    X = sorted([x for x in F[m] if x["cls"] == "保利"], key=lambda x: x["mfe"] - x["gross"], reverse=True)
    print(f"\n######## {m}:保利類 {len(X)} 筆", file=OUT)
    for x in X:
        d, c, sd = x["day"], x["code"], x["sd"]; R = K(c); L = tl2.lines(R, d)
        I = [i for i, r in enumerate(R) if r[0] == d]; i0 = I[0]
        # PR / PL / PT
        PR = {}
        for i in range(max(1, i0 - 60), I[-1] + 1):
            pv = [R[j][5] for j in range(max(0, i - 30), i)]; qb = R[i][5] / (sum(pv) / len(pv) or 1) if pv else 1
            mv = abs(R[i][4] - R[i - 1][4]) / tick(R[i][4]); dr = 1 if R[i][4] >= R[max(0, i - 10)][4] else -1
            PR[i] = (qb / (mv + 1) * dr, qb)
        ma = lambda i, n: sum(PR[j][0] for j in range(i - n + 1, i + 1)) / n if (i - n + 1) in PR else None
        PL = {i: (ma(i, 10) - ma(i, 28)) if ma(i, 28) is not None else None for i in PR}
        ipc, tpc = pclose(IX, d), pclose(TX, d, "13:45")
        grp = [g for g, v in IND.items() if v == IND.get(c) and g != c]
        ei = max(i for i in I if R[i][1] <= x["ent"]); xi = max(i for i in I if R[i][1] <= x["ext"])
        pk = max(range(ei + 1, xi + 1), key=lambda i: ((R[i][2] - x["ep"]) if sd > 0 else (x["ep"] - R[i][3])))
        print(f"\n=== {m} {c} {'空' if sd < 0 else '多'}({x['kind']}) {d} 訊號 {x['sig']} 進 {x['ent']} {x['ep']:g} → 出 {x['ext']} {x['xp']:g}({'黃' if x['yellow'] else '13:24'}) 淨 {x['net']:+.2f}% | 浮盈最高 {x['mfe']:.2f}% @ {R[pk][1]}", file=OUT)
        print("  時    開     高     低     收   浮盈%  量倍   GL     GT     PR    PL    PT   離VWAP 比族群15 族群漲比 加權%  寬度  台減加", file=OUT)
        cum_v = cum_pv = 0
        for i in I:
            cum_v += R[i][5]; cum_pv += (R[i][2] + R[i][3] + R[i][4]) / 3 * R[i][5]
            if i < ei or i > xi: continue
            t = R[i][1]; cl = R[i][4]
            fl = (cl - x["ep"]) / x["ep"] * 100 * sd
            gl = (L["ka"][i] - L["kb"][i]) / L["kb"][i] * 100; gt = sum((L["ka"][j] - L["kb"][j]) / L["kb"][j] * 100 for j in range(i - 9, i + 1)) / 10
            pt = sum(PL[j] for j in range(i - 9, i + 1) if PL.get(j) is not None) / 10 if PL.get(i - 9) is not None else None
            t15 = R[i - 15][1] if i - 15 >= i0 else R[i0][1]
            s15 = (cl / R[max(i0, i - 15)][4] - 1) * 100
            gr = []
            for g in grp:
                a, b = last(K(g), d, t), last(K(g), d, t15)
                if a and b: gr.append((a / b - 1) * 100)
            ix, tx = last(IX, d, t), last(TX, d, t)
            ixp = (ix / ipc - 1) * 100 if ix and ipc else None; tdd = ((tx / tpc - 1) * 100 - ixp) if tx and tpc and ixp is not None else None
            mark = " ◀最高" if i == pk else (" ◀進" if i == ei else "")
            f = lambda v, w=6, p=2: f"{v:{w}.{p}f}" if v is not None else " " * (w - 1) + "-"
            print(f"  {t} {R[i][6]:6g} {R[i][2]:6g} {R[i][3]:6g} {cl:6g} {fl:+6.2f} {PR[i][1]:5.1f} {gl:+6.3f} {gt:+6.3f} {PR[i][0]:+5.2f} {f(PL[i],5)} {f(pt,5)} {(cl/(cum_pv/cum_v)-1)*100:+6.2f} {f(s15-sum(gr)/len(gr) if gr else None,7)} {f(sum(z>0 for z in gr)/len(gr) if gr else None,6)} {f(ixp)} {f(BW.get(d,{}).get(t),5,0)} {f(tdd)}{mark}", file=OUT)
OUT.close()
