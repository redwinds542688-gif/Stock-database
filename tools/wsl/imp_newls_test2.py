"""2026-12-19 夥伴版(使用者「請讀 新多新空輸單檢測.md … 用新的角度看看有沒有我們忽略的方法,第 4 節測過的不要重測」)第二批新角度,沿用 imp_newls_test.py 的架構:新多 / 新空 新想法回測(只讀,不改規則)。
主導$ 12 檔(v1zk_live._imp_pick,和虛擬 / 每日回測同一套),11/27 起 16 天 + 前 6 天 11/19~11/26;擋掉的名額讓給別的單。
每個變體只改 imp_day 給 _imp_pick 的候選(新多 = sd>0 且 nw、新空 = sd<0 且 nw;速單 / 原多 / 原空不動)。
用法:python3 imp_newls_test.py <中繼資料夾>"""
import sys, os, json
B = sys.argv[1]; sys.path.insert(0, B); os.chdir(B)
import v1zk_live as Z
mi = Z.mn
def hm(m): return f"{m // 60:02d}:{m % 60:02d}"
DAYS = sorted(f[:10] for f in os.listdir(os.path.join(B, "bars_yuanta")) if f.endswith(".csv") and "2026-11-19" <= f[:10] <= "2026-12-18")
PRE = [d for d in DAYS if d < "2026-11-27"]; MAIN = [d for d in DAYS if d >= "2026-11-27"]

def load(day):
    cfg = {}
    codes = json.load(open(os.path.join(B, "engine_data", f"codes_{day}.json"), encoding="utf-8"))["codes"]
    TB = Z.read_bars(day, cfg); CV = {}
    for cd in codes:
        s = 0.0
        for r in TB.get(cd) or []: s += r[5]; CV[(cd, r[0])] = s
    rk = lambda c, t: 0 if CV.get((c, t)) is None else 1 + sum(1 for c2 in codes if c2 != c and CV.get((c2, t), 0) > CV[(c, t)])
    gen = [dict(code=x["code"], sd=x["sd"], t=x["t"], e=x["e"], nw=bool(x.get("nw"))) for x in Z.imp_day(day, cfg) if 1 <= rk(x["code"], x["t"]) <= 30]
    fast = Z.imp_fast_day(day, cfg, codes=codes) if True else []
    pday = Z.prev_day(day, cfg); PB = Z.prev_bars(pday, list(TB))
    Y = {c: (PB.get(c) or [[0] * 5])[-1][4] for c in TB}
    try: BR = Z.imp_brd(TB, Y)
    except Exception: BR = {}
    ix = Z.imp_ix(day)
    return dict(day=day, TB=TB, gen=gen, fast=fast, Y=Y, BR=BR, ix=ix, names=Z._names(day))

def feat(D, x):
    tb = D["TB"].get(x["code"]) or []; T = [r[0] for r in tb]
    if x["t"] not in T: return None
    q = T.index(x["t"]); c = [r[4] for r in tb]; y = D["Y"].get(x["code"]) or 0
    hi = max(r[2] for r in tb[:q + 1]); lo = min(r[3] for r in tb[:q + 1])
    ch = lambda n: (c[q] / c[max(0, q - n)] - 1) * 100
    v5 = [r[5] for r in tb[max(0, q - 5):q]]
    br = lambda t: (lambda k: D["BR"][max(k)] if k else None)([k for k in D["BR"] if k <= t])
    brs = [D["BR"][k] for k in D["BR"] if hm(mi(x["t"]) - 30) <= k <= x["t"]]
    ixc = None; ix15 = None
    if D["ix"]:
        ts, m = D["ix"]; k = [t for t in ts if t <= x["t"]]
        if k:
            now = m[k[-1]]; k60 = [t for t in ts if t <= hm(mi(x["t"]) - 60)]; k15 = [t for t in ts if t <= hm(mi(x["t"]) - 15)]
            ixc = now - m[k60[-1]] if k60 else now - m[ts[0]]; ix15 = now - m[k15[-1]] if k15 else now - m[ts[0]]
    return dict(q=q, gap=(tb[0][1] / y - 1) * 100 if y else 0, dhi=(hi / c[q] - 1) * 100, dlo=(c[q] / lo - 1) * 100,
                c10=ch(10), c30=ch(30), vr=(tb[q][5] / (sum(v5) / len(v5))) if v5 and sum(v5) > 0 else 1.0,
                br=br(x["t"]), brmax30=max(brs) if brs else None, ix60=ixc, ix15=ix15,
                rng30=(max(r[2] for r in tb[max(0, q - 29):q + 1]) / min(r[3] for r in tb[max(0, q - 29):q + 1]) - 1) * 100)

