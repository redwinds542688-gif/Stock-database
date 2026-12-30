# 2026-12-30 VIRT_OL_VTOP(只虛擬B 原多):加權近 30 分創新低 ≥ 5 次 且 離今高 ≤ 0.07 → 不做
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import ssm_live as SS
assert SS.VIRT_OL_VTOP == (5, 0.07)
src = (H / 'ssm_live.py').read_text(encoding='utf-8')
assert "if VIRT_OL_VTOP and c['sd'] > 0 and c['typ'] == '原多':" in src
assert 'VIRT_OL_VTOP =' not in (H / 'v1zk_live.py').read_text(encoding='utf-8'), '改進版(A)不套'
print('test_ol_vtop OK')
