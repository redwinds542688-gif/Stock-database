"""Cloudflare 額度守門(2026-12-04 使用者「修改程式 讓worker 額度 跟cloudeflare 額度 不可以超額」)

GitHub Actions 每小時跑一次(cf-usage.yml),只用 Cloudflare GraphQL / REST 查(不打 Worker、不吃額度):
  1. 每天 Worker 請求數、Durable Object(Hub)請求數 → app/cf_usage.json、Cloudflare用量.md(原本的每日報表)
  2. 這個計費月到目前的用量 + 照最近交易日的速度推估到月底 → 守門等級寫進 cf_guard.json(Worker 每 5 分鐘讀一次)
       0 正常
       1 省用:推估月底會超過額度 90%,或已用 ≥ 60% → 手機同一個網址 20 秒內不重問、Worker 少寫統計
       2 緊縮:已用 ≥ 85% → 只服務中繼 / 引擎(中繼金鑰)和有鑰匙的手機;沒鑰匙的(夥伴識別碼 / 公開轉送)回 429;手機同網址 60 秒內不重問
       3 停用:已用 ≥ 97% → 用 API 關掉 workers.dev 網址(之後的請求根本進不了 Worker = 不再計費),Worker 排程也不做 Hub 工作;
              下一個計費月(等級降回 < 3)自動打開
  3. 中繼金鑰(YT_PUSH_KEY)讀 Worker ?usage=get 的「每種請求各幾次」前 15 名寫進 cf_guard.json(看是誰在用;不含任何金鑰)
金鑰只放環境變數,不印、不寫檔。
"""
import json, os, sys, urllib.request, urllib.error, datetime as dt
from pathlib import Path

QUOTA = {"worker": 10_000_000, "do": 1_000_000}   # Workers Paid 每月內含(超過才收錢)
L1_PROJ, L1_USED, L2_USED, L3_USED = 0.90, 0.60, 0.85, 0.97
SCRIPT = "twse-proxy"
WURL = "https://twse-proxy.redwinds542688.workers.dev/"


def level_of(used, proj):
    """used / proj:已用、推估月底 佔額度的比例(取 Worker、DO 兩者較嚴的)"""
    if used >= L3_USED: return 3
    if used >= L2_USED: return 2
    if used >= L1_USED or proj >= L1_PROJ: return 1
    return 0


def project(days, today, period_start, period_end):
    """days: {YYYY-MM-DD: n}(含今天到目前);回傳 (本期已用, 推估月底)。
       推估 = 已用 + 今天剩下的 + 之後每個交易日 × 最近 5 個完整交易日平均 + 之後每個週末日 × 最近週末平均"""
    used = sum(n for d, n in days.items() if period_start <= d <= today)
    wk = lambda d: dt.date.fromisoformat(d).weekday() < 5
    full = sorted((d for d in days if d < today), reverse=True)
    tdays = [days[d] for d in full if wk(d)][:5]; wends = [days[d] for d in full if not wk(d)][:4]
    a_t = max(tdays) if tdays else 0   # 用最近 5 天裡最大的那天(保守)
    a_w = max(wends) if wends else a_t * 0.2
    t = dt.date.fromisoformat(today); e = dt.date.fromisoformat(period_end)
    rest = 0.0
    hr = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).hour
    rest += max(0.0, (a_t if t.weekday() < 5 else a_w) - days.get(today, 0)) if hr < 14 else 0.0   # 今天還沒收盤:補到一整天
    d = t + dt.timedelta(days=1)
    while d <= e:
        rest += a_t if d.weekday() < 5 else a_w; d += dt.timedelta(days=1)
    return used, used + rest