def exit_of(D, x):
    r = Z._imp_exit(D["day"], D["TB"], x)
    return r if r else (None, None, None)

def is_nl(x): return x["sd"] > 0 and x.get("nw") and not x.get("fast")
def is_ns(x): return x["sd"] < 0 and x.get("nw") and not x.get("fast")

# ---- 當天狀態(只用 t 以前已知的事):同類候選訊號(不管有沒有被選中)自己的模擬出場
def day_state_loss(D, cands, kind, why_pat=None, need=1):
    ok = []; done = []   # done = [(xt, net<0?, why)]
    S = sorted(cands, key=lambda x: x["t"])
    for x in S:
        if kind(x):
            bad = sum(1 for (xt, neg, why) in done if xt and xt < x["t"] and neg and (why_pat is None or str(why).startswith(why_pat)))
            if bad >= need: continue
            xt, xp, why = exit_of(D, x); done.append((xt, xp is not None and (xp - x["e"]) * x["sd"] < 0, why))
        ok.append(x)
    return ok

def day_state_unreal(D, cands, kind, n=2, age=30):
    ok = []; seen = []
    for x in sorted(cands, key=lambda x: x["t"]):
        if kind(x):
            px = lambda c, t: ([r for r in (D["TB"].get(c) or []) if r[0] <= t] or [[0] * 5])[-1][4]
            under = 0
            for o in seen:
                if mi(x["t"]) - mi(o["t"]) < age: continue
                xt, xp, why = o["_x"]
                if xt and xt <= x["t"]: continue   # 已出場的不算帳面
                if (px(o["code"], x["t"]) - o["e"]) * o["sd"] < 0: under += 1
            if under >= n: continue
            o = dict(x); o["_x"] = exit_of(D, x); seen.append(o)
        ok.append(x)
    return ok

def crowd(D, cands, kind, n=3, win=5):
    K = [x for x in cands if kind(x)]
    return [x for x in cands if not kind(x) or sum(1 for o in K if o is not x and 0 <= mi(x["t"]) - mi(o["t"]) <= win) < n]

def confirm(D, cands, kind):
    out = []
    for x in cands:
        if not kind(x): out.append(x); continue
        tb = D["TB"].get(x["code"]) or []; T = [r[0] for r in tb]
        if x["t"] not in T: continue
        q = T.index(x["t"])
        if q + 1 >= len(tb): continue
        nx = tb[q + 1]
        lim = Z.IMP_END_NS if x["sd"] < 0 else Z.IMP_END
        if nx[0] >= lim: continue
        if (nx[4] - tb[q][4]) * x["sd"] > 0: out.append(dict(x, t=nx[0], e=nx[4]))
    return out

def filt(fn):
    def run(D, cands): return [x for x in cands if not (fn(x) and (lambda f: f is not None and fn.cond(f))(feat(D, x)))]
    return run
def F(kind, cond):
    def run(D, cands):
        out = []
        for x in cands:
            if kind(x):
                f = feat(D, x)
                if f is not None and cond(f): continue
            out.append(x)
        return out
    return run


# ---- 個股冷卻:前 N 個交易日「同類候選訊號」(不管有沒有被選中)照規則出場是虧的 → 今天這檔同類不做(只用昨天以前的事)
HIST = {"nl": {}, "ns": {}}   # code -> [(day, 虧?)]
def cooldown(kind_key, kind, n_days=5, need=1):
    def run(D, cands):
        past = [d for d in DAYS if d < D["day"]][-n_days:]
        out = []
        for x in cands:
            if kind(x):
                h = HIST[kind_key].get(x["code"], [])
                if sum(1 for (d, neg) in h if d in past and neg) >= need: continue
            out.append(x)
        return out
    return run
def record(D):
    for x in D["gen"]:
        for key, kind in (("nl", is_nl), ("ns", is_ns)):
            if kind(x):
                xt, xp, why = exit_of(D, x)
                if xp is None: continue
                HIST[key].setdefault(x["code"], []).append((D["day"], (xp - x["e"]) * x["sd"] < 0))

