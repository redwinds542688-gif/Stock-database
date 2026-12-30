# 2026-12-22 20:00 時時監控版:中繼 ssm_auto_tick(進場 25 萬能買幾張 / 超額 / 太晚不追 / 同檔不重複 / 出場標記 / 加碼)+ 引擎 ssm_round(只推剛收完那幾根)
import sys, json, tempfile, pathlib, datetime as dt, types, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuanta_bridge as YB, trader as TR
TR.SSM_AUTO = True   # 2026-12-24 13:32 主導換回改進版後 SSM_AUTO 預設關,這裡測時時監控版自動下單本身
TR.MIX_LIVE = False   # 2026-12-30 主導$ 改用虛擬C:這裡測時時監控版自動下單本身(虛擬C 比對在 test_mix_gate)
tmp = pathlib.Path(tempfile.mkdtemp()); (tmp / 'engine_data' / 'ssm_log').mkdir(parents=True)
YB.HERE = tmp; YB.FAMILY = False
NOW = [dt.datetime(2026, 12, 23, 10, 0, 20)]; YB.now_tw = lambda: NOW[0]
logs = []; YB.log = lambda *a: logs.append(' '.join(map(str, a)))
class T:
    enabled = True; killed = False; pnl = 0; max_loss = 35000; max_pos = 12
    def __init__(s): s.positions = {}; s.calls = []; s.adds = []; s.last_px = {}; s.saved = 0
    def unreal_pnl(s): return 0
    def save_state(s): s.saved += 1
    def force_enter(s, code, d, lots, tp, sl, mkt, cid, ref, px, mode=None, sig=None, nl=None, card=None, sig_t=None, fast=None, ob=None, dly=None, ssm=None, ssm_typ=None):
        s.calls.append((code, d, lots, mode, nl, fast, ssm, ssm_typ)); s.positions[code] = {"code": code, "entry": sig, "qty": lots, "dir": d, "state": "持倉中", "ssm": ssm, "ssm_typ": ssm_typ}; return True, "ok"
    def imp_add(s, code, d, lots, sig=None, ssm=False):
        s.adds.append((code, d, lots, ssm)); s.positions[code]["add_tag"] = "F1"; return True, "ok"
cls = [v for v in vars(YB).values() if isinstance(v, type) and hasattr(v, 'ssm_auto_tick')][0]
B = types.SimpleNamespace(trader=T(), codes=[], pending_sub=[], mkt_of_code=lambda c: 'TWSE', imp_auto_lots=cls.imp_auto_lots)
fn = tmp / 'engine_data' / 'ssm_log' / '2026-12-23_notes.jsonl'; fa = tmp / 'engine_data' / 'ssm_log' / '2026-12-23_acts.jsonl'
fn.write_text('\n'.join(json.dumps(n, ensure_ascii=False) for n in [
    dict(t='09:59', sent='10:00', code='2303', sd=-1, e=30.0, typ='新空'),     # 20 萬分級:30 元 3 張
    dict(t='09:59', sent='10:00', code='2408', sd=1, e=300.0, typ='原多'),     # 超額 1 張(> 20 萬)
    dict(t='09:59', sent='10:00', code='2330', sd=1, e=380.0, typ='原多'),     # 第二筆超額 → 不做
    dict(t='09:59', sent='10:00', code='2303', sd=-1, e=30.0, typ='速空'),     # 同檔已有部位 → 不做
    dict(t='09:50', sent='09:51', code='6770', sd=1, e=47.0, typ='速多'),      # 太晚 → 不追
    dict(t='09:59', sent='10:00', code='1301', sd=1, e=56.0, typ='XX')]) + '\n', encoding='utf-8')
cls.ssm_auto_tick(B, '2026-12-23'); c = B.trader.calls
assert [x[:3] for x in c] == [('2303', -1, 3), ('2408', 1, 1)], (c, logs)
assert c[0][4] == 1 and c[0][6] == '2303|-1|09:59|新空' and c[0][7] == '新空' and c[1][4] is None, c
assert B.trader.positions['2408'].get('imp_ov') and B.trader.positions['2303']['ssm_lots'] == 3
B._ss_at = 0; cls.ssm_auto_tick(B, '2026-12-23'); assert len(B.trader.calls) == 2, '重複處理'
# 出場 / 加碼
NOW[0] = dt.datetime(2026, 12, 23, 10, 6, 10)
fa.write_text('\n'.join(json.dumps(a, ensure_ascii=False) for a in [
    dict(kind='add', code='2303', sd=-1, t0='09:59', typ='新空', at='10:05', px=29.9, sent='10:06'),
    dict(kind='exit', code='2408', sd=1, t0='09:59', typ='原多', at='10:05', px=298.0, why='原多進場錯誤早出', sent='10:06'),
    dict(kind='exit', code='9999', sd=1, t0='09:59', typ='原多', at='10:05', px=1.0, why='x', sent='10:06')]) + '\n', encoding='utf-8')
