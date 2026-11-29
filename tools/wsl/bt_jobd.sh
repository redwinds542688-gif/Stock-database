#!/usr/bin/env bash
# 2026-11-28 判別式任務 #34:電腦自動接回測工作(Windows 工作排程器每 5 分鐘叫;手動跑也可以)。說明見 bt_jobd.py 開頭
[ -f "$HOME/bt/env.sh" ] && source "$HOME/bt/env.sh" >/dev/null 2>&1
[ -f "$HOME/bt/Stock-database/ARCHIVED_MONTHS.txt" ] && [ -d "$HOME/data/github/kline_yuanta" ] && export STOCKDB="$HOME/data/github"   # 2026-11-28 GitHub 開始每月封存舊資料後,回測改讀電腦資料主庫(有全部)
git -C "$HOME/bt/Stock-database" pull -q --rebase --autostash >/dev/null 2>&1 || true   # 2026-11-29 先拉更新再載入接單程式(原本載入舊版才拉,修正要晚一輪才生效)
exec python3 "$HOME/bt/Stock-database/tools/wsl/bt_jobd.py" "$@"
