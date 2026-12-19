"""2026-12-19 使用者「你的這邊測」:新多 / 新空不擋單、只調張數(訊號擠在一起 = 大單邊日 → 加張;冷清 → 減張)。只讀。
主導$ 12 檔(_imp_pick 原樣,只把分級張數乘上倍數;500 萬 / 12 檔 / 2.8 萬停進 / 4 萬全平照套),16 天(11/27 起)+ 前 6 天(11/19~11/26)。
擠 = 進場那分鐘(含)往前 5 分內,同類(新多 / 新空)其他訊號則數(只用當下已知)。用法:python3 imp_size_test.py <中繼資料夾>"""
import sys, os, json, inspect
B = sys.argv[1]; sys.path.insert(0, B); os.chdir(B)
import v1zk_live as Z
src = inspect.getsource(Z._imp_pick)
old = 'lots = NEW(x["e"]); ov = False'
assert old in src, "找不到分級張數那行"
src = src.replace("def _imp_pick(", "def _imp_pick_sz(").replace(old, 'lots = NEW(x["e"]); lots = max(1, int(lots * float(x.get("szm", 1)))) if lots else 0; ov = False')
exec(compile(src, "imp_pick_sz", "exec"), Z.__dict__)
mi = Z.mn
DAYS = sorted(f[:10] for f in os.listdir(os.path.join(B, "bars_yuanta")) if f.endswith(".csv") and "2026-11-19" <= f[:10] <= "2026-12-18")
PRE = [d for d in DAYS if d < "2026-11-27"]; MAIN = [d for d in DAYS if d >= "2026-11-27"]
nl = lambda x: x["sd"] > 0 and x.get("nw") and not x.get("fast")
ns = lambda x: x["sd"] < 0 and x.get("nw") and not x.get("fast")
gl = lambda x: x["sd"] > 0 and not x.get("fast")
gs = lambda x: x["sd"] < 0 and not x.get("fast")
def crowd(c, x, kind, win=5): return sum(1 for o in c if o is not x and kind(o) and 0 <= mi(x["t"]) - mi(o["t"]) <= win)
def mk(rules):
    """rules = [(kind 判斷要不要調, 同類怎麼數, 倍數函式(擠的則數) → 倍數)]"""
    def run(c):
        out = []
        for x in c:
            y = dict(x)
            for kind, ck, f in rules:
                if kind(x): y["szm"] = f(crowd(c, x, ck))
            out.append(y)
        return out
    return run
V = {
  "基準": lambda c: c,
  "Z1 新多 / 新空:前 5 分同類 ≥3 則 → 張數 ×2": mk([(nl, nl, lambda n: 2 if n >= 3 else 1), (ns, ns, lambda n: 2 if n >= 3 else 1)]),
  "Z2 新多 / 新空:前 5 分同類 ≥2 則 → ×2": mk([(nl, nl, lambda n: 2 if n >= 2 else 1), (ns, ns, lambda n: 2 if n >= 2 else 1)]),
  "Z3 只新多 ≥3 則 ×2": mk([(nl, nl, lambda n: 2 if n >= 3 else 1)]),
  "Z4 只新空 ≥3 則 ×2": mk([(ns, ns, lambda n: 2 if n >= 3 else 1)]),
  "Z5 新多 / 新空:前 5 分同類 0 則(冷清)→ 張數 ×0.5(最少 1 張)": mk([(nl, nl, lambda n: 0.5 if n == 0 else 1), (ns, ns, lambda n: 0.5 if n == 0 else 1)]),
  "Z6 Z1 + Z5(擠 ×2、冷清 ×0.5)": mk([(nl, nl, lambda n: 2 if n >= 3 else 0.5 if n == 0 else 1), (ns, ns, lambda n: 2 if n >= 3 else 0.5 if n == 0 else 1)]),
  "Z7 新多 / 新空:同方向所有一般改進版(原 + 新)前 5 分 ≥3 則 → ×2": mk([(nl, gl, lambda n: 2 if n >= 3 else 1), (ns, gs, lambda n: 2 if n >= 3 else 1)]),
  "Z8 新多 / 新空:前 10 分同類 ≥4 則 → ×2": mk([(nl, lambda o: nl(o), lambda n: 1), (ns, ns, lambda n: 1)]),
}
def z8(c):
    out = []
    for x in c:
        y = dict(x)
        if nl(x) or ns(x): y["szm"] = 2 if crowd(c, x, nl if nl(x) else ns, 10) >= 4 else 1
        out.append(y)
    return out