B.trader.positions['2303']['qty'] = 2   # 2026-12-23 使用者「改」:指令 3 張、額度只夠成交 2 張 → 加碼照實際 2 張(正文 4906)
B._ss_at = 0; cls.ssm_auto_tick(B, '2026-12-23')
assert B.trader.adds == [('2303', -1, 2, True)], (B.trader.adds, logs)
assert B.trader.positions['2408'].get('ssm_x') == '原多進場錯誤早出', B.trader.positions['2408']
au = [json.loads(l) for l in (tmp / 'engine_data' / 'ssm_log' / '2026-12-23_auto.jsonl').read_text(encoding='utf-8').splitlines()]
assert any(a['k'].startswith('exit|9999') and not a['ok'] for a in au), au
# 關掉就不做
TR.SSM_AUTO = False; B2 = types.SimpleNamespace(trader=T(), codes=[], pending_sub=[], mkt_of_code=lambda c: 'TWSE', imp_auto_lots=cls.imp_auto_lots)
fn2 = tmp / 'engine_data' / 'ssm_log' / '2026-12-24_notes.jsonl'; fn2.write_text(json.dumps(dict(t='09:59', sent='10:00', code='2303', sd=-1, e=30.0, typ='新空')) + '\n')
NOW[0] = dt.datetime(2026, 12, 24, 10, 0, 20); cls.ssm_auto_tick(B2, '2026-12-24'); assert not B2.trader.calls; TR.SSM_AUTO = True
print('時時監控版 中繼 OK')
# 引擎 ssm_round:只推剛收完(最多補前 2 根)的進場、出場 / 加碼只寫一次
import ssm_live as L
L.Z.HERE = tmp
C = [dict(code='2303', sd=-1, t='10:04', typ='新空', e=30.0, y=31.0, exit=None, add=None, path=[]),
     dict(code='2408', sd=1, t='09:40', typ='原多', e=300.0, y=290.0, exit=('10:04', 298.0, '原多進場錯誤早出'), add=None, path=[]),
     dict(code='1301', sd=1, t='10:03', typ='新多', e=56.0, y=55.0, exit=('10:04', 55.0, '停損3%'), add=('10:04', 56.1), path=[])]
