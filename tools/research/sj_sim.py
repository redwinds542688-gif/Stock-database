import json, os, sys, io, contextlib, shutil
exec(open('/tmp/fx_sim.py').read().split("src0 =")[0])
src0 = open('/home/claude/stock-database/tools/research/ssm_simfull.py', encoding='utf-8').read()
A = '/tmp/sjx/ssm_full_sj/'
def run(tag, v=None):
    d = f'/tmp/sjv_{tag}/'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d); u = [0, 0.0]; ch = []
    for day in days:
        C = json.load(open(A + f'ssm_full_{day}.json', encoding='utf-8'))
        for c in C:
            if v is not None and c['typ'] == '原多':
                ne = c.get(f'exit_{v}')
                if ne != c['exit']:
                    def r_(ex): ex = ex or [c['last'][0], c['last'][1], '13:24']; return (ex[1] - c['e']) * 1000 * c['sd'] - cost(c['e'], ex[1], c['sd'])
                    ch.append(f"{day[5:]} {c['nm']} {r_(c['exit']):+,.0f}→{r_(ne):+,.0f}")
                    u[0] += 1; u[1] += r_(ne) - r_(c['exit'])
                c['exit'] = ne
        json.dump(C, open(d + f'ssm_full_{day}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    s = src0.replace("SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_full_'", f"SRC = '{d}ssm_full_'").replace("STOPNEW, CLOSEALL = (-35000, -50000)", "STOPNEW, CLOSEALL = (-28000, -40000)")
    sys.argv = ['x', '--addall'] + days; g = {}
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(s, 'sf', 'exec'), g)
    w = sum(1 for r in g['rows'] if r[5] > 0)
    print(f"{tag:14s} 主導 {g['GT']:+12,.0f} {len(g['rows'])} 筆 勝 {w/len(g['rows']):.1%} | 不限額變動 {u[0]} 筆 每張差 {u[1]:+,.0f}  " + '、'.join(ch))
os.chdir('/tmp/claude-0/sim')
run('現行')
for v in (0.5, 1.0, 1.5, 2.0, 3.0): run(f'進場+{v}%才算', v)
