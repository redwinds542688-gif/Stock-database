import sys, os, json, time
sys.path.insert(0, os.path.expanduser('~/mnt/bridge')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
mod = sys.argv[1]; Z = __import__(mod)
out = {}
for d in sys.argv[2:]:
    t0 = time.time()
    try: r = Z.imp_bt_day(d, {}); out[d] = r.get('total')
    except Exception as e: out[d] = repr(e)[:80]
    print(mod, d, out[d], f'{time.time()-t0:.0f}s', flush=True)
fn = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'imp_tx_{mod}_{sys.argv[2]}.json'); json.dump(out, open(fn, 'w'), ensure_ascii=False)
