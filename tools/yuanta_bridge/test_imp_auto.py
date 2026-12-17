# 2026-12-17 13:49 改進版自動進場(imp_auto_tick):主導$ 張數 / 超額 / 太晚不追 / 每則只做一次
import sys, json, tempfile, pathlib, datetime as dt, types
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuanta_bridge as YB
tmp = pathlib.Path(tempfile.mkdtemp()); (tmp/'engine_data'/'imp_log').mkdir(parents=True)
YB.HERE = tmp; YB.FAMILY = False
NOW = [dt.datetime(2026,12,17,10,0,30)]
YB.now_tw = lambda: NOW[0]
logs = []; YB.log = lambda *a: logs.append(' '.join(map(str,a)))
class T:
    enabled=True; killed=False; pnl=0; max_loss=28000; max_pos=12
    def __init__(s): s.positions={}; s.calls=[]; s.last_px={}
    def unreal_pnl(s): return 0
    def force_enter(s, code, d, lots, tp, sl, mkt, cid, ref, px, mode=None, sig=None, nl=None, card=None):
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
assert B.trader.calls[0]==('2313',1,1,'imp',180.0,1) and B.trader.calls[1][:3]==('4958',1,1) and len(B.trader.calls)==3 and B.trader.calls[2][:3]==('1605',-1,3) and B.trader.calls[2][5] is None
assert B.trader.positions['4958'].get('imp_ov') and not B.trader.positions['2313'].get('imp_ov')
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
