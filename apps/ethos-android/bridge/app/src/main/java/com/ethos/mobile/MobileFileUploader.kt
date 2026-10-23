package com.ethos.mobile

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import android.util.Base64
import com.ethos.mobile.bridge.EthosTokens
import com.ethos.mobile.bridge.JsonHttp
import org.json.JSONObject
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MobileFileUploader(
    private val context: Context,
    private val serverUrl: String,
    private val tokens: EthosTokens,
) {
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
    private val http = JsonHttp()
    fun upload(uri: Uri, callback: (Result<UploadedFile>) -> Unit) {
        executor.execute {
            try {
                val resolver = context.contentResolver
                val bytes = resolver.openInputStream(uri)?.use { it.readBytes() } ?: error("تعذر قراءة الملف")
                require(bytes.size <= 25 * 1024 * 1024) { "حجم الملف يتجاوز 25 ميغابايت" }
                val name = resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
                    if (cursor.moveToFirst()) cursor.getString(0) else null
                } ?: "attachment-${System.currentTimeMillis()}"
                val safeName = name.replace(Regex("[^A-Za-z0-9._-]"), "_").trimStart('.').ifBlank { "attachment" }
                val mime = resolver.getType(uri) ?: "application/octet-stream"
                val body = JSONObject()
                    .put("path", "/home/ubuntu/ethos-agent/.ethos-uploads/${System.currentTimeMillis()}-$safeName")
                    .put("data_url", "data:$mime;base64,${Base64.encodeToString(bytes, Base64.NO_WRAP)}")
                    .put("overwrite", true)
                val payload = http.post("${serverUrl.trimEnd('/')}/api/files/upload", body)
                val path = payload.optString("path").ifBlank { body.getString("path") }
                callback(Result.success(UploadedFile(name, path, bytes.size.toLong())))
            } catch (error: Throwable) { callback(Result.failure(error)) }
        }
    }
    fun close() = executor.shutdownNow()
}

data class UploadedFile(val name: String, val path: String, val size: Long)
