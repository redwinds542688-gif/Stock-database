"""2026-12-31 使用者「創造一個新的進場 叫做 趨勢多空」+「看圖」(1802 台玻 12/30 09:56 截圖):
整理(Kb 走平)後,Ka/Kb、收盤、OBV 和 OBV 均 10 / 均 28 同時轉向 → 進場。雲端簡測(kline_yuanta 1 分 K,只讀)。
用法:python3 trend_ls.py [FLAT%] [開始日] [結束日]"""
import csv, glob, os, sys, collections
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
FLAT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.3     # 前 20 根 Kb 最高最低差 ≤ FLAT%(整理)
D0 = sys.argv[2] if len(sys.argv) > 2 else "2026-11-27"; D1 = sys.argv[3] if len(sys.argv) > 3 else "2026-12-30"
COST = 0.25   # 來回成本 %(手續費 + 當沖稅)
def bars(cd):
    R = []
    for f in sorted(glob.glob(f"{ROOT}/kline_yuanta/{cd}/2026-W*.csv")):
        for r in csv.DictReader(open(f)):
            if "09:00" <= r["time"] <= "13:30": R.append((r["date"], r["time"], float(r["high"]), float(r["low"]), float(r["close"]), float(r["volume"])))
    R = sorted(set(R)); return R
def sig_day(R, day):
    """回傳這天每個方向第一次訊號 [(sd, i)]"""
    c = [r[4] for r in R]; v = [r[5] for r in R]; n = len(R)
    ob = [0.0] * n
    for i in range(1, n): ob[i] = ob[i-1] + (v[i] if c[i] > c[i-1] else -v[i] if c[i] < c[i-1] else 0)
    ma = lambda a, i, k: sum(a[i-k+1:i+1]) / k
    out, got = [], set()
    for i in range(48, n):
        if R[i][0] != day: continue
        t = R[i][1]
        if t < "09:15" or t > "12:30": continue
        ka, ka0, kb = ma(c, i, 10), ma(c, i-1, 10), ma(c, i, 28)
        o10, o28 = ma(ob, i, 10), ma(ob, i, 28)
        kbs = [ma(c, j, 28) for j in range(i-20, i)]
        if (max(kbs) - min(kbs)) / kb * 100 > FLAT: continue
        if -1 not in got and ka < kb and ka < ka0 and c[i] < ka and c[i] < c[i-1] and ob[i] < o10 < o28 and ob[i] < ob[i-1]: got.add(-1); out.append((-1, i))
        if 1 not in got and ka > kb and ka > ka0 and c[i] > ka and c[i] > c[i-1] and ob[i] > o10 > o28 and ob[i] > ob[i-1]: got.add(1); out.append((1, i))
    return out
def exits(R, i, sd):
    """出場(研究用,不是定案規則):A 收盤回到 Ka 另一邊;B 13:24 收盤;C 停損 1.5% / 停利 2%,不然 13:24"""
    c = [r[4] for r in R]; day = R[i][0]; e = c[i]; res = {}
    ma = lambda k, j: sum(c[j-k+1:j+1]) / k
    a = b = cc = None
    for j in range(i + 1, len(R)):
        if R[j][0] != day: break
        if R[j][1] >= "13:24":
            a = a if a is not None else c[j]; cc = cc if cc is not None else c[j]; b = c[j]; break
        if a is None and (c[j] - ma(10, j)) * sd > 0: a = c[j]
        if cc is None:
            hi, lo = R[j][2], R[j][3]
            adv = (lo / e - 1) * 100 * sd if sd == 1 else (hi / e - 1) * 100 * sd
            fav = (hi / e - 1) * 100 * sd if sd == 1 else (lo / e - 1) * 100 * sd
            if adv <= -1.5: cc = e * (1 - 0.015 * sd)
            elif fav >= 2: cc = e * (1 + 0.02 * sd)
    for k, x in (("A", a), ("B", b), ("C", cc)):
        if x is not None: res[k] = (x / e - 1) * 100 * sd - COST
    return res
if __name__ == "__main__":
    codes = sorted(os.path.basename(p) for p in glob.glob(f"{ROOT}/kline_yuanta/*") if os.path.isdir(p))
    T = []
    for cd in codes:
        R = bars(cd)
        for day in sorted({r[0] for r in R if D0 <= r[0] <= D1}):
            for sd, i in sig_day(R, day):
                T.append((day, cd, sd, R[i][1], R[i][4], exits(R, i, sd)))
    print(f"雲端簡測 趨勢多空 {D0}~{D1} FLAT {FLAT}% · {len(codes)} 檔 · 訊號 {len(T)} 筆(扣來回成本 {COST}%)")
    for sd, nm in ((1, "趨勢多"), (-1, "趨勢空")):
        S = [x for x in T if x[2] == sd]
        for k, lab in (("A", "回 Ka 出"), ("B", "13:24 出"), ("C", "停損1.5/停利2")):
            r = [x[5][k] for x in S if k in x[5]]
            if r: print(f"  {nm} {lab}: {len(r)} 筆 勝率 {sum(1 for z in r if z > 0)/len(r)*100:.0f}% 平均 {sum(r)/len(r):+.2f}% 合計 {sum(r):+.1f}%")
        days = collections.Counter(x[0] for x in S); print(f"    每天平均 {len(S)/max(1,len(days)):.1f} 筆")
    for x in T:
        if x[1] == "1802" and x[0] == "2026-12-30": print("  1802 12/30:", x[:5], {k: round(v, 2) for k, v in x[5].items()})
