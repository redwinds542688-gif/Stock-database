# 現有多單(原多 / 速多 / 新多,A / B)抱著時,出現『補跌』(族群上漲比15 ≥0.9 + 寬度同向數 ≥4 + 比族群15 ≤ L)→ 45 分內再跌 D% 且 台指減加權 > TH → 加碼 1 份(同張數),跟原單一起出場
import sys, os, json, re
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(H)); sys.path.insert(0, os.environ['ZK_HERE'])
import featdb_load4 as F
import v1zk_live as Z
mn = lambda x: int(x[:2]) * 60 + int(x[3:5])
RX = re.compile(r"(\S+) (做多|做空) (\S+) 進 (\S+) → 現價 (\S+) · (\d+)張")
GRID = [(L, D, TH) for L in (-0.5, -1.0) for D in (0.0, 0.5) for TH in (-9, 0.0)]
out = []
for src in sys.argv[1:]:
    V = json.load(open(f'{H}/{src}'))
    for d, v in sorted(V.items()):
        S, M = F.load(d)
        for r in v['bt']:
            m = RX.match(r['body'])
            if not m or m.group(2) != '做多': continue
            code = r['title'].split()[2]; xt, et, e, xp, n = m.group(1), m.group(3), float(m.group(4)), float(m.group(5)), int(m.group(6))
            ts = sorted(t for (c, t) in S if c == code and et <= t < xt and t <= '13:00')
            res = dict(src=src, d=d, name=r['title'].split()[1], typ=r.get('typ'), et=et, xt=xt, v=r['vnet'], add={})
            for L, D, TH in GRID:
                hit = None
                for i, t in enumerate(ts):
                    s = S[(code, t)]; mm = M.get(t) or {}
                    try: ok = s['族群上漲比15'] >= 0.9 and s['族群檔數'] >= 2 and mm['寬度同向數'] >= 4 and s['比族群15'] <= L
                    except (TypeError, KeyError): ok = False
                    if not ok: continue
                    for u in ts[i + 1:] if D > 0 else ts[i:i + 1]:
                        if mn(u) - mn(t) > 45: break
                        q = S[(code, u)]; mq = M.get(u) or {}
                        if q['c'] <= s['c'] * (1 - D / 100) and (mq.get('台指減加權') if mq.get('台指減加權') is not None else -9) > TH:
                            hit = (u, q['c']); break
                    if hit: break
                if hit: res['add'][str((L, D, TH))] = [hit[0], hit[1], round(Z.vnet(1, hit[1], xp, n))]
            out.append(res)
json.dump(out, open(f'{H}/lagadd.json', 'w'), ensure_ascii=False); print(len(out))
