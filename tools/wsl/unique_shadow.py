"""2026-12-08 唯一判別式 v1 影子試跑(使用者 17:48「我讓他過來跟你要任務」;回測聊天室規格 交接紀錄 17:40 / 17:50)。
只記錄、不下單:現行判別式 / 主導$ / 虛擬 / 中繼 / 引擎一律不動。改正式下單要使用者「解鎖 改」。
邏輯逐行照回測聊天室參考實作 Stock-logic test-unique-v1 studies/unique_v1/(e5.py 找訊號 + alloc9.py 出場 / 名額;MODE=time SL=1.5 RECHK=1),
三天(12/04 +14,081、12/07 +8,899、12/08 +2,647)要對到一樣。每分鐘只用到那分鐘(含)以前的資料 —— 唯一例外是參考實作「進場後要有 20 根」的條件
(只影響 13:10 後,進場窗 12:30 前,不影響)。
輸出:Stock-database reports/唯一_影子_<日>.json(影子每筆 + 當天實盤並排)。data_archive 每天 14:30 後叫(沒做過的交易日補,最多往回 5 天)。
手動:python3 unique_shadow.py 2026-12-08 [--print]"""
import csv, datetime, glob, gzip, json, os, subprocess, sys, time

HOME = os.path.expanduser("~")
SD = os.environ.get("BT_SD", os.path.join(HOME, "bt", "Stock-database"))
BRIDGE = os.environ.get("BT_BRIDGE", "/mnt/c/Yuanta/bridge")
MIRROR = os.path.join(HOME, "data", "bridge")
N = 20; SL = 1.5; MODE = "time"; RECHK = True


def first(*ps):
    for p in ps:
        if p and os.path.exists(p): return p
    return None


def tw(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))


def log(*a):
    s = tw().strftime("%F %T ") + "[唯一影子] " + " ".join(str(x) for x in a); print(s, flush=True)
    try:
        os.makedirs(os.path.join(HOME, "bt", "logs"), exist_ok=True)
        with open(os.path.join(HOME, "bt", "logs", "data_archive.log"), "a", encoding="utf-8") as f: f.write(s + "\n")
    except Exception: pass


def load(paths, lo, hi, D):
    B = {}
    for f in paths:
        for x in csv.DictReader(open(f, encoding="utf-8")):
            if x["date"] <= D and lo <= x["time"][:5] <= hi: B[(x["date"], x["time"][:5])] = tuple(float(x.get(k) or 0) for k in ("open", "high", "low", "close", "volume"))
    return B


ma = lambda C, n: [sum(C[i - n + 1:i + 1]) / n if i >= n - 1 else None for i in range(len(C))]
mins = lambda t: int(t[:2]) * 60 + int(t[3:])


def mm(t, d):
    m = mins(t) - d; return f"{m // 60:02d}:{m % 60:02d}"


def order_flow(D):
    """{代號|HH:MM: [主動買, 主動賣]}:和參考 mk_of.py 同一套(價 ≥ 委賣 = 買;否則 價 ≤ 委買 = 賣)。逐筆檔優先,沒有才用 orderflow/ 的 buy/sell"""
    tf = first(os.path.join(BRIDGE, "ticks_yuanta", f"{D}.csv"), os.path.join(MIRROR, "ticks_yuanta", f"{D}.csv"))
    F = {}
    if tf:
        for r in csv.DictReader(open(tf, encoding="utf-8", errors="replace")):
            try: p = float(r["price"]); v = float(r["vol"]); b = float(r["bid"] or 0); a = float(r["ask"] or 0)
            except Exception: continue
            k = f"{r['code']}|{r['time'][:5]}"; x = F.setdefault(k, [0.0, 0.0])
            if a and p >= a: x[0] += v
            elif b and p <= b: x[1] += v
        return F, "逐筆 ticks_yuanta"
    of = os.path.join(SD, "orderflow", f"{D}.jsonl.gz")
    if os.path.exists(of):
        with gzip.open(of, "rt", encoding="utf-8") as fh:
            next(fh)
            for ln in fh:
                j = json.loads(ln)
                for m in j["m"]: F[f"{j['c']}|{m[0]}"] = [float(m[1]), float(m[2])]
        return F, "orderflow(漲跌停鎖的歸類和逐筆版略有不同)"
    return None, "沒有買賣盤資料"


def kroot():
    return first(os.environ.get("BT_KY"), os.path.join(BRIDGE, "engine_data", "kline_yuanta"), os.path.join(BRIDGE, "kline_yuanta"),
                 os.path.join(MIRROR, "kline_yuanta"), os.path.join(SD, "kline_yuanta"))


