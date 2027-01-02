"""2026-12-28 11:51 使用者「改 只改主導$」:賺平 trader.zp_check(開著部位帳面合計 ≥ 2 萬 → 平賺最多那檔,反覆)。python3 test_zp.py"""
import sys, os, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trader as TR
assert TR.Trader.ZP_WIN == 20000.0 and TR.Trader.ZP_MID == (15000, 12000) and TR.Trader.ZP_SMALL == (10000, 7000)   # 2027-01-02 22:03 實盤帳面平倉恢復
TR.Trader.ZP_WIN = 20000.0
t0_ = None
TR.Trader.ZP_FADE_BLK2 = False; TR.Trader.ZP_MID = None; TR.Trader.ZP_SMALL = None; TR.Trader.ZP_GATE = None   # 舊測試:一直開;大盤極端條件在最後測
H, X = TR.HOLDING, TR.EXITING
def mk(pos, px, hm="10:00"):
    t = types.SimpleNamespace(positions=pos, last_px=px, ignore={"YY0070"}, force_exit="13:20", out=[], logs=[], al=[])
    t.hm = lambda: hm; t.save_state = lambda: None; t.zp_on = False; t.zp_pk = 0.0; t.zp_blk = set(); t.cost_amt = lambda b, s, q: 0.0; t.name_of = lambda c: c
    t.log = lambda *a: t.logs.append(" ".join(map(str, a))); t.alert = lambda *a, **k: t.al.append(a)
    def ex(p, why, px_, force_limit=False, kill_ph=False): t.out.append((p["code"], why, px_, force_limit, kill_ph)); p["state"] = X
    t.exit_pos = ex; t.zp_gate_ok = lambda sd: TR.Trader.zp_gate_ok(t, sd); t.zp_rev_add = lambda cds: TR.Trader.zp_rev_add(t, cds); return t
P = lambda c, d, e, q, **k: {**dict(code=c, dir=d, entry=e, qty=q, state=H), **k}
run = lambda t: TR.Trader.zp_check(t)
# ① 合計 +2.1 萬 → 平賺最多那檔(B 空 +1.5 萬),強制價 / 取消預掛
t = mk({"A": P("A", 1, 100, 2), "B": P("B", -1, 50, 5), "C": P("C", 1, 80, 1)}, {"A": 103, "B": 47, "C": 79}); run(t)
assert [o[0] for o in t.out] == ["B"] and t.out[0][3] and t.out[0][4] and t.positions["B"]["zp_x"], t.out
# ② 那檔平倉中 → 不再平下一檔;成交拿掉後剩下 A +6,000 −C 1,000 < 2 萬 → 不平
run(t); assert len(t.out) == 1
del t.positions["B"]; run(t); assert len(t.out) == 1
# ③ 反覆:剩下的又 ≥ 2 萬 → 再平最多的
t = mk({"A": P("A", 1, 100, 10), "B": P("B", 1, 100, 10)}, {"A": 103, "B": 102}); run(t); assert t.out[-1][0] == "A"
del t.positions["A"]; run(t); assert t.out[-1][0] == "B"   # B +20,000 ≥ 2 萬
# ④ 不到 2 萬不平
t = mk({"A": P("A", 1, 100, 1)}, {"A": 119}); run(t); assert not t.out
# ⑤ 留倉 / 不管名單不算
t = mk({"A": P("A", 1, 100, 10, carry=True), "Y": P("YY0070", 1, 100, 10), "C": P("C", 1, 100, 1)}, {"A": 110, "YY0070": 110, "C": 101}); run(t); assert not t.out
# ⑥ 13:20 後 / 09:00 前不做;ZP_WIN = 0 關
for hm in ("13:20", "08:59"):
    t = mk({"A": P("A", 1, 100, 10)}, {"A": 103}, hm); run(t); assert not t.out, hm
