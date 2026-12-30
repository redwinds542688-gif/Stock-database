# 2026-12-30 IMP_NL_IXLOW(只改進版):新多 加權近 30 分創今低 ≥5 次 + 台指比加權弱 ≥0.3 → 不做
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import v1zk_live as Z
assert Z.IMP_NL_IXLOW == (5, -0.3)
ts = ["09:%02d" % i for i in range(40)]
fall = {t: -0.05 * i for i, t in enumerate(ts)}                 # 一路創新低
flat = {t: 0.0 for t in ts}
Z.imp_ix = lambda day: (ts, fall)
Z.imp_txf = lambda day: (100.0, {t: 100 * (1 + (fall[t] - 0.5) / 100) for t in ts})    # 台指比加權弱 0.5
assert Z.imp_nl_ixlow('2026-12-30', '09:39') is True
Z.imp_txf = lambda day: (100.0, {t: 100 * (1 + fall[t] / 100) for t in ts})            # 台指跟加權一樣 → 不擋
assert Z.imp_nl_ixlow('2026-12-30', '09:39') is False
Z.imp_ix = lambda day: (ts, flat)
Z.imp_txf = lambda day: (100.0, {t: 99.0 for t in ts})
assert Z.imp_nl_ixlow('2026-12-30', '09:39') is False                                   # 沒創新低 → 不擋
Z.IMP_NL_IXLOW = None; assert Z.imp_nl_ixlow('2026-12-30', '09:39') is False
assert 'imp_nl_ixlow' in (H / 'yuanta_bridge.py').read_text(encoding='utf-8')
assert 'imp_nl_ixlow' not in (H / 'ssm_live.py').read_text(encoding='utf-8'), '虛擬B 不套'
print('test_nl_ixlow OK')
