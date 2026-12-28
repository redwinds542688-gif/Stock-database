"""2026-12-28 16:38 使用者「改」IMP_L_OF:多單開新倉 大盤近 30 分主動買比 ≤ 0.444 且 個股近 5 分每筆 ≤ 2.15 張 → 不做。python3 test_l_of.py"""
import sys, os, tempfile, pathlib, types, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1zk_live as Z, yuanta_bridge as YB
f_ = lambda k: f"{k // 60:02d}:{k % 60:02d}"
mkt = {f_(570 + i): [40, 60] for i in range(30)}           # 09:30~09:59 主動買比 0.4
stk = {f_(595 + i): [10, 6] for i in range(5)}              # 09:55~09:59 每筆 1.67 張
assert Z.imp_l_of(mkt, stk, "09:59")
assert not Z.imp_l_of({k: [50, 50] for k in mkt}, stk, "09:59")            # 大盤主動買比 0.5 → 不擋
assert not Z.imp_l_of(mkt, {k: [30, 6] for k in stk}, "09:59")             # 每筆 5 張(有大單)→ 不擋
assert not Z.imp_l_of({}, stk, "09:59") and not Z.imp_l_of(mkt, {}, "09:59")   # 沒資料不擋
_o = Z.IMP_L_OF; Z.IMP_L_OF = None; assert not Z.imp_l_of(mkt, stk, "09:59"); Z.IMP_L_OF = _o
# 逐筆檔 → imp_of_day(判法:價 ≥ 委賣 = 主動買、價 ≤ 委買 = 主動賣;同序號只算一次;09:00 前不算)
tmp = pathlib.Path(tempfile.mkdtemp()); (tmp / "ticks_yuanta").mkdir(); Z.HERE = tmp
(tmp / "ticks_yuanta" / "2026-12-28.csv").write_text("code,time,sn,price,vol,flag,bid,ask\n"
    "2330,09:30:01.000,1,100,3,1,99.5,100\n2330,09:30:02.000,2,99.5,2,2,99.5,100\n2330,09:30:02.000,2,99.5,2,2,99.5,100\n"
    "2330,08:59:59.000,3,100,9,1,99.5,100\n2303,09:30:05.000,9,50,1,0,49.9,50.1\n", encoding="utf-8")
m, s = Z.imp_of_day("2026-12-28")
assert m["09:30"] == [3, 2] and s["2330"]["09:30"] == [5, 2] and s["2303"]["09:30"] == [1, 1], (m, s)
# 中繼 tf_add 記筆數、tf_of 彙總
B = types.SimpleNamespace(TF_BIG=499, TF_LIST=50); B.tf_add = YB.Bridge.tf_add.__get__(B) if hasattr(YB, "Bridge") else None
cls = [v for v in vars(YB).values() if isinstance(v, type) and hasattr(v, "tf_add") and hasattr(v, "tf_of")][0]
cls.tf_add(B, "2330", 9, 30, 1, 100.0, 3, 99.5, 100.0); cls.tf_add(B, "2330", 9, 30, 2, 99.5, 2, 99.5, 100.0); cls.tf_add(B, "2303", 9, 30, 3, 50.0, 4, 49.9, 50.0)
mk, sk = cls.tf_of(B, "2330")
assert mk["09:30"] == [7, 2] and sk["09:30"] == [5, 2], (mk, sk)
import inspect
src = inspect.getsource(Z._imp_pick); assert "imp_l_of(" in src
src = inspect.getsource(cls.imp_auto_tick); assert "IMP_L_OF" in src and "self.tf_of(code)" in src
print("IMP_L_OF 主動買賣擋多單 OK")
