# 2027-01-02 13:49 使用者「好 改」:虛擬F = 原本進場 + 保利 + 停損一檔後不追同方向(只虛擬,不下單、不發通知)。
#   原本進場 = 關掉 2026-12-18 以後加的進場過濾和提早出場,只留基本進場、停損、停利、13:24、500 萬額度,再加上 2027-01-02 當時的全部保利。
#   停損一檔後不追同方向 = 當天某方向已有一檔停損,同方向不再開新單 / 加碼(mix_live.MIX_STOP_DIR)。
#   ★ 一定要獨立行程跑:這裡會改 v1zk_live / ssm_live / mix_live 的設定,和實盤引擎同一行程會動到真單 → 被 import 時不做任何事,只有當主程式才改設定。
#   設定值寫死在這裡(凍結):之後改進版 / 時時監控版再加規則或改門檻,虛擬F 不跟著變,才比得出來。
#   用法:python virt_f.py 2027-01-04 13:31 → 寫 engine_data/mix_log/<日>_virt_f.json;引擎(v1zk_live.vf_tick)每 5 分鐘用最低優先權開一次,有變再推雲端(?vmxf=push)
import builtins, json, os, pathlib, re, sys

A_KEEP = {'IMP_AMT5': 10000000,
 'IMP_BAO_A10': (2, 0.7, 8, 2.5, 1.0),
 'IMP_BAO_A11': (0.5, 15, 1.5, 1.0, 3),
 'IMP_BAO_A12': (15, 3, 1.5, 0.5),
 'IMP_BAO_A13': (1.0, 30, 5, 0.5, 20),
 'IMP_BAO_A14': (0.3, 2.2, -0.07, 1.5, 1.0),
 'IMP_BAO_A15': (0.3, 45, 2.5, 0.5),
 'IMP_BAO_A16': (1.5, 2.8, 1.5, 1.0),
 'IMP_BAO_A17': (3.5, 1.5, 1.0),
 'IMP_BAO_A19': (0.125, -0.87, 1.5, 1.0),
 'IMP_BAO_A20': None,
 'IMP_BAO_A3': None,
 'IMP_BAO_A4': (2.0, 2.0, 0.0, 0.3),
 'IMP_BAO_A6': (0.8, 0.6, 1.0, 60),
 'IMP_BAO_A6N': 30,
 'IMP_BAO_A7': (2, 0.3, 0.3, 3, 1.5, 0.5),
 'IMP_BAO_A8': (4, 0.7, 8, 1.5, 1.0, 13, -0.45),
 'IMP_BAO_A9': None,
 'IMP_BAO_LIVE': True,
 'IMP_BAO_NOREV': True,
 'IMP_BRHI': 0.93,
 'IMP_BRL': 0.85,
 'IMP_BRP': 4.0,
 'IMP_BRS': 0.9,
 'IMP_BT_AMT': 5000000,
 'IMP_BT_PX': True,
 'IMP_BT_SLOTS': 12,
 'IMP_DN': -2.0,
 'IMP_END': '11:30',
 'IMP_END_NS': '12:00',
 'IMP_EQTH': 0.6,
 'IMP_EXIT_HM': '13:24',
 'IMP_FAST_ADD': True,
 'IMP_FAST_BR': 0.2,
 'IMP_FAST_CAP': 5,
 'IMP_FAST_LBR': 0.85,
 'IMP_FAST_LHI': 6.0,
 'IMP_FAST_SW': 30,
 'IMP_FAST_TX': 0.1,
 'IMP_FINAL_SL': 8.5,
 'IMP_IXB': 60,
 'IMP_IXSTALE': 3,
 'IMP_IXT': 0.2,
 'IMP_LFL': 4.0,
 'IMP_LGAP': 3,
 'IMP_LHI': 5.0,
 'IMP_LKA': 0.04,
 'IMP_LLOW': -7.5,
 'IMP_LOCK': 5,
 'IMP_LONG_END': '11:17',
 'IMP_LPOP': 0.5,
 'IMP_LRS60': 0.5,
 'IMP_LTP': 4.5,
 'IMP_LVOLN': 5.0,
 'IMP_OPN_DIP': 0.3,
 'IMP_OPN_TOL': 0.05,
 'IMP_RS': 1.0,
 'IMP_RS30': 0.8,
 'IMP_RSD': 2.5,
 'IMP_RSO': 1.0,
 'IMP_S30': 2.1,
 'IMP_SACC': 1.3,
 'IMP_SHI': 5.0,
 'IMP_SHORT_KB': 2.0,
 'IMP_SHORT_MAX': 6.5,
 'IMP_SI60': 0.55,
 'IMP_SKA': 1.7,
 'IMP_SKW': 0.2,
 'IMP_SMUL': 2,
 'IMP_SNOV': (1.0, 15, 4.0),
 'IMP_SOBV': 1.0,
 'IMP_SSL': 3.0,
 'IMP_STP': 4.0,
 'IMP_STP_S': 6.0,
 'IMP_TIGHT': 1.5,
 'IMP_TXBNL': 0.03,
 'IMP_TXD': 0.3,
 'IMP_UPLO': 0.3,
 'IMP_VIRT_ALL': 40000,
 'IMP_VIRT_STOP': 28000,
 'IMP_VOLN': 5.0,
 'IMP_VUP': 2.5,
 'IMP_ZP_NOZP': True}

