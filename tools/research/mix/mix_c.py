# 2026-12-29 15:25 使用者「把這混合版 改成虛擬C 原虛擬C 改成E」:虛擬C = A/B 混合版(收盤後紀錄版)
#   同一天 改進版(虛擬A,app/bt_fill.json)和 時時監控版(虛擬B,app/bt_fill_a.json)一起跑:
#   2026-12-29 16:07 使用者「改」(互補版):多空 A、B 兩邊都做,先到先做;同一分鐘同時出現時 多單讓 B(B 多單出場抱得住)、空單讓 A;
#   共用 12 檔、超額一次一檔且總持有 < 4 檔、500 萬額度(成交 + 持倉漲停預留);同一檔被一邊拿走另一邊不進;每筆用自己那一套的出場。
#   20 天 11/27~12/24 +1,204,343、0 輸天、最差 +9,245(只用A 941,070 / 只用B 1,184,195,同一套合併模擬)
#   2026-12-29 16:20 使用者「改」:寬度 < 20%(全面重挫)時 A 不做多,額度留給 B 抄底(MIX_A_LBR;寬度 10%~40% 結果一樣穩;20 天 +41,142 → +1,245,485、最差 +14,351;
#     好處幾乎都在 12/16,誤砍 12/11 A 原多 2468 −6,076 → 列觀察)。
#   2026-12-29 16:26 使用者「改」:改成只讓 A 的 速多 / 新多 給 B、A 原多照做(不誤砍 12/11;寬度 10%~40% 結果一樣;20 天 +1,249,943、0 誤砍、最差 +13,638)。寬度讀 tools/research/mix/brd/<日>.json(電腦上 brd_dump.py 產生);沒有那天的檔就印警告、這條不套
#   (15:25 第一版 = 多單只做 B、空單 A+B:+1,168,957、最差 +14,351;把 A 自己找到的多單 68 檔 +19.8 萬丟掉,改成互補版)
# 用法:python3 tools/research/mix/mix_c.py [日期…](不給 = A、B 都有的每一天) → 寫 app/log_backfill_c.json、app/bt_fill_c.json(只換算到的日子)
import json, re, sys, collections
from pathlib import Path
R = Path(__file__).resolve().parents[3]; P = lambda n: R / 'app' / n
J = lambda n: json.loads(P(n).read_text(encoding='utf-8')) if P(n).exists() else {}
SRC = {'A': (J('bt_fill.json'), J('log_backfill.json')), 'B': (J('bt_fill_a.json'), J('log_backfill_a.json'))}
OWN = lambda sd: 'AB'                         # 切換開關:兩邊都做
PRIO = lambda sd: 'B' if sd > 0 else 'A'      # 同一分鐘同時出現:多單讓 B、空單讓 A
MIX_A_LBR = 0.20                              # 寬度 < 這個值時 A 的速多 / 新多不做(原多照做;None = 關)
BRD = Path(__file__).resolve().parent / 'brd'
mn_ = lambda x: int(x[:2]) * 60 + int(x[3:5])
def brd_at(br, t):
    k = [x for x in br if mn_(x) <= mn_(t)]
    return br[max(k, key=mn_)] if k else None
RX = re.compile(r"(\S+) (做多|做空) (\S+) 進 (\S+) → 現價 (\S+) · (\d+)張")

def legs(eng, d):
    out = []
    for r in SRC[eng][0].get(d) or []:
        m = RX.match(r.get('body', ''))
        if not m: continue
        xt, sd, t, e, xp, lots = m.groups()
        out.append(dict(eng=eng, code=r['title'].split()[2], sd=1 if sd == '做多' else -1, t=t, xt=xt, e=float(e), xp=float(xp), lots=int(lots), v=r.get('vnet', 0), row=r))
    return out

