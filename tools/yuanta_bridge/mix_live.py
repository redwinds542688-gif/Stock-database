# 2026-12-30 14:54 使用者「改」:虛擬C(A/B 互補版)盤中也要有即時資料。
#   引擎每分鐘算完 虛擬A(改進版虛擬 imp_virt)和 虛擬B(時時監控版虛擬 ssm_virt)後,用同一套互補規則合成 虛擬C,有變才推雲端(?vmix=push);
#   本機也存 engine_data/mix_log/<日>_virt.json。App 虛擬C 今天讀 ?vmix=<日>(收盤後排程仍用 tools/research/mix/mix_c.py 寫 app/*_c.json)。
#   規則和 mix_c.py 一樣(多空 A、B 兩邊都做、先到先做;同一分鐘同時出現 多單讓 B、空單讓 A;共用 12 檔、超額一次一檔且總持有 < 4 檔、500 萬額度;
#   寬度 < 20% 時 A 的速多 / 新多不做;每筆用自己那一套的出場)。盤中還沒出場的單也算進持有(佔檔數 / 額度),只出進場卡。
import json, re, collections

MIX_A_LBR = 0.20
MIX_OS_LATE = 4.5e6   # 2027-01-01 19:00 使用者「改」:額度(今天已成交 + 持倉漲停預留 + 這筆 ×2.1)會超過 450 萬 的原空新單不接,剩下額度留給其他類型(原空平均報酬最低 +1.47%)。C 24 天 1,540,638 → 1,546,061(+5,423,0 天變差;300~400 萬 +8,825~9,854 但有 1~2 天變差)。會影響實盤(主導$ 只做 C 有選的)。None = 關
MIX_STOP_DIR = False   # 2027-01-02 虛擬F 專用(virt_f.py 獨立行程才設 True):當天某方向已有一檔停損 → 同方向不再開新單 / 加碼。虛擬C / 實盤 = False,不動
MIX_PASS = None   # 2027-01-02 虛擬G 專用(virt_g.py 獨立行程才設):{(來源, 代碼, 方向, 進場分鐘)} = 進場過濾放行的單;不在裡面的照樣佔額度 / 檔數,但不算成績(空位不補人)。None = 不套(虛擬C / F / 實盤)
_ghost = lambda l: MIX_PASS is not None and (l['eng'], l['code'], l['sd'], l['t']) not in MIX_PASS
PRIO = lambda sd: 'B' if sd > 0 else 'A'
RX = re.compile(r"(\S+) (做多|做空) (\S+) 進 (\S+) → 現價 (\S+) · (\d+)張")
RXE = re.compile(r"(\S+) 做(多|空)進場 (\S+)$")
TYPS = ('原多', '原空', '新多', '新空', '速多', '速空')
mn_ = lambda x: int(x[:2]) * 60 + int(x[3:5])


def brd_at(br, t):
    k = [x for x in br if mn_(x) <= mn_(t)]
    return br[max(k, key=mn_)] if k else None


def _legs(eng, v):
    """v = {log, bt}:出場卡 → 已出場的腿;進場卡找不到出場的 → 還抱著的腿(xt = '13:31')"""
    out = []; seen = collections.Counter()
    for r in v.get('bt') or []:
        m = RX.match(r.get('body', ''))
        if not m: continue
        xt, sd, t, e, xp, lots = m.groups()
        code = r['title'].split()[2]
        out.append(dict(eng=eng, code=code, sd=1 if sd == '做多' else -1, t=t, xt=xt, e=float(e), xp=float(xp), lots=int(lots), v=r.get('vnet', 0), row=r, typ=r.get('typ')))
        seen[(code, t, float(e))] += 1
    for r in sorted(v.get('log') or [], key=lambda r: r.get('t', '')):
        if r.get('kind') not in ('long', 'short'): continue
        m = RXE.search(r.get('title', ''))
        if not m: continue
        code, e = m.group(1), float(m.group(3)); k = (code, r['t'], e)
        if seen[k] > 0: seen[k] -= 1; continue
        ml = re.search(r"(\d+)張", r.get('body', ''))
        typ = next((x for x in TYPS if x in r.get('body', '')), None)
        out.append(dict(eng=eng, code=code, sd=1 if m.group(2) == '多' else -1, t=r['t'], xt='13:31', e=e, xp=e, lots=int(ml.group(1)) if ml else 1, v=0, row=None, typ=typ, open=True))
    return out


