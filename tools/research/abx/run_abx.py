"""用法(lastfight/abx 裡):ZK_HERE=... ZAB=bexit|'' python3.12 run_abx.py <日> <標籤>  → abx_<標籤>_<日>.json"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(1, os.environ["ZK_HERE"])
import v1zk_abx as Z; sys.modules["v1zk_live"] = Z
d, tag = sys.argv[1], sys.argv[2]
r = Z.imp_bt_day(d, {})
json.dump(r, open(f"abx_{tag}_{d}.json", "w", encoding="utf-8"), ensure_ascii=False); print(d, tag, r and r["total"])
