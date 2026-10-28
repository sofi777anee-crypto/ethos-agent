package com.ethos.ethos_mobile

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityEvent
import android.provider.Settings
import android.text.InputType
import java.net.Inet4Address
import java.net.Inet6Address
import java.net.InetAddress
import java.util.concurrent.FutureTask
import java.util.concurrent.TimeUnit

/**
 * On-device executor for the narrowly allowlisted, user-approved Ethos action plan.
 * It never accepts shell commands, arbitrary intents, screenshots, or remote code.
 */
class EthosAutomationAccessibilityService : AccessibilityService() {
    companion object {
        @Volatile private var activeService: EthosAutomationAccessibilityService? = null

        fun isEnabled(context: android.content.Context): Boolean {
            val expected = android.content.ComponentName(context, EthosAutomationAccessibilityService::class.java)
                .flattenToString()
            val enabled = Settings.Secure.getString(
                context.contentResolver,
                Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES,
            ) ?: return false
            return enabled.split(':').any { it.equals(expected, ignoreCase = true) }
        }

        fun executePlan(steps: List<Map<String, Any?>>): Map<String, Any?> {
            val service = activeService
                ?: throw IllegalStateException("فعّل خدمة Ethos للتحكم بالجهاز من إعدادات إمكانية الوصول أولاً.")
            return service.runPlan(steps)
        }
    }

    private val mainHandler = Handler(Looper.getMainLooper())

    override fun onServiceConnected() {
        super.onServiceConnected()
        activeService = this
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // UI data is inspected only on an explicitly approved action request; events are not logged or uploaded.
    }

    override fun onInterrupt() = Unit

    override fun onDestroy() {
        if (activeService === this) activeService = null
        super.onDestroy()
    }

    private fun <T> onMain(timeoutSeconds: Long = 8, block: () -> T): T {
        if (Looper.myLooper() == Looper.getMainLooper()) return block()
        val task = FutureTask<T> { block() }
        if (!mainHandler.post(task)) throw IllegalStateException("تعذر جدولة إجراء Android.")
        return try {
            task.get(timeoutSeconds, TimeUnit.SECONDS)
        } catch (error: java.util.concurrent.TimeoutException) {
            task.cancel(false)
            throw error
        }
    }

