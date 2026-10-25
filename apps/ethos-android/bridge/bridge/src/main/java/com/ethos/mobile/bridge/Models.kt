package com.ethos.mobile.bridge

import android.util.Base64
import java.security.MessageDigest
import java.security.SecureRandom

/** Tokens returned by /auth/mobile/token and /auth/mobile/refresh. */
data class EthosTokens(
    val accessToken: String,
    val refreshToken: String,
    val tokenType: String,
    val expiresAt: String?,
    val provider: String?,
    val userId: String?,
    val displayName: String? = null,
    val email: String? = null,
)

data class PkceSession(
    val verifier: String,
    val challenge: String,
    val state: String,
) {
    companion object {
        fun create(random: SecureRandom = SecureRandom()): PkceSession {
            val verifierBytes = ByteArray(32).also(random::nextBytes)
            val stateBytes = ByteArray(24).also(random::nextBytes)
            val verifier = verifierBytes.base64Url()
            val challenge = MessageDigest.getInstance("SHA-256")
                .digest(verifier.toByteArray(Charsets.US_ASCII))
                .base64Url()
            return PkceSession(verifier, challenge, stateBytes.base64Url())
        }
    }
}

private fun ByteArray.base64Url(): String =
    Base64.encodeToString(this, Base64.NO_WRAP or Base64.NO_PADDING or Base64.URL_SAFE)

data class SessionSummary(
    val id: String,
    val storedId: String?,
    val title: String?,
    val messageCount: Int,
    val active: Boolean,
)

data class SessionCreateResult(
    val sessionId: String,
    val storedSessionId: String?,
    val info: Map<String, Any?>,
)

data class MobileEvent(
    val type: String,
    val sourceType: String?,
    val sessionId: String?,
    val text: String?,
    val rawPayload: Map<String, Any?>,
)
