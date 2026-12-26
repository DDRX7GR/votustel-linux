package org.votustel.companion.model

enum class TransportKind(val wire: String, val label: String) {
    WIFI("wifi", "Wi-Fi / LAN"),
    BLUETOOTH("bluetooth", "Bluetooth")
}

enum class ConnectionStatus { DISCONNECTED, CONNECTING, CONNECTED }

data class ConnectionState(
    val status: ConnectionStatus = ConnectionStatus.DISCONNECTED,
    val transport: TransportKind? = null,
    val desktopName: String = "",
    val desktopId: String = "",
    val address: String = "",
    val message: String = ""
)

data class PeerDevice(
    val id: String,
    val name: String,
    val transport: TransportKind,
    val host: String = "",
    val port: Int = 38465,
    val mac: String = "",
    val desktopId: String = ""
)

data class SavedConnection(
    val desktopId: String,
    val desktopName: String,
    val desktopPubkey: String,
    val transport: TransportKind,
    val host: String,
    val port: Int,
    val mac: String,
    val fingerprint: String
)

data class PairingState(
    val phase: String = "idle", // idle, code, waiting, paired, error
    val code: String = "",
    val message: String = "",
    val desktopName: String = "",
    val transport: TransportKind? = null
)

data class NotificationPrefs(
    val messages: Boolean = true,
    val updates: Boolean = true,
    val connection: Boolean = true,
    val sound: Boolean = true
)

data class PreparedChange(
    val changeId: String,
    val status: String,
    val applied: Boolean,
    val message: String
)
