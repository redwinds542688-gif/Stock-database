"""2026-12-24 使用者「現在收盤了 開始進行改造」:中繼盤中重開不可以把今天已存的 1 分 K / 加權蓋掉。python3 test_restart_keep.py"""
import sys, os, tempfile, json
from pathlib import Path
HERE_ = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE_)
import yuanta_bridge as YB
d = tempfile.mkdtemp(); YB.CFG["BARS_DIR"] = d; day = "2026-12-24"
open(os.path.join(d, f"{day}.csv"), "w").write("code,date,time,open,high,low,close,volume\n2330,%s,09:00,10.0,11.0,9.0,10.5,1000\n2330,%s,11:15,12.0,12.0,12.0,12.0,2000\n" % (day, day))
b = YB.Bridge.__new__(YB.Bridge)   # 剛重開:記憶體是空的
b.local_put(day, "12:20", {"2330": (13.0, 13.5, 12.5, 13.2, 3000)})
assert b.local_write(day)
rows = open(os.path.join(d, f"{day}.csv")).read().strip().split("\n")[1:]
assert [r.split(",")[2] for r in rows] == ["09:00", "11:15", "12:20"], rows
assert rows[0] == "2330,%s,09:00,10.0,11.0,9.0,10.5,1000" % day, rows[0]
# 同一分鐘新資料蓋舊的
b.local_put(day, "11:15", {"2330": (12.0, 12.5, 11.5, 12.2, 2500)}); b.local_write(day)
rows = open(os.path.join(d, f"{day}.csv")).read().strip().split("\n")[1:]
assert rows[1] == "2330,%s,11:15,12.0,12.5,11.5,12.2,2500" % day, rows[1]
# 換日不帶前一天
b.local_put("2026-12-25", "09:00", {"2330": (1, 1, 1, 1, 1)}); b.local_write("2026-12-25")
assert len(open(os.path.join(d, "2026-12-25.csv")).read().strip().split("\n")) == 2
print("1 分 K 重開不蓋掉 OK")
# 加權 ix_live
h = tempfile.mkdtemp(); YB.HERE = Path(h); (Path(h) / "engine_data" / "ix_live").mkdir(parents=True)
(Path(h) / "engine_data" / "ix_live" / f"{day}.json").write_text(json.dumps({"y": 100.0, "m": {"09:00": 101.0, "10:00": 102.0}}))
b2 = YB.Bridge.__new__(YB.Bridge); b2._yix_day = day; b2._yix_m = {"12:20": 103.0}; b2._yix_y = 100.0; b2.ix_push = lambda d_: None
b2.ix_write(day)
m = json.loads((Path(h) / "engine_data" / "ix_live" / f"{day}.json").read_text())["m"]
assert m == {"09:00": 101.0, "10:00": 102.0, "12:20": 103.0}, m
print("加權 ix_live 重開不蓋掉 OK")
