package com.ethos.ethos_mobile

import android.app.Activity
import android.app.DownloadManager
import android.Manifest
import android.content.ClipData
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.OpenableColumns
import android.webkit.MimeTypeMap
import androidx.browser.customtabs.CustomTabsIntent
import androidx.core.app.ActivityCompat
import androidx.core.content.FileProvider
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.core.content.ContextCompat
import com.ethos.mobile.bridge.AndroidAuthStateStore
import com.ethos.mobile.bridge.AndroidTokenStore
import com.ethos.mobile.bridge.EthosChatListener
import com.ethos.mobile.bridge.EthosChatSocket
import com.ethos.mobile.bridge.EthosAuthClient
import com.ethos.mobile.bridge.EthosSessionClient
import com.ethos.mobile.bridge.EthosTokens
import com.ethos.mobile.bridge.MobileEvent
import com.ethos.mobile.bridge.PkceSession
import com.ethos.mobile.bridge.SessionCreateResult
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.UUID

class MainActivity : FlutterActivity() {
    private val tokenStore: AndroidTokenStore by lazy(LazyThreadSafetyMode.SYNCHRONIZED) {
        AndroidTokenStore(applicationContext)
    }
    private val authStateStore: AndroidAuthStateStore by lazy(LazyThreadSafetyMode.SYNCHRONIZED) {
        AndroidAuthStateStore(applicationContext)
    }
    private val authExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    private val runtimeExecutor: ExecutorService = Executors.newFixedThreadPool(2)
    private val authLock = Any()
    private var authGeneration = 0L
    @Volatile private var chatGeneration = 0L
    @Volatile private var chatSocket: EthosChatSocket? = null
    @Volatile private var activeChatRuntimeSessionId: String? = null
    @Volatile private var activeAgentSendRequestId: String? = null
    private var authEvents: EventChannel.EventSink? = null
    private var chatEvents: EventChannel.EventSink? = null
    private var pendingAttachmentResult: MethodChannel.Result? = null
    private var pendingAttachmentAuth: AuthSnapshot? = null
    private var pendingAgentDownloadResult: MethodChannel.Result? = null
    private var pendingAgentDownloadAuth: AuthSnapshot? = null
    private var pendingAgentDownloadPath: String? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, AUTH_CHANNEL)
            .setMethodCallHandler(::handleAuthMethod)
        EventChannel(flutterEngine.dartExecutor.binaryMessenger, AUTH_EVENTS_CHANNEL)
            .setStreamHandler(object : EventChannel.StreamHandler {
                override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
                    authEvents = events
                    authExecutor.execute {
                        try {
                            val state = authStatePayload()
                            runOnUiThread {
                                if (authEvents === events) events?.success(state)
                            }
                        } catch (_: Exception) {
                            runOnUiThread {
                                if (authEvents === events) {
                                    events?.error(
                                        "auth_state_failed",
                                        "تعذر قراءة حالة تسجيل الدخول الآمنة.",
                                        null,
                                    )
                                }
                            }
                        }
                    }
                }

                override fun onCancel(arguments: Any?) {
                    authEvents = null
                }
            })
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, CHAT_CHANNEL)
            .setMethodCallHandler(::handleChatMethod)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, SUBSCRIPTION_CHANNEL)
            .setMethodCallHandler(::handleSubscriptionMethod)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, CRON_CHANNEL)
            .setMethodCallHandler(::handleCronMethod)
        EventChannel(flutterEngine.dartExecutor.binaryMessenger, CHAT_EVENTS_CHANNEL)
            .setStreamHandler(object : EventChannel.StreamHandler {
                override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
                    chatEvents = events
                }

                override fun onCancel(arguments: Any?) {
                    chatEvents = null
                }
            })
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
        super.onCreate(savedInstanceState)
        EthosBackgroundService.ensureNotificationChannels(this)
        requestNotificationPermissionOnFirstLaunch()
        intent?.data?.let(::handleOAuthCallback)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        intent.data?.let(::handleOAuthCallback)
    }

    @Deprecated("Deprecated in Android, retained for runtime permission callbacks")
    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray,
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != AGENT_FILE_DOWNLOAD_PERMISSION_REQUEST) return
        val result = pendingAgentDownloadResult
        val auth = pendingAgentDownloadAuth
        val path = pendingAgentDownloadPath
        pendingAgentDownloadResult = null
        pendingAgentDownloadAuth = null
        pendingAgentDownloadPath = null
        if (result == null) return
        if (grantResults.firstOrNull() != PackageManager.PERMISSION_GRANTED || auth == null || path.isNullOrBlank()) {
            result.error("download_permission_denied", "لزم إذن التخزين لتنزيل الملف على هذا الإصدار من Android.", null)
            return
        }
        if (!isAuthCurrent(auth.generation)) {
            result.error("auth_changed", "تغيّرت حالة تسجيل الدخول.", null)
            return
        }
        enqueueAgentFileDownload(auth, path, result)
    }

    override fun onResume() {
        super.onResume()
        EthosBackgroundService.setAppForeground(this, true)
        val sessionId = activeChatRuntimeSessionId ?: return
        val socket = chatSocket ?: return
        runCatching {
            socket.updateMobileAccessibility(
                sessionId,
                EthosAutomationAccessibilityService.isEnabled(applicationContext),
            )
        }
    }

    override fun onPause() {
        EthosBackgroundService.setAppForeground(this, false)
        super.onPause()
    }

    @Deprecated("Deprecated in Android, retained for the system document picker callback")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != FILE_PICK_REQUEST) return
        val pending = pendingAttachmentResult ?: return
        val expectedAuth = pendingAttachmentAuth
        pendingAttachmentResult = null
        pendingAttachmentAuth = null
        val uri = data?.data
        if (resultCode != Activity.RESULT_OK || uri == null) {
            pending.success(null)
            return
        }
        if (expectedAuth == null || !isAuthCurrent(expectedAuth.generation)) {
            pending.error("auth_changed", "تغيّرت حالة تسجيل الدخول؛ أعد اختيار الملف.", null)
            return
        }
        runtimeExecutor.execute {
            try {
                val uploaded = uploadChatAttachment(uri, expectedAuth)
                runOnUiThread {
                    if (isAuthCurrent(expectedAuth.generation)) pending.success(uploaded)
                    else pending.error("auth_changed", "تغيّرت حالة تسجيل الدخول.", null)
                }
            } catch (error: AttachmentUploadException) {
                runOnUiThread { pending.error(error.code, error.message, null) }
            } catch (_: Exception) {
                runOnUiThread { pending.error("upload_failed", "تعذر رفع الملف بأمان.", null) }
            }
        }
    }

    override fun onDestroy() {
        pendingAttachmentResult?.error("activity_closed", "أُغلق التطبيق قبل اكتمال رفع الملف.", null)
        pendingAttachmentResult = null
        pendingAttachmentAuth = null
        pendingAgentDownloadResult?.error("activity_closed", "أُغلق التطبيق قبل بدء تنزيل الملف.", null)
        pendingAgentDownloadResult = null
        pendingAgentDownloadAuth = null
        pendingAgentDownloadPath = null
        authExecutor.shutdownNow()
        runtimeExecutor.shutdownNow()
        if (!EthosBackgroundService.isTurnActive(applicationContext)) {
            closeActiveChat()
        }
        super.onDestroy()
    }

    private fun handleAuthMethod(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "getAuthState" -> authExecutor.execute {
                try {
                    val state = authStatePayload()
                    runOnUiThread { result.success(state) }
                } catch (_: Exception) {
                    runOnUiThread {
                        result.error(
                            "auth_state_failed",
                            "تعذر قراءة حالة تسجيل الدخول الآمنة.",
                            null,
                        )
                    }
                }
            }
            "beginLogin" -> beginLogin(call, result)
            "refresh" -> refreshTokens(result)
            "signOut" -> {
                synchronized(authLock) {
                    authGeneration += 1
                    authStateStore.clearPending()
                    tokenStore.clear()
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().remove(KEY_SERVER).apply()
                }
                activeAgentSendRequestId = null
                EthosBackgroundService.stop(applicationContext)
                closeActiveChat()
                val signedOut = mapOf("signedIn" to false, "pending" to false)
                authEvents?.success(signedOut)
                result.success(signedOut)
            }
            else -> result.notImplemented()
        }
    }

    private fun handleChatMethod(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "listSessions" -> loadSessions(result)
            "loadHistory" -> loadHistory(call, result)
            "openChat" -> openChat(call, result)
            "closeChat" -> {
                closeActiveChat()
                result.success(null)
            }
            "sendMessage" -> sendChatMessage(call, result)
            "modelOptions" -> modelOptions(call, result)
            "saveModelKey" -> saveModelKey(call, result)
            "setChatModel" -> setChatModel(call, result)
            "openExternalUrl" -> openExternalUrl(call, result)
            "getAgentFileMetadata" -> getAgentFileMetadata(call, result)
            "readAgentFilePreview" -> readAgentFilePreview(call, result)
            "downloadAgentFile" -> downloadAgentFile(call, result)
            "shareAgentFile" -> shareAgentFile(call, result)
            "openNotificationSettings" -> {
                startActivity(
                    Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                        .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, packageName),
                )
                result.success(null)
            }
            "pickAndUploadAttachment" -> pickAndUploadAttachment(result)
            "respondApproval" -> respondApproval(call, result)
            "respondClarify" -> respondClarify(call, result)
            "executeMobilePlan" -> executeMobilePlan(call, result)
            "respondMobileAction" -> respondMobileAction(call, result)
            "isAccessibilityServiceEnabled" -> result.success(
                EthosAutomationAccessibilityService.isEnabled(applicationContext),
            )
            "openAccessibilitySettings" -> {
                startActivity(Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS))
                result.success(true)
            }
            else -> result.notImplemented()
        }
    }

    private fun handleSubscriptionMethod(call: MethodCall, result: MethodChannel.Result) {
        val auth = currentAuth()
        if (auth == null) {
            result.error("not_signed_in", "سجّل الدخول أولاً لعرض الاشتراك.", null)
            return
        }
        when (call.method) {
            "loadSubscriptionOverview" -> runSubscriptionRequest(auth, result) { client ->
                client.loadOverview(auth.accessToken)
            }
            "lookupSubscriptionAccount" -> {
                val identifier = call.argument<String>("identifier")?.trim()
                if (identifier.isNullOrEmpty() || identifier.length > 254) {
                    result.error("invalid_identifier", "أدخل اسم مستخدم أو بريداً صالحاً.", null)
                    return
                }
                runSubscriptionRequest(auth, result) { client ->
                    client.lookupAccount(auth.accessToken, identifier)
                }
            }
            "grantSubscription" -> {
                val identifier = call.argument<String>("identifier")?.trim()
                val plan = call.argument<String>("plan")?.trim()
                val durationDays = call.argument<Int>("durationDays")
                if (identifier.isNullOrEmpty() || identifier.length > 254 ||
                    plan == null || plan !in setOf("pro", "standard", "custom", "extended") ||
                    durationDays == null || durationDays !in 1..3650
                ) {
                    result.error("invalid_grant", "تحقق من الحساب والخطة والمدة المحددة.", null)
                    return
                }
                runSubscriptionRequest(auth, result) { client ->
                    client.grantPlan(auth.accessToken, identifier, plan, durationDays)
                }
            }
            else -> result.notImplemented()
        }
    }

    private fun runSubscriptionRequest(
        auth: AuthSnapshot,
        result: MethodChannel.Result,
        request: (MobileSubscriptionClient) -> JSONObject,
    ) {
        runtimeExecutor.execute {
            if (!isAuthCurrent(auth.generation)) {
                runOnUiThread {
                    result.error("auth_changed", "تغيّرت جلسة الدخول؛ أعد المحاولة.", null)
                }
                return@execute
            }
            try {
                val payload = request(MobileSubscriptionClient(auth.serverUrl))
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) result.success(payload.toSafeValue())
                    else result.error("auth_changed", "تغيّرت جلسة الدخول؛ أعد المحاولة.", null)
                }
            } catch (error: MobileSubscriptionHttpException) {
                val (code, message) = when (error.statusCode) {
                    401 -> "auth_expired" to "انتهت جلسة الدخول؛ سجّل الدخول مجدداً ثم أعد المحاولة."
                    403 -> "subscription_forbidden" to "لا تملك صلاحية إجراء هذا الطلب."
                    404 -> "subscription_account_not_found" to "لم يُعثر على الحساب المطلوب."
                    else -> "subscription_request_failed" to "تعذر إكمال طلب الاشتراك؛ تحقق من الخادم وحاول مجدداً."
                }
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) result.error(code, message, null)
                    else result.error("auth_changed", "تغيّرت جلسة الدخول؛ أعد المحاولة.", null)
                }
            } catch (_: Exception) {
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) {
                        result.error(
                            "subscription_request_failed",
                            "تعذر الاتصال بخدمة الاشتراك الآمنة.",
                            null,
                        )
                    } else {
                        result.error("auth_changed", "تغيّرت جلسة الدخول؛ أعد المحاولة.", null)
                    }
                }
            }
        }
    }

    private fun handleCronMethod(call: MethodCall, result: MethodChannel.Result) {
        val auth = currentAuth()
        if (auth == null) {
            result.error("not_signed_in", "سجّل الدخول أولاً لإدارة المهام المجدولة.", null)
            return
        }
        when (call.method) {
            "loadCronOverview" -> runCronRequest(auth, result) { client ->
                client.loadOverview(auth.accessToken)
            }
            "createCronJob" -> {
                val name = call.argument<String>("name")?.trim()
                val schedule = call.argument<String>("schedule")?.trim()
                val prompt = call.argument<String>("prompt")?.trim()
                if (name.isNullOrEmpty() || name.length > 200 || schedule.isNullOrEmpty() ||
                    prompt.isNullOrEmpty() || prompt.length > 5000
                ) {
                    result.error("invalid_cron_job", "أدخل اسماً وتعليمات وموعداً صالحاً للمهمة.", null)
                    return
                }
                runCronRequest(auth, result) { client ->
                    client.createJob(auth.accessToken, name, schedule, prompt)
                }
            }
            "setCronJobPaused" -> {
                val jobId = call.argument<String>("jobId")?.trim()
                val paused = call.argument<Boolean>("paused")
                if (jobId.isNullOrEmpty() || paused == null) {
                    result.error("invalid_cron_job", "تعذر تحديد المهمة أو حالتها.", null)
                    return
                }
                runCronRequest(auth, result) { client ->
                    client.setPaused(auth.accessToken, jobId, paused)
                }
            }
            "deleteCronJob" -> {
                val jobId = call.argument<String>("jobId")?.trim()
                if (jobId.isNullOrEmpty()) {
                    result.error("invalid_cron_job", "تعذر تحديد المهمة المطلوب حذفها.", null)
                    return
                }
                runCronRequest(auth, result) { client ->
                    client.deleteJob(auth.accessToken, jobId)
                }
            }
            else -> result.notImplemented()
        }
    }

    private fun runCronRequest(
        auth: AuthSnapshot,
        result: MethodChannel.Result,
        request: (MobileCronClient) -> JSONObject,
    ) {
        runtimeExecutor.execute {
            if (!isAuthCurrent(auth.generation)) {
                runOnUiThread {
                    result.error("auth_changed", "تغيّرت جلسة الدخول؛ أعد المحاولة.", null)
                }
                return@execute
            }
            try {
                val payload = request(MobileCronClient(auth.serverUrl))
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) result.success(payload.toSafeValue())
                    else result.error("auth_changed", "تغيّرت جلسة الدخول؛ أعد المحاولة.", null)
                }
            } catch (error: MobileCronHttpException) {
                val (code, message) = when (error.statusCode) {
                    401 -> "auth_expired" to "انتهت جلسة الدخول؛ سجّل الدخول مجدداً ثم أعد المحاولة."
                    403 -> "cron_forbidden" to "لا تملك صلاحية إدارة المهام المجدولة على هذا الخادم."
                    404 -> "cron_job_not_found" to "لم يُعثر على المهمة المطلوبة."
                    else -> "cron_request_failed" to "تعذر إكمال طلب المهام المجدولة؛ تحقق من الخادم وحاول مجدداً."
                }
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) result.error(code, message, null)
                    else result.error("auth_changed", "تغيّرت جلسة الدخول؛ أعد المحاولة.", null)
                }
            } catch (_: Exception) {
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) {
                        result.error("cron_request_failed", "تعذر الاتصال بخدمة المهام المجدولة الآمنة.", null)
                    } else {
                        result.error("auth_changed", "تغيّرت جلسة الدخول؛ أعد المحاولة.", null)
                    }
                }
            }
        }
    }

    private fun loadSessions(result: MethodChannel.Result) {
        val auth = currentAuth()
        if (auth == null) {
            result.error("not_signed_in", "سجّل الدخول أولاً لعرض الجلسات.", null)
            return
        }
        runtimeExecutor.execute {
            try {
                val payload = EthosSessionClient(auth.serverUrl).getSessionV2(
                    accessToken = auth.accessToken,
                    includeMessages = false,
                    limit = 100,
                )
                val value = payload.toSafeValue()
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) result.success(value)
                    else result.error("auth_changed", "تغيّرت حالة تسجيل الدخول.", null)
                }
            } catch (_: Exception) {
                runOnUiThread { result.error("sessions_failed", "تعذر تحميل الجلسات.", null) }
            }
        }
    }

    private fun loadHistory(call: MethodCall, result: MethodChannel.Result) {
        val sessionId = call.argument<String>("sessionId")?.trim()
        if (sessionId.isNullOrBlank()) {
            result.error("invalid_session", "معرّف الجلسة غير صالح.", null)
            return
        }
        val auth = currentAuth()
        if (auth == null) {
            result.error("not_signed_in", "سجّل الدخول أولاً لعرض المحادثة.", null)
            return
        }
        runtimeExecutor.execute {
            try {
                val payload = EthosSessionClient(auth.serverUrl).getSessionV2(
                    accessToken = auth.accessToken,
                    sessionId = sessionId,
                    includeMessages = true,
                    limit = 100,
                )
                val value = payload.toSafeValue()
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) result.success(value)
                    else result.error("auth_changed", "تغيّرت حالة تسجيل الدخول.", null)
                }
            } catch (_: Exception) {
                runOnUiThread { result.error("history_failed", "تعذر تحميل سجل المحادثة.", null) }
            }
        }
    }

    private fun openChat(call: MethodCall, result: MethodChannel.Result) {
        val requestedSession = call.argument<String>("sessionId")?.trim()?.takeIf { it.isNotEmpty() }
        val auth = currentAuth()
        if (auth == null) {
            result.error("not_signed_in", "سجّل الدخول أولاً لبدء المحادثة.", null)
            return
        }

        closeActiveChat()
        val generation = chatGeneration
        val recoveredMissingSession = AtomicBoolean(false)
        try {
            lateinit var socket: EthosChatSocket
            socket = EthosChatSocket(
                auth.serverUrl,
                auth.accessToken,
                object : EthosChatListener {
                    override fun onConnected() {
                        if (generation != chatGeneration) return
                        emitChatEvent(generation, mapOf("type" to "connected"))
                        try {
                            if (requestedSession == null) socket.createSession()
                            else socket.resumeSession(requestedSession)
                        } catch (_: Exception) {
                            emitChatEvent(generation, mapOf("type" to "error", "message" to "تعذر فتح الجلسة."))
                        }
                    }

                    override fun onSessionCreated(result: SessionCreateResult) {
                        if (generation != chatGeneration) return
                        activeChatRuntimeSessionId = result.sessionId
                        runCatching {
                            socket.updateMobileAccessibility(
                                result.sessionId,
                                EthosAutomationAccessibilityService.isEnabled(applicationContext),
                            )
                        }
                        emitChatEvent(
                            generation,
                            mapOf(
                                "type" to "session_created",
                                "sessionId" to result.sessionId,
                                "storedSessionId" to result.storedSessionId,
                            ),
                        )
                    }

                    override fun onEvent(event: MobileEvent) {
                        if (generation != chatGeneration) return
                        if (event.type == "sessionNewMessage") {
                            activeAgentSendRequestId = null
                            EthosBackgroundService.completeTurn(applicationContext)
                        }
                        val allowed = setOf(
                            "tool_id", "name", "description", "context", "summary", "failed",
                            "request_id", "command", "risk", "question", "question_id",
                            "action_id", "steps",
                        )
                        val payload = event.rawPayload.filterKeys { it in allowed }
                        emitChatEvent(
                            generation,
                            mapOf(
                                "type" to event.type,
                                "sourceType" to event.sourceType,
                                "sessionId" to event.sessionId,
                                "text" to event.text,
                                "payload" to payload,
                            ),
                        )
                    }

                    override fun onRpcResult(id: String, result: JSONObject) {
                        if (generation != chatGeneration) return
                        if (id == activeAgentSendRequestId) activeAgentSendRequestId = null
                        emitChatEvent(
                            generation,
                            mapOf("type" to "rpc_result", "id" to id, "status" to result.optString("status")),
                        )
                    }

                    override fun onRpcError(id: String?, code: Int, message: String) {
                        if (generation != chatGeneration) return
                        if (id != null && id == activeAgentSendRequestId) {
                            activeAgentSendRequestId = null
                            EthosBackgroundService.stop(applicationContext)
                        }
                        if (code == 4007 && requestedSession != null &&
                            recoveredMissingSession.compareAndSet(false, true)
                        ) {
                            emitChatEvent(generation, mapOf("type" to "session_recovery"))
                            try {
                                socket.createSession()
                            } catch (_: Exception) {
                                emitChatEvent(
                                    generation,
                                    mapOf("type" to "error", "message" to "تعذر استعادة الجلسة."),
                                )
                            }
                            return
                        }
                        emitChatEvent(
                            generation,
                            mapOf(
                                "type" to "rpc_error",
                                "id" to id,
                                "code" to code,
                                "message" to message.take(300),
                            ),
                        )
                    }

                    override fun onClosed(code: Int, reason: String) {
                        emitChatEvent(generation, mapOf("type" to "closed", "code" to code))
                    }

                    override fun onFailure(error: Throwable, responseCode: Int?) {
                        val diagnostic = when {
                            responseCode != null -> "HTTP $responseCode"
                            error is java.net.UnknownHostException -> "تعذر العثور على الخادم؛ تحقق من العنوان والإنترنت"
                            error is javax.net.ssl.SSLException -> "فشل اتصال HTTPS الآمن"
                            error is java.net.SocketTimeoutException -> "انتهت مهلة الاتصال"
                            else -> "خطأ ${error.javaClass.simpleName.take(40)}"
                        }
                        emitChatEvent(
                            generation,
                            mapOf(
                                "type" to "error",
                                "message" to "تعذر الاتصال بخادم المحادثة: $diagnostic.",
                                "responseCode" to responseCode,
                            ),
                        )
                    }
                },
            )
            chatSocket = socket
            result.success(mapOf("connecting" to true, "sessionId" to requestedSession))
        } catch (_: Exception) {
            result.error("chat_start_failed", "تعذر بدء الاتصال بالمحادثة.", null)
        }
    }

    private fun sendChatMessage(call: MethodCall, result: MethodChannel.Result) {
        val sessionId = call.argument<String>("sessionId")?.trim()
        val text = call.argument<String>("message")?.trim().orEmpty()
        val attachments = call.argument<List<String>>("attachments")
            .orEmpty().map { it.trim() }.filter { it.isNotEmpty() }.distinct()
        if (attachments.size > 5) {
            result.error("too_many_attachments", "يمكن إرفاق 5 ملفات كحد أقصى.", null)
            return
        }
        if (sessionId.isNullOrBlank() || (text.isBlank() && attachments.isEmpty())) {
            result.error("invalid_message", "اكتب رسالة أو أرفق ملفاً قبل الإرسال.", null)
            return
        }
        try {
            val socket = chatSocket ?: error("Chat is not open")
            EthosBackgroundService.startTurn(applicationContext)
            val message = buildString {
                append(text.ifBlank { "يرجى فحص الملف المرفق." })
                if (attachments.isNotEmpty()) {
                    append("\n\nالمرفقات المرفوعة والمتاحة للفحص:\n")
                    append(attachments.joinToString("\n") { "- $it" })
                }
            }
            val requestId = socket.sendMessage(sessionId, message) { id ->
                activeAgentSendRequestId = id
            }
            result.success(requestId)
        } catch (_: Exception) {
            activeAgentSendRequestId = null
            EthosBackgroundService.stop(applicationContext)
            result.error("send_failed", "تعذر إرسال الرسالة؛ تحقق من الاتصال.", null)
        }
    }

    private fun modelOptions(call: MethodCall, result: MethodChannel.Result) {
        val socket = chatSocket
        if (socket == null) { result.error("chat_not_open", "افتح المحادثة قبل إعداد Flex.", null); return }
        runChatConfigurationRequest(result) {
            socket.request("model.options", JSONObject()
                .put("include_unconfigured", true)
                .put("refresh", call.argument<Boolean>("refresh") ?: false))
        }
    }

    private fun saveModelKey(call: MethodCall, result: MethodChannel.Result) {
        val slug = call.argument<String>("slug")?.trim().orEmpty()
        val apiKey = call.argument<String>("apiKey")?.trim().orEmpty()
        if (slug.isBlank() || apiKey.isBlank()) { result.error("invalid_model_key", "اختر مزوّداً وأدخل مفتاح API.", null); return }
        val socket = chatSocket
        if (socket == null) { result.error("chat_not_open", "افتح المحادثة قبل إعداد Flex.", null); return }
        runChatConfigurationRequest(result) {
            socket.request("model.save_key", JSONObject().put("slug", slug).put("api_key", apiKey))
        }
    }

    private fun setChatModel(call: MethodCall, result: MethodChannel.Result) {
        val value = call.argument<String>("value")?.trim().orEmpty()
        if (value.isBlank()) { result.error("invalid_model", "لم يتم تحديد نموذج صالح.", null); return }
        val socket = chatSocket
        if (socket == null) { result.error("chat_not_open", "افتح المحادثة قبل تغيير النموذج.", null); return }
        runChatConfigurationRequest(result) {
            socket.request("config.set", JSONObject().put("key", "model").put("value", value).put("confirm_expensive_model", true))
        }
    }

    private fun runChatConfigurationRequest(result: MethodChannel.Result, request: () -> JSONObject) {
        runtimeExecutor.execute {
            try {
                val payload = request().toSafeValue()
                runOnUiThread { result.success(payload) }
            } catch (error: Exception) {
                runOnUiThread { result.error("model_request_failed", error.message ?: "تعذر تحديث إعداد النموذج.", null) }
            }
        }
    }

    private fun respondApproval(call: MethodCall, result: MethodChannel.Result) {
        val sessionId = call.argument<String>("sessionId")?.trim()
        val requestId = call.argument<String>("requestId")?.trim()
        val choice = call.argument<String>("choice")?.trim()
            ?.takeIf { it == "allow" || it == "deny" }
        val all = call.argument<Boolean>("all") ?: false
        if (sessionId.isNullOrBlank() || requestId.isNullOrBlank() || choice == null) {
            result.error("invalid_approval", "بيانات الموافقة غير صالحة.", null)
            return
        }
        try {
            (chatSocket ?: error("Chat is not open")).respondApproval(sessionId, requestId, choice, all)
            result.success(true)
        } catch (_: Exception) {
            result.error("approval_failed", "تعذر إرسال قرار الموافقة.", null)
        }
    }

    private fun respondClarify(call: MethodCall, result: MethodChannel.Result) {
        val sessionId = call.argument<String>("sessionId")?.trim()
        val requestId = call.argument<String>("requestId")?.trim()
        val answer = call.argument<String>("answer")?.trim()
        val questionId = call.argument<String>("questionId")?.trim()
        if (sessionId.isNullOrBlank() || requestId.isNullOrBlank() || answer.isNullOrBlank()) {
            result.error("invalid_clarify", "اكتب التوضيح المطلوب أولاً.", null)
            return
        }
        try {
            (chatSocket ?: error("Chat is not open")).respondClarify(
                sessionId,
                requestId,
                answer,
                questionId,
            )
            result.success(true)
        } catch (_: Exception) {
            result.error("clarify_failed", "تعذر إرسال التوضيح.", null)
        }
    }

    private fun executeMobilePlan(call: MethodCall, result: MethodChannel.Result) {
        val rawSteps = call.argument<List<Map<String, Any?>>>("steps")
        if (rawSteps.isNullOrEmpty() || rawSteps.size > 8) {
            result.error("invalid_mobile_plan", "خطة الهاتف غير صالحة.", null)
            return
        }
        runtimeExecutor.execute {
            try {
                val response = EthosAutomationAccessibilityService.executePlan(rawSteps)
                runOnUiThread { result.success(response) }
            } catch (error: Exception) {
                runOnUiThread {
                    result.error(
                        "mobile_automation_unavailable",
                        error.message?.take(240) ?: "خدمة التحكم غير مفعّلة على هذا الهاتف.",
                        null,
                    )
                }
            }
        }
    }

    private fun respondMobileAction(call: MethodCall, result: MethodChannel.Result) {
        val sessionId = call.argument<String>("sessionId")?.trim()
        val actionId = call.argument<String>("actionId")?.trim()
        val raw = call.argument<Map<*, *>>("result")
        if (sessionId.isNullOrBlank() || actionId.isNullOrBlank() || raw == null) {
            result.error("invalid_mobile_action_result", "نتيجة إجراء الهاتف غير صالحة.", null)
            return
        }
        val safe = raw.entries.mapNotNull { (key, value) ->
            if (key is String) key to value else null
        }.toMap()
        try {
            (chatSocket ?: error("Chat is not open")).respondMobileAction(sessionId, actionId, safe)
            result.success(true)
        } catch (_: Exception) {
            result.error("mobile_action_response_failed", "تعذر إرسال نتيجة الهاتف إلى المحادثة.", null)
        }
    }

    private fun pickAndUploadAttachment(result: MethodChannel.Result) {
        val auth = currentAuth()
        if (auth == null || !isSafeServerUrl(auth.serverUrl)) {
            result.error("not_signed_in", "سجّل الدخول إلى خادم HTTPS أولاً.", null)
            return
        }
        if (pendingAttachmentResult != null) {
            result.error("picker_busy", "هناك عملية اختيار ملف جارية.", null)
            return
        }
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(Intent.EXTRA_MIME_TYPES, PICKER_MIME_TYPES)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        try {
            pendingAttachmentResult = result
            pendingAttachmentAuth = auth
            startActivityForResult(intent, FILE_PICK_REQUEST)
        } catch (_: Exception) {
            pendingAttachmentResult = null
            pendingAttachmentAuth = null
            result.error("picker_unavailable", "تعذر فتح منتقي الملفات.", null)
        }
    }

    private fun uploadChatAttachment(uri: Uri, auth: AuthSnapshot): Map<String, Any> {
        if (uri.scheme != "content") {
            throw AttachmentUploadException("invalid_file", "مصدر الملف غير مدعوم.")
        }
        val originalName = contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { cursor ->
                if (cursor.moveToFirst()) cursor.getString(cursor.getColumnIndexOrThrow(OpenableColumns.DISPLAY_NAME))
                else null
            } ?: "attachment"
        val displayName = originalName.replace('\r', '_').replace('\n', '_').replace('\u0000', '_').take(160)
        val baseName = originalName.replace('\\', '/').substringAfterLast('/')
        val extension = baseName.substringAfterLast('.', "").lowercase()
        if (extension !in ALLOWED_ATTACHMENT_EXTENSIONS) {
            throw AttachmentUploadException("unsupported_file", "نوع الملف غير مدعوم.")
        }
        val safeStem = baseName.substringBeforeLast('.', baseName)
            .replace(Regex("[^A-Za-z0-9_-]+"), "_").trim('_', '-')
            .take(80).ifBlank { "attachment" }
        val safeName = "$safeStem.$extension"
        val size = contentResolver.query(uri, arrayOf(OpenableColumns.SIZE), null, null, null)
            ?.use { cursor ->
                if (cursor.moveToFirst() && !cursor.isNull(0)) cursor.getLong(0).takeIf { it >= 0 } else null
            }
        if (size != null && size > MAX_ATTACHMENT_BYTES) {
            throw AttachmentUploadException("file_too_large", "الحد الأقصى لحجم الملف 25 ميغابايت.")
        }

        val boundary = "Ethos-${UUID.randomUUID()}"
        val mime = contentResolver.getType(uri)
            ?.takeIf { it.matches(Regex("[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+")) }
            ?: "application/octet-stream"
        val displayNamePart = (
            "--$boundary\r\n" +
                "Content-Disposition: form-data; name=\"display_name\"\r\n" +
                "Content-Type: text/plain; charset=UTF-8\r\n\r\n" +
                "$displayName\r\n"
            ).toByteArray(Charsets.UTF_8)
        val filePart = (
            "--$boundary\r\n" +
                "Content-Disposition: form-data; name=\"file\"; filename=\"$safeName\"\r\n" +
                "Content-Type: $mime\r\n\r\n"
            ).toByteArray(Charsets.UTF_8)
        val prefix = displayNamePart + filePart
        val suffix = "\r\n--$boundary--\r\n".toByteArray(Charsets.UTF_8)
        val connection = (URL("${auth.serverUrl.trimEnd('/')}/api/chat/attachments")
            .openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 15_000
            readTimeout = 180_000
            doOutput = true
            instanceFollowRedirects = false
            setRequestProperty("Authorization", "Bearer ${auth.accessToken}")
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            if (size != null && size >= 0) {
                setFixedLengthStreamingMode(prefix.size.toLong() + size + suffix.size)
            } else {
                setChunkedStreamingMode(64 * 1024)
            }
        }
        try {
            connection.outputStream.use { output ->
                output.write(prefix)
                contentResolver.openInputStream(uri)?.use { input ->
                    val buffer = ByteArray(32 * 1024)
                    var copied = 0L
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        copied += count
                        if (copied > MAX_ATTACHMENT_BYTES) {
                            throw AttachmentUploadException("file_too_large", "الحد الأقصى لحجم الملف 25 ميغابايت.")
                        }
                        output.write(buffer, 0, count)
                    }
                    if (size != null && copied != size) {
                        throw AttachmentUploadException("file_changed", "تغيّر الملف أثناء قراءته؛ أعد المحاولة.")
                    }
                } ?: throw AttachmentUploadException("file_unavailable", "تعذر قراءة الملف المحدد.")
                output.write(suffix)
            }
            val status = connection.responseCode
            if (status !in 200..299) {
                val (code, message) = when (status) {
                    401, 403 -> "auth_expired" to "انتهت صلاحية الجلسة أو لا تملك صلاحية رفع الملف."
                    413 -> "file_too_large" to "الحد الأقصى لحجم الملف 25 ميغابايت."
                    415 -> "unsupported_file" to "نوع الملف أو محتواه غير مدعوم."
                    else -> "upload_failed" to "رفض الخادم رفع الملف (HTTP $status)."
                }
                throw AttachmentUploadException(code, message)
            }
            val payload = JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
            val path = payload.optString("path").takeIf { it.startsWith("/") }
                ?: throw AttachmentUploadException("upload_failed", "لم يعُد الخادم مسار الملف بشكل صحيح.")
            return mapOf(
                "name" to payload.optString("name", safeName),
                "path" to path,
                "size" to payload.optLong("size", size ?: 0L),
            )
        } finally {
            connection.disconnect()
        }
    }

    private fun currentAuth(): AuthSnapshot? = synchronized(authLock) {
        val tokens = tokenStore.load() ?: return@synchronized null
        val serverUrl = getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_SERVER, null)
            ?: return@synchronized null
        AuthSnapshot(serverUrl, tokens.accessToken, authGeneration)
    }

    private fun isAuthCurrent(generation: Long): Boolean = synchronized(authLock) {
        authGeneration == generation && tokenStore.load() != null
    }

    private fun getAgentFileMetadata(call: MethodCall, result: MethodChannel.Result) =
        requestAgentFileJson(call, "metadata", result)

    private fun readAgentFilePreview(call: MethodCall, result: MethodChannel.Result) =
        requestAgentFileJson(call, "text-preview", result)

    private fun requestAgentFileJson(
        call: MethodCall,
        endpoint: String,
        result: MethodChannel.Result,
    ) {
        val path = call.argument<String>("path")?.trim()
        if (path.isNullOrBlank()) {
            result.error("invalid_agent_file", "مسار الملف غير صالح.", null)
            return
        }
        val auth = currentAuth()
        if (auth == null) {
            result.error("not_signed_in", "سجّل الدخول أولاً للوصول إلى الملف.", null)
            return
        }
        runtimeExecutor.execute {
            try {
                val payload = agentFileJson(auth, endpoint, path)
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) result.success(payload.toSafeValue())
                    else result.error("auth_changed", "تغيّرت حالة تسجيل الدخول.", null)
                }
            } catch (_: Exception) {
                runOnUiThread {
                    result.error("agent_file_unavailable", "تعذر الوصول إلى الملف أو معاينته.", null)
                }
            }
        }
    }

    private fun agentFileJson(auth: AuthSnapshot, endpoint: String, path: String): JSONObject {
        val uri = Uri.parse("${auth.serverUrl.trimEnd('/')}/api/files/$endpoint")
            .buildUpon().appendQueryParameter("path", path).build()
        val connection = (URL(uri.toString()).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 15_000
            readTimeout = 30_000
            instanceFollowRedirects = false
            setRequestProperty("Authorization", "Bearer ${auth.accessToken}")
            setRequestProperty("Accept", "application/json")
        }
        try {
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            if (status !in 200..299) throw IOException("Agent file request failed: $status")
            return JSONObject(body)
        } finally {
            connection.disconnect()
        }
    }

    private fun downloadAgentFile(call: MethodCall, result: MethodChannel.Result) {
        val path = call.argument<String>("path")?.trim()
        if (path.isNullOrBlank()) {
            result.error("invalid_agent_file", "مسار الملف غير صالح.", null)
            return
        }
        val auth = currentAuth()
        if (auth == null) {
            result.error("not_signed_in", "سجّل الدخول أولاً لتنزيل الملف.", null)
            return
        }
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED
        ) {
            if (pendingAgentDownloadResult != null) {
                result.error("download_in_progress", "هناك تنزيل آخر بانتظار الإذن.", null)
                return
            }
            pendingAgentDownloadResult = result
            pendingAgentDownloadAuth = auth
            pendingAgentDownloadPath = path
            ActivityCompat.requestPermissions(
                this,
                arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE),
                AGENT_FILE_DOWNLOAD_PERMISSION_REQUEST,
            )
            return
        }
        enqueueAgentFileDownload(auth, path, result)
    }

    private fun enqueueAgentFileDownload(
        auth: AuthSnapshot,
        path: String,
        result: MethodChannel.Result,
    ) {
        runtimeExecutor.execute {
            try {
                val metadata = agentFileJson(auth, "metadata", path)
                val name = safeAgentFileName(metadata.optString("name"))
                val uri = Uri.parse("${auth.serverUrl.trimEnd('/')}/api/files/download")
                    .buildUpon().appendQueryParameter("path", metadata.optString("path", path)).build()
                val request = DownloadManager.Request(uri)
                    .setTitle(name)
                    .setDescription("تنزيل ملف أنشأه Ethos")
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    .setAllowedOverMetered(true)
                    .setAllowedOverRoaming(false)
                    .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name)
                request.addRequestHeader("Authorization", "Bearer ${auth.accessToken}")
                metadata.optString("mime_type").takeIf(String::isNotBlank)?.let(request::setMimeType)
                val downloadId = (getSystemService(DOWNLOAD_SERVICE) as DownloadManager).enqueue(request)
                runOnUiThread {
                    if (isAuthCurrent(auth.generation)) result.success(downloadId)
                    else result.error("auth_changed", "تغيّرت حالة تسجيل الدخول.", null)
                }
            } catch (_: Exception) {
                runOnUiThread {
                    result.error("agent_file_download_failed", "تعذر بدء تنزيل الملف.", null)
                }
            }
        }
    }

    private fun shareAgentFile(call: MethodCall, result: MethodChannel.Result) {
        val path = call.argument<String>("path")?.trim()
        if (path.isNullOrBlank()) {
            result.error("invalid_agent_file", "مسار الملف غير صالح.", null)
            return
        }
        val auth = currentAuth()
        if (auth == null) {
            result.error("not_signed_in", "سجّل الدخول أولاً لمشاركة الملف.", null)
            return
        }
        runtimeExecutor.execute {
            var cachedFile: File? = null
            try {
                val metadata = agentFileJson(auth, "metadata", path)
                val name = safeAgentFileName(metadata.optString("name"))
                if (metadata.optLong("size", 0L) > MAX_AGENT_SHARE_BYTES) {
                    throw IOException("File exceeds the share size limit")
                }
                val readyFile = downloadAgentFileToCache(auth, metadata.optString("path", path), name)
                cachedFile = readyFile
                val mimeType = metadata.optString("mime_type")
                    .takeIf(String::isNotBlank) ?: "application/octet-stream"
                runOnUiThread {
                    try {
                        if (!isAuthCurrent(auth.generation)) {
                            result.error("auth_changed", "تغيّرت حالة تسجيل الدخول.", null)
                            return@runOnUiThread
                        }
                        val contentUri = FileProvider.getUriForFile(
                            this, "$packageName.files", readyFile,
                        )
                        val sendIntent = Intent(Intent.ACTION_SEND).apply {
                            type = mimeType
                            putExtra(Intent.EXTRA_STREAM, contentUri)
                            clipData = ClipData.newUri(contentResolver, name, contentUri)
                            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                        }
                        startActivity(Intent.createChooser(sendIntent, "مشاركة $name"))
                        result.success(true)
                    } catch (_: Exception) {
                        result.error("agent_file_share_failed", "تعذر مشاركة الملف.", null)
                    }
                }
            } catch (_: Exception) {
                cachedFile?.delete()
                runOnUiThread {
                    result.error("agent_file_share_failed", "تعذر تجهيز الملف للمشاركة.", null)
                }
            }
        }
    }

    private fun downloadAgentFileToCache(auth: AuthSnapshot, path: String, name: String): File {
        val uri = Uri.parse("${auth.serverUrl.trimEnd('/')}/api/files/download")
            .buildUpon().appendQueryParameter("path", path).build()
        val connection = (URL(uri.toString()).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 15_000
            readTimeout = 180_000
            instanceFollowRedirects = false
            setRequestProperty("Authorization", "Bearer ${auth.accessToken}")
        }
        val targetDirectory = File(cacheDir, "agent-shares").apply { mkdirs() }
        val target = File(targetDirectory, "${UUID.randomUUID()}-$name")
        try {
            if (!targetDirectory.isDirectory) throw IOException("Could not create share cache")
            if (connection.responseCode !in 200..299) throw IOException("Agent file download failed")
            connection.inputStream.use { input ->
                target.outputStream().buffered().use { output ->
                    val buffer = ByteArray(32 * 1024)
                    var totalBytes = 0L
                    while (true) {
                        val read = input.read(buffer)
                        if (read < 0) break
                        totalBytes += read
                        if (totalBytes > MAX_AGENT_SHARE_BYTES) {
                            throw IOException("File exceeds the share size limit")
                        }
                        output.write(buffer, 0, read)
                    }
                }
            }
            return target
        } catch (error: Exception) {
            target.delete()
            throw error
        } finally {
            connection.disconnect()
        }
    }

    private fun safeAgentFileName(value: String): String = value
        .substringAfterLast('/')
        .replace(Regex("[\\\\/\\x00-\\x1f]"), "_")
        .take(180)
        .ifBlank { "ethos-file" }

    private fun emitChatEvent(generation: Long, payload: Map<String, Any?>) {
        runOnUiThread {
            if (generation == chatGeneration) chatEvents?.success(payload)
        }
    }

    private fun closeActiveChat() {
        chatGeneration += 1
        activeChatRuntimeSessionId = null
        chatSocket?.close()
        chatSocket = null
    }

    private fun JSONObject.toSafeValue(): Map<String, Any?> =
        keys().asSequence().associateWith { key -> get(key).toSafeValue() }

    private fun Any?.toSafeValue(): Any? = when (this) {
        JSONObject.NULL -> null
        is JSONObject -> toSafeValue()
        is JSONArray -> (0 until length()).map { index -> get(index).toSafeValue() }
        else -> this
    }

    private fun beginLogin(call: MethodCall, result: MethodChannel.Result) {
        val serverUrl = call.argument<String>("serverUrl")?.trim()?.trimEnd('/')
        if (serverUrl.isNullOrBlank() || !isSafeServerUrl(serverUrl)) {
            result.error("invalid_server", "أدخل عنوان خادم HTTPS صالحاً.", null)
            return
        }

        try {
            val pkce = PkceSession.create()
            synchronized(authLock) {
                authGeneration += 1
                authStateStore.savePending(serverUrl, pkce)
                getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .putString(KEY_SERVER, serverUrl)
                    .apply()
            }
            val authorizeUrl = EthosAuthClient(serverUrl).authorizationUrl(pkce = pkce)
            launchBrowser(Uri.parse(authorizeUrl))
            result.success(mapOf("pending" to true, "serverUrl" to serverUrl))
        } catch (_: Exception) {
            synchronized(authLock) { authStateStore.clearPending() }
            result.error("login_start_failed", "تعذر بدء تسجيل الدخول.", null)
        }
    }

    private fun openExternalUrl(call: MethodCall, result: MethodChannel.Result) {
        val rawUrl = call.argument<String>("url")?.trim()
        val uri = rawUrl?.takeIf(String::isNotEmpty)?.let {
            runCatching { Uri.parse(it) }.getOrNull()
        }
        if (uri == null || !isSafeHttpUri(uri)) {
            result.error("invalid_url", "يفتح Ethos روابط HTTP أو HTTPS فقط.", null)
            return
        }
        try {
            launchBrowser(uri)
            result.success(true)
        } catch (_: Exception) {
            result.error("browser_unavailable", "تعذر فتح الرابط في المتصفح.", null)
        }
    }

    private fun isSafeHttpUri(uri: Uri): Boolean {
        val scheme = uri.scheme?.lowercase()
        return (scheme == "http" || scheme == "https") &&
            !uri.host.isNullOrBlank() &&
            uri.encodedUserInfo.isNullOrEmpty()
    }

    private fun launchBrowser(uri: Uri) {
        val screenHeight = resources.displayMetrics.heightPixels
        val minimumHeight = (480 * resources.displayMetrics.density).toInt()
        val initialHeight = (screenHeight * 0.88f).toInt()
            .coerceAtLeast(minimumHeight)
            .coerceAtMost(screenHeight)
        val customTab = CustomTabsIntent.Builder()
            .setToolbarColor(getColor(R.color.ethos_browser_toolbar))
            .setShowTitle(false)
            .setUrlBarHidingEnabled(false)
            .setInitialActivityHeightPx(
                initialHeight,
                CustomTabsIntent.ACTIVITY_HEIGHT_ADJUSTABLE,
            )
            .setStartAnimations(this, R.anim.custom_tab_enter, R.anim.custom_tab_stay)
            .setExitAnimations(this, R.anim.custom_tab_stay, R.anim.custom_tab_exit)
            .build()
        try {
            customTab.launchUrl(this, uri)
        } catch (_: android.content.ActivityNotFoundException) {
            startActivity(Intent(Intent.ACTION_VIEW, uri))
        }
    }

    private fun refreshTokens(result: MethodChannel.Result) {
        val request = synchronized(authLock) {
            val current = tokenStore.load()
            val serverUrl = getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_SERVER, null)
            if (current == null || serverUrl.isNullOrBlank()) {
                null
            } else {
                authGeneration += 1
                Triple(current, serverUrl, authGeneration)
            }
        }
        if (request == null) {
            result.error("not_signed_in", "لا توجد جلسة دخول لتجديدها.", null)
            return
        }

        authExecutor.execute {
            try {
                val refreshed = EthosAuthClient(request.second)
                    .refresh(request.first.refreshToken, request.first.provider)
                val committed = synchronized(authLock) {
                    if (authGeneration != request.third) {
                        false
                    } else {
                        tokenStore.save(refreshed)
                        true
                    }
                }
                runOnUiThread {
                    val state = authStatePayload()
                    if (committed) authEvents?.success(state)
                    result.success(state)
                }
            } catch (_: Exception) {
                val stillCurrent = synchronized(authLock) { authGeneration == request.third }
                runOnUiThread {
                    if (stillCurrent) {
                        result.error("refresh_failed", "تعذر تجديد جلسة الدخول.", null)
                    } else {
                        result.success(authStatePayload())
                    }
                }
            }
        }
    }

    private fun handleOAuthCallback(uri: Uri) {
        if (uri.scheme != "ethos" || uri.host != "oauth" || uri.path != "/callback") return

        val returnedError = uri.getQueryParameter("error_description")
            ?: uri.getQueryParameter("error")
        val code = uri.getQueryParameter("code")
        val returnedState = uri.getQueryParameter("state")
        var callbackError: String? = null
        val request = synchronized(authLock) {
            val pending = authStateStore.pending()
            if (pending == null || returnedState.isNullOrBlank() ||
                !constantTimeEquals(returnedState, pending.state)
            ) {
                return@synchronized null
            }

            when {
                returnedError != null -> {
                    authStateStore.clearPending()
                    callbackError = "أُلغيت عملية تسجيل الدخول."
                    null
                }
                code.isNullOrBlank() -> {
                    authStateStore.clearPending()
                    callbackError = "تعذر التحقق من رد تسجيل الدخول؛ أعد المحاولة."
                    null
                }
                else -> {
                    // Consume the verifier before asynchronous exchange to prevent replay.
                    authStateStore.clearPending()
                    Triple(pending, code, authGeneration)
                }
            }
        }

        if (request == null) {
            callbackError?.let { message ->
                emitAuthEvent(mapOf("signedIn" to false, "pending" to false, "error" to message))
            }
            return
        }

        authExecutor.execute {
            try {
                val pkce = PkceSession(
                    verifier = request.first.verifier,
                    challenge = "",
                    state = request.first.state,
                )
                val tokens = EthosAuthClient(request.first.serverUrl).exchangeCode(request.second, pkce)
                val committed = synchronized(authLock) {
                    if (authGeneration != request.third) {
                        false
                    } else {
                        tokenStore.save(tokens)
                        true
                    }
                }
                if (committed) emitAuthEvent(authStatePayload())
            } catch (_: Exception) {
                val stillCurrent = synchronized(authLock) { authGeneration == request.third }
                if (stillCurrent) {
                    emitAuthEvent(
                        mapOf(
                            "signedIn" to false,
                            "pending" to false,
                            "error" to "تعذر إكمال تسجيل الدخول.",
                        ),
                    )
                }
            }
        }
    }

    private fun requestNotificationPermissionOnFirstLaunch() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
        val preferences = getSharedPreferences(PREFS, MODE_PRIVATE)
        if (preferences.getBoolean(KEY_NOTIFICATION_PERMISSION_REQUESTED, false)) return
        preferences.edit().putBoolean(KEY_NOTIFICATION_PERMISSION_REQUESTED, true).apply()
        if (ContextCompat.checkSelfPermission(
                this,
                Manifest.permission.POST_NOTIFICATIONS,
            ) == PackageManager.PERMISSION_GRANTED
        ) return
        window.decorView.post {
            if (!isFinishing) {
                ActivityCompat.requestPermissions(
                    this,
                    arrayOf(Manifest.permission.POST_NOTIFICATIONS),
                    NOTIFICATION_PERMISSION_REQUEST,
                )
            }
        }
    }

    private fun authStatePayload(): Map<String, Any?> = synchronized(authLock) {
        val tokens: EthosTokens? = tokenStore.load()
        val serverUrl = getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_SERVER, null)
        mapOf(
            "signedIn" to (tokens != null && !serverUrl.isNullOrBlank()),
            "pending" to (authStateStore.pending() != null),
            "serverUrl" to serverUrl,
            "userId" to tokens?.userId,
            "displayName" to tokens?.displayName,
            "email" to tokens?.email,
            "provider" to tokens?.provider,
        )
    }

    private fun emitAuthEvent(payload: Map<String, Any?>) {
        runOnUiThread { authEvents?.success(payload) }
    }

    private fun isSafeServerUrl(value: String?): Boolean {
        if (value.isNullOrBlank()) return false
        return try {
            val uri = Uri.parse(value)
            uri.scheme == "https" && !uri.host.isNullOrBlank() &&
                uri.userInfo == null && uri.query == null && uri.fragment == null
        } catch (_: Exception) {
            false
        }
    }

    private fun constantTimeEquals(first: String, second: String): Boolean {
        return MessageDigest.isEqual(
            first.toByteArray(Charsets.UTF_8),
            second.toByteArray(Charsets.UTF_8),
        )
    }

    private companion object {
        const val AUTH_CHANNEL = "com.ethos.mobile/auth"
        const val AUTH_EVENTS_CHANNEL = "com.ethos.mobile/auth_events"
        const val CHAT_CHANNEL = "com.ethos.mobile/chat"
        const val CHAT_EVENTS_CHANNEL = "com.ethos.mobile/chat_events"
        const val SUBSCRIPTION_CHANNEL = "com.ethos.mobile/subscription"
        const val CRON_CHANNEL = "com.ethos.mobile/cron"
        const val PREFS = "ethos_mobile_app"
        const val KEY_SERVER = "server_url"
        const val KEY_NOTIFICATION_PERMISSION_REQUESTED = "notification_permission_requested"
        const val NOTIFICATION_PERMISSION_REQUEST = 9342
        const val FILE_PICK_REQUEST = 9341
        const val AGENT_FILE_DOWNLOAD_PERMISSION_REQUEST = 9343
        const val MAX_ATTACHMENT_BYTES = 25L * 1024 * 1024
        const val MAX_AGENT_SHARE_BYTES = 100L * 1024 * 1024
        val ALLOWED_ATTACHMENT_EXTENSIONS = setOf(
            "bmp", "csv", "docx", "gif", "jpeg", "jpg", "json", "md", "pdf", "png", "txt", "webp", "xlsx",
        )
        val PICKER_MIME_TYPES = arrayOf(
            "image/bmp", "image/gif", "image/jpeg", "image/png", "image/webp", "application/pdf",
            "text/csv", "text/markdown", "text/plain", "application/json",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    }
}

private data class AuthSnapshot(
    val serverUrl: String,
    val accessToken: String,
    val generation: Long,
)

private class AttachmentUploadException(val code: String, override val message: String) : Exception(message)
