import os
"""2026-12-31 使用者定義「趨勢空」(多 = 反過來):
① ka、kb、oa、ob、oc 這根都比上一根低  ② ka 剛穿過 kb(CROSS 根內)  ③ oa 剛穿過 ob:這根 oa 在 ob 另一邊,前 CROSS 根內穿過或貼著(差 ≤ TOUCH × 20 根均量)
④ 綠 K 壓著 ka(收 < 開、收 < ka、ka ≤ 高 ≤ ka × (1 + PRESS%));多:紅 K 撐著 ka(收 > 開、收 > ka、ka × (1 − PRESS%) ≤ 低 ≤ ka)  ⑤ ka、kb 很近(|ka − kb| ÷ kb ≤ NEAR%)
⑥ kb、ob、oc 已經往下一小段(比 SLOPE 根前低,而且這 SLOPE 根至少 SLOPE_N 根往下)"""
CROSS, PRESS, NEAR, SLOPE, SLOPE_N, TOUCH = 5, 0.1, 0.15, 5, 3, 0.5
import os
NEWX = int(os.environ.get("NEWX", "0"))   # ⑦ 創新低 / 新高:0 = 不看、1 = 這根要創、N = 前 N 根內有創
PREV = int(os.environ.get("PREV", "28"))   # 2026-12-31 使用者「沿用昨日的最後10根」→ 再改「Kb沿用前一天28根」:每天的線只接昨天最後 PREV 根 + 今天(不夠 28 根的均線用現有根數平均);0 = 舊算法(一路連續)
KBMIN = float(os.environ.get("KBMIN", "0.006")); OBMIN = float(os.environ.get("OBMIN", "0.09")); C3MODE = os.environ.get("C3MODE", "cross"); C3N = int(os.environ.get("C3N", "10")); C3PCT = float(os.environ.get("C3PCT", "15"))
KBLB = int(os.environ.get("KBLB", "3"))   # ⑦ 每根斜率往回看幾根(使用者 12/31 由 5 改 3)
KBN = int(os.environ.get("KBN", "3"))   # 使用者 12/31「kb、ob 最後 3 根 改3根」   # ⑦ kb 斜率門檻(% / 5 根)與要連續幾根
GAP = int(os.environ.get("GAP", "0"))   # 1 = 前一天的價格平移接上今天開盤
def lines(R, day=None):
    if PREV and day:
        I = [i for i, r in enumerate(R) if r[0] == day]; s0 = max(0, I[0] - PREV); e = I[-1] + 1; n = len(R)
        c = [r[4] for r in R]; v = [r[5] for r in R]
        if GAP and I[0] > 0:   # 2026-12-31 使用者「價格無縫銜接」:前一天接過來的根整段平移,讓昨收 = 今開(去掉跳空)
            off = R[I[0]][6] - R[I[0] - 1][4]
            for q in range(s0, I[0]): c[q] = c[q] + off
        oa = [None] * n; oa[s0] = 0.0
        for i in range(s0 + 1, e): oa[i] = oa[i-1] + (v[i] if c[i] > c[i-1] else -v[i] if c[i] < c[i-1] else 0)
        def m(a, k):
            out = [None] * n
            for i in range(s0, e):
                w = a[max(s0, i - k + 1):i + 1]; out[i] = sum(w) / len(w)
            return out
        cc = [x if s0 <= i < e else None for i, x in enumerate(c)]
        return dict(c=cc, ka=m(c, 10), kb=m(c, 28), oa=oa, ob=m(oa, 10), oc=m(oa, 28))
    return lines0(R)
def lines0(R):
    c = [r[4] for r in R]; v = [r[5] for r in R]; n = len(R)
    oa = [0.0] * n
    for i in range(1, n): oa[i] = oa[i-1] + (v[i] if c[i] > c[i-1] else -v[i] if c[i] < c[i-1] else 0)
    m = lambda a, k: [sum(a[i-k+1:i+1]) / k if i >= k-1 else None for i in range(n)]
    return dict(c=c, ka=m(c, 10), kb=m(c, 28), oa=oa, ob=m(oa, 10), oc=m(oa, 28))
