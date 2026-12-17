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
    def __init__(s): s.positions={}; s.calls=[]
    def unreal_pnl(s): return 0
    def force_enter(s, code, d, lots, tp, sl, mkt, cid, ref, px, mode=None, sig=None, nl=None):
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
