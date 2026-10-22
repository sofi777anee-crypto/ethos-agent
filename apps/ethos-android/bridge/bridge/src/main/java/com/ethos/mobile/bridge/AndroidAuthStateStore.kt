package com.ethos.mobile.bridge

import android.content.Context
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

/** Stores only short-lived OAuth state; access and refresh tokens use AndroidTokenStore. */
class AndroidAuthStateStore(context: Context) {
    private val preferences = EncryptedSharedPreferences.create(
        context,
        "ethos_mobile_auth_state",
        MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build(),
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
    )

    fun savePending(serverUrl: String, pkce: PkceSession) {
        preferences.edit()
            .putString(KEY_SERVER, serverUrl)
            .putString(KEY_VERIFIER, pkce.verifier)
            .putString(KEY_STATE, pkce.state)
            .apply()
    }

    fun pending(): PendingAuth? {
        val server = preferences.getString(KEY_SERVER, null) ?: return null
        val verifier = preferences.getString(KEY_VERIFIER, null) ?: return null
        val state = preferences.getString(KEY_STATE, null) ?: return null
        return PendingAuth(server, verifier, state)
    }

    fun clearPending() {
        preferences.edit().remove(KEY_SERVER).remove(KEY_VERIFIER).remove(KEY_STATE).apply()
    }

    data class PendingAuth(val serverUrl: String, val verifier: String, val state: String)

    private companion object {
        const val KEY_SERVER = "server_url"
        const val KEY_VERIFIER = "pkce_verifier"
        const val KEY_STATE = "pkce_state"
    }
}
