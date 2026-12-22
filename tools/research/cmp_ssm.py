import sys, json, os, importlib, time
DAYS = ['2026-12-22', '2026-12-17', '2026-12-02']
sys.argv = ['x', '--addall', '--bud=25']
src = open('ssv14.py', encoding='utf-8').read().split("days = sorted(")[0]; exec(src)
sys.path.insert(0, '/home/claude/stock-database/tools/yuanta_bridge'); os.environ['ZK_HERE'] = '/tmp/claude-0/cz'
import ssm_live as L
for day in DAYS:
    T = json.load(open(f'時時監控版/軌跡_{day}.json', encoding='utf-8')); A = {}
    for t in T:
        r = MG.get((t['d'], t['code'], t['t'], t['typ']))
        if r is None or any(f(r) for f in FILT[t['typ']]): continue
        xt, xp, why, add = trade(t); A[(t['code'], t['t'], t['typ'])] = (xt, round(xp, 2), why, add and add[0])
    t0 = time.time(); C = L.compute(day, '13:31'); sec = time.time() - t0
    B = {(c['code'], c['t'], c['typ']): ((c['exit'] or (c['path'][-1]['t'] if c['path'] else None, c['path'][-1]['c'] if c['path'] else None, '13:24'))[0], round((c['exit'] or (0, c['path'][-1]['c'] if c['path'] else 0, ''))[1], 2), (c['exit'] or (0, 0, '13:24'))[2], c['add'] and c['add'][0]) for c in C}
    same = [k for k in A if k in B and A[k] == B[k]]
    print(day, f'{sec:.1f}s', '研究', len(A), '盤中', len(B), '一致', len(same), '只研究', [k for k in A if k not in B][:5], '只盤中', [k for k in B if k not in A][:5], '不同', [(k, A[k], B[k]) for k in A if k in B and A[k] != B[k]][:3])
