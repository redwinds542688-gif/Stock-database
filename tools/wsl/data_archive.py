"""2026-11-28 判別式任務 #37(使用者「所有股票資料都要存在電腦 資料是回測的重要依據」「台指期 個股都一樣要存在電腦裡」):
電腦 = 資料主庫(永久、不刪),GitHub / Cloudflare = 備援 / 手機用。自動接單(bt_jobd)每 5 分鐘叫一次(開盤中不叫),全部都是「只加 / 更新,不刪」:

  ~/data/github/   Stock-database 全部檔案(不含 .git):個股 1 分 K(kline_yuanta / kline_cloud / kline)、台指期 kline_futures、加權 / 大盤量 kline_index、
                   內外盤 kline_inout、名單 pool*.json …(GitHub 以後就算搬走舊資料,電腦這份還在)
  ~/data/stock-logic/  回測程式庫(不含 .git):凍結資料 data_frozen/d25、寬度 breadth_src、名單 cache(universe / pool)、總表 table(2026-11-29 加)
  ~/data/bridge/   中繼資料夾 C:\\Yuanta\\bridge 的行情與紀錄:個股 1 分 K(kline_yuanta、bars_yuanta、擴大範圍 kline_yuanta_wide)、逐筆 ticks_yuanta、
                   日 K kline_daily_yuanta、台指期 kline_futures/TXF、TXF_src、大盤量 kline_mktvol、
                   engine_data(加權 ix / ix_live、寬度、名單平均、元大參考價 ref_、名單 codes_、引擎 live / blocked / verdict / engine_state …)、成交 fills
  ~/data/daily/<日期>/  每天收盤後一次:沒有日期的檔(寬度 breadth.json、名單 pool_today.json、elig …)當天的快照
  ~/data/check/<日期>.txt  每天一次:電腦(中繼 kline_yuanta)vs GitHub 同一天個股 1 分 K 比對
  每天 14:30 後一次(假日也做):cloud_backup.py —— GitHub 完整歷史(判別式 Stock-logic + Stock-database,所有分支)、Cloudflare R2 每日歸檔、D1 資料表 → ~/data/git、~/data/cloud
  每週六:中繼才有的資料(擴大範圍 1 分 K、逐筆、日 K、台指期、大盤量)那一週的檔打包 → GitHub Release「data-<年>-W<週>」當備援;
          硬碟空間(~/data、C:)寫進 Stock-database data_report.md
檔案變小(被截斷 / 壞掉)不直接蓋:舊的先另存 <檔名>.<時間>.old。金鑰檔(bridge.env、*.key、win_keys 產生的)不複製。
手動跑:python3 ~/bt/Stock-database/tools/wsl/data_archive.py [--force-weekly]"""
import csv, datetime, glob, json, os, shutil, subprocess, sys, tarfile, time

HOME = os.path.expanduser("~"); DATA = os.environ.get("BT_DATA", os.path.join(HOME, "data"))
SD = os.path.join(HOME, "bt", "Stock-database"); BRIDGE = os.environ.get("BT_BRIDGE", "/mnt/c/Yuanta/bridge")
BR_DIRS = ("kline_yuanta", "bars_yuanta", "kline_yuanta_wide", "ticks_yuanta", "kline_daily_yuanta", "kline_mktvol",
           "kline_futures", "engine_data", "fills")
WEEKLY_DIRS = ("kline_yuanta_wide", "ticks_yuanta", "kline_daily_yuanta", "kline_futures", "kline_mktvol", "bars_yuanta")   # GitHub 上沒有的才備援
SKIP = (".tmp", ".lock", ".env", ".key", ".pem", ".pfx")
STATE = os.path.join(DATA, ".archive_state.json")


def tw(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))


def log(*a):
    s = tw().strftime("%F %T ") + "[資料主庫] " + " ".join(str(x) for x in a); print(s, flush=True)
    try:
        os.makedirs(os.path.join(HOME, "bt", "logs"), exist_ok=True)
        with open(os.path.join(HOME, "bt", "logs", "data_archive.log"), "a", encoding="utf-8") as f: f.write(s + "\n")
    except Exception: pass


def st_load():
    try: return json.load(open(STATE, encoding="utf-8"))
    except Exception: return {}


def st_save(s):
    os.makedirs(DATA, exist_ok=True); json.dump(s, open(STATE, "w", encoding="utf-8"), ensure_ascii=False)


def mirror(src, dst, skip_dirs=()):
    """src → dst 只加 / 更新、不刪;變小的檔先把舊的另存 .old"""
    n = 0
    if not os.path.isdir(src): return 0
    for root, ds, fs in os.walk(src):
        ds[:] = [d for d in ds if d not in skip_dirs and not d.startswith(".")]
        for f in fs:
            if f.endswith(SKIP) or f.startswith("."): continue
            a = os.path.join(root, f); b = os.path.join(dst, os.path.relpath(a, src))
            try:
                sa = os.stat(a)
                if os.path.exists(b):
                    sb = os.stat(b)
                    if sb.st_size == sa.st_size and sb.st_mtime >= sa.st_mtime: continue
                    if sa.st_size < sb.st_size: shutil.copy2(b, f"{b}.{tw():%Y%m%d%H%M}.old")   # 變小:舊的留著
                os.makedirs(os.path.dirname(b), exist_ok=True); shutil.copy2(a, b); n += 1
            except Exception as e: log("複製失敗", a, repr(e)[:80])
    return n


