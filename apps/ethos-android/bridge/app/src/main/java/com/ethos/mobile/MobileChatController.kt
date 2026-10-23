package com.ethos.mobile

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

class MobileChatController(
    serverUrl: String,
    tokens: EthosTokens,
    initialSessionId: String? = null,
    private val onSessionChanged: (String) -> Unit = {},
) {
    private val _state = MutableStateFlow(ChatState())
    val state: StateFlow<ChatState> = _state.asStateFlow()
    private lateinit var socket: EthosChatSocket
    private val historyExecutor = Executors.newSingleThreadExecutor()

    init {
        if (!initialSessionId.isNullOrBlank()) loadHistory(serverUrl, tokens, initialSessionId)
        socket = EthosChatSocket(serverUrl, tokens.accessToken, object : EthosChatListener {
        override fun onConnected() {
            update { it.copy(connected = true, error = null) }
            if (initialSessionId.isNullOrBlank()) socket.createSession()
            else socket.resumeSession(initialSessionId)
        }

        override fun onSessionCreated(result: SessionCreateResult) {
            update { it.copy(sessionId = result.sessionId, loadingSession = false, error = null) }
            onSessionChanged(result.sessionId)
        }

        override fun onEvent(event: MobileEvent) {
            when (event.type) {
                "assistantTyping" -> update { it.copy(typing = true) }
                "chatDelta" -> event.text?.let { delta -> appendAssistantDelta(delta) }
                "sessionNewMessage" -> event.text?.let { finalText -> finishAssistant(finalText) }
                "statusUpdate" -> update { it.copy(status = event.text.orEmpty()) }
            }
        }

        override fun onRpcResult(id: String, result: JSONObject) {
            if (result.optString("status") == "streaming") update { it.copy(typing = true, status = "جاري تنفيذ الطلب…") }
        }

        override fun onRpcError(id: String?, code: Int, message: String) {
            update { it.copy(typing = false, loadingSession = false, error = "[$code] $message") }
        }

        override fun onClosed(code: Int, reason: String) {
            update { it.copy(connected = false, typing = false, status = "انقطع الاتصال") }
        }

        override fun onFailure(error: Throwable) {
            update { it.copy(connected = false, typing = false, loadingSession = false, error = error.message ?: "تعذر الاتصال") }
        }
        })
    }

    fun send(text: String): Boolean {
        val clean = text.trim()
        val sessionId = _state.value.sessionId ?: return false
        if (clean.isEmpty()) return false
        socket.sendMessage(sessionId, clean)
        update { it.copy(messages = it.messages + ChatMessage(true, clean), typing = true, error = null, status = "جاري التنفيذ…") }
        onSessionChanged(sessionId)
        return true
    }

    fun close() {
        socket.close()
        historyExecutor.shutdownNow()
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
)

data class ChatMessage(val fromUser: Boolean, val text: String, val streaming: Boolean = false)
