import json, os, sys, io, contextlib, shutil
exec(open('/tmp/fx_sim.py').read().split("src0 =")[0])
src0 = open('/home/claude/stock-database/tools/research/ssm_simfull.py', encoding='utf-8').read()
A = '/tmp/nsx/ssm_full_ns_nokb/'
LH = json.load(open('/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/enrich_lh.json', encoding='utf-8'))
mn = lambda s: int(s[:2]) * 60 + int(s[3:5])
def pnl(c, ex=None):
    ex = ex or c['exit'] or [c['last'][0], c['last'][1], '13:24']; return (ex[1] - c['e']) * 1000 * c['sd'] - cost(c['e'], ex[1], c['sd'])
def run(tag, f_block=None, noadd_over=False):
    d = f'/tmp/g3_{tag}/'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d); bw = []; bl = []
    for day in days:
        C = json.load(open(A + f'ssm_full_{day}.json', encoding='utf-8')); keep = []
        for c in C:
            c['_lh'] = LH.get(f"{day}|{c['code']}|{c['t']}|{c['typ']}", {})
            if f_block and c['last'] and f_block(c, C):
                (bw if pnl(c) > 0 else bl).append(f"{day[5:]} {c['nm']} {c['typ']} {pnl(c):+,.0f}"); continue
            if noadd_over and c['e'] * 1000 > 200000: c = dict(c, add=None)
            keep.append(c)
        json.dump(keep, open(d + f'ssm_full_{day}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    s = src0.replace("SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_full_'", f"SRC = '{d}ssm_full_'").replace("STOPNEW, CLOSEALL = (-35000, -50000)", "STOPNEW, CLOSEALL = (-28000, -40000)")
    sys.argv = ['x', '--addall'] + days; g = {}
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(s, 'sf', 'exec'), g)
    w = sum(1 for r in g['rows'] if r[5] > 0)
    print(f"{tag:22s} 主導 {g['GT']:+12,.0f} {len(g['rows'])} 筆 勝 {w/len(g['rows']):.1%} 最低 {min(g['LOWS']):+,.0f} | 擋 贏 {len(bw)} 輸 {len(bl)}")
    if len(bw) + len(bl) <= 12: print('     贏:', '、'.join(bw)); print('     輸:', '、'.join(bl))
os.chdir('/tmp/claude-0/sim')
def prior(c, C, opp=True):
    best = None
    for o in C:
        if o is c or o['code'] != c['code'] or not o['last'] or o['t'] >= c['t']: continue
        if opp and o['sd'] != -c['sd']: continue
        if not opp and o['sd'] != c['sd']: continue
        ex = o['exit'] or [o['last'][0], o['last'][1], '13:24']
        if ex[0] <= c['t'] and (best is None or ex[0] > best[0]): best = ex
    return best
cnt = {'opp': [], 'same': []}
for day in days:
    C = json.load(open(A + f'ssm_full_{day}.json', encoding='utf-8'))
    for c in C:
        if not c['last']: continue
        for k, opp in (('opp', True), ('same', False)):
            p = prior(c, C, opp)
            if p: cnt[k].append((day[5:], c['nm'], c['typ'], p[1], c['e'], round((c['e'] / p[1] - 1) * 100 * c['sd'], 2), round(pnl(c))))
for k, L_ in cnt.items():
    print(k, len(L_))
    for r in L_: print('   ', r)
for X in (0.5, 1.0, 1.5, 2.0):
    run(f'反手離平倉>{X}', lambda c, C, X=X: (lambda p: p is not None and (c['e'] / p[1] - 1) * 100 * c['sd'] > X)(prior(c, C, True)))