def daily_snapshot(day):
    """沒有日期的檔(會被每天覆蓋)→ ~/data/daily/<日期>/"""
    out = os.path.join(DATA, "daily", day); os.makedirs(out, exist_ok=True); n = 0
    for pat in (os.path.join(BRIDGE, "engine_data", "*.json"), os.path.join(BRIDGE, "*.json"), os.path.join(SD, "pool*.json")):
        for f in glob.glob(pat):
            nm = os.path.basename(f)
            if any(ch.isdigit() for ch in nm.split(".")[0][-10:]) and "20" in nm: continue   # 已經帶日期的不用快照
            try: shutil.copy2(f, os.path.join(out, nm)); n += 1
            except Exception as e: log("快照失敗", nm, repr(e)[:80])
    return n


def bars_of_bridge(day):
    """中繼 kline_yuanta/<日期>.csv → {代號: (根數, 最後收盤, 總量)}"""
    f = os.path.join(BRIDGE, "kline_yuanta", f"{day}.csv"); m = {}
    if not os.path.exists(f): return m
    for r in csv.DictReader(open(f, encoding="utf-8")):
        c = r.get("code"); x = m.setdefault(c, [0, 0.0, 0.0]); x[0] += 1; x[1] = float(r.get("close") or 0); x[2] += float(r.get("volume") or 0)
    return m


def bars_of_github(day, codes):
    y, w, _ = datetime.date.fromisoformat(day).isocalendar(); m = {}
    for c in codes:
        f = os.path.join(SD, "kline_yuanta", c, f"{y}-W{w:02d}.csv")
        if not os.path.exists(f): continue
        x = [0, 0.0, 0.0]
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if r.get("date") == day: x[0] += 1; x[1] = float(r.get("close") or 0); x[2] += float(r.get("volume") or 0)
        if x[0]: m[c] = x
    return m


def daily_check(day):
    """③ 電腦(中繼存的元大 1 分 K)vs GitHub 同一天:根數、最後收盤、總量"""
    a = bars_of_bridge(day)
    if not a: return None
    b = bars_of_github(day, list(a)); both = sorted(set(a) & set(b)); bad = []
    for c in both:
        x, y = a[c], b[c]
        if x[0] != y[0] or abs(x[1] - y[1]) > 1e-6 or (y[2] and abs(x[2] - y[2]) / max(y[2], 1) > 0.01): bad.append(f"{c} 電腦 {x[0]}根 收{x[1]} 量{x[2]:.0f} / GitHub {y[0]}根 收{y[1]} 量{y[2]:.0f}")
    txt = f"{day} 個股 1 分 K 電腦 {len(a)} 檔、GitHub {len(b)} 檔、兩邊都有 {len(both)} 檔、不一致 {len(bad)} 檔\n" + "\n".join(bad[:50])
    os.makedirs(os.path.join(DATA, "check"), exist_ok=True); open(os.path.join(DATA, "check", f"{day}.txt"), "w", encoding="utf-8").write(txt + "\n")
    log(txt.splitlines()[0]); return txt


def disk_report():
    def du(p):
        try: return int(subprocess.run(["du", "-sk", p], capture_output=True, text=True).stdout.split()[0]) // 1024
        except Exception: return -1
    def free(p):
        try: s = shutil.disk_usage(p); return s.free // 2**30, s.total // 2**30
        except Exception: return -1, -1
    f1, t1 = free(DATA); f2, t2 = free("/mnt/c")
    return f"資料主庫 ~/data {du(DATA):,} MB(WSL 磁碟剩 {f1} / {t1} GB);C: 剩 {f2} / {t2} GB"


