package org.votustel.companion.data

import android.content.Context
import org.votustel.companion.model.NotificationPrefs
import org.votustel.companion.model.SavedConnection
import org.votustel.companion.model.TransportKind
import org.votustel.companion.security.TokenCipher

/** Saves one paired desktop. The bearer token is encrypted with Android Keystore. */
class PairStore(context: Context) {
    private val prefs = context.getSharedPreferences("votustel_pairing", Context.MODE_PRIVATE)
    private val cipher = TokenCipher()

    fun save(connection: SavedConnection, token: String) {
        prefs.edit()
            .putString("desktop_id", connection.desktopId)
            .putString("desktop_name", connection.desktopName)
            .putString("desktop_pubkey", connection.desktopPubkey)
            .putString("transport", connection.transport.wire)
            .putString("host", connection.host)
            .putInt("port", connection.port)
            .putString("mac", connection.mac)
            .putString("fingerprint", connection.fingerprint)
            .putString("token", cipher.encrypt(token))
            .apply()
    }

    fun saveToken(token: String) {
        prefs.edit().putString("token", cipher.encrypt(token)).apply()
    }

    fun clearToken() {
        prefs.edit().remove("token").apply()
    }

    fun loadToken(): String? = prefs.getString("token", null)?.let { cipher.decrypt(it) }

    fun load(): SavedConnection? {
        val id = prefs.getString("desktop_id", null) ?: return null
        val transport = when (prefs.getString("transport", null)) {
            TransportKind.BLUETOOTH.wire -> TransportKind.BLUETOOTH
            else -> TransportKind.WIFI
        }
        return SavedConnection(
            desktopId = id,
            desktopName = prefs.getString("desktop_name", "") ?: "",
            desktopPubkey = prefs.getString("desktop_pubkey", "") ?: "",
            transport = transport,
            host = prefs.getString("host", "") ?: "",
            port = prefs.getInt("port", 38465),
            mac = prefs.getString("mac", "") ?: "",
            fingerprint = prefs.getString("fingerprint", "") ?: ""
        )
    }

    fun clear() {
        prefs.edit().clear().apply()
    }

    fun loadNotificationPrefs(): NotificationPrefs = NotificationPrefs(
        messages = prefs.getBoolean("notify_messages", true),
        updates = prefs.getBoolean("notify_updates", true),
        connection = prefs.getBoolean("notify_connection", true),
        sound = prefs.getBoolean("notify_sound", true)
    )

    fun saveNotificationPrefs(value: NotificationPrefs) {
        prefs.edit()
            .putBoolean("notify_messages", value.messages)
            .putBoolean("notify_updates", value.updates)
            .putBoolean("notify_connection", value.connection)
            .putBoolean("notify_sound", value.sound)
            .apply()
    }
}
