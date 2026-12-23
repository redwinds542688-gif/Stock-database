import json, os, sys, io, contextlib, glob
src0 = open('/home/claude/stock-database/tools/research/ssm_simfull.py', encoding='utf-8').read()
def cost(e, x, sd):
    buy, sell = (e, x) if sd > 0 else (x, e); return (buy + sell) * 1000 * 0.001425 * 0.25 + sell * 1000 * 0.0015
def run(tag, d):
    days = sorted(os.path.basename(f)[9:19] for f in glob.glob(d + '/*.json'))
    s = src0.replace("SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_full_'", f"SRC = '{d}/ssm_full_'").replace("STOPNEW, CLOSEALL = (-35000, -50000)", "STOPNEW, CLOSEALL = (-28000, -40000)")
    sys.argv = ['x', '--addall'] + days; g = {}
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(s, 'sf', 'exec'), g)
    rows = g['rows']; w = sum(1 for r in rows if r[5] > 0); by = {}
    for r in rows: by[r[0]] = by.get(r[0], 0) + r[5]
    ns = [r for r in rows if r[2] == '新空']
    return g['GT'], len(rows), w, min(g['LOWS']), by, sum(r[5] for r in ns), len(ns), sum(1 for r in ns if r[5] > 0)
B = run('現行', '/tmp/v3x/base')
print(f"現行      主導 {B[0]:+12,.0f} {B[1]} 筆 勝 {B[2]/B[1]:.1%} 最低 {B[3]:+,.0f} 新空 {B[6]} 筆 {B[5]:+,.0f} | 12/23 {B[4].get('2026-12-23',0):+,.0f}")
for X in ('0.2', '0.3', '0.5'):
    R = run(X, f'/tmp/v3x/ssm_full_v3_{X}')
    worse = [d for d in B[4] if R[4].get(d, 0) < B[4][d] - 1]
    print(f"大盤台指近15分都跌≥{X}% 也放行 主導 {R[0]:+12,.0f}({R[0]-B[0]:+,.0f}) {R[1]} 筆 勝 {R[2]/R[1]:.1%} 最低 {R[3]:+,.0f} 新空 {R[6]} 筆 {R[5]:+,.0f} | 12/23 {R[4].get('2026-12-23',0):+,.0f} | 變差天 {len(worse)}:" + ' '.join(f"{d[5:]} {R[4].get(d,0)-B[4][d]:+,.0f}" for d in worse))
    # unlimited new 新空
    nb = 0; nw = 0; s = 0
    for f in glob.glob(f'/tmp/v3x/ssm_full_v3_{X}/*.json'):
        a = {(c['code'], c['t']) for c in json.load(open('/tmp/v3x/base/' + os.path.basename(f), encoding='utf-8')) if c['typ'] == '新空'}
        for c in json.load(open(f, encoding='utf-8')):
            if c['typ'] == '新空' and (c['code'], c['t']) not in a and c['last']:
                ex = c['exit'] or [c['last'][0], c['last'][1], '13:24']; p = (ex[1] - c['e']) * 1000 * c['sd'] - cost(c['e'], ex[1], c['sd']); nb += 1; nw += p > 0; s += p
    print(f"      不限額多進新空 {nb} 筆 贏 {nw} 輸 {nb-nw} 每張 {s:+,.0f}")
