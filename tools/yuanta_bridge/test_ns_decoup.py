# 2026-12-30 VIRT_NS_DECOUP(只虛擬B):新空 個股和加權 30 分不同步 + 加權各時段都在跌 → 不做
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import ssm_live as SS
assert SS.VIRT_NS_DECOUP == (0.0, -4)
src = (H / 'ssm_live.py').read_text(encoding='utf-8')
assert "if VIRT_NS_DECOUP and c['sd'] < 0 and c['typ'] == '新空':" in src
lv = (H / 'v1zk_live.py').read_text(encoding='utf-8'); assert 'NS_DECOUP' not in lv, '改進版(A)不套'
print('test_ns_decoup OK')