L.compute = lambda day, hm, cfg=None, codes=None: C
L.ssm_round('2026-12-25', '10:05', {}, log=lambda *a: None)
N = [json.loads(l) for l in (tmp / 'engine_data' / 'ssm_log' / '2026-12-25_notes.jsonl').read_text(encoding='utf-8').splitlines()]
A = [json.loads(l) for l in (tmp / 'engine_data' / 'ssm_log' / '2026-12-25_acts.jsonl').read_text(encoding='utf-8').splitlines()]
assert [n['code'] for n in N] == ['2303', '1301'], N          # 09:40 那筆太舊不推
assert [(a['kind'], a['code']) for a in A] == [('add', '1301')], A   # 2408 沒推進場 → 出場不寫;1301 停損由 trader 管
L.ssm_round('2026-12-25', '10:05', {}, log=lambda *a: None)
assert len((tmp / 'engine_data' / 'ssm_log' / '2026-12-25_notes.jsonl').read_text(encoding='utf-8').splitlines()) == 2
print('時時監控版 引擎指令 OK')
# 2026-12-23 00:35 使用者「改」:原多 ⑥ 超過 +5% 時,最近 15 分鐘比加權多漲 ≤ 3% 放行
import ssm_live as _SL
assert _SL.range_ok_x('原多', {'比加權15': 1.8}) and _SL.range_ok_x('原多', {'比加權15': 3.0})
assert not _SL.range_ok_x('原多', {'比加權15': 5.83}) and not _SL.range_ok_x('原多', {}) and not _SL.range_ok_x('新空', {'比加權15': 0.5})
_sv = _SL.SSM_OL_R6_B15; _SL.SSM_OL_R6_B15 = None; assert not _SL.range_ok_x('原多', {'比加權15': 1.0}); _SL.SSM_OL_R6_B15 = _sv
print("原多 ⑥ 放寬(非急拉)OK")
# 2026-12-23 12:41 使用者「改」:反手離上一筆平倉價超過 1.5% 不做
_p = [dict(code='2327', sd=-1, exit=['10:24', 317.0, 'x'])]
assert _SL.rev_far(dict(code='2327', sd=1, t='10:52', e=326.0), _p)        # +2.84% → 擋
assert not _SL.rev_far(dict(code='2327', sd=1, t='10:52', e=320.0), _p)    # +0.95% → 可以
assert not _SL.rev_far(dict(code='2327', sd=1, t='10:20', e=326.0), _p)    # 還沒出場 → 不算
assert not _SL.rev_far(dict(code='2327', sd=-1, t='10:52', e=310.0), _p)   # 同方向不算
assert not _SL.rev_far(dict(code='2330', sd=1, t='10:52', e=326.0), _p)
# 13:04:出場後 個股 + 加權 + 台指 都破新低 → 反手做空超過 1.5% 也放行
_TB = {'2408': [('10:00', 382, 383, 380, 382, 1), ('10:05', 382, 382.5, 381, 382, 1), ('10:11', 380, 380.5, 377.5, 378, 1), ('10:50', 371, 371, 369, 369.5, 1)]}   # (t, 開, 高, 低, 收, 量)
_M = {'10:00': {'加權': 0.8, '台指': 0.7}, '10:05': {'加權': 0.7, '台指': 0.6}, '10:11': {'加權': 0.5, '台指': 0.4}, '10:50': {'加權': -0.1, '台指': -0.1}}
_p2 = [dict(code='2408', sd=1, exit=['10:05', 382.0, 'x'])]
assert not _SL.rev_far(dict(code='2408', sd=-1, t='10:50', e=369.5), _p2, _TB, _M)   # 三個都破新低 → 放行
_M2 = dict(_M); _M2['10:11'] = {'加權': 0.9, '台指': 0.4}; _M2['10:50'] = {'加權': 0.9, '台指': -0.1}
assert _SL.rev_far(dict(code='2408', sd=-1, t='10:50', e=369.5), _p2, _TB, _M2)      # 加權沒破 → 擋
_TB3 = {'2408': [('10:00', 382, 383, 380, 382, 1), ('10:05', 382, 382.5, 381, 382, 1), ('10:11', 381, 381.5, 380.5, 381, 1), ('10:50', 371, 371, 369, 369.5, 1)]}
assert not _SL.rev_far(dict(code='2408', sd=-1, t='10:50', e=369.5), _p2, _TB3, _M)   # 10:50 個股破低 369 < 380 → 放行
_TB4 = {'2408': [('10:00', 382, 383, 368, 382, 1), ('10:05', 382, 382.5, 381, 382, 1), ('10:50', 371, 371, 369, 369.5, 1)]}
assert _SL.rev_far(dict(code='2408', sd=-1, t='10:50', e=369.5), _p2, _TB4, _M)   # 個股沒破出場前低 368 → 擋
print("反手離平倉價 OK")
# 大跌日新多(SSM_NL_CRASH)
assert _SL.nl_crash('新多', {'盤加權': -3.2061, '盤台指減加權': -0.1155})       # 12/23 兆赫 → 擋
assert not _SL.nl_crash('新多', {'盤加權': -4.2664, '盤台指減加權': 0.8462})    # 12/07 啟碁 台指強 → 放行
assert not _SL.nl_crash('新多', {'盤加權': -2.5915, '盤台指減加權': -0.0592})   # 12/15 合勤控 跌不到 3% → 放行
assert not _SL.nl_crash('新空', {'盤加權': -3.5, '盤台指減加權': -0.5})         # 只管新多
assert not _SL.nl_crash('新多', {'盤加權': None, '盤台指減加權': -0.5})
print("大跌日新多 OK")
# 2026-12-23 14:56 使用者「急殺 1%」→ 15:42「改1.5%」:中繼 ssm_rush_tick 看逐筆判急殺 → trader.ssm_rush(訊號價 −1.5% 取檔)
import collections, time
class _TR:
    def __init__(s): s.positions = {}; s.r = []
    def ssm_rush(s, code, px): s.r.append((code, px)); return True, 'ok'
