"""2026-12-19 使用者「讀 新多新空輸單檢測.md,用新的角度看有沒有忽略的方法」:新多 / 新空 新想法回測(只讀,不改規則)。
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
                br=br(x["t"]), brmax30=max(brs) if brs else None, ix60=ixc, ix15=ix15)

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

V = {
  "基準": lambda D, c: c,
  # 新多
  "NL1 當天已有新多停損出場 → 停新多": lambda D, c: day_state_loss(D, c, is_nl, "停損", 1),
  "NL1b 當天已有 2 筆新多虧損出場 → 停新多": lambda D, c: day_state_loss(D, c, is_nl, None, 2),
  "NL2 已有 2 筆新多進場 ≥30 分仍帳面虧 → 停新多": lambda D, c: day_state_unreal(D, c, is_nl, 2, 30),
  "NL3 前 5 分內已有 ≥3 則新多(擠在一起)→ 不做": lambda D, c: crowd(D, c, is_nl, 3, 5),
  "NL4 寬度比近 30 分最高掉 ≥5 點(寬度見頂)→ 不做": F(is_nl, lambda f: f["br"] is not None and f["brmax30"] is not None and f["br"] <= f["brmax30"] - 0.05),
  "NL5 加權近 15 分 ≤ 0(大盤停漲)→ 不做": F(is_nl, lambda f: f["ix15"] is not None and f["ix15"] <= 0),
  "NL6 下一根收更高才進(用下一根收盤價)": lambda D, c: confirm(D, c, is_nl),
  "NL7 量比 ≥1.3 且近 30 分 <1%(回檔帶量)→ 不做": F(is_nl, lambda f: f["vr"] >= 1.3 and f["c30"] < 1.0),
  # 新空
  "NS1 跳空 <0.5% 且離今高 ≥3.5%(沒跳空、已跌一段)→ 不做": F(is_ns, lambda f: f["gap"] < 0.5 and f["dhi"] >= 3.5),
  "NS2 當天已有新空停損出場 → 停新空": lambda D, c: day_state_loss(D, c, is_ns, "停損", 1),
  "NS3 已有 2 筆新空進場 ≥30 分仍帳面虧 → 停新空": lambda D, c: day_state_unreal(D, c, is_ns, 2, 30),
  "NS4 下一根收更低才空(用下一根收盤價)": lambda D, c: confirm(D, c, is_ns),
  "NS5 加權近 60 分 ≤ −0.6% 且個股近 30 分 ≤ −0.8%(兩邊都跌過了)→ 不做": F(is_ns, lambda f: f["ix60"] is not None and f["ix60"] <= -0.6 and f["c30"] <= -0.8),
  "NS6 前 5 分內已有 ≥3 則新空(擠在一起)→ 不做": lambda D, c: crowd(D, c, is_ns, 3, 5),
}

res = {k: {} for k in V}
for day in DAYS:
    try: D = load(day)
    except Exception as e: print(day, "讀不到", repr(e)); continue
    for k, fn in V.items():
        cands = fn(D, list(D["gen"])) + list(D["fast"])
        try: r = Z._imp_pick(day, cands, D["TB"], D["names"]); res[k][day] = r.get("total", 0)
        except Exception as e: res[k][day] = None; print(day, k, "出錯", repr(e))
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
