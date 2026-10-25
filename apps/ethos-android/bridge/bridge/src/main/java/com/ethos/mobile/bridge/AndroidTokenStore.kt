package com.ethos.mobile.bridge

import android.content.Context
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

/** Persists bearer tokens and minimal account display metadata in encrypted preferences. */
class AndroidTokenStore(context: Context) {
    private val preferences = EncryptedSharedPreferences.create(
        context,
        "ethos_mobile_tokens",
        MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build(),
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
    )

    fun save(tokens: EthosTokens) {
        preferences.edit()
            .putString(KEY_ACCESS, tokens.accessToken)
            .putString(KEY_REFRESH, tokens.refreshToken)
            .putString(KEY_TYPE, tokens.tokenType)
            .putString(KEY_EXPIRES, tokens.expiresAt)
            .putString(KEY_PROVIDER, tokens.provider)
            .putString(KEY_USER, tokens.userId)
            .putString(KEY_DISPLAY_NAME, tokens.displayName)
            .putString(KEY_EMAIL, tokens.email)
            .apply()
    }

    fun load(): EthosTokens? {
        val access = preferences.getString(KEY_ACCESS, null) ?: return null
        val refresh = preferences.getString(KEY_REFRESH, null) ?: return null
        return EthosTokens(
            accessToken = access,
            refreshToken = refresh,
            tokenType = preferences.getString(KEY_TYPE, "Bearer") ?: "Bearer",
            expiresAt = preferences.getString(KEY_EXPIRES, null),
            provider = preferences.getString(KEY_PROVIDER, null),
            userId = preferences.getString(KEY_USER, null),
            displayName = preferences.getString(KEY_DISPLAY_NAME, null),
            email = preferences.getString(KEY_EMAIL, null),
        )
    }

    fun clear() {
        preferences.edit().clear().apply()
    }

    private companion object {
        const val KEY_ACCESS = "access_token"
        const val KEY_REFRESH = "refresh_token"
        const val KEY_TYPE = "token_type"
        const val KEY_EXPIRES = "expires_at"
        const val KEY_PROVIDER = "provider"
        const val KEY_USER = "user_id"
        const val KEY_DISPLAY_NAME = "display_name"
        const val KEY_EMAIL = "email"
    }
}
