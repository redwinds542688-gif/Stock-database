"""2026-12-22 使用者「現在 新規 自動交易 叫做 時時監控版 你模擬開盤 測試看看」(只讀):
模擬開盤 —— 一分鐘一分鐘:引擎 ssm_live.ssm_round(hm)(寫 ssm_log 指令)→ 中繼 Bridge.ssm_auto_tick(讀指令、主導$ 選單、force_enter / 標條件出場 / 加碼)
→ 假通道照現價成交 → 餵這分鐘 1 分 K(開 → 高/低 → 收)給 trader(停損 3% / 最終 ±8.5% / 13:24 / 條件出場)。
程式 = 本 repo 最新版(暫存資料夾),資料 = 電腦中繼資料夾(唯讀連結);ssm_log / 交易狀態都寫暫存。
比對:① 訊號同步:盤中寫出的進場 vs 收盤後整天 compute,分鐘 / 價 / 類型一樣、在下一分鐘寫出 ② 速度:每輪 ssm_round 秒數
③ 進出場:trader 實際進 / 出 vs compute 的出場(條件出場、停損)時間 ±1 分 ④ 推卡:成交才推。用法:python3 ssm_e2e.py <中繼資料夾> <日期...>"""
import sys, os, json, shutil, tempfile, types, datetime as dt, glob, time
B = os.path.abspath(sys.argv[1]); SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "yuanta_bridge")
W = tempfile.mkdtemp(prefix="ssme2e_")
for f in glob.glob(os.path.join(SRC, "*.py")) + [os.path.join(SRC, "VERSION")]:
    if os.path.exists(f): shutil.copy(f, W)
os.makedirs(os.path.join(W, "engine_data", "imp_log")); os.makedirs(os.path.join(W, "engine_data", "ssm_log"))
for d in ("bars_yuanta", "kline_futures"): os.symlink(os.path.join(B, d), os.path.join(W, d))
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

