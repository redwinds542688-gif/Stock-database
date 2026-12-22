import json, os, sys, io, contextlib, shutil, glob
exec(open('/tmp/fx_sim.py').read().split("src0 =")[0])
src0 = open('/home/claude/stock-database/tools/research/ssm_simfull.py', encoding='utf-8').read()
A = '/tmp/adx/ssm_full_ad/'
def run(tag, typ=None, v=None):
    d = f'/tmp/adv_{tag}/'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d); u = [0, 0, 0.0]
    for day in days:
        C = json.load(open(A + f'ssm_full_{day}.json', encoding='utf-8'))
        if typ:
            for c in C:
                if c['typ'] == typ: c['add'] = c.get('add_' + v)
        json.dump(C, open(d + f'ssm_full_{day}.json', 'w', encoding='utf-8'), ensure_ascii=False)
        for c in C:
            if (typ and c['typ'] != typ) or not c['add'] or not c['last']: continue
            ex = c['exit'] or [c['last'][0], c['last'][1], '13:24']; a = c['add'][1]
            n = (ex[1] - a) * 1000 * c['sd'] - cost(a, ex[1], c['sd']); u[0] += 1; u[1] += n > 0; u[2] += n
    s = src0.replace("SRC = '/mnt/user-data/uploads/Desktop/unique_v1/lastfight/ssm_test/ssm_full_'", f"SRC = '{d}ssm_full_'").replace("STOPNEW, CLOSEALL = (-35000, -50000)", "STOPNEW, CLOSEALL = (-28000, -40000)")
    sys.argv = ['x', '--addall'] + days; g = {}
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(s, 'sf', 'exec'), g)
    w = sum(1 for r in g['rows'] if r[5] > 0); tt = [r for r in g['rows'] if r[2] == typ] if typ else []
    print(f"{tag:22s} 主導 {g['GT']:+12,.0f} {len(g['rows'])} 筆 勝 {w/len(g['rows']):.1%} 最低 {min(g['LOWS']):+,.0f} | {typ or ''} 主導 {sum(r[5] for r in tt):+,.0f} | 加碼份(不限額每張) {u[0]} 筆 贏 {u[1]} 淨 {u[2]:+,.0f}")
os.chdir('/tmp/claude-0/sim')
run('現行')
pass
for v, nm in (('nl_nokakb', '新多 拿掉Ka靠Kb'), ('nl_flip', '新多 改Ka離Kb擴大'), ('nl_novw', '新多 拿掉VWAP變差'), ('nl_good', '新多 回檔後轉強才加')): run(nm, '新多', v)
for v, nm in (('sk_noidx', '速空 拿掉大盤在漲'), ('sk_flip', '速空 改大盤在跌才加')): run(nm, '速空', v)
