# 2026-12-27 21:24 使用者「都測」:虛擬D = OBV 做空版(只看 Oa/Ob/Oc)紀錄 → App 卡片(和虛擬C 同格式)
# 規則(研究版 obv3.py):做空 Oa < Ob < Oc 剛排好 + 三條線同時往下;大盤(等權離開盤)≤ +0.655%、在 VWAP 下;
#   不做「離 VWAP < −1.66% 且 大盤 > −1.23%」;停損 3%,其他抱到 13:24;09:15~12:45、20 萬分級 3/2/1、同時 12 檔、500 萬
# 用法:python3 tools/research/obv3/obv_cards.py <obv3 結果 {日期: {d, trades, total}}>  → app/log_backfill_d.json、app/bt_fill_d.json(只換檔案裡有的日子)
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
P = lambda *a: os.path.join(ROOT, *a)
num = lambda v: f'{v:g}'
_nm = {}
def names(d):
    if d not in _nm:
        m = {}
        for f in (P('kline_cloud', 'pools', f'{d}.json'), P('pool.json')):
            try:
                j = json.load(open(f, encoding='utf-8')); pl = j['pool'] if isinstance(j, dict) else j
                for x in pl: m.setdefault(str(x['code']), x.get('name') or str(x['code']))
            except Exception: pass
        _nm[d] = m
    return _nm[d]
A = json.load(open(sys.argv[1], encoding='utf-8'))
fl, fb = P('app', 'log_backfill_d.json'), P('app', 'bt_fill_d.json')
L = json.load(open(fl, encoding='utf-8')) if os.path.exists(fl) else {}
B = json.load(open(fb, encoding='utf-8')) if os.path.exists(fb) else {}
tot = 0
for d, day in sorted(A.items()):
    nm = names(d); log, bt = [], []
    for z in day['trades']:
        c = str(z['code']); n = nm.get(c, c); k = z['lots']; e, x = z['e'], z['xp']
        log.append({'t': z['t'], 'title': f'{n} {c} 做空進場 {num(e)}', 'body': f"{z['t']} 空 · {k}張 · OBV空", 'kind': 'short', 'bt': 1})
        pct = (e - x) / e * 100; win = z['vnet'] > 0
        ex = {'t': z['xt'], 'title': (f'✅ {n} {c} 出場 {pct:+.1f}%' if win else f'⚠⚠ {n} {c} 出場 {pct:+.1f}% 立即平倉'),
              'body': f"{z['xt']} 做空 {z['t']} 進 {num(e)} → 現價 {num(x)} · {k}張 · OBV空", 'kind': 'profit' if win else 'loss',
              'bt': 1, 'vnet': z['vnet'], 'why': z['why'], 'typ': 'OBV空'}
        log.append(ex); bt.append(ex)
    L[d] = sorted(log, key=lambda r: (r['t'], r['kind'] in ('profit', 'loss')), reverse=True); B[d] = sorted(bt, key=lambda r: r['t'], reverse=True); tot += day['total']
srt = lambda o: {k: o[k] for k in sorted(o)}
json.dump(srt(L), open(fl, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump(srt(B), open(fb, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(len(A), '天', f'{tot:+,}')
