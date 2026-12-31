# 2026-12-31 VIRT_OL_BR15(只虛擬B 原多):寬度近 15 分上升 ≥ 0.30 → 不做
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import ssm_live as SS
assert SS.VIRT_OL_BR15 == 0.30 and SS.VIRT_OS_NARROW == (0.0, 0.45)
src = (H / 'ssm_live.py').read_text(encoding='utf-8')
assert "if VIRT_OL_BR15 and c['sd'] > 0 and c['typ'] == '原多':" in src
assert 'VIRT_OL_BR15 =' not in (H / 'v1zk_live.py').read_text(encoding='utf-8')
print('test_ol_br15 OK')
