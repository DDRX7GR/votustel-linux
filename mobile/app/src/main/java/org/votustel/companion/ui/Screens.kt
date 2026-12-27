package org.votustel.companion.ui

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch
import org.json.JSONObject
import org.votustel.companion.CompanionApp
import org.votustel.companion.CompanionRepository
import org.votustel.companion.model.ConnectionStatus
import org.votustel.companion.model.PeerDevice
import org.votustel.companion.model.TransportKind
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
internal fun rememberRepo(): CompanionRepository {
    val context = LocalContext.current
    return remember(context) { (context.applicationContext as CompanionApp).repository }
}

@Composable
internal fun rememberActionRunner(repo: CompanionRepository): (suspend () -> Unit) -> Unit {
    val scope = rememberCoroutineScope()
    return { block ->
        scope.launch {
            try {
                block()
            } catch (e: Exception) {
                repo.uiMessage.value = e.message ?: "The action failed."
            }
        }
    }
}

@Composable
internal fun ScreenScroll(content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        content = content
    )
}

@Composable
internal fun SectionCard(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp), content = content)
    }
}

@Composable
internal fun LabelValue(label: String, value: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.Top) {
        Text(label, color = InkMuted, fontSize = 14.sp, modifier = Modifier.weight(0.45f))
        Text(value, color = InkLight, fontSize = 14.sp, fontWeight = FontWeight.Medium, textAlign = TextAlign.End, modifier = Modifier.weight(0.55f))
    }
}

internal fun optLongOrNull(obj: JSONObject?, key: String): Long? {
    if (obj == null || !obj.has(key) || obj.isNull(key)) return null
    return try { obj.getLong(key) } catch (_: Exception) { null }
}

internal fun formatBytes(bytes: Long?): String {
    if (bytes == null) return "Not available"
    val gb = bytes / 1_073_741_824.0
    return if (gb >= 1.0) String.format(Locale.US, "%.1f GB", gb) else String.format(Locale.US, "%.0f MB", bytes / 1_048_576.0)
}

internal fun formatUptime(seconds: Long?): String {
    if (seconds == null) return "Not available"
    val days = seconds / 86400
    val hours = (seconds % 86400) / 3600
    val minutes = (seconds % 3600) / 60
    return buildString {
        if (days > 0) append("${days}d ")
        append("${hours}h ${minutes}m")
    }
}

internal fun formatTime(epochSeconds: Long?): String {
    if (epochSeconds == null || epochSeconds <= 0) return "Unknown"
    return SimpleDateFormat("dd MMM yyyy, HH:mm", Locale.getDefault()).format(Date(epochSeconds * 1000))
}

internal fun qualityLabel(level: String?): String = when (level) {
    "excellent", "good", "fair", "weak" -> level.replaceFirstChar { it.uppercase() }
    else -> "Not measured"
}

