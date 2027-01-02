"""2027-01-02 19:53 使用者「要再發送 以30秒為限 再沒有 就不再做」:做空被元大 21352(無券)退 → 每 5 秒再送,30 秒還沒有 → 今天不再做空"""
import io, contextlib, re
from pathlib import Path
src = Path("test_trader.py").read_text(encoding="utf-8"); head = src[:src.index("assert tick_size(86.2)")]
exec(compile(head, "head", "exec"), globals())
import trader as T
CLK = [NOW[0].timestamp()]; T.time = type("t", (), {"time": staticmethod(lambda: CLK[0]), "sleep": staticmethod(lambda s: None)})()
def tick(t, n=1):
    for _ in range(n): CLK[0] += 1; NOW[0] += dt.timedelta(seconds=1); t.step()
def rej(t, g, code="6269", tag=None):   # 中繼的順序:先 ns_reject(不收就 no_short)、再 on_report
    tag = g.tags[-1] if tag is None else tag
    if not t.ns_reject(code, tag): t.no_short(code, "元大 21352(無券可空)")
    t.on_report(50, f"J{g.n}", 1, 1000, 86.0, tag, code, "S", "9")
def start(**kw):
    at(10, 0); CLK[0] = NOW[0].timestamp(); t, g = mk(GWN, **kw); t.on_tick("6269", 86.2); r = t.force_enter("6269", -1, 2, mode="imp", sig=86.2); ok(r[0], r); t.positions["6269"]["imp_auto"] = True; return t, g
S = lambda g: [x for x in g.sent if x[0] == "6269" and x[1] == "S"]

# 1) 一直沒券:每 5 秒送一次、最後一次在第 30 秒、之後放棄 + 今天不再空,只提醒一次
t, g = start(); t0 = CLK[0]; seen = [0]; rej(t, g)
ok("6269" in t.positions and not t.noshort and not t.alerts, t.alerts)
for _ in range(45):
    n = len(S(g)); tick(t); t.on_tick("6269", 86.2)
    if len(S(g)) > n: seen.append(CLK[0] - t0); rej(t, g)
ok(seen == [0, 5, 10, 15, 20, 25, 30], seen); ok("6269" not in t.positions and "6269" in t.noshort and sum("無券" in a for a in t.alerts) == 1 and len(t.alerts) == 1, t.alerts)
# 2) 第 2 次重送有券 → 成交、正常持倉、不記無券
t, g = start(); rej(t, g); tick(t, 5); rej(t, g); tick(t, 5); ok(len(S(g)) == 3)
t.on_report(50, "J9", 0, 2000, 86.0, g.tags[-1], "6269", "S", "9"); t.on_report(51, "J9", 0, 2000, 86.0, g.tags[-1], "6269", "S", "9")
ok(t.positions["6269"]["state"] == HOLDING and t.positions["6269"]["qty"] == 2 and not t.noshort); n = len(S(g)); tick(t, 40); ok(len(S(g)) == n)
# 3) 重送照現價讓 2 檔;跌太多(追價)→ 停
t, g = start(); rej(t, g); t.on_tick("6269", 86.0); tick(t, 5); ok(S(g)[-1][3] == 85.8, S(g)[-1])
t, g = start(); rej(t, g); t.on_tick("6269", 84.0); tick(t, 5); ok(len(S(g)) == 1 and "6269" not in t.positions and "6269" in t.noshort, logs[-3:])
# 4) 等的時候按強平 / 全平 → 不再送
t, g = start(); rej(t, g); t.force_close("6269"); tick(t, 10); ok(len(S(g)) == 1 and "6269" not in t.positions)
# 5) 同一張單重複回報、手動同檔被退 → 不提早放棄,也不多送
t, g = start(); rej(t, g); rej(t, g, tag=g.tags[0]); rej(t, g, tag=""); ok(not t.noshort and "6269" in t.positions); tick(t, 5); ok(len(S(g)) == 2)
# 6) 手動單被退(程式沒在送)→ 照舊直接記今天無券
at(10, 0); t, g = mk(GWN); ok(not t.ns_reject("6269", "")); t.no_short("6269", "元大 21352(無券可空)"); ok("6269" in t.noshort)
# 7) 等券重送中額度先留著
t, g = start(); a = t.pend_reserve(); rej(t, g); ok(a > 0 and t.pend_reserve() == a, a, t.pend_reserve())
# 8) 加碼空單無券:一樣 30 秒內再送;沒有 → 不加碼、原部位留著
def hold():
    t, g = start(); t.on_report(51, "J1", 0, 2000, 86.0, g.tags[-1], "6269", "S", "9"); p = t.positions["6269"]; p["ssm"] = "k"; ok(p["state"] == HOLDING)
    r = t.imp_add("6269", -1, 2, sig=86.2, ssm=True); ok(r[0], r); return t, g, p
t, g, p = hold(); t0 = CLK[0]; n0 = len(S(g)); rej(t, g); seen = [0]
for _ in range(45):
    n = len(S(g)); tick(t); t.on_tick("6269", 86.2)
    if len(S(g)) > n: seen.append(CLK[0] - t0); rej(t, g)
ok(seen == [0, 5, 10, 15, 20, 25, 30], seen); ok(p["qty"] == 2 and p["state"] == HOLDING and p["add_done"] and "6269" in t.noshort)
t, g, p = hold(); rej(t, g); tick(t, 5); t.on_report(51, "J7", 0, 2000, 86.0, g.tags[-1], "6269", "S", "9"); ok(p["qty"] == 4 and not t.noshort, p["qty"])
t, g, p = hold(); rej(t, g); n = len(S(g)); t.exit_pos(p, "停損", 88.0); tick(t, 10); ok(len(S(g)) == n)   # 已在平倉 → 不再加
# 9) 做多不受影響
at(10, 0); CLK[0] = NOW[0].timestamp(); t, g = mk(GWN); t.on_tick("6269", 86.2); t.force_enter("6269", 1, 1, mode="imp", sig=86.2); ok(not t.ns_reject("6269", g.tags[-1]))
# 10) 中繼接線
b = Path("yuanta_bridge.py").read_text(encoding="utf-8")
ok("not self.trader.ns_reject(cn, _bn(r.BasketNo)): self.trader.no_short(" in b)
i = b.index("def imp_auto_tick"); j = b.index('why = "這檔今天無券可空"', i); ok(j < b.index("elif code in t.positions and t.positions[code].get(\"dir\") == sd and hasattr(t, \"imp_add\")", i))
print("test_ns_retry 全過")