def codes_of(D):
    p = first(os.path.join(BRIDGE, "engine_data", f"codes_{D}.json"), os.path.join(MIRROR, "engine_data", f"codes_{D}.json"))
    if p:
        cd = json.load(open(p, encoding="utf-8")); return cd["codes"], dict(zip(cd["codes"], cd.get("names", []))), "engine_data codes"
    of = os.path.join(SD, "orderflow", f"{D}.jsonl.gz")
    if os.path.exists(of):
        with gzip.open(of, "rt", encoding="utf-8") as fh:
            next(fh); cs = [json.loads(ln)["c"] for ln in fh]
        return [c for c in cs if c[:1].isdigit()], {}, "orderflow 代號(沒有 codes 檔)"
    return [], {}, "沒有名單"


def signals(D, codes, names, KY, TXF):
    """= 參考 e5.py 的 out(訊號 + 特徵)"""
    T = load(sorted(glob.glob(os.path.join(TXF, "*.csv")))[-4:], "08:45", "13:45", D)
    TC = {k[1]: T[k][3] for k in T if k[0] == D}
    if not TC: raise RuntimeError("台指期今天沒有 1 分 K")
    t0 = min(TC); op = T[(D, t0)][0]

    def trend(t):
        p = mins(t) - 60; pt = f"{p // 60:02d}:{p % 60:02d}"; base = TC.get(pt) if pt >= t0 else op
        return (TC.get(t) - base) if (t in TC and base) else 0
    TK = sorted(T); TCL = [T[k][3] for k in TK]; TKA = ma(TCL, 10); TKB = ma(TCL, 28)

    def feats(K, B, C, i, sd, t):
        o, h, l, c, v = B[K[i]]; pv = [B[z][4] for z in K[max(0, i - 5):i]]; vr = v / (sum(pv) / len(pv)) if pv and sum(pv) > 0 else 0
        tk = [k for k in TK if k[0] == D and k[1] <= t]; j = TK.index(tk[-1]) if tk else None
        if j is None or j < 29: return dict(vr=vr, bar=sd * (c - o), tx=None)
        ta, tb, ta0, tb0 = TKA[j], TKB[j], TKA[j - 1], TKB[j - 1]; tc = TCL[j]
        return dict(vr=vr, bar=sd * (c - o), tx_rev=(abs(tb - ta) < abs(tb0 - ta0)) if sd * (tb - ta) > 0 else None, tx_dir=sd * (tc - ta) > 0, tx5=sd * (tc - TCL[j - 5]))
    out = []

    def add(K, B, C, i, sd, tw_, t, c, code):
        if i + N < len(K) and K[i + N][0] == D:
            out.append(dict(code=code, name=names.get(code, ""), side=sd, tw=tw_, t=t, e=c, **feats(K, B, C, i, sd, t)))

    def basic(K, B, C, ka, kb, code):
        for sd in (1, -1):
            arm = False
            for i, k in enumerate(K):
                if k[0] != D or i < 29: continue
                a, b, a0, b0 = ka[i], kb[i], ka[i - 1], kb[i - 1]; o, h, l, c, v = B[k]; t = k[1]
                if sd * (a - b) <= 0: arm = False; continue
                if sd * (a0 - b0) <= 0 < sd * (a - b) and sd * (c - a) > 0: arm = True; continue
                hl = l if sd > 0 else h
                if arm and min(a, b) <= hl <= max(a, b) and sd * (c - C[i - 1]) > 0 and sd * (a - a0) > 0 and sd * (b - b0) > 0 and "09:30" <= t < "09:45":
                    arm = False; add(K, B, C, i, sd, "基本", t, c, code)
    bars = {}
    for code in codes:
        fs = sorted(glob.glob(os.path.join(KY, code, "*.csv")))[-2:]
        if not fs: continue
        B = load(fs, "09:00", "13:30", D); K = sorted(B)
        if not K or not any(k[0] == D for k in K): continue
        K = [k for k in K if k[0] <= D]; C = [B[k][3] for k in K]; ka, kb = ma(C, 10), ma(C, 28)
        bars[code] = (B, K, C, ka, kb)
        basic(K, B, C, ka, kb, code)
        for sd in (1, -1):
            arm = False; wait = None
            for i, k in enumerate(K):
                if k[0] != D or i < 29: continue
                a, b, a0, b0 = ka[i], kb[i], ka[i - 1], kb[i - 1]; o, h, l, c, v = B[k]; t = k[1]
                if wait is not None:
                    if sd * (b - a) > 0 and abs(b - a) < abs(b0 - a0):
                        add(K, B, C, i, sd, wait, t, c, code); wait = None; arm = False; continue
                    if sd * (b - a) <= 0: wait = None
                    continue
                if -sd * (a - b) <= 0: arm = False; continue
                if -sd * (a0 - b0) <= 0 < -sd * (a - b) and -sd * (c - a) > 0: arm = True; continue
                hl = h if sd > 0 else l
                if arm and min(a, b) <= hl <= max(a, b) and -sd * (c - C[i - 1]) > 0 and -sd * (a - a0) > 0 and -sd * (b - b0) > 0 and "09:45" <= t <= "12:30" and sd * trend(t) > 0: wait = t
    return out, bars