# ---- 同一檔當天第二次同類訊號不做
def once(kind):
    def run(D, cands):
        seen = set(); out = []
        for x in sorted(cands, key=lambda x: x["t"]):
            if kind(x):
                if x["code"] in seen: continue
                seen.add(x["code"])
            out.append(x)
        return out
    return run

V = {
  "基準": lambda D, c: c,
  # 新多:輸單「今天根本沒怎麼動」(近 30 分振幅 1.90 vs 2.93、離今低 2.22 vs 3.85)—— 第 4 / 6 節測的是漲幅 / 近 60 分,沒測振幅
  "PL1 新多 近30分振幅 <1.5% 不做": F(is_nl, lambda f: f["rng30"] < 1.5),
  "PL1b 新多 近30分振幅 <2.0% 不做": F(is_nl, lambda f: f["rng30"] < 2.0),
  "PL2 新多 近30分振幅 <2.0% 且 離今低 <2.5% 不做": F(is_nl, lambda f: f["rng30"] < 2.0 and f["dlo"] < 2.5),
  # 個股冷卻:3231 在 11/23、12/01、12/08、12/17 新多都輸;2468、2610、3481 新空連輸
  "PL3 新多 這檔前 5 天新多訊號虧過 → 不做": cooldown("nl", is_nl, 5, 1),
  "PL3b 新多 這檔前 5 天新多訊號虧過 2 次 → 不做": cooldown("nl", is_nl, 5, 2),
  "PS3 新空 這檔前 5 天新空訊號虧過 → 不做": cooldown("ns", is_ns, 5, 1),
  "PS3b 新空 這檔前 5 天新空訊號虧過 2 次 → 不做": cooldown("ns", is_ns, 5, 2),
  "PL4 新多 同一檔當天第二次不做": once(is_nl),
  "PS4 新空 同一檔當天第二次不做": once(is_ns),
  # 新空:跳空單獨(第 6 節 NS1 是「跳空 <0.5% 且 離今高 ≥3.5%」的組合)
  "PS1 新空 跳空 <0% 不做": F(is_ns, lambda f: f["gap"] < 0),
  "PS1b 新空 跳空 <0.5% 不做": F(is_ns, lambda f: f["gap"] < 0.5),
  # 新空:寬度已經極低(大盤殺到底、容易反彈;輸單很多是寬度 0.00~0.09 的 13:24 小輸)
  "PS2 新空 寬度 <0.10 不做": F(is_ns, lambda f: f["br"] is not None and f["br"] < 0.10),
  "PS2b 新空 寬度 <0.15 不做": F(is_ns, lambda f: f["br"] is not None and f["br"] < 0.15),
}

res = {k: {} for k in V}
for day in DAYS:
    try: D = load(day)
    except Exception as e: print(day, "讀不到", repr(e)); continue
    for k, fn in V.items():
        cands = fn(D, list(D["gen"])) + list(D["fast"])
        try: r = Z._imp_pick(day, cands, D["TB"], D["names"]); res[k][day] = r.get("total", 0)
        except Exception as e: res[k][day] = None; print(day, k, "出錯", repr(e))
    record(D)   # 冷卻用:今天結束後才記今天(明天才用得到)
    print(day, "基準", f"{res['基準'][day]:+,}", flush=True)
b = res["基準"]
print(f"\n基準 16 天 {sum(b[d] for d in MAIN if b.get(d) is not None):+,}(對照 判別式任務 +786,138)· 前 6 天 {sum(b[d] for d in PRE if b.get(d) is not None):+,}")
print("變體 | 16 天差額 | 前 6 天差額 | 16 天 好/壞 天數 | 最差一天")
for k in V:
    if k == "基準": continue
    r = res[k]; dm = {d: (r.get(d) or 0) - (b.get(d) or 0) for d in DAYS}
    m16 = sum(dm[d] for d in MAIN); p6 = sum(dm[d] for d in PRE)
    up = sum(1 for d in MAIN if dm[d] > 0); dn = sum(1 for d in MAIN if dm[d] < 0); worst = min(dm.items(), key=lambda x: x[1])
    print(f"{k} | {m16:+,} | {p6:+,} | {up}/{dn} | {worst[0][5:]} {worst[1]:+,}")
    print("   逐日:", " ".join(f"{d[5:]}{dm[d]:+,}" for d in DAYS if dm[d]))
