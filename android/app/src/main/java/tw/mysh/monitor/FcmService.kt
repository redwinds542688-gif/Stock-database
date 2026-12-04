package tw.mysh.monitor

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/** 2026-12-04 使用者「好 先1,2 然後再來做FCM」(12:20 預掛 12:22 才通知):
 *  雲端一有新通知(?log=add)就用 Google 推播(FCM,高優先)叫醒手機 —— 鎖屏、省電、WebSocket 斷掉都收得到。
 *  收到後:背景監控在跑 → 叫它的網頁馬上讀一次通知(和 WebSocket 同一條路,網頁自己去重,不會跳兩次);
 *  監控沒在跑(被系統殺掉)而且使用者沒按停止 → 直接用推播帶來的內容跳通知,盤中再把監控叫起來。 */
class FcmService : FirebaseMessagingService() {
    companion object {
        private val main = Handler(Looper.getMainLooper())
        @Volatile private var lastV = ""

        /** 把這支手機的推播代碼交給雲端(?push=sub,帶這支手機的鑰匙);代碼 / 鑰匙沒變、一天內送過就不再送 */
        /** 登記結果寫進 App 的通知紀錄(和上次不同才寫),看得出卡在哪:沒有 Google 服務 / 沒鑰匙 / 雲端回幾號 */
        private fun state(ctx: Context, st: String) {
            val sp = ctx.getSharedPreferences("mysh", Context.MODE_PRIVATE)
            if (sp.getString("fcmState", "") == st) return
            sp.edit().putString("fcmState", st).apply()
            try { if (st == "成功") NotifLog.add(ctx, "推播登記:成功", "", "sys") else main.post { JsBridge(ctx.applicationContext, "fcm").notify("⚠ 推播登記沒成功", st, "") } } catch (e: Exception) {}   // 沒成功:跳一則通知,直接看得到原因
        }

        /** 把這支手機的推播代碼交給雲端(?push=sub,帶這支手機的鑰匙);代碼 / 鑰匙沒變、一天內送過就不再送 */
        fun register(ctx: Context, token0: String? = null) {
            thread {
                try {
                    var err = ""
                    val token = token0 ?: try { com.google.android.gms.tasks.Tasks.await(FirebaseMessaging.getInstance().token, 30, java.util.concurrent.TimeUnit.SECONDS) } catch (e: Exception) { err = (e.cause ?: e).message ?: e.javaClass.simpleName; null }
                    if (token.isNullOrEmpty()) { state(ctx, "失敗(拿不到 Google 推播代碼,這台可能沒有 Google 服務:" + err.take(60) + ")"); return@thread }
                    val kv = ctx.getSharedPreferences("mysh.kv", Context.MODE_PRIVATE)
                    val key = kv.getString("key", "") ?: ""
                    if (key.isEmpty()) { state(ctx, "等待(這台還沒輸入鑰匙)"); return@thread }
                    val sp = ctx.getSharedPreferences("mysh", Context.MODE_PRIVATE)
                    val sig = (token + "|" + key).hashCode().toString()
                    if (sp.getString("fcmSig", "") == sig && System.currentTimeMillis() - sp.getLong("fcmAt", 0L) < 86400_000L) return@thread
                    val c = URL(Page.WORKER + "/?push=sub&k=" + key).openConnection() as HttpURLConnection
                    c.requestMethod = "POST"; c.doOutput = true; c.connectTimeout = 10000; c.readTimeout = 10000
                    c.setRequestProperty("Content-Type", "application/json")
                    c.outputStream.use { it.write(JSONObject().put("fcm", token).put("app", ctx.packageName).toString().toByteArray()) }
                    val code = c.responseCode
                    if (code in 200..299) { sp.edit().putString("fcmSig", sig).putLong("fcmAt", System.currentTimeMillis()).apply(); state(ctx, "成功") }
                    else state(ctx, "失敗(雲端回 $code)")
                    Log.i("mysh", "fcm register $code")
                    c.disconnect()
                } catch (e: Exception) { Log.w("mysh", "fcm register failed " + e.message); state(ctx, "失敗(" + (e.message ?: e.javaClass.simpleName).take(60) + ")") }
            }
        }

        fun report(act: android.app.Activity) {
            thread {
                var msg: String
                try {
                    var err = ""
                    val token = try { com.google.android.gms.tasks.Tasks.await(FirebaseMessaging.getInstance().token, 20, java.util.concurrent.TimeUnit.SECONDS) } catch (e: Exception) { err = ((e.cause ?: e).message ?: e.javaClass.simpleName).take(80); "" }
                    val key = act.getSharedPreferences("mysh.kv", Context.MODE_PRIVATE).getString("key", "") ?: ""
                    val aid = try { android.provider.Settings.Secure.getString(act.contentResolver, android.provider.Settings.Secure.ANDROID_ID) ?: "" } catch (e: Exception) { "" }
                    val model = (android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL).trim()
                    if (key.isEmpty()) msg = "這台還沒輸入鑰匙,推播無法登記(型號 $model)"
                    else {
                        val c = URL(Page.WORKER + "/?push=dev&k=" + key).openConnection() as HttpURLConnection
                        c.requestMethod = "POST"; c.doOutput = true; c.connectTimeout = 10000; c.readTimeout = 10000
                        c.setRequestProperty("Content-Type", "application/json")
                        val j = JSONObject().put("fcm", token).put("err", err).put("model", model).put("sdk", android.os.Build.VERSION.SDK_INT)
                            .put("ver", BuildConfig.VERSION_NAME).put("app", act.packageName).put("aid", aid.hashCode().toString(16))
                        c.outputStream.use { it.write(j.toString().toByteArray()) }
                        val code = c.responseCode
                        val r = try { JSONObject(c.inputStream.bufferedReader().readText()) } catch (e: Exception) { JSONObject() }
                        c.disconnect()
                        msg = if (code !in 200..299) "回報失敗(雲端回 $code)"
                              else if (token.isEmpty()) "已回報:$model · 第 ${r.optInt("no")} 台 · 推播登記失敗(沒有 Google 服務:$err)"
                              else { act.getSharedPreferences("mysh", Context.MODE_PRIVATE).edit().putString("fcmState", "成功").apply(); "已回報:$model · 第 ${r.optInt("no")} 台 · 推播已登記" }
                    }
                } catch (e: Exception) { msg = "回報失敗:" + (e.message ?: e.javaClass.simpleName).take(60) }
                act.runOnUiThread { try { android.widget.Toast.makeText(act, msg, android.widget.Toast.LENGTH_LONG).show() } catch (e: Exception) {} }
            }
        }
    }

