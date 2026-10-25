package com.ethos.mobile.bridge

import org.json.JSONObject
import org.json.JSONArray
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

class EthosAuthClient(
    private val baseUrl: String,
    private val http: JsonHttp = JsonHttp(),
) {
    companion object {
        const val REDIRECT_URI = "ethos://oauth/callback"
    }

    fun authorizationUrl(provider: String? = null, pkce: PkceSession): String {
        val query = linkedMapOf(
            "code_challenge" to pkce.challenge,
            "code_challenge_method" to "S256",
            "redirect_uri" to REDIRECT_URI,
            "state" to pkce.state,
        )
        if (!provider.isNullOrBlank()) query["provider"] = provider
        return "${baseUrl.trimEnd('/')}/auth/mobile/authorize?" + query.entries.joinToString("&") {
            "${it.key}=${URLEncoder.encode(it.value, Charsets.UTF_8.name())}"
        }
    }

    fun exchangeCode(code: String, pkce: PkceSession): EthosTokens =
        parseTokens(http.post("${baseUrl.trimEnd('/')}/auth/mobile/token", JSONObject()
            .put("code", code)
            .put("code_verifier", pkce.verifier)))

    fun refresh(refreshToken: String, provider: String? = null): EthosTokens {
        val body = JSONObject().put("refresh_token", refreshToken)
        if (!provider.isNullOrBlank()) body.put("provider", provider)
        return parseTokens(http.post("${baseUrl.trimEnd('/')}/auth/mobile/refresh", body))
    }

    private fun parseTokens(json: JSONObject): EthosTokens = EthosTokens(
        accessToken = json.getString("access_token"),
        refreshToken = json.getString("refresh_token"),
        tokenType = json.optString("token_type", "Bearer"),
        expiresAt = json.optString("expires_at").ifBlank { null },
        provider = json.optString("provider").ifBlank { null },
        userId = json.optString("user_id").ifBlank { null },
        displayName = json.optString("display_name").ifBlank { null },
        email = json.optString("email").ifBlank { null },
    )
}

/** Small synchronous JSON transport; call from a coroutine/worker, never Android's main thread. */
class JsonHttp {
    fun post(url: String, body: JSONObject): JSONObject = request("POST", url, null, body)

    fun get(url: String, accessToken: String): JSONObject = request("GET", url, accessToken, null)

    fun getArray(url: String, accessToken: String): JSONArray = JSONArray(requestText("GET", url, accessToken, null))

    private fun request(method: String, url: String, bearer: String?, body: JSONObject?): JSONObject {
        return JSONObject(requestText(method, url, bearer, body))
    }

    private fun requestText(method: String, url: String, bearer: String?, body: JSONObject?): String {
        val connection = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 15_000
            readTimeout = 30_000
            setRequestProperty("Accept", "application/json")
            if (!bearer.isNullOrBlank()) setRequestProperty("Authorization", "Bearer $bearer")
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
            }
        }
        try {
            if (body != null) connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            if (status !in 200..299) throw IOException("Ethos HTTP $status: ${text.take(300)}")
            return text
        } finally {
            connection.disconnect()
        }
    }
}
