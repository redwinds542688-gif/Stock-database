"""2026-12-06 使用者「雲端 一般性資料 電腦也都要備份 還有判別式 電腦也要備份」:
把只在雲端的東西完整備份到電腦資料主庫 ~/data(只加 / 更新,不刪;data_archive.py 收盤後每天叫一次,也可手動跑):
  ① 判別式 + 程式 + 資料的 GitHub 完整歷史(所有分支、所有提交;~/bt 的複本 Stock-database 只有 depth 30)
       ~/data/git/<名稱>.git(git clone --mirror,之後每次 remote update)+ 每週一份 bundle ~/data/git/bundles/<名稱>_<日期>.bundle(單檔,可直接 git clone)
       名單:Stock-logic(判別式 judge.js / sim_day / rs_env / 鐵律 / 總表)、Stock-database(行情 / 工具 / 中繼 / 紀錄)
  ② Cloudflare R2 每日歸檔 day/<日期>/(通知 logs、雲端 1 分 K ybars、電腦心跳 pc_*、AI 檢討)→ ~/data/cloud/r2/(Worker ?r2=list / ?r2=get)
  ③ Cloudflare D1 所有資料表(成交 trades、通知 notes、擋單 blocked、延遲 lat …)→ ~/data/cloud/d1/<表>.json(Worker ?db=q&sql=,只能 SELECT)
  (Worker 公開的寬度 / 加權 / 內外盤每天已由 GitHub 排程存進 Stock-database worker_archive/,隨 ① 和 data_archive 一起備份)
②③ 要中繼金鑰:從中繼資料夾 bridge.env 的 PUSH_KEY 讀(只放在請求標頭,不印、不寫檔)。讀不到就跳過②③,①照做。
用法:python3 cloud_backup.py [--bundle](--bundle 立刻做一份 bundle,不等週六)"""
import datetime, json, os, subprocess, sys, urllib.parse, urllib.request

HOME = os.path.expanduser("~"); DATA = os.environ.get("BT_DATA", os.path.join(HOME, "data"))
BRIDGE = os.environ.get("BT_BRIDGE", "/mnt/c/Yuanta/bridge")
REPOS = {"Stock-logic": "https://github.com/redwinds542688-gif/Stock-logic.git",
         "Stock-database": "https://github.com/redwinds542688-gif/Stock-database.git"}


def tw(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))


def log(*a):
    s = tw().strftime("%F %T ") + "[雲端備份] " + " ".join(str(x) for x in a); print(s, flush=True)
    try:
        os.makedirs(os.path.join(HOME, "bt", "logs"), exist_ok=True)
        with open(os.path.join(HOME, "bt", "logs", "cloud_backup.log"), "a", encoding="utf-8") as f: f.write(s + "\n")
    except Exception: pass


def git_backup(bundle=False):
    g = os.path.join(DATA, "git"); os.makedirs(os.path.join(g, "bundles"), exist_ok=True); res = {}
    for nm, url in REPOS.items():
        m = os.path.join(g, nm + ".git")
        try:
            if not os.path.isdir(m): subprocess.run(["git", "clone", "-q", "--mirror", url, m], check=True, timeout=3600)
            else: subprocess.run(["git", "-C", m, "remote", "update"], check=True, timeout=3600, capture_output=True)   # 不 prune:遠端刪掉的分支電腦照留
            nb = subprocess.run(["git", "-C", m, "for-each-ref", "--format=x"], capture_output=True, text=True).stdout.count("x")
            nc = subprocess.run(["git", "-C", m, "rev-list", "--all", "--count"], capture_output=True, text=True).stdout.strip()
            res[nm] = f"{nb} 個分支 / 標籤、{nc} 個提交"
            if bundle or tw().weekday() == 5:
                b = os.path.join(g, "bundles", f"{nm}_{tw():%Y%m%d}.bundle")
                if not os.path.exists(b): subprocess.run(["git", "-C", m, "bundle", "create", "-q", b, "--all"], check=True, timeout=3600); res[nm] += f"、bundle {os.path.getsize(b) // 1048576} MB"
        except Exception as e: res[nm] = "失敗 " + repr(e)[:120]
    return res