def check(R, L, i, sd):
    """回傳 6 個條件各自成立與否(sd = -1 趨勢空、1 趨勢多)"""
    op, hi, lo, cl = R[i][6], R[i][2], R[i][3], R[i][4]
    g = lambda k, j: L[k][j]
    if i < 28 + SLOPE + CROSS + 20 or None in (g("kb", i - SLOPE - 1), g("oc", i - SLOPE - 1)): return None
    mv = lambda k, j: (g(k, j) - g(k, j-1)) * sd > 0            # 往趨勢方向走(空 = 往下)
    c1 = all(mv(k, i) for k in ("ka", "kb", "oa", "ob", "oc"))
    side = lambda a, b, j: (g(a, j) - g(b, j)) * sd > 0          # 空:a 在 b 下面
    c2 = side("ka", "kb", i) and any(not side("ka", "kb", j) for j in range(i - CROSS, i))
    av = sum(r[5] for r in R[i-20:i]) / 20
    c3o = side("oa", "ob", i) and any((not side("oa", "ob", j)) or abs(g("oa", j) - g("ob", j)) <= TOUCH * av for j in range(i - C3N, i))   # C3N = oa 穿 ob 的根數(使用者 12/31「根數改10根內」)
    # 2026-12-31 使用者「③ 只是要確認剛穿過不久,只要乖離很近就好」:oa 在 ob 趨勢那一側(或貼著),且 |oa-ob| ≤ 今天到這根為止 oa 高低差的 C3PCT%
    d0 = next(j for j in range(i, -1, -1) if j == 0 or R[j-1][0] != R[i][0]); W = [g("oa", j) for j in range(d0, i + 1)]; rg = (max(W) - min(W)) or 1
    gap = abs(g("oa", i) - g("ob", i))
    c3 = c3o if C3MODE == "cross" else ((side("oa", "ob", i) or gap <= TOUCH * av) and gap / rg * 100 <= C3PCT)
    ka = g("ka", i)
    c4 = ((cl < op and cl < ka and ka <= hi <= ka * (1 + PRESS / 100)) if sd == -1 else (cl > op and cl > ka and ka * (1 - PRESS / 100) <= lo <= ka))   # 2026-12-31 使用者「股價沒有壓到 ka」:K 棒要碰到 ka(空:最高 ≥ ka;多:最低 ≤ ka)
    c5 = abs(ka - g("kb", i)) / g("kb", i) * 100 <= NEAR
    c6 = all((g(k, i) - g(k, i - SLOPE)) * sd > 0 and sum(mv(k, j) for j in range(i - SLOPE + 1, i + 1)) >= SLOPE_N for k in ("kb", "ob", "oc"))
    out = [c1, c2, c3, c4, c5, c6]
    if KBMIN > 0:   # ⑦ 2026-12-31 使用者「kb 斜率不夠、前幾根的斜率也不夠」:這根和前 KBN-1 根,kb 跟 5 根前比都要順方向動 ≥ KBMIN %
        ks = lambda j: (g("kb", j) - g("kb", j - KBLB)) / g("kb", j - KBLB) * 100 * sd
        okb = all(g("kb", j - KBLB) is not None and ks(j) >= KBMIN for j in range(i - KBN + 1, i + 1))
        # 2026-12-31 使用者「參數沒有完全,有缺」:ob、oc 也要連 KBN 根都夠斜;OBV 單位是張數,用「KBLB 根變動 ÷ 當天到此每分鐘平均量」
        d = R[i][0]; tv = [r[5] for r in R[max(0, i - 400):i + 1] if r[0] == d]; av = sum(tv) / len(tv) if tv else 1
        oo = lambda k, j: (g(k, j) - g(k, j - KBLB)) / (av or 1) * sd
        oob = all(g(k, j - KBLB) is not None and oo(k, j) >= OBMIN for k in ("ob", "oc") for j in range(i - KBN + 1, i + 1))
        out.append(okb and oob)
    if not NEWX: return out
    # ⑦ 2026-12-31 使用者「有創新低或新高的地方才算」(指多空點位):空 = 這根最低 ≤ 今天到前一根的最低(創當天新低);多 = 這根最高 ≥ 今天到前一根的最高
    d = R[i][0]; prev = [R[j] for j in range(i - 1, -1, -1) if R[j][0] == d]
    if not prev: c7 = True
    elif NEWX == 1: c7 = (lo <= min(r[3] for r in prev)) if sd == -1 else (hi >= max(r[2] for r in prev))
    else:   # NEWX = N > 1:前 N 根(含這根)裡有創當天新低 / 新高
        c7 = False
        for j in range(max(0, i - NEWX + 1), i + 1):
            if R[j][0] != d: continue
            pv = [R[q] for q in range(j - 1, -1, -1) if R[q][0] == d]
            if not pv or ((R[j][3] <= min(r[3] for r in pv)) if sd == -1 else (R[j][2] >= max(r[2] for r in pv))): c7 = True; break
    return out + [c7]

