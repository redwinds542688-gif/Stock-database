# 2026-12-30 IMP_OS_LOWDUMP:原空 貼今低 + 比加權15 5 分內急殺 → 不做(只改進版;虛擬B 不套)
import pathlib, sys
H = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import v1zk_live as Z
assert Z.IMP_OS_LOWDUMP == (0.2, -0.9)
ts = ["09:%02d" % i for i in range(60)]
Z.imp_ix = lambda day: (ts, {t: 0.0 for t in ts})          # 加權不動 → 比加權15 = 個股近 15 分 %
def mk(path):
    return {'1815': [(ts[i], p, p + 0.2, p - 0.05, p, 1000) for i, p in enumerate(path)]}
flat_then_dump = [100.0] * 50 + [100 - 0.3 * k for k in range(1, 11)]      # 最後 10 根急殺 3% → 貼今低、5 分內比加權再掉 1.5
slow = [100 - 0.03 * i for i in range(60)]                                 # 慢慢跌:貼低但 5 分內沒有急殺
assert Z.imp_os_lowdump('2026-12-30', '1815', mk(flat_then_dump), '09:59') is True
assert Z.imp_os_lowdump('2026-12-30', '1815', mk(slow), '09:59') is False
bounce = flat_then_dump[:55] + [flat_then_dump[54] + 0.5 * k for k in range(1, 6)]   # 急殺後彈離低點 → 區間位置 > 0.2
assert Z.imp_os_lowdump('2026-12-30', '1815', mk(bounce), '09:59') is False
Z.IMP_OS_LOWDUMP = None
assert Z.imp_os_lowdump('2026-12-30', '1815', mk(flat_then_dump), '09:59') is False
src = (H / 'yuanta_bridge.py').read_text(encoding='utf-8'); assert 'imp_os_lowdump' in src
ss = (H / 'ssm_live.py').read_text(encoding='utf-8'); assert 'imp_os_lowdump' not in ss, '虛擬B 不套'
print('test_os_lowdump OK')
