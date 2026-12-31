"""每天每分鐘的寬度(有今天 K 棒的股票中,收盤 > 昨收 的比例 %),存成 JSON 給回測查:python3 breadth.py 起日 迄日 out.json"""
import sys, os, csv, glob, json
d1, d2, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
ALL = {}
for p in sorted(glob.glob("kline_yuanta/*")):
    R = []
    for f in sorted(glob.glob(f"{p}/2026-W*.csv")):
        R += [(r["date"], r["time"], float(r["close"])) for r in csv.DictReader(open(f)) if "09:00" <= r["time"] <= "13:30"]
    ALL[os.path.basename(p)] = sorted(set(R))
days = sorted({r[0] for R in ALL.values() for r in R if d1 <= r[0] <= d2})
ts = [f"{h:02d}:{m:02d}" for h in range(9, 14) for m in range(60) if f"{h:02d}:{m:02d}" <= "13:30"]
out = {}
for d in days:
    S = {}
    for c, R in ALL.items():
        b = [r for r in R if r[0] == d]; pr = [r for r in R if r[0] < d]
        if len(b) > 100 and pr: S[c] = (b, pr[-1][2])
    ptr = {c: 0 for c in S}; cur = {c: pc for c, (b, pc) in S.items()}; W = {}
    for t in ts:
        up = 0
        for c, (b, pc) in S.items():
            k = ptr[c]
            while k < len(b) and b[k][1] <= t: cur[c] = b[k][2]; k += 1
            ptr[c] = k; up += cur[c] > pc
        W[t] = round(up / len(S) * 100, 2)
    out[d] = W
json.dump(out, open(OUT, "w")); print(len(out), "天")