TR.Trader.ZP_WIN, o_ = 0, TR.Trader.ZP_WIN; t = mk({"A": P("A", 1, 100, 10)}, {"A": 103}); run(t); assert not t.out; TR.Trader.ZP_WIN = o_
# ⑦ 平倉中 / 進場中的部位不算進合計
t = mk({"A": P("A", 1, 100, 10, state=X), "B": P("B", 1, 100, 1)}, {"A": 110, "B": 101}); run(t); assert not t.out
# ⑧ 沒現價用均價(帳面 0)
t = mk({"A": P("A", 1, 100, 10)}, {}); run(t); assert not t.out
# ⑨ check_kill 沒到全平時有呼叫 zp_check
import inspect; src = inspect.getsource(TR.Trader.check_kill); assert "self.zp_check()" in src
print("賺平 zp_check OK")

# ⑩ 浮平:賺平後最高扣掉平掉那檔;回落 25% → 賺 ≥ 2 檔的全平(不到 2 檔 / 賠的續抱),最高改從剩下的算
t = mk({"A": P("A", -1, 100, 6), "B": P("B", -1, 100, 6), "C": P("C", -1, 100, 6), "D": P("D", -1, 100, 1)}, {"A": 98, "B": 98.5, "C": 98.5, "D": 100.1}); run(t)
assert t.out[-1][0] == "A" and t.zp_on and abs(t.zp_pk - 17900) < 1, (t.out, t.zp_pk)   # 合計 29,900 → 平 A(12,000),最高 17,900
del t.positions["A"]
t.last_px.update({"B": 98.7, "C": 98.7}); run(t); assert len(t.out) == 1, t.out   # 15,500 > 17,900×0.75 = 13,425 → 不平
t.last_px.update({"B": 99.0, "C": 99.9}); run(t)   # 6,000 + 600 − 100 = 6,500 ≤ 13,425 → 浮平:B 賺 10 檔;C 只 1 檔、D 賠 → 續抱
assert [o[0] for o in t.out[1:]] == ["B"] and "浮平" in t.out[-1][1] and t.out[-1][4] and not t.zp_on and abs(t.zp_pk - 500) < 1, (t.out, t.zp_pk)
run(t); assert len(t.out) == 2   # 平倉中不再動
assert t.zp_blk == {-1}, t.zp_blk   # 浮平後記下當時部位方向(做空)
# ⑪ 沒啟動過賺平(沒到 2 萬)不浮平
t = mk({"A": P("A", 1, 100, 6)}, {"A": 103}); run(t); t.last_px["A"] = 101; run(t); assert not t.out
# ⑫ ZP_FADE 關掉只賺平
TR.Trader.ZP_FADE, o_ = 0, TR.Trader.ZP_FADE
t = mk({"A": P("A", 1, 100, 10), "B": P("B", 1, 100, 10)}, {"A": 103, "B": 101.5}); run(t); del t.positions["A"]; t.last_px["B"] = 100.5; run(t); assert len(t.out) == 1
TR.Trader.ZP_FADE = o_
# ⑬ 存檔 / 接回
_src = open(TR.__file__, encoding='utf-8').read(); assert '"blk": sorted(' in _src and 'self.zp_blk = {int(x)' in _src and 'js["zp"] = ' in _src and 'self.load_state().get("zp")' in _src
print("浮平 OK")
# ⑭ 2026-12-28 18:16 大盤極端才啟動(ZP_GATE):空單為主要 加權離今高 ≥ 2 且 寬度 ≤ 20%
TR.Trader.ZP_GATE = (2.0, 0.20)
t = mk({"A": P("A", -1, 100, 10)}, {"A": 97}); run(t); assert not t.out   # 沒有 zp_mkt → 不啟動
t.zp_mkt = ("09:30", 1.5, 0.0, 0.15); run(t); assert not t.out            # 離今高 1.5 不夠
t.zp_mkt = ("09:30", 2.2, 0.0, 0.35); run(t); assert not t.out            # 寬度 35% 不夠低
t.zp_mkt = ("09:30", 2.2, 0.0, 0.12); run(t); assert t.out and t.out[-1][0] == "A", t.out   # 都成立 → 賺平
t = mk({"A": P("A", 1, 100, 10)}, {"A": 103}); t.zp_mkt = ("10:00", 0.0, 2.5, 0.85); run(t); assert t.out   # 多單為主:離今低 2.5、寬度 85%
t = mk({"A": P("A", 1, 100, 10)}, {"A": 103}); t.zp_mkt = ("10:00", 2.5, 0.5, 0.10); run(t); assert not t.out   # 多單但大盤是殺盤 → 不啟動
TR.Trader.ZP_GATE = None
print("賺平大盤極端條件 OK")
# ⑮ 2026-12-28 18:51 浮贏消退:帳面曾 ≥ 1 萬、回到 ≤ 7 千 → 賺 2 檔以上的全平(一天一次、不看大盤)
TR.Trader.ZP_SMALL = (10000, 7000); TR.Trader.ZP_GATE = (2.0, 0.20)
t = mk({"A": P("A", -1, 100, 6), "B": P("B", -1, 100, 3), "C": P("C", -1, 100, 1)}, {"A": 98.5, "B": 99.5, "C": 100.2}); run(t)
assert not t.out and t.zps_pk > 10000, t.zps_pk           # 9,000+1,500−200 = 10,300:記最高,沒到大盤極端不賺平
t.last_px.update({"A": 99.0, "B": 99.8}); run(t)            # 6,000+600−200 = 6,400 ≤ 7,000 → A(賺 1 元 = 2 檔)平;B 賺 0.2(不到 2 檔 0.5×2)、C 賠 → 續抱
assert [o[0] for o in t.out] == ["A"] and "浮贏消退" in t.out[0][1] and t.zps_done, (t.out, t.zps_done)
del t.positions["A"]
t.positions["D"] = P("D", -1, 100, 10); t.last_px["D"] = 98.0; run(t); t.last_px["D"] = 99.4; run(t); assert len(t.out) == 1, t.out   # 一天只一次
t = mk({"A": P("A", -1, 100, 6)}, {"A": 98.9}); run(t); t.last_px["A"] = 99.0; run(t); assert not t.out   # 最高 6,600 沒到 1 萬 → 不做
_src = open(TR.__file__, encoding="utf-8").read(); assert '"sdone": bool(' in _src and 'self.zps_done = bool(_zp.get("sdone"))' in _src
TR.Trader.ZP_SMALL = None; TR.Trader.ZP_GATE = None
print("浮贏消退 OK")
# ⑯ 2026-12-28 19:06 浮贏回落:曾 ≥ 1.5 萬、回到 ≤ 1.2 萬 → 只平最賺那檔(一天一次)
TR.Trader.ZP_MID = (15000, 12000); TR.Trader.ZP_SMALL = (10000, 7000); TR.Trader.ZP_GATE = (2.0, 0.20)
t = mk({"A": P("A", -1, 100, 10), "B": P("B", -1, 100, 6)}, {"A": 99.0, "B": 99.0}); run(t); assert not t.out   # 16,000:記最高
t.last_px.update({"A": 99.2, "B": 99.5}); run(t)   # 8,000+3,000 = 11,000 ≤ 12,000 → 平最賺的 A
assert [o[0] for o in t.out] == ["A"] and "浮贏回落" in t.out[0][1] and t.zpm_done and abs(t.zps_pk - (11000 - 8000)) < 1, (t.out, t.zps_pk)
del t.positions["A"]; t.last_px["B"] = 99.0; run(t); assert len(t.out) == 1   # 一天一次
_src = open(TR.__file__, encoding="utf-8").read(); assert '"tdone": bool(' in _src
TR.Trader.ZP_MID = None; TR.Trader.ZP_SMALL = None; TR.Trader.ZP_GATE = None
print("浮贏回落平最賺 OK")
# ⑰ 2026-12-28 20:35 回落類平倉先看大盤:zp_conf[-1] = False(空單、大盤還沒反彈)→ 先不平;True → 照平
TR.Trader.ZP_MID = (15000, 12000); TR.Trader.ZP_SMALL = (10000, 7000); TR.Trader.ZP_GATE = (2.0, 0.20)
t = mk({"A": P("A", -1, 100, 10), "B": P("B", -1, 100, 6)}, {"A": 99.0, "B": 99.0}); run(t); assert not t.out
t.zp_conf = {1: True, -1: False}; t.last_px.update({"A": 99.2, "B": 99.5}); run(t); assert not t.out, t.out
t.zp_conf = {1: True, -1: True}; run(t); assert [o[0] for o in t.out] == ["A"] and "浮贏回落" in t.out[0][1], t.out
TR.Trader.ZP_MID = None; TR.Trader.ZP_SMALL = None; TR.Trader.ZP_GATE = None
print("回落平倉先看大盤 OK")
# ⑱ 2026-12-28 22:19 個股 PT 往不利方向斜才平:zp_press[(A,-1)] = False → 浮贏回落不平 A
TR.Trader.ZP_MID = (15000, 12000); TR.Trader.ZP_SMALL = (10000, 7000); TR.Trader.ZP_GATE = (2.0, 0.20)
t = mk({"A": P("A", -1, 100, 10), "B": P("B", -1, 100, 6)}, {"A": 99.0, "B": 99.0}); run(t); assert not t.out
t.zp_press = {("A", -1): False, ("B", -1): True}; t.last_px.update({"A": 99.2, "B": 99.5}); run(t)
assert all(o[0] != "A" for o in t.out), t.out
t.zp_press = {("A", -1): True, ("B", -1): True}; t.out.clear(); run(t); assert t.out and t.out[0][0] == "A", t.out
TR.Trader.ZP_MID = None; TR.Trader.ZP_SMALL = None; TR.Trader.ZP_GATE = None
print("個股 PT 轉向才平 OK")
# ⑲ 2026-12-28 22:44 浮平條件成立、PT 都沒轉向 → 不平但擋同方向
TR.Trader.ZP_FADE_BLK2 = True; TR.Trader.ZP_GATE = None; TR.Trader.ZP_MID = None; TR.Trader.ZP_SMALL = None
t = mk({"A": P("A", -1, 100, 10)}, {"A": 99.0}); t.zp_on = True; t.zp_pk = 20000.0; t.zp_blk = set()
t.zp_press = {("A", -1): False}; run(t); assert not t.out and -1 in t.zp_blk, (t.out, t.zp_blk)
t.zp_press = {("A", -1): True}; run(t); assert [o[0] for o in t.out] == ["A"] and "浮平" in t.out[0][1], t.out
TR.Trader.ZP_FADE_BLK2 = False
print("浮平條件成立就擋 OK")
# ⑳ 2026-12-29 01:37 寬度一面倒不看 PT + 回落平倉後不反手
TR.Trader.ZP_MID = None; TR.Trader.ZP_SMALL = (10000, 7000); TR.Trader.ZP_GATE = None; TR.Trader.ZP_NOREV = True
t = mk({"A": P("A", 1, 40, 10)}, {"A": 41.2}); run(t); assert not t.out   # 多 帳面 1.2 萬
t.zp_press = {("A", 1): False}; t.zp_lowb = {1: True, -1: False}; t.last_px["A"] = 40.6; run(t)   # 回到 6 千、PT 沒轉向,但寬度一面倒 → 照平
assert [o[0] for o in t.out] == ["A"] and ("A", -1) in t.zp_rev, (t.out, getattr(t, "zp_rev", None))
_src = open(TR.__file__, encoding="utf-8").read(); assert "不開反方向" in _src and '"rev": sorted(' in _src
TR.Trader.ZP_SMALL = None
print("寬度一面倒 / 不反手 OK")
