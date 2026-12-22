# 改進版 不限額(有訊號就做)+ 主導 每筆 sel → sel_<模式>_<日>.json
import sys, json
import v1zk_sel1222 as Z
mode = sys.argv[1]
if mode == 'free': Z.IMP_BT_AMT = 0; Z.IMP_BT_SLOTS = 999; Z.IMP_FAST_CAP = 999
for d in sys.argv[2:]:
    r = Z.imp_bt_day(d, {})
    S = [{k: v for k, v in o.items() if isinstance(v, (int, float, str, bool)) or v is None} for o in r['sel']]
    json.dump(dict(d=d, total=r['total'], sel=S), open(f'sel_{mode}_{d}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print(d, mode, len(S), r['total'], flush=True)
