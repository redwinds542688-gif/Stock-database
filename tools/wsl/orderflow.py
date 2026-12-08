"""2026-12-08 使用者「先收資料」(唯一判別式「勢」要看買賣盤):電腦逐筆 ticks_yuanta/<日>.csv → 每檔每分鐘買賣盤 → Stock-database orderflow/<日>.jsonl.gz
只讀資料、不碰中繼 / 引擎 / 下單。data_archive.py 收盤後(14:30 後)叫一次;沒做過的日子一起補(逐筆 10/30 起就有)。

逐筆來源(中繼 2026-10-30 起):code,time(HH:MM:SS.mmm),sn,price,vol,flag(元大 InOutFlag),bid,ask(成交當下最佳一檔委買 / 委賣價)
輸出 orderflow/<日>.jsonl.gz:第 1 行 {"d":日,"cols":[…],"note":…};之後每檔一行 {"c":代號,"m":[[每分鐘一列]…]}
  cols:hm, buy, sell, mid, f0, f1, f2, f3, n, o, h, l, c, bid, ask
  buy  = 外盤量(成交價 ≥ 當下委賣價;沒有委賣 = 漲停鎖 → 算外盤)= 主動買
  sell = 內盤量(成交價 ≤ 當下委買價;沒有委買 = 跌停鎖 → 算內盤)= 主動賣
  mid  = 無法歸類(成交價在買賣價中間、或兩邊都沒有)
  f0~f3 = 元大 InOutFlag 0~3 各自的量(原值,另一種內外盤判法,對照用)
  n = 筆數;o/h/l/c = 這分鐘成交價;bid/ask = 這分鐘最後一筆的委買 / 委賣價(≈ 分鐘結束時最佳一檔)
  量 = 逐筆 DealVol 原值(個股 = 張)
手動:python3 orderflow.py [日期 …](不給 = 補全部沒做過的)"""
import csv, datetime, glob, gzip, json, os, subprocess, sys, time

HOME = os.path.expanduser("~")
SD = os.environ.get("BT_SD", os.path.join(HOME, "bt", "Stock-database"))
TICK_DIRS = [os.environ.get("BT_TICKS", os.path.join(HOME, "data", "bridge", "ticks_yuanta")),
             os.path.join(os.environ.get("BT_BRIDGE", "/mnt/c/Yuanta/bridge"), "ticks_yuanta")]
COLS = ["hm", "buy", "sell", "mid", "f0", "f1", "f2", "f3", "n", "o", "h", "l", "c", "bid", "ask"]


def tw(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))


def log(*a):
    s = tw().strftime("%F %T ") + "[買賣盤] " + " ".join(str(x) for x in a); print(s, flush=True)
    try:
        os.makedirs(os.path.join(HOME, "bt", "logs"), exist_ok=True)
        with open(os.path.join(HOME, "bt", "logs", "data_archive.log"), "a", encoding="utf-8") as f: f.write(s + "\n")
    except Exception: pass


def side(px, bid, ask):
    """1 = 外盤(主動買)、-1 = 內盤(主動賣)、0 = 無法歸類(和中繼 tf_add 同一套)"""
    if ask <= 0 < bid: return 1
    if bid <= 0 < ask: return -1
    if ask > 0 and px >= ask - 1e-9: return 1
    if bid > 0 and px <= bid + 1e-9: return -1
    return 0


def build(path):
    """逐筆 csv → {代號: {hm: [buy, sell, mid, f0, f1, f2, f3, n, o, h, l, c, bid, ask]}}(同代號同序號只算一次)"""
    A, seen = {}, set()
    with open(path, encoding="utf-8", errors="replace") as fh:
        for x in csv.reader(fh):
            if len(x) < 8 or x[0] == "code": continue
            try:
                code, hm, sn, px, v, fl, bid, ask = x[0], x[1][:5], x[2], float(x[3]), int(float(x[4])), int(x[5]), float(x[6]), float(x[7])
            except Exception: continue
            if not ("09:00" <= hm <= "13:30") or px <= 0 or v <= 0: continue
            k = (code, sn)
            if k in seen: continue
            seen.add(k)
            r = A.setdefault(code, {}).get(hm)
            if r is None: r = A[code][hm] = [0, 0, 0, 0, 0, 0, 0, 0, px, px, px, px, bid, ask]
            s = side(px, bid, ask); r[0 if s > 0 else 1 if s < 0 else 2] += v
            if 0 <= fl <= 3: r[3 + fl] += v
            r[7] += 1; r[9] = max(r[9], px); r[10] = min(r[10], px); r[11] = px; r[12] = bid; r[13] = ask
    return A


def write(day, A, out):
    os.makedirs(os.path.dirname(out), exist_ok=True); tmp = out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        f.write(json.dumps({"d": day, "cols": COLS, "src": "中繼逐筆 ticks_yuanta(成交當下最佳一檔判內外盤)",
                            "note": "buy=外盤 主動買、sell=內盤 主動賣、mid=無法歸類;f0~f3=元大 InOutFlag 0~3 的量;量=張"}, ensure_ascii=False) + "\n")
        for c in sorted(A):
            f.write(json.dumps({"c": c, "m": [[hm] + A[c][hm] for hm in sorted(A[c])]}, separators=(",", ":")) + "\n")
    os.replace(tmp, out)


def tick_file(day):
    for d in TICK_DIRS:
        p = os.path.join(d, f"{day}.csv")
        if os.path.exists(p) and os.path.getsize(p) > 100: return p
    return None


def days_todo(force=()):
    have = {os.path.basename(p)[:10] for p in glob.glob(os.path.join(SD, "orderflow", "????-??-??.jsonl.gz"))}
    n = tw(); today = n.strftime("%Y-%m-%d"); ds = set()
    for d in TICK_DIRS: ds |= {os.path.basename(p)[:10] for p in glob.glob(os.path.join(d, "????-??-??.csv"))}
    ds = {d for d in ds if d < today or n.strftime("%H:%M") >= "14:00"}   # 今天收盤後才做(逐筆檔收工前還在寫)
    return sorted(set(force) | (ds - have))


def main(argv=()):
    todo = days_todo([a for a in argv if len(a) == 10])
    if not todo: return 0
    done = []
    for day in todo:
        p = tick_file(day)
        if not p: log(day, "沒有逐筆檔,跳過"); continue
        t0 = time.time()
        try:
            A = build(p); out = os.path.join(SD, "orderflow", f"{day}.jsonl.gz"); write(day, A, out); done.append(day)
            log(f"{day} {len(A)} 檔 → orderflow/{day}.jsonl.gz {os.path.getsize(out) / 2**20:.1f} MB({time.time() - t0:.0f} 秒)")
        except Exception as e: log(day, "做不出來", repr(e)[:120])
    if not done: return 0
    subprocess.run(["git", "-C", SD, "add", "orderflow"], capture_output=True)
    subprocess.run(["git", "-C", SD, "commit", "-q", "-m", f"買賣盤資料 orderflow:{done[0]}" + (f" ~ {done[-1]}(共 {len(done)} 天)" if len(done) > 1 else "")], capture_output=True)
    for i in range(4):
        if subprocess.run(["git", "-C", SD, "pull", "-q", "--rebase", "--autostash"]).returncode == 0 and subprocess.run(["git", "-C", SD, "push", "-q"]).returncode == 0:
            log(f"推上 Stock-database orderflow/:{len(done)} 天"); break
        time.sleep(10 * (i + 1))
    else: log("推不上去(下次再推)")
    return len(done)


if __name__ == "__main__":
    main(sys.argv[1:])
