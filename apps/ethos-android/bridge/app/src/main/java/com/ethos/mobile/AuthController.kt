package com.ethos.mobile

import android.content.Context
import android.net.Uri
import com.ethos.mobile.bridge.AndroidAuthStateStore
import com.ethos.mobile.bridge.AndroidTokenStore
import com.ethos.mobile.bridge.EthosAuthClient
import com.ethos.mobile.bridge.EthosTokens
import com.ethos.mobile.bridge.PkceSession
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

sealed interface AuthState {
    data object SignedOut : AuthState
    data object Starting : AuthState
    data class WaitingForBrowser(val serverUrl: String) : AuthState
    data class Exchanging(val serverUrl: String) : AuthState
    data class SignedIn(val serverUrl: String, val tokens: EthosTokens) : AuthState
    data class Error(val message: String) : AuthState
}

class AuthController(context: Context) {
    private val appContext = context.applicationContext
    private val tokenStore = AndroidTokenStore(appContext)
    private val authStateStore = AndroidAuthStateStore(appContext)
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
    private val _state = MutableStateFlow<AuthState>(initialState())
    val state: StateFlow<AuthState> = _state.asStateFlow()
    private val _refreshState = MutableStateFlow<RefreshState>(RefreshState.Idle)
    val refreshState: StateFlow<RefreshState> = _refreshState.asStateFlow()

    private fun initialState(): AuthState {
        val tokens = tokenStore.load() ?: return AuthState.SignedOut
        val pending = authStateStore.pending()
        val server = pending?.serverUrl ?: appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_SERVER, null)
        return if (server.isNullOrBlank()) AuthState.Error("أدخل عنوان خادم Ethos للمتابعة")
        else AuthState.SignedIn(server, tokens)
    }

    fun beginLogin(rawServerUrl: String, openBrowser: (String) -> Unit) {
        val serverUrl = normalizeServer(rawServerUrl)
            ?: run {
                _state.tryEmit(AuthState.Error("عنوان الخادم يجب أن يبدأ بـ https:// أو http://"))
                return
            }
        val pkce = PkceSession.create()
        authStateStore.savePending(serverUrl, pkce)
        appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString(KEY_SERVER, serverUrl).apply()
        _state.tryEmit(AuthState.Starting)
        try {
            val url = EthosAuthClient(serverUrl).authorizationUrl(pkce = pkce)
            _state.tryEmit(AuthState.WaitingForBrowser(serverUrl))
            openBrowser(url)
        } catch (error: Throwable) {
            authStateStore.clearPending()
            _state.tryEmit(AuthState.Error(error.message ?: "تعذر بدء تسجيل الدخول"))
        }
    }

    fun handleCallback(uri: Uri) {
        if (uri.scheme != "ethos" || uri.host != "oauth" || uri.path != "/callback") return
        val error = uri.getQueryParameter("error_description") ?: uri.getQueryParameter("error")
        if (!error.isNullOrBlank()) {
            authStateStore.clearPending()
            _state.tryEmit(AuthState.Error("ألغيت عملية تسجيل الدخول: $error"))
            return
        }
        val code = uri.getQueryParameter("code")
        val state = uri.getQueryParameter("state")
        val pending = authStateStore.pending()
        if (code.isNullOrBlank() || state.isNullOrBlank() || pending == null || state != pending.state) {
            authStateStore.clearPending()
            _state.tryEmit(AuthState.Error("فشل التحقق من رد تسجيل الدخول؛ أعد المحاولة"))
            return
        }
        _state.tryEmit(AuthState.Exchanging(pending.serverUrl))
        executor.execute {
            try {
                val pkce = PkceSession(pending.verifier, "", pending.state)
                val tokens = EthosAuthClient(pending.serverUrl).exchangeCode(code, pkce)
                tokenStore.save(tokens)
                authStateStore.clearPending()
                _state.tryEmit(AuthState.SignedIn(pending.serverUrl, tokens))
            } catch (error: Throwable) {
                authStateStore.clearPending()
                _state.tryEmit(AuthState.Error(error.message ?: "تعذر إكمال تسجيل الدخول"))
            }
        }
    }

    fun signOut() {
        authStateStore.clearPending()
        tokenStore.clear()
        appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .remove(KEY_LAST_SESSION).apply()
        _refreshState.tryEmit(RefreshState.Idle)
        _state.tryEmit(AuthState.SignedOut)
    }

    fun refresh() {
        val signedIn = _state.value as? AuthState.SignedIn ?: return
        _refreshState.tryEmit(RefreshState.Working)
        executor.execute {
            try {
                val tokens = EthosAuthClient(signedIn.serverUrl).refresh(
                    signedIn.tokens.refreshToken,
                    signedIn.tokens.provider,
                )
                tokenStore.save(tokens)
                _state.tryEmit(AuthState.SignedIn(signedIn.serverUrl, tokens))
                _refreshState.tryEmit(RefreshState.Success)
            } catch (error: Throwable) {
                _refreshState.tryEmit(RefreshState.Error(error.message ?: "تعذر تجديد الجلسة"))
            }
        }
    }

    fun close() {
        executor.shutdownNow()
    }

    private fun normalizeServer(raw: String): String? {
        val value = raw.trim().trimEnd('/')
        return value.takeIf { it.startsWith("https://") || it.startsWith("http://") }
    }

    private companion object {
        const val PREFS = "ethos_mobile_app"
        const val KEY_SERVER = "server_url"
        const val KEY_LAST_SESSION = "last_session_id"
    }
}

sealed interface RefreshState {
    data object Idle : RefreshState
    data object Working : RefreshState
    data object Success : RefreshState
    data class Error(val message: String) : RefreshState
}
