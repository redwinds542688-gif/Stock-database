"""2026-12-29 使用者「照建議第二項 測試」:每日對照「A 進場 + B 出場」—— 把最新 v1zk_live.py 加上「出場改用時時監控版 walk()」開關(環境變數 ZAB=bexit)。
用法:python3 make_abx.py <v1zk_live.py> <輸出.py>   (同資料夾要有 ssm_live_zz.py = 最新 ssm_live.py 的副本)"""
import sys, os
src = open(sys.argv[1], encoding="utf-8").read()
helper = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "helper.txt"), encoding="utf-8").read()
a = "def _imp_pick(day, cand, TB, names):"
assert src.count(a) == 1; src = src.replace(a, helper + a, 1)
b = "            r_ = _imp_exit(day, TB, x)\n"
assert src.count(b) == 1
src = src.replace(b, b + '''            if "bexit" in __import__("os").environ.get("ZAB", ""):
                _typ = ("速" if x.get("fast") else "新" if x.get("nw") else "原") + ("多" if x["sd"] > 0 else "空")
                _rb = _ab_bexit(day, x["code"], x["t"], x["e"], x["sd"], _typ)
                if _rb: r_ = _rb
''', 1)
open(sys.argv[2], "w", encoding="utf-8").write(src); print("ok", sys.argv[2])
