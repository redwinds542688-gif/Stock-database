"""2026-12-17 使用者「改 加快改進版進場速度」測試:python3 test_imp_speed.py
   ① K 到齊就開算(第 1 秒起,最晚第 8 秒)
   ② 改進版本機通知檔在推雲端之前寫好(中繼馬上自動進場);推雲端失敗下一輪只重推、不重寫
   ③ 中繼 flush_due:換分鐘 0.5 秒後才寫上一分鐘 K、一分鐘只一次"""
import sys, os, tempfile, datetime, json
from pathlib import Path
HERE_ = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE_)
os.environ["ZK_HERE"] = tempfile.mkdtemp()
import v1zk_live as Z
ZKLive0, sleep0, note0 = Z.ZKLive, Z.time.sleep, Z.imp_note

# ① bars_ready
d = tempfile.mkdtemp(); cfg = {"BARS_DIR": d}; day = "2026-12-18"
f = os.path.join(d, f"{day}.csv")
assert not Z.bars_ready(day, cfg, "10:11")
open(f, "w").write("code,date,time,open,high,low,close,volume\n2330,%s,10:09,1,1,1,1,1\n" % day)
assert not Z.bars_ready(day, cfg, "10:11")
open(f, "a").write("2330,%s,10:10,1,1,1,1,1\n2303,%s,10:10,1,1,1,1,1\n" % (day, day))
assert Z.bars_ready(day, cfg, "10:11")
print("① bars_ready OK")

def run_loop(append_at):
    calls = []; clock = [datetime.datetime(2026, 12, 18, 10, 11, 0)]
    class FakeZ:
        def __init__(s, *a): pass
        def round(s, day_, hm): calls.append((hm, clock[0].second))
    def fake_sleep(s):
        clock[0] += datetime.timedelta(seconds=0.2)
        if clock[0] >= datetime.datetime(2026, 12, 18, 10, 12, 30): clock[0] = datetime.datetime(2026, 12, 18, 13, 32)
        if append_at and clock[0].strftime("%H:%M:%S") == append_at: open(f, "a").write("2330,%s,10:11,1,1,1,1,1\n" % day)
    Z.ZKLive = FakeZ; Z.time.sleep = fake_sleep; Z.timing_note = lambda *a: None
    try: Z.run(None, cfg, lambda *a: None, lambda: clock[0])
    finally: Z.ZKLive = ZKLive0; Z.time.sleep = sleep0
    return calls

open(f, "w").write("code,date,time,open,high,low,close,volume\n2330,%s,10:10,1,1,1,1,1\n" % day)
c = run_loop("10:12:05"); assert c == [("10:11", 1), ("10:12", 5)], c
open(f, "w").write("code,date,time,open,high,low,close,volume\n2330,%s,10:10,1,1,1,1,1\n" % day)
c = run_loop(None); assert c == [("10:11", 1), ("10:12", 8)], c
print("① run 迴圈 OK(K 已到 → 第 1 秒;第 5 秒才到 → 第 5 秒;沒到 → 最晚第 8 秒)")

# ② 先寫本機、再推雲端
order = []; fail = [True]
class Eng:
    names = {"2330": "台積電", "2303": "聯電"}; prev = {"2330": 100.0, "2303": 50.0}
    def _cloud_send(s, it, kk): order.append(("推", it["key"].split("|")[1])); return not fail[0]
