"""2026-12-24 23:53 使用者「改 邏輯合理」:改進版 三層不利出(IMP_TRI)判斷。python3 test_imp_tri.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1zk_live as Z
ks = ["10:%02d" % m for m in range(30, 53)]
ix = (ks, {k: (int(k[3:]) - 30) * 0.05 for k in ks})              # 加權 一路漲(15 分 +0.75)
tx = (100.0, {k: 100.0 + (int(k[3:]) - 30) * 0.06 for k in ks})     # 台指期 一路漲
BR = {k: 0.40 + (int(k[3:]) - 30) * 0.015 for k in ks}              # 寬度 一路漲
GP = {("3715", "10:51"): (3.0, 1.3), ("3715", "10:52"): (2.0, 1.0)}
ctx = (GP, {"10:50": 1.71, "10:52": 1.85}, ix, tx, BR)
assert Z.imp_tri(ctx, "3715", "10:51", -1) and Z.imp_tri(ctx, "3715", "10:52", -1)       # 12/24 定穎 空單:三層都不利
assert not Z.imp_tri(ctx, "3715", "10:51", 1)                                              # 同樣盤勢 多單是有利
assert not Z.imp_tri((GP, {"10:50": 1.2}, ix, tx, BR), "3715", "10:51", -1)               # 大盤沒放量
assert not Z.imp_tri(({("3715", "10:51"): (3.0, -0.5)}, {"10:50": 1.8}, ix, tx, BR), "3715", "10:51", -1)   # 族群在跌(小環境還有利)
assert not Z.imp_tri(({("3715", "10:51"): (1.5, 1.3)}, {"10:50": 1.8}, ix, tx, BR), "3715", "10:51", -1)    # 個股只比族群強 0.2
assert not Z.imp_tri((GP, {"10:50": 1.8}, ix, tx, {k: 0.5 for k in ks}), "3715", "10:51", -1)               # 寬度沒漲
_o = Z.IMP_TRI; Z.IMP_TRI = None; assert not Z.imp_tri(ctx, "3715", "10:51", -1); Z.IMP_TRI = _o
print("改進版 三層不利出 OK")
# 2026-12-25 00:24 使用者「改」:突破開盤路 個股自己沒跟(在開盤下 + Ka 沒往上 + 沒量)不做(IMP_NL_OBSELF)
pb = [("13:%02d" % m, 50.0, 50.0, 50.0, 50.0, 1000.0) for m in range(0, 30)]
tb = [("09:%02d" % m, 56.0 if m == 0 else 55.6, 0, 0, 56.0 - m * 0.01, 1000.0 if m < 40 else 300.0) for m in range(0, 49)]   # 開 56、一路小跌、最後 5 根量縮到 0.3 倍
assert Z.imp_nl_obself(tb, pb, "09:48")
tb2 = [(r[0], r[1], r[2], r[3], r[4], 1000.0) for r in tb]; assert not Z.imp_nl_obself(tb2, pb, "09:48")      # 有量
tb3 = [(r[0], 55.0 if i == 0 else r[1], r[2], r[3], 55.0 + i * 0.01, r[5]) for i, r in enumerate(tb)]; assert not Z.imp_nl_obself(tb3, pb, "09:48")   # 站上開盤、Ka 往上
_o = Z.IMP_NL_OBSELF; Z.IMP_NL_OBSELF = None; assert not Z.imp_nl_obself(tb, pb, "09:48"); Z.IMP_NL_OBSELF = _o
print("突破開盤路 個股沒跟不做 OK")