    override fun onNewToken(token: String) { register(this, token) }

    override fun onMessageReceived(msg: RemoteMessage) {
        val d = msg.data
        val v = d["v"] ?: ""
        if (v.isNotEmpty() && v == lastV) return
        lastV = v
        val stopped = getSharedPreferences("mysh", Context.MODE_PRIVATE).getBoolean("userStopped", false)
        val vq = JSONObject.quote(v)
        val app = applicationContext
        main.post {
            val title0 = d["title"] ?: ""
            if (v.isEmpty() && title0.isNotEmpty()) { JsBridge(app, "fcm").notify(title0, d["body"] ?: "", d["kind"] ?: ""); return@post }   // 雲端的測試 / 開通確認(沒有通知版本):一律直接跳
            MainActivity.nudge(vq)                                       // 畫面開著:畫面那份也馬上讀(進場 / 當沖 / 明細跟通知同步)
            if (MonitorService.nudge(vq)) return@post                  // 監控在跑:叫它的網頁讀(去重、中繼沒進場不跳 … 都照網頁原本的規則)
            if (stopped || MainActivity.visible) return@post            // 使用者自己按了停止監控 / 畫面開著(它的網頁自己會跳):不跳
            val title = d["title"] ?: return@post
            JsBridge(app, "fcm").notify(title, d["body"] ?: "", d["kind"] ?: "")
            if (MonitorService.shouldRun()) try { MonitorService.start(app) } catch (e: Exception) {}
        }
    }
}
