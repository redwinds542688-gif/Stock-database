import { DurableObject } from "cloudflare:workers";
/* ══════════════════════════════════════════════════════
   名揚四海 — 盤中即時行情轉接站(Cloudflare Worker)
   ------------------------------------------------------
   手機瀏覽器因 CORS 不能直接呼叫證交所,所以由這個 Worker 代為呼叫
   證交所「個股即時行情」接口(mis.twse.com.tw,每 5 秒更新),
   再加上允許跨站的標頭回傳給手機。

   手機呼叫方式:
     https://twse-proxy.<你的帳號>.workers.dev/?codes=2409,2303,6147&mkt=tse,tse,otc
     codes = 股票代號(逗號分隔,最多 ~100 檔)
     mkt   = 對應市場:tse(上市)或 otc(上櫃),省略則全部當上市

   回傳:證交所原始 JSON(msgArray 內每檔:c 代號、n 名稱、z 最新成交價、
         tv 當盤成交量、v 累積成交量、o 開、h 高、l 低、y 昨收、t 時間、
         a/b 五檔賣/買價、f/g 五檔賣/買量)

   第二條路(2026-10-15 新增):今天的 1 分K(Yahoo)
     https://twse-proxy.<你的帳號>.workers.dev/?yahoo=6770.TW&range=1d
     yahoo = 代號 + .TW(上市)或 .TWO(上櫃);range = 1d(預設)或 5d
     回傳 Yahoo 原始 JSON(chart.result[0].timestamp + indicators.quote[0] 的 open/high/low/close/volume)。
     用途:證交所接口只給最新一筆,程式開啟前的分鐘自己組不出來,開圖時用這條補今天 09:00 起的 K。

   第三條路(2026-10-16 新增):由 Cloudflare 準時叫 GitHub 跑爬蟲
     GitHub 自己的排程常延遲 1~5 小時(10/16 的 14:30 根本沒跑),Cloudflare 的 Cron Trigger 很準,
     所以改成:Cloudflare 到點 → 呼叫 GitHub API 的 workflow_dispatch → GitHub 立刻開始跑。
     需要在 Worker 設定一個 Secret:GH_TOKEN(GitHub fine-grained token,只給 Stock-database 的 Actions:Read and write)。
     Cron Trigger 只要一條(免費方案全帳號上限 5 條,樂透 Worker 已佔用):
       5,20,30,45 0,1,6,8,12 * * MON-FRI → 每天只醒來 20 次,scheduled() 自己判斷台灣時間:
         08:20、08:45、09:05 → 開盤前資格複檢(recheck.yml);14:30、16:30、20:30 → 每日資料(daily.yml)
     檢查:https://twse-proxy.<帳號>.workers.dev/?gh=status   → 顯示 token 有沒有設好、能不能連到 GitHub
     手動觸發(要另設 Secret CRON_KEY):?gh=run&what=daily&key=<CRON_KEY>  或 what=recheck

   第四條路(2026-10-19 新增):通知紀錄存雲端(Cloudflare KV,綁定名 LOGS)
     使用者:「通知欄的訊息需要紀錄在雲端,這樣不管那隻手機都可以看到相同的過往通知」
     POST ?log=add   body = JSON {d:'2026-10-19', key:'…', t:'09:27', title, body, kind, prev[, pos]}  pos = 部位鍵,同一部位只留一則(2026-10-20)
                     → 存 KV 鍵 log:<d>:<t>:<key>(兩支手機發同一則 → 同一個鍵,不會重複);KV 時期保留 90 天,2026-10-25 起存 Durable Object,保留 21 天(2026-10-27 使用者「保存21天 新進一天 最後一天就刪除」)
     GET  ?log=get&d=2026-10-19 → 那天所有通知(JSON 陣列,新的在前)
     GET  ?log=days             → 有紀錄的日期(JSON 陣列,舊到新)
     GET  ?log=del&d=2026-10-19&t=11:18&code=2402 → 刪掉那天那一分鐘那檔的紀錄(誤傳的測試資料用;回刪了幾筆)
     KV 命名空間由 deploy-worker.yml 自動建立並綁定(wrangler kv namespace create LOGS),不用手動設定。

   第五條路(2026-10-19 新增):雲端 1 分K(使用者:「Yahoo 延遲問題有什麼辦法解決嗎」→「做」)
     Yahoo 的今日分K 慢約 20 分鐘,手機自己拼的 K 又只從開程式那一刻開始;改成 Cloudflare 每分鐘自己抓:
     Cron 每分鐘醒來,台灣 09:00~13:35 向證交所抓 pool.json 全部候選股的最新價 + 累計量,存 KV 鍵 bar:<日期>:<HHMM>
     (每分鐘一個鍵,不做讀改寫,保留 14 天;一天約 270 次寫入,免費額度 1000)。
     GET ?bars=2026-10-19[&codes=2409,1802][&since=10:05]
       → {d, last:'13:30', bars:{代號:[[HHMM, 開, 高, 低, 收, 量(股)], …]}}
       每根 = 這一分鐘快照和前一分鐘快照相減:量 = 累計量差 × 1000,收 = 快照時最後成交價,開 = 前一根收,高低 = 開收的大小
       (沒有分鐘內的高低,影線比券商短);這分鐘沒成交就沒有那根(和 Yahoo 一樣)。since = 手機已有的最後一根時間,只回之後的。
       全天的查詢(沒 since)在邊緣快取 50 秒,KV 讀取量才不會爆。
     2026-10-20 09:40 取價改「同時發 4 個請求、每檔取累計量最大(最新)的那筆」(misFresh):證交所接口各伺服器新舊差 25~60 秒,
       單發一次常拿到舊資料,快照那分鐘就少一根 K(使用者:富喬「差了快二分鐘」→「改」)。?codes= 即時價同樣處理。
   ══════════════════════════════════════════════════════ */

const GH_OWNER = "redwinds542688-gif", GH_REPO = "Stock-database", GH_REF = "main";
const WORKFLOWS = { daily: "daily.yml", recheck: "recheck.yml", taiex: "taiex-1m.yml" };   // 2026-11-16 16:00 taiex:台指期 / 加權指數 1 分 K(GitHub 自己的 14:43 排程 11/16 沒跑 → 改由 Cloudflare 叫)

async function dispatch(env, what) {
  const file = WORKFLOWS[what];
  if (!file) return { ok: false, msg: "what 要是 daily、recheck 或 taiex" };
  if (!env || !env.GH_TOKEN) return { ok: false, msg: "Worker 沒有設定 GH_TOKEN" };
  const r = await fetch(`https://api.github.com/repos/${GH_OWNER}/${GH_REPO}/actions/workflows/${file}/dispatches`, {
    method: "POST",
    headers: { "Authorization": `Bearer ${env.GH_TOKEN}`, "Accept": "application/vnd.github+json",
               "User-Agent": "mysh-worker", "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json" },
    body: JSON.stringify({ ref: GH_REF }),
  });
  const txt = await r.text();
  return { ok: r.status === 204, status: r.status, msg: r.status === 204 ? `已叫 GitHub 跑 ${file}` : txt.slice(0, 300) };
}

// ── 第五條路:雲端 1 分K ──
const RAW = `https://raw.githubusercontent.com/${GH_OWNER}/${GH_REPO}/${GH_REF}`;
// ── 2026-10-29 16:16 repo 要改私人(使用者「開始 一步一步來」):Worker 用 GH_TOKEN 代讀 GitHub 的檔案(private 也讀得到),自己快取(有 Authorization 的請求 Cloudflare 不會自動快取)──
//   ?gh=raw&path=<檔案>[&ref=<commit>]:X-Push-Key(中繼)/ owner 鑰匙 → 什麼都能讀;viewer / trial 鑰匙 → 只能讀 app/viewer.html 和 app/apk/viewer/*;沒鑰匙 → 403
const GH_MIME = { html: "text/html; charset=utf-8", json: "application/json; charset=utf-8", csv: "text/plain; charset=utf-8", js: "text/javascript; charset=utf-8", apk: "application/vnd.android.package-archive", md: "text/plain; charset=utf-8", txt: "text/plain; charset=utf-8", py: "text/plain; charset=utf-8", png: "image/png" };
// 2026-11-21 使用者「全改」(檢查 S1):?gh=raw 不用 owner 鑰匙能讀的檔(白名單)/ 誰都不給的檔(黑名單)
//   GH_PUBLIC:pool.json、live_entries.json、app/ 的機率表 / 舊紀錄 / 回測補值 / 檢討重算 / 不監控名單、看盤版網頁和它的 APK 更新、夥伴兩個 App 的版本檔、K 線週檔(kline / kline_yuanta)
const GH_PUBLIC = /^(pool\.json|live_entries\.json|app\/(prob_model|log_backfill|bt_fill|review_rebuilt|ignore_codes)\.json|app\/viewer\.html|app\/apk\/viewer\/[\w.\-]+|partner_app\/(apk|join_apk)\/version\.json|kline(_yuanta)?\/[0-9A-Za-z]{1,8}\/\d{4}-W\d{2}\.csv)$/;
const GH_DENY = /(^|\/)(keystore|keys)(\/|$)|\.(jks|keystore|p12|pfx|pem|key)$|gradle|\.properties$|bridge\.env|github_pat|(^|\/)\.env/i;
const GH_REPO_LOGIC = "Stock-logic";   // 2026-10-29 18:03 判一二三搬到的私人庫(使用者:「只要判別式改成私人」);只有 owner 鑰匙 / 中繼金鑰能讀
async function ghRaw(env, path, ref = GH_REF, ttl = 1800, repo = GH_REPO) {
  path = String(path || "").replace(/^\/+/, "").split("?")[0];
  const u = `https://raw.githubusercontent.com/${GH_OWNER}/${repo}/${ref}/${path}`;
  const cache = caches.default, ck = new Request(`https://twse-proxy.internal/__gh2/${repo}/${ref}/${path}${/\.apk$/.test(path) ? "?a60" : ""}`);   // 2026-12-04 APK 改 60 秒(原 30 分:version.json 已是新版、APK 還是舊的 →「下載失敗 GitHub 傳回的還是舊版」);換鍵丟掉舊的 30 分快取   // 2026-11-01 __gh → __gh2:換掉舊的 30 分鐘快取(中繼抓不到新 VERSION)
  if (ttl > 0) { const hit = await cache.match(ck); if (hit) return hit; }
  const h = { "User-Agent": "twse-proxy" }; if (env && env.GH_TOKEN) h.Authorization = "token " + env.GH_TOKEN;
  const r = await fetch(u, { headers: h });
  if (!r.ok) return new Response(await r.text(), { status: r.status, headers: { "Content-Type": "text/plain; charset=utf-8" } });
  const ext = (path.split(".").pop() || "").toLowerCase();
  const res = new Response(r.body, { status: 200, headers: { "Content-Type": GH_MIME[ext] || "application/octet-stream", "Cache-Control": ttl > 0 ? `public, max-age=${ttl}` : "no-store" } });
  if (ttl > 0) { try { await cache.put(ck, res.clone()); } catch (e) {} }
  return res;
}
const MIS_HDR = { "User-Agent": "Mozilla/5.0", "Accept": "application/json", "Referer": "https://mis.twse.com.tw/stock/fibest.jsp" };
const twNow = () => new Date(Date.now() + 8 * 3600e3);
const ymdOf = t => t.toISOString().slice(0, 10);
const hhmmOf = t => t.toISOString().slice(11, 16);
// 2026-11-06 15:44 使用者「美股只是參考 每天8.20 拿到資料之後 在當沖的通知欄裡 顯示 美股四大指數的結果 當沖按鍵 左上角 閃紅點」:
//   台灣 08:20 / 08:30 / 08:45 cron 抓前一個美股交易日的道瓊、S&P 500、那斯達克、費半收盤(Yahoo 圖表 API,抓不到改 FRED),存 Hub「usmkt」;GET ?usmkt=get 給手機
const US_IDX = [["^TWII", "台股", ""], ["TXF", "台指期", ""], ["^N225", "日經", "NIKKEI225"], ["^SOX", "費半", "NASDAQSOX"], ["^KS11", "韓國", ""], ["^IXIC", "那斯達克", "NASDAQCOM"]];   // 2026-11-22 16:32 使用者「通知欄 拿掉 S&P 換 台指期排在右1」:左欄 台灣加權 / 日經 / 韓國,右欄 台指期 / 費半 / NASDAQ(台指期用中繼推的 1 分 K)   // 2026-11-07 14:29 使用者「資訊 增加 s&p 500 的圖」:第六格加回 S&P 500   // 2026-11-06 23:31 使用者「改」:台灣加權移到右上(跟標題同一排),中間 費半 / 日經,下面 NASDAQ / 韓國綜合   // 2026-11-06 23:02 使用者「把道瓊刪除 那費城半導體移到原道瓊位置 原費半改日經225」   // 2026-11-06 20:03 使用者「這裡的 s&p500 改成台灣股市」:第二格換台灣加權指數(Yahoo ^TWII;FRED 沒有,抓不到就空著)
/* 2026-11-22 台指期那一格:Yahoo 沒有台指期,用中繼每分鐘推到雲端的台指期 1 分 K(Hub fbars:日期)。
   最近一個已收盤(今天要 13:46 以後)的交易日 = 收盤 / 走勢線,再前一個有 K 的交易日最後一根 = 昨收(算漲跌) */
async function txfRow(env, name) {
  if (!env.HUB) return null;
  const t = new Date(Date.now() + 8 * 3600e3), hm = t.toISOString().slice(11, 16), got = [];
  for (let k = 0; k < 15 && got.length < 2; k++) {
    const d = new Date(t.getTime() - k * 864e5).toISOString().slice(0, 10);
    if (k === 0 && hm < "13:46") continue;
    let v = null; try { v = await hubOf(env).kvGet("fbars:" + d); } catch (e) {}
    const bars = (v && Array.isArray(v.bars) ? v.bars : []).filter(b => b && +b[4] > 0);
    if (bars.length) got.push({ d, bars });
  }
  if (got.length < 2) return null;
  const cl = got[0].bars.map(b => +b[4]), c1 = cl[cl.length - 1], c0 = +got[1].bars[got[1].bars.length - 1][4];
  const row = { name, close: +c1.toFixed(2), prev: +c0.toFixed(2), pct: +((c1 / c0 - 1) * 100).toFixed(2), date: got[0].d, src: "中繼" };
  if (cl.length >= 5) row.spark = cl.length > 90 ? cl.filter((x, i) => i % Math.ceil(cl.length / 90) === 0 || i === cl.length - 1) : cl;
  return row;
}
// 2026-11-28 14:06 使用者「為什麼 台灣加權11/26 台指期11/27」:週末重抓時 Yahoo 日 K 少了亞洲股市週五那天(台灣加權、日經、韓國都停在 11/26)
//   → 台灣加權改用自己每分鐘記的加權指數(Hub ixbars / 元大 ixy,跟台指期同一套,最近一個已收盤 13:31 後的交易日);抓不到才用 Yahoo
async function twiiRow(env, name) {
  if (!env.HUB) return null;
  const t = new Date(Date.now() + 8 * 3600e3), hm = t.toISOString().slice(11, 16), got = [];
  for (let k = 0; k < 15 && got.length < 2; k++) {
    const d = new Date(t.getTime() - k * 864e5).toISOString().slice(0, 10);
    if (k === 0 && hm < "13:31") continue;
    let m = {}, y = {}; try { const [a, b] = await hubOf(env).kvGetN(["ixbars:" + d, "ixy:" + d]); m = a || {}; y = b || {}; } catch (e) {}   // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:ixbars: / ixy: 一次讀(原本 2 個 Hub 請求)
    for (const x of Object.keys(y)) if (Array.isArray(y[x]) && +y[x][3] > 0) m[x] = +y[x][3];
    const ks = Object.keys(m).filter(x => +m[x] > 0).sort();
    if (ks.length >= 30) got.push({ d, cl: ks.map(x => +m[x]) });   // 至少 30 分鐘才算一整天(避免只記到幾分鐘的日子)
  }
  if (got.length < 2) return null;
  const cl = got[0].cl, c1 = cl[cl.length - 1], c0 = got[1].cl[got[1].cl.length - 1];
  const row = { name, close: +c1.toFixed(2), prev: +c0.toFixed(2), pct: +((c1 / c0 - 1) * 100).toFixed(2), date: got[0].d, src: "中繼" };
  if (cl.length >= 5) row.spark = cl.length > 90 ? cl.filter((x, i) => i % Math.ceil(cl.length / 90) === 0 || i === cl.length - 1) : cl;
  return row;
}
async function fetchUS(env) {
  const out = [];
  for (const [sym, name, fred] of US_IDX) {
    let row = null;
    if (sym === "TXF") { try { row = await txfRow(env, name); } catch (e) {} if (row) row.chg = +(row.close - row.prev).toFixed(2); out.push(row || { name, close: null, pct: null, date: "", src: "" }); continue; }
    if (sym === "^TWII") { try { row = await twiiRow(env, name); } catch (e) {} if (row) { row.chg = +(row.close - row.prev).toFixed(2); out.push(row); continue; } }   // 2026-11-28 自己的資料優先
    try {
      const r = await fetch(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(sym)}?range=10d&interval=1d`, { headers: { "User-Agent": "Mozilla/5.0" } });
      const j = await r.json(); const res = j && j.chart && j.chart.result && j.chart.result[0];
      const ts = (res && res.timestamp) || [], cl = (res && res.indicators && res.indicators.quote && res.indicators.quote[0] && res.indicators.quote[0].close) || [], off = +((res && res.meta && res.meta.gmtoffset) || -18000);
      const v = ts.map((t, i) => [t, cl[i]]).filter(x => x[1] != null);
      { const rp = res && res.meta && res.meta.currentTradingPeriod && res.meta.currentTradingPeriod.regular, nowS = Date.now() / 1000;   // 2026-11-06 23:03 還在交易中的那一天不算(只拿已收盤的):盤中手動 force 抓到半天的數字
        if (rp && nowS < rp.end && v.length && v[v.length - 1][0] >= rp.start - 3600) v.pop(); }
      if (v.length >= 2) { const [t1, c1] = v[v.length - 1], c0 = v[v.length - 2][1]; row = { name, close: +c1.toFixed(2), prev: +c0.toFixed(2), pct: +((c1 / c0 - 1) * 100).toFixed(2), date: new Date((t1 + off) * 1000).toISOString().slice(0, 10), src: "Yahoo" }; }
    } catch (e) {}
    if (row && row.src === "Yahoo") {   // (2026-11-28 也可能換成 Yahoo5m)2026-11-06 16:06 使用者「顯示要有點質感」(附 Yahoo 四格走勢圖):那一天的 5 分 K 收盤當走勢線
      try {
        const r = await fetch(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(sym)}?range=5d&interval=5m`, { headers: { "User-Agent": "Mozilla/5.0" } });
        const j = await r.json(); const res = j && j.chart && j.chart.result && j.chart.result[0];
        const c0 = (res && res.indicators && res.indicators.quote && res.indicators.quote[0] && res.indicators.quote[0].close) || [], tt = (res && res.timestamp) || [];
        const off = +((res && res.meta && res.meta.gmtoffset) || -18000);
        const all = tt.map((t, i) => [new Date((t + off) * 1000).toISOString().slice(0, 10), c0[i], t]).filter(x => x[1] != null);
        { // 2026-11-28 日 K 少了最近一天(週末重抓時亞洲股市常這樣)→ 5 分 K 有更新、而且已收盤的那天,用它最後一根當收盤、日 K 那天當昨收
          const rp = res && res.meta && res.meta.currentTradingPeriod && res.meta.currentTradingPeriod.regular, nowS = Date.now() / 1000;
          const last = all.length ? all[all.length - 1] : null;
          if (last && last[0] > row.date && !(rp && nowS < rp.end && last[2] >= rp.start - 3600)) {
            const c1 = +(+last[1]).toFixed(2); row = { name, close: c1, prev: row.close, pct: +((c1 / row.close - 1) * 100).toFixed(2), date: last[0], src: "Yahoo5m" };
          } }
        const cl = all.filter(x => x[0] === row.date).map(x => +(+x[1]).toFixed(2));   // 2026-11-06 抓 5 天、只留收盤那一天的 5 分 K(盤中 / 換日也拿得到)
        if (cl.length >= 5) { row.spark = cl.length > 90 ? cl.filter((x, i) => i % Math.ceil(cl.length / 90) === 0 || i === cl.length - 1) : cl; }
      } catch (e) {}
    }
    if (row && row.close != null && row.prev != null) row.chg = +(row.close - row.prev).toFixed(2);
    if (!row && fred) {
      try {
        const t = await (await fetch(`https://fred.stlouisfed.org/graph/fredgraph.csv?id=${fred}`, { headers: { "User-Agent": "Mozilla/5.0" } })).text();
        const v = t.trim().split("\n").slice(1).map(l => l.split(",")).filter(x => x[1] && x[1] !== ".");
        if (v.length >= 2) { const c1 = +v[v.length - 1][1], c0 = +v[v.length - 2][1]; row = { name, close: +c1.toFixed(2), prev: +c0.toFixed(2), pct: +((c1 / c0 - 1) * 100).toFixed(2), date: v[v.length - 1][0], src: "FRED" }; }
      } catch (e) {}
    }
    out.push(row || { name, close: null, pct: null, date: "", src: "" });
  }
  const t = new Date(Date.now() + 8 * 3600e3);
  return { ver: 2, d: t.toISOString().slice(0, 10), at: Date.now(), hm: t.toISOString().slice(11, 16), us: out.map(x => x.date).filter(Boolean).sort().pop() || ""   /* 2026-11-09 14:32 使用者「台股 美股 韓股 日股 都要逐日更新」:標題日期 = 六張裡最新的一天(下午抓到台日韓當天收盤就換成今天) */, idx: out };
}
async function usGet(env, force) {
  let v = null; try { v = env.HUB ? await hubOf(env).kvGet("usmkt") : null; } catch (e) {}
  const t = new Date(Date.now() + 8 * 3600e3), d = t.toISOString().slice(0, 10), hm = t.toISOString().slice(11, 16), wd = t.getUTCDay();
  const ok = v && v.ver === 2 && v.d === d && v.idx && v.idx.length >= US_IDX.length && v.idx.every(x => x.close != null) && US_IDX.every(([, n], i) => v.idx[i] && v.idx[i].name === n);   // 2026-11-22 換格子(S&P → 台指期)後,快取裡的舊格子不算抓齊,馬上重抓
  const stp = wd >= 1 && wd <= 5 ? ["14:40", "13:50", "13:40"].find(x => hm >= x) : null, okPm = !stp || (v && v.hm >= stp);   // 2026-11-09 15:08 使用者「13.40 改」:平日 13:40 再加一次(台股 13:30 收盤);日經 / 韓國還在交易的那天不會拿(只拿已收盤),14:40 那次才換   // 2026-11-09 14:32 使用者「台股 美股 韓股 日股 都要逐日更新」:早上 08:30 抓美股(前一晚收盤);平日 14:40 後再抓一次,換上台股 / 日經 / 韓國當天收盤和走勢線   // 2026-11-07 加 S&P 500 後,舊快取少一張要重抓   // 2026-12-14 14:45 使用者「台指期是上漲的耶」:台指期 13:45 才收(要 13:46 後才算今天),13:40 那次抓到的台指還是前一天 → 加 13:50 再抓一次
  if (force || ((!ok || !okPm) && hm >= "08:30")) {   // 2026-11-07 15:03 使用者「不用隨時抓 每天早上8.30抓一次即可 除非抓不到」:08:30 前不抓;今天抓齊就整天用快取   // 2026-11-06 16:11 週六、週日也抓(手機來問時;星期六 08:20 起顯示到星期一 09:00)
    const c = MC.get("usfetch"); if (!force && c && Date.now() - c < 300e3) return v;   // 手機來問、今天還沒有:最多 5 分鐘抓一次
    MC.set("usfetch", Date.now());
    const n = await fetchUS(env); if (n.idx.some(x => x.close != null)) { v = n; try { if (env.HUB) await hubOf(env).kvPut("usmkt", n); } catch (e) {} }
  }
  return v;
}

async function poolCodes(env) {
  const r = await ghRaw(env, "pool.json");
  if (!r.ok) throw new Error("pool.json " + r.status);
  const j = await r.json(); const pool = Array.isArray(j) ? j : (j.pool || []);
  return pool.map(s => ({ code: String(s.code), mkt: (s.market === "tpex" || s.market === "otc") ? "otc" : "tse" }));
}
/* 2026-10-20 09:40 使用者(富喬 09:21 截圖:「差了快二分鐘」→「改」):證交所接口後面有好幾台伺服器,每台更新時間不同,
   開盤時同一秒發 5 個請求拿到的資料相差 25~60 秒,有時 70 秒後還在回同一筆舊資料(09:26~09:31 實測)。
   每分鐘整點的快照抓到舊資料 → 那分鐘「沒成交」不出 K,下一分鐘兩分鐘併成一根(富喬 09:00~09:23 少了 5 根)。
   改成每次同時發 FRESH_N 個請求,每檔取累計量 v 最大(= 最新)的那筆;sysTime 也取最新。快照與手機即時價都用這條。 */
const FRESH_N = 4;
/* 2026-10-22 使用者(「改 Worker 三項都改」):09:00~10:50 原始快照查出有的快照拖到 30 多秒才拿到資料——原本 Promise.all 要等 4 個請求裡最慢那個。
   改成最多等 MIS_WAIT 毫秒,用已經回來的;那時一個都還沒回來,就等第一個回來的(不會整筆沒資料) */
const MIS_WAIT = 4000;
/* 2026-10-22 11:30 修正後 33 分鐘:每分鐘都只存到 1 筆子快照(第二筆從沒成功)。免費方案一次執行最多同時開 6 條連線,
   沒用到的慢請求一直佔著連線,下一輪的請求要排隊 → 用完就取消(abort)剩下的;同時連線數也壓在 6 條內(見 misFetch) */
const MIS_CONN = 6;
async function misFresh(ex_ch, n = FRESH_N) {
  const url = `https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=${ex_ch}&json=1&delay=0&_=`;
  const rs = [], ac = new AbortController();
  await new Promise(done => {
    let left = n, late = false;
    const timer = setTimeout(() => { if (rs.length) done(); else late = true; }, MIS_WAIT);
    for (let i = 0; i < n; i++)
      fetch(url + (Date.now() + i), { headers: MIS_HDR, cf: { cacheTtl: 0 }, signal: ac.signal }).then(r => r.ok ? r.json() : null).catch(() => null)
        .then(j => { if (j && Array.isArray(j.msgArray)) rs.push(j); left--; if (left === 0 || (late && rs.length)) { clearTimeout(timer); done(); } });
  });
  try { ac.abort(); } catch (e) {}
  let best = null; const by = new Map();
  for (const j of rs) {
    if (!j || !Array.isArray(j.msgArray)) continue;
    const st = (j.queryTime && j.queryTime.sysTime) || "";
    if (!best || st > ((best.queryTime && best.queryTime.sysTime) || "")) best = j;
    for (const m of j.msgArray) {
      if (!m || !m.c) continue;   // 2026-10-20 問錯市場的代號回的是空的一筆
      const o = by.get(m.c);
      const v = parseFloat(m.v) || 0, ov = o ? (parseFloat(o.v) || 0) : -1;
      if (!o || v > ov || (v === ov && (m.tlong || "") > (o.tlong || ""))) by.set(m.c, m);
    }
  }
  if (!best) return null;
  return { ...best, msgArray: [...by.values()] };
}
async function misFetch(list, n) {
  const out = [], parts = [];
  for (let i = 0; i < list.length; i += 50) parts.push(list.slice(i, i + 50).map(s => `${s.mkt}_${s.code}.tw`).join("|"));
  // 2026-10-22 各批(每批 50 檔)同時抓,不再一批等完才抓下一批
  const per = Math.max(1, Math.min(n || FRESH_N, Math.floor(MIS_CONN / Math.max(1, parts.length))));   // 同時連線 ≤ MIS_CONN
  const js = await Promise.all(parts.map(ex_ch => misFresh(ex_ch, per).catch(e => { console.log("mis " + e); return null; })));
  for (const j of js) for (const m of ((j && j.msgArray) || [])) out.push(m);
  return out;
}
/** Cron 每分鐘:盤中把全部候選股的 [最新價, 累計量(張)] 存成一個鍵 */
/* 2026-10-21 23:30 使用者(「改 兩個都改」):雲端 K 和 Yahoo 逐分鐘比,11:55 修正後收盤仍有 8% 的分鐘差 0.3% 以上,和益 09:53 真實高 57.5 雲端只有 57.0。
   (1) 每筆存證交所自己的資料時間 t(HH:MM:SS),拼 K 時照 t 歸到那一分鐘,不再用「快照時間 − 1 分鐘」
   (2) 每分鐘除了開頭那個快照(bar:日:時分),再在 :30、:56 各抓一次存到 bas:日:時分(兩筆一起寫,KV 一分鐘 2 次寫入,一天約 540 次 < 免費 1000);
       :56 那筆最接近這分鐘的收盤,三筆合起來才有這分鐘的高低點。子請求 12 + 6 + 12 + pool 1 ≈ 31 < 免費 50
   快照格式 [z, v, y, t](y = 昨收,子快照 0)。舊格式 [z, v] / [z, v, y] 沒有 t,照舊規則歸到快照前一分鐘 */
function buildSnap(msgs, ymd) {
  const s = {}; let n = 0, dOk = false;
  for (const m of msgs) {
    if (m.d && m.d !== ymd) continue;                       // 證交所回的交易日不是今天 → 休市
    dOk = true;
    let z = parseFloat(m.z); if (!isFinite(z) && m.trade) z = parseFloat(m.trade.z); if (!isFinite(z)) z = parseFloat(m.pz);
    // 2026-10-21 使用者(時碩 11:44「同股票 同時間 價格不同」:元大 87.00、App 86.50):這 5 秒沒成交時 z 是 "-",備用的 trade(最後一筆)
    //   有時好幾分鐘沒更新(時碩停在 11:40:59 86.50,其實已經成交到 87);11:46 抽查 130 檔有 47 檔落後超過 1 分鐘。
    //   z 是 "-" 時把價格夾在目前最佳買價 ~ 最佳賣價之間(舊價已經離開買賣價區間 = 價格早就動了)
    if (!isFinite(parseFloat(m.z)) && isFinite(z)) { const b1 = parseFloat(String(m.b || "").split("_")[0]), a1 = parseFloat(String(m.a || "").split("_")[0]); if (b1 > 0 && a1 > 0 && b1 <= a1) z = Math.min(Math.max(z, b1), a1); }
    const v = parseFloat(m.v);
    if (!isFinite(z) || !isFinite(v)) continue;
    const y = parseFloat(m.y), t = /^\d\d:\d\d:\d\d$/.test(m.t || "") ? m.t : "";
    s[m.c] = [z, v, isFinite(y) && y > 0 ? y : 0, t]; n++;   // 2026-10-21 加昨收 y(?breadth)、資料時間 t(拼 K 用)
  }
  return { s, n, dOk };
}
async function snapshotBars(env, subs, at) {
  if (!env || !env.LOGS) return "no KV";
  // 2026-10-22 使用者(「改 Worker 三項都改」):分鐘以 Cron 排定的時間為準(at = event.scheduledTime);:30、:56 照這一分鐘算,
  //   過了就跳過。原本開頭那筆抓超過整分鐘時會去等「下一分鐘」的 :30、:56(09:00~10:50 友達 78 筆子快照有 27 筆跑到下一分鐘,和下一分鐘的抓取撞在一起)
  const m0 = Math.floor((at || Date.now()) / 60000) * 60000;
  const t = new Date(m0 + 8 * 3600e3); const hm = t.getUTCHours() * 60 + t.getUTCMinutes();
  if (hm < 9 * 60 || hm > 13 * 60 + 35) return "off-hours";
  const list = await poolCodes(env);
  const d = ymdOf(t), ymd = d.replace(/-/g, ""), key = hhmmOf(t);
  const sec = () => Math.round((Date.now() - m0) / 100) / 10;   // 這一分鐘開始後幾秒(查問題用,存在 KV metadata,?barsraw 看得到)
  const tm = { s: sec() }, st = Date.now();
  const r0 = buildSnap(await misFetch(list), ymd);
  if (!r0.dOk) return "holiday";
  tm.e = sec();
  /* 2026-10-23 15:40 手機每分鐘 :01 會先叫 ?bars=snap 存這一分鐘的 bar: 鍵(上一根 K 剛收完就抓,通知快 40 秒)。
     KV 免費方案一天只能寫 1,000 次(Cron 一分鐘 bar + bas 2 次 = 540、狀態 56、通知、元大 ≈ 880),再加 270 次會爆。
     所以 Cron 醒來發現這一分鐘已經有 bar:(手機寫的)就不再寫一次,開頭那筆併進 bas: 和 :07 / :27 的子快照一起寫(還是 1 次)。快照點不少、寫入次數不變。 */
  const had = subs ? await snapHas(env, `bar:${d}:${key}`) : null;
  if (!had) await snapPut(env, `bar:${d}:${key}`, JSON.stringify(r0.s), { expirationTtl: 14 * 86400, metadata: tm });
  if (!subs || hm > 13 * 60 + 30) return `bar ${d} ${key} ${r0.n} 檔`;
  const out = had ? [r0.s] : [];
  const sm = had ? { merged: "bar已有(手機snap),開頭併進bas" } : {};
  /* 2026-10-22 11:40 抓取秒數紀錄:Cron 每分鐘都晚約 47 秒才醒(開頭那筆在 :47~:51 抓),:30 永遠跳過,只剩 :48、:56 兩筆擠在一起、後面空 50 秒。
     K 是照證交所資料時間 t 歸分鐘,快照屬於哪個鍵不影響,所以改成從「這次醒來」起平均間隔:醒來 +20 秒、+40 秒各抓一次
     (下一次 Cron 約 60 秒後才醒,不會撞在一起)。key 仍是排定的那一分鐘,拼 K 時照時分排序,時間順序不變 */
  /* 2026-10-23 15:45 使用者(「這一個要如何改最穩當」→「好」):子快照改成對準「下一分鐘 :02 和 :30」(不再是醒來 +20 / +40 秒):
     上一根 K 在 :00 收完,:02 那筆就是它完整的快照,手機 10 秒內拿到 → 通知比原本快約 40 秒;不用手機叫 Worker(15:15 那版,已關),
     KV 寫入、證交所抓取次數都和以前一樣(一分鐘 bar + bas 2 次寫入、3 次抓取)。醒來太晚(離 :02 不到 1 秒)就照舊跳過。 */
  const nextMin = Math.floor(st / 60000) * 60000 + 60000;
  const plan = [[nextMin + 2000, "02"], [nextMin + 30000, "30"]];
  for (const [tAbs, lab] of plan) {
    const n = FRESH_N, at2 = lab, wait = tAbs - Date.now();
    if (wait < 1000) { sm["s" + at2] = "skip@" + sec(); continue; }
    if (wait > 70000) { sm["s" + at2] = "too-far@" + sec(); continue; }
    await new Promise(r => setTimeout(r, wait));
    const b = sec();
    try { const r = buildSnap(await misFetch(list, n), ymd); if (r.n) out.push(r.s); sm["s" + at2] = b + "-" + sec() + (r.n ? "" : " 0檔"); } catch (e) { sm["s" + at2] = "err " + e; console.log("子快照失敗 " + e); }
  }
  if (out.length) await snapPut(env, `bas:${d}:${key}`, JSON.stringify(out), { expirationTtl: 14 * 86400, metadata: sm });
  return `bar ${d} ${key} ${r0.n} 檔 + 子快照 ${out.length}`;
}
/* 2026-10-22 12:05 error 1101:KV 免費方案一天只能 list 1,000 次,兩支手機每 55 秒問 ?bars(list 2 次)+ ?breadth(list 1 次)中午就用完,
   所有讀 KV 的路線都掛到隔天 08:00。快照鍵名是固定的(每分鐘一個 bar: / bas:),不再 list,直接照時分產生鍵名去 get(get 一天 100,000 次) */
const hm2m = hm => +hm.slice(0, 2) * 60 + +hm.slice(3, 5);
const m2hm = m => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
function minuteKeys(d, pre, from) {
  const now = twNow(), end = d === ymdOf(now) ? Math.min(hm2m(hhmmOf(now)), 13 * 60 + 35) : 13 * 60 + 35;
  const out = [];
  for (let m = Math.max(hm2m(from || "09:00"), 9 * 60); m <= end; m++) out.push(`${pre}:${d}:${m2hm(m)}`);
  return out;
}
// 2026-11-02 快照 SNAP_SINCE 起存 Hub(不吃 KV 額度);之前的日子照舊讀 KV
const SNAP_SINCE = "2026-11-02";
const snapDay = k => k.slice(4, 14);
async function kvGetMany(env, keys) {
  const vals = new Array(keys.length).fill(null), hk = [], hi = [], kk = [], ki = [];
  keys.forEach((k, i) => { if (env.HUB && snapDay(k) >= SNAP_SINCE) { hk.push(k); hi.push(i); } else { kk.push(k); ki.push(i); } });
  if (hk.length) { const v = await hubOf(env).snapGet(hk); v.forEach((x, j) => { vals[hi[j]] = x; }); }
  for (let i = 0; i < kk.length; i += 25) { const v = await Promise.all(kk.slice(i, i + 25).map(k => env.LOGS.get(k).catch(() => null))); v.forEach((x, j) => { vals[ki[i + j]] = x; }); }
  return vals;
}
async function snapPut(env, k, v, opt) { if (env.HUB && snapDay(k) >= SNAP_SINCE) return hubOf(env).snapPut(k, v); return env.LOGS.put(k, v, opt); }
async function snapHas(env, k) { if (env.HUB && snapDay(k) >= SNAP_SINCE) return hubOf(env).snapHas(k); return !!(await env.LOGS.get(k).catch(() => null)); }
/** 把一天的快照拼成每檔的 1 分K
 * 2026-10-22 19:26 使用者「改」(進 K 圖第一次要 8 秒):拼 K 的步驟拆成 feedBars(照順序吃快照、狀態留在 st),
 *   整天的查詢改走 dayBarsFull:已收完的分鐘拼好的狀態存 Cloudflare 邊緣快取(不算 KV 次數),下次只讀新的幾分鐘再接著拼。結果和整天重讀一樣 */
const addM = (hm, k) => m2hm(hm2m(hm) + k);
const sortKeys = keys => keys.sort((a, b) => a.slice(-5) < b.slice(-5) ? -1 : a.slice(-5) > b.slice(-5) ? 1 : (a < b ? -1 : 1));   // 同一分鐘 bar(開頭快照)在 bas(:30、:56 子快照)前面
// 2026-10-19 收盤後對照 Yahoo 整天 K 發現:HH:MM 的快照拿到的是「上一分鐘」的成交(12:01:0x 的快照 = 12:00 那一分鐘),
// 標籤要往前移一分鐘才和 Yahoo / 手機自拼的 K(都以成交那一分鐘的開頭當標籤)一致;09:00 的第一個快照(開盤撮合)仍標 09:00
// 2026-10-21 23:30 有資料時間 t 的快照改照 t 歸分鐘(見 buildSnap);沒有 t 的舊快照照舊
const barLbl = (hm, rec, useT) => { const t = useT && rec && rec[3]; if (t && t.length >= 5) { const m = t.slice(0, 5); return m < "09:00" ? "09:00" : m > "13:30" ? "13:30" : m; } return hm <= "09:00" ? "09:00" : addM(hm, -1); };
const barsState = () => ({ upto: "", kv: "", n: 0, sub: [], prev: {}, bars: {} });
/** 照時分順序吃快照(keys 已排好、vals 對應),st = {n, sub(有子快照的分鐘), prev, bars};want = 只拼哪些檔(null = 全部) */
function feedBars(st, keys, vals, since, want) {
  // 開頭快照只有在前一分鐘有子快照時才照 t 歸分鐘;前一分鐘沒有(舊資料、子快照失敗)= 這筆其實是上一分鐘的收盤,照舊規則標前一分鐘
  // (bas:前一分鐘 排在 bar:這一分鐘 前面,所以邊吃邊記就好)
  const hasSub = new Set(st.sub), bars = st.bars, prev = st.prev;
  keys.forEach((k, j) => {
    if (!vals[j]) return; let v; try { v = JSON.parse(vals[j]); } catch (e) { return; }
    const hm0 = k.slice(-5), obs = [];
    if (k.startsWith("bas:")) { hasSub.add(hm0); for (const sub of (Array.isArray(v) ? v : [])) obs.push([sub, true]); }
    else { st.n++; obs.push([v, hasSub.has(addM(hm0, -1))]); }
    for (const [s, useT] of obs) {
      for (const c in s) {
        if (want && !want.has(c)) continue;
        const rec = s[c], z = rec[0], v = rec[1], p = prev[c], hm = barLbl(hm0, rec, useT);
        // 2026-10-21 使用者(台郡「量不對」):證交所偶爾回舊快照(時間倒退、累計量變少),原本 prev 被拉回舊的量,下一分鐘又把同一段量算一次
        //   (09:54 時 130 檔有 45 檔雲端 K 總量比證交所多 1% 以上,台郡多 1,573 張)。累計量比上一個快照少 → 這個快照整個不算
        if (p && v < p[1]) continue;
        // 2026-10-22 使用者(「改 Worker 三項都改」):累計量一樣、但資料時間比上一筆還舊 = 舊伺服器回的舊快照,也不算(之前會用舊價夾買賣價拼出零量的 K)
        const tt = rec[3] || "";
        if (p && tt && p[2] && tt < p[2]) continue;
        prev[c] = [z, v, tt];
        if (!p) { if (!since) bars[c] = [[hm, z, z, z, z, hm0 <= "09:02" ? Math.round(v * 1000) : 0]]; continue; }   // 當天第一個快照:09:00 開始存的話量 = 開盤撮合的累計;盤中才開始存(例如 2026-10-19 11:57 上線)就給 0,
                                                                                                                         // 不然整個上午的累計量會灌進那一根,OBV 一次跳好幾千張(使用者截圖:燿華 12:05 跳 3,700 張)。那段的量由手機用 Yahoo 補
        const dv = Math.max(0, v - p[1]) * 1000;
        if (dv <= 0 && z === p[0]) continue;                   // 這段沒成交
        const arr = (bars[c] = bars[c] || []), lb = arr[arr.length - 1];
        if (lb && lb[0] >= hm) { lb[2] = Math.max(lb[2], z); lb[3] = Math.min(lb[3], z); lb[4] = z; lb[5] += Math.round(dv); continue; }   // 同一分鐘(或資料時間比上一根還早)併進上一根
        arr.push([hm, p[0], Math.max(p[0], z), Math.min(p[0], z), z, Math.round(dv)]);
      }
    }
  });
  st.sub = [...hasSub].filter(m => m >= "09:00").slice(-3);   // 只會查前一分鐘,留最後幾個就好
}
/** 今天還沒走完的這一分鐘不給(訊號只看收完的 K,和以前一樣);增量查詢只回 since 起的 */
function barsOut(d, bars, n, since, want) {
  const cut = d === ymdOf(twNow()) ? hhmmOf(twNow()) : "99:99", out = {};
  let last = "";
  for (const c in bars) {
    if (want && !want.has(c)) continue;
    const a = bars[c].filter(b => b[0] < cut && (!since || b[0] >= since));
    if (!a.length) continue;
    out[c] = a; const lb = a[a.length - 1][0]; if (lb > last) last = lb;
  }
  return { d, last: last || since || "", n, bars: out };   // last = 最後一根的標籤(手機下次用 since 傳回來)
}
/* 2026-11-28 使用者「全改一致元大 證交所備援」(判別式任務 #28 ②):中繼推的元大加權 1 分 K(Hub ixy:<日期> = {HH:MM: [開,高,低,收]})
   蓋過證交所那份;元大沒有的分鐘才用證交所。?ixbars(收盤 {HH:MM: 值})和 ?twidx(回測 taiex_1m.py 存 kline_index 用)都套 */
async function ixyGet(env, dIso) { try { return env.HUB ? ((await hubOf(env).kvGet("ixy:" + dIso)) || {}) : {}; } catch (e) { return {}; } }
async function ixyTw(env, d8, o) {
  if (!o || !Array.isArray(o.bars)) return o;
  const y = await ixyGet(env, `${d8.slice(0, 4)}-${d8.slice(4, 6)}-${d8.slice(6, 8)}`), ks = Object.keys(y);
  if (!ks.length) return o;
  const m = {}; for (const b of o.bars) m[b[0]] = b; for (const k of ks) m[k] = [k, ...y[k]];
  return { ...o, bars: Object.keys(m).sort().map(k => m[k]), src: "yuanta", yn: ks.length };
}
async function dayBars(env, d, codes, since, getVals) {   // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:getVals = 呼叫端把「快照 + 別的東西」併成一次 Hub 請求時用(結果和 kvGetMany 一樣)
  const from = since ? addM(since, -2) : "09:00";             // 增量:多拿前 2 分鐘當基準(和判斷前一分鐘有沒有子快照)
  const keys = sortKeys([...minuteKeys(d, "bar", from), ...minuteKeys(d, "bas", from)]);
  // 增量:從 since 前 2 分鐘的快照開始(當基準,不出那根),回傳 since 起的 K(since 那根可能還沒拼完,整根重給)
  const vals = getVals ? await getVals(keys) : await kvGetMany(env, keys);
  const want = codes && codes.length ? new Set(codes) : null, st = barsState();
  feedBars(st, keys, vals, since, want);
  return barsOut(d, st.bars, st.n, since, want);
}
/** 2026-10-22 19:45 使用者(「第一次進去還是那麼久」):大盤寬度也是整天一分鐘一分鐘讀,手機要等它才畫 K 圖 → 寬度也一起放進同一份狀態
 *  寬度只看 bar: 鍵;st.bl = 每檔最後一筆 [z, v, y],st.br = 每分鐘上漲比例(和 dayBreadth 同一個算法) */
const brLbl = hm => hm <= "09:00" ? "09:00" : addM(hm, -1);
async function poolPrev(env, d) {   // 2026-11-21 使用者「全改」(檢查 a):原本沒傳 env → ghRaw(env…) 一直丟例外被吃掉,整天的寬度拿不到 pool 的昨收
  const pp = {};
  try {
    const r = await ghRaw(env, "pool.json");
    const j = await r.json(), pool = Array.isArray(j) ? j : (j.pool || []);
    for (const s of pool) { const y = (s.date || j.date) === d ? +s.prev : (s.date || j.date) < d ? +s.close : NaN; if (y > 0) pp[String(s.code)] = y; }
  } catch (e) {}
  return pp;
}
function feedBreadth(st, keys, vals, pp) {
  const last = st.bl, br = st.br, av = st.av || (st.av = {});   // 2026-11-05 判五:av = 名單上每檔對昨收漲跌 % 的平均(同一批股票、同一個標籤)
  keys.forEach((k, j) => {
    if (!k.startsWith("bar:") || !vals[j]) return; let s; try { s = JSON.parse(vals[j]); } catch (e) { return; }
    for (const c in s) {
      const [z, v, y] = s[c], p = last[c];
      if (p && v < p[1]) continue;                          // 舊快照(累計量變少)不算,同 dayBars
      last[c] = [z, v, y > 0 ? y : (p && p[2]) || pp[c]];
    }
    let u = 0, dn = 0;
    for (const c in last) { const [z, , y] = last[c]; if (!(y > 0)) continue; if (z > y) u++; else if (z < y) dn++; }
    if (u + dn) br[brLbl(k.slice(-5))] = Math.round(u / (u + dn) * 1000) / 1000;
    let sp = 0, np = 0; for (const c in last) { const [z, , y] = last[c]; if (y > 0 && z > 0){ sp += (z / y - 1) * 100; np++; } }
    if (np) av[brLbl(k.slice(-5))] = Math.round(sp / np * 1000) / 1000;
  });
}
/** 整天的查詢(雲端 K、大盤寬度共用):收完的分鐘(現在往前 2 分鐘以前,子快照 :56 也寫好了)拼好的狀態存邊緣快取 + 每 5 分鐘一份 KV,下次只讀之後的鍵 */
async function dayStateFull(env, ctx, origin, d) {
  const today = d === ymdOf(twNow());
  const safe = today ? m2hm(Math.min(hm2m(hhmmOf(twNow())) - 2, 13 * 60 + 35)) : "13:35";
  const sk = new Request(`${origin}/__barsst?d=${d}&v=3`), cache = caches.default, kk = `bst3:${d}`;   // 2026-11-05 v=3 / bst3:多存 av
  const ok = x => x && x.prev && x.bl && x.br && x.av;   // 2026-11-05 加 av(判五名單平均),舊版存檔沒有 av 的重算
  let st = null;
  try { const h = await cache.match(sk); if (h) st = await h.json(); } catch (e) { st = null; }
  // 2026-10-22 19:33 使用者「改」(每天第一次進 K 圖還要 6 秒):邊緣快取沒有(每天第一次、換機房)→ 讀 KV 存的那份(每 5 分鐘存一次),只補之後的幾分鐘
  if (!ok(st)) { try { const v = d >= SNAP_SINCE && env.HUB ? await hubOf(env).kvGet("m:" + kk) : await env.LOGS.get(kk); st = v ? JSON.parse(v) : null; } catch (e) { st = null; } }
  if (!ok(st)) st = { ...barsState(), bl: {}, br: {}, av: {} };
  const from = st.upto ? addM(st.upto, 1) : "09:00";
  const all = sortKeys([...minuteKeys(d, "bar", from), ...minuteKeys(d, "bas", from)]);
  if (!all.length) return st;
  const done = all.filter(k => k.slice(-5) <= safe), tail = all.filter(k => k.slice(-5) > safe);
  const [vals, pp] = await Promise.all([kvGetMany(env, all), poolPrev(env, d)]);
  if (done.length) {
    const dv = vals.slice(0, done.length);
    feedBars(st, done, dv, "", null); feedBreadth(st, done, dv, pp);
    st.upto = safe;
    // KV 一份:跨過 5 分鐘整點(或那天收完)才寫,一天約 56 次(KV 免費方案一天寫 1,000 次;19:37 使用者「5分」,原 10 分鐘)
    let toKv = Math.floor(hm2m(safe) / 5) > Math.floor(hm2m(st.kv || "00:00") / 5) || (safe === "13:35" && st.kv !== "13:35");
    // 2026-10-29 安全修補:?bars / ?breadth 不用鑰匙,外人可以亂帶日期(未來 / 很久以前)讓每個日期都寫一次 KV → 只有今天往前 14 天內(分K 保留 14 天)才寫
    if (toKv && (d > ymdOf(twNow()) || d < ymdOf(new Date(twNow().getTime() - 14 * 86400e3)))) toKv = false;
    if (toKv) st.kv = safe;
    const body = JSON.stringify(st);
    const put = cache.put(sk, new Response(body, { headers: { "Content-Type": "application/json", "Cache-Control": `public, max-age=${today ? 86400 : 7 * 86400}` } }));
    const kvp = toKv ? (d >= SNAP_SINCE && env.HUB ? hubOf(env).kvPut("m:" + kk, body) : env.LOGS.put(kk, body, { expirationTtl: 3 * 86400 })) : null;
    if (ctx && ctx.waitUntil) { ctx.waitUntil(put); if (kvp) ctx.waitUntil(kvp); } else { await put; if (kvp) await kvp; }
  }
  if (tail.length) { const tv = vals.slice(done.length); feedBars(st, tail, tv, "", null); feedBreadth(st, tail, tv, pp); }   // 還沒收完的幾分鐘只拿來回這一次,不存
  return st;
}
async function dayBarsFull(env, ctx, origin, d, codes) {
  const st = await dayStateFull(env, ctx, origin, d);
  return barsOut(d, st.bars, st.n, "", codes && codes.length ? new Set(codes) : null);
}
async function dayBreadthFull(env, ctx, origin, d) {
  const st = await dayStateFull(env, ctx, origin, d);
  return { d, n: Object.keys(st.bl).length, br: st.br, av: st.av || {} };
}

/* 2026-10-21 使用者「改 判二 大盤偏多只做黑盤空」:大盤寬度 = 名單上每檔最新價 > 昨收的比例(上漲 /(上漲 + 下跌),平盤不算),每分鐘一個值。
   標籤規則和 dayBars 一樣(快照 HH:MM = 上一分鐘的成交);昨收用快照裡的 y,舊快照沒有 y 的用 pool.json(當天的 prev,收盤後換成明天名單時用 close)。
   模擬器 BREADTH 檔(tools/backtest/results/breadth_*.json)是同一個算法 */
async function dayBreadth(env, d, since, getVals) {   // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:getVals 同 dayBars
  // 2026-10-22 12:05 不再 list(見 minuteKeys);since = 增量,只回 since 起的寬度(多讀前 3 分鐘當基準),手機每 55 秒只讀幾個鍵,不用整天重讀 270 個
  const keys = minuteKeys(d, "bar", since ? m2hm(hm2m(since) - 3) : "09:00");
  let pp = {};
  try {
    const r = await ghRaw(env, "pool.json");
    const j = await r.json(), pool = Array.isArray(j) ? j : (j.pool || []);
    for (const s of pool) { const y = (s.date || j.date) === d ? +s.prev : (s.date || j.date) < d ? +s.close : NaN; if (y > 0) pp[String(s.code)] = y; }
  } catch (e) {}
  const lbl = hm => { if (hm <= "09:00") return "09:00"; const m = +hm.slice(0, 2) * 60 + +hm.slice(3, 5) - 1; return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); };
  const last = {}, br = {}, av = {};
  {
    const part = keys, vals = getVals ? await getVals(keys) : await kvGetMany(env, keys);
    part.forEach((k, j) => {
      if (!vals[j]) return; let s; try { s = JSON.parse(vals[j]); } catch (e) { return; }
      for (const c in s) {
        const [z, v, y] = s[c], p = last[c];
        if (p && v < p[1]) continue;                          // 舊快照(累計量變少)不算,同 dayBars
        last[c] = [z, v, y > 0 ? y : (p && p[2]) || pp[c]];
      }
      let u = 0, dn = 0;
      for (const c in last) { const [z, , y] = last[c]; if (!(y > 0)) continue; if (z > y) u++; else if (z < y) dn++; }
      if (u + dn) br[lbl(k.slice(-5))] = Math.round(u / (u + dn) * 1000) / 1000;
      let sp = 0, np = 0; for (const c in last) { const [z, , y] = last[c]; if (y > 0 && z > 0){ sp += (z / y - 1) * 100; np++; } }
      if (np) av[lbl(k.slice(-5))] = Math.round(sp / np * 1000) / 1000;
    });
  }
  if (since) for (const m of [br, av]) for (const k of Object.keys(m)) if (k < since) delete m[k];
  return { d, n: Object.keys(last).length, br, av };
}

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "*",
  "Access-Control-Expose-Headers": "X-Free-End, X-Free-Stage, X-Free-Day, X-Guard",   // 2026-12-04 X-Guard = Cloudflare 額度守門等級(手機據此放慢)   // 2026-11-01 加 X-Free-Stage(results = 第 8~30 天只看平倉結果)、X-Free-Day(第幾天)   // 2026-10-30 免費 7 天到期的標記,手機(file:// 跨來源)要讀得到
  "Cache-Control": "no-store",
};

/* 2026-10-22 使用者「先把額度問題改好」:KV 免費方案一天只能寫 1,000 次、list 1,000 次(雲端 K 已寫約 880 次)。
   兩件高頻的事搬到 Durable Object「Hub」(SQLite;免費方案一天 10 萬次請求、10 萬列寫入,而且讀到的一定是最新的):
   (1) 今天的通知紀錄 ?log=add / get / del:手機每分鐘、自動交易每 3 秒讀一次,原本每次都 KV list
   (2) 元大 1 分 K ?ybars=push / 讀:一分鐘一筆
   DO_SINCE 起的日子只存 Hub;之前的日子照舊讀 KV(手機看舊紀錄用)。雲端 K 快照、寬度、其他都不變。 */
const DO_SINCE = "2026-10-25";
export class Hub extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS logs (d TEXT, k TEXT, t TEXT, item TEXT, PRIMARY KEY (d, k))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS exited (d TEXT, pos TEXT, PRIMARY KEY (d, pos))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS ybars (d TEXT, m TEXT, bars TEXT, PRIMARY KEY (d, m))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS tflow (d TEXT, m TEXT, data TEXT, PRIMARY KEY (d, m))");   // 2026-12-03 個股看盤:每分鐘全部名單股的逐筆彙總(中繼 ?tflow=push)
    this.sql.exec("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)");   // 2026-10-29 小東西(當沖額度)
    this.sql.exec("CREATE TABLE IF NOT EXISTS snaps (k TEXT PRIMARY KEY, v TEXT)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS rl (k TEXT PRIMARY KEY, n INTEGER, t INTEGER)");   // 2026-11-21 使用者「全改」(檢查 W1/W2):限次數用(固定時間窗,一天後自動清掉)   // 2026-11-02 雲端 K 快照 bar: / bas:(原本 KV,KV 每日讀取額度被它用完)
    // 2026-11-12 21:00 使用者「都改」(Cloudflare 1 通知改推送):通知一有變動(新增 / 刪除)版本號 +1,
    //   推給連著的 WebSocket(手機 / 電腦版 App,只推「有新的」不推內容,內容照舊 ?log=get 讀、照舊分身分過濾),也叫醒中繼的長輪詢 ?log=wait
    this.lv = Math.random().toString(36).slice(2, 8) + ":"; this.ln = 0; this.waiters = [];
    try { ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong")); } catch (e) {}   // 心跳不用叫醒 Hub
  }
  logVer() { return this.lv + this.ln; }
  logBump(d) {
    this.ln++; const v = this.logVer(), w = this.waiters; this.waiters = [];
    for (const f of w) { try { f(v); } catch (e) {} }
    const msg = JSON.stringify({ v, d });
    for (const ws of this.ctx.getWebSockets()) { try { ws.send(msg); } catch (e) {} }
  }
  async logWait(v, ms) {
    const cur = this.logVer(); if (v !== cur) return cur;
    return await new Promise(res => { let tm = null; const f = x => { clearTimeout(tm); res(x); };
      tm = setTimeout(() => { this.waiters = this.waiters.filter(z => z !== f); res(this.logVer()); }, Math.max(1000, Math.min(+ms || 25000, 25000))); this.waiters.push(f); });
  }
  wsCount() { return this.ctx.getWebSockets().length; }
  async fetch(request) {
    if (request.headers.get("Upgrade") !== "websocket") return new Response("要 WebSocket", { status: 426 });
    if (this.ctx.getWebSockets().length >= 400) return new Response("連線太多", { status: 503 });
    const pair = new WebSocketPair(), [c, sv] = Object.values(pair);
    this.ctx.acceptWebSocket(sv);
    try { sv.send(JSON.stringify({ v: this.logVer(), hello: 1 })); } catch (e) {}
    return new Response(null, { status: 101, webSocket: c });
  }
  webSocketMessage(ws, m) { try { if (m === "ping") ws.send("pong"); } catch (e) {} }
  webSocketClose(ws, code) { try { ws.close(code === 1005 ? 1000 : code, "bye"); } catch (e) {} }
  webSocketError(ws) { try { ws.close(1011, "err"); } catch (e) {} }
  ybarAll(d) { return this.sql.exec("SELECT m, bars FROM ybars WHERE d = ? ORDER BY m", d).toArray().map(r => ({ m: r.m, bars: r.bars })); }   // 2026-11-12 21:00 每天存 R2 用
  kvPut(k, v) { this.sql.exec("INSERT OR REPLACE INTO kv (k, v) VALUES (?, ?)", k, JSON.stringify(v)); return { ok: true }; }
  kvGet(k) { const r = this.sql.exec("SELECT v FROM kv WHERE k = ?", k).toArray(); return r.length ? JSON.parse(r[0].v) : null; }
  bugList() { return this.sql.exec("SELECT k, length(v) AS n FROM kv WHERE k LIKE 'bug:%' ORDER BY k").toArray().map(r => ({ k: r.k, size: r.n })); }   // 2026-11-03 抓 bug 紀錄改存 Hub
  bugTrim(keep) { const r = this.sql.exec("SELECT k FROM kv WHERE k LIKE 'bug:%' ORDER BY k DESC").toArray(); for (const x of r.slice(keep)) this.sql.exec("DELETE FROM kv WHERE k = ?", x.k); return { ok: true }; }
  kvSetIfAbsent(k, v) { const o = this.kvGet(k); if (o != null) return o; this.kvPut(k, v); return v; }   // 2026-11-01 VAPID 金鑰只產生一次(兩個請求同時產生也只留第一把)
  // 2026-11-01 iPhone 網頁版 App 的推播訂閱(使用者「先做A」):[{id, endpoint, k, dv, made}]
  // 2026-11-21 使用者「全改」(檢查 W1):同一把鑰匙最多留 3 筆、同一個免費手機識別碼只留 1 筆(新的取代舊的);滿 500 筆時先丟免費的舊訂閱,有鑰匙的留著
  pushSubPut(rec) {
    let a = (this.kvGet("pushsubs") || []).filter(x => x.id !== rec.id && !(rec.dv && x.dv === rec.dv));
    if (rec.k) { const same = a.filter(x => x.k === rec.k); if (same.length >= 3) { const drop = new Set(same.slice(0, same.length - 2).map(x => x.id)); a = a.filter(x => !drop.has(x.id)); } }
    a.push(rec);
    if (a.length > 500) { const keyed = a.filter(x => x.k), free = a.filter(x => !x.k); a = keyed.length >= 500 ? keyed.slice(-500) : [...keyed, ...free.slice(-(500 - keyed.length))].sort((x, y) => (x.made || 0) - (y.made || 0)); }
    this.kvPut("pushsubs", a); return { ok: true, n: a.length }; }
  // 2026-12-04 使用者「先1,2 然後再來做FCM」:Android App 的 Google 推播代碼 [{id, tok, k, app, made}];一把鑰匙最多 6 支、全部最多 300 支(新的取代舊的)
  fcmSubPut(rec) {
    let a = (this.kvGet("fcmsubs") || []).filter(x => x.id !== rec.id);
    const same = a.filter(x => x.k === rec.k); if (same.length >= 6) { const drop = new Set(same.slice(0, same.length - 5).map(x => x.id)); a = a.filter(x => !drop.has(x.id)); }
    a.push(rec); if (a.length > 300) a = a.slice(-300);
    this.kvPut("fcmsubs", a); return { ok: true, n: a.length }; }
  fcmSubDel(id) { this.kvPut("fcmsubs", (this.kvGet("fcmsubs") || []).filter(x => x.id !== id)); return { ok: true }; }
  fcmSubs() { return this.kvGet("fcmsubs") || []; }
  pushSubDel(id) { const a = (this.kvGet("pushsubs") || []).filter(x => x.id !== id); this.kvPut("pushsubs", a); return { ok: true }; }
  pushSubs() { return this.kvGet("pushsubs") || []; }
  // 2026-10-29 安全修補:?keys=pick 取件碼嘗試次數(同步執行,一次一個請求,不會被並發繞過)。每 IP 10 分鐘 10 次、全體 10 分鐘 60 次
  pickGate(ip, now) {
    const W = 600e3, st = this.kvGet("pickrl") || {}, o = {};
    for (const x in st) if (Array.isArray(st[x]) && now - st[x][1] < W) o[x] = st[x];   // 丟掉 10 分鐘前的
    const ipk = "ip:" + String(ip).slice(0, 64), g = o["*"] || [0, now], c = o[ipk] || [0, now];
    if (g[0] >= 60 || c[0] >= 10) return { ok: false };
    o["*"] = [g[0] + 1, g[1]]; o[ipk] = [c[0] + 1, c[1]];
    this.kvPut("pickrl", o);
    return { ok: true };
  }
  logAdd(d, k, item, pos) {
    if (pos) {                                                   // 同一個部位的平倉只留第一則(原本 KV 的 exited: 鍵)
      if (this.sql.exec("SELECT 1 FROM exited WHERE d = ? AND pos = ?", d, pos).toArray().length) return { ok: true, dup: true };
      this.sql.exec("INSERT INTO exited (d, pos) VALUES (?, ?)", d, pos);
    }
    this.sql.exec("INSERT OR REPLACE INTO logs (d, k, t, item) VALUES (?, ?, ?, ?)", d, k, item.t, JSON.stringify(item));
    this.logBump(d);
    return { ok: true, key: k, v: this.logVer() };
  }
  logGet(d) {
    return this.sql.exec("SELECT k, item FROM logs WHERE d = ? ORDER BY t DESC", d).toArray().map(r => ({ ...JSON.parse(r.item), _k: r.k.slice(15) }));
  }
  logDel(d, prefix) {
    const n = this.sql.exec("SELECT COUNT(*) AS n FROM logs WHERE d = ? AND substr(k, 1, ?) = ?", d, prefix.length, prefix).one().n;
    this.sql.exec("DELETE FROM logs WHERE d = ? AND substr(k, 1, ?) = ?", d, prefix.length, prefix);
    if (n) this.logBump(d);
    return n;
  }
  logImport(d, rows) {   // 2026-10-27 21:45 KV 舊日子搬進 Hub(一次)
    for (const [k, item] of rows) this.sql.exec("INSERT OR IGNORE INTO logs (d, k, t, item) VALUES (?, ?, ?, ?)", d, k, item.t || "", JSON.stringify(item));
    return rows.length;
  }
  logDays() {
    return this.sql.exec("SELECT DISTINCT d FROM logs").toArray().map(r => r.d);
  }
  ybarPutMany(d, rows, merge) { for (const [m, bars] of rows) this.ybarPut(d, m, bars, merge); return rows.length; }   // 2026-12-04 一次存一整天(名單外回補)
  ybarPut(d, m, bars, merge) {
    // 2026-10-25 使用者「新進榜的股票 要回溯五天抓k」:桌機補抓新進榜股票的前 5 天,推上來時 merge = 1 → 和那一分鐘原本的股票合併,不覆蓋別檔
    if (merge) { const old = this.sql.exec("SELECT bars FROM ybars WHERE d = ? AND m = ?", d, m).toArray(); if (old.length) { try { bars = Object.assign(JSON.parse(old[0].bars || "{}"), bars); } catch (e) {} } }
    this.sql.exec("INSERT OR REPLACE INTO ybars (d, m, bars) VALUES (?, ?, ?)", d, m, JSON.stringify(bars));
    if (m === "09:00" && !merge) {                                         // 一天清一次:K 留 14 天;通知留 21 天(2026-10-27 使用者「這裡的訊息一樣保存21天 新進一天 最後一天就刪除」;之前 90 天 → 06:15 永久 → 06:45 定 21 天)
      const old = (n) => new Date(Date.parse(d + "T00:00:00Z") - n * 86400e3).toISOString().slice(0, 10);
      this.sql.exec("DELETE FROM ybars WHERE d < ?", old(14));
      this.sql.exec("DELETE FROM logs WHERE d < ?", old(21));
      this.sql.exec("DELETE FROM exited WHERE d < ?", old(3));
    }
    return { ok: true };
  }
  // 2026-11-02 11:22 使用者「改」(KV 讀取額度用完 → 雲端 K、大盤寬度的快照搬到 Hub):一次讀一整串鍵(手機每 20 秒問一次只算 1 個 Hub 請求)
  snapPut(k, v) { this.sql.exec("INSERT OR REPLACE INTO snaps (k, v) VALUES (?, ?)", k, v);
    if (k.startsWith("bar:") && k.endsWith(":09:00")) this.sql.exec("DELETE FROM snaps WHERE substr(k, 5, 10) < ?", new Date(Date.parse(k.slice(4, 14) + "T00:00:00Z") - 14 * 86400e3).toISOString().slice(0, 10));   // 留 14 天
    return true; }
  // 2026-11-21 使用者「全改」(檢查 W1/W2):通用限次數 —— bucket + id(IP 等)在 winMs 內最多 max 次;舊列一天後清掉(原本 pbug 每 10 分鐘每個 IP 一列 bugrate:… 永遠留著,順便清掉)
  rateHit(bucket, id, max, winMs) {
    const now = Date.now(), k = String(bucket).slice(0, 40) + ":" + String(id || "?").slice(0, 64);
    const r = this.sql.exec("SELECT n, t FROM rl WHERE k = ?", k).toArray();
    let n = 1, t = now; if (r.length && now - r[0].t < winMs) { n = r[0].n + 1; t = r[0].t; }
    this.sql.exec("INSERT OR REPLACE INTO rl (k, n, t) VALUES (?, ?, ?)", k, n, t);
    const lc = this.kvGet("rlclean") || 0;
    if (now - lc > 3600e3) { this.sql.exec("DELETE FROM rl WHERE t < ?", now - 86400e3); this.sql.exec("DELETE FROM kv WHERE k LIKE 'bugrate:%'"); this.kvPut("rlclean", now); }
    return { ok: n <= max, n };
  }
  // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:
  //   kvGetN:一次讀幾個鍵(?ixbars 原本 ixbars: / ixy: 各讀一次 = 2 個 Hub 請求);
  //   kvMerge:讀 → 合併 → 寫在 Hub 裡一次做完(?ixbars=push、?breadth=push、排程每分鐘記加權原本 kvGet + kvPut = 2 個請求;順便不怕兩個請求同時寫互相蓋掉)。
  //     nest 裡的欄位(例如 br / av)是「物件再合併一層」,其他欄位直接蓋;回傳合併後的筆數(nest 有給就數 nest[0] 那層),不回整份(省傳輸)
  //   snapYbars / snapGetKv:增量 ?bars(快照 + 元大 1 分 K)、增量 ?breadth(快照 + 元大寬度 bry:)原本各 2 個 Hub 請求 → 1 個,讀到的內容一樣
  kvGetN(keys) { return keys.map(k => this.kvGet(k)); }
  kvMerge(k, patch, nest) {
    const o = this.kvGet(k) || {}, N = Array.isArray(nest) ? nest : [];
    for (const x in patch) o[x] = N.includes(x) ? { ...(o[x] || {}), ...(patch[x] || {}) } : patch[x];
    this.kvPut(k, o); return { n: Object.keys(N.length ? (o[N[0]] || {}) : o).length };
  }
  snapYbars(keys, d, since) { return [this.snapGet(keys), this.ybarGet(d, since)]; }
  snapGetKv(keys, k) { return [this.snapGet(keys), this.kvGet(k)]; }
  kvInc(k, d) { const o = this.kvGet(k) || {}; for (const x in d) o[x] = (o[x] || 0) + (d[x] || 0); this.kvPut(k, o); return o; }
  // 2026-11-21 漏洞檢查(夥伴版):在 Hub 裡一次做完「讀 → 改 → 寫」,兩個請求同時來也不會互相蓋掉
  listPush(k, v, max) { const a = this.kvGet(k); const L = Array.isArray(a) ? a : []; L.push(v); this.kvPut(k, L.length > max ? L.slice(-max) : L); return true; }
  famAdd(n, o) { const L = this.kvGet("fams") || {}; if (L[n] && L[n].st !== "fail") return false; L[n] = o; this.kvPut("fams", L); return true; }
  // 電腦回報夥伴狀態:沒有這個人 / 已經按移除(等電腦停掉)就不收,只收 gone(電腦停好了)
  famPatch(n, p, noKeyOnly) { const L = this.kvGet("fams") || {}; const o = L[n]; if (!o) return null;
    if (p.st === "gone") { delete L[n]; this.kvPut("fams", L); return { ...o, st: "gone" }; }
    if (o.st === "del" && p.st !== "del") return { ...o, skip: true };
    if (noKeyOnly && o.key) return { ...o, skip: true };
    Object.assign(o, p); L[n] = o; this.kvPut("fams", L); return o; }
  badLog(rec) { const a = (this.kvGet("badlog") || []); a.push(rec); this.kvPut("badlog", a.slice(-40)); return true; }
  snapHas(k) { return this.sql.exec("SELECT 1 FROM snaps WHERE k = ?", k).toArray().length > 0; }
  snapGet(keys) {
    const m = new Map();
    for (let i = 0; i < keys.length; i += 90) { const part = keys.slice(i, i + 90);
      for (const r of this.sql.exec(`SELECT k, v FROM snaps WHERE k IN (${part.map(() => "?").join(",")})`, ...part).toArray()) m.set(r.k, r.v); }
    return keys.map(k => m.has(k) ? m.get(k) : null);
  }
  // 2026-12-03 使用者「點股票卡片 出現的是個股看盤」:中繼每分鐘把名單全部股票的逐筆壓成 {代號: [主動買張, 主動賣張, 大單買筆, 大單賣筆, 開, 高, 低, 收, 總張, [[秒, 價, 張, ±1]…≥20 張]]},一分鐘一列
  tflowPut(d, m, data) {
    this.sql.exec("INSERT OR REPLACE INTO tflow (d, m, data) VALUES (?, ?, ?)", d, m, JSON.stringify(data));
    if (m === "09:00") { const old = new Date(Date.parse(d + "T00:00:00Z") - 7 * 86400e3).toISOString().slice(0, 10); this.sql.exec("DELETE FROM tflow WHERE d < ?", old); }   // 留 7 天
    return { ok: true };
  }
  tflowGet(d, code, since) {   // 只取那一檔;手機每分鐘拉一次只拿新的分鐘(2026-12-03 json_extract 在 Hub 上會丟例外 → 整列讀出來在這裡挑)
    const c = String(code).replace(/[^0-9A-Za-z]/g, ""), out = [];
    for (const r of this.sql.exec("SELECT m, data FROM tflow WHERE d = ? AND m > ? ORDER BY m", d, since || "").toArray()) { try { const o = JSON.parse(r.data || "{}"); if (o[c]) out.push([r.m, o[c]]); } catch (e) {} }
    return out;
  }
  tflowGetMany(d, codes, since) {   // 2026-12-03 監控區持倉突破支撐 / 壓力:一次讀多檔(手機每分鐘拉一次);codes 已在外面檢查過
    const out = {}; for (const c of codes) out[c] = [];
    for (const r of this.sql.exec("SELECT m, data FROM tflow WHERE d = ? AND m > ? ORDER BY m", d, since || "").toArray()) { try { const o = JSON.parse(r.data || "{}"); for (const c of codes) if (o[c]) out[c].push([r.m, o[c]]); } catch (e) {} }
    return out;
  }
  ybarDays() { return this.sql.exec("SELECT DISTINCT d FROM ybars ORDER BY d").toArray().map(r => r.d); }
  ybarGet(d, since) {
    return this.sql.exec("SELECT m, bars FROM ybars WHERE d = ? AND m >= ? ORDER BY m", d, since || "").toArray();
  }
}
const hubOf = env => {   // 2026-12-04 額度守門:順便記「哪個接口用了幾次 Hub(DO)」,?usage=get 裡的 do|xxx(DO 每月內含 100 萬次)
  try { const C = globalThis.__reqcnt; if (C) { const k = "do|" + (globalThis.__ep || "?"); C.m[k] = (C.m[k] || 0) + 1; } } catch (e) {}
  return env.HUB.get(env.HUB.idFromName("main"));
};
// 2026-12-06 使用者「速度不能慢 額度只要不浪費」:
//   手機每輪先問 ?bars=今天&since=,接著馬上(零點幾秒內)問 ?ybars=今天&since=,兩個請求在 Hub 讀的是同一份 ybarGet(d, since);
//   這個執行個體記住剛讀到的那份 1 秒(同一個 d + since 才共用),1 秒內第二個請求不再問 Hub。只存讀好的結果、不共用讀到一半的請求(Worker 不能跨請求等同一個 I/O)。
//   本機收到 ?ybars=push 立刻丟掉那天的記憶(不會多等);別的執行個體最多晚 1 秒 = 等於早 1 秒發問,不會變慢
const YBM = globalThis.__ybm || (globalThis.__ybm = new Map());
const YBM_MS = 1000;
function ybMemoSet(d, since, v, at) { if (YBM.size > 200) YBM.clear(); YBM.set(d + "|" + (since || ""), { at, v }); }
function ybMemoDrop(d) { for (const k of [...YBM.keys()]) if (k.startsWith(d + "|")) YBM.delete(k); }
async function ybarGetM(env, d, since) {
  const k = d + "|" + (since || ""), c = YBM.get(k);
  if (c && Date.now() - c.at < YBM_MS) return c.v;
  const at = Date.now(), v = await hubOf(env).ybarGet(d, since);   // at = 開始讀的時間(保守:記憶的年紀從發問那一刻算)
  ybMemoSet(d, since, v, at); return v;
}
// kvMerge 的保險:部署那幾秒 Hub 還是舊版(沒有 kvMerge)→ 照原本 kvGet + kvPut 做(結果一樣)
async function kvMergeH(env, k, patch, nest) {
  const hub = hubOf(env);
  try { return await hub.kvMerge(k, patch, nest); }
  catch (e) { if (!/kvMerge/.test(String(e && e.message || e))) throw e;
    const o = (await hub.kvGet(k)) || {}, N = Array.isArray(nest) ? nest : [];
    for (const x in patch) o[x] = N.includes(x) ? { ...(o[x] || {}), ...(patch[x] || {}) } : patch[x];
    await hub.kvPut(k, o); return { n: Object.keys(N.length ? (o[N[0]] || {}) : o).length }; }
}
/* 2026-12-04 使用者「修改程式 讓worker 額度 跟cloudeflare 額度 不可以超額」:GitHub Actions 每小時算本期用量寫 cf_guard.json(tools/cf_guard.py),
   這裡每 5 分鐘讀一次(GitHub 檔、Cache API 快取,不吃 KV / Hub):0 正常 / 1 省用 / 2 緊縮(只服務有鑰匙的)/ 3 停用(Actions 會關 workers.dev;排程也不做事) */
async function guardLvl(env) {
  const G = globalThis.__guard; if (G && Date.now() - G.at < 300e3) return G.v;
  let v = G ? G.v : 0;
  try { const r = await ghRaw(env, "cf_guard.json", GH_REF, 300); if (r && r.ok) { const j = await r.json(); v = j && j.month === ymdOf(twNow()).slice(0, 7) ? (+j.level || 0) : 0; } } catch (e) {}
  globalThis.__guard = { v, at: Date.now() }; return v;
}

// ── 2026-10-29 14:50 鑰匙(使用者「如果 程式給別人用 但我要控制判123在手上」→「先做1.2.3」第 3 項):每個使用者一把,可關 ──
//   KV key:<鑰匙> = {name, role: owner|viewer, on, made};keys:owners = "1" 表示已經有 owner 鑰匙(從此 ?log=add / ?log=del / ?trade=* 一律要 owner 鑰匙或中繼的 X-Push-Key)。
//   讀端點:帶 k 就驗(無效 / 停用 → 403 badKey);沒帶照舊可讀(環境變數 KEYS_REQUIRED=1 時沒帶也擋,給以後全面上鎖用)。
//   管理:?keys=list(GET)、?keys=add(POST {name, role})、?keys=off|on|del&k2=<鑰匙>(POST),要 X-Push-Key(中繼的 win_keys.py)或 owner 鑰匙。
//   額度:每個帶鑰匙的請求 1 次 KV 讀(邊緣快取 300 秒);list 只在管理時用。
const KEY_RE = /^[a-f0-9]{16,40}$/;
// ── 2026-11-01 iPhone 網頁版 App 推播(使用者「這程式蘋果手機可以使用嗎」→「先做A」)──
//   VAPID 金鑰第一次用到時在 Worker 裡產生、存 Hub(不用另外設密鑰);推播不帶內容(不用加密),手機的 sw.js 收到後問 ?push=last 拿內容。
//   誰收得到什麼和讀通知(log=get)同一套:owner 全部;付費看盤 / 免費前 7 天只有判別式的進出場(看不到元大真實買賣、電腦提醒);免費第 8 天起、鑰匙到期 / 停用 → 不推
const b64u = buf => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const b64uStr = t => b64u(new TextEncoder().encode(t));
const PUSH_KINDS = new Set(["long", "short", "loss", "profit", "exit"]);
const REAL_RE = /·\s*元大中繼\s*$|·\s*(強三|元三)\s*$|·\s*(強平|元平)\s*·|·\s*條件單(停利|停損)\s*·|·\s*多平補回\s*$|^\s*\d{1,2}:\d{2}\s+元大\s*·/;   // 2026-12-05 20:05 夥伴版檢查:元大條件單觸發的平倉(· 條件單停利 / 停損 ·)、多平補回(· 多平補回)也是真實卡 → 看盤版 / 夥伴看不到(夥伴中繼也不會因為它平掉自己的部位)   // 2026-11-07 元平(元大手動平倉)也是真實卡
// 2026-11-22 使用者選 A:「未進場」只給自己(owner / 中繼)看。電腦引擎在中繼沒真的進場時把進場通知改成
//   標題第一個「進場」→「未進場」、內容結尾「 · 判X」前面插「 · 未進場[:原因]」(engine.py verdict)。
//   看盤會員 / 免費 / 夥伴鑰匙看到的是「程式虛擬交易」→ 改回原本的進場通知(剛好是引擎那一步的反向,其他字不動)
const NOENT_RE = /\s·\s未進場(?::[^]*?)?(?=\s*·\s*判[一二三四五六七八九十]\s*$)/;
const unSkip = x => {
  if (!x || typeof x !== "object") return x;
  const b = String(x.body || ""), t = String(x.title || "");
  if (NOENT_RE.test(b)) return { ...x, title: t.replace("未進場", "進場"), body: b.replace(NOENT_RE, "") };
  // 引擎改標題但內容結尾沒有「 · 判X」(內容沒插字)的進場通知:只改回標題
  if ((x.kind === "long" || x.kind === "short") && t.includes("未進場")) return { ...x, title: t.replace("未進場", "進場") };
  return x;
};
async function vapidKeys(env) {
  const hub = hubOf(env); let v = await hub.kvGet("vapid");
  if (!v) { const kp = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
    v = await hub.kvSetIfAbsent("vapid", { pub: b64u(await crypto.subtle.exportKey("raw", kp.publicKey)), jwk: await crypto.subtle.exportKey("jwk", kp.privateKey) }); }
  return v;
}
async function vapidAuth(env, endpoint) {
  const v = await vapidKeys(env), aud = new URL(endpoint).origin;
  const key = await crypto.subtle.importKey("jwk", { ...v.jwk, key_ops: ["sign"] }, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  const unsigned = b64uStr(JSON.stringify({ typ: "JWT", alg: "ES256" })) + "." + b64uStr(JSON.stringify({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: "https://twse-proxy.redwinds542688.workers.dev" }));
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, new TextEncoder().encode(unsigned));
  return `vapid t=${unsigned}.${b64u(sig)}, k=${v.pub}`;
}
/* 2026-11-07 23:44 使用者「如果電腦斷網或斷電 有沒有什麼緊急處理的措施」→ 選 A(斷線警報):
   開盤日 09:00~13:30 每分鐘看電腦還活著沒(電腦引擎每分鐘心跳 ?engine=push、或手機剛透過 Worker 問到元大部位 ?trade=pos,任一個 3 分鐘內有就算活著);
   兩個都超過 3 分鐘沒有 → 寫一則電腦提醒(kind pc,三支主程式手機都跳通知)「電腦斷線」+ 最後知道的持倉;還斷著每 10 分鐘再提醒一次;恢復時通知一次。
   看盤版看不到(內容結尾「· 元大中繼」)。休市日(分K 快照判斷 holiday)不檢查 */
async function pcWatch(env, snap) {
  if (!env || !env.HUB || snap === "holiday" || snap === "off-hours") return;
  const t = twNow(), d = ymdOf(t), hm = t.getUTCHours() * 60 + t.getUTCMinutes(), wd = t.getUTCDay();
  if (wd === 0 || wd === 6 || hm < 9 * 60 + 2 || hm > 13 * 60 + 30) return;
  const hub = hubOf(env); let eg = null, tp = null, st = null;
  try { eg = await hub.kvGet("engine"); } catch (e) {} try { tp = await hub.kvGet("tposLast"); } catch (e) {} try { st = await hub.kvGet("pcdown"); } catch (e) {}
  const now = Date.now(), egAt = eg && eg.d === d ? +eg.at || 0 : 0, tpAt = tp && tp.d === d ? +tp.at || 0 : 0, last = Math.max(egAt, tpAt);
  const down = now - last > 3 * 60e3;
  if (!st || st.d !== d) st = { d, down: false, sent: 0, n: 0 };
  const hhmm = `${String(t.getUTCHours()).padStart(2, "0")}:${String(t.getUTCMinutes()).padStart(2, "0")}`;
  const add = async (title, body, kind) => { const key = `log:${d}:${hhmm}:yt|${title}`.replace(/[^\w\u4e00-\u9fff|:.\-]/g, "").slice(0, 140);
    await hub.logAdd(d, key, { t: hhmm, title, body: body + " · 元大中繼", kind: kind || "pc" }, ""); };   // 2026-11-15 kind:有持倉斷線用 lv4 / lv5 鬧鐘級
  // 2026-11-12 20:22 使用者「改」(物盡其用 3):電腦還活著、但大盤寬度(總停損要用)或引擎 3 分鐘沒更新 → 另外提醒(10 分鐘最多一次)
  try {
    if (!down) {
      const bk = await hub.kvGet("pcbkLast"); let bw = null; try { bw = await hub.kvGet(`pcbk:${d}:breadth`); } catch (e) {}
      let bLast = ""; try { const kk = bw && bw.v ? Object.keys(bw.v).sort() : []; bLast = kk.length ? kk[kk.length - 1] : ""; } catch (e) {}
      const bMin = /^\d\d:\d\d$/.test(bLast) ? +bLast.slice(0, 2) * 60 + +bLast.slice(3, 5) : -1;
      const why = [];
      if (hm >= 9 * 60 + 5 && bk && bk.d === d && bMin >= 0 && hm - bMin > 3) why.push(`大盤寬度停在 ${bLast}(總停損暫時沒作用)`);
      if (hm >= 9 * 60 + 5 && egAt && now - egAt > 3 * 60e3) why.push("電腦引擎 3 分鐘沒心跳(判別式不會發新訊號)");
      if (hm >= 9 * 60 + 5 && bk && bk.d === d && now - (+bk.at || 0) > 5 * 60e3) why.push("電腦備份 5 分鐘沒更新(中繼可能卡住)");
      let ws = null; try { ws = await hub.kvGet("pcwarn"); } catch (e) {}
      if (why.length && (!ws || ws.d !== d || now - (+ws.at || 0) >= 10 * 60e3)) {
        await add("⚠ 電腦資料停住", why.join(";") + "。部位停利停損仍由中繼 / 元大條件單盯著,請看一下電腦");
        try { await mailAlert(env, "⚠ 電腦資料停住 " + hhmm, why.join(";")); } catch (e) {}
        await hub.kvPut("pcwarn", { d, at: now });
      }
    }
  } catch (e) { console.log("電腦資料檢查失敗 " + e); }
  /* 2026-12-19 02:17 使用者「第五點 如果13.24中繼剛好斷線 立即大聲連線通知」:13:00~13:30 每分鐘看中繼心跳(中繼每分鐘備份裡的 hb)——
     中繼 2 分鐘沒回報、或中繼回報連不上元大,而且還有持倉 → 三支主程式手機最強提醒 lv5,每分鐘一次直到恢復(電腦整台斷線也是這裡叫);恢復推一則 */
  try {
    if (hm >= 13 * 60 && hm <= 13 * 60 + 30) {
      let hb = null, bs = null; try { hb = await hub.kvGet(`pcbk:${d}:hb`); } catch (e) {} try { bs = await hub.kvGet("brdown"); } catch (e) {}
      if (!bs || bs.d !== d) bs = { d, bad: false, sent: 0 };
      const v = hb && hb.v || null, age = hb ? now - (+hb.at || 0) : 0;
      const tpos = tp && tp.d === d && Array.isArray(tp.pos) ? tp.pos.filter(p => +p.qty > 0) : [];
      const pos = v && Array.isArray(v.pos) ? v.pos : tpos, npos = v ? Math.max(+v.npos || 0, pos.length) : tpos.length;
      const why = !hb ? "" : age > 120e3 ? `中繼 ${Math.round(age / 60e3)} 分鐘沒回報(電腦可能當機 / 斷網)` : v && v.broker === false ? "中繼連不上元大(斷線 / 重連中)" : "";
      if (why && npos > 0) {
        if (now - (+bs.sent || 0) >= 55e3) {
          const posTxt = pos.slice(0, 8).map(p => `${p.name || p.code} ${+p.dir > 0 ? "多" : "空"}${p.qty}張`).join("、");
          await add(`🚨🚨 ${hhmm} ${why.split("(")[0]},還有 ${npos} 檔沒平`, `${why};13:24 可能無法自動平倉,當沖沒沖銷要交割。持倉:${posTxt || "見當沖"}。請立刻用投資先生手動平倉`, "lv5");
          try { await mailAlert(env, `🚨 ${hhmm} 中繼斷線 還有 ${npos} 檔沒平`, why + ";請立刻用投資先生手動平倉"); } catch (e) {}
          bs.bad = true; bs.sent = now; await hub.kvPut("brdown", bs);
        }
      } else if (bs.bad) {
        await add("✅ 中繼恢復", `${hhmm} 中繼回報正常;請到當沖確認持倉都有在 13:24 平掉`, "lv4");
        bs.bad = false; bs.sent = 0; await hub.kvPut("brdown", bs);
      }
    }
  } catch (e) { console.log("收盤前中繼心跳檢查失敗 " + e); }
  if (down){
    /* 2026-11-15 11:05 使用者「查查還有什麼漏洞」→「好 2」:元大條件單沒有「時間到就平倉」(只有成交價 / 量 / 漲跌幅觸發),電腦整台關機 / 斷電 / 斷網時
       13:20 沒人平倉 → 雲端警報升級:有持倉斷線改鬧鐘級 lv4(每 10 分);13:00 起有持倉改最強 lv5、每 3 分一次直到恢復或 13:30 */
    const pos = tp && tp.d === d && Array.isArray(tp.pos) ? tp.pos.filter(p => +p.qty > 0) : [];
    const late = hm >= 13 * 60 && pos.length > 0;
    if (!st.down || now - (st.sent || 0) >= (late ? 3 : 10) * 60e3){
      const lastTxt = last ? new Date(last + 8 * 3600e3).toISOString().slice(11, 16) : "今天還沒有";
      const posTxt = pos.length ? `最後知道的持倉 ${pos.length} 檔:` + pos.slice(0, 8).map(p => `${p.name || p.code}${p.code && p.name ? " " + p.code : ""} ${p.dir > 0 ? "多" : "空"}${p.qty}張`).join("、") : "最後知道的持倉:沒有(或還沒問到)";
      if (late) await add(`🚨 電腦斷線 ${hhmm} 還有 ${pos.length} 檔沒平`, `13:24 程式無法自動平倉(元大條件單沒有時間平倉),當沖沒沖銷要交割。${posTxt}。請現在用投資先生全部手動平倉`, "lv5");
      else await add(`⚠⚠ 電腦斷線${st.down ? "(還沒恢復)" : ""}`, `電腦最後回報 ${lastTxt};程式現在沒有在盯停利 / 停損、13:24 也不會自動平倉。${posTxt}。請用投資先生手動處理`, pos.length ? "lv4" : "pc");
      try { await mailAlert(env, `⚠⚠ 電腦斷線 ${hhmm}`, `電腦最後回報 ${lastTxt};程式沒有在盯停利 / 停損。${posTxt}。請用投資先生手動處理`); } catch (e) {}
      st.down = true; st.sent = now; st.n = (st.n || 0) + 1; await hub.kvPut("pcdown", st);
    }
  } else if (st.down){
    await add("✅ 電腦恢復連線", `斷線約 ${Math.max(1, Math.round((now - (st.since || st.sent || now)) / 60e3))} 分鐘;電腦會從元大把部位接回來繼續管,請到當沖確認`);
    st.down = false; st.sent = 0; st.since = 0; await hub.kvPut("pcdown", st);
  }
  if (st.down && !st.since) { st.since = now; await hub.kvPut("pcdown", st); }
}

/* 2026-11-12 21:00 使用者「都改」(Cloudflare 4 電腦停住發 Email):Cloudflare 寄信要有自己的網域,改用 GitHub —— 叫 pc-alert.yml 跑一次、故意失敗,
   GitHub 會寄「Run failed:<標題>」到你 GitHub 帳號的 Email(手機 App 被系統關掉也收得到)。跟手機通知同一個時機(10 分鐘最多一次) */
async function mailAlert(env, title, body) {
  if (!env || !env.GH_TOKEN) return { ok: false };
  try {
    const r = await fetch(`https://api.github.com/repos/${GH_OWNER}/${GH_REPO}/actions/workflows/pc-alert.yml/dispatches`, { method: "POST",
      headers: { "Authorization": `Bearer ${env.GH_TOKEN}`, "Accept": "application/vnd.github+json", "User-Agent": "mysh-worker", "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json" },
      body: JSON.stringify({ ref: GH_REF, inputs: { title: String(title).slice(0, 90), body: String(body || "").slice(0, 900) } }) });
    return { ok: r.status === 204, status: r.status };
  } catch (e) { return { ok: false, err: String(e) }; }
}

/* 2026-11-12 21:00 使用者「都改」(Cloudflare 2 / 3 / 5):每個交易日台北 14:05 起(沒做完每分鐘再試,做完記 arch:<日期>)
   2 R2 備份:day/<日期>/logs.json(通知)、ybars.json(元大 1 分 K)、pc_<名稱>.json(電腦雲端備份:大盤寬度、監控名單、引擎狀態、成交、被擋訊號…)
   3 D1 資料庫:trades(元大每一趟)、notes(通知)、blocked(被擋 / 等回區間的訊號)、reviews(AI 檢討);?db=q&sql=SELECT…(中繼金鑰 / owner)查
   5 Workers AI 檢討:拿今天元大成交 + 被擋訊號 + 通知,寫 300 字內的檢討 → 存起來(?ai=review&d=)+ 發一則只有自己看得到的通知(結尾「· 元大中繼」,看盤版過濾掉) */
const AI_MODELS = ["@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/meta/llama-3.1-8b-instruct"];
async function aiReview(env, d, legs, net, blocked, logs) {
  if (!env.AI) return null;
  const L = [];
  L.push(`日期 ${d},元大今天實際成交合計淨輸贏 ${net == null ? "未知" : net} 元。`);
  if (legs && legs.length) { L.push("每一趟(進場時間→出場時間 名稱 方向 進價→出價 張數 淨輸贏):");
    for (const g of legs.slice(0, 40)) L.push(`${String(g.t0 || "").slice(0, 5)}→${String(g.t || "").slice(0, 5)} ${g.name || g.code} ${g.dir} ${g.ent}→${g.ex} ${g.lots}張 ${g.net}`); }
  else L.push("今天元大沒有成交。");
  const ent = (logs || []).filter(x => x.kind === "long" || x.kind === "short"), ex = (logs || []).filter(x => ["loss", "profit", "exit"].includes(x.kind));
  L.push(`程式通知:進場 ${ent.length} 則、出場 ${ex.length} 則。`);
  const pcs = (logs || []).filter(x => x.kind === "pc").map(x => x.title).slice(0, 15); if (pcs.length) L.push("電腦提醒:" + pcs.join("、"));
  if (blocked && blocked.length) { L.push(`被鐵律 / 大盤條件擋下或等回區間的訊號 ${blocked.length} 筆(節錄):`); for (const b of blocked.slice(-25)) L.push(`${b.rs} ${b.name || b.code} ${b.line}`); }
  const sys = "你是台股當沖程式交易的檢討助理。只能根據使用者給的資料寫,不可以編造沒給的數字或股票。用繁體中文(台灣用語)寫 300 字以內,分四段:1 今天輸贏總結 2 賺最多 / 虧最多的單和原因線索(只從資料推)3 被擋掉的訊號看起來擋得對不對(資料不夠就說不知道)4 明天要注意的一兩件事。不要給投資建議,不要用簡體字。";
  for (const m of AI_MODELS) {
    try { const r = await env.AI.run(m, { messages: [{ role: "system", content: sys }, { role: "user", content: L.join("\n").slice(0, 6000) }], max_tokens: 700 });
      const t = String((r && (r.response || r.result || "")) || "").trim(); if (t) return { text: t, model: m }; } catch (e) { console.log("AI 失敗 " + m + " " + e); }
  }
  return null;
}
// 2026-11-13 14:30 使用者「開始」(Cloudflare 第二輪 1 延遲紀錄):把一個進場訊號拆成幾段(秒)
//   K 棒收完(訊號那根 +1 分)→ 引擎推出(ts)→ 雲端收到(wt)/ 中繼讀到(seen)→ 送單(sent)→ 第一筆成交(ff)。電腦和雲端的時鐘差也會算進「引擎 → 雲端」
function latOf(d, logs, sigs, lat) {
  const W = {}, S = {}, rows = [];
  for (const x of logs || []) if (x && x._k && x.wt) W[x._k] = x.wt;
  for (const x of sigs || []) if (x && x._k && x.ts && (x.kind === "long" || x.kind === "short")) S[x._k] = x;
  const P = {}; for (const r of lat || []) if (r && r.k) P[r.k] = r;
  const [Y, M, D] = d.split("-").map(Number), sec = v => v == null || !isFinite(v) ? null : Math.round(v * 10) / 10;
  for (const [k, x] of Object.entries(S)) {
    const m = String(x.body || "").match(/^(\d\d):(\d\d)/), bar = m ? Date.UTC(Y, M - 1, D, +m[1] - 8, +m[2] + 1) : null, p = P[k] || {};
    rows.push({ t: x.t, code: ((String(x.title || "").match(/(\d{4,6}[A-Z]*)/) || [])[1]) || "", rs: ((String(x.body || "").match(/(判[一二三四五六七八九十])/) || [])[1]) || "", ok: !!p.ok,
      bar_eng: bar ? sec((x.ts - bar) / 1000) : null, eng_cloud: W[k] ? sec((W[k] - x.ts) / 1000) : null, eng_pc: p.seen ? sec(p.seen - x.ts / 1000) : null,
      pc_sent: p.sent && p.seen ? sec(p.sent - p.seen) : null, sent_fill: p.ff && p.sent ? sec(p.ff - p.sent) : null, bar_fill: p.ff && bar ? sec(p.ff - bar / 1000) : null });
  }
  rows.sort((a, b) => a.t < b.t ? -1 : 1);
  const med = f => { const a = rows.map(r => r[f]).filter(v => v != null).sort((a, b) => a - b); return a.length ? { med: a[a.length >> 1], max: a[a.length - 1], n: a.length } : null; };
  const sum = {}; for (const f of ["bar_eng", "eng_cloud", "eng_pc", "pc_sent", "sent_fill", "bar_fill"]) sum[f] = med(f);
  const lab = { bar_eng: "K 棒收 → 引擎算出", eng_cloud: "引擎 → 雲端", eng_pc: "引擎 → 中繼讀到", pc_sent: "讀到 → 送單", sent_fill: "送單 → 成交", bar_fill: "K 棒收 → 成交(合計)" };
  const text = Object.entries(sum).filter(([, v]) => v).map(([f, v]) => `${lab[f]} ${v.med} 秒(最慢 ${v.max})`).join(" · ");
  return { d, rows, sum, text: rows.length ? `進場訊號 ${rows.length} 個(有進場 ${rows.filter(r => r.ok).length}):` + text : "" };
}
async function dailyArchive(env, d, force) {
  const hub = hubOf(env), out = { d, at: new Date(Date.now() + 8 * 3600e3).toISOString().slice(11, 19) };
  if (!force) { let st = null; try { st = await hub.kvGet("arch:" + d); } catch (e) {} if (st && st.done) return { skip: true, ...st }; }
  let logs = []; try { logs = await hub.logGet(d); } catch (e) {}
  const pcb = {};
  for (const nm of ["breadth", "codes", "engine", "state", "pos", "pnl", "blocked", "signals", "fills", "lat", "rounds", "verdicts", "pnl_snaps", "rechecks", "flags", "pool_today", "misc", "drag", "tlog"]) { try { const x = await hub.kvGet(`pcbk:${d}:${nm}`);   /* 2026-12-07 使用者「看還缺哪些資料一併補上讓電腦備份」:rounds / verdicts / pnl_snaps 原本只在 Hub(21 天清)、沒進 R2;加平倉再檢查 rechecks、鐵律參數 flags */ if (x && x.v != null) pcb[nm] = x.v; } catch (e) {} }
  const fills = pcb.fills && pcb.fills.d === d ? pcb.fills : null, legs = fills && Array.isArray(fills.legs) ? legsFix(fills.legs) : [], blocked = Array.isArray(pcb.blocked) ? pcb.blocked : [];
  // 5 AI 檢討(先做,R2 / D1 一起存)
  let rv = null;
  try { const old = await hub.kvGet("aireview:" + d); if (old && old.text && !force) rv = old; } catch (e) {}
  if (!rv && (legs.length || logs.length)) { rv = await aiReview(env, d, legs, fills ? fills.net : null, blocked, logs);
    if (rv) { rv.at = out.at; await hub.kvPut("aireview:" + d, rv);
      const key = `log:${d}:14:05:yt|aireview`;
      try { await hub.logAdd(d, key, { t: "14:05", title: "📝 今日檢討(AI)", body: rv.text.replace(/\s+/g, " ").slice(0, 420) + " · 元大中繼", kind: "pc" }, ""); } catch (e) {} } }
  out.ai = rv ? rv.model : (env.AI ? "沒寫(沒有資料或 AI 失敗)" : "沒有綁定 AI");
  // 2 R2
  if (env.R2) { try {
      const put = (k, v) => env.R2.put(`day/${d}/${k}`, typeof v === "string" ? v : JSON.stringify(v), { httpMetadata: { contentType: k.endsWith(".txt") ? "text/plain; charset=utf-8" : "application/json; charset=utf-8" } });
      // 2026-12-05 已存的通知比這次多(Hub 21 天後清掉、補跑舊日子)→ 不覆蓋
      let oldN = 0; try { const o = await env.R2.get(`day/${d}/logs.json`); if (o) { const a = JSON.parse(await o.text()); oldN = Array.isArray(a) ? a.length : 0; } } catch (e) {}
      let n = 0; if (logs.length >= oldN) { await put("logs.json", logs); n = 1; } else out.r2keep = `logs.json 已存 ${oldN} > 這次 ${logs.length},保留舊的`;
      try { const yb = await hub.ybarAll(d); if (yb.length) { await put("ybars.json", yb); n++; } } catch (e) {}
      for (const [k, v] of Object.entries(pcb)) { await put(`pc_${k}.json`, v); n++; }
      if (rv) { await put("review.txt", rv.text); n++; }
      out.r2 = n; } catch (e) { out.r2 = "失敗 " + String(e).slice(0, 120); } }
  else out.r2 = "沒有綁定 R2";
  // 3 D1
  if (env.DB) { try {
      const DB = env.DB, P = (q, ...a) => DB.prepare(q).bind(...a);
      await DB.batch([
        DB.prepare("CREATE TABLE IF NOT EXISTS trades (d TEXT, code TEXT, name TEXT, dir TEXT, t0 TEXT, t TEXT, ent REAL, ex REAL, lots INTEGER, gross INTEGER, fee INTEGER, tax INTEGER, net INTEGER)"),
        DB.prepare("CREATE TABLE IF NOT EXISTS notes (d TEXT, t TEXT, kind TEXT, code TEXT, rs TEXT, title TEXT, body TEXT)"),
        DB.prepare("CREATE TABLE IF NOT EXISTS blocked (d TEXT, t TEXT, rs TEXT, code TEXT, name TEXT, line TEXT)"),
        DB.prepare("CREATE TABLE IF NOT EXISTS reviews (d TEXT PRIMARY KEY, model TEXT, text TEXT)"),
        DB.prepare("CREATE INDEX IF NOT EXISTS trades_d ON trades (d)"), DB.prepare("CREATE INDEX IF NOT EXISTS notes_d ON notes (d)"), DB.prepare("CREATE INDEX IF NOT EXISTS blocked_d ON blocked (d)")]);
      // 2026-12-05 使用者「這種資料遺漏是很嚴重的缺失」→ 每張表:這次的筆數比已存的少(通知 21 天後被 Hub 清掉、電腦沒上傳成交、補跑舊日子)就保留舊的,不先刪再寫少的
      const cnt = async t => { try { return +((await P(`SELECT COUNT(*) AS n FROM ${t} WHERE d = ?`, d).first()) || {}).n || 0; } catch (e) { return 0; } };
      const n0 = { trades: await cnt("trades"), notes: await cnt("notes"), blocked: await cnt("blocked") }, nn = { trades: legs.length, notes: logs.length, blocked: blocked.length };
      const keep = Object.keys(n0).filter(t => nn[t] < n0[t]); if (keep.length) out.keep = keep.map(t => `${t} 已存 ${n0[t]} > 這次 ${nn[t]},保留舊的`);
      const st = [];
      if (!keep.includes("trades")) st.push(P("DELETE FROM trades WHERE d = ?", d));
      if (!keep.includes("notes")) st.push(P("DELETE FROM notes WHERE d = ?", d));
      if (!keep.includes("blocked")) st.push(P("DELETE FROM blocked WHERE d = ?", d));
      if (!keep.includes("trades")) for (const g of legs) st.push(P("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", d, String(g.code || ""), String(g.name || ""), String(g.dir || ""), String(g.t0 || ""), String(g.t || ""), +g.ent || 0, +g.ex || 0, +g.lots || 0, +g.gross || 0, +g.fee || 0, +g.tax || 0, +g.net || 0));
      if (!keep.includes("notes")) for (const x of logs) st.push(P("INSERT INTO notes VALUES (?,?,?,?,?,?,?)", d, String(x.t || ""), String(x.kind || ""), ((String(x.title || "").match(/(\d{4,6}[A-Z]*)/) || [])[1]) || "", ((String(x.body || "").match(/(判[一二三四五六七八九十])/) || [])[1]) || "", String(x.title || ""), String(x.body || "")));
      if (!keep.includes("blocked")) for (const b of blocked) st.push(P("INSERT INTO blocked VALUES (?,?,?,?,?,?)", d, String(b.t || ""), String(b.rs || ""), String(b.code || ""), String(b.name || ""), String(b.line || "")));
      if (rv) st.push(P("INSERT OR REPLACE INTO reviews VALUES (?,?,?)", d, rv.model || "", rv.text));
      for (let i = 0; i < st.length; i += 90) await DB.batch(st.slice(i, i + 90));
      out.db = { trades: legs.length, notes: logs.length, blocked: blocked.length, keep }; } catch (e) { out.db = "失敗 " + String(e).slice(0, 160); } }
  else out.db = "沒有綁定 D1";
  // 2026-11-13 14:30 延遲紀錄:今天每個進場訊號各階段幾秒 → 存 Hub(?lat=day 讀)、D1 lat 表、手機「今日監控紀錄」一則
  try { const L = latOf(d, logs, pcb.signals, pcb.lat); if (L.rows.length) { await hub.kvPut("lat:" + d, L); out.lat = L.rows.length;
      if (env.DB) { const DB = env.DB, P = (q, ...a) => DB.prepare(q).bind(...a);
        await DB.prepare("CREATE TABLE IF NOT EXISTS lat (d TEXT, t TEXT, code TEXT, rs TEXT, ok INTEGER, bar_eng REAL, eng_cloud REAL, eng_pc REAL, pc_sent REAL, sent_fill REAL, bar_fill REAL)").run();
        const st = [P("DELETE FROM lat WHERE d = ?", d)];
        for (const r of L.rows) st.push(P("INSERT INTO lat VALUES (?,?,?,?,?,?,?,?,?,?,?)", d, r.t, r.code, r.rs, r.ok ? 1 : 0, r.bar_eng, r.eng_cloud, r.eng_pc, r.pc_sent, r.sent_fill, r.bar_fill));
        for (let i = 0; i < st.length; i += 90) await DB.batch(st.slice(i, i + 90)); }
      if (L.text) try { await hub.logAdd(d, `log:${d}:14:05:yt|latency`, { t: "14:05", title: "⏱ 今日延遲", body: L.text + " · 元大中繼", kind: "pc" }, ""); } catch (e) {} } }
  catch (e) { out.lat = "失敗 " + String(e).slice(0, 120); }
  out.done = true; await hub.kvPut("arch:" + d, out);
  return out;
}

async function pushTier(env, s) {
  if (s.k && isFamKey(s.k)) return "";   // 2026-11-21 夥伴推播:夥伴金鑰只收自己的(?ppush),不收名揚四海的訊號
  if (s.k) { const KI = await keyInfo(env, s.k); if (!KI || !KI.on || (KI.exp && ymdOf(twNow()) > KI.exp)) return ""; return KI.role === "owner" ? "owner" : "viewer"; }
  if (s.dv) { let first = null; try { first = await hubOf(env).kvGet("free:" + s.dv); } catch (e) {} return !first || Date.now() - +first <= 7 * 86400e3 ? "free" : ""; }
  return "";
}
// 2026-11-21 使用者「全改」(檢查 b):電腦中繼的通知鍵是 yt|…;Hub 讀回來的列只有 _k = "HH:MM:yt|…"(沒有 key 欄),原本 startsWith("yt|") 永遠不中
const isYt = x => /(^|:)yt\|/.test(String((x && (x._k || x.key)) || ""));
const pushCanSee = (tier, x) => !!tier && !!x && (tier === "owner" ? (x.kind !== "sys" && x.kind !== "warn" && !/·\s*未進場/.test(String(x.body || "")))   // 2026-11-17 15:00 使用者「只有交易成功後 再顯示通知」:中繼沒進場的訊號(未進場:原因)不推給自己
  : PUSH_KINDS.has(x.kind) && !REAL_RE.test(String(x.body || "")) && !isYt(x) && !/·\s*未進場/.test(String(x.body || "")));   // 2026-12-02 13:28 使用者「改」:中繼沒進場那筆也不推給看盤版(進場、出場都不推)
/* 2026-12-04 使用者「先1,2 然後再來做FCM」(12:20 預掛、12:22 才通知 = 手機鎖屏 / 省電時 WebSocket 被睡掉):
   Android App 的 Google 推播(FCM HTTP v1,高優先 → 鎖屏也立刻叫醒)。服務帳戶金鑰在 Cloudflare 密碼 FCM_SA(JSON,不進 GitHub);
   OAuth 存取憑證約 1 小時,這個 Worker 實例記住、快到期才換(不多打 Google)。推播帶 v(通知版本)+ 這則的標題 / 內容 / 類別:
   手機背景監控在跑 → 用 v 去讀(和 WebSocket 同一條路、雲端同版本快取);沒在跑 → 直接用標題 / 內容跳。誰收得到什麼和 iPhone 推播同一套(pushCanSee) */
async function fcmAuth(env) {
  const c = MC.get("fcmTok"); if (c && c.exp > Date.now() + 120e3) return c;
  const sa = JSON.parse(env.FCM_SA), now = Math.floor(Date.now() / 1000);
  const pem = String(sa.private_key || "").replace(/-----[^-]+-----/g, "").replace(/\s+/g, "");
  const der = Uint8Array.from(atob(pem), ch => ch.charCodeAt(0));
  const key = await crypto.subtle.importKey("pkcs8", der, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["sign"]);
  const unsigned = b64uStr(JSON.stringify({ alg: "RS256", typ: "JWT" })) + "." + b64uStr(JSON.stringify({ iss: sa.client_email, scope: "https://www.googleapis.com/auth/firebase.messaging", aud: "https://oauth2.googleapis.com/token", iat: now, exp: now + 3600 }));
  const sig = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", key, new TextEncoder().encode(unsigned));
  const r = await fetch("https://oauth2.googleapis.com/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: "grant_type=" + encodeURIComponent("urn:ietf:params:oauth:grant-type:jwt-bearer") + "&assertion=" + unsigned + "." + b64u(sig) });
  const j = await r.json(); if (!j.access_token) throw new Error("FCM OAuth " + r.status + " " + JSON.stringify(j).slice(0, 120));
  const o = { tok: j.access_token, pid: sa.project_id, exp: Date.now() + (+j.expires_in || 3600) * 1000 }; MC.set("fcmTok", o); return o;
}
async function fcmFanout(env, item) {
  if (!env.FCM_SA) return;
  let subs = []; try { subs = await hubOf(env).fcmSubs(); } catch (e) { return; }
  if (!subs.length) return;
  let A; try { A = await fcmAuth(env); } catch (e) { console.log("FCM " + String(e && e.message || e).slice(0, 160)); return; }
  // 2026-12-04 使用者「都有 但第二支比較慢」:原本一支一支照順序送(後面的多等前面幾支的時間)→ 先算好每支能不能看,再同時送
  const tiers = new Map(), jobs = [];
  for (const s of subs.slice().reverse()) {
    if (jobs.length >= 40) break;
    try { if (!tiers.has(s.k)) tiers.set(s.k, await pushTier(env, { k: s.k })); } catch (e) { continue; }
    const tier = tiers.get(s.k); if (!pushCanSee(tier, item)) continue;
    const x = tier === "owner" ? item : unSkip(item);
    const data = { v: String(item.v || ""), title: String(x.title || "").slice(0, 200), body: String(x.body || "").slice(0, 500), kind: String(x.kind || "").slice(0, 10) };
    jobs.push((async () => { try {
      const r = await fetch(`https://fcm.googleapis.com/v1/projects/${A.pid}/messages:send`, { method: "POST", headers: { Authorization: "Bearer " + A.tok, "Content-Type": "application/json" },
        body: JSON.stringify({ message: { token: s.tok, data, android: { priority: "HIGH", ttl: "120s" } } }) });
      if (r.status === 404 || (r.status === 400 && /UNREGISTERED|registration token is not a valid/i.test(await r.text()))) await hubOf(env).fcmSubDel(s.id);
      else if (r.status === 401) MC.delete("fcmTok");
    } catch (e) {} })());
  }
  await Promise.all(jobs);
}
// 2026-12-04 推播開通確認:每支手機只送一次「✅ 推播已開通」(沒送過的才送,送完記 hi),證明 雲端 → Google → 手機 整條路通
async function fcmHello(env) {
  if (!env.FCM_SA) return { n: 0, sent: 0, err: "沒有 FCM_SA" };
  const hub = hubOf(env), subs = await hub.fcmSubs(), todo = subs.filter(x => !x.hi);
  if (!todo.length) return { n: subs.length, sent: 0 };
  const A = await fcmAuth(env); let sent = 0; const res = [];
  for (const s of todo.slice(0, 20)) {
    const r = await fetch(`https://fcm.googleapis.com/v1/projects/${A.pid}/messages:send`, { method: "POST", headers: { Authorization: "Bearer " + A.tok, "Content-Type": "application/json" },
      body: JSON.stringify({ message: { token: s.tok, data: { v: "", title: "✅ 名揚四海 推播已開通", body: "這支手機鎖屏 / 省電時也會即時收到訊號通知", kind: "" }, android: { priority: "HIGH", ttl: "600s" } } }) });
    res.push(r.status); if (r.ok) { sent++; s.hi = Date.now(); }
  }
  for (const s of todo) if (s.hi) await hub.fcmSubPut(s);
  return { n: subs.length, sent, st: res };
}
async function pushFanout(env, item) {
  try { await fcmFanout(env, item); } catch (e) {}   // 2026-12-04 Android(FCM)先推:自己的三支手機最要緊
  let subs = []; try { subs = await hubOf(env).pushSubs(); } catch (e) { return; }
  // 2026-11-21 使用者「全改」(檢查 W1):原本推「最舊的 40 筆」,外人灌訂閱就把真的手機擠掉 → 有鑰匙的先(新到舊),再來免費的(新到舊);看不到這則的不算進 40 支
  const ord = [...subs.filter(s => s.k).reverse(), ...subs.filter(s => !s.k).reverse()];
  let sent = 0, checks = 0;
  // 2026-11-21 使用者「全改」(檢查 f):原本每則訊號最多把 500 筆訂閱都查一次權限(pushTier 會讀 KV / Hub = 子請求)→ 最多只查 100 筆,湊滿 40 支能推的就停
  for (const s of ord) {
    if (sent >= 40 || checks >= 100) break;   // 一則訊號最多推 40 支(免費方案一次最多 50 個子請求)、最多查 100 筆權限
    checks++;
    try { const tier = await pushTier(env, s); if (!pushCanSee(tier, item)) continue; sent++;
      const r = await fetch(s.endpoint, { method: "POST", headers: { Authorization: await vapidAuth(env, s.endpoint), TTL: "3600", Urgency: "high" } });
      if (r.status === 404 || r.status === 410) await hubOf(env).pushSubDel(s.id); } catch (e) {}
  }
}
/* 2026-11-21 自動當沖夥伴版 使用者「蘋果如果可以推播也需要」→「改」:夥伴看盤 iPhone 網頁版(加入主畫面)的背景推播。
   夥伴的交易程式每分鐘 ?pcbk=put 備份部位 / 成交 → 這裡和上一次比:新進場、新平倉、浮贏 / 浮輸每跨 1 萬(和 Android 夥伴看盤同一套)
   → 存 ppq:<名字>(最近 20 則)→ 送「空的」推播給這位夥伴訂閱的 iPhone(ppsubs:<名字>,最多 3 支);手機的 /partner/sw.js 再問 ?ppush=last 拿內容。
   只推給這位夥伴自己,看不到別人的;和名揚四海的推播(pushsubs)分開 */
const PFEE = 0.001425 * 0.25, PTAX = 0.0015;
const pNet = (lg, ent, ex, q) => { const d = lg ? 1 : -1, a = ent * q * 1000, b = ex * q * 1000, buy = d > 0 ? a : b, sell = d > 0 ? b : a, f = x => Math.max(20, Math.floor(x * PFEE + 1e-6));
  return Math.round((ex - ent) * d * q * 1000 - f(buy) - f(sell) - Math.floor(sell * PTAX + 1e-6)); };
const pFmt = n => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(Math.round(n)).toLocaleString("en-US");
const pHms = x => { const s = String(x || ""), m = s.match(/(\d{1,2}):(\d{2})(?::(\d{2}))?/); if (!m) return "";   // 2026-11-24 元大「下午 01:05:02」→「13:05:02」
  let h = +m[1]; if (/下午|PM/i.test(s) && h < 12) h += 12; if (/上午|AM/i.test(s) && h === 12) h = 0; return `${String(h).padStart(2, "0")}:${m[2]}:${m[3] || "00"}`; };
// 2026-11-26 13:45 使用者「再看看 有什麼疏漏」:舊版中繼用 12 小時制時間(下午 01:20)排序配對 → 做空被配成做多(台玻 / 聯電)。
//   中繼已改,但已存下 / 已推上來的明細還是錯的 → 看到 12 小時制時間就把每一趟拆回成交、照真正先後重新先進先出配一次(整檔總淨額不變)
function legsFix(legs) {
  try {
    if (!Array.isArray(legs) || !legs.some(g => g && /上午|下午|AM|PM/i.test(String(g.t || "") + String(g.t0 || "")))) return legs;
    const sec = v => { const h = pHms(v); if (!h) return -1; const [a, b, c] = h.split(":").map(Number); return a * 3600 + b * 60 + c; };
    const by = new Map(); for (const g of legs) if (g && +g.lots > 0) { if (!by.has(g.code)) by.set(g.code, []); by.get(g.code).push(g); }
    const out = [];
    for (const [, gs] of by) {
      const fm = new Map(), put = (bs, px, t, q) => { const k = bs + "|" + px + "|" + t; const f = fm.get(k); if (f) f.q += q; else fm.set(k, { bs, px: +px, t, q }); };
      for (const g of gs) { const L = g.dir === "做多"; put(L ? "B" : "S", g.ent, g.t0, +g.lots); put(L ? "S" : "B", g.ex, g.t, +g.lots); }
      const fills = [...fm.values()].sort((a, b) => sec(a.t) - sec(b.t));
      for (const f of fills) { const amt = f.px * f.q * 1000; f.cost = Math.max(20, Math.floor(amt * 0.001425 * 0.25 + 1e-6)) + (f.bs === "S" ? Math.floor(amt * 0.0015 + 1e-6) : 0); f.left = f.q; }
      const q = [], nl = [];
      for (const f of fills) while (f.left > 0) {
        if (!q.length || q[0].bs === f.bs) { q.push(f); break; }
        const h = q[0], n = Math.min(h.left, f.left), L = h.bs === "B";
        const gross = Math.round((f.px - h.px) * n * 1000 * (L ? 1 : -1)), cost = Math.round(h.cost * n / h.q + f.cost * n / f.q);
        nl.push(Object.assign({}, gs[0], { dir: L ? "做多" : "做空", ent: h.px, ex: f.px, lots: n, t0: pHms(h.t) || String(h.t || ""), t: pHms(f.t) || String(f.t || ""), gross, fee: cost, tax: 0, net: gross - cost }));
        h.left -= n; f.left -= n; if (h.left <= 0) q.shift();
      }
      const tot0 = gs.reduce((a, g) => a + (+g.gross || 0) - (+g.net || 0), 0), tot1 = nl.reduce((a, g) => a + g.fee, 0);
      if (nl.length && fills.every(f => f.left <= 0)) { const z = nl[nl.length - 1]; z.fee += tot0 - tot1; z.net = z.gross - z.fee; }
      out.push(...nl);
    }
    return out.sort((a, b) => sec(b.t) - sec(a.t));
  } catch (e) { return legs; }
}
// 2026-11-26 13:49 使用者「改」:以前存進 D1 trades 的明細也是 12 小時制錯配 → 一次性就地重新配對(只動 trades 表;R2 原始檔、AI 檢討不動,不重跑 AI)
//   做完記 Hub fix:legs12,之後不再做;沒有 12 小時制時間的日子不碰
async function d1LegsFix(env) {
  const hub = hubOf(env); let st = null; try { st = await hub.kvGet("fix:legs12"); } catch (e) { return; }
  if (st && st.done) return st;
  const DB = env.DB, out = { done: false, days: [], at: new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 19) };
  let ds = []; try { ds = ((await DB.prepare("SELECT DISTINCT d FROM trades WHERE t LIKE '%午%' OR t0 LIKE '%午%' OR t LIKE '%M %' OR t0 LIKE '%M %'").all()).results || []).map(r => r.d); }
  catch (e) { out.err = String(e).slice(0, 160); out.done = /no such table/i.test(String(e)); await hub.kvPut("fix:legs12", out); return out; }
  for (const d of ds) {
    const rows = (await DB.prepare("SELECT * FROM trades WHERE d = ?").bind(d).all()).results || [];
    const fixed = legsFix(rows.map(r => ({ code: r.code, name: r.name, dir: r.dir, t0: r.t0, t: r.t, ent: +r.ent, ex: +r.ex, lots: +r.lots, gross: +r.gross, fee: +r.fee, tax: +r.tax, net: +r.net })));
    if (!Array.isArray(fixed) || fixed === rows || !fixed.length) continue;
    const n0 = rows.reduce((a, r) => a + (+r.net || 0), 0), n1 = fixed.reduce((a, g) => a + (+g.net || 0), 0);
    if (Math.abs(n0 - n1) > 2) { out.days.push({ d, skip: `總淨額對不上 ${n0}→${n1}` }); continue; }   // 有沒配完的(留倉)就不動,寧可不改
    const P = (q, ...a) => DB.prepare(q).bind(...a), stt = [P("DELETE FROM trades WHERE d = ?", d)];
    for (const g of fixed) stt.push(P("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", d, String(g.code || ""), String(g.name || ""), String(g.dir || ""), String(g.t0 || ""), String(g.t || ""), +g.ent || 0, +g.ex || 0, +g.lots || 0, +g.gross || 0, +g.fee || 0, +g.tax || 0, +g.net || 0));
    await DB.batch(stt); out.days.push({ d, n: rows.length + "→" + fixed.length, net: n1 });
  }
  out.done = true; await hub.kvPut("fix:legs12", out); console.log("D1 明細重新配對 " + JSON.stringify(out)); return out;
}
const pLegs = v => { if (!v || typeof v !== "object") return [];
  const L = Array.isArray(v.legs) && (v.legs.length || !(v.rows || []).some(r => r.lots > 0)) ? legsFix(v.legs) : null;
  if (L) return L.filter(r => +r.lots > 0).map(r => ({ nm: r.name || r.code, code: String(r.code), lg: r.dir === "做多", ent: +r.ent, ex: +r.ex, q: +r.lots, p: Math.round(+r.net || 0), t: pHms(r.t) }));
  return (v.rows || []).filter(r => +r.lots > 0).map(r => { const lg = r.dir === "做多"; return { nm: r.name || r.code, code: String(r.code), lg, ent: lg ? +r.buy : +r.sell, ex: lg ? +r.sell : +r.buy, q: +r.lots, p: Math.round(+r.net || 0), t: "" }; }); };
async function famPush(env, a, d, items) {
  const hub = hubOf(env); let subs = null; try { subs = await hub.kvGet("ppsubs:" + a); } catch (e) { return; }
  if (!Array.isArray(subs) || !subs.length) return;   // 這位夥伴沒有 iPhone 訂閱:什麼都不做
  const sk = `ppst:${a}:${d}`; let st = null; try { st = await hub.kvGet(sk); } catch (e) {}
  st = st && typeof st === "object" ? st : { pos: null, legs: null, hi: 0, lo: 0 };
  const out = [], names = (items.info && items.info.names) || {};
  if (Array.isArray(items.pos)) {
    const list = items.pos.filter(p => p && +p.qty > 0 && +p.entry > 0 && (!p.state || p.state === "持倉中" || p.state === "平倉中"));
    if (Array.isArray(st.pos)) for (const p of list) if (!st.pos.includes(String(p.code))) {
      const lg = +p.dir > 0; out.push({ title: `進場 ${names[p.code] || ""} ${p.code} ${lg ? "做多" : "做空"} ${+p.qty}張`.replace("  ", " "), body: `${String(p.t0 || "").slice(0, 8)} ${+p.entry}`.trim(), key: "in" + p.code + (p.t0 || "") }); }
    st.pos = list.map(p => String(p.code));
    if (list.length && mktNow()) {   // 浮贏 / 浮輸:用證交所即時價算帳面(和看盤畫面同一套扣手續費 / 稅)
      try { const ms = await misFetch(list.flatMap(p => [{ mkt: "tse", code: String(p.code) }, { mkt: "otc", code: String(p.code) }]), 1), z = {};
        for (const m of ms) { let v = parseFloat(m.z); if (!isFinite(v) && m.trade) v = parseFloat(m.trade.z); if (!isFinite(v)) v = parseFloat(m.pz); if (m.c && isFinite(v) && v > 0) z[m.c] = v; }
        if (list.every(p => z[String(p.code)])) {
          const fl = list.reduce((s0, p) => s0 + pNet(+p.dir > 0, +p.entry, z[String(p.code)], +p.qty), 0), lv = Math.max(-5, Math.min(5, Math.trunc(fl / 10000)));
          if (lv > (st.hi || 0)) { st.hi = lv; out.push({ title: `🎉 當沖浮贏 ${lv} 萬`, body: `持倉 ${list.length} 檔帳面 ${pFmt(fl)}`, key: "win" + lv }); }
          if (lv < (st.lo || 0)) { st.lo = lv; out.push({ title: `${"⚠".repeat(Math.min(3, -lv))} 當沖浮輸 ${-lv} 萬`, body: `持倉 ${list.length} 檔帳面 ${pFmt(fl)}`, key: "lv" + (-lv) }); }
        } } catch (e) {}
    }
  }
  if (items.fills) {
    const legs = pLegs(items.fills), id = r => [r.code, r.t, r.ent, r.ex, r.q, r.lg ? 1 : 0].join("|");
    // 2026-11-26 明細重新配對(legsFix)後每一趟的編號會變 → 舊的平倉不要再推一次:出場時間超過 20 分鐘前的只記下、不推
    const nowS = (() => { const z = new Date(Date.now() + 8 * 3600e3); return z.getUTCHours() * 3600 + z.getUTCMinutes() * 60 + z.getUTCSeconds(); })();
    const fresh = r => { const h = r.t ? r.t.split(":").map(Number) : null; return !h || h.length < 2 || nowS - (h[0] * 3600 + h[1] * 60 + (h[2] || 0)) <= 1200; };
    if (Array.isArray(st.legs)) for (const r of legs) if (!st.legs.includes(id(r)) && fresh(r))
      out.push({ title: `${r.p > 0 ? "✅" : "⚠⚠"} ${r.nm} ${r.code} 平倉 ${pFmt(r.p)}`, body: `${r.t ? r.t.slice(0, 5) + " " : ""}${r.lg ? "做多" : "做空"} ${r.q}張 ${r.ent}→${r.ex}`, key: "out" + id(r) });
    st.legs = legs.map(id).slice(-300);
  }
  try { await hub.kvPut(sk, st); } catch (e) {}
  if (!out.length) return;
  const at = Date.now(); for (const x of out.slice(0, 5)) { try { await hub.listPush("ppq:" + a, { ...x, at }, 20); } catch (e) {} }
  for (const s0 of subs.slice(-3)) { try {
    const r = await fetch(s0.endpoint, { method: "POST", headers: { Authorization: await vapidAuth(env, s0.endpoint), TTL: "3600", Urgency: "high" } });
    if (r.status === 404 || r.status === 410) { const L = (await hub.kvGet("ppsubs:" + a) || []).filter(x => x.id !== s0.id); await hub.kvPut("ppsubs:" + a, L); await hub.kvPut("ppsubid:" + s0.id, null); }
  } catch (e) {} }
}
const PWA_FILES = { "/app": "app/viewer.html", "/app/": "app/viewer.html", "/pool.js": "pool.js", "/sw.js": "app/pwa/sw.js", "/manifest.webmanifest": "app/pwa/manifest.webmanifest",
  "/icon-180.png": "app/pwa/icon-180.png", "/icon-192.png": "app/pwa/icon-192.png", "/icon-512.png": "app/pwa/icon-512.png",
  // 2026-11-15 自動當沖夥伴版「照這樣做」:夥伴看盤網址版 /partner/(iPhone / iPad / 電腦用;Android 也可用,或裝 APK)。和名揚四海的 /app 分開,只新增不改
  "/partner": "partner_app/mine.html", "/partner/": "partner_app/mine.html", "/partner/manifest.webmanifest": "partner_app/pwa/manifest.webmanifest", "/partner/sw.js": "partner_app/pwa/sw.js",
  "/partner/icon-180.png": "partner_app/pwa/icon-180.png", "/partner/icon-192.png": "partner_app/pwa/icon-192.png", "/partner/icon-512.png": "partner_app/pwa/icon-512.png", "/partner/icon-maskable-512.png": "partner_app/pwa/icon-maskable-512.png",
  "/partner/app.apk": "partner_app/apk/PartnerViewer.apk", "/partner/get": "partner_app/pwa/get.html",
  // 2026-11-15 使用者「做成一個app 我在這修改 雲端改版 手機自動改版」:夥伴加入 App 每次打開讀這裡(= main 的 partner_app/join/index.html),改畫面不用改版
  "/partner/join": "partner_app/join/index.html", "/partner/join/": "partner_app/join/index.html", "/partner/join/manifest.webmanifest": "partner_app/join/pwa/manifest.webmanifest",
  "/partner/join/icon-180.png": "partner_app/join/pwa/icon-180.png", "/partner/join/icon-192.png": "partner_app/join/pwa/icon-192.png", "/partner/join/icon-512.png": "partner_app/join/pwa/icon-512.png", "/partner/join/icon-maskable-512.png": "partner_app/join/pwa/icon-maskable-512.png",
  "/partner/join/app.apk": "partner_app/join_apk/PartnerJoin.apk" };   // /partner/get:安卓 / 蘋果共用下載頁(自己判斷手機種類)   // 2026-11-15 使用者「Apk 下載qr code呢」:掃 QR 直接下載夥伴看盤 APK(永遠是最新版)

// 2026-11-02 11:10 KV 每日讀取額度(10 萬次)用完 → 所有鑰匙被判無效、手機問不到電腦(使用者「怎麼一直出現這個輸入金鑰的畫面」「趕快接通元大」)。
//   1) 常讀的值(鑰匙、通道網址、主導機設定)在這個執行個體記憶體裡留幾分鐘,不再每個請求都讀 KV(手機報價每幾秒一次,這是用完額度的主因)
//   2) 讀到就備份到 Hub(Durable Object,和 KV 額度分開);KV 讀不到時改讀 Hub 的備份
//   3) 還是沒有(額度用完前沒備份到的鑰匙):用 KV list(另一個額度)確認鑰匙存在;使用者的手機鑰匙(含 5861 或結尾在 EMER_OWN)當 owner,其他當 viewer;不寫回 KV
const MC = globalThis.__mc || (globalThis.__mc = new Map());
const EMER_OWN = ["d2a2"];
const EMER_QURL = null;   // 2026-11-11 22:42 使用者「全改」:拿掉寫死的 11/02 舊通道(網址可能已換人用,KV 讀不到時會把電腦金鑰送過去);KV 讀不到改用 Hub 備份(kvGetC)   // 原 "https://refined-civilian-ones-prozac.trycloudflare.com"
async function kvGetC(env, key, ttlMs) {
  const c = MC.get(key); if (c && Date.now() - c.at < ttlMs) return c.v;
  let v;
  try { v = await env.LOGS.get(key); }
  catch (e) {
    globalThis.__kvDown = Date.now();
    try { v = env.HUB ? await hubOf(env).kvGet("m:" + key) : null; } catch (e2) { v = null; }
    if (v == null && c) v = c.v;
    MC.set(key, { v, at: Date.now() - ttlMs + 60000 });   // 1 分鐘後再試 KV
    return v;
  }
  if (env.HUB && v != null && (!c || c.v !== v)) { try { await hubOf(env).kvPut("m:" + key, v); } catch (e) {} }
  MC.set(key, { v, at: Date.now() });
  return v;
}
// 2026-11-02 KV 用量計數:每個執行個體記在記憶體,滿 50 次或 2 分鐘才寫一次 Hub(一天幾百次 Hub 請求,不吃 KV)
function kvCounted(env, ctx) {
  if (!env || !env.LOGS || env.__kvc) return env;
  const C = globalThis.__kvcnt || (globalThis.__kvcnt = { get: 0, list: 0, put: 0, del: 0, n: 0, at: Date.now() });
  const bump = k => { C[k]++; C.n++;
    if ((C.n >= 50 || Date.now() - C.at > 120e3) && env.HUB) { const d = { get: C.get, list: C.list, put: C.put, del: C.del }; C.get = C.list = C.put = C.del = C.n = 0; C.at = Date.now();
      const p = hubOf(env).kvInc("kvcount:" + ymdOf(twNow()), d).catch(() => {}); if (ctx && ctx.waitUntil) ctx.waitUntil(p); } };
  const L = env.LOGS, W = {
    get: (...a) => { bump("get"); return L.get(...a); }, getWithMetadata: (...a) => { bump("get"); return L.getWithMetadata(...a); },
    list: (...a) => { bump("list"); return L.list(...a); }, put: (...a) => { bump("put"); return L.put(...a); }, delete: (...a) => { bump("del"); return L.delete(...a); } };
  return Object.assign(Object.create(env), { LOGS: W, __kvc: true });
}
// 2026-11-12 15:10 請求計數(使用者「進程式 太慢 看 bug」→ 每天 10 萬次請求額度用完 → 「改」):
//   每種請求(誰 | 哪個接口)在這個執行個體記憶體累加,滿 300 次或 2 分鐘才寫一次 Hub(一天幾百次 Hub 請求,不吃 KV);日界照台灣日期(額度是 UTC 日界 = 台灣 08:00)
function reqCount(env, ctx, request, url) {
  try {
    const C = globalThis.__reqcnt || (globalThis.__reqcnt = { m: {}, n: 0, at: Date.now() });
    const sp = url.searchParams, who = request.headers.get("X-Push-Key") ? "pc" : sp.get("k") ? "key" : sp.get("dv") ? "free" : "none";
    let ep = url.pathname !== "/" ? url.pathname.split("/").slice(0, 2).join("/") : ([...sp.keys()].find(k => !["k", "dv", "_", "d", "mkt", "t"].includes(k)) || "(root)");
    if (ep === "gh") ep = "gh:" + String(sp.get("path") || "").replace(/^\/+/, "").split("/").slice(0, 2).join("/").replace(/\d{4}-\d\d-\d\d.*$/, "*").slice(0, 40);
    else if (sp.get(ep) && sp.get(ep).length <= 12 && !/^\d/.test(sp.get(ep))) ep += "=" + sp.get(ep);
    const key = who + "|" + ep; C.m[key] = (C.m[key] || 0) + 1; C.n++; globalThis.__ep = ep;
    const big = (globalThis.__guard && globalThis.__guard.v) >= 1;   // 2026-12-04 省用以上:統計少寫 Hub(滿 3000 次或 15 分鐘)
    // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:平常也從「滿 300 次或 2 分鐘」改成「滿 1000 次或 5 分鐘」才寫一次 Hub(只是 ?usage=get 的統計晚幾分鐘入帳,不影響任何回應;
    //   請求少的執行個體原本幾乎每個請求都超過 2 分鐘 → 每個請求都多一個 Hub 寫入)
    if ((C.n >= (big ? 3000 : 1000) || Date.now() - C.at > (big ? 900e3 : 300e3)) && env.HUB) { const d = C.m; C.m = {}; C.n = 0; C.at = Date.now();
      const p = hubOf(env).kvInc("reqcount:" + ymdOf(twNow()), d).catch(() => {}); if (ctx && ctx.waitUntil) ctx.waitUntil(p); }
  } catch (e) {}
}
const kvDown = () => globalThis.__kvDown && Date.now() - globalThis.__kvDown < 10 * 60000;
const SEENW = new Map();
// 2026-11-21 使用者「全改」(檢查 W4):不用鑰匙的公開轉送(?twidx / ?taifex / ?codes)每個 IP 限次數(這個執行個體的記憶體,不吃 Hub / KV)
const IPRL = new Map();
function ipLimit(name, ip, max, winMs) { const k = name + "|" + ip, now = Date.now(); let q = IPRL.get(k); if (!q || now - q.t > winMs) q = { t: now, n: 0 }; q.n++; IPRL.set(k, q); if (IPRL.size > 5000) IPRL.clear(); return q.n <= max; }
// 2026-11-21 使用者「全改」(檢查 a):pbug 和 bug=put 共用「看起來像鑰匙的字串先遮掉」(夥伴鑰匙 fa11…、16~64 碼十六進位、k= / dv= / key= / pass= / pwd= 的值)
// 2026-11-21 使用者「改 A」(A3):原本直接對整段原始文字套規則 → 「16~64 碼十六進位」把純數字也吃掉(0.6666666666666666、16 位數時間戳變 [鑰匙]),
//   k= 規則又會吃掉巢狀 JSON 字串裡 \" 前面的反斜線 → 存下來的 bug 紀錄不是合法 JSON、數字也壞了。改成:
//   scrubText:只遮「真的像鑰匙」的:夥伴鑰匙 fa11…;20~64 碼十六進位而且同時有 a-f 字母和數字(本專案鑰匙 = 24 碼十六進位;純數字 / 純字母不算);
//     github_pat_ / ghp_ 等 GitHub 權杖;Bearer 後面的權杖;X-Push-Key 的值;k= / dv= / key= / pass= / pwd= / token= 的值(遇到引號、反斜線、&、空白就停)
//   scrubKeys:整段是 JSON → 解析後只遮「字串值」(欄位名稱不動;pass / pwd / password / token / secret / authorization / x-push-key 欄位的值整個遮),再轉回 JSON(一定是合法 JSON);
//     不是 JSON → 用 scrubText 保守地遮文字。pbug 照舊對每個欄位值用 scrubText
const scrubText = t => String(t == null ? "" : t)
  .replace(/fa11[0-9a-f]{6,}/gi, "[鑰匙]")
  .replace(/(?<![0-9a-z])(?=[0-9a-f]*[a-f])(?=[0-9a-f]*[0-9])[0-9a-f]{20,64}(?![0-9a-z])/gi, "[鑰匙]")
  .replace(/\b(github_pat_|gh[pousr]_)[A-Za-z0-9_]{20,}/g, "$1[鑰匙]")
  .replace(/\b(Bearer\s+)[A-Za-z0-9._~+\/=-]{16,}/gi, "$1[鑰匙]")
  .replace(/(X-Push-Key["']?\s*[:=]\s*["']?)[^\s"'\\,&;}]+/gi, "$1*")
  .replace(/((?:^|[?&\s;,(])(k|dv|key|pass|pwd|token)=)[^&\s"'\\<>#]+/gi, "$1*");
const SCRUB_FIELD = /^(pass|pwd|password|token|secret|authorization|x-push-key)$/i;
function scrubVal(v) {
  if (typeof v === "string") return scrubText(v);
  if (!v || typeof v !== "object") return v;
  if (Array.isArray(v)) return v.map(scrubVal);
  const o = Object.create(null);   // 沒有原型:欄位名稱是 "__proto__" 也照樣當一般欄位存回去
  for (const [k, x] of Object.entries(v)) o[k] = SCRUB_FIELD.test(k) && typeof x === "string" && x ? "*" : scrubVal(x);
  return o;
}
const scrubKeys = t => { const s = String(t == null ? "" : t); let j; try { j = JSON.parse(s); } catch (e) { return scrubText(s); }
  try { return JSON.stringify(scrubVal(j)); } catch (e) { return scrubText(s); } };   // 巢狀太深(堆疊不夠)→ 退回文字版
const BUGIP = new Map();   // 2026-11-03 抓 bug 上傳不要鑰匙後,每個 IP 每分鐘最多 6 次   // 2026-11-03 鑰匙「最後使用時間」這個執行個體上次試著寫 KV 的時間
// 2026-11-03 20:10 使用者「改」(KV 寫入一天上限 1,000 次,上午爆到 1.6 萬):鑰匙的「綁定手機 / 最後使用時間」改存 Hub(Durable Object,一天 10 萬筆寫入),KV 只留鑰匙本身的設定。
//   讀:每個執行個體每把鑰匙 5 分鐘讀一次 Hub;寫:第一次綁手機馬上寫,最後使用時間每個執行個體每把鑰匙一小時最多一次。舊的 KV 裡已有的 dev 照樣認(Hub 沒有時)
async function ksGet(env, k, fresh) { const c = MC.get("ks:" + k); if (!fresh && c && Date.now() - c.at < (c.v && c.v.dev ? 86400e3 : 60e3)) return c.v;   /* 20:38 使用者「這一天一次就可以了吧」:已綁定的一天讀一次;還沒綁定的 1 分鐘(別台剛綁好要很快知道,不然第二支手機會趁空綁上) */ let v = null; try { v = env.HUB ? await hubOf(env).kvGet("ks:" + k) : null; } catch (e) { if (c) return c.v; return { err: 1 }; } MC.set("ks:" + k, { v, at: Date.now() }); return v; }   // 讀 Hub 失敗 → {err}:不改綁定、也不寫新綁定(安全:不會因為 Hub 讀不到就讓第二支手機綁上)
async function ksPut(env, k, o) { if (!env.HUB) return; await hubOf(env).kvPut("ks:" + k, o); MC.set("ks:" + k, { v: o, at: Date.now() }); }
async function keyInfo(env, k) {
  if (!env || !env.LOGS || !KEY_RE.test(k || "")) return null;
  const v = await kvGetC(env, "key:" + k, 300000);
  // 2026-11-03 使用者「主導鑰匙 失效 主導機變成看盤機效果」:KV 恢復後改讀鑰匙真正的設定,含 5861 的那把在 KV 裡不是 owner(昨天全靠緊急模式才當 owner)。
  //   使用者定的規則是「金鑰裡面有5861的為主導機」→ 含 5861 的鑰匙一律當 owner(新建的鑰匙不會含 5861,見 newKey)
  if (v) { let r; try { r = JSON.parse(v); } catch (e) { return null; } if (k.includes("5861") && r && r.role !== "owner") r.role = "owner";
    try { const s2 = await ksGet(env, k); if (s2 && s2.err && r) r.ksErr = 1; else if (s2 && r){ if ("dev" in s2){ if (s2.dev) r.dev = s2.dev; else delete r.dev; } if (s2.seen && !(r.seen > s2.seen)) r.seen = s2.seen; } } catch (e) {}
    return r; }
  if (!kvDown()) return null;
  const ek = "ex:" + k; let ex = MC.get(ek);
  if (!ex || Date.now() - ex.at > (ex.v ? 3600e3 : 30e3)) {   // 2026-11-02 14:54 剛建的鑰匙 KV list 要幾十秒才看得到 → 「沒有這把」只記 30 秒(原本 1 小時,新鑰匙一直被說無效)
  let has = false; try { const r = await env.LOGS.list({ prefix: "key:" + k, limit: 5 }); has = r.keys.some(x => x.name === "key:" + k); } catch (e) {} ex = { v: has, at: Date.now() }; MC.set(ek, ex); }
  if (!ex.v) return null;
  // 2026-11-21 使用者「全改」(檢查 S2):拿掉「主程式才會問的端點認出來就當 owner」(emo:,2026-11-02 11:35):看盤 / 外人的鑰匙只要在緊急模式問一次 ?cap=get 就永久變 owner(寫進 Hub),
  //   還能管鑰匙、讀部位 / 私人庫 / D1 / R2。現在緊急模式(KV 和 Hub 備份都讀不到這把的設定)只有使用者定的規則當 owner:含 5861 或結尾在 EMER_OWN;其他一律看盤(viewer)。
  //   停用 / 到期:KV 讀不到時 kvGetC 會改讀 Hub 備份(m:key:…,有 on / exp),走到這裡表示兩邊都沒有,只能靠 KV list 確認鑰匙存在
  const own = !isFamKey(k) && (k.includes("5861") || EMER_OWN.some(s => k.endsWith(s)));   // 2026-11-15 家人鑰匙永遠不會變 owner
  return { role: own ? "owner" : "viewer", on: true, name: "緊急(KV 額度用完)", emer: true, emoP: false };
}
function newKey(pre) {   // 2026-11-03 新鑰匙不會剛好含 5861(含 5861 = 主導機)或結尾是緊急模式的 owner 尾碼
  for (;;) { const a = new Uint8Array(12); crypto.getRandomValues(a); const k = (pre || "") + [...a].map(b => b.toString(16).padStart(2, "0")).join("").slice((pre || "").length);
    if (!k.includes("5861") && !EMER_OWN.some(x => k.endsWith(x)) && (pre ? true : !k.startsWith(FAM_PRE))) return k; }
}
/* 2026-11-15 12:05 使用者「目前有一台電腦版兩台手機跟一個平板 這些都可以看到所有人的 再來發布的金鑰 就是自己只能看到自己的」:
   家人鑰匙 = 開頭 fa11(一看就知道,雲端資料庫故障的緊急模式也不會被認成 owner),記錄裡有 acct(家人名字,和中繼 bridge.env 的 ACCT_NAME 一樣);
   只看得到自己帳號的部位 / 成交 / 輸贏(?acct=);現有的 owner 鑰匙(電腦版、兩支手機、平板)看得到全部人 */
const FAM_PRE = "fa11";
const isFamKey = k => String(k || "").startsWith(FAM_PRE);
// 2026-11-21 漏洞檢查 1:夥伴名字會變成電腦資料夾 C:\Yuanta\fam\<名字> → 擋掉「.」「..」、* 和 Windows 保留名(CON、NUL、COM1…)、結尾是點
const famNameOk = n => /^[\p{L}\p{N}_-]{1,12}$/u.test(n || "") && ACCT_RE.test(n) && !/^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$/i.test(n);
const mktNow = () => { const t = twNow(), wd = t.getUTCDay(), m = t.getUTCHours() * 60 + t.getUTCMinutes(); return wd > 0 && wd < 6 && m >= 540 && m < 810; };   // 台股盤中 平日 09:00~13:29(夥伴設定 / 新增 / 移除 盤中不收)
const ACCT_RE = /^[^\s|:\/\\?#&<>"']{1,12}$/;
// 2026-11-22 使用者選 A:夥伴名字不能和家人帳號(?keys=add {acct})撞名(撞了 acfg:<名字>、pcbka:<名字> 會混在一起)。
//   比對前統一:全形半形(NFKC)、大小寫、空白都不算差別
const nameNorm = n => String(n || "").normalize("NFKC").replace(/\s+/g, "").toLowerCase();
const DUP_FAM_MSG = "這個名字已經是家人帳號,請換一個名字", DUP_PTN_MSG = "這個名字已經是夥伴,請換一個名字";
// 名冊 Hub acctreg = {fam:{正規名: 名字}, ptn:{正規名: 名字}}:fam = ?keys=add {acct} 發過的家人帳號,ptn = 夥伴加入發過看盤金鑰的名字。
//   第一次用到(還沒有名冊)掃一次 KV 的 key:*(家人鑰匙有 acct;by 是「夥伴加入」的算夥伴)補齊;KV 讀失敗就不存,下次再掃
async function acctReg(env, hub) {
  let R = null; try { R = await hub.kvGet("acctreg"); } catch (e) {}
  if (R && typeof R === "object" && R.fam && R.ptn) return R;
  R = { fam: {}, ptn: {} }; let ok = true;
  try { let cursor; do { const r = await env.LOGS.list({ prefix: "key:", cursor, limit: 1000 });
      for (const x of r.keys) { let v = null; try { v = JSON.parse((await env.LOGS.get(x.name)) || "null"); } catch (e) { ok = false; }
        if (v && v.acct && ACCT_RE.test(v.acct)) R[v.by === "夥伴加入" ? "ptn" : "fam"][nameNorm(v.acct)] = v.acct; }
      cursor = r.list_complete ? null : r.cursor; } while (cursor); } catch (e) { ok = false; }
  if (ok) { try { await hub.kvPut("acctreg", R); } catch (e) {} }
  return R;
}
async function acctRegAdd(env, hub, which, n) { try { const R = await acctReg(env, hub); R[which][nameNorm(n)] = n; await hub.kvPut("acctreg", R); } catch (e) {} }
// 家人帳號的名字(正規化):名冊 fam + 有中繼備份(accts)但不是夥伴(不在夥伴名冊 fams、也沒發過夥伴金鑰)的
async function famAcctNames(env, hub) {
  const R = await acctReg(env, hub), out = new Set(Object.keys(R.fam || {}));
  let AC = null, FS = null; try { AC = await hub.kvGet("accts"); } catch (e) {} try { FS = await hub.kvGet("fams"); } catch (e) {}
  const ptn = new Set([...Object.keys(R.ptn || {}), ...Object.keys(FS && typeof FS === "object" ? FS : {}).map(nameNorm)]);
  for (const a of Object.keys(AC && typeof AC === "object" ? AC : {})) { const k = nameNorm(a); if (!ptn.has(k)) out.add(k); }
  return out;
}

const HANDLER = {
  // ── Cloudflare Cron Trigger 到點 → 叫 GitHub 跑對應的 workflow ──
  // Workers 免費方案整個帳號只能有 5 條 Cron(樂透的 Worker 已經用掉),所以這裡只用 1 條:
  //   5,20,30,45 0,1,6,8,12 * * MON-FRI  → 每天醒來 20 次,只在下面這幾個台灣時間真的去叫 GitHub,其他時候什麼都不做
  // 2026-10-19 起 Cron 改成每分鐘(* 0-6,8,12 * * MON-FRI):台灣 09:00~13:35 每分鐘存一次雲端 1 分K 快照;原本的六個時段照舊叫 GitHub
  async scheduled(event, env, ctx) {
    try { if (await guardLvl(env) >= 3) { console.log("額度守門 3:排程不做事"); return; } } catch (e) {}   // 2026-12-04 額度守門
    env = kvCounted(env, ctx);
    const t = new Date(Date.now() + 8 * 3600e3);                      // 台灣時間
    const key = `${t.getUTCHours()}:${String(t.getUTCMinutes()).padStart(2, "0")}`;
    const SLOTS = { "8:20": "recheck", "8:45": "recheck", "9:05": "recheck", "14:30": "daily", "14:45": "taiex", "16:30": "daily", "16:45": "taiex", "20:30": "daily" };   // 2026-11-16 16:00 加 14:45 / 16:45 台指期期交所完整 1 分 K(daily 的雲端那份只補缺的分鐘)
    const what = SLOTS[key];
    if (what) { const r = await dispatch(env, what); console.log(`cron ${event.cron} 台灣 ${key} → ${what}: ${r.msg}`); }
    // 2026-11-07 15:03 改 08:30 抓一次;08:45 只在 08:30 沒抓齊時補抓(usGet 有今天完整的就不抓)
    // 2026-11-12 17:11 使用者「日本韓國 沒有更新」(14:13 請求額度用完,14:40 沒有手機來問就不會重抓)→ 13:40 / 14:40 也由排程自己抓,不靠手機
    if (key === "8:30" || key === "8:45" || key === "13:40" || key === "14:40" || key === "14:50") { try { const v = await usGet(env, false); console.log(`cron 台灣 ${key} 美股:${v ? v.us + " " + v.idx.map(x => x.name + " " + x.pct + "%").join(" ") : "抓不到"}`); } catch (e) { console.log("美股失敗 " + e); } }
    let snap = ""; try { const r = await snapshotBars(env, true, event.scheduledTime); snap = String(r || ""); if (r !== "off-hours") console.log(`cron 台灣 ${key} 分K:${r}`); } catch (e) { console.log("分K 快照失敗 " + e); }
    try { await pcWatch(env, snap); } catch (e) { console.log("電腦斷線偵測失敗 " + e); }
    // 2026-12-25 21:22 使用者「以後會經常有停開的日子 都要比照此辦理」:週一~五 09:10 和 09:11 連兩分鐘證交所回的交易日都不是今天(颱風等臨時停市)→ 記 Hub holx(只這兩分鐘讀寫,不耗額度;開盤剛開時證交所慢一點不會誤判),App 照週末顯示
    try { const wd = t.getUTCDay(), hm = t.getUTCHours() * 60 + t.getUTCMinutes(), td = ymdOf(t);
      if (wd >= 1 && wd <= 5 && snap === "holiday" && env.HUB) {
        if (hm === 9 * 60 + 10) await hubOf(env).kvPut("holp:" + td, 1);
        else if (hm === 9 * 60 + 11 && await hubOf(env).kvGet("holp:" + td)) { await kvMergeH(env, "holx", { [td]: 1 }); console.log("臨時休市 " + td); } } } catch (e) { console.log("休市記錄失敗 " + e); }
    // 2026-11-13 23:58 鐵律 ⑧ 備援 3(使用者選「1」三層備援):每分鐘記加權指數(證交所 t00)上一分鐘收盤 → Hub ixbars:<日期>;元大 / 期交所台指期都沒有時,電腦引擎 / 手機用它看方向(09:00 起)
    try { const wd = t.getUTCDay(), hm = t.getUTCHours() * 60 + t.getUTCMinutes();
      if (wd >= 1 && wd <= 5 && hm >= 9 * 60 + 1 && hm <= 13 * 60 + 31 && snap !== "holiday" && env.HUB) {
        const j = await misFresh("tse_t00.tw", 2), m = ((j && j.msgArray) || []).find(x => x && x.c === "t00" && (!x.d || x.d === ymdOf(t).replace(/-/g, ""))), z = m ? parseFloat(m.z) : NaN;   /* 2026-12-25 休市日證交所回的是前一天的加權(12/25 09:09 混進一筆)→ 日期不是今天不記 */
        if (z > 0) { const pm = hm - 1, lab = `${String(Math.floor(pm / 60)).padStart(2, "0")}:${String(pm % 60).padStart(2, "0")}`, k = "ixbars:" + ymdOf(t);
          await kvMergeH(env, k, { [lab]: z }); } } } catch (e) { console.log("加權指數記錄失敗 " + e); }   // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:原本 kvGet + kvPut 兩個 Hub 請求 → kvMerge 一個(存的內容一樣)
    try { if (env.DB && env.HUB && ["13:52", "14:20", "16:20", "20:20"].includes(key)) await d1LegsFix(env); } catch (e) { console.log("D1 明細重新配對失敗 " + e); }   // 2026-11-26 一次性(收盤後幾個時間試,做完就跳過;不每分鐘查,不耗額度)
    // 2026-11-12 21:00 使用者「都改」:交易日 14:05~14:59 做每日備份(R2 / D1 / AI 檢討),做完一次就不再做
    try { const wd = t.getUTCDay(), hm = t.getUTCHours() * 60 + t.getUTCMinutes();
      if (wd >= 1 && wd <= 5 && hm >= 14 * 60 + 5 && hm < 15 * 60 && snap !== "holiday" && env.HUB) { const r = await dailyArchive(env, ymdOf(t), false); if (!r.skip) console.log("每日備份 " + JSON.stringify(r)); } } catch (e) { console.log("每日備份失敗 " + e); }
  },

  // 2026-12-04 使用者「讓worker 額度 跟cloudeflare 額度 不可以超額」:外層包一層 —— 每個回應帶 X-Guard(手機據此放慢);
  //   等級 2(本期已用 ≥ 85%)沒鑰匙的請求(夥伴識別碼 / 公開轉送 / 無鑰匙)直接回 429,不碰 KV / Hub;中繼(X-Push-Key)、有鑰匙的手機照常
  async fetch(request, env, ctx) {
    let lv = 0; try { lv = await guardLvl(env); } catch (e) {}
    if (lv >= 2 && request.method !== "OPTIONS") {
      const u = new URL(request.url);
      if (!request.headers.get("X-Push-Key") && !request.headers.get("X-App-Key") && !u.searchParams.get("k") && !PWA_FILES[u.pathname])
        return new Response(JSON.stringify({ error: "本月 Cloudflare 額度快用完,暫停沒有鑰匙的請求", guard: lv }), { status: 429, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "X-Guard": String(lv), "Retry-After": "600" } });
    }
    const r = await HANDLER.fetchMain(request, env, ctx);
    if (!r || r.status === 101 || r.webSocket) return r;
    try { const h = new Headers(r.headers); h.set("X-Guard", String(lv)); return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h }); } catch (e) { return r; }
  },

  async fetchMain(request, env, ctx) {
    env = kvCounted(env, ctx);   // 2026-11-02 使用者「做1,2」:算每天 KV 讀 / 寫 / list 次數(?kvping 看得到)
    if (request.method === "OPTIONS") return new Response(null, { headers: CORS });

    const url = new URL(request.url);
    reqCount(env, ctx, request, url);   // 2026-11-12 15:10 使用者「改」:每天 10 萬次請求額度 14:13 用完(error 1027)→ 記每種請求各幾次,?usage=get 看
    // 2026-11-01 iPhone 網頁版 App(看盤版):/app = 看盤版網頁,加上 manifest / sw.js / 圖示(公開庫的檔,不用鑰匙;內容和 Android 看盤版一樣)
    if (request.method === "GET" && PWA_FILES[url.pathname] && env && env.GH_TOKEN) {
      const r = await ghRaw(env, PWA_FILES[url.pathname], GH_REF, 60);
      const h = new Headers(r.headers); h.set("Cache-Control", "no-cache");
      if (url.pathname === "/manifest.webmanifest" || url.pathname === "/partner/manifest.webmanifest" || url.pathname === "/partner/join/manifest.webmanifest") h.set("Content-Type", "application/manifest+json");
      if (url.pathname === "/partner" || url.pathname === "/partner/" || url.pathname === "/partner/get" || url.pathname === "/partner/join" || url.pathname === "/partner/join/") h.set("Content-Type", "text/html; charset=utf-8");   // 夥伴看盤網址版 / 夥伴加入
      if (url.pathname === "/partner/app.apk"){ h.set("Content-Type", "application/vnd.android.package-archive"); h.set("Content-Disposition", 'attachment; filename="PartnerViewer.apk"'); }   // 手機才認得是 App 安裝檔
      if (url.pathname === "/partner/join/app.apk"){ h.set("Content-Type", "application/vnd.android.package-archive"); h.set("Content-Disposition", 'attachment; filename="PartnerJoin.apk"'); }
      if (url.pathname === "/sw.js") h.set("Service-Worker-Allowed", "/");
      return new Response(r.body, { status: r.status, headers: h });
    }
    const J = (obj, status = 200) => {
      // 2026-11-02 15:16 查「一進去就跳輸入鑰匙」:被拒(badKey)的請求記到 Hub(鑰匙只留頭尾 4 碼),?kvping 看得到
      try { if (status === 403 && obj && obj.badKey && env && env.HUB && ctx && ctx.waitUntil) { const kk = (url.searchParams.get("k") || request.headers.get("X-App-Key") || "").trim();
        const q = url.search.replace(/([?&]k=)[^&]*/, "$1*").replace(/([?&]dv=)[^&]*/, "$1*").slice(0, 120);
        ctx.waitUntil(hubOf(env).badLog({ t: new Date(Date.now() + 8 * 3600e3).toISOString().slice(11, 19), k: kk ? kk.slice(0, 4) + "…" + kk.slice(-4) : "", dv: !!url.searchParams.get("dv"), q, e: String(obj.error || obj.msg || "").slice(0, 60), ki: typeof KI === "undefined" || !KI ? null : (KI.role + (KI.emer ? "(緊急)" : "")) }).catch(() => {})); } } catch (e) {}
      return new Response(JSON.stringify(obj, null, 1), { status, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } });
    };

    // 2026-11-02 11:05 診斷:KV 讀得到嗎(手機鑰匙一直被說無效 → 查是不是 KV 每日讀取額度用完);不回任何鑰匙內容
    if (url.searchParams.get("kvping") !== null) {
      const out = {};
      try { const v = await env.LOGS.get("keys:owners"); out.kv = v ? "ok" : "空"; } catch (e) { out.kv = "錯誤:" + String(e && e.message || e).slice(0, 160); }
      try { const v = await env.LOGS.get("keys:owners", { cacheTtl: 300 }); out.kvCache = v ? "ok" : "空"; } catch (e) { out.kvCache = "錯誤:" + String(e && e.message || e).slice(0, 160); }
      // 2026-11-02 使用者「當然 金鑰也是機密」:這裡不用鑰匙就能看 → 只給 KV 狀態和用量;被拒紀錄(含鑰匙頭尾碼)、主導機設定、鑰匙數量(會用掉 list 額度)
      //   只有中繼金鑰或 owner 鑰匙看得到
      const kpK = (url.searchParams.get("k") || "").trim(), kpOwner = (env.YT_PUSH_KEY && request.headers.get("X-Push-Key") === env.YT_PUSH_KEY) || (kpK && await (async () => { try { const ki = await keyInfo(env, kpK); return !!(ki && ki.on && ki.role === "owner"); } catch (e) { return false; } })());
      try { out.count = env.HUB ? await hubOf(env).kvGet("kvcount:" + ymdOf(twNow())) : null; } catch (e) {}
      if (!kpOwner) return J(out);
      try { const v = env.HUB ? await hubOf(env).kvGet("m:cfg:cap") : null; const c = v ? JSON.parse(v) : null; out.cfg = c ? { cap: c.cap, at: new Date(c.at + 8 * 3600e3).toISOString().slice(5, 16), set: c.set || null } : "雲端備份還沒有(主導機還沒送過)"; } catch (e) { out.cfg = "讀不到"; }   // 2026-11-02 看主導機設定有沒有送上來(只有數值,沒有鑰匙)
      try { out.bad = env.HUB ? (await hubOf(env).kvGet("badlog") || []).slice(-15) : []; } catch (e) {}
      try { const r = await env.LOGS.list({ prefix: "key:", limit: 1000 }); out.keys = r.keys.length; out.meta = r.keys.filter(k => k.metadata).length; } catch (e) { out.keys = "錯誤:" + String(e && e.message || e).slice(0, 120); }
      return J(out);
    }
    // ── 2026-10-29 鑰匙 ──
    const pushOk = !!(env && env.YT_PUSH_KEY && request.headers.get("X-Push-Key") === env.YT_PUSH_KEY);
    const kq = (url.searchParams.get("k") || request.headers.get("X-App-Key") || "").trim();
    let KI = null;
    // 2026-10-29 安全修補:dv 提到外面,下面 ownerKI 要用
    const dv = (url.searchParams.get("dv") || request.headers.get("X-App-Dev") || "").trim().slice(0, 40);
    if (kq) { KI = await keyInfo(env, kq); if (!KI || !KI.on) return J({ error: "鑰匙無效或已停用", badKey: true }, 403);
      // 2026-10-29 15:29 一人一機(使用者「我就是要這樣」):第一支帶這把鑰匙來的手機(dv = 手機自己產生的識別碼)被記住,之後別支手機拿同一把來就拒絕;
      //   到期日(exp)過了也拒絕;最後使用時間每小時最多寫一次 KV(免費額度一天 1,000 次寫入)
      const today = ymdOf(twNow());
      if (KI.exp && today > KI.exp) return J({ error: "鑰匙已到期(" + KI.exp + ")", badKey: true }, 403);
      if (KI.dev && dv && KI.dev !== dv && !KI.emer){ try { const s3 = await ksGet(env, kq, true); if (s3 && !s3.err && "dev" in s3){ if (s3.dev) KI.dev = s3.dev; else delete KI.dev; } } catch (e) {} }   // 不符時才重讀一次 Hub(剛解綁換手機,不用等快取一天)
      if (KI.dev && dv && KI.dev !== dv) return J({ error: "這把鑰匙已綁在另一支手機", badKey: true }, 403);
      // 2026-11-03 11:55 查到 KV 寫入一天爆到 1.5 萬次(上限 1,000):keyInfo 讀的是快取 5 分鐘的舊字串,seen 永遠是舊的 → 每個請求都寫一次「最後使用時間」;
      //   額度用完後寫入失敗,seen 更寫不進去,更是每個請求都試 → 改成:同一個執行個體同一把鑰匙一小時最多試一次(成功失敗都算),寫完把快取也換成新的
      if (dv && !KI.emer && !KI.ksErr && (!KI.dev || !KI.seen || Date.now() - KI.seen > 86400e3)) { const sw = SEENW.get(kq) || 0;   // 最後使用時間一天記一次就好
        if (!KI.dev || Date.now() - sw > 86400e3) { SEENW.set(kq, Date.now()); try { if (!KI.dev) KI.dev = dv; KI.seen = Date.now(); await ksPut(env, kq, { dev: KI.dev, seen: KI.seen }); } catch (e) {} } } }   // 2026-11-03 20:10 改寫 Hub(不寫 KV)
    // 2026-10-29 安全修補:owner 鑰匙做「寫入 / 下單 / 管鑰匙」時,鑰匙已綁手機就一定要帶 dv(手機 App 的 fetch 包裝每次都帶;不帶 dv 不能繞過一人一機去下單)。
    //   讀的端點(gh=raw 更新等)照舊不要求 dv,避免 Page.kt 偏好裡沒有 dev 時更新失敗
    // 2026-11-21 使用者「全改」(檢查 S2):拿掉緊急模式「主程式的手機 → 記成 owner(emo:,emoP)」那段(見 keyInfo);KI.emoP 一律當不是 owner
    if (KI && KI.emoP) KI = { ...KI, role: "viewer" };
    const ownerKI = !!(KI && KI.role === "owner" && !KI.emoP && (!KI.dev || dv));
    const ownerR = pushOk || ownerKI;   // 2026-11-21 讀私人帳戶資料(額度、引擎細節、通道網址、用量、bug 紀錄…):中繼金鑰或 owner 鑰匙
    const mgrKI = !!(KI && KI.role === "mgr" && !KI.emer && /^[a-f0-9]{16,40}$/.test(dv) && KI.dev === dv);   // 2026-11-17 夥伴加入的管理鑰匙:一定要帶手機識別碼,而且是綁定的那一支
    // 自動當沖夥伴版(2026-11-15 19:45 使用者「金鑰 只有下載 主程式時 名揚四海自動當沖 才需要一台設備對應一個金鑰 看盤版 掃描這個金鑰 就可以看盤監控 10台設備也沒有關係」):
    //   夥伴看盤(partner_app/mine.html)帶 pv=1、不帶 dv → 不綁設備、不受「一人一機」限制(上面 dv 是空的就不比對也不寫綁定),幾台都可以;
    //   但只准「看」:owner 鑰匙這樣來只開 ?trade=pos / ?trade=fills(讀),?trade=cmd 下單、寫通知、管鑰匙照舊要綁定的手機(ownerKI)。緊急模式認出來的(emoP)不算
    const pvOwner = !!(KI && KI.role === "owner" && !KI.emoP && url.searchParams.get("pv") === "1" && !dv);
    if (url.searchParams.get("usage") === "get") {   // 2026-11-21 使用者「全改」(檢查 W3):用量統計只給中繼金鑰 / owner 鑰匙(原本在驗鑰匙之前,誰都能看)
      if (!ownerR) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
      const d = (url.searchParams.get("d") || ymdOf(twNow())).slice(0, 10);
      let v = {}; try { v = (await hubOf(env).kvGet("reqcount:" + d)) || {}; } catch (e) { v = { err: String(e) }; }
      const tot = Object.values(v).reduce((a, b) => a + (+b || 0), 0);
      return new Response(JSON.stringify({ d, tot, top: Object.entries(v).sort((a, b) => b[1] - a[1]) }), { headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
    }
    // 2026-11-12 21:00 使用者「都改」(Cloudflare 1 通知改推送):
    //   ?ws=log  → WebSocket 連到 Hub,通知有變動就收到 {v};App 收到馬上 ?log=get(內容、身分過濾照舊)。要鑰匙 / 中繼金鑰 / 手機識別碼
    //   ?log=wait&v= → 長輪詢(中繼用,中繼金鑰或 owner):版本跟 v 不同就馬上回,不然最多等 25 秒;回 {v}
    if (url.searchParams.get("ws") === "log") {
      if (!env || !env.HUB) return J({ error: "沒有 Hub" }, 503);
      // 2026-11-21 使用者「全改」(檢查 W4):原本任何 16 碼 dv 都能連(全部共用 400 條上限,外人可以佔滿)→ 要鑰匙或中繼金鑰(App / 夥伴看盤連線時都帶 k)
      if (!(KI || pushOk)) return J({ error: "要鑰匙", badKey: true }, 403);
      if (request.headers.get("Upgrade") !== "websocket") return J({ error: "要 WebSocket" }, 426);
      return hubOf(env).fetch(request);
    }
    if (url.searchParams.get("log") === "wait") {
      if (!env || !env.HUB) return J({ error: "沒有 Hub" }, 503);
      if (!(pushOk || ownerKI)) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
      const v = await hubOf(env).logWait(String(url.searchParams.get("v") || ""), 25000);
      return new Response(JSON.stringify({ v }), { headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
    }
    // 2026-11-12 21:00 使用者「都改」:每日備份手動跑 / AI 檢討 / D1 查詢(都只給中繼金鑰或 owner 鑰匙)
    if (url.searchParams.get("arch") === "run") {
      if (!(pushOk || ownerKI)) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
      const d = (url.searchParams.get("d") || ymdOf(twNow())).slice(0, 10);
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return J({ error: "d 要是 YYYY-MM-DD" }, 400);
      return J(await dailyArchive(env, d, true));
    }
    if (url.searchParams.get("hol") === "list") {   // 2026-12-25 21:22 使用者「以後會經常有停開的日子 都要比照此辦理」:雲端自動偵測到的臨時休市日(公開資料,一天讀一兩次)
      let m = {}; try { m = (await hubOf(env).kvGet("holx")) || {}; } catch (e) {}
      return J({ days: Object.keys(m).sort().slice(-60) });
    }
    if (url.searchParams.get("ixbars")) {   // 2026-11-13 23:58 鐵律 ⑧ 備援 3:今天每分鐘加權指數收盤 {HH:MM: 值}(公開資料)
      const d = String(url.searchParams.get("ixbars")).slice(0, 10);
      if (d === "push") {   // 2026-11-28 #28 ②:中繼推元大加權 1 分 K {d, bars:[[HH:MM,開,高,低,收],…]}(要金鑰),存 Hub ixy:<日期>(合併)
        if (!pushOk) return J({ error: "要金鑰" }, 403);
        let b = {}; try { b = await request.json(); } catch (e) {}
        const dd = String(b.d || "").slice(0, 10); if (!/^\d{4}-\d\d-\d\d$/.test(dd) || !Array.isArray(b.bars)) return J({ error: "格式不對" }, 400);
        const add = {};
        for (const r of b.bars.slice(0, 400)) if (Array.isArray(r) && /^\d\d:\d\d$/.test(r[0]) && r.slice(1, 5).every(x => isFinite(+x) && +x > 0)) add[r[0]] = r.slice(1, 5).map(Number);
        // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:原本 kvGet + kvPut 兩個 Hub 請求 → kvMerge 一個(合併結果、回傳的 n 一樣)
        const res = await kvMergeH(env, "ixy:" + dd, add);
        //   過去的日子(prefetch.py 補推)→ 把這個機房快取的那天丟掉,下一個讀的人馬上拿到新的(過去的日子下面快取 1 小時)
        if (dd < ymdOf(twNow())) { try { const pr = caches.default.delete(new Request(`https://twse-proxy.internal/__ixbars/${dd}`)); if (ctx && ctx.waitUntil) ctx.waitUntil(pr); } catch (e) {} }
        return J({ ok: true, n: res.n });
      }
      if (!/^\d{4}-\d\d-\d\d$/.test(d)) return J({ error: "日期格式 YYYY-MM-DD" }, 400);
      // 2026-12-04 使用者「做」(DO 推估月底 181%):一次要讀 Hub 兩次 → 整份回應放邊緣快取 8 秒(公開資料,每分鐘才多一根;手機 / 背景服務同時問只讀一次)
      const ick = new Request(`https://twse-proxy.internal/__ixbars/${d}`), icc = caches.default;
      try { const hit = await icc.match(ick); if (hit) return new Response(hit.body, { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } }); } catch (e) {}
      // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:ixbars: / ixy: 原本 2 個 Hub 請求 → kvGetN 1 個(內容一樣、少一趟反而快)
      let m0 = {}, y = {};
      if (env.HUB) { const hub = hubOf(env); let a = null; try { [a, y] = await hub.kvGetN(["ixbars:" + d, "ixy:" + d]); } catch (e) { if (!/kvGetN/.test(String(e && e.message || e))) throw e; a = await hub.kvGet("ixbars:" + d); y = await ixyGet(env, d); } m0 = a || {}; y = y || {}; }   // 部署那幾秒 Hub 還是舊版 → 照原本分開讀
      const yk = Object.keys(y);   // 2026-11-28 #28 ② 元大蓋過證交所
      let ob;
      if (!yk.length) ob = { d, m: m0 };
      else { const m = { ...m0 }; for (const k of yk) m[k] = y[k][3]; ob = { d, m: Object.fromEntries(Object.keys(m).sort().map(k => [k, m[k]])), src: "yuanta", yn: yk.length }; }
      // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:過去的日子(台灣日期 < 今天)排程 / 中繼不會再寫(prefetch.py 補推時上面會丟掉快取)→ 快取 1 小時;今天照舊 8 秒。
      //   App 背景存最近 20 天大盤圖(mkcBgFill 每 30 分鐘)、找台指期 / 大盤昨收都在讀過去的日子
      const ittl = d < ymdOf(twNow()) ? 3600 : 8;
      try { const pr = icc.put(ick, new Response(JSON.stringify(ob), { headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": `public, max-age=${ittl}` } })); if (ctx && ctx.waitUntil) ctx.waitUntil(pr); else await pr; } catch (e) {}
      return J(ob);
    }
    if (url.searchParams.get("taifex")) {   // 2026-11-13 20:00 使用者「台指期 略有參考價值 如何取得」:期交所「前 30 個交易日期貨每筆成交」zip 原封轉送(GitHub 機器直接連可能被擋時用)
      const d = String(url.searchParams.get("taifex")).replace(/-/g, "_").slice(0, 10);
      if (!/^\d{4}_\d{2}_\d{2}$/.test(d)) return J({ error: "taifex 要 YYYY_MM_DD" }, 400);
      // 2026-11-21 使用者「全改」(檢查 W4):原本是誰都能用的轉送 → 抓到的檔放邊緣快取 6 小時(同一天的 zip 只向期交所要一次);沒鑰匙的每個 IP 10 分鐘最多 20 次(GitHub txf_1m.py 一天只要幾次)
      if (!pushOk && !KI && !ipLimit("taifex", request.headers.get("CF-Connecting-IP") || "?", 20, 600e3)) return J({ error: "太頻繁,10 分鐘後再試" }, 429);
      const tck = new Request(`https://twse-proxy.internal/__taifex/${d}`), tc = caches.default;
      try { const hit = await tc.match(tck); if (hit) return new Response(hit.body, { status: 200, headers: { ...CORS, "Content-Type": hit.headers.get("Content-Type") || "application/zip", "Cache-Control": "no-store" } }); } catch (e) {}
      const r = await fetch(`https://www.taifex.com.tw/file/taifex/Dailydownload/DailydownloadCSV/Daily_${d}.zip`, { headers: { "User-Agent": "Mozilla/5.0" } });
      if (r.ok && /zip|octet/i.test(r.headers.get("Content-Type") || "")) { const buf = await r.arrayBuffer(); const ct = r.headers.get("Content-Type") || "application/zip";
        try { await tc.put(tck, new Response(buf, { headers: { "Content-Type": ct, "Cache-Control": "public, max-age=21600" } })); } catch (e) {}
        return new Response(buf, { status: 200, headers: { ...CORS, "Content-Type": ct, "Cache-Control": "no-store" } }); }
      return new Response(r.body, { status: r.status, headers: { ...CORS, "Content-Type": r.headers.get("Content-Type") || "application/zip", "Cache-Control": "no-store" } });
    }
    if (url.searchParams.get("twidx")) {   // 2026-11-13 19:50 使用者「好」(每天存加權指數 1 分 K):證交所每 5 秒指數 → 1 分 K(GitHub 機器連證交所會被擋,改由這裡抓);公開資料,收盤後的日子存 Hub 不重抓
      const d = String(url.searchParams.get("twidx")).replace(/-/g, "").slice(0, 8);
      if (!/^\d{8}$/.test(d)) return J({ error: "twidx 要 YYYYMMDD" }, 400);
      // 2026-11-22 使用者「全部做」(L4):分鐘歸屬改了(見下面)→ Hub 快取鍵換成 twidx2:,舊的(錯的)那份不再讀,過去的日子第一次讀時重算
      const hub = env.HUB ? hubOf(env) : null, ck = "twidx2:" + d;
      if (hub){ const old = await hub.kvGet(ck); if (old) return J(await ixyTw(env, d, old)); }
      // 2026-11-21 使用者「全改」(檢查 W4):Hub 沒存(盤中 / 很舊的日子)才去證交所 → 沒鑰匙的每個 IP 10 分鐘最多 20 次;同一天 60 秒內共用同一份(這個執行個體記憶體)
      if (!pushOk && !KI && !ipLimit("twidx", request.headers.get("CF-Connecting-IP") || "?", 20, 600e3)) return J({ error: "太頻繁,10 分鐘後再試" }, 429);
      { const c = MC.get("twidx2:" + d); if (c && Date.now() - c.at < 60e3) return J(await ixyTw(env, d, c.v)); }
      let j = null;
      let bad = null;
      for (const pth of ["rwd/zh/TAIEX/MI_5MINS_INDEX", "exchangeReport/MI_5MINS_INDEX", "rwd/zh/afterTrading/MI_5MINS_INDEX"]) {   // 證交所改版過網址,依序試
        try { const r = await fetch(`https://www.twse.com.tw/${pth}?date=${d}&response=json`, { headers: { "User-Agent": "Mozilla/5.0", "Accept": "application/json" } });
          const tx = await r.text(); try { j = JSON.parse(tx); break; } catch (e) { bad = { error: "證交所回的不是資料", path: pth, status: r.status, head: tx.slice(0, 160) }; } }
        catch (e) { bad = { error: "連不到證交所 " + String(e).slice(0, 120) }; } }
      if (!j) return J(bad || { error: "抓不到" }, 502);
      if (!j || j.stat !== "OK" || !Array.isArray(j.data) || !j.data.length) return J(await ixyTw(env, d, { d, bars: [], stat: j && j.stat }));
      const f = j.fields || [], i = Math.max(1, f.findIndex(x => /加權/.test(x) && !/未含/.test(x))), B = {};
      // 2026-11-22 使用者「全部做」(L4):1 分 K 標「開始時間」(和元大 K 一樣),HH:MM:00 那筆是「上一分鐘」的收盤,不是這分鐘的開盤
      //   (原本 09:01:00 算進 09:01 那根當開盤)→ 秒數 00 的歸到前一分鐘。
      //   09:00:00 那筆是「昨天收盤」(還沒撮合;2026-11-20 實測 09:00:00 = 38,426.89 = 11/19 收盤),不能當 09:00 的開盤 → 不收;
      //   09:00 那根從 09:00:05(開盤撮合後第一筆)開始。13:30:00 是收盤集合競價結果 → 自成 13:30 那根(和個股 K 一樣)
      const mmOf = t => { const hh = +t.slice(0, 2), mi = +t.slice(3, 5), ss = +t.slice(6, 8) || 0; let m = hh * 60 + mi - (ss === 0 ? 1 : 0); return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); };
      for (const r of j.data){ const ts = String(r[0]).trim(), p = parseFloat(String(r[i]).replace(/,/g, "")); if (!(ts > "09:00:00" && ts <= "13:30:00") || !(p > 0)) continue;
        const t = ts.slice(0, 8) === "13:30:00" ? "13:30" : mmOf(ts);
        const b = B[t]; if (!b) B[t] = [p, p, p, p]; else { b[1] = Math.max(b[1], p); b[2] = Math.min(b[2], p); b[3] = p; } }
      const out = { d, bars: Object.keys(B).sort().map(t => [t, ...B[t]]) };
      const nowD = ymdOf(twNow()).replace(/-/g, ""), hm = twNow().toISOString().slice(11, 16);
      if (hub && out.bars.length && (d < nowD || hm >= "14:00")) try { await hub.kvPut(ck, out); } catch (e) {}
      MC.set("twidx:" + d, { v: out, at: Date.now() });
      return J(await ixyTw(env, d, out));
    }
    if (url.searchParams.get("lat") === "day") {   // 2026-11-13 14:30 延遲紀錄:今天(盤中現算)或某天(收盤備份過的)每個進場訊號各段幾秒
      if (!(pushOk || ownerKI)) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
      const d = (url.searchParams.get("d") || ymdOf(twNow())).slice(0, 10), hub = hubOf(env);
      if (!url.searchParams.get("live")) { const old = await hub.kvGet("lat:" + d); if (old) return J(old); }
      const g = async nm => { try { const x = await hub.kvGet(`pcbk:${d}:${nm}`); return x && x.v; } catch (e) { return null; } };
      let logs = []; try { logs = await hub.logGet(d); } catch (e) {}
      return J(latOf(d, logs, await g("signals"), await g("lat")));
    }
    if (url.searchParams.get("ai") === "review") {
      if (!(pushOk || ownerKI)) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
      const d = (url.searchParams.get("d") || ymdOf(twNow())).slice(0, 10);
      return J((await hubOf(env).kvGet("aireview:" + d)) || { error: "這天還沒有檢討" });
    }
    if (url.searchParams.get("db") === "q") {
      if (!(pushOk || ownerKI)) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
      if (!env.DB) return J({ error: "沒有綁定 D1" }, 503);
      const q = String(url.searchParams.get("sql") || "").trim().replace(/;\s*$/, "");
      if (!/^select\s/i.test(q) || q.includes(";") || /\b(insert|update|delete|drop|alter|create|replace|attach|pragma)\b/i.test(q)) return J({ error: "只能 SELECT" }, 400);
      try { const r = await env.DB.prepare(q).all(); return J({ rows: (r.results || []).slice(0, 2000), n: (r.results || []).length }); } catch (e) { return J({ error: String(e).slice(0, 300) }, 400); }
    }
    if (url.searchParams.get("r2") === "list") {
      if (!(pushOk || ownerKI)) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
      if (!env.R2) return J({ error: "沒有綁定 R2" }, 503);
      const r = await env.R2.list({ prefix: String(url.searchParams.get("p") || "day/"), limit: 500 });
      return J({ n: r.objects.length, objects: r.objects.map(o => ({ k: o.key, size: o.size })) });
    }
    if (url.searchParams.get("r2") === "get") {
      if (!(pushOk || ownerKI)) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
      if (!env.R2) return J({ error: "沒有綁定 R2" }, 503);
      const o = await env.R2.get(String(url.searchParams.get("p") || ""));
      if (!o) return J({ error: "沒有這個檔" }, 404);
      return new Response(o.body, { headers: { ...CORS, "Content-Type": (o.httpMetadata && o.httpMetadata.contentType) || "application/octet-stream" } });
    }
    const keysQ = url.searchParams.get("keys");
    // 2026-10-29 17:39 取件碼(使用者:「存在你這 你幫我遮起來 我用手機來複製」→ 鑰匙不經對話):桌機 ?keys=stash(中繼金鑰)把鑰匙存成 6 位數取件碼(10 分鐘、用一次就刪),
    //   手機在鑰匙視窗輸入 6 位數 → ?keys=pick&code= 拿到鑰匙
    if (keysQ === "pick") {
      const code = String(url.searchParams.get("code") || "").trim();
      if (!/^\d{6}$/.test(code) || !env || !env.LOGS) return J({ error: "取件碼要 6 位數" }, 400);
      // 2026-10-29 安全修補:防猜取件碼。每次嘗試先在 Hub(Durable Object,單執行緒 = 計數不會被並發繞過、不吃 KV 寫入額度)記一次:
      //   同一個 IP 10 分鐘最多 10 次、全部加起來 10 分鐘最多 60 次;超過回 429。Hub 掛了 → 不給取(手機還能直接貼 24 碼鑰匙)
      //   (不用 Cache API:workers.dev 網域上 cache.put 不保證有效)
      if (!env.HUB) return J({ error: "取件暫停(Worker 沒有 Hub),請直接輸入鑰匙" }, 503);
      let gate; try { gate = await hubOf(env).pickGate(request.headers.get("CF-Connecting-IP") || "?", Date.now()); } catch (e) { gate = null; }
      if (!gate || !gate.ok) return J({ error: gate ? "取件碼試太多次,10 分鐘後再試(或直接輸入鑰匙)" : "取件暫停,請稍後再試或直接輸入鑰匙" }, gate ? 429 : 503);
      const k = await env.LOGS.get("pick:" + code);
      if (!k) return J({ error: "取件碼不對或已過期(10 分鐘內有效、只能用一次)" }, 404);
      await env.LOGS.delete("pick:" + code);
      return J({ ok: true, k });
    }
    if (keysQ === "me") {   // 2026-10-29 15:45 手機問自己這把鑰匙的身分(試用 / 看盤 / owner、到期日);日期用 Worker 的時間,手機改時間沒用
      if (!KI) return J({ error: "沒有鑰匙", badKey: true }, 403);
      const today = ymdOf(twNow()); const left = KI.exp ? Math.max(0, Math.round((Date.parse(KI.exp + "T00:00:00+08:00") - Date.parse(today + "T00:00:00+08:00")) / 86400e3)) : null;
      return J({ ok: true, role: KI.role, name: KI.name, exp: KI.exp || null, left, today, plan: KI.plan || null, acct: (KI.acct && KI.on !== false) ? String(KI.acct) : null });   // 2026-12-30 21:02 使用者「如果不是主人 假設是夥伴1 就顯示 夥伴1 不能切換」:回自己的夥伴名(只有自己的)
    }
    // 2026-11-02 多空上限主控(使用者:「金鑰裡面有5861的為主導機」「其他二隻跟電腦偵測到 都自動改成與5861這隻一樣的金額」):
    //   ?cap=get → {cap, at, by}(中繼 X-Push-Key 或 owner 鑰匙);?cap=set&v=<元>(POST)只有鑰匙含 5861 的 owner 手機(帶 dv)能改,5萬~50萬
    //   KV 只在改的時候寫一次;讀用 cacheTtl 60(不吃額度)
    const capQ = url.searchParams.get("cap");
    if (capQ) {
      if (!env || !env.LOGS) return J({ error: "Worker 還沒綁定 KV(LOGS)" }, 503);
      const isOwner = !!(KI && KI.role === "owner");
      if (capQ === "get") {
        if (!pushOk && !isOwner) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
        let v = null; try { v = JSON.parse((await kvGetC(env, "cfg:cap", 60000)) || "null"); } catch (e) {}
        // 2026-11-03 KV 寫入額度用完那天主導機改的設定只存在 Hub → 兩邊比 at,拿新的(Hub 的 1 分鐘問一次)
        try { if (env.HUB){ let h = MC.get("hubcap"); if (!h || Date.now() - h.at > 60000){ h = { v: await hubOf(env).kvGet("m:cfg:cap"), at: Date.now() }; MC.set("hubcap", h); }
          const hv = h.v ? JSON.parse(h.v) : null; if (hv && (!v || (hv.at || 0) > (v.at || 0))) v = hv; } } catch (e) {}
        return J({ ok: true, ...(v || { cap: null }) });
      }
      if (capQ === "set") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!ownerKI || !kq.includes("5861")) return J({ error: "只有主導機(5861)能改" }, 403);
        { const t = twNow(), wd = t.getUTCDay(), m = t.getUTCHours() * 60 + t.getUTCMinutes(); if (wd > 0 && wd < 6 && m >= 540 && m <= 810) return J({ error: "開盤中不能改設定(13:30 後才能用)" }, 403); }
        const n = Math.round(Number(url.searchParams.get("v")));
        if (!(n >= 50000 && n <= 500000)) return J({ error: "金額要 5萬~50萬" }, 400);
        // 2026-11-02 09:24 使用者「所有設定下的數值 皆由主導機節制」:POST body {set:{hi,lo,amp,cnt,cap,disc,broker,exch,tax}} 一起存;2026-11-07 加 lots / bars / days(最低張數 / 成交K棒 / 連續天數)
        let set = null; try { const b = await request.json(); if (b && b.set && typeof b.set === "object") { set = {};
          for (const k of ["hi", "lo", "amp", "cnt", "cap", "disc", "broker", "exch", "tax", "lots", "bars", "days", "lot_mode", "amt", "stop", "kill", "pos"]) if (b.set[k] != null) set[k] = String(b.set[k]).slice(0, 12); } } catch (e) {}
        const v = { cap: n, at: Date.now(), by: "5861", ...(set ? { set } : {}) };
        let kvOk = true; try { await env.LOGS.put("cfg:cap", JSON.stringify(v)); } catch (e) { kvOk = false; }   // 2026-11-03 KV 寫入額度用完時照樣存 Hub(get 會拿兩邊比較新的)
        MC.set("cfg:cap", { v: JSON.stringify(v), at: Date.now() }); try { if (env.HUB) await hubOf(env).kvPut("m:cfg:cap", JSON.stringify(v)); } catch (e) { if (!kvOk) return J({ error: "雲端存不進去,請稍後再試" }, 503); }
        return J({ ok: true, ...v });
      }
      return J({ error: "cap 只有 get / set" }, 400);
    }
    if (keysQ) {
      if (!env || !env.LOGS) return J({ error: "Worker 還沒綁定 KV(LOGS)" }, 503);
      if (!pushOk && !ownerKI) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);   // 2026-10-29 安全修補:owner 鑰匙已綁手機要帶 dv
      if (keysQ === "list") {
        const out = []; let cursor;
        do { const r = await env.LOGS.list({ prefix: "key:", cursor, limit: 1000 });
          for (const k of r.keys) { try { const v = await env.LOGS.get(k.name); if (v) out.push({ k: k.name.slice(4), ...JSON.parse(v) }); } catch (e) {} }
          cursor = r.list_complete ? null : r.cursor; } while (cursor);
        return J(out);
      }
      if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
      if (keysQ === "stash") {
        let b; try { b = await request.json(); } catch (e) { b = {}; }
        if (!KEY_RE.test(b.k || "") || !(await keyInfo(env, b.k))) return J({ error: "沒有這把鑰匙" }, 404);
        const code = String(100000 + crypto.getRandomValues(new Uint32Array(1))[0] % 900000);   // 2026-10-29 安全修補:改用密碼學亂數(原 Math.random)
        await env.LOGS.put("pick:" + code, b.k, { expirationTtl: 600 });
        return J({ ok: true, code, minutes: 10 });
      }
      if (keysQ === "add") {
        let b; try { b = await request.json(); } catch (e) { b = {}; }
        // 2026-10-29 15:54 方案(使用者:「金鑰分試用一個月+自帶系統交易成績單 / 一個月 / 三個月 / 一年 對應 免費/600/1700/6000」);16:00 試用和看盤內容一樣,只差 30 天免費
        const PLANS = { /* 2026-11-01 試用方案拿掉(和免費合併成「免鑰匙 30 天」) */ m1: { role: "viewer", days: 30, price: 600, label: "一個月" }, m3: { role: "viewer", days: 90, price: 1700, label: "三個月" }, y1: { role: "viewer", days: 365, price: 6000, label: "一年" } };
        const pl = PLANS[b.plan] || null;
        // 2026-11-01 試用方案已拿掉:舊的發鑰匙工具還會送 plan / role = trial,原本會變成「不到期的看盤鑰匙」→ 直接拒絕
        if (b.plan === "trial" || b.role === "trial") return J({ error: "試用方案已取消(免鑰匙就有 30 天);付費請用 m1 / m3 / y1" }, 400);
        if (b.plan && !pl) return J({ error: "沒有這個方案:" + String(b.plan).slice(0, 10) + "(m1 / m3 / y1)" }, 400);
        const acct = String(b.acct || "").trim();   // 2026-11-15 家人鑰匙:{name, acct}(acct = 中繼 ACCT_NAME)→ 只看自己帳號
        if (acct && !ACCT_RE.test(acct)) return J({ error: "acct(家人名字)最多 12 個字,不能有空白或符號" }, 400);
        if (acct && (pl || b.role === "owner")) return J({ error: "家人鑰匙不能同時是 owner 或付費方案" }, 400);
        // 2026-11-22 使用者選 A:家人帳號不能和夥伴同名(夥伴名冊 fams,大小寫 / 全形半形 / 空白不算差別)
        if (acct && env.HUB) { let FS = null; try { FS = await hubOf(env).kvGet("fams"); } catch (e) {}
          if (Object.keys(FS && typeof FS === "object" ? FS : {}).some(x => nameNorm(x) === nameNorm(acct))) return J({ error: DUP_PTN_MSG, dup: "ptn" }, 409); }
        const role = pl ? pl.role : b.role === "owner" ? "owner" : b.role === "mgr" ? "mgr" : "viewer", name = String(b.name || acct || "").slice(0, 40), k = acct ? newKey(FAM_PRE) : newKey();
        const rec = { name, role, on: true, made: ymdOf(twNow()) };
        if (acct) rec.acct = acct;
        if (pl) { rec.plan = b.plan; rec.price = pl.price; }
        const days = +b.days > 0 ? Math.floor(+b.days) : pl ? pl.days : role === "trial" ? 30 : 0;   // 試用(trial):30 天,期間沒有今天的判一二三訊號(過去的成績單看得到)
        if (days > 0) rec.exp = ymdOf(new Date(twNow().getTime() + days * 86400e3));   // 到期日(天數,不填 = 不到期;日期是 Worker 的時間,手機改時間沒用)
        await env.LOGS.put("key:" + k, JSON.stringify(rec));
        if (acct && env.HUB) await acctRegAdd(env, hubOf(env), "fam", acct);   // 2026-11-22 使用者選 A:記進家人名冊(夥伴撞名檢查用)
        if (role === "owner") await env.LOGS.put("keys:owners", "1");
        return J({ ok: true, k, ...rec });
      }
      // 2026-11-02 14:29 使用者刪鑰匙打錯(整串鑰匙要手打):?keys=delsfx&sfx=結尾幾碼 / ?keys=delpfx&pfx=開頭幾碼(至少 4 碼,只用 KV list、不讀內容,KV 讀取額度用完也能刪);
      //   剛好一把符合才刪,回傳只露頭尾 4 碼
      // 2026-11-03 使用者「不知道KEY放哪」(主導機要解綁,手上只有結尾 859cf):用結尾 / 開頭幾碼解除綁定(中繼金鑰或 owner 鑰匙才能做,同 del 的權限),剛好一把符合才做
      if (keysQ === "unbindsfx" || keysQ === "unbindpfx" || keysQ === "unbindhas") {   // unbindhas = 鑰匙中間含這幾碼(主導機:含 5861)
        const part = String(url.searchParams.get(keysQ === "unbindsfx" ? "sfx" : keysQ === "unbindpfx" ? "pfx" : "has") || "").trim().toLowerCase();
        if (!/^[a-f0-9]{4,40}$/.test(part)) return J({ error: "要給至少 4 碼(0-9 a-f)" }, 400);
        const names = []; let cursor;
        do { const r = await env.LOGS.list({ prefix: "key:", cursor, limit: 1000 }); for (const x of r.keys) names.push(x.name.slice(4)); cursor = r.list_complete ? null : r.cursor; } while (cursor);
        const hit = names.filter(k => keysQ === "unbindsfx" ? k.endsWith(part) : keysQ === "unbindpfx" ? k.startsWith(part) : k.includes(part)), mask = k => k.slice(0, 4) + "…" + k.slice(-4);
        if (hit.length !== 1) return J({ error: hit.length ? `有 ${hit.length} 把符合,請多給幾碼` : "沒有符合的鑰匙", match: hit.map(mask) }, hit.length ? 409 : 404);
        const cur2 = await keyInfo(env, hit[0]); if (!cur2 || cur2.emer) return J({ error: "讀不到這把鑰匙(KV 額度?)" }, 503);
        delete cur2.dev; await env.LOGS.put("key:" + hit[0], JSON.stringify(cur2)); MC.delete("key:" + hit[0]); try { await ksPut(env, hit[0], { dev: null, seen: cur2.seen || 0 }); } catch (e) {}   // Hub 的綁定也清掉
        return J({ ok: true, unbound: true, k: mask(hit[0]), role: cur2.role, name: cur2.name || "" });
      }
      if (keysQ === "delsfx" || keysQ === "delpfx") {
        const part = String(url.searchParams.get(keysQ === "delsfx" ? "sfx" : "pfx") || "").trim().toLowerCase();
        if (!/^[a-f0-9]{4,40}$/.test(part)) return J({ error: "要給至少 4 碼(0-9 a-f)" }, 400);
        const names = []; let cursor;
        do { const r = await env.LOGS.list({ prefix: "key:", cursor, limit: 1000 }); for (const x of r.keys) names.push(x.name.slice(4)); cursor = r.list_complete ? null : r.cursor; } while (cursor);
        const hit = names.filter(k => keysQ === "delsfx" ? k.endsWith(part) : k.startsWith(part)), mask = k => k.slice(0, 4) + "…" + k.slice(-4);
        if (hit.length !== 1) return J({ error: hit.length ? `有 ${hit.length} 把符合,請多給幾碼` : "沒有符合的鑰匙", match: hit.map(mask) }, hit.length ? 409 : 404);
        await env.LOGS.delete("key:" + hit[0]); MC.delete("key:" + hit[0]); MC.delete("ex:" + hit[0]);
        return J({ ok: true, deleted: true, k: mask(hit[0]), left: names.length - 1 });
      }
      const k2 = url.searchParams.get("k2") || ""; const cur = await keyInfo(env, k2);
      if (!cur) return J({ error: "沒有這把鑰匙" }, 404);
      if (keysQ === "del") { await env.LOGS.delete("key:" + k2); return J({ ok: true, k: k2, deleted: true }); }
      if (keysQ === "unbind") { delete cur.dev; await env.LOGS.put("key:" + k2, JSON.stringify(cur)); MC.delete("key:" + k2); try { await ksPut(env, k2, { dev: null, seen: cur.seen || 0 }); } catch (e) {} return J({ ok: true, k: k2, ...cur }); }   // 換手機:解綁,下一支用的手機重新綁
      if (keysQ === "off" || keysQ === "on") { cur.on = keysQ === "on"; await env.LOGS.put("key:" + k2, JSON.stringify(cur)); return J({ ok: true, k: k2, ...cur }); }
      return J({ error: "keys=list / add / off / on / del / unbind / me / stash / pick" }, 400);
    }
    // 2026-11-01 iPhone 網頁版 App 推播:?push=key(公鑰)/ sub(訂閱:帶 k 就記鑰匙,免費記 dv)/ unsub / last(sw.js 收到推播後拿這支手機看得到的最新訊號)
    // 2026-11-21 夥伴看盤 iPhone 推播:POST ?ppush=sub {sub}&k=<夥伴金鑰> / ?ppush=unsub {endpoint} / ?ppush=last {endpoint}(手機 sw.js 收到推播後問內容)
    const ppq = url.searchParams.get("ppush");
    if (ppq && env && env.HUB) {
      if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
      const hub = hubOf(env); let b = {}; try { b = await request.json(); } catch (e) {}
      const ep = String((b && b.sub && b.sub.endpoint) || (b && b.endpoint) || "");
      if (ep.length > 1000 || !/^https:\/\/(fcm\.googleapis\.com\/(fcm\/send|wp)\/|web\.push\.apple\.com\/|updates\.push\.services\.mozilla\.com\/|[\w-]+\.notify\.windows\.com\/)/.test(ep)) return J({ error: "不是推播網址" }, 400);
      const id = b64u(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(ep))).slice(0, 22);
      if (ppq === "sub") {
        const a = KI && isFamKey(kq) && KI.on !== false && KI.acct && ACCT_RE.test(KI.acct) ? KI.acct : "";
        if (!a) return J({ error: "要夥伴的看盤金鑰", badKey: true }, 403);
        let L = await hub.kvGet("ppsubs:" + a); L = (Array.isArray(L) ? L : []).filter(x => x.id !== id); L.push({ id, endpoint: ep, made: Date.now() });
        for (const x of L.slice(0, -3)) await hub.kvPut("ppsubid:" + x.id, null);
        L = L.slice(-3); await hub.kvPut("ppsubs:" + a, L); await hub.kvPut("ppsubid:" + id, { a }); return J({ ok: true, n: L.length });
      }
      const m = await hub.kvGet("ppsubid:" + id), a = m && m.a;
      if (ppq === "unsub") { if (a) { const L = (await hub.kvGet("ppsubs:" + a) || []).filter(x => x.id !== id); await hub.kvPut("ppsubs:" + a, L); } await hub.kvPut("ppsubid:" + id, null); return J({ ok: true }); }
      if (ppq === "last") {
        if (!a) return J({ items: [] });
        const Q = await hub.kvGet("ppq:" + a), all = (Array.isArray(Q) ? Q : []).slice().reverse(), recent = all.filter(x => Date.now() - (x.at || 0) < 3 * 60e3).slice(0, 3);
        return J({ items: (recent.length ? recent : all.slice(0, 1)).map(x => ({ title: x.title, body: x.body, key: x.key })) });
      }
      return J({ error: "ppush=sub / unsub / last" }, 400);
    }
    const pq = url.searchParams.get("push");
    if (pq && env && env.HUB) {
      if (pq === "key") return J({ pub: (await vapidKeys(env)).pub });
      // 2026-12-04 使用者「你先一個一個通知 先主導」:?push=fcmone 列出登記的手機(不給代碼 / 鑰匙,只給第幾支、哪個 App、登記時間、owner / 看盤);&i=N 只推給第 N 支「🔔 第 N 支測試」(一天最多 30 次)
      if (pq === "fcmone") {
        const subs = (await hubOf(env).fcmSubs()).slice().sort((x, y) => (x.made || 0) - (y.made || 0)), tiers = {};
        const list = []; for (let j = 0; j < subs.length; j++) { const s = subs[j]; if (!(s.k in tiers)) tiers[s.k] = await pushTier(env, { k: s.k });
          list.push({ i: j + 1, app: s.app, made: new Date((s.made || 0) + 8 * 3600e3).toISOString().slice(5, 16).replace("T", " "), tier: tiers[s.k] || "失效", main: /5861/.test(s.k || "") }); }
        const devs = ((await hubOf(env).kvGet("fcmdevs")) || []).map(x => ({ no: x.no, model: x.model, ver: x.ver, app: x.app, sdk: x.sdk, main: x.main, tier: x.tier, push: x.fid ? (subs.findIndex(s => s.id === x.fid) + 1 || "已刪") : "沒登記", err: x.err,
          at: new Date((x.at || 0) + 8 * 3600e3).toISOString().slice(5, 16).replace("T", " ") }));
        const i = +url.searchParams.get("i") || 0; if (!i) return J({ list, devs });
        const s = subs[i - 1]; if (!s) return J({ error: "沒有第 " + i + " 支", list }, 404);
        let g = { ok: true }; try { g = await hubOf(env).rateHit("fcmone", "*", 30, 86400e3); } catch (e) {}
        if (!g.ok) return J({ error: "今天測試次數用完" }, 429);
        const A = await fcmAuth(env);
        const r = await fetch(`https://fcm.googleapis.com/v1/projects/${A.pid}/messages:send`, { method: "POST", headers: { Authorization: "Bearer " + A.tok, "Content-Type": "application/json" },
          body: JSON.stringify({ message: { token: s.tok, data: { v: "", title: `🔔 推播測試:第 ${i} 支`, body: `這支是雲端登記的第 ${i} 支(${list[i - 1].made} 登記${list[i - 1].main ? "、主導鑰匙" : ""})`, kind: "" }, android: { priority: "HIGH", ttl: "600s" } } }) });
        return J({ i, status: r.status, list });
      }
      // 2026-12-04 使用者「長按設定 回傳手機資訊」:App 1.5.73 起長按設定 POST ?push=dev&k=<鑰匙> {fcm, err, model, sdk, ver, app, aid}
      //   → 記 Hub fcmdevs(同一台 aid 取代舊的,照第一次回報的先後編號 no);有推播代碼就順便登記(和 ?push=sub 一樣)
      if (pq === "dev") {
        if (!KI) return J({ error: "要鑰匙", badKey: true }, 403);
        let b = {}; try { b = await request.json(); } catch (e) {}
        const hub = hubOf(env), tok = String(b.fcm || ""), aid = String(b.aid || "").replace(/[^\w-]/g, "").slice(0, 20);
        let fid = "";
        if (/^[\w:-]{20,400}$/.test(tok)) { fid = b64u(await crypto.subtle.digest("SHA-256", new TextEncoder().encode("fcm:" + tok))).slice(0, 22);
          const had = (await hub.fcmSubs()).find(x => x.id === fid);
          await hub.fcmSubPut({ ...(had || {}), id: fid, tok, k: kq, app: String(b.app || "").slice(0, 40), made: had ? had.made : Date.now() });
          if (!had && ctx && ctx.waitUntil) ctx.waitUntil(fcmHello(env).catch(() => {})); }
        const L = (await hub.kvGet("fcmdevs")) || [], old = L.find(x => x.aid === aid);
        const rec = { aid, no: old ? old.no : (L.reduce((m, x) => Math.max(m, x.no || 0), 0) + 1), first: old ? old.first : Date.now(), at: Date.now(), model: String(b.model || "").slice(0, 60), sdk: +b.sdk || 0,
          ver: String(b.ver || "").slice(0, 20), app: String(b.app || "").slice(0, 40), fid, err: String(b.err || "").slice(0, 100), main: /5861/.test(kq), tier: KI.role === "owner" ? "owner" : "viewer" };
        const N = [...L.filter(x => x.aid !== aid), rec].sort((x, y) => x.no - y.no).slice(-50);
        await hub.kvPut("fcmdevs", N);
        return J({ ok: true, no: rec.no, fcm: !!fid });
      }
      if (pq === "fcmhi") { try { return J(await fcmHello(env)); } catch (e) { return J({ error: String(e && e.message || e).slice(0, 200) }, 500); } }
      let b = {}; try { b = await request.json(); } catch (e) {}
      // 2026-12-04 Android App 的 Google 推播代碼(FCM):一定要鑰匙(owner / 看盤),免費不收
      if (b.fcm != null) {
        const tok = String(b.fcm || "");
        if (!/^[\w:-]{20,400}$/.test(tok)) return J({ error: "不是推播代碼" }, 400);
        const fid = b64u(await crypto.subtle.digest("SHA-256", new TextEncoder().encode("fcm:" + tok))).slice(0, 22);
        if (pq === "unsub") return J(await hubOf(env).fcmSubDel(fid));
        if (pq !== "sub") return J({ error: "push=sub / unsub" }, 400);
        if (!KI) return J({ error: "要鑰匙才能收推播", badKey: true }, 403);
        const fr = await hubOf(env).fcmSubPut({ id: fid, tok, k: kq, app: String(b.app || "").slice(0, 40), made: Date.now() });
        if (ctx && ctx.waitUntil) ctx.waitUntil(fcmHello(env).catch(() => {}));   // 新手機:馬上送一則「推播已開通」
        return J(fr);
      }
      const ep = String((b.sub && b.sub.endpoint) || b.endpoint || "");
      // 2026-11-21 使用者「全改」(檢查 W1):原本 *.googleapis.com(含 storage.googleapis.com 等任何 Google 服務)都收 → 只收真的推播伺服器
      if (ep.length > 1000 || !/^https:\/\/(fcm\.googleapis\.com\/(fcm\/send|wp)\/|web\.push\.apple\.com\/|updates\.push\.services\.mozilla\.com\/|[\w-]+\.notify\.windows\.com\/)/.test(ep)) return J({ error: "不是推播網址" }, 400);
      const id = b64u(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(ep))).slice(0, 22);
      if (pq === "sub") { const fdv = /^[a-f0-9]{16}$/.test(String(b.dv || "")) ? String(b.dv) : "";
        // 2026-11-21 使用者「全改」(檢查 W1):原本不用鑰匙就能訂(500 筆上限、只推前 40 筆 → 外人灌訂閱就把真的手機擠掉):
        //   有鑰匙(看盤 / owner)照收;沒鑰匙只收「免費期 7 天內」的手機(dv 讀過通知、Hub 有 free:<dv>,和推播 pushTier 同一個條件),而且每個 IP 10 分鐘最多 5 次
        if (!KI) {
          if (!fdv) return J({ error: "要鑰匙或手機識別碼", badKey: true }, 403);
          let first = null; try { first = await hubOf(env).kvGet("free:" + fdv); } catch (e) {}
          if (!first || Date.now() - +first > 7 * 86400e3) return J({ error: "免費期的交易通知已結束(或還沒開始),要鑰匙才能收推播" }, 403);
          // 2026-11-21 使用者「全改」(檢查 c):限次數出錯 → 放行(fail open,只記 log);免費期檢查照舊
          let g = { ok: true }; try { g = await hubOf(env).rateHit("pushsub", request.headers.get("CF-Connecting-IP") || "?", 5, 600e3); } catch (e) { console.log("push=sub 限次數出錯,先放行 " + String(e && e.message || e).slice(0, 120)); }
          if (!g.ok) return J({ error: "太頻繁,10 分鐘後再試" }, 429);
        }
        return J(await hubOf(env).pushSubPut({ id, endpoint: ep, k: KI ? kq : "", dv: KI ? "" : fdv, made: Date.now() })); }
      if (pq === "unsub") return J(await hubOf(env).pushSubDel(id));
      if (pq === "last") {
        const s = (await hubOf(env).pushSubs()).find(x => x.id === id); if (!s) return J({ items: [] });
        const tier = await pushTier(env, s), all = (await hubOf(env).logGet(ymdOf(twNow()))).filter(x => pushCanSee(tier, x));
        const now = hhmmOf(twNow()), m = +now.slice(0, 2) * 60 + +now.slice(3) - 3, since = String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
        const recent = all.filter(x => (x.t || "") >= since).slice(0, 3);
        // 2026-11-22 使用者選 A:不是 owner 的推播內容把「未進場」改回原本的進場(虛擬交易);owner 照舊(本來就不推未進場)
        return J({ items: (recent.length ? recent : all.slice(0, 1)).map(x => tier === "owner" ? x : unSkip(x)).map(x => ({ title: x.title, body: x.body, key: x._k || x.title })) });
      }
      return J({ error: "push=key / sub / unsub / last" }, 400);
    }
    if (env && env.KEYS_REQUIRED === "1" && !KI && !pushOk && !url.searchParams.get("gh")) return J({ error: "要帶鑰匙(k)", badKey: true, needKey: true }, 403);
    // 寫入 / 下單類:只有 owner 鑰匙或中繼金鑰可以用(看盤版 viewer 鑰匙不行)
    // 2026-10-29 安全修補:拿掉「KV 讀 keys:owners 失敗 / 沒有 keys:owners 就放行」—— KV 一出錯外人就能塞假訊號、下單。
    //   owner 鑰匙已上線(交接說明:兩支手機都輸入 owner 鑰匙;App 用 owner 鑰匙讀 judge.js),中繼 / engine 都帶 X-Push-Key,所以一律要鑰匙,不再讀 KV
    const ownerOk = async () => ownerR;
    const ownerW = async () => pushOk || (ownerKI && !(KI && KI.emoP));   // 2026-11-11 22:42 使用者「全改」:下單 / 寫通知 / 刪通知要「真的」owner(緊急模式自動認出來的不行)

    // ── 第五條路:?bars=YYYY-MM-DD[&codes=…][&since=HH:MM] → 雲端 1 分K ──
    const bd = url.searchParams.get("bars");
    if (bd === "snap") {
      // 手動 / 補救:現在就存一個快照(這一分鐘已經有就不重存)。手機發現雲端 K 落後 2 分鐘以上會呼叫,Cron 沒跑也不會斷
      if (!env || !env.LOGS) return J({ error: "Worker 還沒綁定 KV(LOGS)" }, 503);
      try {
        const t = twNow(); const k = `bar:${ymdOf(t)}:${hhmmOf(t)}`;
        if (await snapHas(env, k)) return J({ ok: true, msg: "這一分鐘已有快照 " + k });
        const r = await snapshotBars(env, false);   // 手動補救只存開頭那一筆,不等 :30 / :56
        return J({ ok: true, msg: r });
      } catch (e) { return J({ ok: false, error: String(e && e.stack || e) }, 500); }
    }
    // 2026-10-22 09:10 檢查(友達 / 時碩缺 09:02、09:07 兩根):?barsraw=today&code=2409 → 每個快照 / 子快照裡這檔的原始 [z, v, y, t],只讀、查問題用
    const br = url.searchParams.get("barsraw");
    if (br) {
      if (!ownerR) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);   // 2026-11-21 使用者「全改」(檢查 W4):查問題用,一次最多 120 次讀取、沒快取 → 不給外人用
      if (!env || !env.LOGS) return J({ error: "Worker 還沒綁定 KV(LOGS)" }, 503);
      const d = br === "today" ? ymdOf(twNow()) : br, code = url.searchParams.get("code") || "";
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || !code) return J({ error: "要 barsraw=YYYY-MM-DD|today&code=代碼" }, 400);
      const from = url.searchParams.get("from") || "00:00", to = url.searchParams.get("to") || "99:99";
      const keys = [];
      const meta = {};   // 2026-10-22 12:10 不 list(KV 一天 list 上限),照鍵名直接讀,metadata 用 getWithMetadata
      for (const k of [...minuteKeys(d, "bar", from), ...minuteKeys(d, "bas", from)]) if (k.slice(-5) <= to) keys.push(k);
      keys.sort((a, b) => a.slice(-5) < b.slice(-5) ? -1 : a.slice(-5) > b.slice(-5) ? 1 : (a < b ? -1 : 1));
      const out = [];
      for (const k of keys.slice(0, 120)) {
        let v; try { const r = await env.LOGS.getWithMetadata(k); if (r.metadata) meta[k] = r.metadata; v = JSON.parse(r.value || "null"); } catch (e) { v = null; }
        if (v == null) continue;
        if (k.startsWith("bas:")) (Array.isArray(v) ? v : []).forEach((s, i) => out.push([k + "#" + i, s && s[code] || null]));
        else out.push([k, v && v[code] || null]);
      }
      return J({ d, code, rows: out, meta });
    }
    if (bd) {
      if (!env || !env.LOGS) return J({ error: "Worker 還沒綁定 KV(LOGS)" }, 503);
      const d = bd === "today" ? ymdOf(twNow()) : bd;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return J({ error: "bars 要是 YYYY-MM-DD 或 today" }, 400);
      const codes = (url.searchParams.get("codes") || "").split(",").map(x => x.trim()).filter(Boolean);
      const since = url.searchParams.get("since") || "";
      if (since && !/^\d{2}:\d{2}$/.test(since)) return J({ error: "since 要是 HH:MM" }, 400);
      const ck = new Request(`${url.origin}/__bars?d=${d}&codes=${codes.join(",")}&since=${since}`);
      const cache = caches.default;
      const hit = await cache.match(ck);
      if (hit) { const h = new Headers(hit.headers); for (const [k, v] of Object.entries(CORS)) h.set(k, v); return new Response(hit.body, { status: 200, headers: h }); }
      // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:增量(since)原本快照 snapGet、元大 ybarGet 各一個 Hub 請求 → snapYbars 一個(同一次讀,內容一樣、少一趟反而快);
      //   讀到的元大 K 順便記 1 秒給緊接著來的 ?ybars(見 ybarGetM)
      let yRows = null;
      const comb = since && env.HUB && d >= SNAP_SINCE ? async ks => { const at = Date.now(); let v, r;
        try { [v, r] = await hubOf(env).snapYbars(ks, d, since); } catch (e) { if (!/snapYbars/.test(String(e && e.message || e))) throw e; return kvGetMany(env, ks); }   // 部署那幾秒 Hub 還是舊版 → 照原本分開讀
        yRows = r; ybMemoSet(d, since, r, at); return v; } : null;
      let out; try { out = since ? await dayBars(env, d, codes, since, comb) : await dayBarsFull(env, ctx, url.origin, d, codes); } catch (e) { return J({ error: "雲端 K 讀取失敗:" + String(e && e.message || e).slice(0, 200) }, 503); }   // 2026-11-02 失敗回 503 + 原因(原本整個 Worker 例外 1101)
      // 2026-11-28 使用者「全改一致元大 證交所備援」(判別式任務 #28 ①):中繼推上來的元大 1 分 K(?ybars)蓋過證交所快照拼的,
      //   同一分鐘以元大為準;元大沒有的股票 / 分鐘(中繼斷線、名單外)才用證交所 → 手機、雲端、引擎、回測(kline_yuanta)同一份。回傳 src / yn / ysrc 標記來源
      try { if (env.HUB) {
        const rows = yRows || await ybarGetM(env, d, since), cut = d === ymdOf(twNow()) ? hhmmOf(twNow()) : "99:99", want = codes.length ? new Set(codes) : null, Y = {};
        for (const r of rows) { if (!(r.m < cut)) continue; let o; try { o = JSON.parse(r.bars || "{}"); } catch (e) { continue; }
          for (const c in o) if ((!want || want.has(c)) && Array.isArray(o[c])) (Y[c] = Y[c] || {})[r.m] = [r.m, ...o[c]]; }
        let yn = 0, last = out.last || "";
        for (const c in Y) { const m = {}; for (const b of (out.bars[c] || [])) m[b[0]] = b; Object.assign(m, Y[c]); out.bars[c] = Object.keys(m).sort().map(k => m[k]); yn++;
          const lb = out.bars[c][out.bars[c].length - 1][0]; if (lb > last) last = lb; }
        if (yn) { out.last = last; out.src = "yuanta"; out.yn = yn; }
      } } catch (e) {}
      const body = JSON.stringify(out);
      const resp = new Response(body, { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } });
      const ttl = since ? 2 : 50;   // 2026-12-04 使用者「先1,2」(加快):增量 10 → 2 秒(手機每分鐘開頭每 3 秒問、拿到就停,快取 10 秒會把新的一根擋住)
         // 全天的查詢要讀幾百個鍵,邊緣快取 50 秒;增量的 10 秒(2026-10-23 15:40 原 20 秒;手機每 10 秒問一次,快取 20 秒等於白問一半。KV get 一天約 2.5 萬次 / 支手機 < 10 萬)
      const cached = new Response(body, { status: 200, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": `public, max-age=${ttl}` } });
      if (ctx && ctx.waitUntil) ctx.waitUntil(cache.put(ck, cached)); else await cache.put(ck, cached);
      return resp;
    }

    // ── 2026-11-12 22:06 使用者「那就改用元大參考價來算」:元大清盤參考價(除權息已扣)每天存一份,回測昨收用它
    //   POST ?yref=push {d, ref:{代號: 參考價}}(中繼,要金鑰,變了才推、5 分鐘最多一次);GET ?yref=日期(14:30 save_cloud_bars.py 存進 kline_yuanta/_ref/)
    // ── 2026-11-13 台指期 1 分 K(只收資料):POST ?fbars=push {d, code, bars:[[hm,o,h,l,c,v],…]}(中繼收工推一次,要金鑰);GET ?fbars=日期(14:30 save_cloud_bars.py 存 kline_futures/TXF/)
    const fb = url.searchParams.get("fbars");
    if (fb) {
      if (fb === "push") {
        if (!pushOk) return J({ error: "要金鑰" }, 403);
        let b = {}; try { b = await request.json(); } catch (e) {}
        const d = String(b.d || "").slice(0, 10), rows = Array.isArray(b.bars) ? b.bars.filter(r => Array.isArray(r) && /^\d\d:\d\d$/.test(r[0])).slice(0, 400) : null;
        if (!/^\d{4}-\d\d-\d\d$/.test(d) || !rows) return J({ error: "格式不對" }, 400);
        await hubOf(env).kvPut("fbars:" + d, { code: String(b.code || "").slice(0, 20), bars: rows });
        // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:過去的日子被重推 → 丟掉這個機房快取的那天(過去的日子下面快取 1 小時)
        if (d < ymdOf(twNow())) { try { const pr = caches.default.delete(new Request(`https://twse-proxy.internal/__fbars/${d}`)); if (ctx && ctx.waitUntil) ctx.waitUntil(pr); } catch (e) {} }
        return J({ ok: true, n: rows.length });
      }
      if (!/^\d{4}-\d\d-\d\d$/.test(fb)) return J({ error: "日期格式 YYYY-MM-DD" }, 400);
      // 2026-12-04 使用者「額度能安全」:台指期 1 分 K 讀取放邊緣快取 8 秒(公開資料,每分鐘才多一根;手機 / 背景服務同時問只讀一次 Hub)
      const fck = new Request(`https://twse-proxy.internal/__fbars/${fb}`), fcc = caches.default;
      try { const hit = await fcc.match(fck); if (hit) return new Response(hit.body, { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } }); } catch (e) {}
      const fo = { d: fb, ...((await hubOf(env).kvGet("fbars:" + fb)) || { bars: [] }) };
      // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:過去的日子(台灣日期 < 今天)中繼不會再推(重推時上面會丟掉快取)→ 快取 1 小時;今天照舊 8 秒。
      //   App 找台指期昨收(往前一天一天找)、背景存 20 天大盤圖都在讀過去的日子
      const fttl = fb < ymdOf(twNow()) ? 3600 : 8;
      try { const pr = fcc.put(fck, new Response(JSON.stringify(fo), { headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": `public, max-age=${fttl}` } })); if (ctx && ctx.waitUntil) ctx.waitUntil(pr); else await pr; } catch (e) {}
      return J(fo);
    }
    // ── 2026-11-28 使用者「回測要的資料趁早準備」:每檔每分鐘內外盤量(中繼把逐筆 InOutFlag 彙整後推,40 檔一包)
    //   POST ?iobars=push {d, part, n, bars:{代號:[[HH:MM,量0,量1,量2,量3,筆數],…]}}(要金鑰);GET ?iobars=日期(合併各包);GET ?iobars=days(有哪些日子)
    const io = url.searchParams.get("iobars");
    if (io) {
      if (!env || !env.HUB) return J({ error: "沒有 Hub" }, 503);
      const hub = hubOf(env);
      if (io === "push") {
        if (!pushOk) return J({ error: "要金鑰" }, 403);
        let b = {}; try { b = await request.json(); } catch (e) {}
        const d = String(b.d || "").slice(0, 10), part = +b.part, n = +b.n;
        if (!/^\d{4}-\d\d-\d\d$/.test(d) || !(part >= 0) || !(n > 0) || part >= n || n > 50 || !b.bars || typeof b.bars !== "object") return J({ error: "格式不對" }, 400);
        await hub.kvPut(`io:${d}:${part}`, b.bars); await hub.kvPut(`io:${d}`, { n, at: Date.now() });
        const ds = (await hub.kvGet("iodays")) || []; if (!ds.includes(d)) { ds.push(d); ds.sort(); await hub.kvPut("iodays", ds.slice(-60)); }
        return J({ ok: true, d, part, n });
      }
      if (io === "days") return J({ days: (await hub.kvGet("iodays")) || [] });
      if (!/^\d{4}-\d\d-\d\d$/.test(io)) return J({ error: "iobars 要 push / days / YYYY-MM-DD" }, 400);
      const m = (await hub.kvGet("io:" + io)) || { n: 0 }, bars = {};
      for (let i = 0; i < m.n; i++) Object.assign(bars, (await hub.kvGet(`io:${io}:${i}`)) || {});
      return J({ d: io, n: m.n, cols: ["time", "v0", "v1", "v2", "v3", "ticks"], bars });
    }
    const yr = url.searchParams.get("yref");
    if (yr) {
      if (yr === "push") {
        if (!pushOk) return J({ error: "要金鑰" }, 403);
        let b = {}; try { b = await request.json(); } catch (e) {}
        const d = String(b.d || "").slice(0, 10), ref = b.ref && typeof b.ref === "object" ? b.ref : null;
        if (!/^\d{4}-\d\d-\d\d$/.test(d) || !ref) return J({ error: "格式不對" }, 400);
        const o = (await hubOf(env).kvGet("yref:" + d)) || {}; let n = 0;
        for (const c in ref) { const v = +ref[c]; if (/^\d{4,6}[A-Z]?$/.test(c) && v > 0) { o[c] = v; n++; } }
        await hubOf(env).kvPut("yref:" + d, o); return J({ ok: true, n, total: Object.keys(o).length });
      }
      if (!/^\d{4}-\d\d-\d\d$/.test(yr)) return J({ error: "日期格式 YYYY-MM-DD" }, 400);
      return J({ d: yr, ref: (await hubOf(env).kvGet("yref:" + yr)) || {} });
    }
    // ── 2026-10-29 當沖額度(使用者「我說的可用資金是訊息右上那個」):POST ?quota=push {d,hm,fill,work,total}(中繼程式每 ~30 秒,要金鑰);
    //    GET ?quota=get → 最近一筆(邊緣快取 10 秒);手機訊息右上角「資金」= total − fill − work − hold ──
    const qt = url.searchParams.get("quota");
    if (qt) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      if (qt === "push") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!env.YT_PUSH_KEY || request.headers.get("X-Push-Key") !== env.YT_PUSH_KEY) return J({ error: "金鑰不對" }, 403);
        let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
        if (!b || !/^\d{4}-\d{2}-\d{2}$/.test(b.d || "")) return J({ error: "要有 d(YYYY-MM-DD)" }, 400);
        await hubOf(env).kvPut("quota", { d: b.d, hm: String(b.hm || ""), fill: +b.fill || 0, work: +b.work || 0, hold: +b.hold || 0, total: +b.total || 0, at: Date.now() });   // 2026-11-02 hold = 還沒平倉部位 × 漲停價(元大先扣)
        return J({ ok: true });
      }
      // 2026-11-21 使用者「全改」(檢查 W3):當沖額度是你元大帳戶的錢 → 只給中繼金鑰 / owner 鑰匙;看盤版 / 免費回空的 {}(App 沒拿到就用自己算的,不跳鑰匙視窗)
      const v = ownerR ? await hubOf(env).kvGet("quota") : null;
      return new Response(JSON.stringify(v || {}), { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "private, max-age=10" } });
    }

    // ── 2026-10-30 11:08(實際時間)電腦開盤前資格複檢(tools/yuanta_bridge/elig.py;使用者「該如何避免再次出現這問題」→「2道都做」):
    //    POST ?elig=push {d, hm, disposed, attention, nodt, noshort, …}(中繼金鑰)/ GET ?elig=get → 手機把這些股票從監控拿掉(不靠 GitHub 排程)
    if (url.searchParams.get("usmkt")) {   // 2026-11-06 美股四大指數(當沖通知欄;公開資料不用鑰匙)
      const v = await usGet(env, url.searchParams.get("usmkt") === "force" && ownerR);   // 2026-11-21 使用者「全改」(檢查 W4):force(不管快取重抓 6 個指數 × 2 次)只給 owner / 中繼,其他當 get
      return new Response(JSON.stringify(v || {}), { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=60" } });
    }
    // 2026-11-06 名單外手動成交的股票(中繼 extra_add 補好 K 後推上來):POST ?extra=push {d, codes:[{code,name,market,prev}]}(中繼金鑰)/ GET ?extra=get → 手機也加進名單
    // 2026-11-07 14:32 使用者「資訊 … 增加一個按鍵 … 名為 檢討 … 檢討一下今天的輸贏 或者是有什麼重大發現」→ A+B:
    //   A = 電腦 13:3x 收盤後自己算的數字:POST ?review=push {d, auto:{…}}(中繼金鑰);B = 每天 Claude 排程寫的重大發現(私人庫 Stock-logic review/<日期>.json)
    //   GET ?review=get[&d=](owner 鑰匙 / 中繼金鑰)→ {d, auto, notes};不給 d = 最近一天
    // ── 2026-11-13 15:15 使用者「能統一在雲端 再讓手機讀取嗎」→「改」:虛擬明細唯一來源(電腦引擎每平倉一筆推一次今天全部虛擬成交 + 淨輸贏)
    //   POST ?vdone=push {d, list, fin}(中繼金鑰);GET ?vdone=日期(有鑰匙就給,虛擬數字看盤版也看得到);沒有 vdone 的舊日子用檢討的 auto.list(同一份)
    const vdq = url.searchParams.get("vdone");
    if (vdq) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      if (vdq === "push") {
        if (!pushOk) return J({ error: "要金鑰" }, 403);
        let b = {}; try { b = await request.json(); } catch (e) {}
        const d = String(b.d || "").slice(0, 10); if (!/^\d{4}-\d\d-\d\d$/.test(d) || !Array.isArray(b.list)) return J({ error: "格式不對" }, 400);
        const K = ["rs", "code", "name", "side", "t", "e", "xt", "x", "lots", "net", "why"];
        const list = b.list.slice(0, 300).map(c => { const o = {}; for (const k of K) if (c && c[k] != null) o[k] = c[k]; return o; });
        await hubOf(env).kvPut("vdone:" + d, { list, fin: !!b.fin, at: Date.now() }); return J({ ok: true, n: list.length });
      }
      if (!/^\d{4}-\d\d-\d\d$/.test(vdq)) return J({ error: "日期格式 YYYY-MM-DD" }, 400);
      if (!pushOk && !KI) return J({ error: "要鑰匙", badKey: true }, 403);
      let v = await hubOf(env).kvGet("vdone:" + vdq);
      if (!v) { const r = await hubOf(env).kvGet("review:" + vdq); const L = r && r.auto && r.auto.list; if (Array.isArray(L)) v = { list: L.filter(c => !c.over), fin: true }; }
      const tw = ymdOf(twNow());
      return J({ d: vdq, has: !!(v && Array.isArray(v.list) && v.list.length), list: (v && v.list) || [], fin: !!(v && v.fin) || vdq < tw });
    }
    // 2026-12-18 使用者「以後盤中 虛擬都是改進版」:電腦引擎每分鐘算今天的改進版虛擬(主導$ 12 檔分級張數、照規則出場、2.8 萬停進 / 4 萬全平),有變才推
    //   POST ?vimp=push {d, log, bt, stop_new, close_all}(中繼金鑰)/ GET ?vimp=日期(有鑰匙就給)→ App 虛擬模式今天讀這份(卡片格式同 app/log_backfill.json / bt_fill.json)
    // 2026-12-23 18:57 使用者「改」:虛擬A(時時監控版虛擬)?vssm= 和 ?vimp= 同一套,存 vssm:<日>
    // 2026-12-30 14:54 使用者「改」:虛擬C(A/B 互補版)盤中即時 ?vmix= 同一套,存 vmix:<日>(引擎 mix_live.py 每分鐘合成)
    // 2027-01-02 13:49 使用者「好 改」:虛擬F(原本進場 + 保利 + 停損一檔後不追同方向)?vmxf= 同一套,存 vmxf:<日>(收盤 13:26 算一次)
    const vsK = url.searchParams.get("vssm") ? "vssm" : url.searchParams.get("vmix") ? "vmix" : url.searchParams.get("vmxf") ? "vmxf" : url.searchParams.get("vmxg") ? "vmxg" : "vimp";   // 2027-01-02 16:07 虛擬G ?vmxg=
    const vmq = url.searchParams.get("vimp") || url.searchParams.get("vssm") || url.searchParams.get("vmix") || url.searchParams.get("vmxf") || url.searchParams.get("vmxg");
    if (vmq) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      if (vmq === "push") {
        if (!pushOk) return J({ error: "要金鑰" }, 403);
        let b = {}; try { b = await request.json(); } catch (e) {}
        const d = String(b.d || "").slice(0, 10); if (!/^\d{4}-\d\d-\d\d$/.test(d) || !Array.isArray(b.log) || !Array.isArray(b.bt)) return J({ error: "格式不對" }, 400);
        const K = ["t", "title", "body", "kind", "bt", "vnet", "why", "typ"];
        const cl = L => L.slice(0, 200).map(c => { const o = {}; for (const k of K) if (c && c[k] != null) o[k] = typeof c[k] === "string" ? c[k].slice(0, 200) : c[k]; return o; });
        await hubOf(env).kvPut(vsK + ":" + d, { log: cl(b.log), bt: cl(b.bt), stop_new: b.stop_new || null, close_all: b.close_all || null, at: Date.now() }); return J({ ok: true });
      }
      if (!/^\d{4}-\d\d-\d\d$/.test(vmq)) return J({ error: "日期格式 YYYY-MM-DD" }, 400);
      if (!pushOk && !KI) return J({ error: "要鑰匙", badKey: true }, 403);
      const v = await hubOf(env).kvGet(vsK + ":" + vmq);
      return J({ d: vmq, has: !!v, log: (v && v.log) || [], bt: (v && v.bt) || [], stop_new: (v && v.stop_new) || null, close_all: (v && v.close_all) || null, at: (v && v.at) || 0 });
    }
    const rvq = url.searchParams.get("review");
    if (rvq) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      if (rvq === "push") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!pushOk) return J({ error: "金鑰不對" }, 403);
        let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
        if (!b || !/^\d{4}-\d{2}-\d{2}$/.test(b.d || "")) return J({ error: "要有 d(YYYY-MM-DD)" }, 400);
        const body = JSON.stringify(b.auto || {}); if (body.length > 20000) return J({ error: "太大" }, 413);
        await hubOf(env).kvPut("review:" + b.d, { d: b.d, at: Date.now(), auto: b.auto || {} });
        const last = await hubOf(env).kvGet("review:last"); if (!last || !last.d || last.d <= b.d) await hubOf(env).kvPut("review:last", { d: b.d, prev: last && last.d && last.d < b.d ? last.d : ((last && last.prev) || "") });
        return J({ ok: true });
      }
      // 2026-11-10 15:07 使用者「虛擬寫虛擬的檢討 不可透露判別式的密碼 / 元大寫元大的檢討 永久會員 說判別式沒關係」→「改」:
      //   重大發現分兩份 notes.real(元大,可寫判別式條件)/ notes.virt(虛擬,不寫判別式條件、門檻、參數);舊格式 {findings, tomorrow} 當元大那份
      //   owner 鑰匙 / 中繼金鑰 → 全部;看盤版鑰匙 → 只給虛擬數字 + notes.virt(元大那份和舊格式都不給)
      const rvOwner = pushOk || (KI && KI.role === "owner");
      if (!rvOwner && !(KI && KI.on)) return J({ error: "要鑰匙", badKey: !KI }, 403);
      // 2026-11-07 14:56 使用者「統一14.00顯示A+B 一直顯示到下一則最新的A+B出現」:今天的檢討 14:00 起、而且重大發現(B)也寫好了才放出來
      //   (B 沒寫好最晚等到 15:00 就只放 A);在那之前一律給上一份
      const rvNotes = async dd => { try { if (env.GH_TOKEN) { const r = await ghRaw(env, `review/${dd}.json`, GH_REF, 60, GH_REPO_LOGIC); if (r.ok) return await r.json(); } } catch (e) {} return null; };
      let d = url.searchParams.get("d") || "", notes = null, held = false;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) {
        const last = await hubOf(env).kvGet("review:last"); d = (last && last.d) || "";
        const tt = new Date(Date.now() + 8 * 3600e3), td = tt.toISOString().slice(0, 10), thm = tt.toISOString().slice(11, 16);
        if (d && d >= td) { notes = thm >= "14:00" ? await rvNotes(d) : null;
          if (thm < "14:00" || (!notes && thm < "15:00")) { d = (last && last.prev) || ""; notes = null; held = true; } }
      }
      if (!d) return J({ d: "", auto: null, notes: null });
      const v = await hubOf(env).kvGet("review:" + d);
      if (!notes) notes = await rvNotes(d);
      if (!rvOwner) notes = notes && notes.virt ? { virt: notes.virt } : null;
      return new Response(JSON.stringify({ d, auto: (v && v.auto) || null, at: (v && v.at) || 0, notes }), { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
    }
    const exq = url.searchParams.get("extra");
    if (exq) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      if (exq === "push") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!env.YT_PUSH_KEY || request.headers.get("X-Push-Key") !== env.YT_PUSH_KEY) return J({ error: "金鑰不對" }, 403);
        let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
        if (!b || !/^\d{4}-\d{2}-\d{2}$/.test(b.d || "")) return J({ error: "要有 d(YYYY-MM-DD)" }, 400);
        const codes = (Array.isArray(b.codes) ? b.codes : []).filter(x => x && /^[1-9]\d{3}$/.test(String(x.code))).slice(0, 50)
          .map(x => ({ code: String(x.code), name: String(x.name || x.code).slice(0, 12), market: x.market === "tpex" ? "tpex" : "twse", prev: +x.prev || null, at: String(x.at || "").slice(0, 5) }));
        await hubOf(env).kvPut("extra", { d: b.d, codes });
        return J({ ok: true, n: codes.length });
      }
      // 2026-11-21 使用者「全改」(檢查 W3):名單外手動成交的股票 = 你的真實交易 → 沒鑰匙回空的 {};看盤鑰匙只給代號 / 名稱 / 市場 / 昨收(App 加進名單用),不給成交時間;owner / 中繼全部
      // 2026-11-21 使用者「全改」(檢查 d):沒鑰匙回 {} → 免費 / iPhone 網頁版名單少了名單外成交的股票 → 沒鑰匙也給和看盤鑰匙一樣的精簡版(代號 / 名稱 / 市場 / 昨收,沒有成交時間)
      // 2026-11-21 使用者「改回」:上面「檢查 d」改回 → 沒鑰匙照「檢查 W3」回 {}(不給資料);看盤鑰匙照舊精簡版(代號 / 名稱 / 市場 / 昨收,沒有成交時間 / 金額);owner / 中繼全部
      if (!KI && !pushOk) return new Response("{}", { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "private, max-age=30" } });
      const v = await hubOf(env).kvGet("extra");
      const out = v && !ownerR ? { d: v.d, codes: (Array.isArray(v.codes) ? v.codes : []).map(x => ({ code: x.code, name: x.name, market: x.market, prev: x.prev })) } : v;
      return new Response(JSON.stringify(out || {}), { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "private, max-age=30" } });
    }
    const el = url.searchParams.get("elig");
    if (el) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      if (el === "push") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!env.YT_PUSH_KEY || request.headers.get("X-Push-Key") !== env.YT_PUSH_KEY) return J({ error: "金鑰不對" }, 403);
        let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
        if (!b || !/^\d{4}-\d{2}-\d{2}$/.test(b.d || "")) return J({ error: "要有 d(YYYY-MM-DD)" }, 400);
        const lst = k => Array.isArray(b[k]) ? b[k].map(String).filter(x => /^[1-9]\d{3}$/.test(x)).slice(0, 300) : [];
        await hubOf(env).kvPut("elig", { d: b.d, hm: String(b.hm || "").slice(0, 8), at: +b.at || Date.now(), pool_date: String(b.pool_date || "").slice(0, 10), n_pool: +b.n_pool || 0,
          disposed: lst("disposed"), attention: lst("attention"), nodt: lst("nodt"), noshort: lst("noshort"), all_disposed: lst("all_disposed"), src: (Array.isArray(b.src) ? b.src : []).map(x => String(x).slice(0, 60)).slice(0, 12), err: (Array.isArray(b.err) ? b.err : []).map(x => String(x).slice(0, 120)).slice(0, 8) });
        return J({ ok: true });
      }
      const v = await hubOf(env).kvGet("elig");
      return new Response(JSON.stringify(v || {}), { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=60" } });
    }

    // ── 2026-10-29 公式在電腦(engine.py):POST ?engine=push {d, hm, on, n}(每分鐘心跳,中繼金鑰)/ GET ?engine=get → 手機看到 3 分鐘內的心跳就不自己發通知、只收雲端的 ──
    const eg = url.searchParams.get("engine");
    if (eg) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      if (eg === "push") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!env.YT_PUSH_KEY || request.headers.get("X-Push-Key") !== env.YT_PUSH_KEY) return J({ error: "金鑰不對" }, 403);
        let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
        if (!b || !/^\d{4}-\d{2}-\d{2}$/.test(b.d || "")) return J({ error: "要有 d(YYYY-MM-DD)" }, 400);
        // 2026-11-21 使用者「改 1」:心跳多帶 caps = {"四":[代碼…],"五","六3","八","九","一2"}(今天各有上限的判別式已進的股票,超額不算)→ 一起存。
        //   只收這 6 個判別式;值要是陣列,代碼符合 ^[0-9A-Z]{4,6}$、每個最多 30 檔;不合格的丟掉(不讓整個心跳失敗);沒帶 caps 的舊心跳照舊(不存 caps)
        let caps = null;
        if (b.caps && typeof b.caps === "object" && !Array.isArray(b.caps)) { caps = {};
          for (const rk of ["四", "五", "六3", "八", "九", "一2", "六4", "六5", "六6", "七2", "十2"])   // 2026-12-05 加 十2(開高走低,一天最多 3 檔)   // 2026-11-30 加 七2(一天最多 8 檔)   // 2026-11-27 加 六4(一天最多 5 檔)   // 2026-11-28 #36 加 六5
           { const a = b.caps[rk]; if (!Array.isArray(a)) continue;
            caps[rk] = [...new Set(a.map(x => typeof x === "number" ? String(x) : x).filter(x => typeof x === "string" && /^[0-9A-Z]{4,6}$/.test(x)))].slice(0, 30); } }
        await hubOf(env).kvPut("engine", { d: b.d, hm: String(b.hm || ""), on: b.on ? 1 : 0, n: +b.n || 0, msg: String(b.msg || "").slice(0, 120), ver: String(b.ver || "").slice(0, 16), stale: b.stale ? 1 : 0, at: Date.now(), ...(caps ? { caps } : {}), ...(Number.isFinite(+b.entN) && +b.entN >= 0 ? { entN: Math.min(999, Math.floor(+b.entN)) } : {}), ...(/^\d\d:\d\d$/.test(String(b.vrv9 || "")) ? { vrv9: String(b.vrv9) } : {}) });   // 2026-11-27 ⑨ 當天第一次反轉平時間(手機 vrv9At)   // 2026-10-29 23:50 多存規則版本 / 規則舊(手機警示用)
        return J({ ok: true });
      }
      // 2026-11-21 使用者「全改」(檢查 W3):中繼金鑰 / owner 鑰匙 → 全部;其他(看盤版、免費、排程查心跳)不給規則版本(ver、msg 裡的「規則…」)
      const v = await hubOf(env).kvGet("engine");
      // 2026-11-21 使用者「改 1」:caps(各上限判別式今天已進的股票)→ owner / 中繼照舊全部;有鑰匙的(看盤 / 夥伴 / 管理)也給(手機背景要用);沒鑰匙的不給
      const out = v && !ownerR ? { d: v.d, hm: v.hm, on: v.on, at: v.at, stale: v.stale, n: v.n, msg: String(v.msg || "").replace(/\s*規則\S*/g, ""), ...(KI && v.caps ? { caps: v.caps } : {}), ...(KI && v.entN != null ? { entN: v.entN } : {}) } : v;   // 2026-11-21 協調者:msg(每輪秒數 / 事件數 / ⏱ 各段秒數)和監控檔數照給(週一量測排程讀公開心跳;不是帳戶資料),只拿掉規則版本
      return new Response(JSON.stringify(out || {}), { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "private, max-age=20" } });
    }

    // ── 自動當沖夥伴版:「夥伴加入」真的接上電腦(2026-11-17 使用者「1 選 a,2 開始 先畫流程」→「改」)──
    //   管理鑰匙(role mgr,電腦 fam_agent.py mgrkey 發):只給「夥伴加入」App 用,綁第一支手機(dv);只能用 ?fam= 和 ?acfg=,不能下單、不能讀主導$ 的交易
    //   GET  ?fam=pub              (管理鑰匙)→ {jwk} 電腦的公開鎖(手機用它加密帳密,只有電腦的私鑰解得開)
    //   POST ?fam=pub {jwk}         (中繼金鑰)→ 電腦登記公開鎖
    //   POST ?fam=add {name, enc, cfg}(管理鑰匙)→ 待辦 famjob:<name>(enc 雲端解不開)、cfg 寫進 acfg:<name>、名冊 fams[name] = {st:"wait"}
    //   GET  ?fam=jobs             (中繼金鑰)→ {jobs:[{op:"add"|"del", name, enc?}]}
    //   POST ?fam=done {name}       (中繼金鑰)→ 刪掉那筆待辦(電腦拿走了)
    //   POST ?fam=status {name, st, msg}(中繼金鑰)→ 名冊更新;st = "run" 且還沒有看盤金鑰 → 發一把 fa11(acct = name,只看得到自己)
    //   GET  ?fam=list             (管理鑰匙)→ {fams:[{name, st, msg, at, key, cfg}]}(key = 看盤金鑰,手機只畫成 QR、不顯示)
    //   POST ?fam=del {name}        (管理鑰匙)→ 待辦 del(電腦停掉他的交易程式)、看盤金鑰停用、名冊標「移除中」
    // ── 2026-11-21 使用者「你先在程式裡 安排抓BUG程式」:夥伴看盤 / 夥伴加入 出錯或當掉 → 自動送到這裡記下來(Claude 直接讀,不用截圖)
    //   POST ?pbug=put {app, ver, kind, msg, stack, dev, page}(不用鑰匙;同一個 IP 10 分鐘最多 30 筆;每筆最多 2,000 字;看起來像鑰匙的字串先遮掉)
    //   GET  ?pbug=list[&n=50]  → 最近的錯誤(新的在前,最多 300 筆;內容已遮鑰匙,不含帳密 / 交易資料)
    //   ⚠ 用 pbug(partner bug):?bug= 是名揚四海主程式原本的「長按燈上傳紀錄」(在下面),不能搶
    const bugQ = url.searchParams.get("pbug");
    if (bugQ === "put" || bugQ === "list") {
      if (!env || !env.HUB) return J({ error: "沒有 Hub" }, 503);
      const hub = hubOf(env);
      const scrub = scrubText;   // 2026-11-21 使用者「改 A」(A3):pbug 照舊遮「已解析的欄位值」→ 用文字版 scrubText(scrubKeys 現在會先試著當 JSON 解析)
      if (bugQ === "list") { let L = null; try { L = await hub.kvGet("bugs"); } catch (e) {} const n = Math.min(300, Math.max(1, +url.searchParams.get("n") || 50));
        return J({ ok: true, bugs: (Array.isArray(L) ? L : []).slice(-n).reverse() }); }
      if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
      // 2026-11-21 使用者「全改」(檢查 W2):原本每個請求寫一列 bugrate:<時段>:<IP> 永遠不刪 → 改用 Hub 的 rl 表(一天後自動清,也順便清掉舊的 bugrate 列);
      //   夥伴看盤 / 夥伴加入出錯時常常還沒輸入鑰匙,所以照舊不要鑰匙,但同一個 IP 10 分鐘最多 30 筆、全部加起來 10 分鐘最多 200 筆
      const ip = request.headers.get("CF-Connecting-IP") || "?";
      // 2026-11-21 使用者「全改」(檢查 c):Hub 限次數本身出錯(例如改版中舊的 Durable Object 還沒有 rl 表)→ 放行(fail open,只記 log),不要整個擋掉;大小上限照舊
      let c = { ok: true }, cg = { ok: true }; try { c = await hub.rateHit("pbug", ip, 30, 600e3); if (c.ok) cg = await hub.rateHit("pbug", "*", 200, 600e3); } catch (e) { console.log("pbug 限次數出錯,先放行 " + String(e && e.message || e).slice(0, 120)); }
      if (!c.ok || !cg.ok) return J({ error: "太多了,10 分鐘後再送" }, 429);
      let b = null; try { b = await request.json(); } catch (e) {}
      if (!b || typeof b !== "object") return J({ error: "內容不對" }, 400);
      const cut = (x, n) => scrub(x).slice(0, n);
      const rec = { t: new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 19).replace("T", " "), app: cut(b.app, 20), ver: cut(b.ver, 20), kind: cut(b.kind, 20),
        msg: cut(b.msg, 500), stack: cut(b.stack, 2000), dev: cut(b.dev, 120), page: cut(b.page, 120) };
      await hub.listPush("bugs", rec, 300);
      return J({ ok: true });
    }

    const famQ = url.searchParams.get("fam");
    if (famQ) {
      if (!env || !env.HUB || !env.LOGS) return J({ error: "Worker 還沒綁定 Hub / KV" }, 503);
      const hub = hubOf(env), pushF = pushOk;
      const L0 = async () => { let L = null; try { L = await hub.kvGet("fams"); } catch (e) {} return L && typeof L === "object" ? L : {}; };
      const body = async () => { try { const b = await request.json(); return b && typeof b === "object" ? b : null; } catch (e) { return null; } };
      if (famQ === "pub") {
        if (request.method === "POST") { if (!pushF) return J({ error: "要中繼金鑰" }, 403); const b = await body(); if (!b || !b.jwk || b.jwk.kty !== "RSA" || !b.jwk.n || !b.jwk.e) return J({ error: "jwk 不對" }, 400);
          await hub.kvPut("fampub", { jwk: { kty: "RSA", n: String(b.jwk.n), e: String(b.jwk.e), alg: "RSA-OAEP-256", ext: true }, at: Date.now() }); return J({ ok: true }); }
        if (!mgrKI && !pushF) return J({ error: "要夥伴加入的管理鑰匙", badKey: !KI }, 403);
        const v = await hub.kvGet("fampub"); return v ? J({ ok: true, ...v }) : J({ error: "電腦的夥伴服務還沒裝(電腦執行 python fam_agent.py install)" }, 404);
      }
      if (famQ === "jobs" || famQ === "done" || famQ === "status") {
        if (!pushF) return J({ error: "要中繼金鑰" }, 403);
        if (famQ === "jobs") { const L = await L0(), jobs = []; for (const n of Object.keys(L)) { const j = await hub.kvGet("famjob:" + n); if (j) jobs.push({ name: n, ...j }); } await hub.kvPut("famseen", Date.now());
          const watch = Object.entries(L).filter(([n, o]) => o.st === "pc").map(([n, o]) => ({ name: n, at: o.since || o.at || 0 }));   // 漏洞檢查 3:電腦夥伴服務重開 → 接著看還在「設定中」的夥伴
          return J({ ok: true, jobs, watch }); }
        const b = await body(); const n = b && String(b.name || ""); if (!ACCT_RE.test(n || "")) return J({ error: "name 不對" }, 400);
        if (famQ === "done") { await hub.kvPut("famjob:" + n, null); return J({ ok: true }); }
        const L = await L0(); const o0 = L[n]; if (!o0) return J({ ok: true, skip: "沒有這個夥伴" });   // 2026-11-21 漏洞檢查 3:不認得的名字不收
        const p = { st: String(b.st || o0.st || "").slice(0, 12), msg: String(b.msg || "").slice(0, 160), at: Date.now() };
        if (p.st === "pc" && b.since) p.since = +b.since || p.at; else if (p.st === "pc" && o0.st !== "pc") p.since = p.at;
        if (b.chk && typeof b.chk === "object") { const c = {}; for (const k of ["acct", "cert", "api"]) if (["y", "n", "w"].includes(b.chk[k])) c[k] = b.chk[k]; p.chk = c; }   // 2026-11-18 電腦自動檢查:帳號密碼 / 憑證 / API
        const offKey = async k => { if (!k) return; try { const r = await keyInfo(env, k); if (r) { r.on = false; await env.LOGS.put("key:" + k, JSON.stringify(r)); MC.delete("key:" + k); } } catch (e) {} };
        const o = await hub.famPatch(n, p, false);
        if (!o) return J({ ok: true, skip: "沒有這個夥伴" });
        if (o.st === "gone") { await offKey(o.key); return J({ ok: true }); }   // 電腦停好了:名單拿掉,金鑰(如果還有)也停用
        if (o.skip) return J({ ok: true, skip: "已按移除", st: o.st });
        if (o.st === "run" && !o.key) {   // 登入成功 → 發看盤金鑰(和 ?keys=add {acct} 同一種)
          const k = newKey(FAM_PRE); await env.LOGS.put("key:" + k, JSON.stringify({ name: n, role: "viewer", on: true, made: ymdOf(twNow()), acct: n, by: "夥伴加入" }));
          const o2 = await hub.famPatch(n, { key: k }, true); if (!o2 || o2.skip) await offKey(k); else await acctRegAdd(env, hub, "ptn", n); }   // 2026-11-22 使用者選 A:記進名冊(撞名檢查分得出夥伴 / 家人)   // 同時有兩次回報:只留第一把,這把作廢
        return J({ ok: true, st: o.st });
      }
      if (!mgrKI) return J({ error: KI && KI.role === "mgr" ? "這把管理鑰匙已綁在另一支手機" : "要夥伴加入的管理鑰匙", badKey: true }, 403);
      if (famQ === "list") { const L = await L0(), fams = []; let AC = null; try { AC = await hub.kvGet("accts"); } catch (e) {}
        for (const [n, o] of Object.entries(L)) { let cfg = null, rep = null; try { cfg = await hub.kvGet("acfg:" + n); } catch (e) {}
          // 2026-11-17 打勾:夥伴交易程式最近一次回報(每分鐘 ?pcbk=put 的 info:現在用的設定、套用的是哪一次 cfg_at)
          try { const d = AC && AC[n] && AC[n].d; if (d) { const x = await hub.kvGet(`pcbka:${n}:${d}:info`); if (x && x.v) rep = { at: x.at || 0, v: x.v }; } } catch (e) {}
          fams.push({ name: n, st: o.st || "wait", msg: o.msg || "", at: o.at || 0, key: o.key || "", cfg: cfg || {}, rep, chk: o.chk || {} }); }
        let seen = 0; try { seen = await hub.kvGet("famseen") || 0; } catch (e) {}
        return J({ ok: true, fams, agentAt: seen }); }
      if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
      const b = await body(); const n = b && String(b.name || "").trim(); if (!famNameOk(n)) return J({ error: "名字最多 12 個字,不能有空白、符號,也不能是 . 或 CON 這類電腦保留名" }, 400);
      if (famQ === "del" && mktNow())   /* 2026-11-17 使用者「暫時還是要允許盤中加入新夥伴 畢竟還是要測試」:盤中新增暫時開放(只擋移除) */ return J({ error: famQ === "add" ? "盤中(09:00~13:30)不能新增夥伴,13:30 收盤後再新增" : "盤中(09:00~13:30)不能移除夥伴(他可能還有部位),13:30 收盤後再移除" }, 409);   // 2026-11-17「改 新增夥伴盤中也擋」
      if (famQ === "add") {
        if (typeof b.enc !== "string" || b.enc.length < 100 || b.enc.length > 4000) return J({ error: "加密資料不對" }, 400);
        const L = await L0(); if (L[n] && L[n].st !== "fail") return J({ error: `已經有【${n}】` }, 409);
        // 2026-11-22 使用者選 A:和家人帳號撞名就擋(原本只看夥伴名冊,會蓋掉家人的 acfg:<名字>)
        if (!L[n] && (await famAcctNames(env, hub)).has(nameNorm(n))) return J({ error: DUP_FAM_MSG, dup: "fam" }, 409);
        const c = b.cfg && typeof b.cfg === "object" ? b.cfg : {}, o = {}, bad = [];
        const num = (k, lo, hi) => { if (c[k] == null) return; const v = Math.round(+c[k]); if (!isFinite(v) || v < lo || v > hi) bad.push(k); else o[k] = v; };
        num("max_amount", 1000000, 5000000); num("cap", 100000, 250000); num("max_loss", 5000, 30000); num("kill_loss", 10000, 50000);
        if (c.lot_mode != null) { if ([1, 2, 3].includes(c.lot_mode)) o.lot_mode = c.lot_mode; else bad.push("lot_mode"); }
        if (bad.length) return J({ error: "設定超出範圍:" + bad.join(",") }, 400);
        o.enabled = c.enabled !== false; o.at = Date.now(); o.by = "夥伴加入";   /* 2026-11-18 新增頁就能設自動交易開關 */
        await hub.kvPut("acfg:" + n, o); await hub.kvPut("famjob:" + n, { op: "add", enc: b.enc, at: Date.now() });
        if (!await hub.famAdd(n, { st: "wait", msg: "等電腦來拿", at: Date.now() })) return J({ error: `已經有【${n}】` }, 409); return J({ ok: true });
      }
      if (famQ === "del") {
        const L = await L0(); const o = L[n]; if (!o) return J({ error: `沒有【${n}】` }, 404);
        if (o.key) { try { const r = await keyInfo(env, o.key); if (r) { r.on = false; await env.LOGS.put("key:" + o.key, JSON.stringify(r)); MC.delete("key:" + o.key); } } catch (e) {} }
        await hub.kvPut("famjob:" + n, { op: "del", at: Date.now() }); await hub.famPatch(n, { st: "del", msg: "等電腦停掉", at: Date.now(), key: "" }, false); return J({ ok: true });
      }
      return J({ error: "fam 不對" }, 400);
    }

    // ── 自動當沖夥伴版 §6.1(2026-11-15 使用者「夥伴版 只修改 增加夥伴所有的接口 設定 畫面 不能修改程式的核心邏輯」):夥伴設定雲端下發
    //   GET  ?acfg=get&a=<名字>  → {acct, judges:{判一:true…}, max_amount, cap, max_loss, kill_loss, enabled, at, by}
    //        權限:中繼金鑰 / owner 鑰匙 → 任何人;夥伴 fa11 鑰匙 → 只能讀自己(唯讀);其他 403
    //   POST ?acfg=set&a=<名字> {judges?, max_amount?, cap?, max_loss?, kill_loss?, enabled?, lot_mode?(1|2|3)}(只改有帶的欄位)
    //        權限:只有 owner 鑰匙(要帶 dv、不是緊急模式);中繼金鑰、fa11 鑰匙、其他一律 403
    //   存 Hub acfg:<名字>;中繼只套到「之後的新進場」(見 yuanta_bridge.py acfg_sync),鐵律上限在這裡和中繼兩邊都夾
    const acfgQ = url.searchParams.get("acfg");
    if (acfgQ === "get" || acfgQ === "set") {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      const pushK = !!(env.YT_PUSH_KEY && request.headers.get("X-Push-Key") === env.YT_PUSH_KEY);
      const fam = !!(KI && isFamKey(kq)), mine = fam && KI.acct && ACCT_RE.test(KI.acct) ? KI.acct : "";
      const a = String(url.searchParams.get("a") || mine);
      if (!ACCT_RE.test(a)) return J({ error: "a(夥伴名字)不對" }, 400);
      const hub = hubOf(env);
      if (acfgQ === "get") {
        if (!pushK && !ownerKI && !mgrKI && !(mine && a === mine)) return J({ error: fam ? "只能看自己的設定" : "要中繼金鑰、owner 鑰匙或夥伴鑰匙" }, 403);
        let v = null; try { v = await hub.kvGet("acfg:" + a); } catch (e) {}
        return J({ ok: true, acct: a, ...(v && typeof v === "object" ? v : {}) });
      }
      if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
      if (!mgrKI && (fam || !ownerKI || !dv || KI.emer)) return J({ error: "只有主導$(owner 鑰匙 / 夥伴加入的管理鑰匙)能改夥伴設定" }, 403);
      if (mktNow()) return J({ error: "盤中(09:00~13:30)不能傳送設定,13:30 收盤後再傳" }, 409);   // 2026-11-17 使用者「盤中修改設定 電腦與雲端不可以接受」
      let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
      if (!b || typeof b !== "object") return J({ error: "內容不對" }, 400);
      let cur = null; try { cur = await hub.kvGet("acfg:" + a); } catch (e) {}
      const o = cur && typeof cur === "object" ? { ...cur } : {};
      const JN = ["判一", "判二", "判三", "判四", "判五", "判六", "判七", "判八", "判九", "判十"];   // 2026-11-18 加判十
      if (b.judges != null) {
        if (typeof b.judges !== "object") return J({ error: "judges 要是 {判一:true,…}" }, 400);
        const jj = { ...(o.judges || {}) };
        for (const [k, v] of Object.entries(b.judges)) { if (!JN.includes(k) || typeof v !== "boolean") return J({ error: "judges 只能是判一~判十 true/false" }, 400); jj[k] = v; }
        o.judges = jj;
      }
      const num = (k, lo, hi, lab) => { if (b[k] == null) return ""; const n = Math.round(+b[k]); if (!isFinite(n) || n < lo || n > hi) return `${lab} 要在 ${lo.toLocaleString()}~${hi.toLocaleString()}`; o[k] = n; return ""; };
      const err = num("max_amount", 1000000, 5000000, "當日總額度") || num("cap", 100000, 250000, "多空上限") || num("max_loss", 5000, 30000, "停止新進場虧損") || num("kill_loss", 10000, 50000, "全部平倉虧損");   // 2026-11-17 使用者「多空是10-25」:夥伴多空上限 10~25 萬(原 0~25 萬)
      if (err) return J({ error: err }, 400);
      if (b.enabled != null) { if (typeof b.enabled !== "boolean") return J({ error: "enabled 要是 true/false" }, 400); o.enabled = b.enabled; }
      if (b.lot_mode != null) { if (![1, 2, 3].includes(b.lot_mode)) return J({ error: "lot_mode 要是 1(能買幾張)/ 2(只買 1 張)/ 3(分級照比例縮)" }, 400); o.lot_mode = b.lot_mode; }   // 2026-11-17 夥伴進場張數方式
      o.at = Date.now(); o.by = String(KI.name || "主導$").slice(0, 20);
      await hub.kvPut("acfg:" + a, o);
      return J({ ok: true, acct: a, ...o });
    }

    // ── 2026-11-15 家人帳號(第二階段):?acct=list[&d=] → 每個人今天的 {at, pnl, n, amount, pos 檔數, fills 摘要};
    //   ?acct=get&a=<名字>[&d=][&name=pos|pnl|fills|state|lat|info] → 那個人那天的資料。
    //   權限:中繼金鑰 / owner 鑰匙(電腦版、兩支手機、平板)看全部人;家人鑰匙(fa11…,記錄有 acct)只看得到自己;其他鑰匙不行
    const acq = url.searchParams.get("acct");
    if (acq === "list" || acq === "get") {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      const pushK = !!(env.YT_PUSH_KEY && request.headers.get("X-Push-Key") === env.YT_PUSH_KEY), all = pushK || ownerKI;
      const mine = KI && isFamKey(kq) && KI.acct && ACCT_RE.test(KI.acct) ? KI.acct : "";
      if (!all && !mine) return J({ error: "要 owner 鑰匙或家人鑰匙" }, 403);
      const hub = hubOf(env), d = (url.searchParams.get("d") || ymdOf(twNow())).slice(0, 10);
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return J({ error: "d 不對" }, 400);
      const g = async (a, nm) => { try { const x = await hub.kvGet(`pcbka:${a}:${d}:${nm}`); return x || null; } catch (e) { return null; } };
      if (acq === "get") {
        const a = String(url.searchParams.get("a") || mine);
        if (!ACCT_RE.test(a)) return J({ error: "a(家人名字)不對" }, 400);
        if (!all && a !== mine) return J({ error: "只能看自己的帳號" }, 403);
        const nm = String(url.searchParams.get("name") || "");
        if (nm) { if (!/^(pos|pnl|fills|state|lat|info)$/.test(nm)) return J({ error: "name 不對" }, 400); return J({ acct: a, d, ...((await g(a, nm)) || {}) }); }
        const out = { acct: a, d };
        for (const nm2 of ["pos", "pnl", "fills", "info"]) { const x = await g(a, nm2); if (x) out[nm2] = x.v, out.at = Math.max(out.at || 0, +x.at || 0); }
        return J(out);
      }
      let L = null; try { L = await hub.kvGet("accts"); } catch (e) {}
      const names = Object.keys(L && typeof L === "object" ? L : {}).filter(a => all || a === mine).sort();
      const rows = [];
      for (const a of names) {
        const p = await g(a, "pnl"), ps = await g(a, "pos"), f = await g(a, "fills");
        const fv = f && f.v || {};
        rows.push({ acct: a, last: (L[a] || {}).at || 0, at: Math.max(+(p && p.at) || 0, +(ps && ps.at) || 0),
                    pnl: p && p.v ? p.v.pnl : null, n: p && p.v ? p.v.n : null, amount: p && p.v ? p.v.amount : null,
                    pos: Array.isArray(ps && ps.v) ? ps.v.filter(x => +x.qty > 0).length : null,
                    net: fv.net != null ? fv.net : fv.total != null ? fv.total : null });
      }
      return J({ d, all: !!all, rows });
    }

    // ── 2026-11-12 20:22 使用者「改」(升級 Workers Paid 後物盡其用 1):電腦關鍵資料備份到雲端 ——
    //   POST ?pcbk=put {d, items:{breadth, codes, state, ...}}(中繼金鑰,每分鐘一次,一次全部)→ Hub 存 pcbk:<d>:<name>;GET ?pcbk=get&d=&name=(中繼金鑰或 owner 鑰匙)
    //   回測 / 檢討 / 電腦重灌都用同一份(11/12 兩個對話寬度 / 監控名單不同,結果差很多)
    const pcb = url.searchParams.get("pcbk");
    if (pcb) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      const pushK = !!(env.YT_PUSH_KEY && request.headers.get("X-Push-Key") === env.YT_PUSH_KEY);
      if (pcb === "put") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!pushK) return J({ error: "金鑰不對" }, 403);
        let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
        if (!b || !/^\d{4}-\d{2}-\d{2}$/.test(b.d || "") || !b.items || typeof b.items !== "object") return J({ error: "要有 d 和 items" }, 400);
        if (b.acct != null && b.acct !== "") {   // 2026-11-15 家人帳號的中繼:分人存 pcbka:<名字>:<日期>:<項目>,名冊 accts = {名字: 最後時間}
          const a = String(b.acct); if (!ACCT_RE.test(a)) return J({ error: "acct 不對" }, 400);
          const hub = hubOf(env), at = Date.now(), names = [];
          for (const [k, v] of Object.entries(b.items).slice(0, 8)) {
            if (!/^(pos|pnl|fills|state|lat|info)$/.test(k)) continue;
            const js = JSON.stringify(v); if (js.length > 800000) continue;
            await hub.kvPut(`pcbka:${a}:${b.d}:${k}`, { at, v }); names.push(k);
          }
          let L = null; try { L = await hub.kvGet("accts"); } catch (e) {}
          L = L && typeof L === "object" ? L : {}; L[a] = { at, d: b.d }; await hub.kvPut("accts", L);
          { const job = famPush(env, a, b.d, b.items).catch(e => console.log("夥伴推播 " + String(e && e.message || e).slice(0, 120))); if (ctx && ctx.waitUntil) ctx.waitUntil(job); else await job; }   // 2026-11-21 iPhone 背景推播(不擋電腦的備份)
          return J({ ok: true, acct: a, names });
        }
        const hub = hubOf(env), at = Date.now(), names = [];
        for (const [k, v] of Object.entries(b.items).slice(0, 12)) {
          if (!/^[a-z0-9_]{1,24}$/.test(k)) continue;
          const js = JSON.stringify(v); if (js.length > 800000) continue;
          await hub.kvPut(`pcbk:${b.d}:${k}`, { at, v }); names.push(k);
        }
        await hub.kvPut("pcbkLast", { d: b.d, at, names });
        return J({ ok: true, names });
      }
      if (!(pushK || (KI && KI.role === "owner"))) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);
      const d = (url.searchParams.get("d") || ymdOf(twNow())).slice(0, 10), nm = String(url.searchParams.get("name") || "");
      if (!nm) return J(await hubOf(env).kvGet("pcbkLast") || {});
      if (!/^[a-z0-9_]{1,24}$/.test(nm)) return J({ error: "name 不對" }, 400);
      return J(await hubOf(env).kvGet(`pcbk:${d}:${nm}`) || {});
    }

    // ── 元大中繼(tools/yuanta_bridge):POST ?ybars=push 收 1 分 K;GET ?ybars=today|YYYY-MM-DD[&codes=][&since=] 讀(格式同 ?bars)──
    // 2026-10-22 使用者(元大 SPARK API「先寫好 等營業員回覆」):先只收、只讀給比對用,手機還是讀 ?bars;驗證準了再切換
    const yb = url.searchParams.get("ybars");
    if (yb) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      if (yb === "push") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!env.YT_PUSH_KEY) return J({ error: "Worker 沒有設定 YT_PUSH_KEY 密鑰" }, 503);
        if (request.headers.get("X-Push-Key") !== env.YT_PUSH_KEY) return J({ error: "金鑰不對" }, 403);
        let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
        // 2026-12-04 使用者「再找找有沒有其他吃額度的怪物」:名單外股票回補 5 天 1 分 K 原本一分鐘一個請求(一檔約 1,350 次)→ 可以一次送一整天 rows:[[HH:MM,{代號:[o,h,l,c,v]}],…](一個 Worker 請求、一個 Hub 請求)
        if (b && /^\d{4}-\d{2}-\d{2}$/.test(b.d || "") && Array.isArray(b.rows)) {
          const rows = b.rows.filter(r => Array.isArray(r) && /^\d{2}:\d{2}$/.test(r[0] || "") && r[1] && typeof r[1] === "object").slice(0, 400);
          if (!rows.length) return J({ error: "rows 是空的" }, 400);
          await hubOf(env).ybarPutMany(b.d, rows, !!b.merge); ybMemoDrop(b.d);   // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:本機 1 秒記憶馬上作廢
          return J({ ok: true, rows: rows.length });
        }
        if (!b || !/^\d{4}-\d{2}-\d{2}$/.test(b.d || "") || !/^\d{2}:\d{2}$/.test(b.m || "") || typeof b.bars !== "object") return J({ error: "要有 d(YYYY-MM-DD)、m(HH:MM)、bars" }, 400);
        await hubOf(env).ybarPut(b.d, b.m, b.bars, !!b.merge); ybMemoDrop(b.d);   // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:本機 1 秒記憶馬上作廢   // 一分鐘一列(晚到的成交整分鐘重送覆蓋);2026-10-24 起存 Hub,不用 KV 寫入額度
        return J({ ok: true, n: Object.keys(b.bars).length });
      }
      if (yb === "days") return J({ days: await hubOf(env).ybarDays() });   // 2026-10-25 save_cloud_bars.py 存補抓的前幾天用
      const d = yb === "today" ? ymdOf(twNow()) : yb;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return J({ error: "ybars 要是 push、days、today 或 YYYY-MM-DD" }, 400);
      const want = (url.searchParams.get("codes") || "").split(",").map(x => x.trim()).filter(Boolean), since = url.searchParams.get("since") || "";
      const rows = await ybarGetM(env, d, since), bars = {};   // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:1 秒內剛讀過同一份(多半是同一支手機剛問的 ?bars)就共用,見 ybarGetM
      for (const r of rows) { let o; try { o = JSON.parse(r.bars || "{}"); } catch (e) { continue; }
        for (const c in o) if (!want.length || want.includes(c)) (bars[c] = bars[c] || []).push([r.m, ...o[c]]); }
      return J({ d, src: "yuanta", last: rows.length ? rows[rows.length - 1].m : since, n: rows.length, bars });
    }

    // ── 2026-12-03 個股看盤:POST ?tflow=push(中繼,X-Push-Key,{d, m, data});GET ?tflow=get&code=&d=today|YYYY-MM-DD[&since=HH:MM] → {d, code, last, rows:[[HH:MM, [買, 賣, 大買, 大賣, 開, 高, 低, 收, 量, 大單…]]…]} ──
    const tf = url.searchParams.get("tflow");
    if (tf) {
      if (!env || !env.HUB) return J({ error: "Worker 還沒綁定 Durable Object(HUB)" }, 503);
      if (tf === "push") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!env.YT_PUSH_KEY || request.headers.get("X-Push-Key") !== env.YT_PUSH_KEY) return J({ error: "金鑰不對" }, 403);
        let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
        if (!b || !/^\d{4}-\d{2}-\d{2}$/.test(b.d || "") || !/^\d{2}:\d{2}$/.test(b.m || "") || typeof b.data !== "object") return J({ error: "要有 d、m、data" }, 400);
        await hubOf(env).tflowPut(b.d, b.m, b.data);
        return J({ ok: true, n: Object.keys(b.data).length });
      }
      if (tf === "get") {
        const d0 = url.searchParams.get("d") || "today", d = d0 === "today" ? ymdOf(twNow()) : d0, code = url.searchParams.get("code") || "", since = url.searchParams.get("since") || "";
        if (url.searchParams.has("codes")) {   // 2026-12-03 ?tflow=get&codes=1815,2367&d=today[&since=HH:MM] → {d, last, rows:{代號:[[HH:MM, [...]]…]}};最多 30 檔
          const cs = [...new Set((url.searchParams.get("codes") || "").split(",").filter(Boolean))];
          if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || !cs.length || cs.length > 30 || !cs.every(c => /^[0-9A-Za-z]{4,6}$/.test(c))) return J({ error: "要有 codes(最多 30 檔)、d(today 或 YYYY-MM-DD)" }, 400);
          const rows = await hubOf(env).tflowGetMany(d, cs, since); let last = since;
          for (const c of cs) { const q = rows[c]; if (q.length && q[q.length - 1][0] > last) last = q[q.length - 1][0]; }
          return J({ d, last, rows });
        }
        if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || !/^[0-9A-Za-z]{4,6}$/.test(code)) return J({ error: "要有 code、d(today 或 YYYY-MM-DD)" }, 400);
        const rows = await hubOf(env).tflowGet(d, code, since);
        return J({ d, code, last: rows.length ? rows[rows.length - 1][0] : since, rows });
      }
      return J({ error: "tflow 要是 push 或 get" }, 400);
    }

    // ── 元大即時價通道:POST ?yquote=register(中繼程式登記 cloudflared 通道網址);GET ?yquote=status ──
    // 2026-10-22 使用者:「手機即時價也要改用元大」:手機的 ?codes 先問元大中繼(通道),不通才問證交所,手機不用改
    const yq = url.searchParams.get("yquote");
    if (yq) {
      if (!env || !env.LOGS) return J({ error: "Worker 還沒綁定 KV(LOGS)" }, 503);
      if (yq === "register") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        if (!env.YT_PUSH_KEY || request.headers.get("X-Push-Key") !== env.YT_PUSH_KEY) return J({ error: "金鑰不對" }, 403);
        let b; try { b = await request.json(); } catch (e) { return J({ error: "JSON 格式錯誤" }, 400); }
        if (!b || !/^https:\/\/[\w.-]+$/.test(b.url || "")) return J({ error: "url 要是 https://主機名" }, 400);
        await env.LOGS.put("yquote:url", b.url, { expirationTtl: 3 * 86400 });
        MC.set("yquote:url", { v: b.url, at: Date.now() }); try { if (env.HUB) await hubOf(env).kvPut("m:yquote:url", b.url); } catch (e) {}
        return J({ ok: true, url: b.url });
      }
      if (!ownerR) return J({ error: "要中繼金鑰或 owner 鑰匙" }, 403);   // 2026-11-21 使用者「全改」(檢查 W3):回的是電腦的通道網址,外人拿到可以直接打電腦
      const u = (await kvGetC(env, "yquote:url", 60000)) || (kvDown() ? EMER_QURL : null);
      let health = null;
      if (u) { try { health = await (await fetch(u + "/health", { signal: AbortSignal.timeout(3000) })).json(); } catch (e) { health = { error: String(e) }; } }
      return J({ url: u || null, health });
    }

    // ── 2026-10-28 抓 bug 紀錄:手機長按左上角燈上傳(POST ?bug=put),Claude 讀(?bug=list / ?bug=get&k=)。KV 保留 7 天,一次上傳 1 次寫入 ──
    const bq0 = url.searchParams.get("bug");
    if (bq0) {
      if (!env || !env.LOGS) return J({ error: "Worker 還沒綁定 KV(LOGS)" }, 503);
      if (bq0 === "put") {
        if (request.method !== "POST") return J({ error: "要用 POST" }, 405);
        // 2026-10-29 安全修補:上傳要 owner 鑰匙或中繼金鑰(外人狂傳會吃光 KV 一天 1,000 次寫入,分K 快照 / 寬度跟著停);手機 fetch 包裝會自動帶 k= / dv=
        //   大小上限照舊 1.5MB(snaps 異常前 10 秒完整紀錄大小不定,改小怕手機傳不上去)
        // 2026-11-03 12:56 使用者「上傳不需要 鑰匙」:不再要 owner 鑰匙(現在存 Hub、最多留 20 份,不吃 KV 額度);防亂傳:同一個 IP 每分鐘最多 6 次
        // 2026-11-21 使用者「全改」(檢查 W2):要有效的鑰匙(主程式 App 的 fetch 包裝、開機早期上傳都會帶 k;看盤版不上傳)或中繼金鑰
        // 2026-11-21 使用者「全改」(檢查 a):上面那條讓 iPhone 網頁版 / 免費看盤上傳被 403「上傳 bug 紀錄要鑰匙」→ 改回不用鑰匙也能傳,保護比照 pbug:
        //   沒鑰匙:同一個 IP 10 分鐘最多 6 份、全部沒鑰匙的加起來 10 分鐘最多 40 份(Hub rl 表;Hub 出錯就放行 = fail open,只記 log);大小上限 1.5MB;內容先遮掉像鑰匙的字串。
        //   讀(?bug=list / get)照舊只給中繼金鑰 / owner 鑰匙
        const ip = request.headers.get("CF-Connecting-IP") || "?";
        { const now = Date.now(), q = (BUGIP.get(ip) || []).filter(t => now - t < 60000);
          if (q.length >= 6) return J({ error: "上傳太頻繁,等一分鐘" }, 429); q.push(now); BUGIP.set(ip, q); if (BUGIP.size > 500) BUGIP.clear(); }
        const cl = +request.headers.get("Content-Length") || 0; if (cl > 1500000) return J({ error: "太大" }, 413);
        if (!KI && !pushOk && env.HUB) {
          let c = { ok: true }, cg = { ok: true }; try { const h = hubOf(env); c = await h.rateHit("bugput", ip, 6, 600e3); if (c.ok) cg = await h.rateHit("bugput", "*", 40, 600e3); } catch (e) { console.log("bug=put 限次數出錯,先放行 " + String(e && e.message || e).slice(0, 120)); }
          if (!c.ok || !cg.ok) return J({ error: "上傳太頻繁,10 分鐘後再試" }, 429);
        }
        const body = scrubKeys(await request.text());
        if (body.length > 1500000) return J({ error: "太大" }, 413);
        const k = "bug:" + new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 19).replace(/[-:T]/g, "");
        // 2026-11-03 11:56 使用者「抓bug也出現失敗」:改存 Hub(不吃 KV 每天 1,000 次寫入),最多留 20 份;沒有 Hub 才用 KV
        try { if (env.HUB){ const h = hubOf(env); await h.kvPut(k, body); await h.kvPut("buglast", k); await h.bugTrim(20); }
          else { await env.LOGS.put(k, body, { expirationTtl: 7 * 86400, metadata: { size: body.length } }); await env.LOGS.put("buglast", k, { expirationTtl: 7 * 86400 }); } }
        catch (e) { return J({ error: "雲端存不進去:" + String(e && e.message || e).slice(0, 80) }, 503); }   // 最新一份的鍵(讀的時候不用 list,不吃 KV list 額度)
        return J({ ok: true, key: k });
      }
      if ((bq0 === "list" || bq0 === "get") && !ownerR) return J({ error: "讀 bug 紀錄要中繼金鑰或 owner 鑰匙(內容有帳戶資金資料)" }, 403);   // 2026-11-21 使用者「全改」(檢查 W2)
      if (bq0 === "list") { let out = []; try { if (env.HUB) out = await hubOf(env).bugList(); } catch (e) {} try { const l = await env.LOGS.list({ prefix: "bug:" }); out = out.concat(l.keys.map(x => ({ k: x.name, size: x.metadata && x.metadata.size }))); } catch (e) {} return J(out); }
      // 2026-10-29 安全修補:只准讀 bug: 開頭的鍵(原本 k 可指任何 KV 鍵,例如 pick:取件碼);k 不是 bug: 開頭就讀最新一份
      if (bq0 === "get") { const bk0 = url.searchParams.get("bk") || url.searchParams.get("k") || ""; let v = null;   // 2026-11-10 bk=:k= 跟鑰匙參數撞名(讀指定那份會被當成鑰匙擋掉)
        try { if (env.HUB){ const h = hubOf(env); const bk = bk0.startsWith("bug:") ? bk0 : (await h.kvGet("buglast")); if (bk) v = await h.kvGet(bk); } } catch (e) {}   // 2026-11-03 先找 Hub(新的存那裡)
        if (v == null) v = await env.LOGS.get(bk0.startsWith("bug:") ? bk0 : ((await env.LOGS.get("buglast")) || "bug:none"));
        return v ? new Response(v, { headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } }) : J({ error: "沒有" }, 404); }
      return J({ error: "bug=put / list / get" }, 400);
    }

    // ── 2026-10-28 手機強制進場 / 強制平倉:GET ?trade=pos(這檔有沒有部位)、POST ?trade=cmd(送指令)→ 轉給電腦的元大中繼(Cloudflare 通道)──
    //   使用者「改」(強制模式規格定案)。不輪詢:手機長按 / 滑到底才各打一次,每次讀 1 次 KV(通道網址,邊緣快取 60 秒)。
    //   交易密碼(TRADE_CMD_PIN)由電腦端檢查,Worker 不存;通道用 YT_PUSH_KEY 當金鑰(只有 Worker 和電腦知道)
    const tq = url.searchParams.get("trade");
    if (tq === "pos" || tq === "cmd" || tq === "fills" || tq === "book") {   // 2026-12-12 book:改進版彈出視窗(個股 1 分 K / 台指期 / 加權 / 五檔 / 內外盤 / 最新成交,電腦即時算)   // 2026-10-29 fills:今天元大帳號的成交 + 每檔輸贏(含手動單;使用者「現在真實贏多少」)
      if (!env || !env.LOGS || !env.YT_PUSH_KEY) return J({ ok: false, msg: "Worker 沒有設定通道金鑰" }, 503);
      if (!(await ownerOk()) && !(pvOwner && tq !== "cmd")) return J({ ok: false, msg: "下單 / 查部位要 owner 鑰匙(設定裡輸入)", badKey: true }, 403);   // 夥伴看盤:owner 鑰匙 + pv=1 只能讀 pos / fills
      if (tq === "cmd" && !(await ownerW())) return J({ ok: false, msg: "雲端資料庫暫時故障,這把鑰匙暫時不能下單(請用主導機或投資先生)" }, 403);   // 2026-11-11 22:42 使用者「全改」   // 2026-10-29 鑰匙:看盤版不能下單
      const qu = (await kvGetC(env, "yquote:url", 60000)) || (kvDown() ? EMER_QURL : null);
      if (!qu) return J({ ok: false, msg: "電腦沒有連上(沒有登記通道,請確認電腦開機、元大中繼在跑)" }, 503);
      try {
        const init = { headers: { "X-Quote-Key": env.YT_PUSH_KEY }, signal: AbortSignal.timeout(8000) };
        if (tq === "cmd") {
          if (request.method !== "POST") return J({ ok: false, msg: "要用 POST" }, 405);
          const body = await request.text();
          if (body.length > 2000) return J({ ok: false, msg: "指令太長" }, 400);
          Object.assign(init, { method: "POST", body, headers: { "X-Quote-Key": env.YT_PUSH_KEY, "Content-Type": "application/json" } });
        }
        const fd = url.searchParams.get("d") || "";   // 2026-10-31 ?trade=fills&d=YYYY-MM-DD:前幾天的元大成交(電腦每天收盤前存的 fills\日期.json;使用者「先1」:10/30 明細空白要補上)
        // 2026-11-28 23:14 使用者「11/27沒資料」(明細寫「這天的元大成交還沒拿到」):前幾天的成交電腦問不到(關機 / 換通道 / 逾時)時,改用電腦每分鐘推上來的雲端備份(pcbk:<日期>:fills)
        const cloudFills = async () => { try { if (!(tq === "fills" && /^\d{4}-\d{2}-\d{2}$/.test(fd) && env.HUB)) return null; const x = await hubOf(env).kvGet(`pcbk:${fd}:fills`); const v = x && x.v;
          return v && Array.isArray(v.rows) ? { ...v, ok: true, d: fd, closed: true, src: "cloud" } : null; } catch (e) { return null; } };
        let r = null, j = null;
        const bc = String(url.searchParams.get("code") || "").replace(/[^0-9A-Za-z]/g, "").slice(0, 8);
        try { r = await fetch(`${qu}/trade/${tq}` + (tq === "fills" && /^\d{4}-\d{2}-\d{2}$/.test(fd) ? `?d=${fd}` : tq === "book" ? `?code=${bc}` : ""), init); j = await r.json(); }
        catch (e) { const cf = await cloudFills(); if (cf) return J(cf); throw e; }
        if (!(j && j.ok)) { const cf = await cloudFills(); if (cf) return J(cf); }
        // 2026-11-07 電腦斷線警報用:手機問到元大部位 = 電腦活著;順便記最後一份持倉(每 30 秒最多寫一次)
        // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:原本不管有沒有變每 30 秒寫一次 → 持倉有變(或換日)馬上寫(比原本快),沒變 60 秒寫一次當「電腦活著」;
        //   pcWatch 判斷斷線的門檻是 3 分鐘,60 秒一次仍遠在門檻內(引擎每分鐘心跳也算活著),不會誤報、真斷線也不會晚報
        if (tq === "pos" && j && j.ok && env.HUB && ctx && ctx.waitUntil) {
          const pos = (Array.isArray(j.pos) ? j.pos : []).filter(p => +p.qty > 0).slice(0, 20).map(p => ({ code: String(p.code || ""), name: String(p.name || "").slice(0, 12), dir: +p.dir || 0, qty: +p.qty || 0 }));
          const td = ymdOf(twNow()), sig = td + JSON.stringify(pos), w = MC.get("tposW2") || { at: 0, sig: "" };
          if (Date.now() - w.at > (sig !== w.sig ? 0 : 60e3)) { MC.set("tposW2", { at: Date.now(), sig });
            ctx.waitUntil(hubOf(env).kvPut("tposLast", { d: td, at: Date.now(), pos }).catch(() => {})); } }
        return J(j, r.ok ? 200 : r.status);
      } catch (e) {
        // 2026-11-21 使用者「全改」(檢查 d):等電腦 8 秒逾時 ≠ 沒下單(電腦可能已經送單只是回得慢)→ 下單指令逾時回 timeout:true 和「可能已送出」,手機照這句顯示
        const to = e && (e.name === "TimeoutError" || e.name === "AbortError");
        if (tq === "cmd" && to) return J({ ok: false, timeout: true, msg: "電腦回應逾時,單可能已送出,請到當沖確認" }, 504);
        return J({ ok: false, timeout: !!to, msg: tq === "cmd" ? "連不上電腦(可能關機、斷線或元大中繼沒在跑),請到當沖確認" : "電腦沒有回應(可能關機、斷線或元大中繼沒在跑)" }, 504); }
    }

    // ── ?breadth=today|YYYY-MM-DD → 大盤寬度(每分鐘上漲比例),邊緣快取 50 秒 ──
    const bq = url.searchParams.get("breadth");
    if (bq) {
      if (!env || !env.LOGS) return J({ error: "Worker 還沒綁定 KV(LOGS)" }, 503);
      // 2026-11-27 使用者「要全部都用元大」(判別式任務 #25):電腦引擎每分鐘把用元大 1 分 K 算的寬度 / 名單平均推上來(?breadth=push,要金鑰),
      //   存 Hub bry:<日期>;?breadth 回傳時元大那份蓋過證交所快照算的(電腦沒開的分鐘才用證交所)→ 引擎、手機、虛擬、回測同一份
      if (bq === "push") {
        if (!pushOk) return J({ error: "要金鑰" }, 403);
        let b = {}; try { b = await request.json(); } catch (e) {}
        const d = String(b.d || "").slice(0, 10); if (!/^\d{4}-\d\d-\d\d$/.test(d)) return J({ error: "格式不對" }, 400);
        const cl = o => { const r = {}; for (const k in (o || {})) if (/^\d\d:\d\d$/.test(k) && isFinite(+o[k])) r[k] = +o[k]; return r; };
        // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:原本 kvGet + kvPut 兩個 Hub 請求 → kvMerge 一個(br / av 照舊合併、at 蓋新的;回傳的 n 一樣)
        const res = await kvMergeH(env, "bry:" + d, { br: cl(b.br), av: cl(b.av), at: Date.now() }, ["br", "av"]);
        if (d < ymdOf(twNow())) { try { const pr = caches.default.delete(new Request(`${url.origin}/__breadth?d=${d}&since=`)); if (ctx && ctx.waitUntil) ctx.waitUntil(pr); } catch (e) {} }   // 過去的日子重推 → 丟掉這個機房快取的整天那份
        return J({ ok: true, n: res.n });
      }
      const d = bq === "today" ? ymdOf(twNow()) : bq;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return J({ error: "breadth 要是 YYYY-MM-DD 或 today" }, 400);
      const since = url.searchParams.get("since") || "";
      if (since && !/^\d{2}:\d{2}$/.test(since)) return J({ error: "since 要是 HH:MM" }, 400);
      const ck = new Request(`${url.origin}/__breadth?d=${d}&since=${since}`), cache = caches.default;
      const hit = await cache.match(ck);
      if (hit) { const h = new Headers(hit.headers); for (const [k, v] of Object.entries(CORS)) h.set(k, v); return new Response(hit.body, { status: 200, headers: h }); }
      // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:增量(since)原本快照 snapGet、元大寬度 bry: 各一個 Hub 請求 → snapGetKv 一個(內容一樣、少一趟反而快)
      let bry0 = null;
      const combB = since && env.HUB && d >= SNAP_SINCE ? async ks => { let v, y;
        try { [v, y] = await hubOf(env).snapGetKv(ks, "bry:" + d); } catch (e) { if (!/snapGetKv/.test(String(e && e.message || e))) throw e; return kvGetMany(env, ks); }   // 部署那幾秒 Hub 還是舊版 → 照原本分開讀
        bry0 = { y }; return v; } : null;
      let body; try { const o = since ? await dayBreadth(env, d, since, combB) : await dayBreadthFull(env, ctx, url.origin, d);
        try { const y = bry0 ? bry0.y : await hubOf(env).kvGet("bry:" + d);   // 2026-11-27 #25 元大寬度蓋過證交所的
          if (y && y.br) { const f = x => { const r = {}; for (const k in (x || {})) if (!since || k >= since) r[k] = x[k]; return r; };
            o.br = { ...(o.br || {}), ...f(y.br) }; o.av = { ...(o.av || {}), ...f(y.av) }; o.src = "yuanta"; o.yn = Object.keys(y.br).length; } } catch (e) {}
        body = JSON.stringify(o); } catch (e) { return J({ error: "大盤寬度讀取失敗:" + String(e && e.message || e).slice(0, 200) }, 503); }
      // 2026-12-04 使用者「先1,2」(加快):增量(since)原本也快取 50 秒 → 新一分鐘的寬度最多晚 50 秒才看得到(判別式聊天「雲端寬度一直慢一分鐘」);增量改 2 秒,整天的照舊 50 秒
      // 2026-12-06 使用者「速度不能慢 額度只要不浪費」:過去的日子(台灣日期 < 今天)整天那份快取 1 小時(快照不會再變;bry 重推時上面會丟掉快取);今天照舊 50 秒、增量照舊 2 秒
      const cached = new Response(body, { status: 200, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": `public, max-age=${since ? 2 : d < ymdOf(twNow()) ? 3600 : 50}` } });
      if (ctx && ctx.waitUntil) ctx.waitUntil(cache.put(ck, cached)); else await cache.put(ck, cached);
      return new Response(body, { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } });
    }

    // ── 第三條路:?gh=status / ?gh=run&what=daily&key=… ──
    const gh = url.searchParams.get("gh");
    if (gh === "raw") {   // 2026-10-29 repo 改私人:手機 / 中繼 / 看盤版從這裡拿 GitHub 的檔案(見 ghRaw 上方說明)
      const path = String(url.searchParams.get("path") || "").replace(/^\/+/, "").split("?")[0];
      if (!path || path.includes("..") || !/^[\w./\-\u4e00-\u9fff]+$/.test(path)) return J({ error: "path 不對" }, 400);
      const ref = /^[0-9a-f]{7,40}$/.test(url.searchParams.get("ref") || "") ? url.searchParams.get("ref") : GH_REF;
      const full = pushOk || (KI && KI.role === "owner" && !KI.emoP);
      const logic = url.searchParams.get("repo") === "logic";   // 私人庫 Stock-logic:判一二三的程式、模擬器、說明
      // 2026-11-02 kvping 的「被拒」紀錄:沒鑰匙的手機(免費 / iPhone 網頁版)、看盤鑰匙讀 pool.json / prob_model.json / log_backfill.json 一直被 403(名單、機率表、舊紀錄出不來)→ 不用鑰匙也給讀
      // 2026-11-21 使用者「全改」(檢查 S1):原本「公開庫的檔全部不用鑰匙」(publicOk = !logic),但 Stock-database 已經是私人庫 —— 沒鑰匙就能經 Worker 的 GH_TOKEN 讀整個庫,
      //   包括 android/keystore/mysh.jks、*.gradle.kts / gradle.properties(簽章密碼)、partner_app/*、tools/yuanta_bridge/* → 改成白名單:
      //   沒鑰匙 / 看盤 / 夥伴 / 管理鑰匙只能讀 GH_PUBLIC 這幾類(App、看盤版、iPhone 網頁版、夥伴 App 不帶鑰匙時真的會讀的);其他要 owner 鑰匙或中繼金鑰。
      //   GH_DENY(簽章檔、gradle 設定、bridge.env、GitHub 金鑰、keys/)連 owner 鑰匙 / 中繼金鑰都不給(中繼自我更新只讀 tools/yuanta_bridge/*.py、FILES、VERSION,用不到)
      if (GH_DENY.test(path)) return J({ error: "這個檔不經雲端提供" }, 403);
      const viewerOk = !logic && GH_PUBLIC.test(path);
      if (!full && !viewerOk) return J({ error: KI ? "這把鑰匙不能讀這個檔" : "要鑰匙", badKey: !KI }, 403);
      if (!env || !env.GH_TOKEN) return J({ error: "Worker 沒有 GH_TOKEN" }, 503);
      // 2026-10-30 10:34(實際時間)使用者「東台 今天是處置股 為何還會被挑選進來」:pool.json 早上 08:20 起每 15~20 分鐘會被資格複檢改寫(新處置股 / 不能當沖),
      //   這裡原本快取 30 分鐘,手機 08:15~09:50 每 5 分鐘來抓也可能拿到舊的 → pool.json 和 html / js 一樣只快取 60 秒
      // 2026-11-01 使用者重開中繼兩次都沒換到新 VERSION:中繼的檔(VERSION / FILES / *.py)和私人庫(模擬器 / 規則)原本快取 30 分鐘,
      //   剛推的新版要等半小時才抓得到,而且 VERSION 和程式檔可能一新一舊 → 這兩類也只快取 60 秒
      const ttl = ref !== GH_REF ? 86400 : (/\.(html|js)$/.test(path) || /(version|pool|bt_fill|live_entries)\.json$/.test(path) || /\.apk$/.test(path) || path.startsWith("tools/yuanta_bridge/") || logic) ? 60 : 1800;
      const r = await ghRaw(env, path, ref, ttl, logic ? GH_REPO_LOGIC : GH_REPO);
      const h = new Headers(r.headers); for (const [k, v] of Object.entries(CORS)) h.set(k, v); h.set("Cache-Control", "no-store");
      return new Response(r.body, { status: r.status, headers: h });
    }
    // 2026-11-19 19:30 使用者「雲端更新,電腦也有跟著更新」→「現在馬上做」:電腦中繼 win_sync.py 每 10 分鐘把 GitHub 三個庫同步到 C:\Yuanta\雲端備份\<庫名>
    //   ?gh=tree&repo=db|logic|lottery → {commit, files:[[路徑, blob sha, 大小]]};?gh=blob&repo=..&sha=<blob sha>&ref=<提交>&path=<路徑> → 檔案內容(依 blob sha 快取一天)。只給中繼金鑰(X-Push-Key)
    if (gh === "tree" || gh === "blob") {
      if (!pushOk) return J({ error: "要中繼金鑰" }, 403);
      if (!env || !env.GH_TOKEN) return J({ error: "Worker 沒有 GH_TOKEN" }, 503);
      const rp = { db: GH_REPO, logic: GH_REPO_LOGIC, lottery: "Lottery-database" }[url.searchParams.get("repo") || "db"];
      if (!rp) return J({ error: "repo 不對" }, 400);
      const pub = false;   // 2026-11-19 21:50 Lottery-database 是私人庫;使用者在 GitHub 把 cloudflare-cron 鑰匙加上 Lottery-database 讀取權限 → 三個庫都帶 token 讀
      const H = pub ? { "User-Agent": "twse-proxy", Accept: "application/vnd.github+json" } : { Authorization: "token " + env.GH_TOKEN, "User-Agent": "twse-proxy", Accept: "application/vnd.github+json" };
      if (gh === "tree") {
        const c = await fetch(`https://api.github.com/repos/${GH_OWNER}/${rp}/commits/${GH_REF}`, { headers: H });
        if (!c.ok) return J({ error: "commit " + c.status }, 502);
        const cj = await c.json();
        const t = await fetch(`https://api.github.com/repos/${GH_OWNER}/${rp}/git/trees/${cj.commit.tree.sha}?recursive=1`, { headers: H });
        if (!t.ok) return J({ error: "tree " + t.status }, 502);
        const tj = await t.json();
        return J({ repo: rp, commit: cj.sha, at: cj.commit && cj.commit.committer && cj.commit.committer.date, truncated: !!tj.truncated,
                   files: (tj.tree || []).filter(x => x.type === "blob" && !GH_DENY.test(x.path)).map(x => [x.path, x.sha, x.size]) });   // 2026-11-21 使用者「全改」(檢查 e):GH_DENY 的檔不列(電腦同步就不會去抓)
      }
      const sha = url.searchParams.get("sha") || "";
      if (!/^[0-9a-f]{40}$/.test(sha)) return J({ error: "sha 不對" }, 400);
      // 用 raw.githubusercontent(不吃 GitHub API 每小時 5,000 次的額度;第一次同步約 6,000 個檔);要帶 path + ref(提交編號)
      // 2026-11-21 使用者「全改」(檢查 e):?gh=raw 有 GH_DENY,這裡原本沒有 → 中繼金鑰也能經 tree / blob 拿到簽章檔、gradle、bridge.env…;
      //   path 檢查搬到讀快取之前、GH_DENY 一律 403;快取鍵換成 __blob2(改版前快取過的被拒檔不會再從快取吐出來)
      const fp = String(url.searchParams.get("path") || ""), rf = url.searchParams.get("ref") || "";
      if (!fp || fp.includes("..") || !/^[0-9a-f]{40}$/.test(rf)) return J({ error: "path / ref 不對" }, 400);
      if (GH_DENY.test(fp)) return J({ error: "這個檔不經雲端提供" }, 403);
      const cache = caches.default, ck = new Request(`https://twse-proxy.internal/__blob2/${rp}/${sha}`);
      const hit = await cache.match(ck); if (hit) return hit;
      const b = await fetch(`https://raw.githubusercontent.com/${GH_OWNER}/${rp}/${rf}/${fp.split("/").map(encodeURIComponent).join("/")}`, { headers: pub ? { "User-Agent": "twse-proxy" } : { Authorization: "token " + env.GH_TOKEN, "User-Agent": "twse-proxy" } });
      if (!b.ok) return J({ error: "blob " + b.status }, b.status === 404 ? 404 : 502);
      const res = new Response(b.body, { status: 200, headers: { "Content-Type": "application/octet-stream", "Cache-Control": "public, max-age=86400" } });
      try { await cache.put(ck, res.clone()); } catch (e) {}
      return res;
    }
    if (gh === "status") {
      const hasToken = !!(env && env.GH_TOKEN), hasKey = !!(env && env.CRON_KEY);
      let github = "未測";
      if (hasToken) {
        try {
          const r = await fetch(`https://api.github.com/repos/${GH_OWNER}/${GH_REPO}/actions/workflows`, {
            headers: { "Authorization": `Bearer ${env.GH_TOKEN}`, "Accept": "application/vnd.github+json", "User-Agent": "mysh-worker" } });
          github = r.status === 200 ? "連線正常(token 有效)" : `GitHub 回 ${r.status}(token 可能沒有 Actions 權限或過期)`;
        } catch (e) { github = "連線失敗 " + e; }
      }
      let logicOk = "沒有 GH_TOKEN";
      if (hasToken) { try { const lr = await fetch(`https://api.github.com/repos/${GH_OWNER}/${GH_REPO_LOGIC}`, { headers: { Authorization: "token " + env.GH_TOKEN, "User-Agent": "twse-proxy" } }); logicOk = lr.status === 200 ? "讀得到" : "讀不到 HTTP " + lr.status; } catch (e) { logicOk = "錯誤 " + e; } }
      return J({ GH_TOKEN: hasToken ? "已設定" : "沒有設定", CRON_KEY: hasKey ? "已設定" : "沒有設定(手動觸發關閉)", logic_repo: GH_REPO_LOGIC + " " + logicOk, github,
                 cron: ["5,20,30,45 0,1,6,8,12 * * MON-FRI(一條就好)→ 台灣 08:20/08:45/09:05 複檢,14:30/16:30/20:30 每日資料"],
                 now_taipei: new Date(Date.now() + 8 * 3600e3).toISOString().replace("T", " ").slice(0, 19) });
    }
    if (gh === "run") {
      if (!env || !env.CRON_KEY || url.searchParams.get("key") !== env.CRON_KEY) return J({ error: "key 不對或沒設 CRON_KEY" }, 403);
      return J(await dispatch(env, url.searchParams.get("what") || "daily"));
    }

    // ── 第四條路:?log=add / get / days → 通知紀錄(KV)──
    const lg = url.searchParams.get("log");
    if (lg) {
      if (!env || !env.LOGS) return J({ error: "Worker 還沒綁定 KV(LOGS);deploy-worker.yml 會自動建立,看 Actions 紀錄" }, 503);
      const okDate = d => /^\d{4}-\d{2}-\d{2}$/.test(d || "");
      if (lg === "add") {
        if (request.method !== "POST") return J({ error: "log=add 要用 POST" }, 405);
        if (!(await ownerW())) return J({ error: "寫通知要 owner 鑰匙", badKey: true }, 403);   // 2026-10-29 鑰匙:看盤版 / 外人不能塞假訊號(自動交易會照通知下單)
        let it; try { it = await request.json(); } catch (e) { return J({ error: "body 不是 JSON" }, 400); }
        if (!it || !okDate(it.d) || !/^\d{2}:\d{2}$/.test(it.t || "") || !it.title) return J({ error: "缺 d / t / title" }, 400);
        const item = { t: it.t, title: String(it.title).slice(0, 200), body: String(it.body || "").slice(0, 500), kind: String(it.kind || "").slice(0, 10) };
        if (it.prev != null && isFinite(+it.prev)) item.prev = +it.prev;
        // 2026-11-13 14:30 使用者「開始」(Cloudflare 第二輪 1 延遲紀錄):電腦引擎帶 ts(推出時間,毫秒)→ 記雲端收到的時間 wt;
        //   進場 / 平倉訊號另寫一筆到 Analytics Engine(LAT,沒綁定就略過):引擎 → 雲端 幾毫秒
        if (it.ts != null && isFinite(+it.ts)) { item.ts = Math.round(+it.ts); item.wt = Date.now();
          try { if (env.LAT && ["long", "short", "exit", "loss"].includes(item.kind)) env.LAT.writeDataPoint({ indexes: [it.d], blobs: [it.d, item.kind, ((item.title.match(/(\d{4,6}[A-Z]*)/) || [])[1]) || "", ((item.body.match(/(判[一二三四五六七八九十])/) || [])[1]) || "", "cloud"], doubles: [item.wt - item.ts] }); } catch (e) {} }
        const key = `log:${it.d}:${it.t}:${String(it.key || item.title).replace(/[^\w\u4e00-\u9fff|:.\-]/g, "").slice(0, 120)}`;
        if (it.d >= DO_SINCE && env.HUB) {                        // 2026-10-24 起存 Hub(不用 KV 寫入 / list 額度)
          const res = await hubOf(env).logAdd(it.d, key, item, it.pos ? String(it.pos).replace(/[^\w\u4e00-\u9fff|:.\-]/g, "").slice(0, 80) : "");
          // 2026-11-01 iPhone 網頁版 App:今天的新通知(不是重複的平倉)→ 推播給訂閱的手機(背景做,不拖慢回應)
          // 2026-11-13 額度用完的進場訊號不推播(2026-11-13 14:40 修:原本這行把推播寫進註解,11:56 起 iPhone 網頁版沒推播)
          // 2026-11-22 使用者選 A:看盤會員 / 免費看到的是虛擬交易,「未進場:額度不夠」對他們就是一般進場 → 照樣推給他們;
          //   owner 不變:pushCanSee 的 owner 規則本來就擋掉所有「· 未進場」(含額度不夠),所以這裡不再整則擋
          if (res && !res.dup && it.d === ymdOf(twNow()) && ctx && ctx.waitUntil)
            ctx.waitUntil(pushFanout(env, { ...item, key: String(it.key || ""), v: res.v || "" }).catch(() => {}));
          return J(res);
        }
        // 2026-10-20 部位鍵去重(使用者:同一筆平倉發三次 → 「改」):手機帶 pos = 判別式|代碼|進場時間,同一個部位的平倉雲端只留第一則(兩支手機、服務重啟都不重複)
        if (it.pos) {
          const mk = `exited:${it.d}:${String(it.pos).replace(/[^\w\u4e00-\u9fff|:.\-]/g, "").slice(0, 80)}`;
          if (await env.LOGS.get(mk)) return J({ ok: true, dup: true, key: mk });
          await env.LOGS.put(mk, item.t, { expirationTtl: 3 * 86400 });
        }
        const meta = JSON.stringify(item);
        // KV 的 list 只回 metadata(上限 1024 bytes),一則通知通常 300~500 bytes 就放 metadata,一次 list 全拿;太長的放 value
        const big = new TextEncoder().encode(meta).length > 1000;
        await env.LOGS.put(key, big ? meta : "", { metadata: big ? { t: item.t, big: 1 } : item, expirationTtl: 90 * 86400 });
        return J({ ok: true, key });
      }
      // 2026-10-29 16:00 使用者:「一樣可以有訊號 通知欄一樣會顯示 當沖 明細 都有 只不過是系統的 不是真實的」:試用鑰匙的通知和看盤鑰匙一樣(原本擋今天的,拿掉)
      if (lg === "get") {
        const d = url.searchParams.get("d");
        if (!okDate(d)) return J({ error: "d 要是 YYYY-MM-DD" }, 400);
        // 2026-10-30 00:35 使用者「免費使用者 只有七天可以看到 由程式發出的交易訊息 七天後 系統便不再發給該名免費使用者 任何關於交易的訊息」:
        //   沒鑰匙(免費)= 用手機識別碼 dv 記第一次讀通知的時間(Hub,伺服器時間,手機改時間沒用);滿 7 天後所有日子的通知都回空的,並帶 X-Free-End: 1。
        //   沒帶 dv 的免費請求一律回空的。有鑰匙(owner / 付費 / 試用)、中繼金鑰不受影響
        // 2026-11-01 使用者(免費和試用合併:「免鑰匙 30天使用權 7天交易通知」「第 8~30 天 看圖、看報價,沒有交易通知 除此之外 也能看到平倉後的結果」「30天後也不能使用了」「同手機 再下載第二次也無用」→「改」):
        //   第 1~7 天:照舊全部;第 8~30 天:只回已經平倉的交易(平倉那則 + 它的進場那則),不回進行中的單 / 反彈注意,帶 X-Free-Stage: results(手機不跳通知);
        //   第 31 天起:回空的 + X-Free-End: 1(手機整個畫面蓋上「請輸入鑰匙」)。天數照 dv(Android ID)第一次讀通知算,伺服器時間
        let freeStage = "", freeDay = 0;
        if (!KI && !pushOk) {
          const free = { "X-Free-End": "1" };
          if (!/^[a-f0-9]{16}$/.test(dv) || !env.HUB) return new Response("[]", { headers: { ...CORS, ...free, "Content-Type": "application/json; charset=utf-8" } });
          let first = null; try { first = await hubOf(env).kvGet("free:" + dv); if (!first) { first = Date.now(); await hubOf(env).kvPut("free:" + dv, first); } } catch (e) { first = Date.now(); }
          const age = Date.now() - +first; freeDay = Math.floor(age / 86400e3) + 1;
          if (age > 30 * 86400e3) return new Response("[]", { headers: { ...CORS, ...free, "X-Free-Day": String(freeDay), "Content-Type": "application/json; charset=utf-8" } });
          if (age > 7 * 86400e3) freeStage = "results";
        }
        // 2026-11-01 只給自己(owner 鑰匙 / 中繼)看的:電腦中繼推的提醒(內容結尾「· 元大中繼」:當天虧損 / 賺錢金額、緊急停止、元大拒單、對帳…)
        //   是你帳戶的私事,看盤版 / 試用 / 免費的人讀通知時拿掉(只留判別式的進出場訊號)
        //   使用者「除了我 永久會員以外 能看到我元大買賣的資訊 其他看到的資訊都是程式虛擬交易的狀況與結果」:元大真實買賣也只給自己看 ——
        //   強三(手機強制進場)/ 元三(元大手動單接回)的進出場、任何部位被強平的平倉訊息(內容有「· 強平 ·」),看盤版 / 試用 / 免費都拿掉;判別式的訊號(虛擬交易)照給
        const REAL = /·\s*元大中繼\s*$|·\s*(強三|元三)\s*$|·\s*(強平|元平)\s*·|·\s*條件單(停利|停損)\s*·|·\s*多平補回\s*$|^\s*\d{1,2}:\d{2}\s+元大\s*·/;   // 2026-12-05 同上
        // 2026-11-04 強平過的部位,引擎照算的虛擬出場(內容有「· 已強平 ·」):看盤版 / 免費照常看(拿掉「已強平」這幾個字,一進一出),永久版 App 自己藏
        const FCV = /\s*·\s*已強平(?=\s*·)/;
        // 2026-11-22 使用者選 A:不是自己(owner / 中繼)讀的 → 「未進場」通知改回原本的進場(unSkip,虛擬交易照常一進一出)
        // 2026-12-02 13:28 使用者「沒進場 就不用出場通知」→ 問「看盤版 / 夥伴也不要?」→「改」:看盤的 App / 網頁讀通知時,中繼沒進場的那筆(進場卡標「未進場」、平倉卡標「· 未進場」)整筆拿掉(不留只有進場沒有出場的卡);
        //   電腦程式(夥伴 / 家人中繼、引擎:Python)讀的照舊給(改回進場,夥伴照自己的帳戶下單、出場照常收到)
        const progRd = /python|urllib|mysh-engine|bridge/i.test(request.headers.get("User-Agent") || "");
        const mine = pushOk || ownerKI, scrub0 = a => mine || !Array.isArray(a) ? a : a.filter(x => !REAL.test(String((x && x.body) || "")) && !isYt(x) && (progRd || !/·\s*未進場/.test(String((x && x.body) || "")))).map(x => FCV.test(String(x.body || "")) ? { ...x, body: String(x.body).replace(FCV, "") } : x).map(unSkip);
        // 免費第 8~30 天:只留平倉的(kind loss / profit / exit)和配得上的進場(同代碼、同判別式、進場那根時間 = 平倉內容裡的「HH:MM 進」)
        const closedOnly = a => {
          if (!Array.isArray(a)) return a;
          const codeOf = x => ((String(x.title || "").match(/(\d{4,6}[A-Z]*)/) || [])[1]) || "", rsOf = x => ((String(x.body || "").match(/·\s*(判[一二三四五六七八九十])\s*$/) || [])[1]) || "";
          const EX = new Set(["loss", "profit", "exit"]), done = new Set();
          for (const x of a) if (EX.has(x.kind)) { const t = (String(x.body || "").match(/(\d{2}:\d{2}) 進/) || [])[1]; if (t) done.add(codeOf(x) + "|" + rsOf(x) + "|" + t); }
          return a.filter(x => EX.has(x.kind) || ((x.kind === "long" || x.kind === "short") && done.has(codeOf(x) + "|" + rsOf(x) + "|" + ((String(x.body || "").match(/^(\d{2}:\d{2})/) || [])[1] || ""))));
        };
        const scrub = a => freeStage === "results" ? closedOnly(scrub0(a)) : scrub0(a);
        const JL = a => freeStage || freeDay ? new Response(JSON.stringify(a), { headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", ...(freeStage ? { "X-Free-Stage": freeStage } : {}), "X-Free-Day": String(freeDay) } }) : J(a);
        // 2026-12-04 使用者「做」(DO 推估月底 181%):App 收到推播(WebSocket 帶版本 v)才帶 &v= 來讀 → 同一個版本的內容放邊緣快取 2 分鐘,
        //   同一則推播叫醒的每支手機 / 背景服務只讀 Hub 一次(版本只會往前,快取裡的一定 ≥ 那個版本;身分過濾照舊在後面做)。沒帶 v(保險輪詢 / 中繼 / 引擎)照舊直接讀 Hub
        if (d >= DO_SINCE && env.HUB) {
          const vq = url.searchParams.get("v") || "";
          if (/^[a-z0-9]{1,12}:\d{1,9}$/.test(vq)) {
            const lck = new Request(`https://twse-proxy.internal/__logv/${d}/${encodeURIComponent(vq)}`), lc = caches.default;
            try { const hit = await lc.match(lck); if (hit) return JL(scrub(await hit.json())); } catch (e) {}
            const arr = await hubOf(env).logGet(d);
            try { const pr = lc.put(lck, new Response(JSON.stringify(arr), { headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=120" } })); if (ctx && ctx.waitUntil) ctx.waitUntil(pr); else await pr; } catch (e) {}
            return JL(scrub(arr));
          }
          return JL(scrub(await hubOf(env).logGet(d)));   // 手機每分鐘、自動交易每 3 秒:讀 Hub,不 list
        }   // 手機每分鐘、自動交易每 3 秒:讀 Hub,不 list
        // 2026-10-27 21:45 DO_SINCE 以前的日子:先看 Hub 有沒有搬過來,有就直接回(不 list);沒有才 list KV 一次、搬進 Hub(10/27 KV 一天 1,000 次 list 被用完過)
        if (env.HUB) { const h = await hubOf(env).logGet(d); if (h && h.length) return JL(scrub(h)); }
        const out = [], rows = []; let cursor;
        try {
        do {
          const r = await env.LOGS.list({ prefix: `log:${d}:`, cursor, limit: 1000 });
          for (const k of r.keys) {
            let it = null;
            if (k.metadata && !k.metadata.big) it = k.metadata;
            else { try { const v = await env.LOGS.get(k.name); if (v) it = JSON.parse(v); } catch (e) {} }
            if (it) { out.push({ ...it, _k: k.name.slice(15) }); rows.push([k.name, it]); }   // _k = 鍵的後半(時間:代碼|標題|判別式),對照 / 刪除用
          }
          cursor = r.list_complete ? null : r.cursor;
        } while (cursor);
        } catch (e) { return J({ error: "KV 今天的 list 額度用完了(台灣時間 08:00 恢復),這天的通知稍後再讀" }, 503); }
        out.sort((a, b) => (b.t || "").localeCompare(a.t || ""));   // 新的在前,和手機本機紀錄一樣
        if (env.HUB && rows.length) { try { await hubOf(env).logImport(d, rows); } catch (e) {} }
        return JL(scrub(out));
      }
      if (lg === "del") {
        if (!(await ownerW())) return J({ error: "刪通知要 owner 鑰匙", badKey: true }, 403);   // 2026-10-29 鑰匙
        const d = url.searchParams.get("d"), t = url.searchParams.get("t") || "", code = url.searchParams.get("code") || "";
        if (!okDate(d) || !/^\d{2}:\d{2}$/.test(t) || !/^\d{4,6}[A-Z]*$/.test(code)) return J({ error: "要 d=YYYY-MM-DD、t=HH:MM、code=代號" }, 400);
        if (d >= DO_SINCE && env.HUB) return J({ ok: true, deleted: await hubOf(env).logDel(d, `log:${d}:${t}:${code}|`) });
        const r = await env.LOGS.list({ prefix: `log:${d}:${t}:${code}|`, limit: 1000 });
        for (const k of r.keys) await env.LOGS.delete(k.name);
        return J({ ok: true, deleted: r.keys.length });
      }
      if (lg === "days") {
        // 2026-10-27 21:45 不再 list KV(一個執行個體 list 一次,一天 1,000 次額度 10/27 被用完過):KV 只存到 10/24、不會再多 → 寫死;之後的在 Hub
        globalThis.__kvDays = ["2026-10-19", "2026-10-20", "2026-10-21", "2026-10-22", "2026-10-23", "2026-10-24"];
        const all = new Set(globalThis.__kvDays);
        if (env.HUB) for (const x of await hubOf(env).logDays()) all.add(x);
        return J([...all].sort());
      }
      return J({ error: "log 要是 add / get / days" }, 400);
    }

    // ── 第二條路:?yahoo=6770.TW → Yahoo 今天的 1 分K ──
    const ysym = (url.searchParams.get("yahoo") || "").trim().toUpperCase();
    if (ysym) {
      if (!/^\d{4,6}[A-Z]?\.TWO?$/.test(ysym)) {
        return new Response(JSON.stringify({ error: "yahoo 參數格式應為 代號.TW 或 代號.TWO" }), {
          status: 400, headers: { ...CORS, "Content-Type": "application/json" } });
      }
      const range = ["1d", "5d"].includes(url.searchParams.get("range")) ? url.searchParams.get("range") : "1d";
      const ytarget = `https://query1.finance.yahoo.com/v8/finance/chart/${ysym}?interval=1m&range=${range}`;
      try {
        const r = await fetch(ytarget, {
          headers: { "User-Agent": "Mozilla/5.0", "Accept": "application/json" },
          cf: { cacheTtl: 0 },
        });
        const body = await r.text();
        return new Response(body, {
          status: r.status,
          headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" },
        });
      } catch (e) {
        return new Response(JSON.stringify({ error: String(e) }), {
          status: 502, headers: { ...CORS, "Content-Type": "application/json" } });
      }
    }

    const codes = (url.searchParams.get("codes") || "").split(",").map(s => s.trim()).filter(Boolean);
    const mkts = (url.searchParams.get("mkt") || "").split(",").map(s => s.trim());
    if (!codes.length) {
      return new Response(JSON.stringify({ error: "缺少 codes 參數" }), {
        status: 400, headers: { ...CORS, "Content-Type": "application/json" } });
    }
    // 2026-11-21 使用者「全改」(檢查 W4):代號只收英數字(t00 指數是小寫)、一次最多 300 檔;mkt 只認 tse / otc / any
    //   (原本代號原封接進通道網址 → 外人可以夾帶其他參數打電腦)。沒鑰匙的(免費看盤、電腦引擎抓昨收 / 形成中的 K):每個 IP 每分鐘最多 300 次,同一組代號 2 秒內共用同一份結果(不再每次都打到電腦)
    if (codes.length > 300 || !codes.every(c => /^[0-9A-Za-z]{1,8}$/.test(c)) || !mkts.every(m => m === "" || m === "tse" || m === "otc" || m === "any"))
      return new Response(JSON.stringify({ error: "codes 只能是英數字代號(逗號分隔,最多 300 檔);mkt 只能是 tse / otc / any" }), { status: 400, headers: { ...CORS, "Content-Type": "application/json" } });
    const anon = !KI && !pushOk;
    if (anon && !ipLimit("codes", request.headers.get("CF-Connecting-IP") || "?", 300, 60e3)) return new Response(JSON.stringify({ error: "太頻繁,稍後再試" }), { status: 429, headers: { ...CORS, "Content-Type": "application/json" } });
    const qck = "q:" + codes.join(",") + "|" + mkts.join(",") + "|" + (url.searchParams.get("src") || "");
    if (anon) { const c = MC.get(qck); if (c && Date.now() - c.at < 2000) return new Response(c.v, { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } }); }
    const qOut = body => { if (anon) { MC.set(qck, { v: body, at: Date.now() }); if (MC.size > 3000) for (const k of [...MC.keys()].filter(k => k.startsWith("q:")).slice(0, 1500)) MC.delete(k); }
      return new Response(body, { status: 200, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } }); };

    // 組證交所要的格式:tse_2409.tw|otc_6147.tw|...
    // 2026-10-20 mkt=any:不知道上市上櫃(App 名單裡沒有的股票),兩邊都問,證交所只會回對的那一邊(錯的回空的,misFresh 會丟掉)
    const ex_ch = codes.flatMap((c, i) => (mkts[i] === "any") ? [`tse_${c}.tw`, `otc_${c}.tw`] : [`${(mkts[i] || "tse") === "otc" ? "otc" : "tse"}_${c}.tw`]).join("|");
    // 2026-10-22 使用者:「手機即時價也要改用元大」:先問元大中繼(格式和證交所一樣);沒登記通道、連不上、超過 1.5 秒、
    //   有要的股票元大沒有、或盤中元大資料超過 60 秒沒更新 → 照舊問證交所。&src=mis 強制問證交所
    if (env && env.LOGS && env.YT_PUSH_KEY && url.searchParams.get("src") !== "mis") {
      try {
        const qu = (await kvGetC(env, "yquote:url", 60000)) || (kvDown() ? EMER_QURL : null);
        if (qu) {
          const r = await fetch(`${qu}/quotes?codes=${encodeURIComponent(codes.join(","))}`, { headers: { "X-Quote-Key": env.YT_PUSH_KEY }, signal: AbortSignal.timeout(1500) });
          if (r.ok) {
            const y = await r.json(), hm = hhmmOf(twNow());
            const live = hm >= "09:00" && hm <= "13:31";
            if (y && Array.isArray(y.msgArray) && !(y.missing || []).length && (!live || (y.age != null && y.age < 60)))
              return qOut(JSON.stringify(y));
            // 2026-12-15 13:10 使用者「我覺得股價延遲很嚴重」:原本只要有一檔元大沒訂閱(名單外、剛加的),整批都改問證交所(證交所即時行情本身慢 40~70 秒,還常常是「-」沒成交價)
            //   → 元大有的照用元大,只有缺的那幾檔問證交所,再合在一起
            const miss = new Set((y && y.missing) || []);
            if (y && Array.isArray(y.msgArray) && miss.size && miss.size < codes.length && (!live || (y.age != null && y.age < 60))) {
              const exm = codes.map((c, i) => [c, mkts[i]]).filter(([c]) => miss.has(c)).flatMap(([c, m]) => m === "any" ? [`tse_${c}.tw`, `otc_${c}.tw`] : [`${(m || "tse") === "otc" ? "otc" : "tse"}_${c}.tw`]).join("|");
              let add = [];
              try { const jm = await misFresh(exm); add = (jm && jm.msgArray) || []; } catch (e) {}
              const have = new Set(y.msgArray.map(x => String(x.c)));
              y.msgArray = [...y.msgArray, ...add.filter(x => !have.has(String(x.c)))]; y.mis = [...miss];
              return qOut(JSON.stringify(y));
            }
          }
        }
      } catch (e) { /* 元大通道不通 → 證交所 */ }
    }
    try {
      // 2026-10-20:同時發 FRESH_N 個請求、每檔取最新的那筆(見 misFresh)
      const j = await misFresh(ex_ch);
      if (!j) return new Response(JSON.stringify({ error: "證交所接口沒有回應" }), { status: 502, headers: { ...CORS, "Content-Type": "application/json" } });
      return qOut(JSON.stringify(j));
    } catch (e) {
      return new Response(JSON.stringify({ error: String(e) }), {
        status: 502, headers: { ...CORS, "Content-Type": "application/json" } });
    }
  },
};
export default HANDLER;
