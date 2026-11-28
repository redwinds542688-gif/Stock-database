"""2026-11-28 每月封存的還原:把 GitHub Release「archive-<年>-<月>」的附件下載、解壓回原位置(需要 gh CLI 已登入,例如使用者電腦 WSL / GitHub Actions)。
用法:python tools/archive_restore.py 2026-10 [2026-11 ...] [--to 目的資料夾(預設 = 這個儲存庫)]
電腦資料主庫 ~/data/github 本來就有全部舊資料,一般不用還原;雲端要回測很舊的日子時才用。"""
import glob, os, subprocess, sys, tarfile, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
a = sys.argv[1:]; to = ROOT
if "--to" in a: i = a.index("--to"); to = a[i + 1]; a = a[:i] + a[i + 2:]
repo = os.environ.get("GITHUB_REPOSITORY", "redwinds542688-gif/Stock-database")
for mon in a:
    tmp = tempfile.mkdtemp()
    r = subprocess.run(["gh", "release", "download", f"archive-{mon}", "-R", repo, "-p", "*.tar.gz", "-D", tmp], capture_output=True, text=True)
    if r.returncode: print(mon, "下載失敗", r.stderr.strip()[:200]); continue
    n = 0
    for f in sorted(glob.glob(os.path.join(tmp, "*.tar.gz"))):
        with tarfile.open(f) as t:
            ms = [m for m in t.getmembers() if m.isfile() and not m.name.startswith(("/", "..")) and ".." not in m.name.split("/")]
            t.extractall(to, members=ms); n += len(ms)
    print(mon, "還原", n, "個檔 →", to)
