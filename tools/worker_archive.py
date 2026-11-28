"""2026-11-29 使用者「回測需要的所有材料 都有備份到電腦嗎 還有沒有遺漏什麼」:盤點發現 Worker(Cloudflare)上的資料會過期
(10/21 的寬度已經查不到,11/02 起還在)→ 每天把公開查得到的存進 Stock-database worker_archive/(GitHub + 電腦資料主庫 ~/data/github 都有):
  breadth/<日期>.json  ?breadth=<日期>:每分鐘寬度 br / 名單平均 av(元大版蓋證交所版)—— 回測 BRSRC=twse、phone_sim_cmp --live 會用
  ixbars/<日期>.json   ?ixbars=<日期>:加權每分鐘收盤(⑧ 備援)
  iobars/<日期>.json   ?iobars=<日期>:每分鐘內外盤量(11/30 起)
只存有內容的;已存的檔內容比較少才更新(不會用空的蓋掉)。用法:python tools/worker_archive.py [日期 ...](不給 = kline_futures/TXF 有的全部日子)"""
import csv, glob, json, os, sys, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = os.path.join(ROOT, "worker_archive")
W = "https://twse-proxy.redwinds542688.workers.dev"


def get(q):
    return json.loads(urllib.request.urlopen(urllib.request.Request(f"{W}/?{q}", headers={"User-Agent": "worker-archive/1"}), timeout=30).read().decode("utf-8"))


def size(j, k): return sum(len(j.get(x) or {}) for x in k) if isinstance(j, dict) else 0


def save(kind, d, j, keys):
    n = size(j, keys)
    if not n: return 0
    f = os.path.join(OUT, kind, f"{d}.json")
    if os.path.exists(f):
        try:
            if size(json.load(open(f, encoding="utf-8")), keys) >= n: return 0
        except Exception: pass
    os.makedirs(os.path.dirname(f), exist_ok=True); json.dump(j, open(f, "w", encoding="utf-8"), ensure_ascii=False); return n


def main(days):
    tot = 0
    for d in days:
        for kind, q, keys in (("breadth", f"breadth={d}", ("br", "av")), ("ixbars", f"ixbars={d}", ("m",)), ("iobars", f"iobars={d}", ("rows", "bars", "m", "data"))):
            try: n = save(kind, d, get(q), keys)
            except Exception as e: print(d, kind, "抓不到", repr(e)[:80]); n = 0
            if n: print(d, kind, n); tot += 1
            time.sleep(0.3)
    print("新存 / 更新", tot, "個檔")


if __name__ == "__main__":
    ds = sys.argv[1:]
    if not ds:
        s = set()
        for f in glob.glob(os.path.join(ROOT, "kline_futures", "TXF", "*.csv")): s |= {r["date"] for r in csv.DictReader(open(f, encoding="utf-8"))}
        ds = sorted(s)
    main(ds)
