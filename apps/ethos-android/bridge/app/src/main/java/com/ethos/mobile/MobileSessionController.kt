package com.ethos.mobile

import com.ethos.mobile.bridge.EthosSessionClient
import com.ethos.mobile.bridge.EthosTokens
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONObject
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/** Loads the user's real session list; it never falls back to demo rows. */
class MobileSessionController(
    private val serverUrl: String,
    private val tokens: EthosTokens,
) {
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
    private val _state = MutableStateFlow<SessionState>(SessionState.Loading)
    val state: StateFlow<SessionState> = _state.asStateFlow()

    fun load() {
        _state.tryEmit(SessionState.Loading)
        executor.execute {
            try {
                val payload = EthosSessionClient(serverUrl).getSessionV2(
                    accessToken = tokens.accessToken,
                    includeMessages = false,
                    limit = 100,
                )
                _state.tryEmit(SessionState.Ready(parse(payload)))
            } catch (error: Throwable) {
                _state.tryEmit(SessionState.Error(error.message ?: "تعذر تحميل الجلسات"))
            }
        }
    }

    fun close() {
        executor.shutdownNow()
    }

    private fun parse(payload: JSONObject): List<RemoteSession> {
        val rows = payload.optJSONArray("sessions") ?: return emptyList()
        return buildList(rows.length()) {
            for (index in 0 until rows.length()) {
                val row = rows.optJSONObject(index) ?: continue
                val id = row.firstString("id", "session_id", "sessionId") ?: continue
                add(RemoteSession(
                    id = id,
                    title = row.firstString("title", "name") ?: "محادثة بدون عنوان",
                    preview = row.firstString("last_message", "preview", "description") ?: "لا توجد رسائل بعد",
                    time = row.firstString("last_active", "updated_at", "started_at", "ended_at") ?: "",
                    messageCount = row.optInt("message_count", row.optInt("messages_count", 0)),
                    active = row.optBoolean("is_active", false) || row.optBoolean("active", false),
                ))
            }
        }
    }
}

sealed interface SessionState {
    data object Loading : SessionState
    data class Ready(val sessions: List<RemoteSession>) : SessionState
    data class Error(val message: String) : SessionState
}

data class RemoteSession(
    val id: String,
    val title: String,
    val preview: String,
    val time: String,
    val messageCount: Int,
    val active: Boolean,
)

private fun JSONObject.firstString(vararg keys: String): String? = keys.firstNotNullOfOrNull { key ->
    optString(key).takeIf { it.isNotBlank() && it != "null" }
}
