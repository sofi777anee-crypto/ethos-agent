package com.ethos.ethos_mobile

import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

internal class MobileSubscriptionClient(private val serverUrl: String) {
    fun loadOverview(accessToken: String): JSONObject {
        val state = request("GET", "/api/subscription/state", accessToken)
        val plansResponse = request("GET", "/api/subscription/plans", accessToken)
        return JSONObject()
            .put("state", state)
            .put("plans", plansResponse.optJSONArray("plans") ?: JSONArray())
            .put("payment_available", plansResponse.optBoolean("payment_available", false))
    }

    fun lookupAccount(accessToken: String, identifier: String): JSONObject {
        val encoded = URLEncoder.encode(identifier.trim(), Charsets.UTF_8.name())
        return request(
            "GET",
            "/api/subscription/admin/users/lookup?identifier=$encoded",
            accessToken,
        )
    }

    fun grantPlan(
        accessToken: String,
        identifier: String,
        plan: String,
        durationDays: Int,
    ): JSONObject {
        require(identifier.trim().isNotEmpty() && identifier.length <= 254)
        require(plan in setOf("pro", "standard", "custom", "extended"))
        require(durationDays in 1..3650)
        val body = JSONObject()
            .put("identifier", identifier.trim())
            .put("plan", plan)
            .put("duration_days", durationDays)
        return request("POST", "/api/subscription/admin/grants", accessToken, body)
    }

    private fun request(
        method: String,
        path: String,
        accessToken: String,
        body: JSONObject? = null,
    ): JSONObject {
        require(accessToken.isNotBlank())
        val base = URL(serverUrl.trimEnd('/'))
        require(base.protocol.equals("https", ignoreCase = true) && !base.host.isNullOrBlank()) {
            "A secure HTTPS server URL is required."
        }
        require(base.userInfo == null && base.query == null && base.ref == null) {
            "The server URL contains unsupported components."
        }
        val connection = (URL("${serverUrl.trimEnd('/')}$path").openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 15_000
            readTimeout = 30_000
            instanceFollowRedirects = false
            useCaches = false
            setRequestProperty("Authorization", "Bearer $accessToken")
            setRequestProperty("Accept", "application/json")
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=UTF-8")
            }
        }
        try {
            if (body != null) {
                connection.outputStream.use { output ->
                    output.write(body.toString().toByteArray(Charsets.UTF_8))
                }
            }
            val status = connection.responseCode
            if (status !in 200..299) {
                connection.errorStream?.close()
                throw MobileSubscriptionHttpException(status)
            }
            val response = connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
            return JSONObject(response)
        } finally {
            connection.disconnect()
        }
    }
}

internal class MobileSubscriptionHttpException(val statusCode: Int) : IOException("Subscription request failed: HTTP $statusCode")
