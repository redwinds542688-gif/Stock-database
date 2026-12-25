"""2026-12-25 09:16 使用者「都改」:① 重連後要連續 30 秒真的有逐筆才算恢復(12/24 一小時 59 次都是「第 1 次」)② 恢復後補斷線那段 1 分 K。python3 test_tick_watch.py"""
import sys, os, tempfile, threading, datetime as dt
HERE_ = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE_)
import yuanta_bridge as YB
YB.CFG["TICK_WATCH"] = "60"; YB.CFG["TICK_OK"] = "30"
d = tempfile.mkdtemp(); YB.CFG["BARS_DIR"] = d; day = "2026-12-24"
ts = lambda hm, s=0: dt.datetime.fromisoformat(f"{day}T{hm}:{s:02d}+08:00").timestamp()
b = YB.Bridge.__new__(YB.Bridge)
b.last_tick = ts("11:15", 20); b.last_kick = 0.0; b.n_kick = 0; b.n_ticks = 1000; b.disconnected = threading.Event()
alerts = []; b.phone_alert = lambda t, body="", kind="pc": alerts.append(t)
started = []; b.gap_fill = lambda dd, h0, h1: started.append((h0, h1))
_T = YB.threading.Thread
class FakeT:
    def __init__(s, target=None, args=(), **k): s.f, s.a = target, args
    def start(s): s.f(*s.a)
YB.threading.Thread = FakeT
# 斷線 61 秒 → 第 1 次
assert b.tick_watch(day, ts("11:16", 21)) == "kick" and b.n_kick == 1 and len(alerts) == 1
# 重連後 last_tick 被重設(沒有新逐筆)→ 不可以判恢復
b.disconnected.clear(); b.last_tick = ts("11:16", 25)
for s in range(26, 60): assert b.tick_watch(day, ts("11:16", s)) is None
assert b.n_kick == 1
# 又 60 秒沒逐筆,但退避 120 秒還沒到 → 不重登
assert b.tick_watch(day, ts("11:17", 30)) is None
assert b.tick_watch(day, ts("11:18", 22)) == "kick" and b.n_kick == 2
b.disconnected.clear(); b.last_tick = ts("11:18", 25)
assert b.tick_watch(day, ts("11:20", 20)) is None   # 退避 240 秒
assert b.tick_watch(day, ts("11:22", 23)) == "kick" and b.n_kick == 3 and len(alerts) == 2   # 第 3 次才推
# 真的有逐筆進來,但只 10 秒又停 → 不算恢復
b.disconnected.clear(); b.n_ticks += 5; b.last_tick = ts("11:23", 0)
assert b.tick_watch(day, ts("11:23", 1)) is None and b._ok_since
for s in range(2, 10): b.last_tick = ts("11:23", s); b.tick_watch(day, ts("11:23", s))
assert b.tick_watch(day, ts("11:23", 20)) is None and b._ok_since is None and b.n_kick == 3
# 連續 30 秒都有逐筆 → 恢復、歸零、補 11:15~11:24
b.n_ticks += 5
for s in range(0, 31):
    b.last_tick = ts("11:24", s); r = b.tick_watch(day, ts("11:24", s))
assert r == "ok" and b.n_kick == 0, (r, b.n_kick)
assert started == [("11:15", "11:24")], started
print("看門狗:重連後要連續 30 秒有逐筆才算恢復、退避會拉長 OK")
YB.threading.Thread = _T
# gap_fill
b2 = YB.Bridge.__new__(YB.Bridge); b2.codes = [("2327", 0), ("2330", 0)]
K = {"2327": [(day, "11:14", 1, 1, 1, 1, 100), (day, "11:15", 2, 3, 1, 2, 200), (day, "11:16", 2, 2, 2, 2, 300), (day, "11:30", 9, 9, 9, 9, 9)], "2330": []}
b2.kline_query = lambda c, m, dd: K[c]
b2.local_put(day, "11:15", {"2327": (2, 2, 2, 2, 10), "2330": (5, 5, 5, 5, 50)})   # 斷線前那分鐘只收到一半
assert YB.Bridge.gap_fill(b2, day, "11:15", "11:16") == 2
assert b2.local["11:15"]["2327"] == (2, 3, 1, 2, 200) and b2.local["11:15"]["2330"] == (5, 5, 5, 5, 50)
assert b2.local["11:16"]["2327"] == (2, 2, 2, 2, 300) and "11:30" not in b2.local and "11:14" not in b2.local
b2.local_put(day, "11:16", {"2327": (2, 2, 2, 2, 7), "2330": (6, 6, 6, 6, 60)})   # 晚到的半分鐘不可以蓋掉補的
assert b2.local["11:16"]["2327"] == (2, 2, 2, 2, 300) and b2.local["11:16"]["2330"] == (6, 6, 6, 6, 60)
assert b2.local_write(day)
rows = open(os.path.join(d, f"{day}.csv")).read().strip().split("\n")[1:]
assert "2327,%s,11:15,2,3,1,2,200" % day in rows, rows
print("斷線補 K OK")
