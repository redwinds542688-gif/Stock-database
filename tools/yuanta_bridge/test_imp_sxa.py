"""2026-12-27 14:21 使用者「加碼 時 是否確認訊號正確」「檢查看看」:中繼 imp_sxa_tick(時時監控版後到同向 → 加碼一次)各種情況 + trader.imp_add(sxa=True)。python3 test_imp_sxa.py"""
import sys, os, json, tempfile, pathlib, types, threading, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuanta_bridge as YB, trader as TR, v1zk_live as Z
tmp = pathlib.Path(tempfile.mkdtemp()); (tmp / "engine_data" / "ssm_log").mkdir(parents=True); YB.HERE = tmp
NOW = [dt.datetime(2026, 12, 28, 10, 31, 20)]; YB.now_tw = lambda: NOW[0]
logs = []; YB.log = lambda *a: logs.append(" ".join(map(str, a)))
cls = [v for v in vars(YB).values() if isinstance(v, type) and hasattr(v, "imp_sxa_tick")][0]
H = TR.HOLDING
def P(**k):
    p = dict(dir=1, imp=True, imp_auto=True, state=H, qty=2, entry=100.0, imp_t0="10:00", code="X"); p.update(k); return p
class T:
    def __init__(s, pos): s.positions = pos; s.lock = threading.Lock(); s.last_px = {}; s.calls = []; s.logs = []
    def imp_add(s, code, d, lots, **k): s.calls.append((code, d, lots, k)); return True, "ok"
    def imp_log(s, x): s.logs.append(x)
def run(pos, notes, now=None):
    NOW[0] = now or dt.datetime(2026, 12, 28, 10, 31, 20)
    (tmp / "engine_data" / "ssm_log" / "2026-12-28_notes.jsonl").write_text("\n".join(json.dumps(n) for n in notes))
    B = types.SimpleNamespace(); t = T(pos); cls.imp_sxa_tick(B, t, "2026-12-28", "10:31"); return t, B
N = lambda code="A", sd=1, t="10:30", e=100.5, sent="10:31": dict(t=t, sent=sent, code=code, sd=sd, e=e, typ="新多")
# ① 正常:進場後才出、同向、離進場 +0.5% → 加碼原張數,帶 sxa / 訊號價 / 訊號時間
t, _ = run({"A": P()}, [N()])
assert len(t.calls) == 1 and t.calls[0][:3] == ("A", 1, 2) and t.calls[0][3]["sxa"] and t.calls[0][3]["sig"] == 100.5 and t.calls[0][3]["sig_t"] == "10:30", t.calls
# ② 擋下的各種情況
cases = {
    "同一分(歸 ×2)": ({"A": P(imp_t0="10:30")}, [N()]),
    "進場前": ({"A": P(imp_t0="10:31")}, [N()]),
    "反方向": ({"A": P()}, [N(sd=-1, e=99.5)]),
    "追太遠 >1%": ({"A": P()}, [N(e=101.2)]),
    "做空追太遠": ({"A": P(dir=-1)}, [N(sd=-1, e=98.8)]),
    "已 ×2": ({"A": P(imp_sx2=True)}, [N()]),
    "超額單": ({"A": P(imp_ov=True)}, [N()]),
    "已加碼過": ({"A": P(add_tag="F1")}, [N()]),
    "接管 / 手動": ({"A": P(imp_auto=False)}, [N()]),
    "改進版接管 impx": ({"A": P(impx=True)}, [N()]),
    "不是改進版": ({"A": P(imp=False)}, [N()]),
    "平倉中": ({"A": P(state="EXITING")}, [N()]),
    "沒部位": ({}, [N()]),
    "內容不完整": ({"A": P()}, [N(e=0)]),
    "太晚讀到": ({"A": P()}, [N(sent="10:27")]),
    "超過 500 萬": ({"A": P(qty=30, entry=160.0), "B": P(qty=10, entry=100.0, code="B")}, [N(e=160.5)]),
}
for k, (pos, notes) in cases.items():
    t, _ = run(pos, notes); assert not t.calls, (k, t.calls, logs[-1:])
