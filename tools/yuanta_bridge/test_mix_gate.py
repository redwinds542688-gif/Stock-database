"""2026-12-30 23:17 使用者「主導$ 改用 虛擬C」:Bridge.mix_gate 單元測試 + 兩條自動下單都有接上"""
import json, sys, tempfile, datetime as dt
from pathlib import Path
H = Path(__file__).resolve().parent; sys.path.insert(0, str(H))
import yuanta_bridge as Y, trader as T
assert T.MIX_LIVE is True and T.SSM_AUTO is True and T.IMP_AUTO is True
tmp = Path(tempfile.mkdtemp()); Y.HERE = tmp
day = "2026-12-31"; (tmp / "engine_data" / "mix_log").mkdir(parents=True)
log = [{"t": "09:48", "kind": "long", "title": "啟碁 6285 做多進場 269.5", "body": "09:48 多 · 1張 · 新多 · 改進版"},
       {"t": "11:34", "kind": "short", "title": "和碩 4938 做空進場 96.2", "body": "11:34 空 · 2張 · 新空 · 時時監控版"},
       {"t": "10:01", "kind": "long", "title": "友達 2409 做多進場 21.05", "body": "10:01 多 · 3張 · 加碼 · 新多 · 時時監控版"}]
(tmp / "engine_data" / "mix_log" / f"{day}_virt.json").write_text(json.dumps({"d": day, "log": log}, ensure_ascii=False), encoding="utf-8")
b = Y.Bridge.__new__(Y.Bridge)
fixed = dt.datetime(2026, 12, 31, 11, 35, 10); Y.now_tw = lambda: fixed
g = lambda *a: Y.Bridge.mix_gate(b, day, *a)
assert g("B", "4938", -1, "11:34", "11:34") == "ok"
assert g("A", "4938", -1, "11:34", "11:34") == "wait"          # 來源不同 → C 沒這筆(還在等的時間內)
assert g("B", "4938", 1, "11:34", "11:34") == "wait"           # 方向不同
assert g("B", "4938", -1, "11:33", "11:33") == "wait"          # 分鐘不同、還在 120 秒內
assert g("A", "6285", 1, "09:48", "09:48") == "ok"             # C 選了的 A 單,讀到晚也照 ok(太晚由原本 IMP_AUTO_LATE 擋)
assert g("B", "2409", 1, "10:01", "10:01") == "no"             # C 只有加碼卡、沒有新進場卡 → 超過等的時間 → 不做
assert g("A", "2330", 1, "11:20", "11:20") == "no"             # C 沒選、超過等的時間
T.MIX_LIVE = False; assert g("A", "2330", 1, "11:20", "11:20") == "ok"; T.MIX_LIVE = True   # 開關關掉 = 照舊
src = (H / "yuanta_bridge.py").read_text(encoding="utf-8")
assert 'Bridge.mix_gate(self, day, "A", _mc, _ms' in src and 'Bridge.mix_gate(self, day, "B", code, sd' in src
assert 'and not getattr(self, "_ia_wait_c", False): return' in src and 'if _g == "wait": self._ia_wait_c = True; continue' in src   # 2026-12-31 改進版等虛擬C 要一直重讀
print("test_mix_gate OK")