def run(D):
    KY = kroot(); TXF = first(os.path.join(BRIDGE, "kline_futures", "TXF"), os.path.join(MIRROR, "kline_futures", "TXF"), os.path.join(SD, "kline_futures", "TXF"))
    if not KY or not TXF: raise RuntimeError(f"找不到資料:個股 K {KY} 台指期 {TXF}")
    codes, names, csrc = codes_of(D)
    OF, osrc = order_flow(D)
    if OF is None: raise RuntimeError("沒有買賣盤資料")
    out, bars = signals(D, codes, names, KY, TXF)

    def ab(r):
        b = s = 0
        for d in range(3):
            x, y = OF.get(f"{r['code']}|{mm(r['t'], d)}", [0, 0]); b += x; s += y
        if r["side"] < 0: b, s = s, b
        return s >= 2 * b and s > 0
    G = [r for r in out if r.get("tx_rev") and ab(r)]
    NEW = lambda e: 0 if e * 1000 > 200000 else 3 if e * 3000 <= 200000 else 2 if e * 2000 <= 200000 else 1
    T = []
    for r in G:
        code = r["code"]; sd = r["side"]; B, K, C, ka, kb = bars[code]
        i0 = K.index((D, r["t"])); e = r["e"]; x = None; xt = None; why = ""
        g = lambda q: OF.get(f"{code}|{K[q][1]}", [0, 0]); armed = False; pend = None
        for i in range(i0 + 1, len(K)):
            t = K[i][1]; h, l, c = B[K[i]][1], B[K[i]][2], B[K[i]][3]
            if t >= "13:20": x = c; xt = t; why = "13:20"; break
            if pend:
                kind, ref = pend; pend = None
                ok = (kind == "sl" and sd * (c / e - 1) * 100 <= -SL) or (kind == "ka" and sd * (ka[i] - kb[i]) < 0) or (kind == "vp" and (c <= ref if sd > 0 else c >= ref))
                if ok or not RECHK: x = c; xt = t; why = {"sl": f"停損 {SL}%", "ka": "Ka 反穿 Kb", "vp": "量大價不破"}[kind]; break
            if SL and sd * ((l if sd > 0 else h) / e - 1) * 100 <= -SL:
                pend = ("sl", 0); continue
            if sd * (ka[i - 1] - kb[i - 1]) >= 0 > sd * (ka[i] - kb[i]):
                pend = ("ka", 0); continue
            if MODE == "time" and i - i0 >= 5: armed = True
            if not armed: continue
            b, s = g(i); pb = [g(q) for q in range(i - 10, i)]; avb = sum(p[0] for p in pb) / 10; avs = sum(p[1] for p in pb) / 10
            ph = max(B[K[q]][1] for q in range(i - 5, i)); pl = min(B[K[q]][2] for q in range(i - 5, i))
            if (sd > 0 and b >= 2 * s and b >= 2 * avb and h <= ph) or (sd < 0 and s >= 2 * b and s >= 2 * avs and l >= pl):
                pend = ("vp", ph if sd > 0 else pl); continue
        if x is None: x = C[-1]; xt = K[-1][1]; why = "收盤"
        T.append(dict(code=code, name=r.get("name", ""), sd=sd, tw=r["tw"], t=r["t"], xt=xt, e=e, x=x, why=why))
    T.sort(key=lambda r: (r["t"], not NEW(r["e"]), r["code"]))
    openp = []; taken = []; skip = []
    for r in T:
        openp = [p for p in openp if p["xt"] > r["t"]]
        if any(p["code"] == r["code"] for p in openp): skip.append(dict(r, skip="同檔還在場")); continue
        lots = NEW(r["e"]); ov = False
        if not lots:
            if r["e"] * 1000 <= 400000 and len(openp) < 4 and not any(p["ov"] for p in openp): lots = 1; ov = True
            else: skip.append(dict(r, skip="超額條件不符")); continue
        if len(openp) >= 7 - (1 if any(p["ov"] for p in openp) else 0): skip.append(dict(r, skip="名額滿")); continue
        r = dict(r, lots=lots, ov=ov); openp.append(r); taken.append(r)
    rows = []
    for r in taken:
        gr = r["sd"] * (r["x"] - r["e"]) * 1000 * r["lots"]; sell = r["x"] if r["sd"] > 0 else r["e"]
        fee = (r["e"] + r["x"]) * 1000 * r["lots"] * 0.001425 * 0.25; tax = sell * 1000 * r["lots"] * 0.0015
        rows.append(dict(t=r["t"], code=r["code"], name=r["name"], side="多" if r["sd"] > 0 else "空", kind=r["tw"] if r["tw"] == "基本" else "逆向位翻轉",
                         e=r["e"], xt=r["xt"], x=r["x"], why=r["why"], lots=r["lots"], over=r["ov"], gross=round(gr), fee=round(fee), tax=round(tax), net=round(gr - fee - tax)))
    nets = [r["net"] for r in rows]; w = [x for x in nets if x > 0]; ls = [x for x in nets if x <= 0]
    summ = dict(n_sig=len(out), n_ok=len(T), n=len(rows), win=len(w), lose=len(ls), net=sum(nets),
                avg_win=round(sum(w) / max(1, len(w))), avg_loss=round(sum(ls) / max(1, len(ls))))
    return dict(rows=rows, skipped=[dict(t=r["t"], code=r["code"], side="多" if r["sd"] > 0 else "空", why=r["skip"]) for r in skip], summary=summ,
                src=dict(codes=csrc, n_codes=len(codes), orderflow=osrc, kline=KY, txf=TXF))


