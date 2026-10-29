package com.ethos.mobile
import android.content.Context

import com.ethos.mobile.bridge.EthosChatListener
import com.ethos.mobile.bridge.EthosChatSocket
import com.ethos.mobile.bridge.EthosTokens
import com.ethos.mobile.bridge.MobileEvent
import com.ethos.mobile.bridge.SessionCreateResult
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONObject
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit

class MobileChatController(
    context: Context,
    serverUrl: String,
    tokens: EthosTokens,
    initialSessionId: String? = null,
    private val onSessionChanged: (String) -> Unit = {},
) {
    private val _state = MutableStateFlow(ChatState())
    val state: StateFlow<ChatState> = _state.asStateFlow()
    private lateinit var socket: EthosChatSocket
    private val historyExecutor = Executors.newSingleThreadExecutor()
    private val watchdog: ScheduledExecutorService = Executors.newSingleThreadScheduledExecutor()
    private val fileUploader = MobileFileUploader(context.applicationContext, serverUrl, tokens)
    private var recoveredMissingSession = false
    private var storedSessionId: String? = initialSessionId

    init {
        if (!initialSessionId.isNullOrBlank()) loadHistory(serverUrl, tokens, initialSessionId)
        socket = EthosChatSocket(serverUrl, tokens.accessToken, object : EthosChatListener {
        override fun onConnected() {
            update { it.copy(connected = true, loadingSession = true, error = null) }
            if (initialSessionId.isNullOrBlank()) socket.createSession()
            else socket.resumeSession(initialSessionId)
            watchdog.schedule({
                if (_state.value.sessionId == null) {
                    update { it.copy(loadingSession = true, error = "لم يستجب الخادم؛ جار إنشاء جلسة جديدة…") }
                    socket.createSession()
                }
            }, 12, TimeUnit.SECONDS)
        }

        override fun onSessionCreated(result: SessionCreateResult) {
            storedSessionId = result.storedSessionId ?: storedSessionId
            update { it.copy(sessionId = result.sessionId, loadingSession = false, error = null) }
        }

        override fun onEvent(event: MobileEvent) {
            when (event.type) {
                "assistantTyping" -> update { it.copy(typing = true) }
                "chatDelta" -> event.text?.let { delta -> appendAssistantDelta(delta) }
                "sessionNewMessage" -> event.text?.let { finalText -> finishAssistant(finalText) }
                "statusUpdate" -> update { it.copy(status = event.text.orEmpty()) }
                "tool.start" -> update { it.copy(tools = it.tools + ToolActivity(
                    id = event.rawPayload["tool_id"]?.toString() ?: "tool-${System.currentTimeMillis()}",
                    name = event.rawPayload["name"]?.toString() ?: "أداة الوكيل",
                    detail = event.rawPayload["description"]?.toString() ?: event.rawPayload["context"]?.toString().orEmpty(),
                    running = true,
                )) }
                "tool.complete" -> update { current ->
                    val id = event.rawPayload["tool_id"]?.toString()
                    current.copy(tools = current.tools.map { tool ->
                        if (id != null && tool.id == id) tool.copy(detail = event.rawPayload["summary"]?.toString() ?: event.text.orEmpty(), running = false, failed = event.rawPayload["failed"] == true) else tool
                    })
                }
                "approval.request" -> update { it.copy(approval = PendingApproval(
                    requestId = event.rawPayload["request_id"]?.toString().orEmpty(),
                    description = event.rawPayload["description"]?.toString() ?: "يحتاج الوكيل إلى موافقتك قبل المتابعة.",
                    command = event.rawPayload["command"]?.toString(),
                    risk = event.rawPayload["risk"]?.toString(),
                )) }
                "approval.expire" -> update { it.copy(approval = null) }
                "clarify.request" -> update { it.copy(clarify = PendingClarify(
                    requestId = event.rawPayload["request_id"]?.toString().orEmpty(),
                    question = event.rawPayload["question"]?.toString() ?: event.text ?: "يحتاج الوكيل إلى توضيح.",
                )) }
                "clarify.expire" -> update { it.copy(clarify = null) }
            }
        }

        override fun onRpcResult(id: String, result: JSONObject) {
            if (result.optString("status") == "streaming") update { it.copy(typing = true, status = "جاري تنفيذ الطلب…") }
        }

        override fun onRpcError(id: String?, code: Int, message: String) {
            if (code == 4007 && !initialSessionId.isNullOrBlank() && !recoveredMissingSession) {
                recoveredMissingSession = true
                update { it.copy(sessionId = null, loadingSession = true, error = null, messages = emptyList()) }
                socket.createSession()
                return
            }
            update { it.copy(typing = false, loadingSession = false, error = "[$code] $message") }
        }

        override fun onClosed(code: Int, reason: String) {
            update { it.copy(connected = false, typing = false, status = "انقطع الاتصال") }
        }

        override fun onFailure(error: Throwable, responseCode: Int?) {
            val diagnostic = responseCode?.let { "HTTP $it" } ?: error.javaClass.simpleName
            update {
                it.copy(
                    connected = false,
                    typing = false,
                    loadingSession = false,
                    error = "تعذر الاتصال بخادم المحادثة ($diagnostic).",
                )
            }
        }
        })
    }

    fun send(text: String): Boolean {
        val attachmentText = _state.value.attachments.joinToString("\n") { "- ${it.path}" }
        val clean = listOf(text.trim(), if (attachmentText.isNotBlank()) "\nالملفات المرفقة المتاحة للفحص:\n$attachmentText" else "").joinToString("").trim()
        val sessionId = _state.value.sessionId ?: return false
        if (clean.isEmpty()) return false
        socket.sendMessage(sessionId, clean)
        update { it.copy(messages = it.messages + ChatMessage(true, clean), attachments = emptyList(), typing = true, error = null, status = "جاري التنفيذ…") }
        return true
    }

    fun respondApproval(choice: String, all: Boolean = false) {
        val request = _state.value.approval ?: return
        val session = _state.value.sessionId ?: return
        socket.respondApproval(session, request.requestId, choice, all)
        update { it.copy(approval = null, status = if (choice == "deny") "تم رفض العملية" else "تمت الموافقة، جار المتابعة…") }
    }

    fun respondClarify(answer: String): Boolean {
        val request = _state.value.clarify ?: return false
        val session = _state.value.sessionId ?: return false
        if (answer.trim().isEmpty()) return false
        socket.respondClarify(session, request.requestId, answer.trim())
        update { it.copy(clarify = null, status = "تم إرسال التوضيح…", typing = true) }
        return true
    }

    fun close() {
        socket.close()
        historyExecutor.shutdownNow()
        watchdog.shutdownNow()
        fileUploader.close()
    }

    fun attachFile(uri: android.net.Uri) {
        update { it.copy(uploading = true, error = null) }
        fileUploader.upload(uri) { result ->
            result.onSuccess { file -> update { it.copy(attachments = it.attachments + file, uploading = false) } }
                .onFailure { error -> update { it.copy(uploading = false, error = error.message ?: "تعذر رفع الملف") } }
        }
    }

    private fun loadHistory(serverUrl: String, tokens: EthosTokens, sessionId: String) {
        historyExecutor.execute {
            try {
                val payload = com.ethos.mobile.bridge.EthosSessionClient(serverUrl)
                    .getSessionV2(tokens.accessToken, sessionId, includeMessages = true, limit = 1)
                val history = parseHistory(payload)
                if (history.isNotEmpty()) {
                    update { current ->
                        if (current.messages.isEmpty()) current.copy(messages = history) else current
                    }
                }
            } catch (_: Throwable) {
                // The live resume remains usable even if an old transcript cannot be loaded.
            }
        }
    }

    private fun appendAssistantDelta(delta: String) {
        update { current ->
            val messages = current.messages.toMutableList()
            val last = messages.lastOrNull()
            if (last != null && !last.fromUser && last.streaming) {
                messages[messages.lastIndex] = last.copy(text = last.text + delta)
            } else {
                messages += ChatMessage(false, delta, streaming = true)
            }
            current.copy(messages = messages, typing = true)
        }
    }

    private fun finishAssistant(finalText: String) {
        update { current ->
            val messages = current.messages.toMutableList()
            val last = messages.lastOrNull()
            if (last != null && !last.fromUser && last.streaming) messages.removeAt(messages.lastIndex)
            messages += ChatMessage(false, finalText)
            current.copy(messages = messages, typing = false, status = "")
        }
        // A newly-created draft has no database row until its first prompt is persisted.
        // Notify the host only after the assistant turn completes, so it can safely resume
        // with the durable stored id without tearing down the live socket mid-create.
        storedSessionId?.let(onSessionChanged)
    }

    private fun update(transform: (ChatState) -> ChatState) {
        _state.value = transform(_state.value)
    }
}

