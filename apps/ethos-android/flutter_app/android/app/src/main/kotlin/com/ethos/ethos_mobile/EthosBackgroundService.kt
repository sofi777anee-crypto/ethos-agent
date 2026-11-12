package com.ethos.ethos_mobile

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.net.Uri
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat

/** Keeps an in-flight, user-started agent turn alive while Ethos is backgrounded. */
class EthosBackgroundService : Service() {
    override fun onCreate() {
        super.onCreate()
        ensureNotificationChannels(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START_TURN -> startTurn(startId)
            ACTION_COMPLETE_TURN -> completeTurn(startId)
            ACTION_STOP -> {
                clearActiveTurn(this)
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf(startId)
            }
            else -> stopSelf(startId)
        }
        return START_NOT_STICKY
    }

    private fun startTurn(startId: Int) {
        if (!notificationsAllowed(this)) {
            clearActiveTurn(this)
            stopSelf(startId)
            return
        }
        try {
            val notification = progressNotification(this)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(
                    PROGRESS_NOTIFICATION_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC,
                )
            } else {
                startForeground(PROGRESS_NOTIFICATION_ID, notification)
            }
            preferences(this).edit().putBoolean(KEY_TURN_ACTIVE, true).apply()
        } catch (_: SecurityException) {
            clearActiveTurn(this)
            stopSelf(startId)
        } catch (_: IllegalStateException) {
            clearActiveTurn(this)
            stopSelf(startId)
        }
    }

    private fun completeTurn(startId: Int) {
        val prefs = preferences(this)
        if (!prefs.getBoolean(KEY_TURN_ACTIVE, false)) {
            stopSelf(startId)
            return
        }
        prefs.edit().putBoolean(KEY_TURN_ACTIVE, false).apply()
        val wasInBackground = !prefs.getBoolean(KEY_APP_FOREGROUND, true)
        stopForeground(STOP_FOREGROUND_REMOVE)
        if (wasInBackground && notificationsAllowed(this)) {
            runCatching {
                NotificationManagerCompat.from(this).notify(
                    nextReplyNotificationId(),
                    replyNotification(this),
                )
            }
        }
        stopSelf(startId)
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onTimeout(startId: Int, fgsType: Int) {
        clearActiveTurn(this)
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf(startId)
    }

    override fun onDestroy() {
        clearActiveTurn(this)
        super.onDestroy()
    }

    companion object {
        private const val ACTION_START_TURN = "com.ethos.mobile.action.START_TURN"
        private const val ACTION_COMPLETE_TURN = "com.ethos.mobile.action.COMPLETE_TURN"
        private const val ACTION_STOP = "com.ethos.mobile.action.STOP"
        private const val PROGRESS_CHANNEL_ID = "ethos_agent_progress_v1"
        private const val REPLY_CHANNEL_ID = "ethos_agent_reply_v1"
        private const val PROGRESS_NOTIFICATION_ID = 4701
        private const val KEY_TURN_ACTIVE = "agent_turn_notification_active"
        private const val KEY_APP_FOREGROUND = "app_foreground"
        private const val PREFERENCES = "ethos_mobile_app"

        fun ensureNotificationChannels(context: Context) {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
            val manager = context.getSystemService(NotificationManager::class.java)
            val progress = NotificationChannel(
                PROGRESS_CHANNEL_ID,
                "عمل Ethos في الخلفية",
                NotificationManager.IMPORTANCE_LOW,
            ).apply {
                description = "يبين أن Ethos ما زال يعمل على طلبك."
                setSound(null, null)
                enableVibration(false)
            }
            val sound = Uri.parse("android.resource://${context.packageName}/${R.raw.ethos_reply_chime}")
            val audioAttributes = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_NOTIFICATION)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
            val replies = NotificationChannel(
                REPLY_CHANNEL_ID,
                "ردود Ethos الجديدة",
                NotificationManager.IMPORTANCE_HIGH,
            ).apply {
                description = "تنبيه مميز عند اكتمال رد Ethos أثناء وجود التطبيق في الخلفية."
                setSound(sound, audioAttributes)
                enableVibration(true)
                vibrationPattern = longArrayOf(0, 120, 70, 180)
                lockscreenVisibility = Notification.VISIBILITY_PRIVATE
            }
            manager.createNotificationChannel(progress)
            manager.createNotificationChannel(replies)
        }

        fun startTurn(context: Context) {
            if (!notificationsAllowed(context)) {
                clearActiveTurn(context)
                return
            }
            ensureNotificationChannels(context)
            preferences(context).edit().putBoolean(KEY_TURN_ACTIVE, true).apply()
            val intent = Intent(context, EthosBackgroundService::class.java)
                .setAction(ACTION_START_TURN)
            runCatching { ContextCompat.startForegroundService(context, intent) }
                .onFailure { clearActiveTurn(context) }
        }

        fun completeTurn(context: Context) {
            if (!isTurnActive(context)) return
            val intent = Intent(context, EthosBackgroundService::class.java)
                .setAction(ACTION_COMPLETE_TURN)
            runCatching { context.startService(intent) }
        }

        fun stop(context: Context) {
            clearActiveTurn(context)
            context.stopService(Intent(context, EthosBackgroundService::class.java))
        }

        fun isTurnActive(context: Context): Boolean =
            preferences(context).getBoolean(KEY_TURN_ACTIVE, false)

        fun setAppForeground(context: Context, foreground: Boolean) {
            preferences(context).edit().putBoolean(KEY_APP_FOREGROUND, foreground).apply()
        }

        private fun clearActiveTurn(context: Context) {
            preferences(context).edit().putBoolean(KEY_TURN_ACTIVE, false).apply()
        }

        private fun notificationsAllowed(context: Context): Boolean =
            NotificationManagerCompat.from(context).areNotificationsEnabled()

        private fun preferences(context: Context) =
            context.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)

        private fun progressNotification(context: Context): Notification {
            val openApp = openAppIntent(context)
            return NotificationCompat.Builder(context, PROGRESS_CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_ethos_notification)
                .setColor(0xFF188BCA.toInt())
                .setContentTitle("Ethos يعمل على طلبك")
                .setContentText("سيظهر تنبيه عند اكتمال الرد.")
                .setContentIntent(openApp)
                .setCategory(NotificationCompat.CATEGORY_SERVICE)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setAutoCancel(false)
                .build()
        }

        private fun replyNotification(context: Context): Notification {
            val openApp = openAppIntent(context)
            return NotificationCompat.Builder(context, REPLY_CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_ethos_notification)
                .setColor(0xFF188BCA.toInt())
                .setContentTitle("ردّ Ethos جاهز")
                .setContentText("اضغط للعودة إلى محادثتك ومتابعة الرد.")
                .setStyle(
                    NotificationCompat.BigTextStyle().bigText(
                        "اكتمل رد الوكيل. افتح Ethos لمتابعة المحادثة بأمان.",
                    ),
                )
                .setContentIntent(openApp)
                .setCategory(NotificationCompat.CATEGORY_MESSAGE)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .setAutoCancel(true)
                .build()
        }

        private fun openAppIntent(context: Context): PendingIntent {
            val intent = Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            return PendingIntent.getActivity(
                context,
                4702,
                intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
        }

        private fun nextReplyNotificationId(): Int =
            (System.currentTimeMillis() and 0x7fffffff).toInt().coerceAtLeast(4703)
    }
}
