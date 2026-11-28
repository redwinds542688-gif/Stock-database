"""2026-11-28 使用者「把舊資料移到 GitHub 的 Release 附件 … 這個也做」:每月封存。
儲存庫只留最近 KEEP 個月(預設 3)的大量 1 分 K;更舊的「整月」打包 → GitHub Release「archive-<年>-<月>」附件,
確認上傳成功(下載回來 sha256 一樣)才從儲存庫刪掉。電腦資料主庫 ~/data/github 永遠留著全部(tools/wsl/data_archive.py,只加不刪)。

封存的資料夾:kline/、kline_yuanta/(含 _ref)、kline_cloud/(含 pools)、kline_rev/、kline_inout/、kline_index/MKTVOL/
不封存(小、一直要用):kline_futures/、kline_index/TAIEX、名單 pool*.json、其他
週檔 <年>-W<週>.csv 用那週週日的日期算月份(整週都早於保留起點才封);日期檔 <YYYY-MM-DD>.* 用檔名日期

用法:python tools/archive_monthly.py [--keep 3] [--dry-run] [--repo owner/name]
  在 GitHub Actions(.github/workflows/archive-monthly.yml,每月 2 日台北 03:17)跑,用 gh CLI + GITHUB_TOKEN 上傳 Release
還原:python tools/archive_restore.py <年-月> [...](下載附件解壓回原位置)"""
import argparse, datetime, glob, hashlib, json, os, re, subprocess, sys, tarfile, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIRS = ("kline", "kline_yuanta", "kline_cloud", "kline_rev", "kline_inout", os.path.join("kline_index", "MKTVOL"))
RE_W = re.compile(r"(\d{4})-W(\d{2})"); RE_D = re.compile(r"(\d{4}-\d{2}-\d{2})")


def month_of(path):
    """檔案屬於哪個月(YYYY-MM);週檔用那週週日;認不出來回 None(不封存)"""
    b = os.path.basename(path); m = RE_W.search(b)
    if m:
        sun = datetime.date.fromisocalendar(int(m.group(1)), int(m.group(2)), 7); return sun.strftime("%Y-%m"), sun
    m = RE_D.search(b)
    if m:
        d = datetime.date.fromisoformat(m.group(1)); return d.strftime("%Y-%m"), d
    return None


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""): h.update(blk)
    return h.hexdigest()


def gh(*a, check=True):
    r = subprocess.run(["gh", *a], capture_output=True, text=True)
    if check and r.returncode: raise RuntimeError(f"gh {' '.join(a[:3])}:{(r.stderr or r.stdout).strip()[:300]}")
    return r


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--keep", type=int, default=3); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "redwinds542688-gif/Stock-database")); ap.add_argument("--today")
    a = ap.parse_args()
    today = datetime.date.fromisoformat(a.today) if a.today else datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    y, m = today.year, today.month - a.keep
    while m <= 0: y -= 1; m += 12
    cut = datetime.date(y, m, 1)   # 保留起點:這天以前(整週 / 整天都早於它)的才封存
    by = {}
    for d in DIRS:
        for p in glob.glob(os.path.join(ROOT, d, "**", "*"), recursive=True):
            if not os.path.isfile(p): continue
            mo = month_of(p)
            if mo and mo[1] < cut: by.setdefault(mo[0], []).append(p)
    print(f"今天 {today},保留 {a.keep} 個月(從 {cut} 起);要封存:" + (", ".join(f"{k} {len(v)} 個檔" for k, v in sorted(by.items())) or "沒有"))
    if a.dry_run or not by: return 0
    tmp = tempfile.mkdtemp(); removed = []
    for mon, files in sorted(by.items()):
        tag = f"archive-{mon}"; tgz = os.path.join(tmp, f"{tag}.tar.gz"); man = {}
        if gh("release", "view", tag, "-R", a.repo, check=False).returncode == 0:   # 已經有(上個月跑過一半)→ 把這次的檔合進新的一包,用不同檔名
            tgz = os.path.join(tmp, f"{tag}-{today:%Y%m%d}.tar.gz")
        with tarfile.open(tgz, "w:gz") as t:
            for p in sorted(files):
                rel = os.path.relpath(p, ROOT); t.add(p, arcname=rel); man[rel] = sha(p)
        mf = tgz.replace(".tar.gz", ".manifest.json"); json.dump(man, open(mf, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        mb = os.path.getsize(tgz) / 2**20
        if mb > 1900: print(f"!! {tag} {mb:.0f} MB 超過單檔上限,這個月先不封"); continue
        if gh("release", "view", tag, "-R", a.repo, check=False).returncode:
            gh("release", "create", tag, "-R", a.repo, "-t", f"舊資料封存 {mon}", "-n", f"{mon} 的 1 分 K 等(儲存庫只留最近 {a.keep} 個月)。還原:python tools/archive_restore.py {mon}")
        gh("release", "upload", tag, tgz, mf, "--clobber", "-R", a.repo)
        chk = tempfile.mkdtemp(); gh("release", "download", tag, "-R", a.repo, "-p", os.path.basename(tgz), "-D", chk)   # 下載回來比對,一樣才刪
        if sha(os.path.join(chk, os.path.basename(tgz))) != sha(tgz): raise RuntimeError(f"{tag} 上傳後下載回來不一樣,不刪")
        with tarfile.open(os.path.join(chk, os.path.basename(tgz))) as t: names = set(t.getnames())
        if names != set(man): raise RuntimeError(f"{tag} 附件內容和清單不一樣,不刪")
        for p in files: os.remove(p); removed.append(os.path.relpath(p, ROOT))
        print(f"{tag}:{len(files)} 個檔、{mb:.1f} MB 已上傳並確認 → 從儲存庫移除")
    if removed:
        mk = os.path.join(ROOT, "ARCHIVED_MONTHS.txt")   # 電腦回測看到這個檔 → 改讀電腦資料主庫 ~/data/github(有全部舊資料;tools/wsl/bt_all.sh、bt_jobd.sh)
        old = open(mk, encoding="utf-8").read().split() if os.path.exists(mk) else []
        open(mk, "w", encoding="utf-8").write("\n".join(sorted(set(old) | set(by))) + "\n")
        subprocess.run(["git", "-C", ROOT, "add", "-A", *DIRS, "ARCHIVED_MONTHS.txt"], check=True)
        print("移除", len(removed), "個檔(下一步 commit / push 由 workflow 做)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