V["Z8 新多 / 新空:前 10 分同類 ≥4 則 → ×2"] = z8
V = {k: v for k, v in V.items() if k in ("基準", "Z1 新多 / 新空:前 5 分同類 ≥3 則 → 張數 ×2", "Z2 新多 / 新空:前 5 分同類 ≥2 則 → ×2")}
V["Z0 對照:新多 / 新空 全部 ×2"] = mk([(nl, nl, lambda n: 2), (ns, ns, lambda n: 2)])
V["Z0b 對照:新多 / 新空 隨機一半 ×2(代碼尾數單數)"] = mk([(lambda x: (nl(x) or ns(x)) and int(x["code"][-1]) % 2 == 1, nl, lambda n: 2)])
SEL = {"擠": [], "不擠": []}
res = {k: {} for k in V}; ext = {k: {} for k in V}
for day in DAYS:
    try:
        codes = json.load(open(os.path.join(B, "engine_data", f"codes_{day}.json"), encoding="utf-8"))["codes"]
        TB = Z.read_bars(day, {}); CV = {}
        for cd in codes:
            s = 0.0
            for r in TB.get(cd) or []: s += r[5]; CV[(cd, r[0])] = s
        rk = lambda c, t: 0 if CV.get((c, t)) is None else 1 + sum(1 for c2 in codes if c2 != c and CV.get((c2, t), 0) > CV[(c, t)])
        gen = [dict(code=x["code"], sd=x["sd"], t=x["t"], e=x["e"], nw=bool(x.get("nw"))) for x in Z.imp_day(day, {}) if 1 <= rk(x["code"], x["t"]) <= 30]
        fast = Z.imp_fast_day(day, {}, codes=codes); names = Z._names(day)
    except Exception as e: print(day, "讀不到", repr(e)); continue
    for k, fn in V.items():
        r = Z._imp_pick_sz(day, fn(gen) + fast, TB, names)
        res[k][day] = r.get("total", 0); ext[k][day] = (r.get("stop_new"), r.get("close_all"), sum(1 for c in r["log"] if c["kind"] in ("long", "short") and "張" in c["body"] and any(f" {n}張" in c["body"] for n in (4, 5, 6))))
    for x in gen:
        if not (nl(x) or ns(x)): continue
        xx = Z._imp_exit(day, TB, x)
        if not xx: continue
        SEL["擠" if crowd(gen, x, nl if nl(x) else ns) >= 3 else "不擠"].append((day, Z.vnet(x["sd"], x["e"], xx[1], 1)))
    print(day, f"基準 {res['基準'][day]:+,}", flush=True)
b = res["基準"]
print(f"\n基準 16 天 {sum(b[d] for d in MAIN):+,} · 前 6 天 {sum(b[d] for d in PRE):+,}")
print("變體 | 16 天差額 | 前 6 天差額 | 16 天好/壞天數 | 最差一天(差額)| 22 天最差單日總額 | 碰停進/全平")
for k in V:
    if k == "基準": continue
    r = res[k]; dm = {d: r[d] - b[d] for d in DAYS if d in r and d in b}
    m16 = sum(dm.get(d, 0) for d in MAIN); p6 = sum(dm.get(d, 0) for d in PRE)
    up = sum(1 for d in MAIN if dm.get(d, 0) > 0); dn = sum(1 for d in MAIN if dm.get(d, 0) < 0)
    w = min(dm.items(), key=lambda x: x[1]); wt = min(r.items(), key=lambda x: x[1])
    hit = [d[5:] for d in DAYS if ext[k].get(d) and (ext[k][d][0] or ext[k][d][1])]
    print(f"{k} | {m16:+,} | {p6:+,} | {up}/{dn} | {w[0][5:]} {w[1]:+,} | {wt[0][5:]} {wt[1]:+,} | {hit or '無'}")
    print("   逐日:", " ".join(f"{d[5:]}{dm[d]:+,}" for d in DAYS if dm.get(d)))
hb = [d[5:] for d in DAYS if ext["基準"].get(d) and (ext["基準"][d][0] or ext["基準"][d][1])]
print("基準 碰停進 / 全平:", hb or "無", "· 基準最差單日", min(b.items(), key=lambda x: x[1]))

for k, L in SEL.items():
    for nm, ds in (("16 天", MAIN), ("前 6 天", PRE)):
        v = [n for d, n in L if d in ds]
        if v: print(f"每則訊號 1 張照規則出場({k},{nm}):{len(v)} 則 平均 {sum(v) / len(v):+,.0f} 勝率 {sum(1 for n in v if n > 0) / len(v):.0%} 輸的平均 {sum(n for n in v if n < 0) / max(1, sum(1 for n in v if n < 0)):+,.0f}")
