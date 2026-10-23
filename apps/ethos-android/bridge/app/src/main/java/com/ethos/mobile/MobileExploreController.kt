package com.ethos.mobile

import com.ethos.mobile.bridge.EthosTokens
import com.ethos.mobile.bridge.JsonHttp
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MobileExploreController(
    private val serverUrl: String,
    private val tokens: EthosTokens,
) {
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
    private val _state = MutableStateFlow<ExploreState>(ExploreState.Loading)
    val state: StateFlow<ExploreState> = _state.asStateFlow()

    fun load() {
        _state.tryEmit(ExploreState.Loading)
        executor.execute {
            try {
                val client = JsonHttp()
                val modelInfo = client.get("${serverUrl.trimEnd('/')}/api/model/info", tokens.accessToken)
                val modelOptions = client.get("${serverUrl.trimEnd('/')}/api/model/options", tokens.accessToken)
                val skills = client.getArray("${serverUrl.trimEnd('/')}/api/skills", tokens.accessToken)
                val toolsets = client.getArray("${serverUrl.trimEnd('/')}/api/tools/toolsets", tokens.accessToken)
                val projects = client.get("${serverUrl.trimEnd('/')}/api/profiles/projects/tree", tokens.accessToken)
                _state.tryEmit(ExploreState.Ready(parse(modelInfo, modelOptions, skills, toolsets, projects)))
            } catch (error: Throwable) {
                _state.tryEmit(ExploreState.Error(error.message ?: "تعذر تحميل بيانات الاستكشاف"))
            }
        }
    }

    fun close() = executor.shutdownNow()

    private fun parse(
        modelInfo: JSONObject,
        modelOptions: JSONObject,
        skills: JSONArray,
        toolsets: JSONArray,
        projects: JSONObject,
    ): ExploreSnapshot {
        val models = arrayItems(modelOptions, "models")
        val modelName = modelInfo.optString("model").ifBlank { "لم يتم اختيار نموذج" }
        return ExploreSnapshot(
            modelName = modelName,
            modelCount = models.size.coerceAtLeast(countNested(modelOptions, "models")),
            skills = parseItems(skills, "name", "description"),
            tools = parseItems(toolsets, "label", "description", fallback = "name"),
            projects = parseItems(projects.optJSONArray("projects"), "name", "description", fallback = "path"),
        )
    }

    private fun parseItems(
        rows: JSONArray?,
        titleKey: String,
        descriptionKey: String,
        fallback: String? = null,
    ): List<ExploreItem> {
        if (rows == null) return emptyList()
        return buildList(rows.length()) {
            for (index in 0 until rows.length()) {
                val row = rows.optJSONObject(index) ?: continue
                val title = row.optString(titleKey).ifBlank { fallback?.let { row.optString(it) }.orEmpty() }
                if (title.isBlank()) continue
                val description = row.optString(descriptionKey).ifBlank {
                    when {
                        row.has("enabled") -> if (row.optBoolean("enabled")) "مفعلة" else "غير مفعلة"
                        row.has("tools") -> "${row.optJSONArray("tools")?.length() ?: 0} أدوات"
                        else -> "متاح في خادم Ethos"
                    }
                }
                add(ExploreItem(title, description))
            }
        }
    }

    private fun arrayItems(payload: JSONObject, key: String): List<JSONObject> {
        val array = payload.optJSONArray(key) ?: return emptyList()
        return (0 until array.length()).mapNotNull { array.optJSONObject(it) }
    }

    private fun countNested(payload: JSONObject, key: String): Int {
        val value = payload.opt(key)
        return when (value) {
            is JSONArray -> value.length()
            is JSONObject -> value.length()
            else -> 0
        }
    }
}

sealed interface ExploreState {
    data object Loading : ExploreState
    data class Ready(val data: ExploreSnapshot) : ExploreState
    data class Error(val message: String) : ExploreState
}

data class ExploreSnapshot(
    val modelName: String,
    val modelCount: Int,
    val skills: List<ExploreItem>,
    val tools: List<ExploreItem>,
    val projects: List<ExploreItem>,
)

data class ExploreItem(val title: String, val description: String)
