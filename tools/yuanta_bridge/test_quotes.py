"""python3 test_quotes.py:QuoteBook 測試"""
from quotes import QuoteBook
q = QuoteBook(); q.set_meta("6269", "台郡", "tse", 88.3)
q.on_tick("6269", "20261022", 9, 0, 0, 90.2, 1123, 90.1, 90.2)
q.on_tick("6269", "20261022", 9, 0, 5, 92.8, 50, 92.7, 92.8)
q.on_tick("6269", "20261022", 9, 1, 3, 91.5, 10, 999999999, -999999999)   # 市價買 / 賣的特殊值不當最佳價
m = q.mis(["6269", "2409"]); r = m["msgArray"][0]
assert r["z"] == "91.50" and r["v"] == "1183" and r["h"] == "92.80" and r["l"] == "90.20" and r["o"] == "90.20" and r["y"] == "88.30", r
assert r["b"] == "92.70_" and r["a"] == "92.80_" and r["t"] == "09:01:03" and r["d"] == "20261022" and m["missing"] == ["2409"]
q.on_ref("2409", 37.25); q.on_tick("2409", "20261022", 9, 0, 0, 37.3, 3000); assert q.mis(["2409"])["msgArray"][0]["y"] == "37.25"
print("quotes.py 測試通過")

# 2026-11-26 臨時訂閱的股票用今天 1 分 K 補累計量 / 開高低
from quotes import QuoteBook as _QB
_q = _QB(); _q.on_tick("2317", "20261126", 11, 4, 30, 214.0, 3)
_q.seed("2317", [("2026-11-26", "09:00", 208.5, 209.0, 208.0, 208.5, 3000000), ("2026-11-26", "11:04", 214.0, 217.5, 213.5, 214.0, 28000000)])
_r = _q.mis(["2317"])["msgArray"][0]
assert _r["v"] == "31000" and _r["o"] == "208.50" and _r["h"] == "217.50" and _r["l"] == "208.00", _r
_q.on_tick("2317", "20261126", 11, 5, 0, 214.5, 2); assert _q.mis(["2317"])["msgArray"][0]["v"] == "31002"
print("臨時訂閱補累計量 OK")
# 2026-12-05 週末 / 收盤後重開:清盤參考價是下一個交易日的(= 名單那天收盤)→ 報價交易日 = 名單那天時,昨收用名單的 prev(漲跌照常);盤外沒有累計量 → 當成缺(Worker 改問證交所)
import quotes as _qm, datetime as _dtm
_qb = _qm.QuoteBook(); _qb.set_meta("2344", "華邦電", "tse", 118.0, "2026-12-04", 120.0); _qb.on_ref("2344", 118.0)
_qb.on_tick("2344", "20261204", 13, 30, 0, 118.0, 5)
_o = _qb.mis(["2344"]); _r = (_o["msgArray"] or [{}])[0]
_n = _dtm.datetime.utcnow() + _dtm.timedelta(hours=8); _off = _n.weekday() >= 5 or not ("08:59" <= _n.strftime("%H:%M") <= "13:31")
assert _r.get("y") == "120.00", _o
_qb.set_meta("3042", "晶技", "tse", None); _qb.on_ref("3042", 134.0); _qb.q["3042"] = {"o": 134.0, "h": 134.0, "l": 134.0, "v": 0.0, "z": 134.0, "t": "13:30:00", "d": "20261204"}
_o2 = _qb.mis(["3042"]); assert (("3042" in _o2["missing"]) if _off else not _o2["missing"]), _o2
print("週末昨收 / 盤外沒量改問證交所 OK")