def note(day_, rec): order.append(("寫", rec["code"])); note0(day_, rec)
Z.imp_note = note
zk = ZKLive0.__new__(ZKLive0); zk.eng = Eng(); zk.cfg = {"IMP_NOTIFY_AFTER_FILL": "0"}; zk.st = {}; zk.prevc = {}; zk.log = lambda *a: None; zk._save = lambda: None
sig = [dict(code="2330", sd=1, t="10:10", e=101.0), dict(code="2303", sd=-1, t="10:10", e=49.0)]
zk.notify_sigs(day, "10:11", sig, "改進版", lambda c, t: 5, word="進場", cap=1)
assert order == [("寫", "2330"), ("寫", "2303"), ("推", "2330"), ("推", "2303")], order
order.clear(); fail[0] = False
zk.notify_sigs(day, "10:12", sig, "改進版", lambda c, t: 5, word="進場", cap=1)   # 上一輪推失敗 → 只重推
assert order == [("推", "2330"), ("推", "2303")], order
order.clear(); zk.notify_sigs(day, "10:13", sig, "改進版", lambda c, t: 5, word="進場", cap=1)   # 都推上了 → 不再動
assert order == [], order
order.clear(); zk.notify_sigs(day, "10:14", [dict(code="2330", sd=1, t="10:13", e=102.0)], "改進版", lambda c, t: 5, word="進場", cap=1)   # 同檔同方向一天一次
assert order == [], order
print("② (關掉成交後才推時)先寫本機通知檔再推雲端 / 失敗只重推 / 同檔同方向一次 OK")
# ②b 預設:改進版只寫本機通知檔(帶監控區卡),引擎不推 → 中繼元大成交後才推
recs = []; Z.imp_note = lambda d_, rec: (order.append(("寫", rec["code"])), recs.append(rec))
zk2 = ZKLive0.__new__(ZKLive0); zk2.eng = Eng(); zk2.cfg = {}; zk2.st = {}; zk2.prevc = {}; zk2.log = lambda *a: None; zk2._save = lambda: None
order.clear(); fail[0] = False
zk2.notify_sigs(day, "10:11", sig, "改進版", lambda c, t: 5, word="進場", cap=1)
assert order == [("寫", "2330"), ("寫", "2303")], order
assert all(r.get("card", {}).get("kind") == "sig" and r["card"]["key"].startswith("改進版|") for r in recs), recs
order.clear(); zk2.notify_sigs(day, "10:12", sig, "改進版", lambda c, t: 5, word="進場", cap=1); assert order == [], order
# 2026-12-18 加速:自己一組 —— 同檔同方向一般已推過,加速照推一次(fast 標記、卡尾巴「· 加速」),加速第二則不推
recs.clear(); order.clear(); zk2.notify_sigs(day, "10:12", [dict(code="2330", sd=1, t="10:11", e=101.0)], "改進版", lambda c, t: 5, word="進場", cap=1, grp="F")
assert order == [("寫", "2330")] and recs[0].get("fast") is True and recs[0]["card"]["body"].endswith("· 速多") and "改進版進場" in recs[0]["card"]["title"], recs
order.clear(); zk2.notify_sigs(day, "10:14", [dict(code="2330", sd=1, t="10:13", e=101.5)], "改進版", lambda c, t: 5, word="進場", cap=1, grp="F"); assert order == [], order
Z.imp_note = note0
print("②b 改進版引擎不推、通知檔帶監控區卡 OK")

# ③ 中繼 flush_due
import yuanta_bridge as YB
b = YB.Bridge.__new__(YB.Bridge)
t0 = datetime.datetime(2026, 12, 18, 10, 11, 0, 300000)
assert not b.flush_due(t0)                                   # 0.3 秒:還不寫
assert b.flush_due(t0.replace(microsecond=600000))           # 0.6 秒:寫
b._lflush_hm = "10:11"; assert not b.flush_due(t0.replace(second=5))   # 這分鐘寫過了
print("③ 中繼換分鐘 0.5 秒寫 K OK")

# ③ flush_local:只寫本機、不標已送出、不推雲端
import bars as _B
b.book = _B.BarBook(); b.sent = {"10:09"}; got = []; pushed = []
b.local_put = lambda d, m, bars: got.append((m, bars))
b.local_write = lambda d: got.append("寫檔")
b.push_async = lambda *a, **k: pushed.append(a)
for mm in ("10:09", "10:10", "10:11"):
    b.book.add_tick("2330", int(mm[:2]), int(mm[3:]), None, 100.0, 1)
