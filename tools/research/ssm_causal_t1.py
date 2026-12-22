# 因果檢查:每個進場 / 出場 / 加碼的那一分鐘 m,用「m+1 之前收完的 K」重算,看那一刻有沒有一樣的決定
import sys, os, json, time
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, D)
import ssm_live_t1 as L
day = sys.argv[1]; budget = float(sys.argv[2]) if len(sys.argv) > 2 else 160
full = json.load(open(os.path.join(D, f'ssm_out_{day}.json'), encoding='utf-8'))
need = {}
for c in full:
    need.setdefault(c['t'], []).append(('in', c['code'], c['typ'], c['t']))
    if c['exit']: need.setdefault(c['exit'][0], []).append(('exit', c['code'], c['typ'], c['t'], c['exit'][0], c['exit'][2]))
    if c['add']: need.setdefault(c['add'][0], []).append(('add', c['code'], c['typ'], c['t'], c['add'][0]))
fo = os.path.join(D, f'causal_{day}.json'); res = json.load(open(fo)) if os.path.exists(fo) else {}
t0 = time.time()
for m in sorted(need):
    if m in res: continue
    if time.time() - t0 > budget: break
    hm = L.hm_(L.mn(m) + 1); C = L.compute(day, hm); bad = []
    for it in need[m]:
        c = next((x for x in C if x['code'] == it[1] and x['typ'] == it[2] and x['t'] == it[3]), None)
        if c is None: bad.append(('沒這筆',) + it); continue
        if it[0] == 'exit' and not (c['exit'] and c['exit'][0] == it[4]): bad.append(('出場不同', it, c['exit']))
        if it[0] == 'add' and not (c['add'] and c['add'][0] == it[4]): bad.append(('加碼不同', it, c['add']))
    res[m] = bad; json.dump(res, open(fo, 'w'), ensure_ascii=False)
print(day, '已檢查', len(res), '/', len(need), '分鐘', '有問題', {k: v for k, v in res.items() if v})