def push_key():
    for f in (os.path.join(BRIDGE, "bridge.env"),):
        try:
            for l in open(f, encoding="utf-8", errors="ignore"):
                k, _, v = l.strip().partition("=")
                if k.strip() == "PUSH_KEY" and v.strip(): return v.strip().strip('"').strip("'")
        except Exception: pass
    return None


def worker_url():
    try:
        for l in open(os.path.join(BRIDGE, "bridge.env"), encoding="utf-8", errors="ignore"):
            k, _, v = l.strip().partition("=")
            if k.strip() == "WORKER_URL" and v.strip(): return v.strip().strip('"').strip("'").rstrip("/")
    except Exception: pass
    return "https://twse-proxy.redwinds542688.workers.dev"


def wget(W, key, q, raw=False):
    r = urllib.request.urlopen(urllib.request.Request(f"{W}/?{q}", headers={"X-Push-Key": key, "User-Agent": "cloud-backup/1"}), timeout=120).read()
    return r if raw else json.loads(r.decode("utf-8"))


def keep_write(f, b):
    """只加 / 更新;新的比舊的小 → 舊的不動(雲端過期清掉不能蓋掉電腦的)"""
    if os.path.exists(f) and os.path.getsize(f) > len(b): return 0
    if os.path.exists(f) and open(f, "rb").read() == b: return 0
    os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "wb").write(b); return 1


def r2_backup(W, key):
    n = t = 0; seen = set()
    for p in ("day/",):
        L = wget(W, key, "r2=list&p=" + urllib.parse.quote(p))
        objs = L.get("objects") or []
        if L.get("n", 0) >= 500:   # 一次最多 500:再照日期分頁
            objs = []
            d = datetime.date(2026, 10, 1)
            while d <= tw().date():
                objs += wget(W, key, "r2=list&p=" + urllib.parse.quote(f"day/{d:%Y-%m-%d}/")).get("objects") or []; d += datetime.timedelta(days=1)
        for o in objs:
            k = o["k"]
            if k in seen: continue
            seen.add(k); t += 1
            f = os.path.join(DATA, "cloud", "r2", *k.split("/"))
            if os.path.exists(f) and os.path.getsize(f) >= int(o.get("size") or 0): continue
            n += keep_write(f, wget(W, key, "r2=get&p=" + urllib.parse.quote(k), raw=True))
    return f"{t} 個檔(新存 / 更新 {n})"


def d1_backup(W, key):
    tabs = [r["name"] for r in wget(W, key, "db=q&sql=" + urllib.parse.quote("select name from sqlite_master where type='table' and name not like 'sqlite_%' and name not like '_cf_%'")).get("rows") or []]
    res = []
    for t in tabs:
        rows, off = [], 0
        while True:
            try: j = wget(W, key, "db=q&sql=" + urllib.parse.quote(f"select * from {t} limit 2000 offset {off}"))
            except Exception as e: j = {"error": repr(e)[:80]}
            if j.get("error"): res.append(f"{t} 失敗"); rows = None; break
            rows += j.get("rows") or []
            if len(j.get("rows") or []) < 2000: break
            off += 2000
        if rows is None: continue
        keep_write(os.path.join(DATA, "cloud", "d1", f"{t}.json"), json.dumps(rows, ensure_ascii=False).encode("utf-8"))
        res.append(f"{t} {len(rows)}")
    return "、".join(res) or "沒有資料表"


def main(bundle=False):
    out = {"git": git_backup(bundle)}
    key = push_key()
    if not key: out["cloudflare"] = "中繼 bridge.env 沒有 PUSH_KEY → R2 / D1 跳過"
    else:
        W = worker_url()
        for nm, fn in (("R2", r2_backup), ("D1", d1_backup)):
            try: out[nm] = fn(W, key)
            except Exception as e: out[nm] = "失敗 " + repr(e)[:120]
    for k, v in out.items(): log(k, v)
    try:
        os.makedirs(os.path.join(DATA, "cloud"), exist_ok=True)
        json.dump({"at": tw().strftime("%F %T"), **out}, open(os.path.join(DATA, "cloud", "LAST.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception: pass
    return out


if __name__ == "__main__":
    main("--bundle" in sys.argv)