@Composable
fun DashboardScreen(repo: CompanionRepository, onNavigate: (String) -> Unit) {
    val conn by repo.connection.collectAsStateWithLifecycle()
    val sys by repo.systemInfo.collectAsStateWithLifecycle()
    val saved by repo.savedConnection.collectAsStateWithLifecycle()
    val scanningWifi by repo.scanningWifi.collectAsStateWithLifecycle()
    val scanningBluetooth by repo.scanningBluetooth.collectAsStateWithLifecycle()
    val statusColor = when (conn.status) {
        ConnectionStatus.CONNECTED -> VotustelGreen
        ConnectionStatus.CONNECTING -> Color(0xFF7FD6FF)
        ConnectionStatus.DISCONNECTED -> VotustelWarn
    }
    val statusText = when {
        conn.status == ConnectionStatus.CONNECTED -> "Connected via ${conn.transport?.label ?: "local link"}"
        conn.status == ConnectionStatus.CONNECTING -> "Connecting via ${conn.transport?.label ?: "local link"}"
        else -> "Disconnected"
    }
    ScreenScroll {
        SectionCard {
            Text("CONNECTION STATUS", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.5.sp)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(12.dp).background(statusColor, CircleShape))
                Spacer(Modifier.width(10.dp))
                Text(statusText, fontSize = 22.sp, fontWeight = FontWeight.Bold, color = InkLight)
            }
            when (conn.status) {
                ConnectionStatus.CONNECTED -> {
                    Text("${conn.desktopName.ifBlank { "VOTUSTEL desktop" }} • ${conn.address}", color = InkLight, fontSize = 14.sp)
                    val quality = sys?.optJSONObject("connection")?.optString("level")
                    LabelValue("Link quality", qualityLabel(quality))
                    LabelValue("Link method", conn.transport?.label ?: "Unknown")
                    Text("Connection established. Against all expectations.", color = InkMuted, fontSize = 13.sp, fontStyle = FontStyle.Italic)
                }
                ConnectionStatus.CONNECTING -> {
                    Text(conn.message.ifBlank { "Opening a secure local connection..." }, color = InkLight)
                    LinearProgressIndicator(Modifier.fillMaxWidth(), color = VotustelGreen, trackColor = NavyMid)
                }
                else -> {
                    Text(conn.message.ifBlank { "No desktop is connected. Nothing is reported as connected." }, color = InkLight, fontSize = 14.sp)
                    if (scanningWifi || scanningBluetooth) {
                        Text("Searching for coverage...", color = VotustelGreen, fontSize = 14.sp, fontStyle = FontStyle.Italic)
                    } else {
                        Text("No signal? That's probably intentional.", color = InkMuted, fontSize = 14.sp, fontStyle = FontStyle.Italic)
                    }
                }
            }
        }

        if (conn.status == ConnectionStatus.CONNECTED) {
            Button(onClick = { onNavigate(Routes.CONNECTED) }, modifier = Modifier.fillMaxWidth()) { Text("Open connected computer") }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                OutlinedButton(onClick = { onNavigate(Routes.SYSTEM) }, modifier = Modifier.weight(1f)) { Text("System") }
                OutlinedButton(onClick = { onNavigate(Routes.SETTINGS) }, modifier = Modifier.weight(1f)) { Text("Settings") }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                OutlinedButton(onClick = { onNavigate(Routes.UPDATES) }, modifier = Modifier.weight(1f)) { Text("Updates") }
                OutlinedButton(onClick = { onNavigate(Routes.MESSAGES) }, modifier = Modifier.weight(1f)) { Text("Messages") }
            }
            OutlinedButton(onClick = { repo.disconnect() }, modifier = Modifier.fillMaxWidth()) { Text("Disconnect") }
        } else {
            Button(onClick = { onNavigate(Routes.DISCOVERY) }, modifier = Modifier.fillMaxWidth()) { Text("Discover computers") }
            if (saved != null && conn.status == ConnectionStatus.DISCONNECTED) {
                OutlinedButton(onClick = { repo.reconnect() }, modifier = Modifier.fillMaxWidth(), enabled = saved != null) {
                    Text("Reconnect to ${saved?.desktopName ?: "paired desktop"}")
                }
            }
        }

        if (saved != null) {
            SectionCard {
                Text("REMEMBERED DESKTOP", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                LabelValue("Computer", saved?.desktopName ?: "")
                LabelValue("Saved method", saved?.transport?.label ?: "")
                Text("A saved pairing is not a live connection. The app authenticates with the desktop before it shows Connected.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            }
        }
        Text("Local connections only. No cloud relay, no remote desktop and no internet-based discovery.", color = InkMuted, fontSize = 12.sp, lineHeight = 17.sp)
    }
}

@Composable
fun DiscoveryScreen(repo: CompanionRepository) {
    val context = LocalContext.current
    val discovered by repo.discovered.collectAsStateWithLifecycle()
    val scanningWifi by repo.scanningWifi.collectAsStateWithLifecycle()
    val scanningBluetooth by repo.scanningBluetooth.collectAsStateWithLifecycle()
    val run = rememberActionRunner(repo)
    var phoneName by rememberSaveable { mutableStateOf("Android phone") }
    var host by rememberSaveable { mutableStateOf("") }
    var port by rememberSaveable { mutableStateOf("38465") }
    val btPermissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { result ->
        if (result.isNotEmpty() && result.values.all { it }) {
            repo.startBluetoothDiscovery()
        } else {
            repo.uiMessage.value = "Nearby devices permission was denied. Bluetooth discovery needs it. You can still use Wi-Fi/LAN."
        }
    }

    fun requestBluetoothScan() {
        val needed = if (Build.VERSION.SDK_INT >= 31) {
            arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
        } else {
            // Android 10-11 Bluetooth discovery needs location. Android 12+ requires
            // coarse and fine to be requested together if fine is requested at all.
            arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
        }
        val missing = needed.filter { ContextCompat.checkSelfPermission(context, it) != PackageManager.PERMISSION_GRANTED }
        if (missing.isEmpty()) {
            repo.startBluetoothDiscovery()
        } else {
            btPermissionLauncher.launch(missing.toTypedArray())
        }
    }

    ScreenScroll {
        SectionCard {
            Text("FIND A VOTUSTEL COMPUTER", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            Text("Start the desktop service and open pairing mode on the computer first: votustel-companion pair and, for Bluetooth, make the computer discoverable.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            OutlinedTextField(value = phoneName, onValueChange = { if (it.length <= 64) phoneName = it }, label = { Text("Phone name shown on the desktop") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                Button(onClick = { repo.startWifiDiscovery() }, modifier = Modifier.weight(1f)) { Text("Scan Wi-Fi") }
                Button(onClick = { requestBluetoothScan() }, modifier = Modifier.weight(1f)) { Text("Scan Bluetooth") }
            }
            if (scanningWifi || scanningBluetooth) {
                Text("Searching for coverage...", color = VotustelGreen, fontStyle = FontStyle.Italic)
                OutlinedButton(onClick = { repo.stopDiscovery() }, modifier = Modifier.fillMaxWidth()) { Text("Stop scanning") }
            }
        }

        SectionCard {
            Text("NEARBY COMPUTERS", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            if (discovered.isEmpty()) {
                Text(if (scanningWifi || scanningBluetooth) "Looking for VOTUSTEL desktops on this local network or nearby Bluetooth..." else "No computers found yet. Scan again, or connect with the IP address below.", color = InkMuted, fontSize = 14.sp)
            }
            discovered.forEach { device: PeerDevice ->
                Card(
                    modifier = Modifier.fillMaxWidth().clickable {
                        run {
                            if (device.transport == TransportKind.WIFI) {
                                repo.pairWithWifi(device.host, device.port, phoneName)
                            } else {
                                repo.pairWithBluetooth(device, phoneName)
                            }
                        }
                    },
                    colors = CardDefaults.cardColors(containerColor = NavyMid)
                ) {
                    Column(Modifier.padding(12.dp)) {
                        Text(device.name, fontWeight = FontWeight.Bold, color = InkLight)
                        Text(device.transport.label, color = VotustelGreen, fontSize = 12.sp)
                        Text(if (device.transport == TransportKind.WIFI) "${device.host}:${device.port}" else device.mac, color = InkMuted, fontSize = 12.sp)
                        Text("Tap to pair", color = InkMuted, fontSize = 12.sp)
                    }
                }
            }
            Text("Bluetooth scan shows nearby adapters whose name starts with VOTUSTEL. Android may ask you to confirm Bluetooth pairing with the computer. Wi-Fi scan uses mDNS on the same LAN.", color = InkMuted, fontSize = 12.sp, lineHeight = 17.sp)
        }

        SectionCard {
            Text("CONNECT BY IP WHEN DISCOVERY FAILS", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            Text("Use the desktop's private IPv4 address. The default port is 38465. Bridged virtual machines can work with this; NAT virtual machines need port forwarding (see the project documentation).", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            OutlinedTextField(value = host, onValueChange = { host = it }, label = { Text("Desktop IPv4 address") }, placeholder = { Text("192.168.1.20") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            OutlinedTextField(value = port, onValueChange = { if (it.length <= 5 && it.all(Char::isDigit)) port = it }, label = { Text("Port") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            Button(
                onClick = {
                    val parsed = port.toIntOrNull()
                    if (parsed == null || parsed !in 1..65535) {
                        repo.uiMessage.value = "The port must be a number between 1 and 65535."
                    } else {
                        run { repo.pairWithWifi(host, parsed, phoneName) }
                    }
                },
                modifier = Modifier.fillMaxWidth()
            ) { Text("Pair over Wi-Fi/LAN") }
        }
    }
}

@Composable
fun ConnectedScreen(repo: CompanionRepository, onNavigate: (String) -> Unit) {
    val conn by repo.connection.collectAsStateWithLifecycle()
    val sys by repo.systemInfo.collectAsStateWithLifecycle()
    val saved by repo.savedConnection.collectAsStateWithLifecycle()
    val run = rememberActionRunner(repo)
    ScreenScroll {
        if (conn.status != ConnectionStatus.CONNECTED) {
            SectionCard {
                Text("NOT CONNECTED", color = VotustelWarn, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
                Text(conn.message.ifBlank { "This phone is not connected to a desktop. No computer is shown as connected." }, color = InkLight)
                if (saved != null) {
                    Button(onClick = { repo.reconnect() }, enabled = conn.status != ConnectionStatus.CONNECTING, modifier = Modifier.fillMaxWidth()) { Text("Reconnect to ${saved?.desktopName ?: "desktop"}") }
                }
                OutlinedButton(onClick = { onNavigate(Routes.DISCOVERY) }, modifier = Modifier.fillMaxWidth()) { Text("Find a computer") }
            }
            return@ScreenScroll
        }
        val method = conn.transport ?: TransportKind.WIFI
        SectionCard {
            Text("LIVE CONNECTION", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            Text(conn.desktopName.ifBlank { "VOTUSTEL desktop" }, fontSize = 22.sp, fontWeight = FontWeight.Bold, color = InkLight)
            LabelValue("Connected via", method.label)
            LabelValue("Desktop ID", conn.desktopId)
            LabelValue("Address", conn.address)
            LabelValue("Link quality", qualityLabel(sys?.optJSONObject("connection")?.optString("level")))
            LabelValue("VOTUSTEL Linux version", sys?.optString("version")?.ifBlank { "Loading..." } ?: "Loading...")
            Text("Connection established. Against all expectations.", color = InkMuted, fontSize = 13.sp, fontStyle = FontStyle.Italic)
            OutlinedButton(onClick = { repo.disconnect() }, modifier = Modifier.fillMaxWidth()) { Text("Disconnect") }
        }
        SectionCard {
            Text("WHAT THIS LINK CAN DO", color = VotustelGreen, fontSize = 13.sp, fontWeight = FontWeight.Bold)
            Text(
                if (method == TransportKind.WIFI) {
                    "Wi-Fi/LAN carries the full control API: system readings, allow-listed settings, messages and signed updates. The desktop verifies the Ed25519 manifest signature and SHA-256 before it asks for administrator approval to install only the VOTUSTEL companion package."
                } else {
                    "Bluetooth carries encrypted small control requests, system readings, settings and messages. Update checks and update transfers need Wi-Fi/LAN and are refused over Bluetooth."
                },
                color = InkLight, fontSize = 14.sp, lineHeight = 20.sp
            )
        }
        Button(onClick = { onNavigate(Routes.SYSTEM) }, modifier = Modifier.fillMaxWidth()) { Text("Open system information") }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
            OutlinedButton(onClick = { onNavigate(Routes.SETTINGS) }, modifier = Modifier.weight(1f)) { Text("Settings") }
            OutlinedButton(onClick = { onNavigate(Routes.UPDATES) }, modifier = Modifier.weight(1f)) { Text("Updates") }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
            OutlinedButton(onClick = { onNavigate(Routes.MESSAGES) }, modifier = Modifier.weight(1f)) { Text("Messages") }
            OutlinedButton(onClick = { run { repo.loadAll() } }, modifier = Modifier.weight(1f)) { Text("Refresh") }
        }
    }
}

@Composable
fun SystemInfoScreen(repo: CompanionRepository) {
    val conn by repo.connection.collectAsStateWithLifecycle()
    val sys by repo.systemInfo.collectAsStateWithLifecycle()
    val saved by repo.savedConnection.collectAsStateWithLifecycle()
    val run = rememberActionRunner(repo)
    ScreenScroll {
        SectionCard {
            Text("SYSTEM INFORMATION", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            if (conn.status != ConnectionStatus.CONNECTED) {
                Text("Not connected. No system information is available until the desktop authenticates this phone.", color = InkLight)
                if (saved != null) Button(onClick = { repo.reconnect() }, enabled = conn.status != ConnectionStatus.CONNECTING, modifier = Modifier.fillMaxWidth()) { Text("Reconnect") }
            } else {
                Button(onClick = { run { repo.loadSystemInfo() } }, modifier = Modifier.fillMaxWidth()) { Text("Refresh readings") }
            }
        }
        if (sys == null && conn.status == ConnectionStatus.CONNECTED) {
            SectionCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp, color = VotustelGreen)
                    Spacer(Modifier.width(12.dp))
                    Text("Loading readings from the desktop...", color = InkLight)
                }
            }
        }
        sys?.let { info ->
            val memory = info.optJSONObject("memory")
            val storage = info.optJSONObject("storage")
            val link = info.optJSONObject("connection")
            SectionCard {
                Text("COMPUTER", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                LabelValue("Hostname", info.optString("hostname").ifBlank { "Not available" })
                LabelValue("VOTUSTEL Linux version", info.optString("version").ifBlank { "Not available" })
                LabelValue("Uptime", formatUptime(optLongOrNull(info, "uptime_seconds")))
                LabelValue("CPU usage", if (info.has("cpu_percent") && !info.isNull("cpu_percent")) "${info.optDouble("cpu_percent")}%" else "Not available")
                LabelValue("Memory usage", memory?.optDouble("percent")?.let { String.format(Locale.US, "%.1f%%", it) } ?: "Not available")
                LabelValue("Memory used / total", "${formatBytes(optLongOrNull(memory, "used_bytes"))} / ${formatBytes(optLongOrNull(memory, "total_bytes"))}")
                LabelValue("Storage free / total", "${formatBytes(optLongOrNull(storage, "free_bytes"))} / ${formatBytes(optLongOrNull(storage, "total_bytes"))}")
                LabelValue("Reading time", formatTime(optLongOrNull(info, "generated_at")))
            }
            SectionCard {
                Text("CONNECTION QUALITY", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                LabelValue("Method", if (link?.optString("method") == "bluetooth") "Bluetooth" else "Wi-Fi / LAN")
                LabelValue("Quality", qualityLabel(link?.optString("level")))
                LabelValue("Wi-Fi signal (RSSI)", optLongOrNull(link, "rssi_dbm")?.let { "$it dBm" } ?: "Not measured")
                LabelValue("Wi-Fi link speed", optLongOrNull(link, "link_speed_mbps")?.let { "$it Mbps" } ?: "Not measured")
                if (link?.optString("method") == "bluetooth") {
                    Text("Android does not give this app a live received-signal value for an RFCOMM connection, so Bluetooth link quality is shown as Not measured. The app does not guess it.", color = InkMuted, fontSize = 12.sp, lineHeight = 17.sp)
                } else {
                    Text("Quality comes from the phone's real Wi-Fi connection reading at the time of the request. If Android does not expose it, the app shows Not measured.", color = InkMuted, fontSize = 12.sp, lineHeight = 17.sp)
                }
            }
        }
    }
}
