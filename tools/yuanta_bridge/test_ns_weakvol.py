# 2026-12-29 IMP_NS_WEAKVOL(新空比大盤弱又沒量不做)
import pathlib
import v1zk_live as Z
def run(px_now, ix_now, vols_recent, vol_base=1000):
    pb = [['13:%02d' % i, 100, 100, 100, 100, vol_base] for i in range(40)]
    tb = [['09:%02d' % i, 100, 100, 100, px_now, vr] for i, vr in enumerate(vols_recent)]
    t = tb[-1][0]
    o1, o2, o3 = Z.imp_ix, Z.prev_bars, Z.prev_day
    Z.imp_ix = lambda day: ([t], {t: ix_now}); Z.prev_bars = lambda pd, codes: {'X': pb}; Z.prev_day = lambda day, cfg: '2026-12-18'
    try: return Z.imp_ns_weakvol('2026-12-21', 'X', {'X': tb}, t)
    finally: Z.imp_ix, Z.prev_bars, Z.prev_day = o1, o2, o3
assert run(98.0, 1.3, [300] * 5) is True, '比大盤 −3.3%、量倍5 0.3 → 擋'
assert run(98.0, 1.3, [1000] * 5) is False, '有量 → 不擋'
assert run(99.5, 1.3, [300] * 5) is False, '比大盤只弱 1.8% → 不擋'
old = Z.IMP_NS_WEAKVOL; Z.IMP_NS_WEAKVOL = None
assert run(98.0, 1.3, [300] * 5) is False, '關掉 → 不擋'
Z.IMP_NS_WEAKVOL = old
src = pathlib.Path(__file__).with_name('yuanta_bridge.py').read_text(encoding='utf-8')
assert 'imp_ns_weakvol(day, code' in src, '中繼要有同一條'
print('test_ns_weakvol ok')