# 2026-12-31 使用者「兩個都加」:訊號分三種
#   原 = 7 條件全成立
#   甲(趨勢中回壓)= ka 已在 kb 的趨勢那一側即可,不看 ② 剛穿、⑤ 很近;其他(①③④⑥⑦)照舊
#   乙(剛轉空 / 剛轉多)= ①②⑤⑥ + ④放寬(綠 K 收在 ka 下 0.5% 內 / 紅 K 收在 ka 上 0.5% 內,不用碰到),不看 ③⑦
KIND_A = int(os.environ.get("KIND_A", "0"))
KIND_B_PCT = float(os.environ.get("KIND_B_PCT", "0.5"))
def kind(R, L, i, sd):
    k = check(R, L, i, sd)
    if not k: return None
    if all(k): return "原"
    k7 = k[6] if len(k) > 6 else True
    if KIND_A and k[0] and k[2] and k[3] and k[5] and k7 and (L["ka"][i] - L["kb"][i]) * sd > 0: return "甲"   # 12/31 使用者同意拿掉甲(KIND_A=0)
    o, c, ka = R[i][6], R[i][4], L["ka"][i]
    w4 = (c < o and c < ka and c >= ka * (1 - KIND_B_PCT / 100)) if sd < 0 else (c > o and c > ka and c <= ka * (1 + KIND_B_PCT / 100))
    if k[0] and k[1] and k[4] and k[5] and w4: return "乙"
    return None

# 2026-12-31 使用者「加上大盤台指期也在跌才做空」(做多鏡像:台指期也在漲)
#   台指期也在跌 = 台指期 現價 < 5 分鐘前 且 現價 < 當天開盤(08:45 開盤價);MKT=0 可關掉
MKT = int(os.environ.get("MKT", "1")); MKTN = int(os.environ.get("MKTN", "5"))
_TX = None
def mkt_ok(d, t, sd):
    global _TX
    if not MKT: return True
    if _TX is None:
        import csv, glob
        here = os.path.dirname(os.path.abspath(__file__)); rows = []
        for f in sorted(glob.glob(os.path.join(here, "..", "..", "kline_futures", "TXF", "*.csv"))):
            rows += [(r["date"], r["time"], float(r["open"]), float(r["close"])) for r in csv.DictReader(open(f))]
        rows = sorted(set(rows)); op = {}
        for r in rows: op.setdefault(r[0], r[2])
        _TX = ({(r[0], r[1]): k for k, r in enumerate(rows)}, rows, op)
    ix, rows, op = _TX; k = ix.get((d, t))
    if k is None or k < MKTN or rows[k - MKTN][0] != d: return False
    c = rows[k][3]
    return (c - rows[k - MKTN][3]) * sd > 0 and (c - op[d]) * sd > 0
_kind0 = kind
def kind(R, L, i, sd):
    kd = _kind0(R, L, i, sd)
    return kd if kd and mkt_ok(R[i][0], R[i][1], sd) else None