_t = _TR(); _t.positions['2455'] = {'state': TR.ENTERING, 'ssm': 'k', 'order': {'purpose': '進場', 'filled': 0, 'no': 'J1', 'price': 302.5}}
_base = [(f'09:{m:02d}:{s_:02d}', 304.0, 2, 304.0, 304.5) for m in range(13, 18) for s_ in range(0, 60, 5)]   # 平常:主動賣每 5 秒 2 張
_crash = [('09:19:00', 303.0, 14, 303.0, 304.0), ('09:19:02', 302.5, 16, 302.5, 303.0), ('09:19:03', 302.0, 34, 302.0, 302.5), ('09:19:03', 301.0, 49, 301.0, 301.5)]
_B = types.SimpleNamespace(trader=_t, rt_ticks={'2455': collections.deque(_base + _crash)}, _ss_sig={'2455': {'e': 304.0, 'sd': -1, 'at': time.time(), 'ts': 9 * 3600 + 19 * 60 + 2}})
cls.ssm_rush_tick(_B); assert _t.r == [('2455', 299.5)], _t.r   # 1.5%:304 × 0.985 = 299.44 → 往上取檔 299.5
_B._sr_at = 0; cls.ssm_rush_tick(_B); assert len(_t.r) == 1, '只做一次'
# 沒急殺(主動賣普通)→ 不動
_t2 = _TR(); _t2.positions['2455'] = {'state': TR.ENTERING, 'ssm': 'k', 'order': {'purpose': '進場', 'filled': 0, 'no': 'J1', 'price': 302.5}}
_B2 = types.SimpleNamespace(trader=_t2, rt_ticks={'2455': collections.deque(_base + [('09:19:03', 302.0, 3, 302.0, 302.5)])}, _ss_sig={'2455': {'e': 304.0, 'sd': -1, 'at': time.time(), 'ts': 9 * 3600 + 19 * 60 + 2}})
cls.ssm_rush_tick(_B2); assert _t2.r == [], _t2.r
print("急殺判定 OK")
# 2026-12-23 16:36 使用者「改」:台指期漲跌 % 的昨天價改用結算價(13:44 那根 OHLC 平均)
import v1zk_live as _Z
assert _Z.txf_settle([{"time": "13:44", "open": "38913", "high": "38953", "low": "38889", "close": "38952"}]) == 38927.0
print("台指期結算價 OK")
# 2026-12-23 22:58 使用者「改」:虛擬A 額度照實盤鐵律 ⑤(已成交進出金額 + 持倉漲停預留 + 新單 (價 + 漲停) × 張數 ≤ 500 萬)
_rb = _SL.Z.read_bars
try:
    _bars = {f"A{i}": [(f"09:{m:02d}", 190.0, 190.0, 190.0, 190.0, 1) for m in range(0, 60)] for i in range(14)}
    _SL.Z.read_bars = lambda day, cfg, upto=None: _bars
    _C = [dict(code=f"A{i}", t="09:10", typ="原空", sd=-1, e=190.0, y=190.0, exit=None, add=None) for i in range(14)]
    _v = _SL.ssm_virt("2026-12-23", "13:31", {}, names={}, C=_C)
    # 一張 190 + 漲停 209 = 39.9 萬 → 500 萬最多 12 張(12 檔名額也剛好 12)
    assert len(_v["bt"]) == 12, len(_v["bt"])
    _C2 = [dict(code=f"A{i}", t="09:10", typ="原空", sd=-1, e=190.0, y=190.0, exit=["09:20", 190.0, "x"], add=None) for i in range(12)] + \
          [dict(code="A12", t="09:30", typ="原空", sd=-1, e=190.0, y=190.0, exit=None, add=None)]
    _v2 = _SL.ssm_virt("2026-12-23", "13:31", {}, names={}, C=_C2)
    # 09:20 全部平倉後,今天已成交 12 × (19 + 19) 萬 = 456 萬,剩 44 萬 ≥ 39.9 萬 → 還能 1 張
    assert len(_v2["bt"]) == 13, len(_v2["bt"])
    _C2[-1]["t"] = "09:30"; _C2.append(dict(code="A13", t="09:31", typ="原空", sd=-1, e=190.0, y=190.0, exit=None, add=None))
    _v3 = _SL.ssm_virt("2026-12-23", "13:31", {}, names={}, C=_C2)
    assert len(_v3["bt"]) == 13, len(_v3["bt"])   # 第 14 檔額度不夠(舊算法只看持倉進場金額會放行)