def run_day(day):
    LOG.clear(); TB = Z.read_bars(day, {}); names = Z._names(day)
    for f in glob.glob(os.path.join(W, "engine_data", "ssm_log", "*")): os.remove(f)
    tmp = tempfile.mkdtemp(dir=W); setnow(day, 8 * 60 + 40)
    cfg = {"TRADE_ENABLE": "1", "TRADE_AUTO": "1", "TRADE_STOP_FILE": os.path.join(tmp, "STOP"), "TRADE_STATE_FILE": os.path.join(tmp, "st.json"),
           "TRADE_REALENT_FILE": os.path.join(tmp, "re.json"), "TRADE_BROKER_STOP": "0", "TRADE_CARRY_FILE": os.path.join(tmp, "carry.json"), "TRADE_MAX_LOSS": "35000", "TRADE_KILL_LOSS": "50000", "TRADE_MAX_POS": "12"}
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
    S = types.SimpleNamespace(trader=t, codes=[], pending_sub=[], quotes=types.SimpleNamespace(meta={}), ex_from_files=lambda c: "tse", Y=types.SimpleNamespace(enumMarketType=types.SimpleNamespace(TWSE=1, TWOTC=2)))
    for nm in ("ssm_auto_tick", "mkt_of_code"): setattr(S, nm, types.MethodType(YB.Bridge.__dict__[nm], S))
    S.imp_auto_lots = YB.Bridge.imp_auto_lots
    fn = os.path.join(W, "engine_data", "ssm_log", f"{day}_notes.jsonl")
    def notes():
        try: return [json.loads(l) for l in open(fn, encoding="utf-8") if l.strip()]
        except Exception: return []
    def fill_new():
        for s_ in list(g.sent):
            if s_.get("filled") or "no" not in s_: continue
            s_["filled"] = True; c = s_["code"]; lp = t.last_px.get(c) or s_["price"]
            px = min(lp, s_["price"]) if (s_["side"] == "B" and s_["price"]) else max(lp, s_["price"]) if s_["price"] else lp
            t.on_report(51, s_["no"], 0, s_["lots"] * 1000, px, basket=s_["tag"], code=c)
    bar = lambda c, tm: next((r for r in TB.get(c) or [] if r[0] == tm), None)
    SEC = []; ent = {}; ex = {}; seen = set()
    for m in range(mi("09:01"), mi(os.environ.get("SSM_E2E_END", "13:31"))):
        cur = hm(m); setnow(day, m, 0)
        if cur <= "13:25":
            t0 = time.time()
            try: SS.ssm_round(day, cur, {}, lambda *a: LOG.append(" ".join(str(x) for x in a)), names=names)
            except Exception as e: LOG.append(f"ssm_round 出錯 {cur} {e!r}")
            SEC.append((time.time() - t0, cur))
        codes = sorted({n["code"] for n in notes()} | set(t.positions))
        for c in codes:   # 上一根收盤 = 現價
            r = bar(c, hm(m - 1))
            if r: t.on_tick(c, r[4])
        setnow(day, m, 2); S._ss_at = 0
        try: S.ssm_auto_tick(day)
        except Exception as e: LOG.append(f"ssm_auto_tick 出錯 {cur} {e!r}")
        fill_new()
        try: t.step([])
        except Exception as e: LOG.append(f"step 出錯 {e!r}")
        fill_new()
        for c in list(t.positions):
            p = t.positions[c]
            if c not in ent and p.get("qty"): ent[c] = (cur, p.get("entry"), p.get("ssm_typ"), p.get("qty"))
        for k, c in enumerate(codes):
            r = bar(c, cur)
            if not r: continue
            _, o_, h_, l_, c_, v_ = r
            for j, px in enumerate([o_, l_, h_, c_] if c_ >= o_ else [o_, h_, l_, c_]):
                setnow(day, m, 10 + j * 12)
                st0 = (t.positions.get(c) or {}).get("state")
                try: t.on_tick(c, px)
                except Exception as e: LOG.append(f"tick 出錯 {c} {e!r}")
                fill_new()
                p = t.positions.get(c)
                if c in ent and c not in ex and (p is None or p.get("state") in (T.EXITING,)):
                    lg = [l for l in LOG[-30:] if c in l and ("出場" in l or "平倉" in l or "停損" in l)]
                    ex[c] = (cur, px, lg[-1][-70:] if lg else "")
    full = SS.compute(day, "13:31"); F = {(c["code"], c["sd"], c["t"], c["typ"]): c for c in full}
    N = notes(); NK = {(n["code"], n["sd"], n["t"], n["typ"]): n for n in N}
    late = [n for n in N if mi(n["sent"]) - mi(n["t"]) != 1]
    extra = [k for k in NK if k not in F or abs(F[k]["e"] - NK[k]["e"]) > 1e-9]
    miss = [k for k in F if k not in NK and k[2] <= "13:24"]
    s_ = sorted(x for x, _ in SEC)
    print(f"\n==== {day} 訊號:盤中寫出 {len(N)} 則 · 收盤後 {len(F)} 則 · 盤中有收盤後不同 {len(extra)} · 收盤後有盤中沒寫 {len(miss)} · 不是下一分鐘 {len(late)}")
    for k in extra[:8]: print("   !! 盤中有、收盤後不同/沒有", k, NK[k].get("e"), (F.get(k) or {}).get("e"))
    for k in miss[:8]: print("   !! 收盤後有、盤中沒寫", k)
    for n in late[:8]: print("   !! 晚寫", n["t"], n["sent"], n["code"], n["typ"])
    print(f"  速度:ssm_round 每輪 平均 {sum(s_) / len(s_):.1f} 秒 · 中位 {s_[len(s_) // 2]:.1f} · 最慢 {max(SEC)[0]:.1f} 秒({max(SEC)[1]})· 超過 30 秒 {sum(1 for x in s_ if x > 30)} 輪 · 超過 50 秒 {sum(1 for x in s_ if x > 50)} 輪")
    au = []
    try: au = [json.loads(l) for l in open(os.path.join(W, "engine_data", "ssm_log", f"{day}_auto.jsonl"), encoding="utf-8") if l.strip()]
    except Exception: pass
    ins = [a for a in au if a["k"].startswith("in|")]
    print(f"  中繼:進場指令 {len(ins)} 則 · 進場 {sum(1 for a in ins if a.get('ok'))} · 不進 {sum(1 for a in ins if not a.get('ok'))};條件出場 {sum(1 for a in au if a.get('kind') == 'exit')} · 加碼 {sum(1 for a in au if a.get('kind') == 'add' and a.get('ok'))}/{sum(1 for a in au if a.get('kind') == 'add')}")
    from collections import Counter
    for w, n in Counter(str(a.get("why"))[:40] for a in ins if not a.get("ok")).most_common(8): print(f"     不進 {n} 則:{w}")
    for a in au:
        if a.get("kind") == "add" and not a.get("ok"): print("     不加碼", a.get("code"), a.get("why"))
    nb = 0
    for c, (et, ep, typ, q) in sorted(ent.items(), key=lambda z: z[1][0]):
        p = t.positions.get(c) or {}; key = str(p.get("ssm") or "")
        cand = next((v for k, v in F.items() if k[0] == c and v["typ"] == typ), None)
        bx = cand["exit"] if cand else None; lx = ex.get(c)
        ok = bool(bx and lx and abs(mi(lx[0]) - mi(bx[0])) <= 1) or (not bx and lx and lx[0] >= "13:24")
        nb += not ok
        print(f"  {'  ' if ok else '!!'} {typ} {c} 進 {et} @{ep} {q}張 | 引擎出場 {bx} 加碼 {cand['add'] if cand else None} | trader 出 {lx}")
    print(f"  進出場:實際進場 {len(ent)} 筆 · 出場對不上 {nb}")
    fills = sum(1 for _, it in CARDS if "時時監控版" in str(it.get("title", "")))
    print(f"  推卡:時時監控版進場卡 {fills} 張(實際進場 {len(ent)})" + ("" if fills == len(ent) else "  !! 張數不同"))
    J = list(getattr(t, "journal", []) or [])
    print(f"  損益:trader 今天淨 {t.pnl:+,.0f} · 平倉 {len(J)} 筆 · 收盤還沒平 {sum(1 for p in t.positions.values() if int(p.get('qty') or 0) > 0)} 檔")
    for j in J: print(f"     {j.get('code')} {'多' if j.get('dir', 1) > 0 else '空'} {j.get('lots')}張 進 {j.get('entry'):.2f} 出 {j.get('exit'):.2f} 淨 {j.get('net'):+,} {str(j.get('why') or '')[:30]}")
    for c, p in t.positions.items():
        if int(p.get("qty") or 0) > 0: print(f"     !! 收盤還有部位 {c} {p.get('state')} {p.get('qty')}張")
    errs = [l for l in LOG if "出錯" in l or "Traceback" in l]
    if errs: print("  出錯:", errs[:6])

for day in sys.argv[2:]: run_day(day)
shutil.rmtree(W, ignore_errors=True)
