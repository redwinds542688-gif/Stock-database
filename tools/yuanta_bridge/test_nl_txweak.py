# 2026-12-30 VIRT_NL_TXWEAK(只虛擬B 新多):台指減加權 ≤ −0.3 且 近 5 分變化 ≤ −0.1 → 不做
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import ssm_live as SS
assert SS.VIRT_NL_TXWEAK == (-0.3, -0.1)
src = (H / 'ssm_live.py').read_text(encoding='utf-8')
assert "if VIRT_NL_TXWEAK and c['sd'] > 0 and c['typ'] == '新多':" in src
assert 'NL_TXWEAK' not in (H / 'v1zk_live.py').read_text(encoding='utf-8'), '改進版(A)不套'
print('test_nl_txweak OK')
