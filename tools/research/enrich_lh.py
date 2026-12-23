import sys, os, json, glob
sys.path.insert(0, os.path.expanduser('~/mnt/bridge'))
import ssm_live as L
D = os.path.dirname(os.path.abspath(__file__)); out = {}
for f in sorted(glob.glob(os.path.join(D, 'ssm_full2', 'ssm_full_*.json'))):
    day = f[-15:-5]; C = json.load(open(f, encoding='utf-8'))
    TB, PB, ix, tx, BR, codes = L._load_inputs(day, '13:31', {})
    for c in C:
        tb = [b for b in TB.get(c['code']) or [] if b[0] <= c['t']]
        if not tb: continue
        lo = min(b[3] for b in tb); hi = max(b[2] for b in tb)
        out[f"{day}|{c['code']}|{c['t']}|{c['typ']}"] = dict(離今低=round((c['e'] / lo - 1) * 100, 3), 離今高=round((1 - c['e'] / hi) * 100, 3))
    print(day, len(C), flush=True)
json.dump(out, open(os.path.join(D, 'enrich_lh.json'), 'w', encoding='utf-8'), ensure_ascii=False)
