# 2026-12-30 VIRT_OS_NARROW(只虛擬B 原空 + 新空):加權過程往上 + 今天寬度最高 ≤ 42% → 不做
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import ssm_live as SS
assert SS.VIRT_OS_NARROW == (0.0, 0.42)
src = (H / 'ssm_live.py').read_text(encoding='utf-8')
assert "if VIRT_OS_NARROW and c['sd'] < 0 and c['typ'] in ('原空', '新空') and _brd:" in src
assert 'OS_NARROW' not in (H / 'v1zk_live.py').read_text(encoding='utf-8'), '改進版(A)不套'
print('test_os_narrow OK')