finally:
    _SL.Z.read_bars = _rb
print("虛擬A 額度照鐵律 ⑤ OK")
# 2026-12-24 使用者「改」:速多 ① OBV減Oc < 0 且 量倍5 < 0.8、② 寬度近15 ≥ 30 且 量倍5 < 0.8 → 不做
import ssm_live as _S
assert _S.fast_block('速多', {'OBV減Oc': -0.14, '量倍5': 0.75, '盤寬度近15': -16.9}) == '速多OBV在長均下又沒量'   # 12/24 盟立
assert _S.fast_block('速多', {'OBV減Oc': 1.34, '量倍5': 0.34, '盤寬度近15': 35.8}) == '速多寬度暴衝又沒量'     # 12/24 華通
assert _S.fast_block('速多', {'OBV減Oc': 1.77, '量倍5': 0.58, '盤寬度近15': -5.3}) is None                     # 12/03 南亞 贏單
assert _S.fast_block('速多', {'OBV減Oc': 1.0, '量倍5': 1.36, '盤寬度近15': 35.3}) is None                      # 12/08 聯電 有量
assert _S.fast_block('新多', {'OBV減Oc': -1.0, '量倍5': 0.3, '盤寬度近15': 40}) is None                        # 只管速多
_o = _S.SSM_FAST_OBV; _S.SSM_FAST_OBV = None; assert _S.fast_block('速多', {'OBV減Oc': -0.14, '量倍5': 0.75, '盤寬度近15': 0}) is None; _S.SSM_FAST_OBV = _o
print("速多 OBV / 寬度暴衝 沒量不做 OK")
# 2026-12-24 21:19 使用者「改」:新空 逆族群放量出(比族群15 ≥ 0.8 且 大盤量近15倍 ≥ 1.7,連 2 根)
import tempfile as _tf, industry_map as _IM
from pathlib import Path as _P2
_h = _P2(_tf.mkdtemp()); (_h / 'kline_mktvol').mkdir(); _oH = _S.Z.HERE; _S.Z.HERE = _h
_mv = "time,vol,amt,trades,buy_n,buy_q,sell_n,sell_q,cum_vol,cum_amt\n" + "".join(f"{9 + (m // 60):02d}:{m % 60:02d},{100 if m < 16 else 200},,,,,,,0,\n" for m in range(1, 31))
(_h / 'kline_mktvol' / '2026-12-25.csv').write_text(_mv)   # 09:16~09:30 每分鐘 200 張、09:01~09:15 100 張 → 09:30 量近15倍 = 2.0
_oI = dict(_IM.IND); _IM.IND.update({'T1': '99', 'T2': '99', 'T3': '99'})
try:
    _bars = lambda p: [(f"09:{m:02d}", p(m), p(m), p(m), p(m), 1) for m in range(0, 31)]
    _TB = {'T1': _bars(lambda m: 100.0), 'T2': _bars(lambda m: 100.0 - (m >= 15) * (m - 14) * 0.1), 'T3': _bars(lambda m: 100.0 - (m >= 15) * (m - 14) * 0.1)}
    _S.gv_prepare('2026-12-25', _TB)
    assert _S.gv_hit('2026-12-25', 'T1', '09:30'), _S._GVC   # 族群跌 1.6%、T1 不動 → 比族群 +1.6、大盤量 2 倍
    assert not _S.gv_hit('2026-12-25', 'T2', '09:30')        # 跟著族群跌
    _S.SSM_NS_GV, _og = None, _S.SSM_NS_GV
    assert not _S.gv_hit('2026-12-25', 'T1', '09:30'); _S.SSM_NS_GV = _og
    _S.gv_prepare('2026-12-25', {'T1': _TB['T1'], 'T2': _TB['T2']})   # 同族群其他只有 1 檔 → 不算
    assert not _S.gv_hit('2026-12-25', 'T1', '09:30')
finally:
    _S.Z.HERE = _oH; _IM.IND.clear(); _IM.IND.update(_oI)
