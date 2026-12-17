"""2026-12-17 使用者「改 加快改進版進場速度 1~3」①:K 到齊就開算(第 2 秒起,最晚第 8 秒)。python3 test_imp_speed.py"""
import sys, os, tempfile, datetime, json, threading
sys.path.insert(0, os.getcwd())
import v1zk_live as Z
d = tempfile.mkdtemp(); cfg = {"BARS_DIR": d}; day = "2026-12-18"
f = os.path.join(d, f"{day}.csv")
assert not Z.bars_ready(day, cfg, "10:11")                       # 沒檔
open(f, "w").write("code,date,time,open,high,low,close,volume\n2330,%s,10:09,1,1,1,1,1\n" % day)
assert not Z.bars_ready(day, cfg, "10:11")                       # 只到 10:09
open(f, "a").write("2330,%s,10:10,1,1,1,1,1\n2303,%s,10:10,1,1,1,1,1\n" % (day, day))
assert Z.bars_ready(day, cfg, "10:11")                           # 10:10 到了
print("bars_ready OK")
# run 迴圈:假時鐘,K 到齊 → 第 2 秒開算;K 沒到 → 第 8 秒開算
calls = []
class FakeZ:
    def __init__(s, *a): pass
    def round(s, day_, hm): calls.append((hm, clock[0].second))
Z.ZKLive = FakeZ; Z.timing_note = lambda *a: None
clock = [datetime.datetime(2026, 12, 18, 10, 11, 0)]
def now(): return clock[0]
real_sleep = Z.time.sleep
def fake_sleep(s):
    clock[0] += datetime.timedelta(seconds=0.2)
    if clock[0] >= datetime.datetime(2026, 12, 18, 10, 12, 30): clock[0] = datetime.datetime(2026, 12, 18, 13, 32)
    if clock[0].strftime("%H:%M:%S") == "10:12:05": open(f, "a").write("2330,%s,10:11,1,1,1,1,1\n" % day)
Z.time.sleep = fake_sleep
Z.run(None, cfg, lambda *a: None, now)
print(calls); assert calls == [("10:11", 2), ("10:12", 5)], calls
print("run 迴圈 OK(10:11 K 已到 → 第 2 秒;10:12 K 第 5 秒才到 → 第 5 秒)")