def day(d):
    G = collections.defaultdict(list)
    for eng in 'AB':
        for l in legs(eng, d): G[(eng, l['code'], l['sd'], l['xt'])].append(l)
    br = {}
    if MIX_A_LBR is not None:
        f = BRD / f'{d}.json'
        if f.exists(): br = json.loads(f.read_text(encoding='utf-8'))
        else: print(d, '⚠ 沒有寬度檔 tools/research/mix/brd/' + d + '.json,「寬度低 A 不做多」這天沒套')
    def own(p):
        if p['eng'] not in OWN(p['sd']): return False
        if br and p['eng'] == 'A' and p['sd'] > 0 and p['legs'][0]['row'].get('typ') in ('速多', '新多'):
            b = brd_at(br, p['legs'][0]['t'])
            if b is not None and b < MIX_A_LBR: return False
        return True
    pos = []
    for k, ls in G.items():
        ls.sort(key=lambda l: l['t']); pos.append(dict(eng=k[0], code=k[1], sd=k[2], legs=ls))
    ev = sorted(((l['t'], 0 if i else 1, 0 if PRIO(p['sd']) == p['eng'] else 1, i, n, p, l) for n, p in enumerate(pos) if own(p) for i, l in enumerate(p['legs'])), key=lambda x: x[:5])
    held, open_, used, take = {}, [], 0.0, []
    for t, _, _, i, _, p, l in ev:
        for o in [o for o in open_ if o[0] <= t]:
            open_.remove(o); used += o[1]
            if not any(q[2] is o[2] for q in open_): held.pop(o[2]['code'], None)
        if i > 0 and not p.get('ok'): continue
        if i == 0:
            if p['code'] in held: continue
            ov = l['e'] * 1000 > 200000; ovh = any(q[2]['legs'][0]['e'] * 1000 > 200000 for q in open_)
            if len(held) >= 12 - (1 if ovh else 0): continue
            if ov and (ovh or len(held) >= 4): continue
        amt = l['e'] * l['lots'] * 1000
        if used + sum(q[3] for q in open_) + amt * 2.1 > 5e6: continue
        if i == 0: p['ok'] = True; held[p['code']] = p
        used += amt; open_.append((max(l['xt'], t), l['xp'] * l['lots'] * 1000, p, l['e'] * 1.1 * l['lots'] * 1000)); take.append(l)
    ent_pool = collections.defaultdict(list)
    for eng in 'AB':
        for r in SRC[eng][1].get(d) or []:
            if r.get('kind') in ('long', 'short'):
                m = re.search(r"(\S+) 做(多|空)進場 (\S+)$", r.get('title', ''))
                if m: ent_pool[(eng, m.group(1), r['t'], float(m.group(3)))].append(r)
    log, bt = [], []
    for l in take:
        k = (l['eng'], l['code'], l['t'], l['e'])
        if ent_pool[k]: log.append(ent_pool[k].pop(0))
        log.append(l['row']); bt.append(l['row'])
    key = lambda r: (r['t'], r['kind'] in ('profit', 'loss'))
    return sorted(log, key=key, reverse=True), sorted(bt, key=lambda r: r['t'], reverse=True)

if __name__ == '__main__':
    ds = sys.argv[1:] or sorted(set(SRC['A'][0]) & set(SRC['B'][0]))
    LB, BF = J('log_backfill_c.json'), J('bt_fill_c.json')
    for d in ds:
        if not (SRC['A'][0].get(d) or SRC['B'][0].get(d)): print(d, 'A / B 都沒有資料,跳過'); continue
        lg, b = day(d); LB[d], BF[d] = lg, b
        print(d, len(b), '筆', f"{sum(r.get('vnet', 0) for r in b):+,}", '(A', sum(1 for r in b if '改進版' in r['body']), '/ B', sum(1 for r in b if '時時監控版' in r['body']), ')')
    for n, X in (('log_backfill_c.json', LB), ('bt_fill_c.json', BF)):
        P(n).write_text(json.dumps(dict(sorted(X.items())), ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