    private fun runPlan(steps: List<Map<String, Any?>>): Map<String, Any?> {
        if (steps.isEmpty() || steps.size > 8) {
            return mapOf("status" to "failed", "steps_completed" to 0, "error" to "خطة غير صالحة.")
        }
        val stepResults = mutableListOf<Map<String, Any?>>()
        var completed = 0
        for ((index, step) in steps.withIndex()) {
            val action = step["action"] as? String ?: return failed(completed, stepResults, "إجراء غير معروف.")
            try {
                when (action) {
                    "launch_app" -> onMain {
                        val app = (step["app"] as? String)?.trim().orEmpty()
                        require(app.isNotEmpty() && app.length <= 100) { "اسم التطبيق غير صالح." }
                        launchApp(app)
                    }
                    "tap_text" -> onMain {
                        val text = (step["text"] as? String)?.trim().orEmpty()
                        require(text.isNotEmpty() && text.length <= 160) { "النص المستهدف غير صالح." }
                        tapExactText(text)
                    }
                    "type_text" -> onMain {
                        val text = step["text"] as? String ?: throw IllegalArgumentException("النص غير صالح.")
                        require(text.isNotEmpty() && text.length <= 512) { "النص يجب ألا يتجاوز 512 حرفاً." }
                        typeIntoFocusedField(text)
                    }
                    "press_back" -> onMain {
                        check(performGlobalAction(GLOBAL_ACTION_BACK)) { "تعذر تنفيذ الرجوع." }
                    }
                    "open_url" -> {
                        val raw = (step["url"] as? String)?.trim().orEmpty()
                        val uri = Uri.parse(raw)
                        val scheme = uri.scheme?.lowercase()
                        val host = uri.host
                        require((scheme == "http" || scheme == "https") && !host.isNullOrBlank() && uri.userInfo == null) {
                            "يُسمح فقط بروابط http أو https صالحة."
                        }
                        val normalizedHost = host!!.trimEnd('.').lowercase()
                        require(normalizedHost != "localhost" && listOf(
                            ".localhost", ".local", ".internal", ".lan", ".home", ".home.arpa",
                        ).none { suffix -> normalizedHost.endsWith(suffix) }) {
                            "لا يُسمح بفتح عنوان جهاز أو شبكة محلية."
                        }
                        val addresses = InetAddress.getAllByName(normalizedHost)
                        require(addresses.isNotEmpty() && addresses.all { address ->
                            isPublicInternetAddress(address)
                        }) {
                            "لا يُسمح بفتح عنوان جهاز أو شبكة محلية."
                        }
                        onMain {
                            startActivity(Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                        }
                    }
                    "wait" -> {
                        val milliseconds = step["milliseconds"] as? Int
                            ?: throw IllegalArgumentException("مدة الانتظار غير صالحة.")
                        require(milliseconds in 100..5000) { "مدة الانتظار يجب أن تكون بين 100 و5000 مللي ثانية." }
                        Thread.sleep(milliseconds.toLong())
                    }
                    else -> throw IllegalArgumentException("هذا الإجراء غير مدعوم.")
                }
                completed += 1
                stepResults += mapOf("step" to (index + 1), "action" to action, "status" to "succeeded")
            } catch (error: Exception) {
                val reason = when (error) {
                    is java.util.concurrent.TimeoutException -> "انتهت مهلة تنفيذ الإجراء."
                    is SecurityException -> "رفض Android هذا الإجراء."
                    else -> error.message?.take(200) ?: "تعذر تنفيذ الإجراء."
                }
                stepResults += mapOf("step" to (index + 1), "action" to action, "status" to "failed")
                return failed(completed, stepResults, reason)
            }
        }
        return mapOf("status" to "succeeded", "steps_completed" to completed, "steps" to stepResults)
    }

    private fun failed(completed: Int, steps: List<Map<String, Any?>>, reason: String) = mapOf(
        "status" to "failed",
        "steps_completed" to completed,
        "steps" to steps,
        "error" to reason.take(240),
    )

    private fun isPublicInternetAddress(address: InetAddress): Boolean {
        if (address.isAnyLocalAddress || address.isLoopbackAddress || address.isLinkLocalAddress ||
            address.isSiteLocalAddress || address.isMulticastAddress) return false
        val bytes = address.address.map { it.toInt() and 0xff }
        if (address is Inet4Address) {
            if (bytes[0] == 0 || bytes[0] >= 224) return false
            if (bytes[0] == 100 && bytes[1] in 64..127) return false
            if (bytes[0] == 192 && bytes[1] == 0 && bytes[2] == 0) return false
            if (bytes[0] == 192 && bytes[1] == 0 && bytes[2] == 2) return false
            if (bytes[0] == 198 && bytes[1] in 18..19) return false
            if (bytes[0] == 198 && bytes[1] == 51 && bytes[2] == 100) return false
            if (bytes[0] == 203 && bytes[1] == 0 && bytes[2] == 113) return false
        }
        if (address is Inet6Address) {
            if ((bytes[0] and 0xfe) == 0xfc) return false
            if (bytes[0] == 0x20 && bytes[1] == 0x01 && bytes[2] == 0x0d && bytes[3] == 0xb8) return false
        }
        return true
    }

    private fun launchApp(label: String) {
        val query = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val matches = packageManager.queryIntentActivities(query, 0)
        val packages = matches.filter {
            it.loadLabel(packageManager).toString().trim().equals(label, ignoreCase = true)
        }.map { it.activityInfo.packageName }.distinct()
        if (packages.isEmpty()) {
            throw IllegalStateException("لم أجد تطبيقاً باسم «$label». استخدم الاسم الظاهر أسفل أيقونته.")
        }
        if (packages.size > 1) {
            throw IllegalStateException("وجدت أكثر من تطبيق باسم «$label»؛ لم أختر واحدًا بالتخمين.")
        }
        val packageName = packages.single()
        val launch = packageManager.getLaunchIntentForPackage(packageName)
            ?: throw IllegalStateException("لا يوفّر التطبيق المحدد شاشة تشغيل.")
        startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    private fun tapExactText(expected: String) {
        val root = rootInActiveWindow ?: throw IllegalStateException("لا أستطيع قراءة عناصر الشاشة الحالية.")
        val matches = mutableListOf<AccessibilityNodeInfo>()
        findExactTexts(root, expected, matches)
        val targets = matches.mapNotNull { target ->
            var clickable: AccessibilityNodeInfo? = target
            while (clickable != null && !clickable.isClickable) clickable = clickable.parent
            clickable
        }.distinct()
        if (targets.isEmpty()) {
            throw IllegalStateException("لم أجد زرًا يطابق النص «$expected» تماماً؛ توقفت من دون تخمين.")
        }
        if (targets.size != 1) {
            throw IllegalStateException("ظهر النص «$expected» أكثر من مرة؛ لم أختر هدفًا بالتخمين.")
        }
        val node = targets.single()
        check(node.performAction(AccessibilityNodeInfo.ACTION_CLICK)) { "العنصر «$expected» غير قابل للنقر." }
    }

    private fun findExactTexts(
        node: AccessibilityNodeInfo,
        expected: String,
        matches: MutableList<AccessibilityNodeInfo>,
    ) {
        val text = node.text?.toString()?.trim()
        val description = node.contentDescription?.toString()?.trim()
        if (text?.equals(expected, ignoreCase = true) == true ||
            description?.equals(expected, ignoreCase = true) == true) matches += node
        for (index in 0 until node.childCount) {
            val child = node.getChild(index) ?: continue
            findExactTexts(child, expected, matches)
        }
    }

    private fun typeIntoFocusedField(text: String) {
        val root = rootInActiveWindow ?: throw IllegalStateException("لا يوجد حقل نشط.")
        val field = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT)
            ?: throw IllegalStateException("لم أجد حقلاً نشطاً للكتابة.")
        val inputType = field.inputType
        val variation = inputType and InputType.TYPE_MASK_VARIATION
        val passwordVariations = setOf(
            InputType.TYPE_TEXT_VARIATION_PASSWORD,
            InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD,
            InputType.TYPE_NUMBER_VARIATION_PASSWORD,
        )
        if (field.isPassword || variation in passwordVariations) {
            throw SecurityException("توقفت: لا أكتب في حقول كلمات المرور أو رموز الدخول.")
        }
        val args = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
        }
        check(field.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)) {
            "تعذر إدخال النص في الحقل النشط."
        }
    }
}
