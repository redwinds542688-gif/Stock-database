"""2026-12-07 🔓→🔒 使用者「所有的平倉 … 當條件觸發 到 真正執行時 都要再檢查條件是否全部成立」「解鎖 改」「都要改 繼續」
「補齊這些指標的即時數值」:回頭判到 / 晚到的平倉,用「現在這根」的即時數值重算出場條件。電腦引擎(engine.py)和中繼(trader.py)共用。

每個函式只看資料、不改狀態;回 (成立?, 說明)。缺資料 → 不成立(回頭判到的平倉寧可不平,停損 / ±6.5% / 13:20 照管)。
規則和模擬器 sim_day / 私人庫 rs_env 同一套:
  ⑨ 反轉平   vrv_now:加權 + 台指期都從訊號後下跌段低點反彈 ≥ 比例、下跌段 ≥ 門檻、低點墊高(只看現在那根)
  ⑧ 急彈 / 急殺平 tx_burst:台指期近 n 分內從最低(最高)急彈(殺)> 門檻
  創高平 / 創低平 nh_now:加權現在突破訊號那根以前今天最高 ×(1+NH%)/ 跌破最低 ×(1−NL%)
  ④ 總平     brx_now:虧損 > L% 且寬度從進場那分鐘往不利方向變 ≥ E
  ⑥ 移平     mt_now:進場後最有利價回頭 > th%
  浮平       fp_now:進場後最大浮贏曾 ≥ A%,現價回吐到只剩 (1−G%)
  量能       vol_ok:台指期近 win 分量 ≥ 前 10 個交易日同時段平均 × 倍數(rs_env.vrv_vol_ok 同一套)
"""
import csv, glob, os


def mi(s):
    return int(s[:2]) * 60 + int(s[3:5])


def rd_map(path, day, a="09:00", b="13:30", col="close"):
    """日檔 / 週檔 csv(date,time,…,close,volume)→ {HH:MM: 值},只留 day 的 a~b"""
    m = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                t = (r.get("time") or "")[:5]
                if r.get("date") == day and a <= t <= b and r.get(col) not in (None, ""): m[t] = float(r[col])
    except Exception: pass
    return m


def rd_bars(path, day):
    """今天的 1 分 K → [(HH:MM, high, low, close)]"""
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("date") == day: out.append(((r.get("time") or "")[:5], float(r["high"]), float(r["low"]), float(r["close"])))
    except Exception: pass
    return sorted(out)


def vrv_now(S, k0, tm, fr, md):
    ks = sorted(k for k in S if S[k] is not None and "09:00" <= k <= "13:30" and k <= tm)
    pre = [S[k] for k in ks if k <= k0]
    if not pre or not ks or ks[-1] <= k0: return False, "沒資料"
    H = max(pre); ext = min(pre); L = None; Lnew = True; res = (False, "")
    for k in ks:
        if k <= k0: continue
        v = S[k]
        if v > H: H = v; L = None; res = (False, "創高"); continue
        if L is None or v < L: Lnew = v < ext; L = v; ext = min(ext, v); res = (False, "破低"); continue
        rb = (v - L) / (H - L) if H > L else 0.0
        res = (H > L and (H - L) / H * 100 >= md and rb >= fr and not Lnew, f"反彈 {rb * 100:.0f}%")
    return res


def tx_burst(tx, tm, sd, th, n=15):
    """sd < 0(空單):台指期近 n 分內從最低急彈 > th% → 成立;sd > 0(多單):從最高急殺 > th%"""
    try: th = float(th)
    except Exception: return False, "沒門檻"
    ks = [k for k in sorted(tx) if k <= tm]
    if not ks or th <= 0: return False, "台指期資料缺"
    w = [tx[k] for k in ks if mi(k) >= mi(tm) - int(n)]
    if not w: return False, "台指期資料缺"
    x = (tx[ks[-1]] / min(w) - 1) * 100 if sd < 0 else (1 - tx[ks[-1]] / max(w)) * 100
    return x > th + 1e-9, f"台指期 {n} 分內{'急彈' if sd < 0 else '急殺'} {x:.2f}%(門檻 {th:g}%)"


