package com.ethos.mobile.bridge

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CompletableFuture
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

class EthosSessionClient(
    private val baseUrl: String,
    private val http: JsonHttp = JsonHttp(),
) {
    fun getSessionV2(
        accessToken: String,
        sessionId: String? = null,
        includeMessages: Boolean = true,
        limit: Int = 100,
        offset: Int = 0,
    ): JSONObject {
        val query = buildString {
            append("include_messages=").append(includeMessages)
            append("&limit=").append(limit.coerceIn(0, 100))
            append("&offset=").append(offset.coerceAtLeast(0))
            if (!sessionId.isNullOrBlank()) append("&session_id=").append(java.net.URLEncoder.encode(sessionId, "UTF-8"))
        }
        return http.get("${baseUrl.trimEnd('/')}/api/chat/getSessionV2?$query", accessToken)
    }
}

interface EthosChatListener {
    fun onConnected() {}
    fun onSessionCreated(result: SessionCreateResult) {}
    fun onEvent(event: MobileEvent) {}
    fun onRpcResult(id: String, result: JSONObject) {}
    fun onRpcError(id: String?, code: Int, message: String) {}
    fun onClosed(code: Int, reason: String) {}
    fun onFailure(error: Throwable, responseCode: Int? = null) {}
}

internal fun mobileChatWebSocketUrl(baseUrl: String): String {
    val normalized = baseUrl.trim().trimEnd('/')
    val websocketBase = when {
        normalized.startsWith("https://", ignoreCase = true) -> "wss://${normalized.substring(8)}"
        normalized.startsWith("http://", ignoreCase = true) -> "ws://${normalized.substring(7)}"
        else -> throw IllegalArgumentException("Server URL must start with http:// or https://")
    }
    return "$websocketBase/api/chat/events"
}

