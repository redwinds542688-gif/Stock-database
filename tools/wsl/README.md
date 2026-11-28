# 電腦(WSL)跑回測 —— 一行指令

**開盤中(交易日 08:45~13:45)不要跑**,程式也會自己擋。

1. 開 PowerShell(或 Windows Terminal)→ 打 `wsl` 進 Ubuntu
2. 貼下面其中一行:

| 要做什麼 | 指令 |
|---|---|
| 平常(規則沒變,只補新的日子,幾分鐘) | `bash ~/bt/Stock-database/tools/wsl/bt_all.sh` |
| 判別式聊天說「電腦跑全表」(全部重跑,約 20 分) | `bash ~/bt/Stock-database/tools/wsl/bt_all.sh --full` |
| 只跑某幾個判別式 | `bash ~/bt/Stock-database/tools/wsl/bt_all.sh 十 九` |
| 跑完順便推回 Stock-logic(收盤後) | 後面加 `--push`,例如 `bash ~/bt/Stock-database/tools/wsl/bt_all.sh --full --push` |

跑完結果會自動複製到桌面 **bt_out** 資料夾(判別式聊天直接讀):`table/`(總表)、`bt_last.log`(這次的紀錄)、`LAST.txt`(時間、版本、耗時、結果指紋)。

第一次安裝(已經裝好的不用再做):見 `setup_backtest.sh` 開頭說明。

## 自動接回測工作(判別式任務 #34)

裝一次就好(Ubuntu 裡):`bash ~/bt/Stock-database/tools/wsl/setup_jobs.sh`
之後電腦開著、登入中,每 5 分鐘自己去 Stock-database `bt_jobs/` 拿工作來跑(開盤中 08:45~13:45 不接、一次一個、低優先權),
結果在桌面 `bt_out/jobs/<名稱>/`,摘要推到 `bt_jobs/done/`。要停:PowerShell 打 `schtasks /Delete /TN bt_jobs /F`。
工作檔格式見 `bt_jobd.py` 開頭。手動跑一次:`bash ~/bt/Stock-database/tools/wsl/bt_jobd.sh`。紀錄:`~/bt/logs/jobd.log`。

## 電腦上的股票資料(使用者 11/28「所有股票資料都要存在電腦 資料是回測的重要依據」)

| 在哪 | 內容 | 怎麼更新 |
|---|---|---|
| `~/bt/Stock-database/`(WSL) | GitHub 上全部資料:個股 1 分 K(kline_yuanta / kline_cloud / kline)、台指期(kline_futures/TXF)、加權(kline_index/TAIEX)、大盤每分鐘量(kline_index/MKTVOL)、內外盤量(kline_inout)、名單 | 自動接單每 5 分鐘 git pull(開盤中不動) |
| `~/bt/stock-logic/backtest/data_frozen/` | 凍結的回測資料(d25) | 隨 stock-logic |
| `~/data/`(WSL 資料主庫,永久不刪;見 交接說明「電腦資料主庫」) | 中繼資料夾存的全部行情:個股 1 分 K(kline_yuanta、盤中 bars_yuanta、擴大範圍 kline_yuanta_wide)、個股逐筆(ticks_yuanta)、日 K 2024 起(kline_daily_yuanta)、台指期 1 分 K(kline_futures/TXF、TXF_src)、加權(engine_data/ix、ix_live)、大盤量備份(kline_mktvol) | 自動接單每 5 分鐘(data_archive.py)從 GitHub 那份 + `C:\Yuanta\bridge\` 複製新的(不刪) |
| `C:\Yuanta\bridge\` | 中繼每天收工 17:05 預存(prefetch.py) | 中繼自動 |
