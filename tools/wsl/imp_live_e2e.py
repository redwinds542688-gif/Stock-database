"""2026-12-27 使用者「測 最新規則 進出場 訊號 速度 同步」(只讀):改進版(主導$ 真實交易)模擬開盤
一分鐘一分鐘照實盤順序:引擎 ssm_live.ssm_round(時時監控版,給 IMP_SSM_X2 加倍用)→ ZKLive.round(改進版訊號 → 寫 imp_log 通知)
→ 中繼 Bridge.imp_auto_tick(全部進場過濾 / 張數 / 加倍 / 額度 → force_enter)→ 假通道照現價成交 → 餵這分鐘 1 分 K 給 trader(出場)。
程式 = 本 repo 最新版(暫存資料夾),資料 = 電腦中繼資料夾(唯讀連結);imp_log / ssm_log / 交易狀態都寫暫存;網路全擋。
比對:① 訊號:盤中寫出的通知 vs 收盤後 imp_day / imp_fast_day,是不是在下一分鐘寫出 ② 速度:每輪 時時監控版 / 改進版 秒數(改進版下單要等兩個都算完)
③ 同步:中繼實際進場(張數 / 加倍 / 擋掉原因)vs 收盤後回測 _imp_pick 選的單 ④ 出場:trader 出場時間 vs 回測出場時間 ±1 分
用法:python3 imp_live_e2e.py <中繼資料夾> <日期...>"""
import sys, os, json, shutil, tempfile, types, datetime as dt, glob, time, socket
from collections import Counter
def _nonet(*a, **k): raise OSError("測試不准連網路")
socket.socket.connect = _nonet; socket.create_connection = _nonet
B = os.path.abspath(sys.argv[1]); SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "yuanta_bridge")
W = tempfile.mkdtemp(prefix="impe2e_")
for f in glob.glob(os.path.join(SRC, "*.py")) + [os.path.join(SRC, "VERSION")]:
    if os.path.exists(f): shutil.copy(f, W)
os.makedirs(os.path.join(W, "engine_data", "imp_log")); os.makedirs(os.path.join(W, "engine_data", "ssm_log"))
for d in ("bars_yuanta", "kline_futures"):
    if os.path.exists(os.path.join(B, d)): os.symlink(os.path.join(B, d), os.path.join(W, d))
for d in os.listdir(os.path.join(B, "engine_data")):
    if d not in ("imp_log", "ssm_log") and os.path.isdir(os.path.join(B, "engine_data", d)): os.symlink(os.path.join(B, "engine_data", d), os.path.join(W, "engine_data", d))
for f in glob.glob(os.path.join(B, "engine_data", "codes_*.json")) + glob.glob(os.path.join(B, "engine_data", "iron_flags.json")): os.symlink(f, os.path.join(W, "engine_data", os.path.basename(f)))
sys.path.insert(0, W); os.chdir(W)
TW = dt.timezone(dt.timedelta(hours=8)); NOW = [None]; LOG = []
import v1zk_live as Z
import ssm_live as SS
import trader as T
T.AUTO_OFF_ALL = True
T.Trader.elig_missing = lambda self: ""; T.Trader.pool_missing = lambda self: ""
import yuanta_bridge as YB
YB.log = lambda *a, **k: LOG.append(" ".join(str(x) for x in a)); YB.now_tw = lambda: NOW[0]; YB.FAMILY = False
src = __import__("inspect").getsource(Z._imp_pick).replace('return {"d": day,', 'return {"sel": sel, "d": day,', 1)
exec(compile(src, "pick_sel", "exec"), Z.__dict__)

class GW:
    def __init__(s): s.sent = []; s.n = 0
    def send(s, code, mkt, side, lots, price, typ, tif, tag='', flag=' '): s.n += 1; no = f"A{s.n:05d}"; s.sent.append(dict(no=no, code=code, side=side, lots=lots, price=price, tag=tag)); return no
    def cancel(s, no, code='', bs=None, typ=None): s.sent.append(dict(cancel=no, code=code))
    def place_oco(s, *a): s.sent.append(dict(oco=a))
    def delete_oco(s, no):
        s.sent.append(dict(del_oco=no))
        try: s.t.on_strategy_delete_reply(no, 0, "")
        except Exception: pass
