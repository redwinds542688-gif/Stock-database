import json, os, sys, io, contextlib, shutil
exec(open('/tmp/fx_sim.py').read().split("src0 =")[0])
src0 = open('/home/claude/stock-database/tools/research/ssm_simfull.py', encoding='utf-8').read()
def run(tag, getns):
    d = f'/tmp/nsv_{tag}/'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d); u = [0, 0, 0.0]
    for day in days:
        base = [c for c in json.load(open(SRC + f'ssm_full_{day}.json', encoding='utf-8')) if not blocked(c, {})]
        C = [c for c in base if c['typ'] != '新空'] + getns(day, base)
        json.dump(C, open(d + f'ssm_full_{day}.json', 'w', encoding='utf-8'), ensure_ascii=False)
        for c in C:
            if c['typ'] != '新空' or not c['last']: continue
            ex = c['exit'] or [c['last'][0], c['last'][1], '13:24']; n = (ex[1] - c['e']) * 1000 * c['sd'] - cost(c['e'], ex[1], c['sd']); u[0] += 1; u[1] += n > 0; u[2] += n
    s = src0.replace("SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_full_'", f"SRC = '{d}ssm_full_'").replace("STOPNEW, CLOSEALL = (-35000, -50000)", "STOPNEW, CLOSEALL = (-28000, -40000)")
    sys.argv = ['x', '--addall'] + days; g = {}
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(s, 'sf', 'exec'), g)
    w = sum(1 for r in g['rows'] if r[5] > 0); ns = [r for r in g['rows'] if r[2] == '新空']
    print(f"{tag:12s} 主導 {g['GT']:+12,.0f} {len(g['rows'])} 筆 勝 {w/len(g['rows']):.1%} 最低 {min(g['LOWS']):+,.0f} | 主導新空 {len(ns)} 筆 {sum(r[5] for r in ns):+,.0f} 勝 {sum(1 for r in ns if r[5]>0)} | 不限額新空 {u[0]} 筆 贏 {u[1]} 輸 {u[0]-u[1]} 每張 {u[2]:+,.0f}")
os.chdir('/tmp/claude-0/sim')
run('現行', lambda day, base: [c for c in base if c['typ'] == '新空'])
for v, nm in (('nokb', '拿掉Kb往上'), ('no30', '拿掉前30在漲'), ('vol', '兩個都拿掉')):
    run(nm, lambda day, base, v=v: [c for c in json.load(open(f'/tmp/nsx/ssm_full_ns_{v}/ssm_full_{day}.json', encoding='utf-8')) if c['typ'] == '新空'])
