# 2026-12-29 IMP_L_HIPT(追在今高 + 大盤 PT 上升 → 這檔今天不再做多)
import pathlib
import v1zk_live as Z
def run(off_high, pt_now, pt_3ago):
    old = Z.imp_mkt_pt
    Z.imp_mkt_pt = lambda day, t: pt_now if t == '09:24' else pt_3ago
    hi = 50.0; c = hi / (1 + off_high / 100)
    tb = [['09:20', c, hi, c, c, 1], ['09:24', c, c, c, c, 1]]
    try: return Z.imp_l_hipt('2026-12-29', 'X', {'X': tb}, '09:24')
    finally: Z.imp_mkt_pt = old
assert run(0.0, 0.40, 0.29) is True, '在今高 + PT 升 0.11 → 擋'
assert run(0.0, 0.40, 0.38) is False, 'PT 只升 0.02 → 不擋'
assert run(0.5, 0.40, 0.29) is False, '離今高 0.5%、PT 只升 0.11 → 不擋'
assert run(0.5, 0.40, 0.15) is True, '第二段:PT 暴增 0.25 → 離今高 0.5% 也擋'
assert run(0.9, 0.40, 0.15) is False, '第二段:離今高 0.9% → 不擋'
assert run(0.0, 0.10, 0.20) is False, 'PT 下降 → 不擋'
old = Z.IMP_L_HIPT; Z.IMP_L_HIPT = None
assert run(0.0, 0.40, 0.29) is False, '關掉 → 不擋'
Z.IMP_L_HIPT = old
src = pathlib.Path(__file__).with_name('yuanta_bridge.py').read_text(encoding='utf-8')
assert 'imp_l_hipt(day, code' in src and '_hipt' in src, '中繼要有同一條、當天記住擋過的股票'
lv = pathlib.Path(__file__).with_name('v1zk_live.py').read_text(encoding='utf-8')
assert '_hpb.add(x["code"])' in lv, '回測要當天記住擋過的股票'
print('test_l_hipt ok')