def main():
    T = (os.environ.get("TOKEN") or "").strip(); A = "".join((os.environ.get("AID") or "").split())
    if not T: print("沒有 CLOUDFLARE_API_TOKEN"); return 0
    H = {"Authorization": "Bearer " + T, "Content-Type": "application/json"}

    def req(u, data=None, method=None):
        r = urllib.request.Request(u, data=json.dumps(data).encode() if data is not None else None, headers=H, method=method)
        return json.load(urllib.request.urlopen(r, timeout=30))

    if not A:
        try: A = req("https://api.cloudflare.com/client/v4/accounts?per_page=5")["result"][0]["id"]
        except Exception as e: print("拿不到帳號編號", e); return 0
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    tw_now = now + dt.timedelta(hours=8); today = tw_now.strftime("%Y-%m-%d")

    # 計費週期:能讀到訂閱就用訂閱的起訖,不然用台北的日曆月(保守:日曆月一號歸零)
    p_start, p_end, p_src = today[:8] + "01", None, "日曆月"
    try:
        for s in req(f"https://api.cloudflare.com/client/v4/accounts/{A}/subscriptions").get("result") or []:
            nm = json.dumps(s.get("rate_plan") or {}, ensure_ascii=False).lower() + str(s.get("product") or "").lower()
            if "worker" in nm and s.get("current_period_start") and s.get("current_period_end"):
                cs = dt.datetime.fromisoformat(s["current_period_start"].replace("Z", "+00:00")) + dt.timedelta(hours=8)
                ce = dt.datetime.fromisoformat(s["current_period_end"].replace("Z", "+00:00")) + dt.timedelta(hours=8)
                p_start, p_end, p_src = cs.strftime("%Y-%m-%d"), (ce - dt.timedelta(seconds=1)).strftime("%Y-%m-%d"), "訂閱週期"
                break
    except Exception as e: print("讀不到訂閱週期(用日曆月)", str(e)[:120])
    if not p_end:
        n1 = (dt.date.fromisoformat(p_start).replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        p_end = (n1 - dt.timedelta(days=1)).isoformat()

    # GraphQL:最近 80 小時(每天 / 每小時)
    since = (now - dt.timedelta(hours=80)).strftime("%Y-%m-%dT%H:00:00Z"); until = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    def gql(q):
        r = req("https://api.cloudflare.com/client/v4/graphql", {"query": q, "variables": {"a": A, "s": since, "u": until}})
        if r.get("errors"): print("錯誤", json.dumps(r["errors"], ensure_ascii=False)[:600])
        return ((r.get("data") or {}).get("viewer") or {}).get("accounts") or [{}]
    tw = lambda s: dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ") + dt.timedelta(hours=8)
    W, E, HR, D = {}, {}, {}, {}
    for x in gql("""query($a:String!,$s:Time!,$u:Time!){viewer{accounts(filter:{accountTag:$a}){
        w:workersInvocationsAdaptive(limit:5000,filter:{datetime_geq:$s,datetime_leq:$u}){sum{requests errors}dimensions{datetimeHour}}}}}""")[0].get("w") or []:
        t = tw(x["dimensions"]["datetimeHour"]); d = t.strftime("%Y-%m-%d")
        W[d] = W.get(d, 0) + x["sum"]["requests"]; E[d] = E.get(d, 0) + x["sum"]["errors"]; HR[(d, t.hour)] = HR.get((d, t.hour), 0) + x["sum"]["requests"]
    try:
        for x in gql("""query($a:String!,$s:Time!,$u:Time!){viewer{accounts(filter:{accountTag:$a}){
            o:durableObjectsInvocationsAdaptiveGroups(limit:5000,filter:{datetime_geq:$s,datetime_leq:$u}){sum{requests}dimensions{datetimeHour}}}}}""")[0].get("o") or []:
            d = tw(x["dimensions"]["datetimeHour"]).strftime("%Y-%m-%d"); D[d] = D.get(d, 0) + x["sum"]["requests"]
    except Exception as e: print("DO 查詢失敗", e)
    if not W: print("GraphQL 沒有資料,這次不改守門等級"); return 0

    p = Path("app/cf_usage.json")
    try: J = json.loads(p.read_text(encoding="utf-8"))
    except Exception: J = {}
    first = (dt.datetime.strptime(since, "%Y-%m-%dT%H:00:00Z") + dt.timedelta(hours=8)).strftime("%Y-%m-%d")
    for d in sorted(W):
        if d >= today or d <= first: continue   # 今天還沒過完、查詢範圍第一天不完整 → 不記
        busy = sorted(((h, n) for (dd, h), n in HR.items() if dd == d), key=lambda z: -z[1])[:3]
        J[d] = {"worker": W[d], "errors": E.get(d, 0), "do": D.get(d), "top_hours": [f"{h:02d}時 {n:,}" for h, n in busy]}
    p.write_text(json.dumps(dict(sorted(J.items())), ensure_ascii=False, indent=1), encoding="utf-8")

    # 守門等級
    res = {}
    for k in ("worker", "do"):
        days = {d: (v.get(k) or 0) for d, v in J.items()}
        days[today] = (W if k == "worker" else D).get(today, 0)
        used, proj = project(days, today, p_start, p_end)
        res[k] = {"used": used, "proj": round(proj), "quota": QUOTA[k], "used_pct": round(used / QUOTA[k] * 100, 1), "proj_pct": round(proj / QUOTA[k] * 100, 1)}
    u = max(res[k]["used"] / QUOTA[k] for k in res); pr = max(res[k]["proj"] / QUOTA[k] for k in res)
    # 2026-12-04 使用者「即便超過100萬 也不會有問題 只是我要多付費而已」→「那就不用管 只要程式全部正常使用 不浪費即可」:
    #   守門只記錄、不動作 —— 等級一律 0(App / Worker 不放慢、不擋請求、不關 workers.dev),原本會到的等級記在 warn_level 給人看;超過額度照 Cloudflare 付費方案自動計費
    wlv = level_of(u, pr); lv = 0

    # 每種請求各幾次(中繼金鑰讀;只存統計,不存任何金鑰)
    top = {}
    K = (os.environ.get("PUSH_KEY") or "").strip()
    if K and lv < 3:
        for d in (today, (tw_now - dt.timedelta(days=1)).strftime("%Y-%m-%d")):
            try:
                r = urllib.request.urlopen(urllib.request.Request(WURL + f"?usage=get&d={d}", headers={"X-Push-Key": K, "User-Agent": "cf-guard/1"}), timeout=20)
                j = json.load(r); top[d] = {"tot": j.get("tot"), "top": (j.get("top") or [])[:60]}
            except Exception as e: top[d] = {"err": str(e)[:80]}

    # 等級 3:關掉 workers.dev 網址;降回來就打開(只有這支程式關的才打開)
    gp = Path("cf_guard.json")
    try: old = json.loads(gp.read_text(encoding="utf-8"))
    except Exception: old = {}
    sub = old.get("subdomain_off", False); act = ""
    su = f"https://api.cloudflare.com/client/v4/accounts/{A}/workers/scripts/{SCRIPT}/subdomain"
    try:
        if sub:   # 只記錄不動作:以前這支程式關掉的網址一律打開,不再關
            req(su, {"enabled": True}, "POST"); sub = False; act = "已重新打開 workers.dev 網址"
    except Exception as e: act = "切換 workers.dev 失敗:" + str(e)[:120]
    try: cur = (req(su).get("result") or {}).get("enabled")
    except Exception as e: cur = None; print("讀不到 workers.dev 狀態", str(e)[:120])

    # GitHub(使用者「Github額度 也不能超額」):公開庫 Actions 分鐘不計費;私人庫才有每月分鐘上限 → 這個庫變成私人就警告;
    #   儲存庫大小 GitHub 建議 < 1 GB(超過 5 GB 會被要求縮小)→ ≥ 800 MB 警告
    ghs = {}
    try:
        r = urllib.request.urlopen(urllib.request.Request("https://api.github.com/repos/" + os.environ.get("GITHUB_REPOSITORY", "redwinds542688-gif/Stock-database"),
              headers={"Authorization": "Bearer " + os.environ.get("GH_TOKEN", ""), "User-Agent": "cf-guard/1"} if os.environ.get("GH_TOKEN") else {"User-Agent": "cf-guard/1"}), timeout=20)
        j = json.load(r); mb = round((j.get("size") or 0) / 1024, 1)
        ghs = {"repo_mb": mb, "private": bool(j.get("private")),
               "warn": ("儲存庫變成私人:Actions 開始算分鐘數(每月有上限)" if j.get("private") else "") + (f" 儲存庫 {mb} MB ≥ 800 MB" if mb >= 800 else "")}
    except Exception as e: ghs = {"err": str(e)[:80]}

    G = {"at": tw_now.strftime("%Y-%m-%d %H:%M"), "month": today[:7], "period": [p_start, p_end, p_src], "level": lv, "warn_level": wlv,
         "rule": f"只記錄不動作(使用者 12/04「程式全部正常使用」;超過額度自動計費)。參考等級:推估 ≥{L1_PROJ:.0%} 或已用 ≥{L1_USED:.0%} → 1;已用 ≥{L2_USED:.0%} → 2;≥{L3_USED:.0%} → 3",
         "usage": res, "subdomain_off": sub, "subdomain_enabled_now": cur, "action": act, "top": top, "github": ghs}
    gp.write_text(json.dumps(G, ensure_ascii=False, indent=1), encoding="utf-8")

    mon = {}
    for d, v in J.items(): m = mon.setdefault(d[:7], [0, 0]); m[0] += v["worker"]; m[1] += v.get("do") or 0
    nm = {0: "正常", 1: "省用", 2: "緊縮", 3: "停用"}[lv]
    L = ["# Cloudflare 每天用量(台北日界,每小時自動更新)", "",
         "額度(Workers Paid,每月):Worker 請求 1,000 萬次;Durable Object 請求 100 萬次(超過 Worker 每 100 萬次 0.30 美元、DO 每 100 萬次 0.15 美元)", "",
         f"## 守門:只記錄(參考等級 {wlv},{G['at']} 更新;計費週期 {p_start}~{p_end} {p_src})",
         f"- Worker 已用 {res['worker']['used']:,}({res['worker']['used_pct']}%),推估月底 {res['worker']['proj']:,}({res['worker']['proj_pct']}%)",
         f"- DO 已用 {res['do']['used']:,}({res['do']['used_pct']}%),推估月底 {res['do']['proj']:,}({res['do']['proj_pct']}%)",
         f"- 規則:{G['rule']}" + (f";{act}" if act else ""),
         f"- GitHub:Stock-database {'私人' if ghs.get('private') else '公開'}庫(公開庫 Actions 分鐘不計費),大小 {ghs.get('repo_mb', '?')} MB(建議 < 1,000 MB)" + (f";⚠ {ghs['warn'].strip()}" if ghs.get("warn") else ""), "",
         "| 日期 | Worker 請求 | 錯誤 | Durable Object 請求 | 最忙的時段 |", "|---|---|---|---|---|"]
    for d, v in sorted(J.items(), reverse=True)[:60]:
        L.append(f"| {d} | {v['worker']:,} | {v['errors']:,} | {'' if v.get('do') is None else format(v['do'], ',')} | {'、'.join(v.get('top_hours') or [])} |")
    L += ["", "| 月份 | Worker 合計 | 用掉額度 | DO 合計 | 用掉額度 |", "|---|---|---|---|---|"]
    for m, (w, o) in sorted(mon.items(), reverse=True):
        L.append(f"| {m} | {w:,} | {w/1e7*100:.1f}% | {o:,} | {o/1e6*100:.1f}% |")
    Path("Cloudflare用量.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:9]))
    print(f"今天 {today} 到目前:Worker {W.get(today, 0):,}、DO {D.get(today, 0):,}")
    for d, v in top.items(): print(d, json.dumps(v, ensure_ascii=False)[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
