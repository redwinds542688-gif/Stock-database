import sys, json, glob
sys.argv = ['x', '--addall', '--bud=25']
src = open('ssv14.py', encoding='utf-8').read().split("days = sorted(")[0]; exec(src)
tot = [0, 0, 0, 0]
for f in sorted(glob.glob('/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_out_*.json')):
    day = f[-15:-5]; T = json.load(open(f'時時監控版/軌跡_{day}.json', encoding='utf-8')); A = {}
    for t in T:
        r = MG.get((t['d'], t['code'], t['t'], t['typ']))
        if r is None or any(g(r) for g in FILT[t['typ']]): continue
        xt, xp, why, add = trade(t); A[(t['code'], t['t'], t['typ'])] = (xt, round(xp, 2), why, add and add[0])
    B = {}
    for c in json.load(open(f, encoding='utf-8')):
        ex = c['exit'] or [c['last'][0], c['last'][1], '13:24'] if c['last'] else [None, 0, '']
        B[(c['code'], c['t'], c['typ'])] = (ex[0], round(ex[1], 2), ex[2], c['add'] and c['add'][0])
    same = [k for k in A if k in B and A[k] == B[k]]
    tot[0] += len(A); tot[1] += len(B); tot[2] += len(same)
    d1 = [k for k in A if k not in B]; d2 = [k for k in B if k not in A]; d3 = [(k, A[k], B[k]) for k in A if k in B and A[k] != B[k]]
    print(day, '研究', len(A), '盤中', len(B), '一致', len(same), ('只研究 %s' % d1) if d1 else '', ('只盤中 %s' % d2) if d2 else '', ('不同 %s' % d3) if d3 else '')
print('合計', tot)
