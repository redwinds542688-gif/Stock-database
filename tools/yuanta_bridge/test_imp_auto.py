# 2026-12-17 13:49 改進版自動進場(imp_auto_tick):主導$ 張數 / 超額 / 太晚不追 / 每則只做一次
import sys, json, tempfile, pathlib, datetime as dt, types
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuanta_bridge as YB
import trader as _TRA; _TRA.IMP_AUTO = True   # 2026-12-22 時時監控版接手後 IMP_AUTO 預設關,這裡測改進版自動進場本身
_TRA.MIX_LIVE = False   # 2026-12-30 主導$ 改用虛擬C 後 MIX_LIVE 預設開,這裡測改進版自動進場本身(虛擬C 比對在 test_mix_gate)
tmp = pathlib.Path(tempfile.mkdtemp()); (tmp/'engine_data'/'imp_log').mkdir(parents=True)
YB.HERE = tmp; YB.FAMILY = False
NOW = [dt.datetime(2026,12,17,10,0,30)]
YB.now_tw = lambda: NOW[0]
logs = []; YB.log = lambda *a: logs.append(' '.join(map(str,a)))
class T:
    enabled=True; killed=False; pnl=0; max_loss=28000; max_pos=12
    def __init__(s): s.positions={}; s.calls=[]; s.last_px={}
    def unreal_pnl(s): return 0
    def force_enter(s, code, d, lots, tp, sl, mkt, cid, ref, px, mode=None, sig=None, nl=None, card=None, sig_t=None, fast=None, ob=None, dly=None):
        s.calls.append((code,d,lots,mode,sig,nl)); s.positions[code]={"entry":sig,"qty":lots}; return True,"ok"