def weekly_backup(force=False):
    """④ 每週六:中繼才有的資料,這一週有變動的檔 → GitHub Release data-<年>-W<週>(gh CLI);硬碟空間寫 data_report.md"""
    n = tw(); y, w, _ = (n.date() - datetime.timedelta(days=1)).isocalendar(); tag = f"data-{y}-W{w:02d}"; st = st_load()
    if not force and (n.weekday() != 5 or st.get("weekly") == tag): return
    since = time.time() - 8 * 86400; files = []
    for d in WEEKLY_DIRS:
        for root, _, fs in os.walk(os.path.join(DATA, "bridge", d)):
            files += [os.path.join(root, f) for f in fs if not f.endswith(".old") and os.path.getmtime(os.path.join(root, f)) >= since]
    ok = True
    if files:
        tgz = os.path.join(DATA, "backup", f"{tag}.tar.gz"); os.makedirs(os.path.dirname(tgz), exist_ok=True)
        with tarfile.open(tgz, "w:gz") as t:
            for f in files: t.add(f, arcname=os.path.relpath(f, os.path.join(DATA, "bridge")))
        mb = os.path.getsize(tgz) / 2**20; parts = [tgz]
        if mb > 1900:   # Release 一個檔上限 2 GB → 切
            subprocess.run(["split", "-b", "1900m", tgz, tgz + ".part"], check=False); parts = sorted(glob.glob(tgz + ".part*"))
        r = subprocess.run(["gh", "release", "view", tag, "-R", "redwinds542688-gif/Stock-database"], capture_output=True)
        if r.returncode: subprocess.run(["gh", "release", "create", tag, "-R", "redwinds542688-gif/Stock-database", "-t", tag, "-n", "電腦資料主庫每週備援(中繼才有的:擴大範圍 1 分 K / 逐筆 / 日 K / 台指期 / 大盤量)"], capture_output=True)
        r = subprocess.run(["gh", "release", "upload", tag, *parts, "--clobber", "-R", "redwinds542688-gif/Stock-database"], capture_output=True, text=True)
        ok = r.returncode == 0; log(f"每週備援 {tag}:{len(files)} 個檔、{mb:.0f} MB → GitHub Release {'OK' if ok else '失敗 ' + (r.stderr or '')[:120]}")
    rep = f"{n:%F %T} {disk_report()};每週備援 {tag} {len(files)} 個檔 {'OK' if ok else '失敗'}"
    try:
        p = os.path.join(SD, "data_report.md")
        old = open(p, encoding="utf-8").read() if os.path.exists(p) else "# 電腦資料主庫 每週回報(判別式任務 #37)\n\n"
        open(p, "w", encoding="utf-8").write(old.rstrip("\n") + "\n- " + rep + "\n")
        subprocess.run(["git", "-C", SD, "add", "data_report.md"]); subprocess.run(["git", "-C", SD, "commit", "-q", "-m", f"電腦資料主庫 每週回報 {tag}"])
        for i in range(3):
            if subprocess.run(["git", "-C", SD, "pull", "-q", "--rebase", "--autostash"]).returncode == 0 and subprocess.run(["git", "-C", SD, "push", "-q"]).returncode == 0: break
            time.sleep(10)
    except Exception as e: log("每週回報推不上去", repr(e)[:80])
    st["weekly"] = tag; st_save(st)   # 一週只試一次(失敗寫在 data_report.md,不每 5 分鐘重推);要重來:--force-weekly


def main(force_weekly=False):
    t0 = time.time(); n1 = mirror(SD, os.path.join(DATA, "github"), skip_dirs=(".git", "node_modules", "__pycache__"))
    n1 += mirror(os.path.join(HOME, "bt", "stock-logic"), os.path.join(DATA, "stock-logic"), skip_dirs=(".git", "__pycache__", "_kline", "out"))   # 2026-11-29 回測程式 + 凍結資料 d25 + 寬度 breadth_src + 名單 cache + 總表
    n2 = 0
    for d in BR_DIRS: n2 += mirror(os.path.join(BRIDGE, d), os.path.join(DATA, "bridge", d))
    if n1 or n2: log(f"GitHub 那份 {n1} 個檔、中繼資料夾 {n2} 個檔 → ~/data({time.time() - t0:.0f} 秒)")
    n = tw(); day = n.strftime("%Y-%m-%d"); st = st_load()
    if n.weekday() < 5 and n.strftime("%H:%M") >= "14:30" and st.get("daily") != day:   # 收盤後一次:快照 + 比對
        k = daily_snapshot(day); daily_check(day); st["daily"] = day; st_save(st); log(f"{day} 快照 {k} 個檔")
    if n.strftime("%H:%M") >= "14:30" and st.get("cloud") != day:   # 2026-12-06 使用者「雲端 一般性資料 電腦也都要備份 還有判別式 電腦也要備份」:每天一次(假日也做)
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import cloud_backup
            cloud_backup.main(); st = st_load(); st["cloud"] = day; st_save(st)
        except Exception as e: log("雲端備份失敗", repr(e)[:120])
    if n.strftime("%H:%M") >= "14:30" or n.weekday() >= 5:   # 2026-12-08 使用者「先收資料」:逐筆 → 每分鐘買賣盤 orderflow/(沒做過的日子都補,做過的不重做)
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import orderflow
            orderflow.main()
        except Exception as e: log("買賣盤彙整失敗", repr(e)[:120])
        # 2026-12-17 18:4x 使用者「(唯一判別式 v1 影子)這個不用了」:停跑;舊的 reports/唯一_影子_<日>.json 保留,unique_shadow.py 留著不刪
        # try:   # 2026-12-08 唯一判別式 v1 影子試跑(只記錄、不下單):reports/唯一_影子_<日>.json
        #     import unique_shadow
        #     unique_shadow.main()
        # except Exception as e: log("唯一影子失敗", repr(e)[:120])
    weekly_backup(force_weekly)


if __name__ == "__main__":
    main("--force-weekly" in sys.argv)
