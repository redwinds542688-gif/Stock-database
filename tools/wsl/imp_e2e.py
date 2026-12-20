"""2026-12-20 使用者「測 新規則 進出場 訊號 速度 同步 顯示 是否正確」:改進版 回測(_imp_pick)vs 中繼 trader 實際出場 逐筆重播(只讀)。
在暫存資料夾跑:程式 = 本 repo tools/yuanta_bridge 最新版(週一要跑的),資料 = 電腦中繼資料夾的 1 分 K / 加權 / 台指期 / codes(唯讀連結)。
每天:回測選到的單(含速單加碼、新多回本加碼)→ 照回測的進場分鐘 / 價 / 張數 / 旗標,用中繼 imp_auto_tick 同一套參數 force_enter / imp_add,
假通道馬上照價成交;之後一分鐘一分鐘餵 1 分 K(開 → 高/低 → 收 四筆報價),跑中繼的 新空警訊 / 轉強 / 假跌破 / 等破低比大盤強 / 突破開盤轉弱 / 寬度路沒漲 / 回本加碼 判斷 + trader.step。
比:每筆出場分鐘、價、原因(回測 vs trader)。用法:python3 imp_e2e.py <中繼資料夾> <日期...>"""
import sys, os, json, shutil, tempfile, types, datetime as dt, re, glob
B = os.path.abspath(sys.argv[1]); SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "yuanta_bridge")
W = tempfile.mkdtemp(prefix="impe2e_")
for f in glob.glob(os.path.join(SRC, "*.py")): shutil.copy(f, W)
for f in ("VERSION",):
    if os.path.exists(os.path.join(SRC, f)): shutil.copy(os.path.join(SRC, f), W)
os.makedirs(os.path.join(W, "engine_data", "imp_log"))
for d in ("bars_yuanta", "kline_futures"): os.symlink(os.path.join(B, d), os.path.join(W, d))
for d in os.listdir(os.path.join(B, "engine_data")):   # 唯讀資料夾(歷史 K、加權…)連結;imp_log 不連(寫暫存)
    if d != "imp_log" and os.path.isdir(os.path.join(B, "engine_data", d)): os.symlink(os.path.join(B, "engine_data", d), os.path.join(W, "engine_data", d))
for f in glob.glob(os.path.join(B, "engine_data", "codes_*.json")) + glob.glob(os.path.join(B, "engine_data", "iron_flags.json")): os.symlink(f, os.path.join(W, "engine_data", os.path.basename(f)))
sys.path.insert(0, W); os.chdir(W)
TW = dt.timezone(dt.timedelta(hours=8)); NOW = [None]
import v1zk_live as Z
import trader as T
T.AUTO_OFF_ALL = True
T.Trader.elig_missing = lambda self: ""; T.Trader.pool_missing = lambda self: ""
import yuanta_bridge as YB
YB.log = lambda *a, **k: LOG.append(" ".join(str(x) for x in a))
LOG = []; BLK = {}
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