B = types.SimpleNamespace(trader=T(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE')
f = YB.Bridge.imp_auto_tick if hasattr(YB,'Bridge') else None
cls = [v for v in vars(YB).values() if isinstance(v,type) and hasattr(v,'imp_auto_tick')][0]
B.imp_auto_lots = cls.imp_auto_lots
notes = [dict(t='09:59',sent='10:00',code='2313',sd=1,e=180.0,nw=True), dict(t='09:59',sent='10:00',code='4958',sd=1,e=300.0,nw=True),
         dict(t='09:59',sent='10:00',code='2327',sd=1,e=345.0,nw=True), dict(t='09:59',sent='10:00',code='1605',sd=-1,e=28.8,nw=False),
         dict(t='09:40',sent='09:41',code='9999',sd=1,e=50.0,nw=True)]
(tmp/'engine_data'/'imp_log'/'2026-12-17_notes.jsonl').write_text('\n'.join(json.dumps(n) for n in notes))
cls.imp_auto_tick(B, '2026-12-17')

print((tmp/'engine_data'/'imp_log'/'2026-12-17_auto.jsonl').read_text())
B._ia_at=0; NOW[0]=dt.datetime(2026,12,17,10,0,40); n0=len(B.trader.calls); cls.imp_auto_tick(B,'2026-12-17'); assert len(B.trader.calls)==n0, '重複處理'
assert [c[:3] for c in B.trader.calls]==[('1605',-1,3),('2313',1,1),('2327',1,1)] and B.trader.calls[1]==('2313',1,1,'imp',180.0,1) and B.trader.calls[0][5] is None, B.trader.calls   # 2026-12-27 照回測順序:同一分鐘 買得起的先(代號序)、超額最後
assert B.trader.positions['2327'].get('imp_ov') and not B.trader.positions['2313'].get('imp_ov')   # 2026-12-27 超額照代號序(和回測一樣)→ 2327 先、4958 第二筆超額不做
print('OK')

# 漏洞修正:max_loss 0 不擋;手動委託在等不進;重開後超額用價格判斷(imp_ov 標記不見也算)
NOW[0]=dt.datetime(2026,12,17,10,5,30); logs.clear()
B2 = types.SimpleNamespace(trader=T(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE', imp_auto_lots=cls.imp_auto_lots)
B2.trader.max_loss = 0; B2.trader.pnl = -99999
B2.trader.man_cards = {"M1": {"code": "2618", "end": False}}
B2.trader.positions = {"3008": {"code": "3008", "entry": 330.0, "qty": 1}}   # 重開接回的超額單(沒有 imp_ov)
(tmp/'engine_data'/'imp_log'/'2026-12-18_notes.jsonl').write_text('\n'.join(json.dumps(n) for n in [
  dict(t='10:04',sent='10:05',code='2603',sd=1,e=250.0,nw=True), dict(t='10:04',sent='10:05',code='2618',sd=1,e=44.0,nw=True), dict(t='10:04',sent='10:05',code='1301',sd=1,e=56.0,nw=False)]))
cls.imp_auto_tick(B2, '2026-12-18')
c2 = [c[0] for c in B2.trader.calls]
assert c2 == ['1301'], (c2, logs)   # 2603 第二筆超額不做、2618 有手動委託在等、1301 照進(max_loss 0 不擋)
assert B2.trader.calls[0][5] is None   # 原多不帶 nl
print('漏洞修正 OK')

# 2026-12-17 17:40 找漏洞:壞行不擋整天、同一檔同方向一天只自動一次
NOW[0]=dt.datetime(2026,12,17,10,10,30)
B3 = types.SimpleNamespace(trader=T(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE', imp_auto_lots=cls.imp_auto_lots)
ls = [json.dumps(dict(t='10:09',sent='10:10',code='2303',sd=-1,e=86.8,nw=False)), '{壞掉的行', json.dumps(dict(t='10:09',sent='10:10',code='6770',sd=-1,e=48.4,nw=False)),
      json.dumps(dict(t='10:09',sent='10:10',code='2303',sd=-1,e=86.5,nw=False) | {'t': '10:09b'}), '{"t": "10:1']   # 最後一行還在寫
(tmp/'engine_data'/'imp_log'/'2026-12-19_notes.jsonl').write_text('\n'.join(ls))
cls.imp_auto_tick(B3, '2026-12-19')
c3 = [c[0] for c in B3.trader.calls]
assert c3 == ['2303', '6770'], (c3, logs)
B3.trader.positions.pop('2303'); B3._ia_at = 0; cls.imp_auto_tick(B3, '2026-12-19'); assert [c[0] for c in B3.trader.calls] == ['2303', '6770']   # 2303 出場後同方向第二則也不再進
print('壞行 / 同檔同方向一次 OK')

# 2026-12-18 19:57 改進版加速:自己一組(同檔同方向一般 / 加速各一次)、加速同時 ≤ 5 檔、重開從 auto.jsonl 接回組別
NOW[0]=dt.datetime(2026,12,17,10,20,30)
B4 = types.SimpleNamespace(trader=T(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE', imp_auto_lots=cls.imp_auto_lots)
fl = [dict(t='10:19',sent='10:20',code=c,sd=1,e=30.0,nw=False,fast=True) for c in ('1101','1102','1103','1104','1105','1106')]
fl += [dict(t='10:19',sent='10:20',code='2303',sd=1,e=80.0,nw=False,fast=True)]
(tmp/'engine_data'/'imp_log'/'2026-12-20_notes.jsonl').write_text('\n'.join(json.dumps(n) for n in fl))
cls.imp_auto_tick(B4, '2026-12-20')
c4 = [c[0] for c in B4.trader.calls]
assert c4 == ['1101','1102','1103','1104','1105'], (c4, logs)   # 第 6、7 檔加速已滿 5 檔
assert all(B4.trader.positions[c].get('imp_fast') for c in c4)
# 1101 加速出場後,同檔同方向的一般改進版還能進一次;加速那組不能再進
B4.trader.positions.pop('1101'); B4._ia_at = 0; NOW[0]=dt.datetime(2026,12,17,10,30,30)
with open(tmp/'engine_data'/'imp_log'/'2026-12-20_notes.jsonl','a') as fh:
    fh.write('\n' + json.dumps(dict(t='10:29',sent='10:30',code='1101',sd=1,e=31.0,nw=False)) + '\n' + json.dumps(dict(t='10:29',sent='10:30',code='1102',sd=1,e=31.0,nw=False,fast=True)))
cls.imp_auto_tick(B4, '2026-12-20')
assert [c[0] for c in B4.trader.calls] == c4 + ['1101'], ([c[0] for c in B4.trader.calls], logs)
assert not B4.trader.positions['1101'].get('imp_fast')
# 重開:auto.jsonl 裡的加速組別要接回(1102 加速已處理過)
B5 = types.SimpleNamespace(trader=T(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE', imp_auto_lots=cls.imp_auto_lots)
with open(tmp/'engine_data'/'imp_log'/'2026-12-20_notes.jsonl','a') as fh: fh.write('\n' + json.dumps(dict(t='10:31',sent='10:31',code='1103',sd=1,e=31.0,nw=False,fast=True)))
NOW[0]=dt.datetime(2026,12,17,10,31,30); cls.imp_auto_tick(B5, '2026-12-20')
assert [c[0] for c in B5.trader.calls] == [], ([c[0] for c in B5.trader.calls], logs)
print('加速 OK')

# 2026-12-18 21:35 速單合併加碼:速單還抱著、同檔同方向一般通知 → imp_add(名額滿也照加);速單是反方向 / 不是速單 → 照舊「這檔已有部位」
class TA(T):
    def __init__(s): T.__init__(s); s.adds = []; s.prehang = {}; s.man_cards = {}
    def imp_add(s, code, d, lots, nl=None, sig=None, card=None, fast=False, sig_t=None, pb=False, gg=False): s.adds.append((code, d, lots, nl, sig) + (("F",) if fast else ()) + (("GG",) if gg else ())); return True, "ok"
NOW[0]=dt.datetime(2026,12,17,10,40,30)
B6 = types.SimpleNamespace(trader=TA(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE', imp_auto_lots=cls.imp_auto_lots); B6.imp_add_try = lambda *a, _b=B6, **kw: cls.imp_add_try(_b, *a, **kw)
B6.trader.max_pos = 2
B6.trader.positions = {'2001': {'code': '2001', 'entry': 30.0, 'qty': 3, 'dir': 1, 'imp_fast': True, 'state': '持倉中'}, '2002': {'code': '2002', 'entry': 30.0, 'qty': 3, 'dir': -1, 'imp_fast': True}}
nl6 = [dict(t='10:39',sent='10:40',code='2001',sd=1,e=31.0,nw=True), dict(t='10:39',sent='10:40',code='2002',sd=1,e=31.0,nw=False), dict(t='10:39',sent='10:40',code='2003',sd=1,e=31.0,nw=False)]
(tmp/'engine_data'/'imp_log'/'2026-12-21_notes.jsonl').write_text('\n'.join(json.dumps(n) for n in nl6))
cls.imp_auto_tick(B6, '2026-12-21')
assert B6.trader.adds == [('2001', 1, 3, 1, 31.0)], (B6.trader.adds, logs)   # 2001 加碼(名額滿也照加、新多帶 nl);2002 反方向不加;2003 名額滿
au = [json.loads(l) for l in (tmp/'engine_data'/'imp_log'/'2026-12-21_auto.jsonl').read_text().splitlines()]
assert au[0].get('add') and au[1]['why'] == '這檔已有部位' and '名額滿' in au[2]['why'], au
print('速單加碼路由 OK')
# 2026-12-19「B 改」:一般單抱著、同檔同方向速單訊號來了 → 加碼(fast=True、不帶 nl);元三 / 強三(impx)不加
B7 = types.SimpleNamespace(trader=TA(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE', imp_auto_lots=cls.imp_auto_lots); B7.imp_add_try = lambda *a, _b=B7, **kw: cls.imp_add_try(_b, *a, **kw)
B7.trader.max_pos = 2
B7.trader.positions = {'3001': {'code': '3001', 'entry': 30.0, 'qty': 3, 'dir': 1, 'imp': True, 'impn': True, 'state': '持倉中'}, '3002': {'code': '3002', 'entry': 30.0, 'qty': 3, 'dir': -1, 'imp': True, 'impx': True}}
nl7 = [dict(t='10:39',sent='10:40',code='3001',sd=1,e=31.0,nw=False,fast=True), dict(t='10:39',sent='10:40',code='3002',sd=-1,e=31.0,nw=False,fast=True)]
(tmp/'engine_data'/'imp_log'/'2026-12-22_notes.jsonl').write_text('\n'.join(json.dumps(n) for n in nl7))
cls.imp_auto_tick(B7, '2026-12-22')
assert B7.trader.adds == [('3001', 1, 3, None, 31.0, 'F')], (B7.trader.adds, logs)
au = [json.loads(l) for l in (tmp/'engine_data'/'imp_log'/'2026-12-22_auto.jsonl').read_text().splitlines()]
assert au[0].get('add') and au[1]['why'] == '這檔已有部位', au
print('一般單加碼速單路由 OK')
# 2026-12-19 02:16 使用者「改」(隔壁找漏洞 1 / 2 / 4):手動預掛不加、超額股不加、第一筆還在成交中 → 等成交完 60 秒內補加
B8 = types.SimpleNamespace(trader=TA(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE', imp_auto_lots=cls.imp_auto_lots); B8.imp_add_try = lambda *a, **kw: cls.imp_add_try(B8, *a, **kw)
B8.trader.positions = {'4001': {'code': '4001', 'entry': 30.0, 'qty': 3, 'dir': -1, 'imp': True, 'state': '持倉中'},
                       '4002': {'code': '4002', 'entry': 250.0, 'qty': 1, 'dir': -1, 'imp': True, 'imp_ov': True, 'state': '持倉中'},
                       '4003': {'code': '4003', 'entry': 30.0, 'qty': 0, 'dir': -1, 'imp': True, 'state': '進場中'},
                       '4004': {'code': '4004', 'entry': 30.0, 'qty': 0, 'dir': -1, 'imp': True, 'state': '進場中'}}
B8.trader.prehang = {'4001': ['A9']}
nl8 = [dict(t='10:39',sent='10:40',code=c,sd=-1,e=(250.0 if c == '4002' else 30.0),nw=False,fast=True) for c in ('4001','4002','4003','4004')]
(tmp/'engine_data'/'imp_log'/'2026-12-23_notes.jsonl').write_text('\n'.join(json.dumps(n) for n in nl8))
cls.imp_auto_tick(B8, '2026-12-23')
au = [json.loads(l) for l in (tmp/'engine_data'/'imp_log'/'2026-12-23_auto.jsonl').read_text().splitlines()]
_a8 = {a['code']: a for a in au}   # 2026-12-27 同一分鐘照回測順序處理(超額 4002 最後)→ 用代號找
assert B8.trader.adds == [('4002', -1, 1, None, 250.0, 'F')] and '手動預掛' in _a8['4001']['why'] and _a8['4002'].get('add') and _a8['4003'].get('pend') and _a8['4004'].get('pend'), au   # 超額照加 1 張
B8.trader.positions['4003'].update(state='持倉中', qty=3); B8._ia_at = 0; NOW[0] = dt.datetime(2026,12,17,10,40,50)
cls.imp_auto_tick(B8, '2026-12-23'); assert B8.trader.adds[1:] == [('4003', -1, 3, None, 30.0, 'F')], B8.trader.adds
B8._ia_pend['4004']['until'] = 0; B8._ia_at = 0; cls.imp_auto_tick(B8, '2026-12-23')
au = [json.loads(l) for l in (tmp/'engine_data'/'imp_log'/'2026-12-23_auto.jsonl').read_text().splitlines()]
assert au[4]['k'].endswith('|retry') and au[4].get('ok') and '60 秒' in au[5]['why'] and not B8._ia_pend, au
print('加碼:手動預掛 / 超額照加 / 等第一筆成交 OK')

# 2026-12-20 10:4x 修:自動進場新空也帶 nl(trader 才會標 impns,新空 10 分警訊才會作用);突破開盤路新多帶 ob
_src = open(__import__("pathlib").Path(__file__).with_name("yuanta_bridge.py"), encoding="utf-8").read()
assert 'sig_t=n.get("t"), fast=fast or None, ob=1 if (sd > 0 and n.get("ob")) else None, dly=1 if (sd < 0 and n.get("dly")) else None)' in _src and 'body="時時監控版也進 ×2 · "' in _src   # 2026-12-27 ×2 的單卡片標「時時監控版也進 ×2」
print("自動進場 nl / ob 帶入 OK")
# 2026-12-20 15:21 使用者「改」:新空抱著、同檔原空訊號來了 → 加碼(gg);原空抱著 / 沒部位 → 照舊「已處理過」;每檔只試一次
B9 = types.SimpleNamespace(trader=TA(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE', imp_auto_lots=cls.imp_auto_lots); B9.imp_add_try = lambda *a, **kw: cls.imp_add_try(B9, *a, **kw)
NOW[0] = dt.datetime(2026,12,17,10,40,30)
B9.trader.positions = {'5001': {'code': '5001', 'entry': 30.0, 'qty': 3, 'dir': -1, 'imp': True, 'impns': True, 'state': '持倉中'},
                       '5002': {'code': '5002', 'entry': 30.0, 'qty': 3, 'dir': -1, 'imp': True, 'state': '持倉中'}}
nl9 = [dict(t='10:20',sent='10:40',code='5001',sd=-1,e=30.0,nw=True), dict(t='10:20',sent='10:40',code='5002',sd=-1,e=30.0,nw=True),
       dict(t='10:39',sent='10:40',code='5001',sd=-1,e=29.5,nw=False), dict(t='10:39',sent='10:40',code='5002',sd=-1,e=29.5,nw=False),
       dict(t='10:38',sent='10:40',code='5001',sd=-1,e=29.4,nw=False)]
(tmp/'engine_data'/'imp_log'/'2026-12-24_notes.jsonl').write_text('\n'.join(json.dumps(n) for n in nl9))
cls.imp_auto_tick(B9, '2026-12-24')
au = [json.loads(l) for l in (tmp/'engine_data'/'imp_log'/'2026-12-24_auto.jsonl').read_text().splitlines()]
assert B9.trader.adds == [('5001', -1, 3, None, 29.4, 'GG')], (B9.trader.adds, au)   # 2026-12-27 照時間順序(和回測一樣):10:38 那則先加碼,10:39 的算已處理過
assert au[2].get('add') and au[2].get('gg') and '已處理過' in au[3]['why'] and '已處理過' in au[4]['why'], au
print('原空加碼新空路由 OK')
import inspect
_src = inspect.getsource(cls.imp_auto_tick); assert 'self.imp_nl_zb_tick(day, t, hm)' in _src
_src = inspect.getsource(cls.imp_nl_zb_tick); assert 'not p.get("impnlob")' in _src and 'Z.imp_nl_zb(' in _src and 'p["nzb_wf"] = True' in _src
print("寬度路新多 10 分沒漲 中繼判斷接上 OK")
_src = inspect.getsource(cls.imp_pba_tick); assert 'p.get("impnlob")' in _src and 'Z.imp_pba_obv(' in _src and 'p["pbo_x"] = True' in _src
assert 'IMP_PBA_OBV_X' in _src and '原單照抱' in _src ; import v1zk_live as _ZX; assert _ZX.IMP_PBA_OBV_X is False   # 2026-12-21 15:49 只不加碼
assert 'self.imp_pba_tick(t, day, hm)' in inspect.getsource(cls.imp_auto_tick)
print("量價背離回本出 中繼接上 OK")
assert 'self.imp_ns_drs_tick(day, t, hm)' in inspect.getsource(cls.imp_auto_tick)
_src = inspect.getsource(cls.imp_ns_drs_tick); assert 'p.get("impnsdl")' in _src and 'Z.imp_ns_drs(' in _src and 'p["ndz_wf"] = True' in _src
print("等破低新空 比大盤強 中繼接上 OK")

# 2026-12-21 01:59 原空也套 10 分轉強出(IMP_OS_REV)
import v1zk_live as _Z3
assert _Z3.IMP_OS_REV is True
_src3 = inspect.getsource(cls.imp_ns_rev_tick); assert 'IMP_OS_REV' in _src3 and 'p["nrv_os"]' in _src3
assert 'osr=bool(' in inspect.getsource(_Z3._imp_exit0)
print("OS_REV ok")

_src2 = inspect.getsource(cls.imp_auto_tick); assert 'imp_l_p30x(' in _src2 and '不再做多' in _src2   # 2026-12-21 16:45 開高走低不做多
_src3 = inspect.getsource(_ZX._imp_pick); assert 'imp_l_p30x(' in _src3 and '_lblk' in _src3
print("開高走低不做多 中繼 / 回測都有接 OK")
assert 'imp_ns_low(' in _src2 and '不再做空' in _src2 and 'imp_ns_low(' in _src3 and '_sblk' in _src3   # 2026-12-21 23:15 空在低點不空
print("空在低點不空 中繼 / 回測都有接 OK")
assert 'imp_ns_dlb(' in _src2 and 'imp_ns_dlb(' in _src3   # 2026-12-21 23:40 等破低假跌破不空
print("等破低假跌破不空 中繼 / 回測都有接 OK")
assert 'imp_ol_weak(' in _src2 and 'imp_ol_weak(' in _src3   # 2026-12-22 00:01 原多沒力道不做
print("原多沒力道不做 中繼 / 回測都有接 OK")
assert 'self.imp_ns_up2_tick(day, t, hm)' in inspect.getsource(cls.imp_auto_tick)   # 2026-12-22 00:30 新空逆勢轉強回本出
_src6 = inspect.getsource(cls.imp_ns_up2_tick); assert 'Z.imp_ns_up2(' in _src6 and 'p["npu_wf"] = True' in _src6 and 'npu_why' in _src6
print("新空逆勢轉強回本出 中繼有接 OK")
assert 'self.imp_ns_cs_tick(day, t, hm)' in inspect.getsource(cls.imp_auto_tick)
_src4 = inspect.getsource(cls.imp_ns_cs_tick); assert 'p.get("impnsdl")' in _src4 and 'Z.imp_ns_cs(' in _src4 and 'p["ncs_wf"] = True' in _src4
print("追空轉弱 中繼有接 OK")
assert 'self.imp_ns_pu_tick(day, t, hm)' in inspect.getsource(cls.imp_auto_tick)
_src5 = inspect.getsource(cls.imp_ns_pu_tick); assert 'Z.imp_ns_pu(' in _src5 and 'p["npu_wf"] = True' in _src5 and 'p.get("impnsdl")' in _src5
print("追空帶量轉強 中繼有接 OK")
assert 'self.imp_fast_wk_tick(day, t, hm)' in inspect.getsource(cls.imp_auto_tick)
_src6 = inspect.getsource(cls.imp_fast_wk_tick); assert 'Z.imp_fast_wk(' in _src6 and 'p["fwk_wf"] = True' in _src6 and 'p.get("add_tag")' in _src6
print("速多轉弱 中繼有接 OK")
assert 'self.imp_add_wk_tick(day, t, hm)' in inspect.getsource(cls.imp_auto_tick)   # 2026-12-22 15:33 加碼後轉弱出
_src7 = inspect.getsource(cls.imp_add_wk_tick); assert 'Z.imp_add_wk(' in _src7 and 'p["fawk_x"] = True' in _src7 and 'p["pbwk_wf"] = True' in _src7 and 'p.get("add_pb")' in _src7 and 'p.get("impnlob")' in _src7
import trader as _TRw
_srcT = inspect.getsource(_TRw.Trader.on_tick) if hasattr(_TRw.Trader, 'on_tick') else open(_TRw.__file__, encoding='utf-8').read()
assert '改進版:加碼原多轉弱出' in _srcT and '改進版:回本加碼轉弱回本出' in _srcT and 'p["add_hm"] = self.hm()' in open(_TRw.__file__, encoding='utf-8').read()
print("加碼後轉弱 中繼 / trader 有接 OK")
# 2026-12-26 IMP_OL_BRUP:中繼自動 —— 原多通知帶 brup 且要開新倉 → 不下(加碼分支在前面照常)
import inspect as _insp, yuanta_bridge as _YB
assert 'elif n.get("brup") and sd > 0 and not fast and not n.get("nw"): why = ' in _insp.getsource(_YB)
assert '_ZL.imp_ns_kaup(_tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NS_KAUP
assert '_ZL.imp_os_lowob(_tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_OS_LOWOB
assert '_ZL.imp_ol_vwup(_tb, str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_OL_VWUP
assert '_ZL.imp_ns_oblo(_ZL.imp_ix(day), _tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NS_OBLO
assert '_ZL.imp_fl_wide(_tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_FL_WIDE
assert '_ZL.imp_os_hikb(_tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_OS_HIKB
assert '_ZL.imp_nl_futk(_ZL.imp_txf(day), _ZL.imp_ix(day), _tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NL_FUTK
assert '_ZL.imp_nl_topoc(_ZL.imp_ix(day), _tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NL_TOPOC
assert '_ZL.imp_fs_nosv(_tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_FS_NOSV
assert '_ZL.imp_ol_nors(_ZL.imp_ix(day), _tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_OL_NORS
assert 'Z.IMP_NS_MKT_EARLY + 1 <= _dm < W[2] + 1' in _insp.getsource(_YB)   # 2026-12-26 IMP_NS_MKT_EARLY
assert '_ZL.imp_nl_obvw(_tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NL_OBVW
assert '_ZL.imp_nl_octx(_ZL.imp_txf(day), _ZL.imp_ix(day), _tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NL_OCTX
assert '_ZL.imp_ns_body(_tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NS_BODY
assert '_ZL.imp_fs_kix(_ZL.imp_ix(day), _tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_FS_KIX
assert '_ZL.imp_ns_hibw(_ZL.imp_tri_ctx(day, _tba)[4] or {}, _tb, str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NS_HIBW
assert '_ZL.imp_nl_gaptx(_ZL.imp_txf(day), _ZL.imp_ix(day), _tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NL_GAPTX
assert '_ZL.imp_fl_kbix(_ZL.imp_ix(day), _tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_FL_KBIX
assert '_ZL.imp_ns_volhi(_ZL.imp_ix(day), _tb, _ZL._pbar(day, code), str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NS_VOLHI
assert '_ZL.imp_ns_txend(_ZL.imp_txf(day), _ZL.imp_ix(day), _tb, str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NS_TXEND
assert '_ZL.imp_nl_txend(_ZL.imp_txf(day), _ZL.imp_ix(day), _tb, str(n.get("t") or "")[:5])' in _insp.getsource(_YB)   # 2026-12-26 IMP_NL_TXEND
assert '_ZL.imp_ssm_agree(day, code, sd, str(n.get("t") or "")[:5], live=True)' in _insp.getsource(_YB)   # 2026-12-27 IMP_SSM_X2

# 2026-12-27 同步(12/24 國巨 2327):同一分鐘 超額單寫在前面,也要等買得起的先處理 → 已滿 4 檔,超額不做(和回測 _imp_pick 一樣)
B10 = types.SimpleNamespace(trader=T(), codes=[], pending_sub=[], mkt_of_code=lambda c:'TWSE'); B10.imp_auto_lots = cls.imp_auto_lots
n10 = [dict(t='09:17',sent='09:18',code='2327',sd=-1,e=320.5,nw=True)] + [dict(t='09:17',sent='09:18',code=c,sd=-1,e=50.0,nw=True) for c in ('1802','2344','3481','1815')]
(tmp/'engine_data'/'imp_log'/'2026-12-28_notes.jsonl').write_text('\n'.join(json.dumps(n) for n in n10))
NOW[0]=dt.datetime(2026,12,28,9,18,3); cls.imp_auto_tick(B10, '2026-12-28')
assert [c[0] for c in B10.trader.calls]==['1802','1815','2344','3481'], B10.trader.calls
print('同一分鐘照回測順序(超額最後)OK')
