# 2026-12-31 保利(只虛擬):IMP_BAO_A3 / VIRT_BAO_B1 / VIRT_BAO_B2
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import v1zk_live as Z, ssm_live as SS
assert Z.IMP_BAO_A3 is None and Z.IMP_BAO_A4 == (2.0, 2.0, 0.0, 0.3)
assert SS.VIRT_BAO_B1 == (1.0, 0.3, 8, 1.2, 0.7, 8, 0.5) and SS.VIRT_BAO_B2 == (0.8, 0.3, 0.5, 0.25, -7, 70)
# 反彈盤寬度停漲:加權 −0.7、寬度 30 分前 0.18 → 0.63、近 5 分 −0.014、浮盈 1% → 出
rows = [("09:%02d" % m, 100, 100.5, 99.5, 100.0, 1000) for m in range(0, 29)] + [("09:29", 100, 100.2, 99.8, 100.0, 1000), ("09:30", 100, 100.6, 100, 100.5, 1000), ("09:31", 100.5, 101.2, 100.4, 101.0, 2000), ("09:32", 101, 101, 100, 100.2, 1000)]
TB = {"9999": rows}
Z._pbar = lambda d, c: []
br = {r[0]: 0.18 for r in rows}; br.update({"09:26": 0.64, "09:29": 0.64, "09:30": 0.635, "09:31": 0.626})
Z.imp_tri_ctx = lambda d, tb: (None, None, None, None, br)
Z.imp_ix = lambda d: ((), {r[0]: -0.7 for r in rows})
assert Z.imp_bao("d", TB, "9999", 1, "09:29", 100.0, ("13:24", 99.0, "13:24"), ("A3",))[0] == "13:24"   # A3 關 → 不保利
Z.IMP_BAO_A3 = (0.8, 20, 0)   # 以下測 A3 打開時的邏輯
ex = Z.imp_bao("d", TB, "9999", 1, "09:29", 100.0, ("13:24", 99.0, "13:24"), ("A3",))
assert ex[0] == "09:31" and ex[1] == 101.0 and "保利" in ex[2], ex
assert Z.imp_bao("d", TB, "9999", -1, "09:29", 100.0, ("13:24", 99.0, "13:24"), ("A3",)) == ("13:24", 99.0, "13:24")   # 空單不套
Z.imp_ix = lambda d: ((), {r[0]: 0.5 for r in rows})
assert Z.imp_bao("d", TB, "9999", 1, "09:29", 100.0, ("13:24", 99.0, "13:24"), ("A3",))[0] == "13:24"   # 加權在平盤上 不是反彈盤 → 不保利
src = (H / "ssm_live.py").read_text(encoding="utf-8")
assert "ex = Z.imp_bao(day, TB, c['code'], 1, c['t'], e, ex, ('B1', 'B2', 'B4', 'B5'))" in src
assert SS.VIRT_BAO_B3 == (1.0, 30, 5, 0.12, 1.0, 0.5)
assert "ex = Z.imp_bao(day, TB, c['code'], -1, c['t'], e, ex, ('B3',))" in src
assert Z.IMP_BAO_A4 == (2.0, 2.0, 0.0, 0.3)
assert SS.VIRT_BAO_B4 == (1.0, 30, 5, 0.5, 20)
assert SS.VIRT_BAO_B2[5] == 70 and SS.VIRT_BAO_B3[5] == 0.5
assert SS.VIRT_BAO_B5 == (1.0, 0.0, 1.0, 45)
assert Z.IMP_BAO_A6 == (0.8, 0.6, 1.0, 60)
assert 'r_ = imp_bao(day, TB, x["code"], -1, x["t"], x["e"], r_, ("A6",))' in (H / "v1zk_live.py").read_text(encoding="utf-8")
assert Z.IMP_BAO_A6N == 30
assert SS.VIRT_BAO_B6 == (15, 3, 1.5, 0.5)
assert SS.VIRT_BAO_B7 == (2, 0.3, 0.3, 3, 1.5, 0.5) and Z.IMP_BAO_A7 == (2, 0.3, 0.3, 3, 1.5, 0.5)
assert SS.VIRT_BAO_B8 == Z.IMP_BAO_A8 == (4, 0.7, 8, 1.5, 1.0, 13, -0.45) and SS.VIRT_BAO_B9 is None and Z.IMP_BAO_A9 is None
assert Z.IMP_BAO_A10 == (2, 0.7, 8, 2.5, 1.0)
assert Z.IMP_ZP_PKX is True
assert SS.VIRT_BAO_B10 == Z.IMP_BAO_A11 == (0.5, 15, 1.5, 1.0, 3)
assert Z.IMP_BAO_A12 == (15, 3, 1.5, 0.5)
assert Z.IMP_NS_CRASHREB == (10, -2.0)
assert Z.IMP_BAO_A13 == (1.0, 30, 5, 0.5, 20)
assert Z.IMP_BAO_NOREV is True
assert Z.IMP_BAO_A14 == (0.3, 2.2, -0.07, 1.5, 1.0)
assert Z.IMP_BAO_A15 == (0.3, 45, 2.5, 0.5)
assert Z.IMP_BAO_A16 == (1.5, 2.8, 1.5, 1.0)
assert Z.IMP_BAO_A17 == (3.5, 1.5, 1.0)
import ssm_live as _SB
assert _SB.VIRT_BAO_B11 == (1.0, 50, 1.5, 1.0)
assert _SB.VIRT_BAO_B12 == (0.5, 45, 1.5, 0.5)
assert Z.IMP_BAO_A19 == (0.125, -0.87, 1.5, 1.0) and Z.IMP_BAO_A20 is None
assert _SB.SSM_FL_WAIT == (1.3, 0.8, 20)
print("test_bao OK")
