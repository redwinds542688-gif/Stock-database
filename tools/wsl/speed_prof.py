"""2026-12-27 使用者「繼續 進場速度問題」(只讀):每分鐘引擎在改進版下單前要算的東西,一段一段計時
時時監控版 ssm compute(讀 K / build / gv / imp_sigs / 速單 / 每筆 _one)+ 改進版 imp_day / imp_fast_day,挑幾個時間點;最後 cProfile 前 25 名
用法:python3 speed_prof.py <中繼資料夾> <日期> [時間 ...]"""
import sys, os, time, json, shutil, tempfile, glob, cProfile, pstats, io
B = os.path.abspath(sys.argv[1]); SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "yuanta_bridge")
W = tempfile.mkdtemp(prefix="spd_")
for f in glob.glob(os.path.join(SRC, "*.py")) + [os.path.join(SRC, "VERSION")]:
    if os.path.exists(f): shutil.copy(f, W)
os.makedirs(os.path.join(W, "engine_data"))
for d in ("bars_yuanta", "kline_futures"):
    if os.path.exists(os.path.join(B, d)): os.symlink(os.path.join(B, d), os.path.join(W, d))
for d in os.listdir(os.path.join(B, "engine_data")):
    if os.path.isdir(os.path.join(B, "engine_data", d)) and d not in ("imp_log", "ssm_log"): os.symlink(os.path.join(B, "engine_data", d), os.path.join(W, "engine_data", d))
for f in glob.glob(os.path.join(B, "engine_data", "codes_*.json")) + glob.glob(os.path.join(B, "engine_data", "iron_flags.json")): os.symlink(f, os.path.join(W, "engine_data", os.path.basename(f)))
sys.path.insert(0, W); os.chdir(W)
import v1zk_live as Z, ssm_live as SS
day = sys.argv[2]; HMS = sys.argv[3:] or ["09:20", "10:30", "11:30", "12:40", "13:20"]
def tm(f, *a, **k):
    t0 = time.time(); r = f(*a, **k); return r, time.time() - t0
print("天", day, "版本", open(os.path.join(W, "VERSION")).read().strip())
for hm in HMS:
    R = {}
    inp, R["讀K+昨K+大盤"] = tm(SS._load_inputs, day, hm, {})
    if not inp: print(hm, "讀不到"); continue
    TB, PB, ix, tx, BR, codes = inp
    (S, M), R["build"] = tm(SS.build, TB, PB, ix, tx, BR)
    U, R["Univ"] = tm(SS.Univ, S)
    _, R["gv_prepare"] = tm(SS.gv_prepare, day, TB, M)
    t0 = time.time(); n = 0
    for cd in codes:
        try: n += len(Z.imp_sigs(PB.get(cd) or [], TB.get(cd) or []))
        except Exception: pass
    R["imp_sigs(全部股票)"] = time.time() - t0
    _, R["速單 imp_fast_day"] = tm(Z.imp_fast_day, day, {}, upto=hm, codes=codes)
    sigs, R["raw_sigs 合計"] = tm(SS.raw_sigs, day, hm, {}, TB, PB, codes)
    t0 = time.time(); seen = set(); k = 0
    for s in sorted(sigs, key=lambda s: s["t"]):
        k3 = (s["typ"], s["code"], s["sd"])
        if k3 in seen: continue
        seen.add(k3); k += 1
        try: SS._one(s, S, M, U, TB, PB, day)
        except Exception: pass
    R[f"_one × {k} 筆"] = time.time() - t0
    _, R["== ssm compute 整個"] = tm(SS.compute, day, hm, {})
    _, R["== 改進版 imp_day"] = tm(Z.imp_day, day, {}, upto=hm, codes=codes)
    _, R["== 改進版 imp_fast_day"] = tm(Z.imp_fast_day, day, {}, upto=hm, codes=codes)
    print(f"\n{hm}(股票 {len(codes)} 檔、訊號 {len(sigs)} 則)")
    for kk, v in R.items(): print(f"   {kk:<24} {v:6.2f} 秒")
pr = cProfile.Profile(); pr.enable(); SS.compute(day, HMS[-1], {}); pr.disable()
s = io.StringIO(); pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(25)
print("\n== cProfile ssm compute", HMS[-1]); print("\n".join(l[:150] for l in s.getvalue().splitlines()[4:40]))
pr = cProfile.Profile(); pr.enable(); Z.imp_day(day, {}, upto=HMS[-1]); pr.disable()
s = io.StringIO(); pstats.Stats(pr, stream=s).sort_stats("tottime").print_stats(12)
print("\n== cProfile 改進版 imp_day", HMS[-1]); print("\n".join(l[:150] for l in s.getvalue().splitlines()[4:26]))
shutil.rmtree(W, ignore_errors=True)