print("新空 逆族群放量出 OK")
# 2026-12-24 23:04 使用者「改」:新空 沒量急崩不加碼(寬度 10 分崩 ≥ 25 且 大盤量近15倍 < 0.7)
_S._GVC.clear(); _S._GVC['2026-12-26'] = ({}, {'10:00': 0.62}, {'09:57': 60.0, '10:00': 50.0, '10:07': 28.9})
assert _S.add_crash('2026-12-26', '10:07')                     # 60 → 28.9 崩 31 點、量 0.62
_S._GVC['2026-12-26'] = ({}, {'10:00': 0.9}, {'09:57': 60.0, '10:07': 28.9}); assert not _S.add_crash('2026-12-26', '10:07')   # 有量
_S._GVC['2026-12-26'] = ({}, {}, {'09:17': 60.0, '09:27': 28.9}); assert not _S.add_crash('2026-12-26', '09:27')                 # 開盤 30 分內沒有大盤量 → 不擋
_S._GVC['2026-12-26'] = ({}, {'10:00': 0.5}, {'09:57': 40.0, '10:07': 28.9}); assert not _S.add_crash('2026-12-26', '10:07')    # 只崩 11 點
_o2 = _S.SSM_NS_ADD_CRASH; _S.SSM_NS_ADD_CRASH = None; _S._GVC['2026-12-26'] = ({}, {'10:00': 0.62}, {'09:57': 60.0, '10:07': 28.9}); assert not _S.add_crash('2026-12-26', '10:07'); _S.SSM_NS_ADD_CRASH = _o2
_S._GVC.clear()
print("新空 沒量急崩不加碼 OK")
# 2026-12-25 01:09 使用者「改」:沒量急崩不開新空(SSM_NS_NEW_CRASH,同 add_crash 條件)
assert _S.SSM_NS_NEW_CRASH is True
print("沒量急崩不開新空 開關 OK")
# 2026-12-26 22:07 使用者「好」:時時監控版 跨天比 + 大環境 三條(速多 / 新空 / 原空)
assert _S.SSM_X1226 is True
_rr = lambda P, R: dict(P=P, R=R)
assert any(f(_rr({'跟動15': 0.3, '盤台指減加權斜5': -0.3}, {})) for f in _S.FILT['速多'])
assert not any(f(_rr({'跟動15': 0.9, '盤台指減加權斜5': -0.3, '量倍5': 0}, {'相對變15OBV減Ob': 1})) for f in _S.FILT['速多'])
assert any(f(_rr({'盤台指減加權斜5': -0.2}, {'相對變15Ka斜': 0.1})) for f in _S.FILT['新空'])
assert not any(f(_rr({'盤台指減加權斜5': 0.2}, {'相對變15Ka斜': 0.1})) for f in _S.FILT['新空'])
assert any(f(_rr({'盤加權': -2.0}, {'相對變15區間位置': 0.0})) for f in _S.FILT['原空'])
assert not any(f(_rr({'盤加權': -1.0}, {'相對變15區間位置': 0.0})) for f in _S.FILT['原空'])
print("時時監控版 跨天比 + 大環境 三條 OK")
# 2026-12-26 22:41 使用者「都加」:時時監控版 同一天比 + 大環境 三條(新空 ×2 / 新多)
assert _S.SSM_X1226B is True
assert not any(f(_rr({'對昨收': -1.5, '盤台指減加權斜5': 0, 'OBV減Oc': 9, '盤寬度': 99}, {'前走勢加權反彈': 2.0, '相對變15Ka斜': 9})) for f in _S.FILT['新空'])   # 2026-12-27 ④ 關
assert not any(f(_rr({'盤台指減加權': -0.3, '盤台指減加權斜5': 0, 'OBV減Oc': 9, '盤寬度': 99}, {'減中位Ka斜': 0.7, '相對變15Ka斜': 9})) for f in _S.FILT['新空'])   # 2026-12-27 ⑤ 關
assert any(f(_rr({'Ob減Oc': 1.0, '盤台指': -0.8}, {})) for f in _S.FILT['新多'])
assert not any(f(_rr({'Ob減Oc': 1.0, '盤台指': -0.2, '比加權15': 0, 'OBV減Ob': 0}, {'相對對昨收': 0, '減中位Ka離Kb': 1})) for f in _S.FILT['新多'])
print("時時監控版 同一天比 + 大環境 三條 OK")