# ③ 反方向價差(做多時時監控版價格比進場低)照加;做空有利 0.8% 照加
t, _ = run({"A": P()}, [N(e=99.0)]); assert len(t.calls) == 1
t, _ = run({"A": P(dir=-1)}, [N(sd=-1, e=99.2)]); assert len(t.calls) == 1
# ④ 同一則只看一次(同一個 B 再叫;檔案變大才重讀)
NOW[0] = dt.datetime(2026, 12, 28, 10, 31, 20)
(tmp / "engine_data" / "ssm_log" / "2026-12-28_notes.jsonl").write_text(json.dumps(N()))
B = types.SimpleNamespace(); t = T({"A": P()}); cls.imp_sxa_tick(B, t, "2026-12-28", "10:31"); cls.imp_sxa_tick(B, t, "2026-12-28", "10:31")
with open(tmp / "engine_data" / "ssm_log" / "2026-12-28_notes.jsonl", "a") as fh: fh.write("\n" + json.dumps(N(code="C")))
cls.imp_sxa_tick(B, t, "2026-12-28", "10:31"); assert len(t.calls) == 1, t.calls
# ⑤ 壞行不擋
(tmp / "engine_data" / "ssm_log" / "2026-12-28_notes.jsonl").write_text("{壞\n" + json.dumps(N()))
t = T({"A": P()}); B = types.SimpleNamespace(); cls.imp_sxa_tick(B, t, "2026-12-28", "10:31"); assert len(t.calls) == 1
# ⑥ 關掉(None)不做
Z.IMP_SSM_ADD, _o = None, Z.IMP_SSM_ADD; t, _ = run({"A": P()}, [N()]); assert not t.calls; Z.IMP_SSM_ADD = _o
print("中繼 imp_sxa_tick 各情況 OK")
# ⑦ trader.imp_add(sxa=True):只接改進版自動單;add_sxa / gg_e0;成交後出場照原單、停利停損照原進場價
import inspect
src = inspect.getsource(TR.Trader.imp_add)
assert '(sxa and p.get("imp") and p.get("imp_auto") and not p.get("impx"))' in src and "add_sxa=bool(sxa)" in src and 'gg_e0=p.get("entry") if (gg or sxa)' in src
assert 'if p.get("add_tag"): return False, "這筆已經加碼過"' in src and "self.imp_chase(code, d, sig)" in src and "self.force_block(" in src and "self.force_lots_why(" in src
fs = inspect.getsource(TR.Trader.imp_add_fill)
assert 'p.get("add_ssm") or p.get("add_sxa")' in fs and '(p.get("add_gg") or p.get("add_sxa")) and p.get("gg_e0")' in fs
assert 'not p.get("add_sxa")' in inspect.getsource(cls.imp_add_wk_tick)
tr = TR.Trader.__new__(TR.Trader); tr.lock = threading.Lock(); tr.enabled = True
tr.positions = {"A": P(), "M": P(imp_auto=False, code="M"), "F": P(imp=False, code="F")}
assert tr.imp_add("M", 1, 1, sxa=True) == (False, "沒有可以加碼的部位") and tr.imp_add("F", 1, 1, sxa=True) == (False, "沒有可以加碼的部位")
tr.positions["A"]["add_tag"] = "F1"; assert tr.imp_add("A", 1, 1, sxa=True) == (False, "這筆已經加碼過")
print("trader.imp_add(sxa) OK")
# ⑧ 2026-12-27 14:55 使用者「改」:回本加碼 / 原空加碼新空 / 時時監控版後到加碼成交 → 推監控區卡(標題「改進版加碼」、內文「元大加碼成交」);速單加碼照舊用原卡
for flag, w in (("add_pb", "回本加碼"), ("add_gg", "原空加碼新空"), ("add_sxa", "時時監控版後到加碼")):
    tr = TR.Trader.__new__(TR.Trader); cards = []
    tr.amount_today = 0; tr.state_file = None; tr.post_card = cards.append; tr.log = lambda *a: None; tr.hm = lambda: "10:40"; tr.now = lambda: dt.datetime(2026, 12, 28, 10, 40)
    tr.name_of = lambda c: "合勤控"; tr.prot_save = lambda p: None; tr.set_forced_tpsl = lambda p, e: None; tr.oco_refresh = lambda p, w: None; tr.resize_exit = lambda p, w: None
    p = P(code="3704", entry=44.3, qty=2, state=H, add_want=2000, add_got=0, gg_e0=44.3); p[flag] = True
    tr.imp_add_fill(p, 2, 45.1)
    assert len(cards) == 1 and cards[0]["title"] == "合勤控 3704 改進版加碼 做多 45.10" and cards[0]["body"].startswith("元大加碼成交 2 張 · 共 4 張") and w in cards[0]["body"], cards
    tr.imp_add_fill(p, 1, 45.2); assert len(cards) == 1   # 同一次加碼第二筆成交不再發
print("加碼成交監控區卡 OK")
# ⑨ 2026-12-27 17:12 使用者「修」:中繼重開接回 —— add_sxa / imp_auto / imp_ov / imp_sx2 存檔接回;加碼過(原空加新空 / 後到加碼)停利停損照原進場價
_sv = inspect.getsource(TR.Trader.save_state)
assert all(f'"{k}": p.get("{k}")' in _sv for k in ("add_sxa", "imp_e0", "imp_auto", "imp_ov", "imp_sx2", "add_gg", "gg_e0"))
_rs = open(TR.__file__, encoding="utf-8").read()
assert _rs.count('"add_gg", "gg_e0", "add_sxa", "imp_e0", "imp_auto", "imp_ov", "imp_sx2"') == 2
assert 'self.set_forced_tpsl(p, p["gg_e0"] if ((p.get("add_gg") or p.get("add_sxa")) and p.get("gg_e0")) else avg)' in _rs
print("重開接回 加碼 / ×2 / 超額標記 OK")
# ⑩ 2026-12-27 18:50 使用者「改好」:離進場 1% 用改進版訊號價 imp_e0(和回測一樣),沒有才用成交均價
t, _ = run({"A": P(entry=100.3, imp_e0=100.0)}, [N(e=100.9)]); assert len(t.calls) == 1   # 訊號價算 0.9% → 加(成交均價算 0.6% 也加)
t, _ = run({"A": P(entry=99.8, imp_e0=100.0)}, [N(e=100.9)]); assert len(t.calls) == 1
t, _ = run({"A": P(entry=100.3, imp_e0=99.8)}, [N(e=100.9)]); assert not t.calls   # 訊號價算 1.1% → 不加(成交均價只 0.6%)
assert 'p["imp_e0"] = float(sig) if isinstance(sig, (int, float)) and sig > 0 else None' in open(TR.__file__, encoding="utf-8").read()
print("後到加碼距離用訊號價 OK")
