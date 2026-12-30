# 2026-12-30 IMP_NL_V5(只改進版):新多 近 5 根均量 ≥ 前 30 根 × 3 → 不做
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import v1zk_live as Z
assert Z.IMP_NL_V5 == 3.0
Z._pbar = lambda day, code: []
ts = ["09:%02d" % i for i in range(40)]
calm = {'3051': [(t, 28, 28, 28, 28, 1000) for t in ts]}
spike = {'3051': [(t, 28, 28, 28, 28, 1000 if i < 35 else 5000) for i, t in enumerate(ts)]}
assert Z.imp_nl_v5('2026-12-30', '3051', spike, '09:39') is True
assert Z.imp_nl_v5('2026-12-30', '3051', calm, '09:39') is False
Z.IMP_NL_V5 = None; assert Z.imp_nl_v5('2026-12-30', '3051', spike, '09:39') is False
assert 'imp_nl_v5' in (H / 'yuanta_bridge.py').read_text(encoding='utf-8')
assert 'imp_nl_v5' not in (H / 'ssm_live.py').read_text(encoding='utf-8'), '虛擬B 不套'
print('test_nl_v5 OK')
