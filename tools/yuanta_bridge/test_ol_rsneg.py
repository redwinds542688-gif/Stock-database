# 2026-12-29 IMP_OL_RSNEG(原多比大盤弱不做)
import pathlib
import v1zk_live as Z
def run(stock_now, ix_now, prev_close=100.0):
    o1, o2, o3 = Z.imp_ix, Z.prev_bars, Z.prev_day
    Z.imp_ix = lambda day: (['10:00'], {'10:00': ix_now})
    Z.prev_bars = lambda pd, codes: {'X': [['13:30', prev_close, prev_close, prev_close, prev_close, 1]]}
    Z.prev_day = lambda day, cfg: '2026-12-04'
    try: return Z.imp_ol_rsneg('2026-12-07', 'X', {'X': [['10:00', stock_now, stock_now, stock_now, stock_now, 1]]}, '10:00')
    finally: Z.imp_ix, Z.prev_bars, Z.prev_day = o1, o2, o3
assert run(94.5, -3.36) is True, '比大盤 −2.14% → 擋'
assert run(102.0, 1.0) is False, '比大盤 +1% → 不擋'
assert run(100.9, 1.0) is True, '比大盤 −0.1% → 擋'
old = Z.IMP_OL_RSNEG; Z.IMP_OL_RSNEG = None
assert run(94.5, -3.36) is False, '關掉 → 不擋'
Z.IMP_OL_RSNEG = old
src = pathlib.Path(__file__).with_name('yuanta_bridge.py').read_text(encoding='utf-8')
assert 'imp_ol_rsneg(day, code' in src, '中繼要有同一條'
print('test_ol_rsneg ok')
