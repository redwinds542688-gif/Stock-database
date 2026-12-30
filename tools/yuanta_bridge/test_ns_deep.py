# 2026-12-30 IMP_NS_DEEP(只改進版):新空 今天已比加權弱 ≥4 + 寬度同向數 ≥0 → 不做
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import v1zk_live as Z
assert Z.IMP_NS_DEEP == (-4.0, 0)
ts = ["09:%02d" % i for i in range(30)]
Z.imp_ix = lambda day: (ts, {t: 0.0 for t in ts})
Z._pbar = lambda day, code: [("13:30", 100, 100, 100, 100.0, 1)]
TB = {'2313': [(t, 95.0, 95.2, 94.8, 95.0, 1000) for t in ts]}          # 對昨收 −5%
up = {t: 0.3 + 0.002 * i for i, t in enumerate(ts)}; dn = {t: 0.4 - 0.002 * i for i, t in enumerate(ts)}
assert Z.imp_ns_deep('2026-12-30', '2313', TB, '09:29', up) is True
assert Z.imp_ns_deep('2026-12-30', '2313', TB, '09:29', dn) is False      # 寬度一路轉弱 → 照空
TB2 = {'2313': [(t, 98.0, 98.2, 97.8, 98.0, 1000) for t in ts]}          # 只跌 2% → 不擋
assert Z.imp_ns_deep('2026-12-30', '2313', TB2, '09:29', up) is False
Z.IMP_NS_DEEP = None; assert Z.imp_ns_deep('2026-12-30', '2313', TB, '09:29', up) is False
assert 'imp_ns_deep' in (H / 'yuanta_bridge.py').read_text(encoding='utf-8')
assert 'imp_ns_deep' not in (H / 'ssm_live.py').read_text(encoding='utf-8'), '虛擬B 不套'
print('test_ns_deep OK')
