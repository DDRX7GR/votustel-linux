package org.votustel.companion

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import org.votustel.companion.model.ConnectionState
import org.votustel.companion.model.ConnectionStatus
import java.util.concurrent.atomic.AtomicInteger

object Notifications {
    const val STATUS_CHANNEL = "companion_status"
    const val ALERT_CHANNEL = "companion_alerts"
    const val STATUS_ID = 4101
    private val nextAlert = AtomicInteger(5000)

    fun ensureChannels(context: Context) {
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        manager.createNotificationChannel(
            NotificationChannel(STATUS_CHANNEL, "Companion connection", NotificationManager.IMPORTANCE_LOW).apply {
                description = "Shows the active Bluetooth or Wi-Fi connection to a VOTUSTEL desktop."
                setShowBadge(false)
            }
        )
        manager.createNotificationChannel(
            NotificationChannel(ALERT_CHANNEL, "Desktop messages and alerts", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "Messages from the desktop, connection changes and update notices."
            }
        )
    }

    private fun contentIntent(context: Context): PendingIntent {
        val intent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        return PendingIntent.getActivity(context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    }

    fun status(context: Context, state: ConnectionState): Notification {
        val via = state.transport?.label ?: "Not connected"
        val text = if (state.status == ConnectionStatus.CONNECTED) {
            "Connected via $via to ${state.desktopName.ifBlank { "desktop" }}"
        } else {
            "Not connected"
        }
        return NotificationCompat.Builder(context, STATUS_CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_signal)
            .setContentTitle("VOTUSTEL Mobile Companion")
            .setContentText(text)
            .setContentIntent(contentIntent(context))
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    fun alert(context: Context, title: String, text: String, sound: Boolean = true) {
        if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            return
        }
        ensureChannels(context)
        val builder = NotificationCompat.Builder(context, ALERT_CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_signal)
            .setContentTitle(title)
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(contentIntent(context))
            .setAutoCancel(true)
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
        if (!sound) builder.setSilent(true)
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        manager.notify(nextAlert.incrementAndGet(), builder.build())
    }
}
