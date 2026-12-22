import sys, os, json, time
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ssm_live_t1 as L
for day in sys.argv[1:]:
    t0 = time.time(); C = L.compute(day, '13:31')
    out = [dict(code=c['code'], t=c['t'], typ=c['typ'], e=c['e'], exit=c['exit'], add=c['add'], last=(c['path'][-1]['t'], c['path'][-1]['c']) if c['path'] else None) for c in C]
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f'ssm_out_{day}.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print(day, len(C), f'{time.time() - t0:.1f}s', flush=True)
