# 2026-12-29 IMP_NS_UPNOLOW(強勢盤大盤 30 分沒破今低 + 個股比開盤跌 ≥ 1.5% → 新空不做)
import ast, pathlib
import v1zk_live as Z
hm = lambda v: '%02d:%02d' % divmod(v, 60)
def ix_series(vals):   # 09:00 起每分鐘
    ts = [hm(540 + i) for i in range(len(vals))]; return ts, dict(zip(ts, vals))
def run(vals, tb, t):
    old = Z.imp_ix; Z.imp_ix = lambda day: ix_series(vals)
    try: return Z.imp_ns_upnolow('2026-12-21', 'X', {'X': tb}, t)
    finally: Z.imp_ix = old
tb = [['09:00', 100, 100, 100, 100, 1], ['09:35', 98, 98, 98, 98, 1]]   # 比開盤 −2%
up = [0.5 + 0.03 * i for i in range(40)]                                  # 一路往上,09:35 = +1.55%
assert run(up, tb, '09:35') is True, '大盤一路往上沒破低 + 跌深 → 擋'
dip = list(up); dip[30] = 0.2                                              # 09:30 破今低一次
assert run(dip, tb, '09:35') is False, '近 30 分有破今低 → 不擋'
low = [0.3 + 0.01 * i for i in range(40)]                                  # 加權 < 1%
assert run(low, tb, '09:35') is False, '加權 < 1% → 不擋'
tb2 = [['09:00', 100, 100, 100, 100, 1], ['09:35', 99, 99, 99, 99, 1]]  # 比開盤 −1%
assert run(up, tb2, '09:35') is False, '個股比開盤跌 < 1.5% → 不擋'
old = Z.IMP_NS_UPNOLOW; Z.IMP_NS_UPNOLOW = None
assert run(up, tb, '09:35') is False, '關掉 → 不擋'
Z.IMP_NS_UPNOLOW = old
src = pathlib.Path(__file__).with_name('yuanta_bridge.py').read_text(encoding='utf-8')
assert 'imp_ns_upnolow(day, code' in src and 'IMP_NS_UPNOLOW' in src, '中繼要有同一條'
ast.parse(src)
print('test_ns_upnolow ok')
