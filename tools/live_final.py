"""2027-01-02 11:20 使用者「改」(即時成績):收盤後把當天盤中即時跑出來的虛擬 A / B / C 存進 app/live_final.json,存好就不再改。
   和 app/log_backfill*.json 不同:那份每次改規則會整段重寫(回測),這份是當天真的跑出來的成績。
   資料 = 電腦引擎推到雲端的 ?vimp(A)/ ?vssm(B)/ ?vmix(C)。金鑰 YT_PUSH_KEY 只從環境變數讀,不印出來。
   只收「最後更新時間在當天 13:46 以前」的(收盤後才更新 = 可能是新規則重算,不收)。已經有的日子一律不動。
   用法:python tools/live_final.py [日期 …](不給 = 最近 10 天裡還沒存的)"""
import datetime, json, os, sys, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "app", "live_final.json")
URL = "https://twse-proxy.redwinds542688.workers.dev/"
SRC = {"A": "vimp", "B": "vssm", "C": "vmix", "F": "vmxf", "G": "vmxg"}   # F = 2027-01-02 虛擬F(13:26 算一次)
CUT = "13:46"
KEEP = ("t", "title", "body", "kind", "vnet", "why", "typ")


def summ(bt, at):
    """bt = 出場卡 → 當天摘要 + 明細;有現價 0 的 = 資料壞掉,標 bad(不算進累計)"""
    bt = [b for b in bt or [] if b.get("vnet") is not None]
    v = [float(b["vnet"]) for b in bt]
    r = {"net": round(sum(v)), "n": len(v), "w": sum(x > 0 for x in v), "gp": round(sum(x for x in v if x > 0)), "gl": round(-sum(x for x in v if x < 0)), "at": at}
    if any("現價 0 " in str(b.get("body", "")) for b in bt): r["bad"] = "資料缺口"
    r["bt"] = [{k: b[k] for k in KEEP if b.get(k) is not None} for b in bt]
    return r


def ok_at(d, at):
    return at[:10] == d and "09:00" <= at[11:16] <= CUT


def add(db, k, d, bt, at):
    """已經有的不動;時間不對的不收。回 True = 有加"""
    if d in db.setdefault(k, {}) or not ok_at(d, at): return False
    db[k][d] = summ(bt, at); return True


def load():
    try: return json.load(open(OUT, encoding="utf-8"))
    except FileNotFoundError: return {k: {} for k in SRC}


def save(db):
    for k in db: db[k] = {d: db[k][d] for d in sorted(db[k])}
    tmp = OUT + ".tmp"; json.dump(db, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":")); os.replace(tmp, OUT)


def hist_f(d, log, bt, k="f"):
    """虛擬F 沒有收盤排程 → 收盤那份直接當紀錄寫進 app/log_backfill_f.json / bt_fill_f.json(已經有的日子不動)"""
    for fn, rows in (("log_backfill_" + k, log), ("bt_fill_" + k, bt)):
        p = os.path.join(os.path.dirname(OUT), fn + ".json")
        try: j = json.load(open(p, encoding="utf-8"))
        except FileNotFoundError: j = {}
        if d in j: continue
        j[d] = rows; json.dump({k: j[k] for k in sorted(j)}, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


def main(args):
    key = os.environ.get("YT_PUSH_KEY", "")
    if not key: print("沒有 YT_PUSH_KEY"); return 1
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=8); today = now.strftime("%Y-%m-%d")
    days = args or [(now - datetime.timedelta(days=i)).strftime("%Y-%m-%d") for i in range(10)]
    days = sorted(d for d in days if datetime.date.fromisoformat(d).weekday() < 5 and (d < today or now.strftime("%H:%M") > CUT))
    db = load(); ch = 0; err = 0
    for d in days:
        for k, q in SRC.items():
            if d in db.get(k, {}): continue
            try:
                rq = urllib.request.Request(f"{URL}?{q}={d}", headers={"X-Push-Key": key, "User-Agent": "live-final/1"})
                j = json.loads(urllib.request.urlopen(rq, timeout=30).read().decode("utf-8"))
            except Exception as e: print(d, k, "讀不到", type(e).__name__); err = 1; continue
            if not j.get("has"): print(d, k, "雲端沒有"); continue
            at = (datetime.datetime.utcfromtimestamp((j.get("at") or 0) / 1000) + datetime.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")
            r = add(db, k, d, j.get("bt"), at); ch |= r
            if r and k in ("F", "G"): hist_f(d, j.get("log") or [], j.get("bt") or [], k.lower())
            print(d, k, "存好" if r else f"不收(最後更新 {at})", db[k].get(d, {}).get("net"))
    if ch: save(db)
    return err


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
