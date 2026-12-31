# 2026-12-31 VIRT_OL_IXLOW(只虛擬B 原多):加權近 30 分創新低 ≥ 5 且 離今低 ≤ 0.25 → 不做
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import ssm_live as SS
assert SS.VIRT_OL_IXLOW == (5, 0.25)
src = (H / 'ssm_live.py').read_text(encoding='utf-8')
assert "if VIRT_OL_IXLOW and c['sd'] > 0 and c['typ'] == '原多':" in src
assert 'VIRT_OL_IXLOW =' not in (H / 'v1zk_live.py').read_text(encoding='utf-8')
print('test_ol_ixlow_b OK')
