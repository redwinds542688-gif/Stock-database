import sys, os, json, time
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, D); import ssm_live_v3t as L
for day in sys.argv[1:]:
    os.makedirs(os.path.join(D, 'ssm_full_v3t_' + os.environ.get('NS_X', '0') + '_' + os.environ.get('NS_B', '30')), exist_ok=True); fo = os.path.join(D, 'ssm_full_v3t_' + os.environ.get('NS_X', '0') + '_' + os.environ.get('NS_B', '30'), f'ssm_full_{day}.json')
    if os.path.exists(fo): continue
    t0 = time.time(); C = L.compute(day, '13:31'); names = L.Z._names(day)
    out = [dict(code=c['code'], nm=names.get(c['code'], c['code']), t=c['t'], typ=c['typ'], sd=c['sd'], e=c['e'], y=c['y'], exit=c['exit'], add=c['add'], **{k: v for k, v in c.items() if k.startswith('add_g')},
                mk={b['t']: b['c'] for b in c['path']}, last=(c['path'][-1]['t'], c['path'][-1]['c']) if c['path'] else None) for c in C]
    json.dump(out, open(fo, 'w', encoding='utf-8'), ensure_ascii=False)
    print(day, len(C), f'{time.time() - t0:.1f}s', flush=True)
