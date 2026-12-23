# 究極檢討 12/22:改進版 不限額 / 主導 每筆 sel → q22_<模式>_<日>.json ;環境變數 OFF="A=v;B=v" 關掉規則
import sys, json, os
import os, importlib; Z = importlib.import_module(os.environ.get("ZMOD", "q24h"))
mode = sys.argv[1]; tag = sys.argv[2]
if mode == 'free': Z.IMP_BT_AMT = 0; Z.IMP_BT_SLOTS = 999; Z.IMP_FAST_CAP = 999
for kv in filter(None, os.environ.get('OFF', '').split(';')):
    k, v = kv.split('=', 1); setattr(Z, k, eval(v))
for d in sys.argv[3:]:
    r = Z.imp_bt_day(d, {})
    S = [{k: v for k, v in o.items() if isinstance(v, (int, float, str, bool)) or v is None} for o in r['sel']]
    json.dump(dict(d=d, total=r['total'], sel=S, bt=r.get('bt')), open(f'q24_{tag}_{mode}_{d}.json', 'w', encoding='utf-8'), ensure_ascii=False, default=str)
    print(d, mode, len(S), r['total'], flush=True)
