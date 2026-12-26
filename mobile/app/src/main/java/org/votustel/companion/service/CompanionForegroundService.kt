package org.votustel.companion.service

import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import org.votustel.companion.CompanionApp
import org.votustel.companion.Notifications
import org.votustel.companion.model.ConnectionStatus

/**
 * Keeps the app process alive while a connection is active, so messages and
 * event polling can arrive when the app is not on screen. Android can still
 * stop the service; the app never claims guaranteed background delivery.
 */
class CompanionForegroundService : Service() {
    override fun onCreate() {
        super.onCreate()
        Notifications.ensureChannels(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val state = (application as? CompanionApp)?.repository?.connection?.value
        if (state == null || state.status != ConnectionStatus.CONNECTED) {
            stopSelf()
            return START_NOT_STICKY
        }
        val notification = Notifications.status(this, state)
        try {
            if (Build.VERSION.SDK_INT >= 34) {
                // DATA_SYNC covers Wi-Fi sessions. CONNECTED_DEVICE is added only
                // for Bluetooth, where its runtime permission has been requested.
                val type = if (state.transport == org.votustel.companion.model.TransportKind.BLUETOOTH) {
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE or ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
                } else {
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
                }
                startForeground(Notifications.STATUS_ID, notification, type)
            } else {
                startForeground(Notifications.STATUS_ID, notification)
            }
        } catch (_: Exception) {
            // The foreground service is best effort. The in-app connection stays usable.
            stopSelf()
        }
        return START_NOT_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
