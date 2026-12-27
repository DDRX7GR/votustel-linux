package org.votustel.companion.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import org.json.JSONObject
import org.votustel.companion.BuildConfig
import org.votustel.companion.CompanionRepository
import org.votustel.companion.R
import org.votustel.companion.model.ConnectionStatus
import org.votustel.companion.model.NotificationPrefs
import org.votustel.companion.model.TransportKind
import java.util.Locale

private data class PendingSetting(val key: String, val label: String, val value: Any, val display: String)

private fun statusLabel(status: String): String = when (status) {
    "applied" -> "Applied and read back"
    "not_applied" -> "Not applied"
    "pending_desktop_approval" -> "Waiting for desktop approval"
    "rejected_on_desktop" -> "Rejected on the desktop"
    else -> status.ifBlank { "Unknown" }
}

@Composable
fun SettingsScreen(repo: CompanionRepository) {
    val conn by repo.connection.collectAsStateWithLifecycle()
    val items by repo.settings.collectAsStateWithLifecycle()
    val pending by repo.pendingChanges.collectAsStateWithLifecycle()
    val lastChange by repo.lastChange.collectAsStateWithLifecycle()
    val run = rememberActionRunner(repo)
    var confirm by remember { mutableStateOf<PendingSetting?>(null) }

    fun requestChange(change: PendingSetting) {
        if (change.display.isEmpty()) {
            repo.uiMessage.value = "Enter a valid value for this setting."
        } else if (confirm == null && repo.connection.value.status == ConnectionStatus.CONNECTED) {
            // Sensitive changes always show the dialog. Non-sensitive changes still need the explicit button tap.
            repo.uiMessage.value = null
            confirm = change
        }
    }

    ScreenScroll {
        SectionCard {
            Text("DESKTOP SETTINGS", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            Text("Only allow-listed, user-level GNOME settings are available. The app shows Applied only after the desktop reads the new value back.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            if (conn.status != ConnectionStatus.CONNECTED) {
                Text("Not connected. Desktop settings cannot be read or changed.", color = InkLight, fontSize = 14.sp)
            }
        }

        if (conn.status == ConnectionStatus.CONNECTED && items.isEmpty()) {
            SectionCard { Text("Loading allowed settings from the desktop...", color = InkMuted) }
        }

        items.forEach { raw: JSONObject ->
            val key = raw.optString("key")
            val label = raw.optString("label")
            val type = raw.optString("type")
            val sensitive = raw.optBoolean("sensitive", false)
            val available = raw.optBoolean("available", false)
            val current = raw.opt("value")
            val connected = conn.status == ConnectionStatus.CONNECTED
            SectionCard {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(label, fontWeight = FontWeight.SemiBold, color = InkLight)
                        Text(key, color = InkMuted, fontSize = 11.sp)
                    }
                    if (sensitive) {
                        Text("SENSITIVE", color = VotustelWarn, fontSize = 10.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
                    }
                }
                if (!available) {
                    Text("Not available on this desktop. Nothing can be changed.", color = InkMuted, fontSize = 13.sp)
                } else when (type) {
                    "bool" -> {
                        val checked = current as? Boolean ?: false
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Text(if (checked) "On" else "Off", color = InkLight)
                            Switch(
                                checked = checked,
                                enabled = connected,
                                onCheckedChange = { newValue ->
                                    if (newValue != checked) confirm = PendingSetting(key, label, newValue, if (newValue) "On" else "Off")
                                }
                            )
                        }
                    }
                    "choice" -> {
                        val choices = raw.optJSONArray("choices")
                        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            if (choices != null) {
                                val all = (0 until choices.length()).map { choices.optString(it) }
                                all.chunked(2).forEach { pair ->
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                                        pair.forEach { choice ->
                                            FilterChip(
                                                selected = current == choice,
                                                enabled = connected,
                                                onClick = {
                                                    if (choice != current) confirm = PendingSetting(key, label, choice, choice)
                                                },
                                                label = { Text(choice) },
                                                modifier = Modifier.weight(1f)
                                            )
                                        }
                                        if (pair.size == 1) Spacer(Modifier.weight(1f))
                                    }
                                }
                            }
                        }
                    }
                    "number", "uint" -> {
                        val initial = when (current) {
                            is Number -> {
                                val d = current.toDouble()
                                if (type == "uint" || d == d.toLong().toDouble()) d.toLong().toString() else d.toString()
                            }
                            else -> ""
                        }
                        var text by remember(key, initial) { mutableStateOf(initial) }
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedTextField(
                                value = text,
                                onValueChange = { text = it.take(12) },
                                label = { Text("Value (${raw.opt("min")} to ${raw.opt("max")})") },
                                singleLine = true,
                                enabled = connected,
                                modifier = Modifier.weight(1f)
                            )
                            Button(
                                enabled = connected,
                                onClick = {
                                    val parsed: Any? = if (type == "uint") text.toLongOrNull()?.let { v -> if (v in Int.MIN_VALUE..Int.MAX_VALUE) v.toInt() else null } else text.toDoubleOrNull()
                                    if (parsed == null || parsed == current) {
                                        repo.uiMessage.value = "Enter a different, valid number before sending."
                                    } else {
                                        confirm = PendingSetting(key, label, parsed, parsed.toString())
                                    }
                                }
                            ) { Text("Set") }
                        }
                    }
                }
            }
        }

        if (pending.isNotEmpty()) {
            SectionCard {
                Text("WAITING FOR THE DESKTOP", color = VotustelWarn, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                pending.forEach { p ->
                    LabelValue(p.optString("label").ifBlank { p.optString("key") }, p.opt("value")?.toString() ?: "")
                }
                Text("Nothing has changed yet. On the computer, run: votustel-companion changes", color = InkLight, fontSize = 13.sp, lineHeight = 18.sp)
            }
        }

        lastChange?.let { change ->
            SectionCard {
                Text("LAST SETTING REQUEST", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                LabelValue("Status", statusLabel(change.status))
                LabelValue("Applied on desktop", if (change.applied) "Yes, verified by read-back" else "No")
                Text(change.message.ifBlank { "No result message was returned." }, color = InkLight, fontSize = 14.sp, lineHeight = 20.sp)
                if (change.status == "pending_desktop_approval") {
                    Text("Run 'votustel-companion changes' on the computer and approve the change. This screen does not claim success while the change is pending.", color = InkMuted, fontSize = 12.sp, lineHeight = 17.sp)
                    Button(onClick = { run { repo.refreshChange(change.changeId) } }, modifier = Modifier.fillMaxWidth()) { Text("Check result") }
                } else if (!change.applied) {
                    Text("The requested value is not active on the desktop.", color = VotustelWarn, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                }
            }
        }
    }

    confirm?.let { change ->
        AlertDialog(
            onDismissRequest = { confirm = null },
            containerColor = Navy,
            title = { Text(if (items.firstOrNull { it.optString("key") == change.key }?.optBoolean("sensitive") == true) "Confirm sensitive change" else "Confirm desktop change", fontWeight = FontWeight.Bold) },
            text = {
                Text(
                    "Change \"${change.label}\" to \"${change.display}\" on the desktop?\n\nThis phone will send the request only after you confirm. If the setting is sensitive, the desktop must also approve it. Nothing changes until every required approval is complete.",
                    color = InkLight, lineHeight = 20.sp
                )
            },
            confirmButton = {
                Button(onClick = {
                    confirm = null
                    run { repo.proposeSetting(change.key, change.value) }
                }) { Text("Confirm and send") }
            },
            dismissButton = { TextButton(onClick = { confirm = null }) { Text("Cancel") } }
        )
    }
}

private fun formatUpdateSize(bytes: Long?): String {
    if (bytes == null) return "Not available"
    return if (bytes >= 1_048_576L) String.format(Locale.US, "%.1f MB", bytes / 1_048_576.0)
    else String.format(Locale.US, "%.0f KB", bytes / 1024.0)
}

@Composable
fun UpdatesScreen(repo: CompanionRepository) {
    val conn by repo.connection.collectAsStateWithLifecycle()
    val updates by repo.updates.collectAsStateWithLifecycle()
    val appUpdate by repo.appUpdate.collectAsStateWithLifecycle()
    val run = rememberActionRunner(repo)
    val uriHandler = LocalUriHandler.current
    val connected = conn.status == ConnectionStatus.CONNECTED
    val wifi = connected && conn.transport == TransportKind.WIFI
    ScreenScroll {
        SectionCard {
            Text("VOTUSTEL LINUX COMPANION UPDATES", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            Text("This manages updates for the paired VOTUSTEL Linux computer. It does not update this Android app. The Android app update section is below.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            Text("Every update comes from the VOTUSTEL GitHub release feed. The desktop pins an Ed25519 update key and checks the manifest signature, package size, SHA-256 and package name before it asks for desktop administrator approval.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            if (!connected) Text("Not connected. Desktop update state cannot be read from the desktop. The app update check below works without a desktop connection.", color = InkLight, fontSize = 14.sp, lineHeight = 20.sp)
        }
        val info = updates
        if (connected && info == null) {
            SectionCard { Text("Loading update status from the desktop...", color = InkMuted) }
        }
        info?.let { u ->
            val canCheck = u.optBoolean("can_check", false)
            val canInstall = u.optBoolean("can_install", false)
            val state = u.optString("state")
            val keyFingerprint = u.optString("trusted_key_fingerprint")
            SectionCard {
                Text("DESKTOP COMPANION", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                LabelValue("Installed companion", u.optString("installed_version").ifBlank { "Unknown" })
                LabelValue("Available version", u.optString("available_version").ifBlank { "None offered" })
                LabelValue("State", state.ifBlank { "ready" })
                LabelValue("Package", u.optString("file_name").ifBlank { "votustel-companion_<version>_all.deb" })
                optLongOrNull(u, "size")?.let { LabelValue("Package size", formatUpdateSize(it)) }
                u.optString("sha256").takeIf { it.isNotBlank() }?.let { LabelValue("SHA-256", it.take(16) + "...") }
                if (keyFingerprint.isNotBlank()) LabelValue("Trusted update key", keyFingerprint.take(16) + "...")
                LabelValue("Desktop approval", if (u.optBoolean("requires_desktop_approval", true)) "Required" else "Not required")
            }
            SectionCard {
                Text("DESKTOP UPDATE PATH", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                Text(u.optString("reason").ifBlank { "Press Check for desktop updates to read the signed release feed." }, color = if (state == "error") VotustelWarn else InkLight, fontSize = 14.sp, lineHeight = 20.sp)
                val notes = u.optString("release_notes_url")
                if (notes.isNotBlank()) {
                    OutlinedButton(onClick = { uriHandler.openUri(notes) }, modifier = Modifier.fillMaxWidth()) { Text("Open desktop release notes") }
                }
                if (connected && !wifi) {
                    Text("Bluetooth cannot carry update checks or update transfers. Connect to this computer over Wi-Fi/LAN for desktop updates.", color = VotustelWarn, fontSize = 13.sp, lineHeight = 18.sp)
                }
                Button(
                    onClick = { run { repo.checkUpdates() } },
                    enabled = connected && wifi && canCheck,
                    modifier = Modifier.fillMaxWidth()
                ) { Text("Check for desktop updates") }
                OutlinedButton(
                    onClick = { run { repo.startSupportedUpdate() } },
                    enabled = connected && wifi && canInstall,
                    modifier = Modifier.fillMaxWidth()
                ) { Text("Download, verify and install on desktop") }
                when (state) {
                    "available" -> Text("Verified signed update ready. The desktop asks for administrator approval and installs only the VOTUSTEL companion package.", color = InkMuted, fontSize = 12.sp, lineHeight = 17.sp)
                    "installed" -> Text("The signed desktop update was installed. Restart the desktop service to use it.", color = InkMuted, fontSize = 12.sp, lineHeight = 17.sp)
                    else -> Text("No desktop update transfer or installation is running.", color = InkMuted, fontSize = 12.sp, lineHeight = 17.sp)
                }
            }
        }
        SectionCard {
            Text("THIS ANDROID APP", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
            LabelValue("Installed app", "${BuildConfig.VERSION_NAME} (version code ${BuildConfig.VERSION_CODE})")
            LabelValue("Signing", BuildConfig.SIGNING_LABEL)
            val a = appUpdate
            if (a == null) {
                Text("No app update check has run yet. This check reads the same signed VOTUSTEL GitHub release feed directly from the phone. It does not need a desktop connection.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            } else {
                val aState = a.optString("state")
                if (a.optString("available_version").isNotBlank()) {
                    LabelValue("Available app", "${a.optString("available_version")} (version code ${a.optInt("version_code")})")
                    LabelValue("APK file", a.optString("file_name"))
                    LabelValue("APK size", formatUpdateSize(optLongOrNull(a, "size")))
                    LabelValue("SHA-256", a.optString("sha256").take(16) + "...")
                }
                Text(a.optString("message").ifBlank { "Press Check for app update." }, color = if (aState == "error") VotustelWarn else InkLight, fontSize = 14.sp, lineHeight = 20.sp)
                val appNotes = a.optString("release_notes_url")
                if (appNotes.isNotBlank()) {
                    OutlinedButton(onClick = { uriHandler.openUri(appNotes) }, modifier = Modifier.fillMaxWidth()) { Text("Open app release notes") }
                }
            }
            val busy = appUpdate?.optString("state") in listOf("checking", "downloading")
            Button(onClick = { run { repo.checkAppUpdate() } }, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text("Check for app update") }
            val current = appUpdate?.optString("state") ?: ""
            if (current == "available") {
                Button(onClick = { run { repo.downloadAppUpdate() } }, modifier = Modifier.fillMaxWidth()) { Text("Download and verify APK") }
            }
            if (current in listOf("ready_to_install", "permission_required", "installer_prompt")) {
                OutlinedButton(onClick = { repo.installAppUpdate() }, modifier = Modifier.fillMaxWidth()) {
                    Text(if (current == "permission_required") "Open install permission again" else "Install verified APK")
                }
            }
            HorizontalDivider(color = NavyMid, modifier = Modifier.padding(vertical = 4.dp))
            Text("Android does not allow an app to install an APK silently. After the Ed25519 signature, size and SHA-256 checks pass, this app hands the file to Android's own installer and you must confirm it. An in-place update also needs the same APK signing key as the installed app. This build uses the existing non-production release key; if that key changes, uninstall the old app first.", color = InkMuted, fontSize = 12.sp, lineHeight = 17.sp)
        }
    }
}

@Composable
fun MessagesScreen(repo: CompanionRepository, onNavigate: (String) -> Unit) {
    val conn by repo.connection.collectAsStateWithLifecycle()
    val messages by repo.messages.collectAsStateWithLifecycle()
    val run = rememberActionRunner(repo)
    ScreenScroll {
        SectionCard {
            Text("MESSAGES FROM THE DESKTOP", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            Text("Send a message from the desktop with: votustel-companion notify \"Your message\". Paired phones receive it while connected.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                Button(onClick = { run { repo.loadMessages() } }, enabled = conn.status == ConnectionStatus.CONNECTED, modifier = Modifier.weight(1f)) { Text("Refresh") }
                OutlinedButton(onClick = { onNavigate(Routes.APP_SETTINGS) }, modifier = Modifier.weight(1f)) { Text("Notification settings") }
            }
            if (conn.status != ConnectionStatus.CONNECTED) {
                Text("Not connected. Messages below are only the ones this phone already received.", color = InkMuted, fontSize = 13.sp)
            }
        }
        if (messages.isEmpty()) {
            SectionCard {
                Text("No messages from the desktop yet.", color = InkLight)
                if (conn.status == ConnectionStatus.CONNECTED) {
                    Text("Silence is a feature.", color = InkMuted, fontSize = 13.sp)
                }
            }
        }
        messages.asReversed().forEach { message ->
            SectionCard {
                Text(message.optString("text"), color = InkLight, fontSize = 15.sp, lineHeight = 21.sp)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(if (message.optString("source") == "desktop") "From desktop" else "Local", color = VotustelGreen, fontSize = 12.sp)
                    Text(formatTime(optLongOrNull(message, "time")), color = InkMuted, fontSize = 12.sp)
                }
            }
        }
        SectionCard {
            Text("NOTIFICATION BEHAVIOUR", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
            Text("Android shows a notification for a new desktop message only while this app is connected and allowed to notify. The foreground service keeps the connection alive where Android permits it. Android can still stop background work, and the app does not claim guaranteed delivery.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
        }
    }
}

@Composable
fun PairedDevicesScreen(repo: CompanionRepository) {
    val conn by repo.connection.collectAsStateWithLifecycle()
    val devices by repo.devices.collectAsStateWithLifecycle()
    val saved by repo.savedConnection.collectAsStateWithLifecycle()
    val run = rememberActionRunner(repo)
    var confirmUnpair by remember { mutableStateOf(false) }
    ScreenScroll {
        SectionCard {
            Text("PAIRED DEVICES", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            Text("Every paired phone has its own key record and tokens. Revoking a device deletes its access immediately and closes its sessions.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                Button(onClick = { run { repo.loadDevices() } }, enabled = conn.status == ConnectionStatus.CONNECTED, modifier = Modifier.weight(1f)) { Text("Refresh") }
                OutlinedButton(onClick = { run { repo.unpairThisPhone() } }, enabled = conn.status == ConnectionStatus.CONNECTED, modifier = Modifier.weight(1f)) { Text("Unpair this phone") }
            }
            if (conn.status != ConnectionStatus.CONNECTED) {
                Text("Not connected. The full paired-device list comes from the desktop. This phone can still forget its local pairing below.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            }
        }
        if (conn.status == ConnectionStatus.CONNECTED && devices.isEmpty()) {
            SectionCard { Text("The desktop did not return any paired devices.", color = InkMuted) }
        }
        devices.forEach { device ->
            val mine = device.optString("device_id") == repo.deviceId
            SectionCard {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Text(device.optString("name").ifBlank { "Unnamed phone" }, color = InkLight, fontWeight = FontWeight.Bold, fontSize = 16.sp)
                    if (mine) Text("THIS PHONE", color = VotustelGreen, fontSize = 10.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
                }
                LabelValue("Device ID", device.optString("device_id"))
                LabelValue("Paired with", if (device.optString("paired_transport") == "bluetooth") "Bluetooth" else "Wi-Fi / LAN")
                LabelValue("Paired", formatTime(optLongOrNull(device, "paired_at")))
                LabelValue("Last seen", formatTime(optLongOrNull(device, "last_seen")))
            }
        }
        if (devices.any { it.optString("device_id") != repo.deviceId }) {
            SectionCard {
                Text("UNPAIR ANOTHER PHONE", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                Text("A phone can only unpair itself. On the desktop, run: votustel-companion revoke <device-id>", color = InkLight, fontSize = 14.sp, lineHeight = 20.sp)
            }
        }
        if (saved != null) {
            SectionCard {
                Text("THIS PHONE'S SAVED DESKTOP", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                LabelValue("Desktop", saved?.desktopName ?: "")
                LabelValue("Saved method", saved?.transport?.label ?: "")
                OutlinedButton(onClick = { confirmUnpair = true }, modifier = Modifier.fillMaxWidth()) { Text("Forget this desktop on this phone") }
            }
        }
    }
    if (confirmUnpair) {
        AlertDialog(
            onDismissRequest = { confirmUnpair = false },
            containerColor = Navy,
            title = { Text("Forget this desktop?", fontWeight = FontWeight.Bold) },
            text = { Text("This removes the saved desktop, certificate pin, pairing record and token from this phone. It does not unpair the phone on the desktop. You can pair again later.", color = InkLight) },
            confirmButton = { Button(onClick = { confirmUnpair = false; repo.forgetDesktop() }) { Text("Forget desktop") } },
            dismissButton = { TextButton(onClick = { confirmUnpair = false }) { Text("Cancel") } }
        )
    }
}

@Composable
fun AppSettingsScreen(repo: CompanionRepository) {
    val prefs by repo.notificationPrefs.collectAsStateWithLifecycle()
    val saved by repo.savedConnection.collectAsStateWithLifecycle()
    var confirmForget by remember { mutableStateOf(false) }

    @Composable
    fun ToggleRow(title: String, checked: Boolean, onChange: (Boolean) -> Unit) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text(title, color = InkLight, modifier = Modifier.weight(1f))
            Switch(checked = checked, onCheckedChange = onChange)
        }
    }

    ScreenScroll {
        SectionCard {
            Text("NOTIFICATIONS", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
            ToggleRow("Messages from the desktop", prefs.messages) { repo.setNotificationPrefs(prefs.copy(messages = it)) }
            ToggleRow("Update notices", prefs.updates) { repo.setNotificationPrefs(prefs.copy(updates = it)) }
            ToggleRow("Connection changes", prefs.connection) { repo.setNotificationPrefs(prefs.copy(connection = it)) }
            ToggleRow("Notification sound", prefs.sound) { repo.setNotificationPrefs(prefs.copy(sound = it)) }
            Text("Android may also block notifications in system settings. If notifications do not appear, allow them for VOTUSTEL Companion in Android settings.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
        }
        SectionCard {
            Text("BACKGROUND CONNECTION", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
            Text("While connected, a foreground service with a visible notification keeps event polling active where Android permits it. Android can stop the service or restrict background work. The app reconnects only when you tap Reconnect, or after a new pairing.", color = InkLight, fontSize = 14.sp, lineHeight = 20.sp)
        }
        SectionCard {
            Text("PRIVACY AND NETWORK", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
            Text("No account. No analytics. No ads. No payment processing. No personal data is sent to Ohe. The app talks only to paired VOTUSTEL Linux computers on your local network. It does not touch your mobile carrier connection, and it has no cloud relay, internet discovery or remote desktop.", color = InkLight, fontSize = 14.sp, lineHeight = 20.sp)
        }
        if (saved != null) {
            SectionCard {
                Text("SAVED CONNECTION", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
                LabelValue("Desktop", saved?.desktopName ?: "")
                LabelValue("Method", saved?.transport?.label ?: "")
                OutlinedButton(onClick = { confirmForget = true }, modifier = Modifier.fillMaxWidth()) { Text("Forget this desktop") }
            }
        }
    }
    if (confirmForget) {
        AlertDialog(
            onDismissRequest = { confirmForget = false },
            containerColor = Navy,
            title = { Text("Forget this desktop?", fontWeight = FontWeight.Bold) },
            text = { Text("This removes the saved pairing and token from this phone. It does not revoke the phone on the desktop. Use Paired devices to unpair on both sides.", color = InkLight) },
            confirmButton = { Button(onClick = { confirmForget = false; repo.forgetDesktop() }) { Text("Forget desktop") } },
            dismissButton = { TextButton(onClick = { confirmForget = false }) { Text("Cancel") } }
        )
    }
}

@Composable
fun AboutScreen() {
    val uriHandler = LocalUriHandler.current
    ScreenScroll {
        Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
            Image(painterResource(R.drawable.votustel_mark), contentDescription = "VOTUSTEL mark", modifier = Modifier.size(116.dp))
            Spacer(Modifier.height(10.dp))
            Text("VOTUSTEL", color = VotustelGreen, fontWeight = FontWeight.Black, fontSize = 30.sp, letterSpacing = 3.sp)
            Text("Mobile Companion", color = InkLight, fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
            Text("Version ${BuildConfig.VERSION_NAME} • ${BuildConfig.SIGNING_LABEL}", color = InkMuted, fontSize = 12.sp, textAlign = TextAlign.Center)
        }
        Card(
            shape = RoundedCornerShape(18.dp),
            colors = CardDefaults.cardColors(containerColor = NavyMid),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("REQUIRED NOTICE", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp)
                Text(
                    "SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra",
                    color = InkLight, fontWeight = FontWeight.Bold, fontSize = 16.sp, lineHeight = 23.sp
                )
            }
        }
        SectionCard {
            Text("WHAT THIS APP IS", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
            Text("A real Android companion for VOTUSTEL Linux desktop installs. It discovers a nearby computer over Bluetooth or Wi-Fi/LAN, pairs with user confirmation, then shows real system readings and controls an allow-list of desktop settings and messages.", color = InkLight, fontSize = 14.sp, lineHeight = 20.sp)
            Text("VOTUSTEL Linux is a satirical Australian telco parody. The desktop's simulated Network Status, Support Centre and outages are not real telco services. This app does not simulate carrier connectivity or interfere with your phone's real mobile network.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
        }
        SectionCard {
            Text("SECURITY AND PRIVACY", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
            Text("• The phone identity key stays in Android Keystore and cannot be exported.\n• Pairing needs a matching six-digit code on both screens.\n• Wi-Fi uses TLS 1.3 with a pinned desktop certificate.\n• Bluetooth uses an encrypted, integrity-checked channel.\n• The desktop stores only hashes of short-lived session tokens.\n• Sensitive settings need confirmation on the phone and the desktop.\n• No public-internet remote access, no remote desktop, no cloud relay and no internet discovery.", color = InkLight, fontSize = 13.sp, lineHeight = 20.sp)
        }
        SectionCard {
            Text("UPDATES", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
            Text("Desktop companion and app updates use the signed VOTUSTEL GitHub release feed. The desktop pins an Ed25519 update key, verifies the manifest signature, package size and SHA-256, blocks downgrades, and installs only the VOTUSTEL companion package after desktop administrator approval. This app verifies the Ed25519 signature and SHA-256 of its own APK update and then asks Android to show its installer prompt. Android never lets this app install silently, and it never installs an unverified or unsigned update.", color = InkLight, fontSize = 14.sp, lineHeight = 20.sp)
        }
        SectionCard {
            Text("PROJECT AND LICENCE", color = VotustelGreen, fontSize = 12.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp)
            Text("Open source: code under the MIT licence. VOTUSTEL artwork under CC BY-SA 4.0. This APK is signed with a non-production project key; Ohe should replace it with a protected release key before public distribution.", color = InkMuted, fontSize = 13.sp, lineHeight = 18.sp)
            Button(onClick = { uriHandler.openUri("https://github.com/DDRX7GR/votustel-linux") }, modifier = Modifier.fillMaxWidth()) { Text("Open the VOTUSTEL Linux repository") }
            OutlinedButton(onClick = { uriHandler.openUri("https://github.com/DDRX7GR/votustel-linux/releases") }, modifier = Modifier.fillMaxWidth()) { Text("Open VOTUSTEL releases") }
            Text("Documentation: mobile/README.md and docs/companion/ in the repository.", color = InkMuted, fontSize = 12.sp, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
        }
    }
}
