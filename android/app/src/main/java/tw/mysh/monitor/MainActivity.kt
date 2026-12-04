package tw.mysh.monitor

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.widget.PopupMenu
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {
    companion object {
        @Volatile var visible = false
        @Volatile private var cur: MainActivity? = null
        /** 2026-12-04 使用者「通知了 但進場裡還沒出現 … 不同步」:推播到了,畫面開著就叫畫面那份網頁也馬上讀(不等它的 WebSocket / 15 秒保險) */
        fun nudge(vq: String) { val a = cur ?: return; if (!visible) return
            try { a.web.evaluateJavascript("(function(){ try{ var v=$vq; if (window.wsNotify && v && wsNotify.v === v) return 'same'; if (window.wsNotify && v) wsNotify.v = v; if (window.cloudNotifyNew) cloudNotifyNew(true, v || undefined); return 'ok'; }catch(e){ return 'err'; } })()", null) } catch (e: Exception) {} }
    }   // 2026-12-04 FCM:畫面開著時它的網頁自己會跳通知,推播不另外跳
    private lateinit var web: WebView
    private var pendingCam: PermissionRequest? = null   // 2026-11-01 網頁要用相機(掃鑰匙 QR Code),等使用者在系統視窗按允許

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        JsBridge.ensureChannels(this)
        web = findViewById(R.id.web)
        val bridge = JsBridge(this, "activity")
        bridge.onMenu = { runOnUiThread { showMenu(findViewById(R.id.menuBtn)) } }   // 2026-10-19:長按網頁「設定」鍵 → 開選單;右下角的「≡」隱藏起來只當錨點
        // 2026-11-02 通知欄那段的左右邊緣不當返回手勢(左右滑是切分頁);Android 規定每邊最多排除 200dp 高
        bridge.onGesture = { top, h -> runOnUiThread { try { if (android.os.Build.VERSION.SDK_INT >= 29) {
            val d = resources.displayMetrics.density; val t = (top * d).toInt(); val hh = minOf((h * d).toInt(), (200 * d).toInt()); val ew = (48 * d).toInt(); val w = web.width
            web.systemGestureExclusionRects = listOf(android.graphics.Rect(0, t, ew, t + hh), android.graphics.Rect(w - ew, t, w, t + hh)) } } catch (e: Exception) {} } }
        Page.setup(web, bridge)
        // 2026-11-01 使用者「在輸入金鑰的旁邊增設一個掃描QR Code的功能」:網頁開相機時(getUserMedia)要 App 同意;沒有相機權限就先跳系統視窗問
        web.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                runOnUiThread {
                    if (!request.resources.contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE)) { request.deny(); return@runOnUiThread }
                    if (ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                        request.grant(arrayOf(PermissionRequest.RESOURCE_VIDEO_CAPTURE))
                    } else {
                        pendingCam?.deny(); pendingCam = request
                        ActivityCompat.requestPermissions(this@MainActivity, arrayOf(Manifest.permission.CAMERA), 7)
                    }
                }
            }
        }
        web.loadUrl(Page.url(this)); loadedBuild = Page.currentBuild(this)
        web.postDelayed({ openFromIntent(intent) }, 1500)   // 2026-10-19 從通知冷啟動也要開那檔的圖
        if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        // 第一次打開:自動啟動背景監控
        if (MonitorService.shouldRun()) { if (!MonitorService.running) MonitorService.start(this) }
        else { Watchdog.schedule(this); getSharedPreferences("mysh", MODE_PRIVATE).edit().putBoolean("userStopped", false).apply() }   // 非交易時段:只排鬧鐘,服務不啟動
        handleTest(intent)
        FcmService.register(this)   // 2026-12-04 FCM 推播代碼交給雲端(鑰匙剛輸入也會在下次打開時送)
        web.postDelayed({ Updater.check(this, false) }, 4000)     // 打開 App 時靜靜檢查有沒有新版(6 小時一次)
    }

    private var lastAutoPage = 0L
    private var loadedBuild = 0L   // 這個畫面目前載入的網頁版本戳
    override fun onPause() { visible = false; super.onPause() }
    override fun onDestroy() { if (cur === this) cur = null; super.onDestroy() }
    override fun onResume() {
        super.onResume()
        visible = true; cur = this
        FcmService.register(this)   // 2026-12-04 每次回到畫面都確認推播登記(已登記、一天內就不再送;剛輸入鑰匙也會馬上送)
        // 網頁自動更新(2026-10-18;同日 1.5.27 使用者:「不需要按更新程式就自動更新完畢」):每次回到前景都比對 GitHub(原本 10 分鐘一次,
        // 現在只擋 15 秒內重複);背景服務也每 15 分鐘自己查(MonitorService),服務換好檔案後這裡回前景看到檔案比載入的新就重新載入
        val now = System.currentTimeMillis()
        if (now - lastAutoPage < 15_000L) return
        lastAutoPage = now
        thread {
            val changed = Page.autoUpdate(this)
            runOnUiThread {
                val cur = Page.currentBuild(this)
                if (changed || cur > loadedBuild) {
                    if (changed) toast("網頁已自動更新到新版 $cur")
                    loadedBuild = cur; web.loadUrl(Page.url(this))
                    if (changed && MonitorService.running) { MonitorService.stop(this); web.postDelayed({ MonitorService.start(this) }, 1500) }   // 服務自己換的就不用重啟,它已經重載過了
                }
            }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 7) {
            val r = pendingCam; pendingCam = null
            if (r != null) { if (grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED) r.grant(arrayOf(PermissionRequest.RESOURCE_VIDEO_CAPTURE)) else r.deny() }
        }
    }

    override fun onNewIntent(intent: Intent?) { super.onNewIntent(intent); setIntent(intent); handleTest(intent); openFromIntent(intent) }

    /** 2026-10-19 使用者:點通知直接跳到那檔的 K 線圖。網頁可能還沒載好,每 0.7 秒試一次,最多 20 次 */
    private fun openFromIntent(intent: Intent?, tries: Int = 0) {
        val code = intent?.getStringExtra("open_code") ?: return
        val name = intent.getStringExtra("open_name") ?: code
        if (tries >= 20) return
        val js = "(function(){ try{ if (typeof openChart === 'function' && typeof LAST_LIST !== 'undefined' && LAST_LIST){ openChart('" + code.replace("'", "") + "', '" + name.replace("'", "") + "'); return 'ok'; } }catch(e){} return ''; })()"
        web.evaluateJavascript(js) { r -> if (r == null || !r.contains("ok")) web.postDelayed({ openFromIntent(intent, tries + 1) }, 700) else intent.removeExtra("open_code") }
    }

    /** 測試鉤子(adb):am start -n tw.mysh.monitor/.MainActivity --es test notify|tick|replay */
    private fun handleTest(intent: Intent?) {
        // 2026-11-11 23:07 使用者「全改」(第三輪):測試鉤子只在 debug 版有效(正式版主畫面對外開放,別的程式可以叫「重播今天所有訊號」→ 舊訊號被當新的)
        if ((applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) == 0) return
        when (intent?.getStringExtra("test")) {
            "notify" -> { JsBridge(this, "test").notify("測試 群創 3481 做空進場 49.40", "10:24 空✓ · 停利 47.42 停損 50.14", "short")
                          JsBridge(this, "test").notify("⚠⚠ 測試 麗正 2302 停損 -1.5% 立即賣出", "09:49 09:37 進 46.00 → 現價 45.35", "loss") }
            "tick" -> web.postDelayed({ MonitorService.forceTick(false) }, 20000)
            "replay" -> web.postDelayed({ MonitorService.forceTick(true) }, 20000)
        }
    }

    private fun showMenu(anchor: TextView) {
        FcmService.report(this)   // 2026-12-04 長按設定 = 回報這台手機資訊 + 重新登記推播
        val m = PopupMenu(this, anchor)
        // 2026-10-19 使用者:「啟動 / 停止背景監控」拿掉。監控全自動;要強制重啟就長按亮著的判鍵(Android.restartMonitor);沒有手動停止(2026-10-19 11:17 使用者:「結束程式部分 取消」)
        // 2026-10-19 使用者:「已經關閉最佳化,這條便不用再出現」→ 已排除省電就不列
        if (!(getSystemService(POWER_SERVICE) as PowerManager).isIgnoringBatteryOptimizations(packageName)) m.menu.add(0, 3, 2, "關閉電池最佳化(必做)")
        // 2026-10-19 使用者:「更新 App 那條,已經是最新版就不用出現」→ 只有上次檢查發現 GitHub 有新版才列;打開選單時順便在背景再查一次,查到新版直接跳安裝提示
        // 2026-10-19 使用者:「判一綠燈有閃但螢幕綠點不見」→ 懸浮窗權限可能在更新 App 後被系統收回;沒權限時才列這一條,允許後就不再出現
        if (!Settings.canDrawOverlays(this)) m.menu.add(0, 8, 2, "允許螢幕角落監控點(需權限)")
        val newer = Updater.newerKnown(this)
        if (newer != null) m.menu.add(0, 9, 3, "更新 App 到 $newer")
        m.setOnMenuItemClickListener { item ->
            when (item.itemId) {
                3 -> batteryWhitelist()
                8 -> startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
                9 -> Updater.check(this, true)
            }
            true
        }
        if (m.menu.size() == 0) { toast("已是最新版 ${BuildConfig.VERSION_NAME},正在向 GitHub 確認…"); Updater.check(this, true, quiet = true); return }
        Updater.check(this, false, quiet = true)
        m.show()
    }

    private fun batteryWhitelist() {
        val pm = getSystemService(POWER_SERVICE) as PowerManager
        if (pm.isIgnoringBatteryOptimizations(packageName)) { toast("已經關閉電池最佳化"); return }
        try {
            startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
        } catch (e: Exception) {
            startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        }
    }

    private fun updatePage() {
        toast("下載中…")
        thread {
            val (ok, msg) = Page.update(this)
            runOnUiThread {
                AlertDialog.Builder(this).setTitle(if (ok) "更新完成" else "更新失敗").setMessage(msg).setPositiveButton("好") { _, _ ->
                    if (ok) { web.loadUrl(Page.url(this)); if (MonitorService.running) { MonitorService.stop(this); web.postDelayed({ MonitorService.start(this) }, 1500) } }
                }.show()
            }
        }
    }

    private fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_SHORT).show()

    /** 返回鍵(2026-10-19 使用者:「虛擬按鍵 返回 出現離開程式 確認 結束程式」;同日 11:17「結束程式部分 取消」→ 只剩 確認 / 取消):
     *  圖表開著就只關圖表;否則跳「離開程式?」確認 = 回桌面,背景監控照跑、通知照發;取消 = 留在程式。背景監控只能由看門狗自動管,沒有手動停止 */
    override fun onBackPressed() {
        // 2026-11-02 使用者(強制平倉視窗開著又跳「離開程式?」):先讓網頁關最上面那層(appBack:強制交易 / 鑰匙視窗、公式小視窗、設定、K 圖),都沒開才問
        web.evaluateJavascript("(function(){ try{ if (window.appBack){ var r = window.appBack(); if (r) return 'closed'; } var s = document.getElementById('sheet'); if (s && s.classList.contains('open')){ closeChart(); return 'closed'; } }catch(e){} return ''; })()") { r ->
            if (r != null && r.contains("closed")) return@evaluateJavascript
            // 2026-11-19 16:33 使用者「這個提示不用顯示 如果在主畫面按返回鍵就直接離開畫面 程式後台監控」:不再問「離開程式?」,直接回桌面(背景監控照跑、通知照發)
            moveTaskToBack(true)
        }
    }
}