def nh_now(ix, k0, tm, pct, up=True):
    ks = sorted(k for k in ix if k <= tm)
    pre = [ix[k] for k in ks if k <= k0]
    if not pre or not ks: return False, "加權資料缺"
    v = ix[ks[-1]]; pct = float(pct)
    if up:
        lv = max(pre) * (1 + pct / 100); return v > lv, f"加權 {v:g} {'>' if v > lv else '≤'} 訊號前今高 {max(pre):g}×(1+{pct:g}%)"
    lv = min(pre) * (1 - pct / 100); return v < lv, f"加權 {v:g} {'<' if v < lv else '≥'} 訊號前今低 {min(pre):g}×(1−{pct:g}%)"


def brx_now(sd, ent, px, br0, brn, L=1.5, E=0.15):
    if not ent or not px: return False, "沒有價"
    loss = (ent - px) / ent * 100 * sd
    if loss <= L + 1e-9: return False, f"虧 {loss:.2f}% 沒超過 {L:g}%"
    if br0 is None or brn is None: return False, "寬度資料缺"
    dv = (br0 - brn) if sd > 0 else (brn - br0)
    return dv >= E - 1e-9, f"虧 {loss:.2f}%、寬度不利 {dv:.3f}(門檻 {E:g})"


def mt_now(sd, ent, best, px, th=3.0):
    if not ent or not px: return False, "沒有價"
    a = best if best is not None else ent
    a = max(a, ent) if sd > 0 else min(a, ent)
    hit = (px <= a * (1 - th / 100) + 1e-12) if sd > 0 else (px >= a * (1 + th / 100) - 1e-12)
    return hit, f"最有利 {a:g} 回頭到 {px:g}(門檻 {th:g}%)"


def fp_now(sd, ent, best, px, A, G):
    if not ent or not px or best is None: return False, "沒有價"
    pk = (best / ent - 1) * 100 * sd
    if pk < A - 1e-9: return False, f"最大浮贏 {pk:.2f}% 沒到 {A:g}%"
    lv = ent * (1 + sd * pk * (1 - G / 100) / 100)
    hit = (px <= lv + 1e-9) if sd > 0 else (px >= lv - 1e-9)
    return hit, f"最大浮贏 {pk:.2f}%、現價 {px:g} / 平倉線 {lv:.2f}"


def best_since(bars, t0, sd):
    """進場那分鐘以後(含)的最有利價:多 = 最高、空 = 最低"""
    xs = [(h if sd > 0 else l) for t, h, l, c in bars if t >= t0]
    if not xs: return None
    return max(xs) if sd > 0 else min(xs)


def vol_ok(txdir, day, tm, ratio, win=15):
    """台指期 (tm−win, tm] 量合計 ≥ 前 10 個交易日同時段平均 × ratio;缺今天 / 前面 0 天 → True(和 rs_env.vrv_vol_ok 一樣:缺資料照舊)"""
    try:
        ratio = float(ratio); win = int(win)
        if ratio <= 0: return True
        t1 = mi(tm); t0 = t1 - win; V = {}
        for f in sorted(glob.glob(os.path.join(txdir, "*.csv"))):
            b = os.path.basename(f)[:-4]
            if len(b) == 10 and b[4] == "-" and b > day: continue
            try:
                with open(f, encoding="utf-8") as fh:
                    for r in csv.DictReader(fh):
                        d = r.get("date"); t = (r.get("time") or "")[:5]
                        if d and d <= day and t and r.get("volume") not in (None, ""): V.setdefault(d, {})[t] = float(r["volume"])
            except Exception: pass
        if day not in V: return True
        prev = sorted(k for k in V if k < day)[-10:]
        if not prev: return True
        sw = lambda d: sum(v for t, v in V[d].items() if t0 < mi(t) <= t1)
        avg = sum(sw(d) for d in prev) / len(prev)
        return True if avg <= 0 else sw(day) >= avg * ratio - 1e-9
    except Exception: return True


def note(edir, day, rec):
    """2026-12-07 使用者「看還缺哪些資料一併補上讓電腦備份」:每一次平倉再檢查的結果寫 <engine_data>/recheck_<日期>.jsonl(中繼 pc_backup 送雲端)"""
    try:
        import json, time
        rec = dict(rec); rec.setdefault("at", time.strftime("%H:%M:%S", time.gmtime(time.time() + 8 * 3600)))
        with open(os.path.join(str(edir), f"recheck_{day}.jsonl"), "a", encoding="utf-8") as fh: fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception: pass
