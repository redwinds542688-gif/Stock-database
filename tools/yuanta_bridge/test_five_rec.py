"""2026-12-25 使用者「改 補齊資料」:五檔快照記錄。python3 test_five_rec.py"""
import sys, os, tempfile, time, threading
HERE_ = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE_)
import yuanta_bridge as YB
d = tempfile.mkdtemp(); YB.CFG["FIVE_DIR"] = d; day = "2026-12-28"
b = YB.Bridge.__new__(YB.Bridge); b.tick_lock = threading.Lock(); b.five = {}
raw = {"StkCode": "2330"}
for i in range(1, 6): raw[f"BuyPrice{i}"] = 1000 - i; raw[f"BuyQty{i}"] = 10 * i; raw[f"SellPrice{i}"] = 1000 + i; raw[f"SellQty{i}"] = 5 * i
b.five["2330"] = {"at": time.time(), "raw": raw}; b.five_rec("2330")
b.five["9999"] = {"at": time.time(), "raw": {"StkCode": "9999", "Foo": 1}}; b.five_rec("9999")   # 解析不到 → 原樣
b.flush_five(day)
rows = open(os.path.join(d, f"{day}.csv")).read().strip().split("\n")
assert rows[0].startswith("code,time,b1,bq1"), rows[0]
v = rows[1].split(","); assert v[0] == "2330" and v[2:6] == ["999", "10", "998", "20"] and v[12:14] == ["1001", "5"], v
assert '"code": "9999"' in open(os.path.join(d, f"{day}_raw.jsonl"), encoding="utf-8").read()
b.flush_five(day); assert len(open(os.path.join(d, f"{day}.csv")).read().strip().split("\n")) == 2   # 沒新資料不重寫
print("五檔快照記錄 OK")
