# 2026-12-27 21:24 使用者「都測」:虛擬D = OBV 做空版(只看 Oa/Ob/Oc)紀錄 → App 卡片(和虛擬C 同格式)
# 規則(研究版 obv3.py):做空 Oa < Ob < Oc 剛排好 + 三條線同時往下;大盤(等權離開盤)≤ +0.655%、在 VWAP 下;
#   不做「離 VWAP < −1.66% 且 大盤 > −1.23%」;2026-12-27 21:49 使用者「總不可以大漲的日子 寬度很高的日子 你還在做空吧」→ 台指減加權 > 0.3% 或 寬度 > 0.75 不空;
#   停損 3%,其他抱到 13:24;09:15~12:45、對昨收 ±7%、20 萬分級 3/2/1、同時 12 檔、500 萬
#   2026-12-28 00:01 使用者「改 第五個加碼」:只做 09:15~09:20 進場(使用者指定時段)+ 第 5 根沒有輸單樣子(已賺 ≥ 0、OBV 仍在 Ob 下 0.5 倍均量、收在 Ka 下 0.1%)加碼同張數(出場同原單)
#   研究版 OBVEND=09:20 OBVADD=5;OBVF = "大盤<=0.655 and 離VWAP<=0.099 and not (離VWAP<-1.66 and 大盤>-1.23) and not 台指減加權>0.3 and not 寬度>0.75"(OBVSIDE=short OBVX=none)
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
        ad = '加碼 · ' if z.get('add_of') else ''
        log.append({'t': z['t'], 'title': f'{n} {c} 做空進場 {num(e)}', 'body': f"{z['t']} 空 · {k}張 · {ad}OBV空", 'kind': 'short', 'bt': 1})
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
