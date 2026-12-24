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
# 大盤量 MKTVOL(12/24 使用者「改」)
import time as _t
h2 = tempfile.mkdtemp(); YB.HERE = Path(h2); os.environ["ENGINE_DIR"] = os.path.join(h2, "engine_data")
od = Path(h2) / "engine_data" / "kline_index" / "MKTVOL"; od.mkdir(parents=True)
(od / f"{day}.csv").write_text("time,vol,amt,trades,buy_n,buy_q,sell_n,sell_q,cum_vol,cum_amt\n09:01,100,,,,,,,100,\n09:02,50,,,,,,,150,\n")
b3 = YB.Bridge.__new__(YB.Bridge); b3._mvcp_day = day; b3._mvc_day = day; b3._mvc = {"12:21": 1000.0, "12:22": 1060.0, "12:23": 1100.0}
b3.mktvol_write(day)
ls = (od / f"{day}.csv").read_text().strip().split("\n")[1:]
assert [x[:5] for x in ls] == ["09:01", "09:02", "12:22", "12:23"], ls
assert ls[2].startswith("12:22,60,"), ls[2]
# 完整版 kline_mktvol 比較多列就用它
(Path(h2) / "kline_mktvol").mkdir(); (Path(h2) / "kline_mktvol" / f"{day}.csv").write_text("time,vol,amt,trades,buy_n,buy_q,sell_n,sell_q,cum_vol,cum_amt\n" + "".join(f"09:{m:02d},1,1,1,1,1,1,1,{m},1\n" for m in range(1, 31)))
b3._mvw_at = 0; b3.mktvol_write(day)
assert len((od / f"{day}.csv").read_text().strip().split("\n")) == 31
os.environ.pop("ENGINE_DIR", None)
print("大盤量 MKTVOL 重開不蓋掉 OK")
