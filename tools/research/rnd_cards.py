# 2026-12-26 使用者「增加 虛擬E(原虛擬C)=隨意多空」(先做紀錄版):電腦 pivot1225/rnd_virt.py 算好的每日虛擬 → App 卡片
# 用法:python3 tools/research/rnd_cards.py <rnd_virt 檔…>(單日 {d, trades, total} 或 {日期: 單日})
# 2026-12-26 07:27 使用者「開」:多空都有(side 1 = 多、−1 = 空)
# 只換檔案裡有的日子;寫 app/log_backfill_e.json(進場 + 出場)、app/bt_fill_e.json(出場)
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: os.path.join(ROOT, *a)
def num(v): return f'{v:g}'
_names = {}
def names(d):
    if d not in _names:
        m = {}
        for f in (P('kline_cloud', 'pools', f'{d}.json'), P('pool.json')):
            try:
                j = json.load(open(f, encoding='utf-8')); pl = j['pool'] if isinstance(j, dict) else j
                for x in pl: m.setdefault(str(x['code']), x.get('name') or str(x['code']))
            except Exception: pass
        _names[d] = m
    return _names[d]
def cards(day):
    d = day['d']; nm = names(d); log, bt = [], []
    for z in day['trades']:
        c = str(z['code']); n = nm.get(c, c); k = z['張']; e, x = z['e'], z['x']
        tag = z['規則'] + (' · A級加碼' if z.get('A') else '')
        sd = z.get('side', -1); sw = '多' if sd > 0 else '空'
        log.append({'t': z['t'], 'title': f'{n} {c} 做{sw}進場 {num(e)}', 'body': f"{z['t']} {sw} · {k}張 · {tag} · 隨意多空", 'kind': 'long' if sd > 0 else 'short', 'bt': 1})
        pct = (x - e) / e * 100 * (1 if sd > 0 else -1); win = z['vnet'] > 0
        ex = {'t': z['xt'], 'title': (f'✅ {n} {c} 出場 {pct:+.1f}%' if win else f'⚠⚠ {n} {c} 出場 {pct:+.1f}% 立即平倉'),
              'body': f"{z['xt']} 做{sw} {z['t']} 進 {num(e)} → 現價 {num(x)} · {k}張 · 隨意多空", 'kind': 'profit' if win else 'loss',
              'bt': 1, 'vnet': z['vnet'], 'why': z['why'], 'typ': z['規則']}
        log.append(ex); bt.append(dict(ex))
    key = lambda c: c['t']
    return sorted(log, key=key, reverse=True), sorted(bt, key=key, reverse=True)
def main(files):
    LB, BF = P('app', 'log_backfill_e.json'), P('app', 'bt_fill_e.json')
    lb = json.load(open(LB, encoding='utf-8')) if os.path.exists(LB) else {}
    bf = json.load(open(BF, encoding='utf-8')) if os.path.exists(BF) else {}
    for f in files:
        j = json.load(open(f, encoding='utf-8')); days = [j] if 'trades' in j else list(j.values())
        for day in days:
            lb[day['d']], bf[day['d']] = cards(day)
            print(day['d'], len(day['trades']), '筆', f"{day['total']:+,}")
    for fn, obj in ((LB, lb), (BF, bf)):
        json.dump(dict(sorted(obj.items())), open(fn, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('合計', len(bf), '天', sum(len(v) for v in bf.values()), '筆', f"{sum(c['vnet'] for v in bf.values() for c in v):+,}")
if __name__ == '__main__': main(sys.argv[1:])