/** WebSocket client for /api/chat/events. Owns no tokens; the host app supplies them. */
class EthosChatSocket(
    baseUrl: String,
    bearerToken: String,
    private val listener: EthosChatListener,
    client: OkHttpClient = OkHttpClient.Builder()
        .pingInterval(20, TimeUnit.SECONDS)
        .build(),
) {
    private val wsUrl = mobileChatWebSocketUrl(baseUrl)
    private val request = Request.Builder()
        .url(wsUrl)
        .header("Authorization", "Bearer $bearerToken")
        .build()
    private val ids = AtomicLong(1)
    private val pendingRequests = java.util.concurrent.ConcurrentHashMap<String, CompletableFuture<JSONObject>>()
    private val socket: WebSocket = client.newWebSocket(request, object : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) = listener.onConnected()

        override fun onMessage(webSocket: WebSocket, text: String) {
            try {
                handle(JSONObject(text))
            } catch (error: Throwable) {
                listener.onFailure(error)
            }
        }

        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
            listener.onClosed(code, reason)
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            listener.onFailure(t, response?.code)
        }
    })

    fun createSession(): String {
        val id = ids.getAndIncrement().toString()
        send(id, "session.create", JSONObject().put("source", "mobile").put("close_on_disconnect", false))
        return id
    }

    fun resumeSession(sessionId: String): String {
        require(sessionId.isNotBlank()) { "sessionId is required" }
        val id = ids.getAndIncrement().toString()
        send(id, "session.resume", JSONObject().put("session_id", sessionId).put("eager_build", true))
        return id
    }

    fun sendMessage(
        sessionId: String,
        message: String,
        onRequestId: ((String) -> Unit)? = null,
    ): String {
        require(sessionId.isNotBlank()) { "sessionId is required" }
        require(message.isNotBlank()) { "message is required" }
        val id = ids.getAndIncrement().toString()
        onRequestId?.invoke(id)
        send(id, "sendMessage", JSONObject().put("sessionId", sessionId).put("message", message))
        return id
    }

    fun respondApproval(sessionId: String, requestId: String, choice: String, all: Boolean = false): String {
        val id = ids.getAndIncrement().toString()
        send(id, "approval.respond", JSONObject().put("session_id", sessionId).put("request_id", requestId).put("choice", choice).put("all", all))
        return id
    }

    fun respondClarify(sessionId: String, requestId: String, answer: String, questionId: String? = null): String {
        val id = ids.getAndIncrement().toString()
        val params = JSONObject().put("session_id", sessionId).put("request_id", requestId).put("answer", answer)
        if (!questionId.isNullOrBlank()) params.put("question_id", questionId)
        send(id, "clarify.respond", params)
        return id
    }

    fun respondMobileAction(sessionId: String, actionId: String, result: Map<String, Any?>): String {
        require(sessionId.isNotBlank() && actionId.isNotBlank()) { "sessionId and actionId are required" }
        val id = ids.getAndIncrement().toString()
        val params = JSONObject()
            .put("session_id", sessionId)
            .put("action_id", actionId)
            .put("result", JSONObject(result))
        send(id, "mobile.action.respond", params)
        return id
    }

    fun updateMobileAccessibility(sessionId: String, enabled: Boolean): String {
        require(sessionId.isNotBlank()) { "sessionId is required" }
        val id = ids.getAndIncrement().toString()
        send(id, "mobile.capabilities.update", JSONObject()
            .put("session_id", sessionId)
            .put("accessibility_enabled", enabled))
        return id
    }

    fun request(method: String, params: JSONObject, timeoutSeconds: Long = 30): JSONObject {
        val id = ids.getAndIncrement().toString()
        val future = CompletableFuture<JSONObject>()
        pendingRequests[id] = future
        try {
            send(id, method, params)
            return future.get(timeoutSeconds, TimeUnit.SECONDS)
        } finally {
            pendingRequests.remove(id)
        }
    }

    fun close() {
        socket.close(1000, "client closed")
    }

    private fun send(id: String, method: String, params: JSONObject) {
        check(socket.send(JSONObject()
            .put("jsonrpc", "2.0")
            .put("id", id)
            .put("method", method)
            .put("params", params).toString())) { "WebSocket is not connected" }
    }

    private fun handle(frame: JSONObject) {
        val id = frame.optString("id").ifBlank { null }
        if (frame.has("error")) {
            val error = frame.optJSONObject("error") ?: JSONObject()
            if (id != null) pendingRequests.remove(id)?.completeExceptionally(
                IllegalStateException(error.optString("message", "Unknown error")),
            )
            listener.onRpcError(id, error.optInt("code", -32000), error.optString("message", "Unknown error"))
            return
        }
        if (frame.has("result") && id != null) {
            val result = frame.optJSONObject("result") ?: JSONObject()
            pendingRequests[id]?.complete(result)
            if (result.has("session_id")) {
                listener.onSessionCreated(SessionCreateResult(
                    sessionId = result.getString("session_id"),
                    storedSessionId = result.optString("stored_session_id").ifBlank { null },
                    info = result.optJSONObject("info")?.toMap().orEmpty(),
                ))
            }
            listener.onRpcResult(id, result)
            return
        }
        if (frame.optString("method") != "event") return
        val params = frame.optJSONObject("params") ?: return
        val payload = params.optJSONObject("payload")?.toMap().orEmpty()
        val sessionId = params.optString("sessionId").ifBlank {
            params.optString("session_id").ifBlank { payload["sessionId"]?.toString().orEmpty() }
        }.ifBlank { null }
        val text = payload["text"]?.toString() ?: payload["content"]?.toString()
        listener.onEvent(MobileEvent(
            type = params.optString("type", "event"),
            sourceType = params.optString("sourceType").ifBlank { null },
            sessionId = sessionId,
            text = text,
            rawPayload = payload,
        ))
    }
}

private fun JSONObject.toMap(): Map<String, Any?> = keys().asSequence().associateWith { key ->
    when (val value = get(key)) {
        JSONObject.NULL -> null
        is JSONObject -> value.toMap()
        is JSONArray -> (0 until value.length()).map { index -> value.get(index).toSafeValue() }
        else -> value
    }
}

private fun Any?.toSafeValue(): Any? = when (this) {
    JSONObject.NULL -> null
    is JSONObject -> toMap()
    is JSONArray -> (0 until length()).map { index -> get(index).toSafeValue() }
    else -> this
}