# 2026-12-31 特例漏洞 進場候選(照 特例漏洞究極檢討_進場與保利.md;研究用,預設關)
#   BLK1="a,b":做多時 加權對開盤 ≥ a% 且 台指減加權 ≤ b → 不做(大漲後期貨轉弱);BLK1M=1 鏡像到做空(加權對開盤 ≤ −a 且 台指減加權 ≥ −b)
#   BLK2="a,w":做空時 加權對開盤 ≤ −a% 且 寬度 ≤ w% → 不做(大跌後幾乎沒人漲 = 殺到底);BLK2M=1 鏡像到做多(≥ a 且 寬度 ≥ 100−w)
_IX = None; _BW = None
def _env(d, t):
    global _IX, _BW
    import csv, glob, json
    here = os.path.dirname(os.path.abspath(__file__))
    if _IX is None:
        rows = []
        for f in sorted(glob.glob(os.path.join(here, "..", "..", "kline_index", "TAIEX", "*.csv"))):
            rows += [(r["date"], r["time"], float(r["open"]), float(r["close"])) for r in csv.DictReader(open(f)) if "09:00" <= r["time"] <= "13:30"]
        rows = sorted(set(rows)); D = {}
        for r in rows: D.setdefault(r[0], []).append(r)
        _IX = D; _BW = json.load(open(os.path.join(here, "breadth.json")))
    mkt_ok(d, t, 1)   # 讓 _TX 載入
    days = sorted(_IX); b = _IX.get(d)
    if not b or d == days[0]: return None
    pc = _IX[days[days.index(d) - 1]][-1][3]; op = b[0][2]
    i_now = [r[3] for r in b if r[1] <= t]
    if not i_now: return None
    ix_, rows, _op = _TX; k = ix_.get((d, t))
    prev = [r for r in rows if r[0] < d and r[1] <= "13:45"]
    if k is None or not prev: return None
    tpc = prev[-1][3]; tx = rows[k][3]
    return dict(對開盤=(i_now[-1] / op - 1) * 100, 台減加=((tx / tpc - 1) - (i_now[-1] / pc - 1)) * 100, 寬度=_BW.get(d, {}).get(t))
def blocked(d, t, sd):
    B1, B2 = os.environ.get("BLK1", "2.1,-0.19"), os.environ.get("BLK2")   # 12/31 使用者「加上鏡像過濾」:BLK1 + 鏡像預設開(BLK1=off 關)
    if B1 == "off": B1 = None
    if not (B1 or B2): return False
    e = _env(d, t)
    if not e: return False
    if B1:
        a, b = map(float, B1.split(","))
        if sd > 0 and e["對開盤"] >= a and e["台減加"] <= b: return True
        if sd < 0 and int(os.environ.get("BLK1M", "1")) and e["對開盤"] <= -a and e["台減加"] >= -b: return True
    if B2 and e["寬度"] is not None:
        a, w = map(float, B2.split(","))
        if sd < 0 and e["對開盤"] <= -a and e["寬度"] <= w: return True
        if sd > 0 and int(os.environ.get("BLK2M", "0")) and e["對開盤"] >= a and e["寬度"] >= 100 - w: return True
    return False
_kind1 = kind
def kind(R, L, i, sd):
    kd = _kind1(R, L, i, sd)
    return kd if kd and not blocked(R[i][0], R[i][1], sd) else None

# 2026-12-31 特例漏洞第二輪候選(研究用,預設關)
#   BLK3=x:做多時 收盤離 kb ≥ x% → 不做(離均線太遠不追);做空鏡像(離 kb ≤ −x%)
#   BLK4="a,b":做空時 加權對昨收 ≤ −a% 且 個股對昨收 ≥ b% → 不做(大盤弱、個股強,不空強勢股);做多鏡像(加權 ≥ a 且 個股 ≤ −b)
def _ix_chg(d, t):
    _env(d, t); b = _IX.get(d); days = sorted(_IX)
    if not b or d == days[0]: return None
    pc = _IX[days[days.index(d) - 1]][-1][3]; n = [r[3] for r in b if r[1] <= t]
    return (n[-1] / pc - 1) * 100 if n else None
_kind2 = kind
def kind(R, L, i, sd):
    kd = _kind2(R, L, i, sd)
    if not kd: return None
    B3, B4 = os.environ.get("BLK3"), os.environ.get("BLK4")
    if B3 and (R[i][4] - L["kb"][i]) / L["kb"][i] * 100 * sd >= float(B3): return None
    if B4:
        a, b = map(float, B4.split(",")); ic = _ix_chg(R[i][0], R[i][1])
        pr = [r for r in R[:i] if r[0] < R[i][0]]
        if ic is not None and pr:
            sc = (R[i][4] / pr[-1][4] - 1) * 100
            if ic * sd >= a and sc * sd <= -b: return None
    return kd