YB.now_tw = lambda: datetime.datetime(2026, 12, 18, 10, 11, 0, 600000)
n = b.flush_local(day)
assert n == 1 and got[0][0] == "10:10" and got[-1] == "寫檔", got      # 10:09 已送出、10:11 還沒走完
assert b.sent == {"10:09"} and pushed == [], (b.sent, pushed)
print("③ flush_local 只寫本機、不標已送出、不推雲端 OK")
# 2026-12-20 15:21 使用者「改」(IMP_GG_ADD):新空推過,同檔原空訊號還能推一次(中繼拿去加碼新空);原空只算之前的原空;新空照舊一天一次
recs = []; order.clear(); Z.imp_note = lambda d_, rec: (order.append(("寫", rec["code"])), recs.append(rec))
zk3 = ZKLive0.__new__(ZKLive0); zk3.eng = Eng(); zk3.cfg = {}; zk3.st = {}; zk3.prevc = {}; zk3.log = lambda *a: None; zk3._save = lambda: None
zk3.notify_sigs(day, "10:11", [dict(code="2303", sd=-1, t="10:10", e=49.0, nw=True)], "改進版", lambda c, t: 5, word="進場", cap=1)
zk3.notify_sigs(day, "10:14", [dict(code="2303", sd=-1, t="10:13", e=48.8, nw=False)], "改進版", lambda c, t: 5, word="進場", cap=1)
zk3.notify_sigs(day, "10:16", [dict(code="2303", sd=-1, t="10:15", e=48.7, nw=False)], "改進版", lambda c, t: 5, word="進場", cap=1)
zk3.notify_sigs(day, "10:18", [dict(code="2303", sd=-1, t="10:17", e=48.6, nw=True)], "改進版", lambda c, t: 5, word="進場", cap=1)
assert [(r["t"], r["nw"]) for r in recs] == [("10:10", True), ("10:13", False)], recs
recs.clear(); zk4 = ZKLive0.__new__(ZKLive0); zk4.eng = Eng(); zk4.cfg = {}; zk4.st = {}; zk4.prevc = {}; zk4.log = lambda *a: None; zk4._save = lambda: None
zk4.notify_sigs(day, "10:11", [dict(code="2330", sd=1, t="10:10", e=101.0, nw=True)], "改進版", lambda c, t: 5, word="進場", cap=1)
zk4.notify_sigs(day, "10:14", [dict(code="2330", sd=1, t="10:13", e=101.5, nw=False)], "改進版", lambda c, t: 5, word="進場", cap=1)
assert [r["t"] for r in recs] == ["10:10"], recs   # 做多不套
print("GG 原空在新空之後還能推一次 OK")

# 2026-12-21 00:24 速空開新倉那根爆量 ≥ 2 倍不做(IMP_FAST_SVR)
import inspect as _ins2, v1zk_live as _V2, yuanta_bridge as _YB2
assert _V2.IMP_FAST_SVR == 2.0
_pb2 = [("13:%02d" % k, 10, 10, 10, 10.0, 100) for k in range(40)]
_tb2 = [("09:%02d" % k, 10, 10, 10, 10.0, 100) for k in range(10)] + [("09:10", 10, 10, 10, 10.0, 250)]
assert abs(_V2.imp_svr(_tb2, _pb2, "09:10") - 2.5) < 1e-9 and abs(_V2.imp_svr(_tb2, _pb2, "09:05") - 1.0) < 1e-9
assert _V2.imp_svr(_tb2, [], "09:05") is None
assert 'IMP_FAST_SVR and x["sd"] < 0 and x.get("fast")' in _ins2.getsource(_V2._imp_pick)
_src2 = _ins2.getsource(_YB2.Bridge.imp_auto_tick) if hasattr(_YB2, "Bridge") else open(_YB2.__file__, encoding="utf-8").read()
assert '_ZL.imp_svr(' in _src2 and "速空進場那根爆量" in _src2
print("FAST_SVR ok")
