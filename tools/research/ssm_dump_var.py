# 用法: python ssm_dump_var.py <模組名> <輸出資料夾> <日期…>  (= ssm_dump_full2.py,模組 / 輸出可換)
import sys, os, json, time, importlib
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, D)
L = importlib.import_module(sys.argv[1]); OUT = os.path.join(D, sys.argv[2]); os.makedirs(OUT, exist_ok=True)
for day in sys.argv[3:]:
    fo = os.path.join(OUT, f'ssm_full_{day}.json')
    if os.path.exists(fo): continue
    t0 = time.time(); C = L.compute(day, '13:31'); names = L.Z._names(day)
    out = [dict(code=c['code'], nm=names.get(c['code'], c['code']), t=c['t'], typ=c['typ'], sd=c['sd'], e=c['e'], y=c['y'], exit=c['exit'], add=c['add'],
                mk={b['t']: b['c'] for b in c['path']}, last=(c['path'][-1]['t'], c['path'][-1]['c']) if c['path'] else None) for c in C]
    json.dump(out, open(fo, 'w', encoding='utf-8'), ensure_ascii=False)
    print(day, len(C), f'{time.time() - t0:.1f}s', flush=True)