def mi(t): return int(t[:2]) * 60 + int(t[3:5])
def hm(m): return f"{m // 60:02d}:{m % 60:02d}"
def setnow(day, m, s=0): y, mo, d = map(int, day.split("-")); NOW[0] = dt.datetime(y, mo, d, m // 60, m % 60, s, tzinfo=TW)

def run_day(day):
    r = Z.imp_bt_day(day, {})
    if not r: print(day, "回測讀不到"); return
    sel = r["sel"]; TB = Z.read_bars(day, {})
    try: Y = {c: Z._prev_close(day, c) for c in {o["code"] for o in sel}}
    except Exception: Y = {}
    tmp = tempfile.mkdtemp(dir=W); setnow(day, 8 * 60 + 40)
    cfg = {"TRADE_ENABLE": "1", "TRADE_AUTO": "1", "TRADE_STOP_FILE": os.path.join(tmp, "STOP"), "TRADE_STATE_FILE": os.path.join(tmp, "st.json"),
           "TRADE_REALENT_FILE": os.path.join(tmp, "re.json"), "TRADE_BROKER_STOP": "0", "TRADE_CARRY_FILE": os.path.join(tmp, "carry.json"), "TRADE_MAX_LOSS": "0", "TRADE_KILL_LOSS": "0"}
    g = GW(); t = T.Trader(cfg, g, lambda *a: LOG.append(" ".join(str(x) for x in a)), lambda: NOW[0]); g.t = t
    t.post = lambda *a, **k: None; t.alert = lambda *a, **k: None; t.post_card = lambda it: None
    t.ref_of = lambda c: Y.get(c) or t.last_px.get(c)
    t.br_now = lambda: 0.5; t.tx_last = lambda kind: (hm(mi(t.hm())), NOW[0].timestamp() + 999)
    try: t.prime([])
    except Exception: pass
    S = types.SimpleNamespace(trader=t)
    for nm in ("imp_ns_warn_tick", "imp_nl_zb_tick", "imp_ns_rev_tick", "imp_ns_drs_tick", "imp_ns_fb_tick", "imp_nl_obw_tick", "imp_pba_tick"):
        if nm in YB.Bridge.__dict__: setattr(S, nm, types.MethodType(YB.Bridge.__dict__[nm], S))
    ent = {}   # minute → [sel items to enter at that minute's start(訊號那根收完的下一分鐘)]
    for o in sel:
        if o.get("pb_add"): continue   # 回本加碼由中繼 imp_pba_tick 自己判
        ent.setdefault(hm(mi(o["t"]) + 1), []).append(o)
    codes = sorted({o["code"] for o in sel})
    live = {}   # code → dict(exits=[...])
    def fill_new():
        for s_ in list(g.sent):
            if s_.get("filled") or "no" not in s_: continue
            s_["filled"] = True; c = s_["code"]; lp = t.last_px.get(c) or s_["price"]   # 讓檔限價單 = 照現價成交(元大實際也是)
            px = min(lp, s_["price"]) if (s_["side"] == "B" and s_["price"]) else max(lp, s_["price"]) if s_["price"] else lp
            t.on_report(51, s_["no"], 0, s_["lots"] * 1000, px, basket=s_["tag"], code=c)
    def watch(c, why_hm):
        p = t.positions.get(c); L = live.setdefault(c, {"ex": [], "st": None})
        st = p["state"] if p else "gone"
        if L["st"] != st:
            if st in (T.EXITING,) or (st == "gone" and L["st"] == T.HOLDING):
                why = (p or {}).get("exit_why") or (p or {}).get("why_exit") or ""
                if not why:
                    lg = [l for l in LOG[-40:] if c in l and ("出場" in l or "平倉" in l)]
                    why = lg[-1][-60:] if lg else ""
                L["ex"].append((why_hm, t.last_px.get(c), str(why)))
            L["st"] = st
    for m in range(mi("09:00"), mi("13:27")):
        cur = hm(m)
        # 分鐘開始:上一根已收完 → 進場 / 中繼的分鐘判斷
        setnow(day, m, 1)
        for o in ent.get(cur, []):
            c = o["code"]; t.on_tick(c, o["e"])
            if o.get("add"):
                ok, msg = t.imp_add(c, o["sd"], o["lots"], nl=1 if (o["sd"] > 0 and o.get("nw") and not o.get("fast")) else None, sig=o["e"], fast=bool(o.get("fast")), sig_t=o["t"], gg=bool(o.get("gg_add")))
            else:
                ok, msg = t.force_enter(c, o["sd"], o["lots"], None, None, None, f"e2e-{c}-{o['t']}", None, None, mode="imp", sig=o["e"], nl=1 if o.get("nw") else None, sig_t=o["t"], fast=True if o.get("fast") else None, ob=1 if (o["sd"] > 0 and o.get("ob")) else None, dly=1 if (o["sd"] < 0 and o.get("dly")) else None)
                p = t.positions.get(c)
                if p is not None and ok: p["imp_auto"] = True; p["imp_fast"] = bool(o.get("fast"))
            o["_live_ok"] = (ok, msg)
            if not ok and o.get("add"):
                p_ = t.positions.get(c) or {}
                o["_live_ok"] = (ok, msg + f"(部位 state={p_.get('state')} dir={p_.get('dir')} qty={p_.get('qty')} imp={p_.get('imp')} imp_fast={p_.get('imp_fast')} impx={p_.get('impx')} impns={p_.get('impns')} impnsdl={p_.get('impnsdl')} add_tag={p_.get('add_tag')})")
            fill_new()
        for nm in ("imp_ns_warn_tick", "imp_nl_zb_tick", "imp_ns_rev_tick", "imp_ns_drs_tick", "imp_ns_fb_tick", "imp_nl_obw_tick"):
            f = getattr(S, nm, None)
            if f:
                try: f(day, t, cur)
                except Exception as e: LOG.append(f"{nm} 出錯 {e!r}")
        try: S.imp_pba_tick(t, day, cur); fill_new()
        except Exception as e: LOG.append(f"pba 出錯 {e!r}")
        try: t.step([])
        except Exception as e: LOG.append(f"step 出錯 {e!r}")
        fill_new()
        for c in codes: watch(c, cur)
        # 這一分鐘的 K:開 → 高 / 低 → 收
        for c in codes:
            row = next((r_ for r_ in TB.get(c) or [] if r_[0] == cur), None)
            if not row: continue
            _, o_, h_, l_, c_, v_ = row
            seq = [o_, l_, h_, c_] if c_ >= o_ else [o_, h_, l_, c_]
            for k, px in enumerate(seq):
                setnow(day, m, 10 + k * 15)
                try: t.on_tick(c, px)
                except Exception as e: LOG.append(f"tick 出錯 {c} {e!r}")
                fill_new(); watch(c, cur)
    # 比對
    rows = []; n_ok = n_bad = 0
    for o in sorted(sel, key=lambda o: o["t"]):
        if o.get("add"): continue
        c = o["code"]; L = live.get(c, {"ex": []}); lx = L["ex"][0] if L["ex"] else (None, None, "沒出場")
        okx = lx[0] is not None and o["xt"] is not None and abs(mi(lx[0]) - mi(o["xt"])) <= 1
        if okx: n_ok += 1
        else: n_bad += 1
        rows.append((okx, f"  {'  ' if okx else '!!'} {o['t']} {c} {'多' if o['sd'] > 0 else '空'}{'速' if o.get('fast') else '新' if o.get('nw') else '原'}{'(加碼過)' if o.get('added') else ''} 進 {o['e']} {o['lots']}張 | 回測 出 {o['xt']} {o['xp']} {o['why']} | trader 出 {lx[0]} {lx[1]} {lx[2][:50]}" + ("" if o.get('_live_ok', (True,))[0] else f" | 進場失敗 {o['_live_ok'][1]}")))
    print(f"\n==== {day} 回測 {len([o for o in sel if not o.get('add')])} 筆(加碼 {len([o for o in sel if o.get('add')])})· 出場一致(±1 分){n_ok} · 不一致 {n_bad}")
    for okx, s_ in rows:
        if not okx:
            print(s_)
            c_ = s_.split()[2] if s_.split()[1] != "!!" else s_.split()[3]
            for l in [l for l in LOG if c_ in l and ("交易" in l or "改進版" in l)][:12]: print("       ·", l[:200])
    adds_bt = sorted((o["t"], o["code"], "回本" if o.get("pb_add") else "速單") for o in sel if o.get("add"))
    adds_lv = [l for l in LOG if "加碼" in l and "成交" in l and "張 @" in l]
    print(f"  加碼:回測 {adds_bt}")
    for o in sel:
        if o.get("add") and not o.get("pb_add") and not o.get("_live_ok", (True,))[0]: print(f"   !! 加碼沒做 {o['t']} {o['code']}:{o['_live_ok'][1]}")
    print("  額度:", [l[:120] for l in LOG if "額度" in l][:3])
    print(f"  加碼:trader {[re.sub(r'^.*?\\] ', '', l)[:70] for l in adds_lv]}")
    for o in sel:   # 回測有、trader 進場被擋的單 → 回測損益(依擋的原因分)
        ok_ = o.get("_live_ok", (True,))
        if not ok_[0] and o.get("xt") and not o.get("pb_add"):
            k_ = "鐵律⑤500萬" if "500 萬" in str(ok_[1]) else "指定價範圍" if "指定價" in str(ok_[1]) else str(ok_[1])[:20]
            v_ = Z.vnet(o["sd"], o["e"], o["xp"], o["lots"]); BLK.setdefault(k_, [0, 0]); BLK[k_][0] += 1; BLK[k_][1] += v_
            print(f"  擋掉 {k_} {o['t']} {o['code']} {'加碼' if o.get('add') else '進場'} 回測 {v_:+,}")
    errs = [l for l in LOG if "出錯" in l or "Traceback" in l]
    if errs: print("  出錯:", errs[:5])
    LOG.clear()

for day in sys.argv[2:]: run_day(day)
print("\n合計 擋掉:", {k: f"{v[0]} 筆 回測 {v[1]:+,}" for k, v in BLK.items()})
shutil.rmtree(W, ignore_errors=True)