def mix_day(A, B, br=None):
    """A / B = 當天 {log, bt}(卡片格式同 app/log_backfill.json / bt_fill.json);br = {HH:MM: 寬度 0~1} → (log, bt)"""
    SRC = {'A': A or {}, 'B': B or {}}
    G = collections.defaultdict(list)
    for eng in 'AB':
        for l in _legs(eng, SRC[eng]): G[(eng, l['code'], l['sd'], l['xt'])].append(l)
    br = br or {}

    def own(p):
        if br and MIX_A_LBR is not None and p['eng'] == 'A' and p['sd'] > 0 and p['legs'][0].get('typ') in ('速多', '新多'):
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
        if MIX_STOP_DIR and any(not _ghost(q) and q['sd'] == l['sd'] and q['xt'] <= t and '停損' in str((q.get('row') or {}).get('why')) for q in take): continue   # 2027-01-02 虛擬F
        amt = l['e'] * l['lots'] * 1000
        if i == 0 and MIX_OS_LATE and l.get('typ') == '原空' and used + sum(q[3] for q in open_) + amt * 2.1 > MIX_OS_LATE: continue   # 2027-01-01 19:00 額度快滿不接原空
        if used + sum(q[3] for q in open_) + amt * 2.1 > 5e6: continue
        if i == 0: p['ok'] = True; held[p['code']] = p
        used += amt; open_.append((max(l['xt'], t), l['xp'] * l['lots'] * 1000, p, l['e'] * 1.1 * l['lots'] * 1000)); take.append(l)
    ent_pool = collections.defaultdict(list)
    for eng in 'AB':
        for r in SRC[eng].get('log') or []:
            if r.get('kind') in ('long', 'short'):
                m = RXE.search(r.get('title', ''))
                if m: ent_pool[(eng, m.group(1), r['t'], float(m.group(3)))].append(r)
    log, bt = [], []
    for l in take:
        if _ghost(l): continue   # 2027-01-02 虛擬G 影子單
        k = (l['eng'], l['code'], l['t'], l['e'])
        if ent_pool[k]: log.append(ent_pool[k].pop(0))
        if l['row'] is not None: log.append(l['row']); bt.append(l['row'])
    key = lambda r: (r['t'], r['kind'] in ('profit', 'loss'))
    return sorted(log, key=key, reverse=True), sorted(bt, key=lambda r: r['t'], reverse=True)


_VMIX = {"d": None, "sig": None, "br_at": None, "br": {}}


def mix_virt_push(day, hm, A, B, log=print, push=None):
    """引擎每分鐘呼叫:A / B = 這輪 imp_virt / ssm_virt 的結果;合成虛擬C,有變才推雲端(?vmix=push)"""
    try:
        import v1zk_live as Z
        if A is None or B is None: return
        if _VMIX["br_at"] != (day, hm):
            try: _VMIX["br"] = {k: float(v) for k, v in (Z.imp_tri_ctx(day, Z.read_bars(day, {}, upto="13:31"))[4] or {}).items() if v is not None}
            except Exception: _VMIX["br"] = {}
            _VMIX["br_at"] = (day, hm)
        lg, bt = mix_day(A, B, _VMIX["br"])
        v = {"d": day, "log": lg, "bt": bt, "total": round(sum(r.get("vnet", 0) for r in bt))}
        v, lk = Z.live_lock(day, "C", v)   # 2027-01-02 即時成績鎖(收盤後第一份,之後不蓋)
        if lk: return v
        sig = json.dumps(v, ensure_ascii=False, sort_keys=True)
        if _VMIX["d"] == day and _VMIX["sig"] == sig: return v
        try:
            d = Z.HERE / "engine_data" / "mix_log"; d.mkdir(parents=True, exist_ok=True)
            (d / f"{day}_virt.json").write_text(sig, encoding="utf-8")
        except Exception: pass
        push = push or getattr(Z, "PUSH", None)
        if push:
            r = push("vmix=push", v)
            if not (r or {}).get("ok"): log("[虛擬C] 推雲端被拒", r); return v
        _VMIX.update(d=day, sig=sig)
        return v
    except Exception as e: log("[虛擬C] 這輪出錯", repr(e)[:200])
