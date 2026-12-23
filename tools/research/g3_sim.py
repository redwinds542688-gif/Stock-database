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
run('現行')
for X in (1.0, 1.5, 2.0, 2.5, 3.0):
    run(f'多 離今低>{X}', lambda c, C, X=X: c['sd'] > 0 and c['_lh'].get('離今低', 0) > X)
for X in (1.0, 1.5, 2.0, 2.5, 3.0):
    run(f'空 離今高>{X}', lambda c, C, X=X: c['sd'] < 0 and c['_lh'].get('離今高', 0) > X)
def rev(c, C):
    return any(o['code'] == c['code'] and o['sd'] == -c['sd'] and o['t'] < c['t'] and o['last'] and (o['exit'] or [o['last'][0]])[0] <= c['t'] and pnl(o) > 0 for o in C)
run('反手(反方向賺錢後)', rev)
run('超額不加碼', None, True)
def ovlh(c, C, X=1.5):
    k = '離今低' if c['sd'] > 0 else '離今高'; return c['e'] * 1000 > 200000 and c['_lh'].get(k, 0) > X
run('超額 離高低>1.5', ovlh)