B_KEEP = {'SSM_BAO_LIVE': True,
 'SSM_CACHE': True,
 'SSM_NL_CRASH': (-3.0, 0.0),
 'SSM_OL_R6_B15': 3.0,
 'SSM_PATH_CACHE': True,
 'SSM_REV_GAP': 1.5,
 'VIRT_BAO_B1': (1.0, 0.3, 8, 1.2, 0.7, 8, 0.5),
 'VIRT_BAO_B10': (0.5, 15, 1.5, 1.0, 3),
 'VIRT_BAO_B11': (1.0, 50, 1.5, 1.0),
 'VIRT_BAO_B12': (0.5, 45, 1.5, 0.5),
 'VIRT_BAO_B2': (0.8, 0.3, 0.5, 0.25, -7, 70),
 'VIRT_BAO_B3': (1.0, 30, 5, 0.12, 1.0, 0.5),
 'VIRT_BAO_B4': (1.0, 30, 5, 0.5, 20),
 'VIRT_BAO_B5': (1.0, 0.0, 1.0, 45),
 'VIRT_BAO_B6': (15, 3, 1.5, 0.5),
 'VIRT_BAO_B7': (2, 0.3, 0.3, 3, 1.5, 0.5),
 'VIRT_BAO_B8': (4, 0.7, 8, 1.5, 1.0, 13, -0.45),
 'VIRT_BAO_B9': None,
 'VIRT_BUD': 5000000,
 'VIRT_FAST': 5,
 'VIRT_MAXPOS': 12}


def setup(Z, S, M):
    """把這個行程裡的設定換成虛擬F 那套(回 關掉幾個)"""
    n = 0
    for mod, pat, keep in ((Z, r"IMP_[A-Z]", A_KEEP), (S, r"(SSM|VIRT)_[A-Z]", B_KEEP)):
        for k in [k for k in dir(mod) if re.match(pat, k)]:
            v = getattr(mod, k)
            if k in keep: setattr(mod, k, keep[k])
            elif callable(v) or v is None or not isinstance(v, (int, float, str, bool, tuple)): continue
            else: setattr(mod, k, False if isinstance(v, bool) else 1 if k == "IMP_SSM_X2" else None); n += 1
    M.MIX_A_LBR = 0.20; M.MIX_OS_LATE = 4.5e6; M.MIX_STOP_DIR = True
    return n


def ro_guard(out, tag="_virt_f"):
    """保險:這個行程只准寫 out 那個資料夾裡的 *_virt_f*,其他檔一律不准寫(避免換過設定的程式動到引擎的紀錄)"""
    real = builtins.open; rio = pathlib.io.open if hasattr(pathlib, "io") else None
    def op(file, mode="r", *a, **k):
        if any(c in str(mode) for c in "wax+") and not isinstance(file, int) and tag not in str(file) and os.devnull not in str(file) and "nul" != str(file).lower():
            raise PermissionError(f"虛擬F 不准寫 {file}")
        return real(file, mode, *a, **k)
    builtins.open = op
    if rio is not None: pathlib.io.open = op


def calc(day, hm, cfg=None):
    import v1zk_live as Z, ssm_live as S, mix_live as M
    cfg = cfg or {}; setup(Z, S, M)
    A = Z.imp_bt_day(day, cfg, upto=hm) or {"log": [], "bt": []}
    B = S.ssm_virt(day, hm, cfg, names=Z._names(day))
    try: br = {k: float(v) for k, v in (Z.imp_tri_ctx(day, Z.read_bars(day, {}, upto=hm))[4] or {}).items() if v is not None}
    except Exception: br = {}
    lg, bt = M.mix_day(A, B, br)
    return {"d": day, "hm": hm, "log": lg, "bt": bt, "total": round(sum(r.get("vnet", 0) for r in bt))}


if __name__ == "__main__":
    import v1zk_live as Z
    day, hm = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "13:31")
    d = pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else Z.HERE / "engine_data" / "mix_log"
    d.mkdir(parents=True, exist_ok=True); ro_guard(d)
    v = calc(day, hm); tmp = d / f"{day}_virt_f.tmp"
    with open(tmp, "w", encoding="utf-8") as f: f.write(json.dumps(v, ensure_ascii=False, sort_keys=True))
    os.replace(tmp, d / f"{day}_virt_f.json"); print(day, hm, len(v["bt"]), v["total"])