def real_side(D):
    p = os.path.join(SD, "reports", f"實盤_{D}.json")
    if not os.path.exists(p): return None
    try:
        d = json.load(open(p, encoding="utf-8")); legs = []
        for e in d.get("entries", []):
            for g in e.get("legs") or []: legs.append(dict(rs=e.get("rs"), **{k: g.get(k) for k in ("code", "name", "dir", "ent", "ex", "lots", "t0", "t", "net")}))
        for g in d.get("other") or []:
            if isinstance(g, dict) and "net" in g: legs.append(dict(rs="其他", **{k: g.get(k) for k in ("code", "name", "dir", "ent", "ex", "lots", "t0", "t", "net")}))
        return dict(n=len(legs), net=sum(int(x.get("net") or 0) for x in legs), legs=legs)
    except Exception as e: return dict(err=repr(e)[:120])


def main(argv=()):
    pr = "--print" in argv; ds = [a for a in argv if len(a) == 10]
    n = tw(); today = n.strftime("%Y-%m-%d")
    if not ds:   # 自動:最近 5 個有 orderflow 的交易日裡還沒做過的(今天要 14:00 後)
        have = {os.path.basename(p)[6:16] for p in glob.glob(os.path.join(SD, "reports", "唯一_影子_*.json"))}
        cand = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(SD, "orderflow", "????-??-??.jsonl.gz")))[-5:]
        ds = [d for d in cand if d not in have and d >= "2026-12-04" and (d < today or n.strftime("%H:%M") >= "14:00")]
    done = []
    for D in ds:
        try:
            R = run(D); R["real"] = real_side(D)
            R.update(d=D, 版本="v1(交接 2026-12-08 17:40;MODE=time SL=1.5 RECHK=1)", 說明="只記錄、不下單。rows = 影子每筆(手續費 2.5 折 + 當沖稅);real = 當天實盤每一趟")
            s = R["summary"]; log(f"{D} 訊號 {s['n_sig']} 符合 {s['n_ok']} 名額內 {s['n']} 筆 賺 {s['win']} 賠 {s['lose']} 淨 {s['net']:+,}" + (f";實盤 {R['real']['net']:+,}" if R.get("real") and "net" in R["real"] else ""))
            if pr:
                for r in R["rows"]: print("   ", r["t"], r["code"], r["side"], r["e"], "→", r["xt"], r["x"], r["lots"], "張", "超額" if r["over"] else "", r["net"], r["why"])
            p = os.path.join(SD, "reports", f"唯一_影子_{D}.json")
            if not pr or os.environ.get("WRITE") == "1":
                json.dump(R, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1); done.append(D)
        except Exception as e: log(D, "做不出來", repr(e)[:160])
    if done and not pr:
        subprocess.run(["git", "-C", SD, "add", "reports"], capture_output=True)
        subprocess.run(["git", "-C", SD, "commit", "-q", "-m", f"唯一判別式 v1 影子:{', '.join(done)}"], capture_output=True)
        for i in range(4):
            if subprocess.run(["git", "-C", SD, "pull", "-q", "--rebase", "--autostash"]).returncode == 0 and subprocess.run(["git", "-C", SD, "push", "-q"]).returncode == 0: break
            time.sleep(10 * (i + 1))
    return done


if __name__ == "__main__":
    main(sys.argv[1:])
