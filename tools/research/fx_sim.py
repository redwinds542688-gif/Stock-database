import json, os, glob, sys, io, contextlib, shutil, collections
SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_full_fx/'
days = sorted(os.path.basename(f)[9:19] for f in glob.glob(SRC + '*.json'))
def cost(e, x, sd):
    buy, sell = (e, x) if sd > 0 else (x, e); return (buy + sell) * 1000 * 0.001425 * 0.25 + sell * 1000 * 0.0015
def blocked(c, V):
    h = c.get('filt') or []; typ = c['typ']; nums = [x for x in h if isinstance(x, int)]
    act = set(nums)
    if typ == '原多':
        if V.get('o1') == 'off': act.discard(1)
        elif V.get('o1') == '1a': act.discard(1); act |= ({1} if '1a' in h else set())
        elif V.get('o1') == '1b': act.discard(1); act |= ({1} if '1b' in h else set())
    if typ == '新多':
        if V.get('n4') == 'off': act.discard(1)
        if V.get('n6') == 'off': act.discard(3)
    return bool(act)
src0 = open('/home/claude/stock-database/tools/research/ssm_simfull.py', encoding='utf-8').read()
def sim(V, tag):
    d = f'/tmp/fxv_{tag}/'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    unl = collections.Counter(); 
    for day in days:
        C = json.load(open(SRC + f'ssm_full_{day}.json', encoding='utf-8'))
        keep = [c for c in C if not blocked(c, V)]
        json.dump(keep, open(d + f'ssm_full_{day}.json', 'w', encoding='utf-8'), ensure_ascii=False)
        for c in keep:
            if not c['last']: continue
            ex = c['exit'] or [c['last'][0], c['last'][1], '13:24']
            n = (ex[1] - c['e']) * 1000 * c['sd'] - cost(c['e'], ex[1], c['sd']); unl['n'] += 1; unl['w'] += n > 0; unl['net'] += n
    s = src0.replace("SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_full_'", f"SRC = '{d}ssm_full_'").replace("STOPNEW, CLOSEALL = (-35000, -50000)", "STOPNEW, CLOSEALL = (-28000, -40000)")
    sys.argv = ['x', '--addall'] + days; g = {}
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(s, 'sf', 'exec'), g)
    w = sum(1 for r in g['rows'] if r[5] > 0)
    return g, unl, w
os.chdir('/tmp/claude-0/sim')
VS = [('base', {}), ('原多①關', {'o1': 'off'}), ('原多①只留回檔', {'o1': '1a'}), ('原多①改寬度變差', {'o1': '1b'}), ('新多④關', {'n4': 'off'}), ('新多⑥關', {'n6': 'off'}), ('三條全關', {'o1': 'off', 'n4': 'off', 'n6': 'off'})]
R = {}
for tag, V in VS:
    g, u, w = sim(V, tag); R[tag] = g
    print(f"{tag:10s} 主導 {g['GT']:+12,.0f}  {len(g['rows'])} 筆 勝 {w/len(g['rows']):.1%} 最低 {min(g['LOWS']):+,.0f} | 不限額 每張 {u['n']} 筆 贏 {u['w']} 輸 {u['n']-u['w']} 淨 {u['net']:+,.0f}")
json.dump({k: v['rows'] for k, v in R.items()}, open('/tmp/fx_rows.json', 'w'), ensure_ascii=False)
