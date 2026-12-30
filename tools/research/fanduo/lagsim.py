# 補跌多 候選單:族群上漲比15 ≥0.9(≥2 檔)+ 寬度同向數 ≥4 + 比族群15 ≤ −1 → 45 分內 再跌 0.5% 且 台指減加權 > TH 那根收盤做多;
#   出場:收盤跌破進場 −3%(停損 3%)或 13:24;張數 = 主導$ 分級 NEW();每檔每天只做第一筆。輸出 App 卡片格式(bt / log)
import sys, os, json
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(H)); sys.path.insert(0, os.environ['ZK_HERE'])
import featdb_load4 as F
import v1zk_live as Z
mn = lambda x: int(x[:2]) * 60 + int(x[3:5])
TH = float(sys.argv[3]); SL = 3.0
days = [d for d in F.days() if '2026-11-27' <= d <= '2026-12-30'][int(sys.argv[1])::int(sys.argv[2])]
out = {}
for d in days:
    S, M = F.load(d); by = {}
    for (c, t), s in S.items(): by.setdefault(c, {})[t] = s
    names = Z._names(d) or {}
    log, bt = [], []
    for c, bars in by.items():
        ts = sorted(bars); done = False
        for i, t in enumerate(ts):
            if done or t > '13:00': break
            s = bars[t]; m = M.get(t) or {}
            try: ok = s['族群上漲比15'] >= 0.9 and s['族群檔數'] >= 2 and m['寬度同向數'] >= 4 and s['比族群15'] <= -1
            except (TypeError, KeyError): ok = False
            if not ok: continue
            for j in range(i + 1, len(ts)):
                q = bars[ts[j]]; mq = M.get(ts[j]) or {}
                if mn(ts[j]) - mn(t) > 45 or ts[j] > '13:00': break
                if q['c'] <= s['c'] * 0.995 and (mq.get('台指減加權') if mq.get('台指減加權') is not None else -9) > TH:
                    e = q['c']; lots = Z.NEW(e) or 1; xt = xp = None; why = '13:24'
                    for k in range(j + 1, len(ts)):
                        qq = bars[ts[k]]
                        if ts[k] >= '13:24': xt, xp = ts[k], qq['c']; break
                        if qq['c'] <= e * (1 - SL / 100): xt, xp, why = ts[k], qq['c'], '停損3%'; break
                    if xp is None: xt, xp = ts[-1], bars[ts[-1]]['c']
                    nm = names.get(c, c); net = Z.vnet(1, e, xp, lots); pct = (xp / e - 1) * 100
                    log.append({"t": ts[j], "title": f"{nm} {c} 做多進場 {e:g}", "body": f"{ts[j]} 多 · {lots}張 · 補跌多", "kind": "long", "bt": 1})
                    ex = {"t": xt, "title": f"{'✅' if net >= 0 else '⚠⚠'} {nm} {c} {'出場' if why == '13:24' else '停損'} {pct:+.1f}%", "body": f"{xt} 做多 {ts[j]} 進 {e:g} → 現價 {xp:g} · {lots}張 · 補跌多", "kind": "profit" if net >= 0 else "loss", "bt": 1, "vnet": round(net), "why": why, "typ": "補跌多"}
                    log.append(ex); bt.append(ex); done = True; break
            if done: break
    out[d] = {"log": log, "bt": bt}
json.dump(out, open(f'{H}/lagsim_{sys.argv[3]}_{sys.argv[1]}.json', 'w'), ensure_ascii=False); print(sys.argv[1], sum(len(v['bt']) for v in out.values()))
