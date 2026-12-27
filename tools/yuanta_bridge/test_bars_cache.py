"""2026-12-27 使用者「進出場的速度有沒有延遲」:中繼 _rbc 讀 1 分 K 快取 —— 檔案沒變回同一份、變了重讀、結果和 read_bars 一樣。python3 test_bars_cache.py"""
import os, sys, tempfile, time
HERE_ = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE_)
os.environ["ZK_HERE"] = tempfile.mkdtemp()
import v1zk_live as Z, yuanta_bridge as YB
d = tempfile.mkdtemp(); Z._bars_dir = lambda cfg: __import__("pathlib").Path(d); day = "2026-12-28"
f = os.path.join(d, f"{day}.csv")
open(f, "w").write("code,date,time,open,high,low,close,volume\n2330,%s,09:01,1,2,1,2,5\n" % day)
a = YB._rbc(Z, day); b = YB._rbc(Z, day)
assert a is b and a == Z.read_bars(day, {}), "沒變要用同一份"
assert YB._rbc(Z, day, "09:01") == {} , "upto 分開快取"
time.sleep(0.02); open(f, "a").write("2330,%s,09:02,2,3,2,3,6\n" % day)
c = YB._rbc(Z, day)
assert c is not a and len(c["2330"]) == 2 and c == Z.read_bars(day, {}), "檔案變了要重讀"
t = time.time(); [YB._rbc(Z, day) for _ in range(1000)]; assert time.time() - t < 0.5
print("1 分 K 快取 OK")
