package com.ethos.ethos_mobile

import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

internal class MobileCronClient(private val serverUrl: String) {
    fun loadOverview(accessToken: String): JSONObject {
        val jobs = JSONArray(requestText("GET", "/api/cron/jobs?profile=all", accessToken))
        val runsResponse = JSONObject(
            requestText("GET", "/api/cron/runs?profile=all&limit=50", accessToken),
        )
        return JSONObject()
            .put("jobs", jobs)
            .put("runs", runsResponse.optJSONArray("runs") ?: JSONArray())
    }

    fun createJob(
        accessToken: String,
        name: String,
        schedule: String,
        prompt: String,
    ): JSONObject {
        val cleanName = name.trim()
        val cleanSchedule = schedule.trim()
        val cleanPrompt = prompt.trim()
        require(cleanName.isNotEmpty() && cleanName.length <= 200)
        require(cleanSchedule.isNotEmpty())
        require(cleanPrompt.isNotEmpty() && cleanPrompt.length <= 5000)
        val response = request(
            "POST",
            "/api/cron/jobs",
            accessToken,
            JSONObject()
                .put("name", cleanName)
                .put("schedule", cleanSchedule)
                .put("prompt", cleanPrompt)
                .put("deliver", "local"),
        )
        return response.optJSONObject("job") ?: response
    }

    fun setPaused(accessToken: String, jobId: String, paused: Boolean): JSONObject {
        require(jobId.matches(Regex("[A-Za-z0-9_-]{1,160}")))
        val action = if (paused) "pause" else "resume"
        val response = request("POST", "/api/cron/jobs/$jobId/$action", accessToken)
        return response.optJSONObject("job") ?: response
    }

    fun deleteJob(accessToken: String, jobId: String): JSONObject {
        require(jobId.matches(Regex("[A-Za-z0-9_-]{1,160}")))
        return request("DELETE", "/api/cron/jobs/$jobId", accessToken)
    }

    private fun request(
        method: String,
        path: String,
        accessToken: String,
        body: JSONObject? = null,
    ): JSONObject = JSONObject(requestText(method, path, accessToken, body))

    private fun requestText(
        method: String,
        path: String,
        accessToken: String,
        body: JSONObject? = null,
    ): String {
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
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            if (status !in 200..299) throw MobileCronHttpException(status)
            return text
        } finally {
            connection.disconnect()
        }
    }
}

internal class MobileCronHttpException(val statusCode: Int) : IOException("Cron request failed: HTTP $statusCode")