private fun parseHistory(payload: JSONObject): List<ChatMessage> {
    val rows = payload.optJSONArray("messages") ?: return emptyList()
    return buildList(rows.length()) {
        for (index in 0 until rows.length()) {
            val row = rows.optJSONObject(index) ?: continue
            val text = row.optString("content").ifBlank { row.optString("text") }.trim()
            if (text.isBlank()) continue
            val role = row.optString("role").ifBlank { row.optString("sender") }.lowercase()
            add(ChatMessage(fromUser = role == "user" || role == "human", text = text))
        }
    }
}

data class ChatState(
    val connected: Boolean = false,
    val loadingSession: Boolean = true,
    val sessionId: String? = null,
    val messages: List<ChatMessage> = emptyList(),
    val typing: Boolean = false,
    val status: String = "",
    val error: String? = null,
    val tools: List<ToolActivity> = emptyList(),
    val approval: PendingApproval? = null,
    val clarify: PendingClarify? = null,
    val attachments: List<UploadedFile> = emptyList(),
    val uploading: Boolean = false,
)

data class ChatMessage(val fromUser: Boolean, val text: String, val streaming: Boolean = false)
data class ToolActivity(val id: String, val name: String, val detail: String, val running: Boolean, val failed: Boolean = false)
data class PendingApproval(val requestId: String, val description: String, val command: String?, val risk: String?)
data class PendingClarify(val requestId: String, val question: String)
