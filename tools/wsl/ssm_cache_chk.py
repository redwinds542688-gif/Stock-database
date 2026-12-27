"""2026-12-27 使用者「進場速度,做 C」驗證(只讀):新程式(時時監控版逐根快取 + 速單排名分組)vs 舊程式(OLD_REF 那版)逐分鐘結果要一字不差
每天 09:01~13:25 每分鐘(照盤中一分鐘一分鐘叫,快取才會真的用到):ssm build 的 S / M、compute 候選、imp_fast_day、imp_day → 指紋比對 + 秒數
用法:python3 ssm_cache_chk.py <中繼資料夾> <OLD_REF> <日期...>(每分鐘 / 每 N 分:環境變數 STEP,預設 1)"""
import sys, os, json, shutil, tempfile, glob, subprocess, hashlib, time
B = os.path.abspath(sys.argv[1]); OLD = sys.argv[2]; DAYS = sys.argv[3:]
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SRC = os.path.join(REPO, "tools", "yuanta_bridge")
def mkdir(tag, old):
    W = tempfile.mkdtemp(prefix=f"scc_{tag}_")
    for f in glob.glob(os.path.join(SRC, "*.py")) + [os.path.join(SRC, "VERSION")]:
        if os.path.exists(f): shutil.copy(f, W)
    if old:
        for fn in ("ssm_live.py", "v1zk_live.py"):
            txt = subprocess.run(["git", "-C", os.environ.get("OLD_GIT", REPO), "show", f"{OLD}:tools/yuanta_bridge/{fn}"], capture_output=True, text=True, check=True).stdout
            open(os.path.join(W, fn), "w", encoding="utf-8").write(txt)
    os.makedirs(os.path.join(W, "engine_data"))
    for d in ("bars_yuanta", "kline_futures"):
        if os.path.exists(os.path.join(B, d)): os.symlink(os.path.join(B, d), os.path.join(W, d))
    for d in os.listdir(os.path.join(B, "engine_data")):
        if os.path.isdir(os.path.join(B, "engine_data", d)) and d not in ("imp_log", "ssm_log"): os.symlink(os.path.join(B, "engine_data", d), os.path.join(W, "engine_data", d))
    for f in glob.glob(os.path.join(B, "engine_data", "codes_*.json")) + glob.glob(os.path.join(B, "engine_data", "iron_flags.json")): os.symlink(f, os.path.join(W, "engine_data", os.path.basename(f)))
    return W
WORKER = r'''
import sys, os, json, hashlib, time
sys.path.insert(0, os.getcwd())
import v1zk_live as Z, ssm_live as SS
day = sys.argv[1]; step = int(sys.argv[2]); out = {}
h = lambda o: hashlib.md5(json.dumps(o, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
mn = lambda x: int(x[:2]) * 60 + int(x[3:5])
for m in range(mn("09:01"), mn("13:26"), step):
    hm = "%02d:%02d" % divmod(m, 60)
    t0 = time.time(); C = SS.compute(day, hm, {}); t1 = time.time()
    inp = SS._load_inputs(day, hm, {})
    if inp:
        TB, PB, ix, tx, BR, codes = inp
        S, M = SS.build(TB, PB, ix, tx, BR, **({"day": day} if "day" in SS.build.__code__.co_varnames else {}))
        hs = h(sorted((k[0], k[1], sorted(v.items())) for k, v in S.items())); hm_ = h(sorted(M.items()))
    else: hs = hm_ = None
    t2 = time.time(); F = Z.imp_fast_day(day, {}, upto=hm); t3 = time.time(); I = Z.imp_day(day, {}, upto=hm); t4 = time.time()
    cc = [{k: v for k, v in c.items()} for c in C]
    out[hm] = dict(c=h(cc), n=len(C), s=hs, mm=hm_, f=h(F), i=h(I), sec=round(t1 - t0, 3), fsec=round(t3 - t2, 3), isec=round(t4 - t3, 3),
                   keys=[(c["code"], c["sd"], c["t"], c["typ"], c.get("exit"), c.get("add")) for c in C])
print(json.dumps(out, ensure_ascii=False, default=str))
'''
WN, WO = mkdir("new", False), mkdir("old", True)
for W in (WN, WO): open(os.path.join(W, "_w.py"), "w", encoding="utf-8").write(WORKER)
step = os.environ.get("STEP", "1"); bad_all = 0
for day in DAYS:
    R = {}
    for tag, W in (("new", WN), ("old", WO)):
        p = subprocess.run([sys.executable, "_w.py", day, step], cwd=W, capture_output=True, text=True)
        if p.returncode: print(day, tag, "出錯", p.stderr[-600:]); R[tag] = {}; continue
        R[tag] = json.loads(p.stdout.strip().splitlines()[-1])
    N, O = R.get("new", {}), R.get("old", {})
    bad = [hm for hm in O if hm not in N or any(N[hm][k] != O[hm][k] for k in ("c", "s", "mm", "f", "i"))]
    bad_all += len(bad)
    sn = [N[k]["sec"] for k in N]; so = [O[k]["sec"] for k in O]
    fn_ = [N[k]["fsec"] for k in N]; fo = [O[k]["fsec"] for k in O]
    print(f"\n== {day} 比 {len(O)} 個時間點 · 不一樣 {len(bad)}")
    if sn and so:
        print(f"  時時監控版 compute:舊 平均 {sum(so)/len(so):.2f} 最慢 {max(so):.2f} 秒 → 新 平均 {sum(sn)/len(sn):.2f} 最慢 {max(sn):.2f} 秒")
        print(f"  速單 imp_fast_day:舊 平均 {sum(fo)/len(fo):.2f} → 新 平均 {sum(fn_)/len(fn_):.2f} 秒;改進版 imp_day 新 平均 {sum(N[k]['isec'] for k in N)/len(N):.2f} 秒")
        print("    新 最慢 5 分:", " ".join(f"{k} {N[k]['sec']:.2f}(舊 {O.get(k, {}).get('sec', 0):.2f})" for k in sorted(N, key=lambda k: -N[k]["sec"])[:5]))
        for hm in ("10:00", "11:30", "13:20"):
            if hm in N and hm in O: print(f"    {hm}:時時監控版 舊 {O[hm]['sec']:.2f} → 新 {N[hm]['sec']:.2f} 秒;速單 舊 {O[hm]['fsec']:.2f} → 新 {N[hm]['fsec']:.2f}")
    for hm in bad[:5]:
        n_, o_ = N.get(hm, {}), O.get(hm, {})
        print(f"   !! {hm} 不同欄:", [k for k in ("c", "s", "mm", "f", "i") if n_.get(k) != o_.get(k)], "新", n_.get("keys", [])[:3], "舊", o_.get("keys", [])[:3])
print(f"\n合計不一樣 {bad_all} 個時間點")
shutil.rmtree(WN, ignore_errors=True); shutil.rmtree(WO, ignore_errors=True)