mi = lambda t: int(t[:2]) * 60 + int(t[3:5]); hm = lambda m: f"{m // 60:02d}:{m % 60:02d}"
def setnow(day, m, s=0): y, mo, d = map(int, day.split("-")); NOW[0] = dt.datetime(y, mo, d, m // 60, m % 60, s, tzinfo=TW)
def jl(p):
    try: return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    except Exception: return []

def run_day(day):
    LOG.clear(); TB = Z.read_bars(day, {}); names = Z._names(day)
    for f in glob.glob(os.path.join(W, "engine_data", "*_log", "*")) + glob.glob(os.path.join(W, "engine_data", "zk_*.json")): os.remove(f)
    tmp = tempfile.mkdtemp(dir=W); setnow(day, 8 * 60 + 40)
    cfg = {"TRADE_ENABLE": "1", "TRADE_AUTO": "1", "TRADE_STOP_FILE": os.path.join(tmp, "STOP"), "TRADE_STATE_FILE": os.path.join(tmp, "st.json"),
           "TRADE_REALENT_FILE": os.path.join(tmp, "re.json"), "TRADE_BROKER_STOP": "0", "TRADE_CARRY_FILE": os.path.join(tmp, "carry.json"),
           "TRADE_MAX_LOSS": "35000", "TRADE_KILL_LOSS": "50000", "TRADE_MAX_POS": "12"}
    g = GW(); t = T.Trader(cfg, g, lambda *a: LOG.append(" ".join(str(x) for x in a)), lambda: NOW[0]); g.t = t
    CARDS = []; t.post = lambda *a, **k: None; t.alert = lambda *a, **k: None; t.post_card = lambda it: CARDS.append((t.hm(), it))
    Y = {}
    def ref(c):
        if c not in Y:
            try: Y[c] = Z._prev_close(day, c)
            except Exception: Y[c] = None
        return Y[c] or t.last_px.get(c)
    t.ref_of = ref; t.br_now = lambda: 0.5; t.tx_last = lambda kind: (hm(mi(t.hm())), NOW[0].timestamp() + 999)
    try: t.prime([])
    except Exception: pass
    S = YB.Bridge.__new__(YB.Bridge)
    S.trader = t; S.codes = []; S.pending_sub = []; S.quotes = types.SimpleNamespace(meta={}); S.ex_from_files = lambda c: "tse"
    S.Y = types.SimpleNamespace(enumMarketType=types.SimpleNamespace(TWSE=1, TWOTC=2))
    eng = types.SimpleNamespace(_cloud_send=lambda it, x: True)
    z = Z.ZKLive(eng, {}, lambda *a: LOG.append(" ".join(str(x) for x in a)))
    fn = os.path.join(W, "engine_data", "imp_log", f"{day}_notes.jsonl")
    def fill_new():
        for s_ in list(g.sent):
            if s_.get("filled") or "no" not in s_: continue
            s_["filled"] = True; c = s_["code"]; lp = t.last_px.get(c) or s_["price"]
            px = min(lp, s_["price"]) if (s_["side"] == "B" and s_["price"]) else max(lp, s_["price"]) if s_["price"] else lp
            t.on_report(51, s_["no"], 0, s_["lots"] * 1000, px, basket=s_["tag"], code=c)
    bar = lambda c, tm: next((r for r in TB.get(c) or [] if r[0] == tm), None)
    SEC = []; ent = {}; ex = {}
    for m in range(mi("09:01"), mi("13:31")):
        cur = hm(m); setnow(day, m, 1)
        t0 = time.time()
        try: SS.ssm_round(day, cur, {}, lambda *a: LOG.append(" ".join(str(x) for x in a)), names=names)
        except Exception as e: LOG.append(f"ssm_round 出錯 {cur} {e!r}")
        t1 = time.time()
        try: z.round(day, cur)
        except Exception as e: LOG.append(f"z.round 出錯 {cur} {e!r}")
        t2 = time.time(); SEC.append((t1 - t0, t2 - t1, cur))
        codes = sorted({n["code"] for n in jl(fn)} | set(t.positions))
        for c in codes:   # 上一根收盤 = 現價
            r = bar(c, hm(m - 1))
            if r: t.on_tick(c, r[4])
        setnow(day, m, 2); S._ia_at = 0
        try: S.imp_auto_tick(day)
        except Exception as e: LOG.append(f"imp_auto_tick 出錯 {cur} {e!r}")
        fill_new()
        try: t.step([])
        except Exception as e: LOG.append(f"step 出錯 {e!r}")
        fill_new()
        if cur == t.force_exit:   # 中繼 13:24 平倉流程(bridge 叫 trader.close_now)
            try: t.close_now(cur)
            except Exception as e: LOG.append(f"close_now 出錯 {e!r}")
            fill_new()
            for c in list(ent):
                p = t.positions.get(c)
                if c not in ex and (p is None or p.get("state") == T.EXITING or not int(p.get("qty") or 0)): ex[c] = (cur, t.last_px.get(c))
        for c in list(t.positions):
            p = t.positions[c]
            if p.get("qty"):
                if c not in ent: ent[c] = [cur, p.get("entry"), p.get("qty"), p.get("qty")]
                ent[c][3] = max(ent[c][3], int(p.get("qty") or 0))
        for c in codes:
            r = bar(c, cur)
            if not r: continue
            _, o_, h_, l_, c_, v_ = r
            for j, px in enumerate([o_, l_, h_, c_] if c_ >= o_ else [o_, h_, l_, c_]):
                setnow(day, m, 10 + j * 12)
                try: t.on_tick(c, px)
                except Exception as e: LOG.append(f"tick 出錯 {c} {e!r}")
                fill_new()
                p = t.positions.get(c)
                if c in ent and c not in ex and (p is None or p.get("state") in (T.EXITING,)): ex[c] = (cur, px)
    # ① 訊號同步
    N = jl(fn); full = Z.imp_day(day, {}, upto="13:31"); fullF = Z.imp_fast_day(day, {}, upto="13:31")
    FK = {(x["code"], x["sd"], x["t"]) for x in full + fullF}
    late = [n for n in N if mi(n["sent"]) - mi(n["t"]) != 1]
    nofull = [n for n in N if (n["code"], n["sd"], n["t"]) not in FK]
    a1 = sorted(a for a, _, _ in SEC); a2 = sorted(b for _, b, _ in SEC); tot = sorted(a + b for a, b, _ in SEC)
    print(f"\n==== {day} 改進版通知 盤中寫出 {len(N)} 則 · 收盤後重算沒有的 {len(nofull)} · 不是下一分鐘寫出 {len(late)}")
    for n in nofull[:6]: print("   !! 盤中有、收盤後沒有", n["code"], n["sd"], n["t"], n.get("e"))
    for n in late[:6]: print("   !! 晚寫", n["t"], "→", n["sent"], n["code"])
    print(f"  速度(每分鐘,改進版下單要等兩個都算完):時時監控版 平均 {sum(a1)/len(a1):.1f} 秒 最慢 {a1[-1]:.1f} · 改進版 平均 {sum(a2)/len(a2):.1f} 最慢 {a2[-1]:.1f} · 合計 平均 {sum(tot)/len(tot):.1f} 中位 {tot[len(tot)//2]:.1f} 最慢 {tot[-1]:.1f} 秒({max(SEC, key=lambda x: x[0]+x[1])[2]})")
    # ③ 中繼 vs 回測
    au = jl(os.path.join(W, "engine_data", "imp_log", f"{day}_auto.jsonl"))
    r = Z.imp_bt_day(day, {}); sel = (r or {}).get("sel") or []
    BT = {}
    for o in sel:
        if o.get("pb_add"): continue
        BT.setdefault((o["code"], o["sd"]), []).append(o)
    ok_in = [a for a in au if a.get("ok")]
    # 2026-12-27 18:50 使用者「改好」:時時監控版後到加碼(中繼 imp_sxa_tick)記在 <日>_trades.jsonl ev=sxa,也算中繼的加碼
    ok_in += [dict(a, add=True) for a in jl(os.path.join(str(t.state_file.parent), "engine_data", "imp_log", f"{day}_trades.jsonl")) if a.get("ev") == "sxa" and a.get("ok") and a.get("sd")]
    x2 = [l for l in LOG if "時時監控版也進" in l]
    print(f"  中繼:處理 {len(au)} 則 · 進場/加碼送出 {len(ok_in)} · 不做 {len(au) - len(ok_in)} · 時時監控版加倍 {len(x2)} 次 · 回測選 {sum(len(v) for v in BT.values())} 筆(不含回本加碼)")
    for w, n in Counter(str(a.get("why"))[:46] for a in au if not a.get("ok")).most_common(12): print(f"     不做 {n} 則:{w}")
    for l in x2: print("     加倍", l[:90])
    RL = {}
    for a in ok_in: RL.setdefault((a["code"], a["sd"]), []).append(a)
    mis = 0
    for k in sorted(set(BT) | set(RL), key=lambda k: min([o["t"] for o in BT.get(k, [])] + [str(a.get("k", "")).split("|")[2] if str(a.get("k", "")).count("|") >= 2 else "99" for a in RL.get(k, [])])):
        b = BT.get(k, []); rl = RL.get(k, [])
        bl = [(o["t"], int(o.get("lots") or 0), "加" if o.get("add") else "新") for o in b]
        rr = [(str(a.get("k", "")).split("|")[2] if str(a.get("k", "")).count("|") >= 2 else "?", int(a.get("lots") or 0), "加" if a.get("add") or a.get("gg") else "新") for a in rl]
        same = sorted((x[1], x[2]) for x in bl) == sorted((x[1], x[2]) for x in rr)
        mis += not same
        if not same:
            why = [str(a.get("why"))[:50] for a in au if (a.get("code"), a.get("sd")) == k and not a.get("ok")]
            print(f"   !! {k[0]} {'多' if k[1] > 0 else '空'} 回測 {bl} | 中繼 {rr}" + (f" | 中繼不做:{why[:2]}" if why else ""))
    print(f"  同步:回測 vs 中繼 進場 / 張數 不一樣 {mis} 檔")
    # ④ 出場
    nb = 0
    for c, (et, ep, q0, qm) in sorted(ent.items(), key=lambda z_: z_[1][0]):
        bo = [o for o in sel if o["code"] == c and not o.get("add") and not o.get("pb_add")]
        bx = (bo[0].get("xt"), bo[0].get("xp"), str(bo[0].get("why") or "")[:20]) if bo else None
        lx = ex.get(c)
        ok = bool(bx and bx[0] and lx and abs(mi(lx[0]) - mi(bx[0])) <= 1)
        nb += not ok
        if not ok: print(f"   !! {c} 進 {et} @{ep} {q0}→{qm}張 | 回測出 {bx} | trader 出 {lx}")
    print(f"  出場:中繼實際進場 {len(ent)} 檔 · 出場時間對不上(±1 分){nb}")
    print(f"  推卡:成交後推的改進版卡 {sum(1 for _, it in CARDS if '改進版' in str(it.get('title', '')))} 張 · trader 今天淨 {t.pnl:+,.0f} · 回測主導 {(r or {}).get('total', '?')}")
    errs = [l for l in LOG if "出錯" in l or "Traceback" in l]
    if errs:
        print(f"  出錯 {len(errs)} 行:")
        for l in Counter(e[:120] for e in errs).most_common(6): print("    ", l)

for day in sys.argv[2:]:
    t0 = time.time(); run_day(day); print(f"  ({day} 跑了 {time.time() - t0:.0f} 秒)", flush=True)
shutil.rmtree(W, ignore_errors=True)
