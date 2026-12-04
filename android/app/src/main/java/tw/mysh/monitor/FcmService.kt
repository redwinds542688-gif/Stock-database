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
        fun register(ctx: Context, token0: String? = null) {
            thread {
                try {
                    val token = token0 ?: try { com.google.android.gms.tasks.Tasks.await(FirebaseMessaging.getInstance().token) } catch (e: Exception) { null }
                    if (token.isNullOrEmpty()) return@thread
                    val kv = ctx.getSharedPreferences("mysh.kv", Context.MODE_PRIVATE)
                    val key = kv.getString("key", "") ?: ""
                    if (key.isEmpty()) return@thread                       // 還沒輸入鑰匙:等有鑰匙再送
                    val sp = ctx.getSharedPreferences("mysh", Context.MODE_PRIVATE)
                    val sig = (token + "|" + key).hashCode().toString()
                    if (sp.getString("fcmSig", "") == sig && System.currentTimeMillis() - sp.getLong("fcmAt", 0L) < 86400_000L) return@thread
                    val c = URL(Page.WORKER + "/?push=sub&k=" + key).openConnection() as HttpURLConnection
                    c.requestMethod = "POST"; c.doOutput = true; c.connectTimeout = 10000; c.readTimeout = 10000
                    c.setRequestProperty("Content-Type", "application/json")
                    c.outputStream.use { it.write(JSONObject().put("fcm", token).put("app", ctx.packageName).toString().toByteArray()) }
                    val code = c.responseCode
                    if (code in 200..299) sp.edit().putString("fcmSig", sig).putLong("fcmAt", System.currentTimeMillis()).apply()
                    Log.i("mysh", "fcm register $code")
                    c.disconnect()
                } catch (e: Exception) { Log.w("mysh", "fcm register failed " + e.message) }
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
            if (MonitorService.nudge(vq)) return@post                  // 監控在跑:叫它的網頁讀(去重、中繼沒進場不跳 … 都照網頁原本的規則)
            if (stopped || MainActivity.visible) return@post            // 使用者自己按了停止監控 / 畫面開著(它的網頁自己會跳):不跳
            val title = d["title"] ?: return@post
            JsBridge(app, "fcm").notify(title, d["body"] ?: "", d["kind"] ?: "")
            if (MonitorService.shouldRun()) try { MonitorService.start(app) } catch (e: Exception) {}
        }
    }
}
