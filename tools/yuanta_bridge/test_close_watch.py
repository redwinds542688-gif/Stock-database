# 2026-12-19 02:17 使用者「如果13.24中繼剛好斷線 立即大聲連線通知」:close_watch_loop(13:00~13:30 元大沒登入 15 秒以上又有持倉 → lv5,每 60 秒;恢復推一則)
import sys, os, types, threading, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuanta_bridge as YB
YB.FAMILY = False; YB.log = lambda *a: None
NOW = [dt.datetime(2026, 12, 21, 13, 23, 0)]; YB.now_tw = lambda: NOW[0]
clock = [1000.0]; n = [0]; LIM = [40]
class Stop(BaseException): pass
HOOK = {}
def sleep(s):
    n[0] += 1; clock[0] += 5
    if n[0] in HOOK: HOOK[n[0]]()
    if n[0] > LIM[0]: raise Stop
YB.time = types.SimpleNamespace(sleep=sleep, time=lambda: clock[0])
out = []
B = types.SimpleNamespace(trader=types.SimpleNamespace(positions={'2303': {'code': '2303', 'dir': -1, 'qty': 3}}), api=None, logged_in=threading.Event(),
                          phone_alert=lambda a, b="", k="pc": out.append((k, a)))
def run():
    n[0] = 0
    try: YB.Bridge.close_watch_loop(B)
    except Stop: pass
run(); assert [k for k, _ in out] == ['lv5'] * 4 and '元大斷線' in out[0][1], out   # 200 秒:15 秒後第一則,之後每 60 秒
out.clear(); HOOK[20] = lambda: (setattr(B, 'api', 1), B.logged_in.set()); run(); assert [k for k, _ in out] == ['lv5', 'lv5', 'lv4'] and '重新連線' in out[-1][1], out; HOOK.clear()
B.api = None; B.logged_in.clear(); out.clear(); B.trader.positions = {}; LIM[0] = 20; run(); assert out == [], out   # 沒持倉不叫
B.trader.positions = {'2303': {'code': '2303', 'dir': -1, 'qty': 3}}; NOW[0] = dt.datetime(2026, 12, 21, 12, 50, 0); run(); assert out == [], out   # 13:00 前不叫
print("收盤前元大斷線提醒 OK")
