"""2026-12-03 個股看盤:把電腦中繼存的逐筆檔(ticks_yuanta/<日>.csv:code,time,sn,price,vol,flag,bid,ask)照中繼 tf_add 同一套壓成每分鐘彙總,
補推 Worker ?tflow=push(今天中繼還沒更新到新版、或補過去幾天)。金鑰從 bridge.env 讀,不印出來。
用法(電腦 WSL):python3 tflow_backfill.py /mnt/c/Yuanta/bridge 2026-12-03"""
import csv, json, sys, urllib.request
B, day = sys.argv[1], sys.argv[2]
cfg = {l.split('=', 1)[0].strip(): l.split('=', 1)[1].strip() for l in open(f'{B}/bridge.env', encoding='utf-8', errors='replace') if '=' in l and not l.lstrip().startswith('#')}
W = cfg.get('WORKER_URL', 'https://twse-proxy.redwinds542688.workers.dev').rstrip('/'); K = cfg.get('PUSH_KEY', '')
hm = lambda t: max('09:00', min('13:30', t[:5]))
M = {}; seen = {}
for r in csv.DictReader(open(f'{B}/ticks_yuanta/{day}.csv', encoding='utf-8', errors='replace')):
    try:
        code, t, sn, px, vol, bid, ask = r['code'], r['time'], int(float(r['sn'])), float(r['price']), int(float(r['vol'])), float(r['bid'] or 0), float(r['ask'] or 0)
    except Exception: continue
    if int(r.get('flag') or 0) > 3 or sn < 0 or not (px > 0) or vol <= 0: continue
    if sn <= seen.get(code, 0): continue
    seen[code] = sn
    mm = hm(t); sd = 1 if ask <= 0 < bid else -1 if bid <= 0 < ask else 1 if ask > 0 and px >= ask - 1e-9 else -1 if bid > 0 and px <= bid + 1e-9 else 0
    a = M.setdefault(mm, {}).get(code)
    if a is None: a = M[mm][code] = [0, 0, 0, 0, px, px, px, px, 0, []]
    if sd > 0: a[0] += vol
    elif sd < 0: a[1] += vol
    if vol >= 20 and sd: a[2 if sd > 0 else 3] += 1; a[9].append([int(t[6:8] or 0), px, vol, sd])
    a[5] = max(a[5], px); a[6] = min(a[6], px); a[7] = px; a[8] += vol
ok = 0
for mm in sorted(M):
    rq = urllib.request.Request(W + '/?tflow=push', data=json.dumps({'d': day, 'm': mm, 'data': M[mm]}, separators=(',', ':')).encode(), method='POST',
                                headers={'Content-Type': 'application/json', 'X-Push-Key': K, 'User-Agent': 'Mozilla/5.0'})
    try: ok += bool(json.loads(urllib.request.urlopen(rq, timeout=15).read().decode()).get('ok'))
    except Exception as e: print(mm, '失敗', repr(e)[:100])
print(day, '分鐘', len(M), '推成功', ok, '檔數', len({c for m in M.values() for c in m}))
