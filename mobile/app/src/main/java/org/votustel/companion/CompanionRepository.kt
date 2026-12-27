package org.votustel.companion

import android.annotation.SuppressLint
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageInstaller
import android.net.Uri
import android.net.wifi.WifiManager
import android.os.Build
import android.provider.Settings
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONArray
import org.json.JSONObject
import org.votustel.companion.data.PairStore
import org.votustel.companion.model.ConnectionState
import org.votustel.companion.model.ConnectionStatus
import org.votustel.companion.model.NotificationPrefs
import org.votustel.companion.model.PairingState
import org.votustel.companion.model.PeerDevice
import org.votustel.companion.model.PreparedChange
import org.votustel.companion.model.SavedConnection
import org.votustel.companion.model.TransportKind
import org.votustel.companion.net.BluetoothTransport
import org.votustel.companion.net.CompanionException
import org.votustel.companion.net.DesktopTransport
import org.votustel.companion.net.DiscoveryManager
import org.votustel.companion.net.WifiTransport
import org.votustel.companion.security.CompanionCrypto
import org.votustel.companion.security.PhoneIdentity
import org.votustel.companion.security.UpdateException
import org.votustel.companion.security.UpdateVerifier
import org.votustel.companion.security.VerifiedAppUpdate
import org.votustel.companion.service.CompanionForegroundService
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.SecureRandom

/**
 * App-wide state and the only place that talks to a desktop. Nothing becomes
 * CONNECTED until pairing or signed login has actually succeeded.
 */
class CompanionRepository(private val context: Context) {
    private val identity = PhoneIdentity(context)
    private val store = PairStore(context)
    private val discovery = DiscoveryManager(context)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val rpcMutex = Mutex()

    val connection = kotlinx.coroutines.flow.MutableStateFlow(ConnectionState())
    val pairing = kotlinx.coroutines.flow.MutableStateFlow(PairingState())
    val systemInfo = kotlinx.coroutines.flow.MutableStateFlow<JSONObject?>(null)
    val settings = kotlinx.coroutines.flow.MutableStateFlow<List<JSONObject>>(emptyList())
    val pendingChanges = kotlinx.coroutines.flow.MutableStateFlow<List<JSONObject>>(emptyList())
    val updates = kotlinx.coroutines.flow.MutableStateFlow<JSONObject?>(null)
    val appUpdate = kotlinx.coroutines.flow.MutableStateFlow<JSONObject?>(null)
    val messages = kotlinx.coroutines.flow.MutableStateFlow<List<JSONObject>>(emptyList())
    val devices = kotlinx.coroutines.flow.MutableStateFlow<List<JSONObject>>(emptyList())
    val discovered = kotlinx.coroutines.flow.MutableStateFlow<List<PeerDevice>>(emptyList())
    val scanningWifi = kotlinx.coroutines.flow.MutableStateFlow(false)
    val scanningBluetooth = kotlinx.coroutines.flow.MutableStateFlow(false)
    val uiMessage = kotlinx.coroutines.flow.MutableStateFlow<String?>(null)
    val notificationPrefs = kotlinx.coroutines.flow.MutableStateFlow(store.loadNotificationPrefs())
    val savedConnection = kotlinx.coroutines.flow.MutableStateFlow(store.load())
    val lastChange = kotlinx.coroutines.flow.MutableStateFlow<PreparedChange?>(null)

    val deviceId: String get() = identity.deviceId

    @Volatile private var activeTransport: DesktopTransport? = null
    @Volatile private var activeToken: String? = null
    @Volatile private var activeRecord: SavedConnection? = null
    private var eventJob: Job? = null
    private var pairingJob: Job? = null
    private var lastSeq = 0L
    private var pendingPairing: PendingPairing? = null
    private var pendingAppUpdate: VerifiedAppUpdate? = null
    private var pendingInstallApk: File? = null
    private val installReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent == null) return
            val status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)
            when (status) {
                PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                    @Suppress("DEPRECATION")
                    val confirm: Intent? = if (Build.VERSION.SDK_INT >= 33) {
                        intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
                    } else {
                        intent.getParcelableExtra(Intent.EXTRA_INTENT)
                    }
                    if (confirm != null) {
                        confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        try { context?.startActivity(confirm) } catch (_: Exception) { }
                        setAppUpdateState("installer_prompt", "Android is asking you to confirm the update. Tap Install in the system dialog.")
                    }
                }
                PackageInstaller.STATUS_SUCCESS -> setAppUpdateState("installed", "The update was installed. Reopen the app to use the new version.")
                else -> {
                    val detail = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: "the installer cancelled or refused it."
                    setAppUpdateState("error", "Android did not install the update: $detail")
                }
            }
        }
    }

    init {
        ContextCompat.registerReceiver(context, installReceiver, IntentFilter(ACTION_INSTALL_RESULT), ContextCompat.RECEIVER_NOT_EXPORTED)
    }

    private data class PendingPairing(
        val transport: DesktopTransport,
        val transcript: JSONObject,
        val transcriptHash: String,
        val pairingId: String,
        val code: String,
        val host: String,
        val port: Int,
        val mac: String,
        val fingerprint: String
    )

    fun clearUiMessage() {
        uiMessage.value = null
    }

    private fun failMessage(message: String) {
        uiMessage.value = message
    }

    private fun requireOk(response: org.votustel.companion.net.ApiResponse) {
        if (!response.ok) throw CompanionException(response.errorMessage())
    }

    // ---- pairing ---------------------------------------------------------
    fun isValidIpv4(host: String): Boolean {
        val parts = host.trim().split(".")
        return parts.size == 4 && parts.all { part ->
            part.isNotEmpty() && part.all { it.isDigit() } && part.toIntOrNull() in 0..255
        }
    }

    suspend fun pairWithWifi(host: String, port: Int, phoneName: String) {
        if (pairing.value.phase == "code" || pairing.value.phase == "waiting") return
        val cleanHost = host.trim()
        if (!isValidIpv4(cleanHost)) {
            pairing.value = PairingState(phase = "error", message = "Enter a valid IPv4 address, for example 192.168.1.20.")
            return
        }
        if (port !in 1..65535) {
            pairing.value = PairingState(phase = "error", message = "The port must be between 1 and 65535.")
            return
        }
        if (phoneName.isBlank() || phoneName.length > 64) {
            pairing.value = PairingState(phase = "error", message = "Enter a phone name of 1 to 64 characters.")
            return
        }
        pairing.value = PairingState(phase = "connecting", message = "Contacting $cleanHost...", transport = TransportKind.WIFI)
        val transport = WifiTransport(cleanHost, port, null)
        try {
            val info = transport.execute("GET", "/v1/info")
            requireOk(info)
            val fingerprint = transport.observedFingerprint ?: throw CompanionException("The desktop did not present a TLS certificate.")
            if (!fingerprint.equals(info.body.optString("cert_fingerprint"), ignoreCase = true)) {
                throw CompanionException("The secure certificate did not match the desktop identity. Pairing stopped.")
            }
            if (!info.body.optBoolean("pairing_open", false)) {
                throw CompanionException("Pairing is not open on the desktop. Run 'votustel-companion pair' on the computer first.")
            }
            beginPairing(transport, phoneName.trim(), fingerprint, cleanHost, port, "", fingerprint)
        } catch (e: Exception) {
            transport.close()
            pairing.value = PairingState(phase = "error", message = e.message ?: "Pairing could not start.", transport = TransportKind.WIFI)
        }
    }

    suspend fun pairWithBluetooth(device: PeerDevice, phoneName: String) {
        if (pairing.value.phase == "code" || pairing.value.phase == "waiting") return
        if (phoneName.isBlank() || phoneName.length > 64) {
            pairing.value = PairingState(phase = "error", message = "Enter a phone name of 1 to 64 characters.", transport = TransportKind.BLUETOOTH)
            return
        }
        pairing.value = PairingState(phase = "connecting", message = "Opening an encrypted Bluetooth channel to ${device.name}...", transport = TransportKind.BLUETOOTH)
        val transport = BluetoothTransport(device.mac, identity, context)
        try {
            val info = transport.execute("GET", "/v1/info")
            requireOk(info)
            if (!info.body.optBoolean("pairing_open", false)) {
                throw CompanionException("Pairing is not open on the desktop. Run 'votustel-companion pair' on the computer first.")
            }
            beginPairing(transport, phoneName.trim(), null, device.host, 0, device.mac, "")
        } catch (e: Exception) {
            transport.close()
            pairing.value = PairingState(phase = "error", message = e.message ?: "Bluetooth pairing could not start.", transport = TransportKind.BLUETOOTH)
        }
    }

    private suspend fun beginPairing(
        transport: DesktopTransport, phoneName: String, channelBinding: String?,
        host: String, port: Int, mac: String, fingerprint: String
    ) {
        val nonce = ByteArray(16).also { SecureRandom().nextBytes(it) }
        val body = JSONObject()
            .put("device_id", identity.deviceId)
            .put("device_name", phoneName)
            .put("device_pub", identity.publicKeyBase64())
            .put("client_nonce", CompanionCrypto.b64(nonce))
        if (channelBinding != null) body.put("channel_binding", channelBinding)
        val response = transport.execute("POST", "/v1/pair/start", body)
        requireOk(response)
        val transcript = response.body.getJSONObject("transcript")
        val transcriptHash = CompanionCrypto.sha256Base64(CompanionCrypto.canonicalJson(transcript).toByteArray(Charsets.UTF_8))
        val code = CompanionCrypto.pairingCode(transcript)
        val desktopName = transport.desktopName?.takeIf { it.isNotBlank() } ?: transcript.optString("desktop_id")
        pendingPairing = PendingPairing(
            transport = transport,
            transcript = transcript,
            transcriptHash = transcriptHash,
            pairingId = response.body.getString("pairing_id"),
            code = code,
            host = host,
            port = port,
            mac = mac,
            fingerprint = fingerprint
        )
        pairing.value = PairingState(
            phase = "code",
            code = code,
            message = "Check that the desktop shows the same six-digit code. The phone key never leaves Android Keystore.",
            desktopName = desktopName,
            transport = transport.kind
        )
    }

    /** Called only after the user confirms that both screens show the same code. */
    fun confirmPairingCode() {
        val pending = pendingPairing ?: return
        if (pairing.value.phase != "code") return
        val signature = identity.signBase64("VOTUSTEL-PAIR-CONFIRM-V1|${pending.transcriptHash}".toByteArray(Charsets.UTF_8))
        val confirmBody = JSONObject()
            .put("pairing_id", pending.pairingId)
            .put("device_id", identity.deviceId)
            .put("transcript_hash", pending.transcriptHash)
            .put("signature", signature)
        pairing.value = pairing.value.copy(phase = "waiting", message = "Waiting for approval on the desktop. Open a terminal there and run: votustel-companion pair")
        pairingJob?.cancel()
        pairingJob = scope.launch {
            val deadline = System.currentTimeMillis() + 130_000
            try {
                while (isActive && System.currentTimeMillis() < deadline) {
                    val response = pending.transport.execute("POST", "/v1/pair/confirm", confirmBody)
                    if (response.status == 200 && response.body.optString("status") == "paired") {
                        finishPairing(pending, response.body)
                        return@launch
                    }
                    if (response.status == 202) {
                        delay(1_500)
                        continue
                    }
                    throw CompanionException(response.errorMessage())
                }
                if (isActive) throw CompanionException("The pairing request expired. Start pairing again.")
            } catch (e: Exception) {
                pending.transport.close()
                pendingPairing = null
                pairing.value = PairingState(phase = "error", message = e.message ?: "Pairing failed.", transport = pending.transport.kind)
            }
        }
    }

    private suspend fun finishPairing(pending: PendingPairing, body: JSONObject) {
        val token = body.getString("token")
        val desktopId = body.optString("desktop_id").ifBlank { pending.transport.desktopId ?: "" }
        val desktopName = body.optString("desktop_name").ifBlank { pending.transport.desktopName ?: "VOTUSTEL desktop" }
        val desktopPubkey = pending.transcript.optString("desktop_pubkey")
        if (desktopId.isBlank() || desktopPubkey.isBlank()) throw CompanionException("The desktop sent an incomplete identity. Pairing was not saved.")
        val record = SavedConnection(
            desktopId = desktopId,
            desktopName = desktopName,
            desktopPubkey = desktopPubkey,
            transport = pending.transport.kind,
            host = pending.host,
            port = pending.port,
            mac = pending.mac,
            fingerprint = pending.fingerprint
        )
        store.save(record, token)
        savedConnection.value = record
        pendingPairing = null
        val active = if (record.transport == TransportKind.WIFI) {
            pending.transport.close()
            WifiTransport(record.host, record.port, record.fingerprint)
        } else {
            pending.transport
        }
        activate(active, record, token)
        pairing.value = PairingState(phase = "paired", desktopName = desktopName, transport = record.transport, message = "Paired and connected. Broadcast quality: adequate.")
    }

    fun cancelPairing() {
        pairingJob?.cancel()
        pairingJob = null
        val pending = pendingPairing
        pendingPairing = null
        if (pending != null && pending.transport !== activeTransport) pending.transport.close()
        pairing.value = PairingState()
    }

    fun dismissPairingResult() {
        if (pairing.value.phase != "waiting" && pairing.value.phase != "connecting") pairing.value = PairingState()
    }

    // ---- connection ------------------------------------------------------
    private suspend fun authenticate(transport: DesktopTransport, expectedDesktopId: String): String {
        val challenge = transport.execute("POST", "/v1/auth/challenge", JSONObject().put("device_id", identity.deviceId))
        requireOk(challenge)
        val nonce = challenge.body.getString("nonce")
        val message = "VOTUSTEL-AUTH-V1|${transport.kind.wire}|${identity.deviceId}|$nonce".toByteArray(Charsets.UTF_8)
        val verify = transport.execute(
            "POST", "/v1/auth/verify",
            JSONObject()
                .put("device_id", identity.deviceId)
                .put("nonce", nonce)
                .put("signature", identity.signBase64(message))
        )
        requireOk(verify)
        val returnedDesktop = verify.body.optString("desktop_id")
        if (expectedDesktopId.isNotBlank() && returnedDesktop != expectedDesktopId) {
            throw CompanionException("This computer is not the desktop paired with this phone.")
        }
        return verify.body.getString("token")
    }

    private suspend fun activate(transport: DesktopTransport, record: SavedConnection, token: String) {
        eventJob?.cancel()
        eventJob = null
        val old = activeTransport
        activeTransport = transport
        activeRecord = record
        activeToken = token
        if (old !== null && old !== transport) old.close()
        store.saveToken(token)
        connection.value = ConnectionState(
            status = ConnectionStatus.CONNECTED,
            transport = record.transport,
            desktopName = record.desktopName,
            desktopId = record.desktopId,
            address = if (record.transport == TransportKind.WIFI) "${record.host}:${record.port}" else record.mac,
            message = "Authenticated local connection."
        )
        startForegroundService()
        if (notificationPrefs.value.connection) {
            Notifications.alert(context, "VOTUSTEL Companion", "Connected via ${record.transport.label} to ${record.desktopName}.", notificationPrefs.value.sound)
        }
        lastSeq = 0
        eventJob = scope.launch { eventLoop(transport) }
        try {
            loadAll()
        } catch (e: Exception) {
            failMessage(e.message ?: "Connected, but some data could not be loaded.")
        }
    }

    fun reconnect() {
        val record = savedConnection.value ?: return
        if (connection.value.status == ConnectionStatus.CONNECTING || connection.value.status == ConnectionStatus.CONNECTED) return
        connection.value = ConnectionState(ConnectionStatus.CONNECTING, record.transport, record.desktopName, record.desktopId, message = "Opening a secure local connection...")
        scope.launch {
            val transport: DesktopTransport = if (record.transport == TransportKind.WIFI) {
                WifiTransport(record.host, record.port, record.fingerprint)
            } else {
                BluetoothTransport(record.mac, identity, context, record.desktopId, record.desktopPubkey)
            }
            try {
                val token = authenticate(transport, record.desktopId)
                activate(transport, record, token)
            } catch (e: Exception) {
                transport.close()
                connection.value = ConnectionState(
                    ConnectionStatus.DISCONNECTED, record.transport, record.desktopName, record.desktopId,
                    message = e.message ?: "Could not reconnect to the desktop."
                )
            }
        }
    }

    fun disconnect(message: String = "Disconnected. No active connection.") {
        eventJob?.cancel()
        eventJob = null
        activeTransport?.close()
        activeTransport = null
        activeToken = null
        activeRecord = null
        store.clearToken()
        connection.value = ConnectionState(ConnectionStatus.DISCONNECTED, message = message)
        stopForegroundService()
    }

    fun forgetDesktop() {
        disconnect("Desktop removed from this phone.")
        store.clear()
        savedConnection.value = null
        pendingPairing?.let { if (it.transport !== activeTransport) it.transport.close() }
        pendingPairing = null
        pairingJob?.cancel()
        pairing.value = PairingState()
    }

    suspend fun unpairThisPhone() {
        val response = rpc("DELETE", "/v1/devices/self")
        requireOk(response)
        forgetDesktop()
        failMessage("This phone was unpaired from the desktop. Its key record and tokens were removed.")
    }

    private fun startForegroundService() {
        try {
            ContextCompat.startForegroundService(context, Intent(context, CompanionForegroundService::class.java))
        } catch (_: Exception) {
            // The connection still works in the foreground if Android refuses the service.
        }
    }

    private fun stopForegroundService() {
        try {
            context.stopService(Intent(context, CompanionForegroundService::class.java))
        } catch (_: Exception) {
        }
    }

    // ---- API helpers -----------------------------------------------------
    private suspend fun rpc(method: String, path: String, body: JSONObject? = null, retryAuth: Boolean = true): org.votustel.companion.net.ApiResponse {
        return rpcMutex.withLock {
            val transport = activeTransport ?: throw CompanionException("Not connected to a desktop.")
            var response = transport.execute(method, path, body, activeToken)
            if (response.status == 401 && retryAuth) {
                val record = activeRecord ?: throw CompanionException("Not connected to a desktop.")
                val token = authenticate(transport, record.desktopId)
                activeToken = token
                store.saveToken(token)
                response = transport.execute(method, path, body, token)
            }
            response
        }
    }

    private fun qualityQuery(): String {
        if (activeTransport?.kind != TransportKind.WIFI) return ""
        return try {
            @Suppress("DEPRECATION")
            val info = (context.getSystemService(Context.WIFI_SERVICE) as WifiManager).connectionInfo
            val rssi = info.rssi.takeIf { it in -120..0 }
            val speed = info.linkSpeed.takeIf { it > 0 }
            val parts = mutableListOf<String>()
            if (rssi != null) parts += "rssi_dbm=$rssi"
            if (speed != null) parts += "link_speed_mbps=$speed"
            if (parts.isEmpty()) "" else "?" + parts.joinToString("&")
        } catch (_: Exception) {
            ""
        }
    }

    suspend fun loadAll() {
        loadSystemInfo()
        loadSettings()
        loadUpdates()
        loadMessages()
        loadDevices()
    }

    suspend fun loadSystemInfo() {
        val response = rpc("GET", "/v1/system/info" + qualityQuery())
        requireOk(response)
        systemInfo.value = response.body.getJSONObject("system")
    }

    suspend fun loadSettings() {
        val response = rpc("GET", "/v1/settings")
        requireOk(response)
        val array = response.body.optJSONArray("settings") ?: JSONArray()
        settings.value = (0 until array.length()).mapNotNull { array.optJSONObject(it) }
        val pending = response.body.optJSONArray("pending_changes") ?: JSONArray()
        pendingChanges.value = (0 until pending.length()).mapNotNull { pending.optJSONObject(it) }
    }

    suspend fun loadUpdates() {
        val response = rpc("GET", "/v1/updates/status")
        requireOk(response)
        updates.value = response.body.getJSONObject("updates")
    }

    suspend fun checkUpdates() {
        val before = updates.value
        val response = rpc("POST", "/v1/updates/check", JSONObject())
        if (!response.ok) {
            updates.value = before
            throw CompanionException(response.errorMessage())
        }
        updates.value = response.body.optJSONObject("updates") ?: before
    }

    suspend fun startSupportedUpdate() {
        // The desktop verifies the pinned Ed25519 manifest, size, SHA-256 and package
        // identity, then asks for desktop administrator approval. Errors are shown verbatim.
        val response = rpc("POST", "/v1/updates/start", JSONObject())
        if (!response.ok) throw CompanionException(response.errorMessage())
        updates.value = response.body.optJSONObject("updates") ?: updates.value
    }

    // ---- this Android app's signed update -------------------------------
    private fun setAppUpdateState(state: String, message: String, update: VerifiedAppUpdate? = pendingAppUpdate) {
        val data = JSONObject()
            .put("state", state)
            .put("message", message)
            .put("installed_version", BuildConfig.VERSION_NAME)
            .put("installed_version_code", BuildConfig.VERSION_CODE)
        if (update != null) {
            data.put("available_version", update.version)
                .put("version_code", update.versionCode)
                .put("file_name", update.fileName)
                .put("size", update.size)
                .put("sha256", update.sha256)
                .put("min_version", update.minVersion)
                .put("release_notes_url", update.releaseNotesUrl)
        }
        appUpdate.value = data
    }

    private fun httpGetBytes(url: String, maxBytes: Long): ByteArray {
        if (!url.startsWith("https://")) throw UpdateException("update_feed_unreachable", "The update address must use HTTPS.")
        val connection = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 15_000
            readTimeout = 30_000
            instanceFollowRedirects = true
            useCaches = false
            setRequestProperty("User-Agent", "VOTUSTEL-Companion/${BuildConfig.VERSION_NAME}")
            setRequestProperty("Accept", "application/vnd.github+json, application/json;q=0.9, */*;q=0.8")
            setRequestProperty("Connection", "close")
        }
        try {
            val status = connection.responseCode
            if (status !in 200..299) {
                throw UpdateException("update_feed_unreachable", "The update feed could not be reached (HTTP $status). Check the internet connection and try again.")
            }
            if (!connection.url.protocol.equals("https", ignoreCase = true)) {
                throw UpdateException("update_feed_unreachable", "The update feed tried to redirect to an insecure address.")
            }
            val bytes = connection.inputStream.use { it.readBytes() }
            if (bytes.size.toLong() > maxBytes) {
                throw UpdateException("update_feed_too_large", "The update response is larger than expected.")
            }
            return bytes
        } catch (e: UpdateException) {
            throw e
        } catch (e: IOException) {
            throw UpdateException("update_feed_unreachable", "The update feed could not be reached. Check the internet connection and try again.")
        } finally {
            connection.disconnect()
        }
    }

    suspend fun checkAppUpdate() {
        appUpdate.value = JSONObject()
            .put("state", "checking")
            .put("message", "Checking the VOTUSTEL release feed...")
            .put("installed_version", BuildConfig.VERSION_NAME)
            .put("installed_version_code", BuildConfig.VERSION_CODE)
        try {
            val result = kotlinx.coroutines.withContext(Dispatchers.IO) {
                val feed = String(httpGetBytes(UpdateVerifier.FEED_URL, 4L * 1024L * 1024L), Charsets.UTF_8)
                val assets = UpdateVerifier.findManifestAssets(feed)
                val verified = assets.map { (manifestUrl, signatureUrl) ->
                    val manifestBytes = httpGetBytes(manifestUrl, 64L * 1024L)
                    val signatureText = String(httpGetBytes(signatureUrl, 4096L), Charsets.US_ASCII)
                    UpdateVerifier.verifySignedManifest(manifestBytes, signatureText, expectedPackage = context.packageName)
                }
                verified.maxByOrNull { it.versionCode } ?: throw UpdateException("update_manifest_missing", "The update feed has no signed manifest for this app.")
            }
            if (result.versionCode <= BuildConfig.VERSION_CODE || UpdateVerifier.compareVersions(result.version, BuildConfig.VERSION_NAME) <= 0) {
                pendingAppUpdate = null
                pendingInstallApk = null
                setAppUpdateState("up_to_date", "The offered app update ${result.version} is not newer than the installed version ${BuildConfig.VERSION_NAME}. Nothing was downloaded.", null)
                return
            }
            if (UpdateVerifier.compareVersions(BuildConfig.VERSION_NAME, result.minVersion) < 0) {
                pendingAppUpdate = null
                pendingInstallApk = null
                setAppUpdateState("error", "This update needs version ${result.minVersion} or newer. The installed version is ${BuildConfig.VERSION_NAME}.", null)
                return
            }
            pendingAppUpdate = result
            pendingInstallApk = null
            setAppUpdateState("available", "Signed update ${result.version} is available. Android will ask you to confirm the install.", result)
        } catch (e: UpdateException) {
            pendingAppUpdate = null
            pendingInstallApk = null
            setAppUpdateState("error", e.message ?: "The update check failed.", null)
        } catch (e: Exception) {
            pendingAppUpdate = null
            pendingInstallApk = null
            setAppUpdateState("error", "The update feed could not be reached. Check the internet connection and try again.", null)
        }
    }

    suspend fun downloadAppUpdate() {
        val update = pendingAppUpdate
        if (update == null) {
            setAppUpdateState("error", "Check for an app update first.", null)
            return
        }
        setAppUpdateState("downloading", "Downloading ${update.fileName} and checking its size and SHA-256...", update)
        try {
            val file = kotlinx.coroutines.withContext(Dispatchers.IO) {
                val bytes = httpGetBytes(update.url, UpdateVerifier.MAX_PACKAGE_BYTES)
                UpdateVerifier.verifyUpdateBytes(bytes, update, BuildConfig.VERSION_NAME, BuildConfig.VERSION_CODE)
                val dir = File(context.cacheDir, "updates").apply { mkdirs() }
                val target = File(dir, update.fileName)
                target.writeBytes(bytes)
                target
            }
            pendingInstallApk = file
            setAppUpdateState(
                "ready_to_install",
                "Downloaded and verified. The size and SHA-256 match the signed manifest. Android must now ask you to confirm the install. This app cannot install silently.",
                update
            )
        } catch (e: UpdateException) {
            setAppUpdateState("error", e.message ?: "The update could not be verified.", update)
        } catch (e: Exception) {
            setAppUpdateState("error", "The update file could not be downloaded. Check the internet connection and try again.", update)
        }
    }

    fun installAppUpdate() {
        val update = pendingAppUpdate
        val file = pendingInstallApk
        if (update == null || file == null || !file.exists()) {
            setAppUpdateState("error", "Download and verify the update first.", update)
            return
        }
        if (!context.packageManager.canRequestPackageInstalls()) {
            setAppUpdateState("permission_required", "Allow 'Install unknown apps' for VOTUSTEL Companion in Android settings, then tap Install update again.", update)
            try {
                val intent = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${context.packageName}"))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                context.startActivity(intent)
            } catch (_: Exception) { }
            return
        }
        scope.launch(Dispatchers.IO) {
            try {
                val installer = context.packageManager.packageInstaller
                val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
                params.setSize(file.length())
                val sessionId = installer.createSession(params)
                installer.openSession(sessionId).use { session ->
                    session.openWrite("votustel-update.apk", 0, file.length()).use { out ->
                        file.inputStream().use { it.copyTo(out) }
                        session.fsync(out)
                    }
                    val resultIntent = Intent(ACTION_INSTALL_RESULT).setPackage(context.packageName)
                    var flags = PendingIntent.FLAG_UPDATE_CURRENT
                    if (Build.VERSION.SDK_INT >= 31) flags = flags or PendingIntent.FLAG_MUTABLE
                    val pending = PendingIntent.getBroadcast(context, sessionId, resultIntent, flags)
                    session.commit(pending.intentSender)
                }
                setAppUpdateState("installer_prompt", "Android is asking you to confirm the install. Tap Install in the system dialog.", update)
            } catch (e: SecurityException) {
                setAppUpdateState("permission_required", "Allow 'Install unknown apps' for VOTUSTEL Companion in Android settings, then tap Install update again.", update)
            } catch (e: Exception) {
                setAppUpdateState("error", "Android could not open the installer: ${e.message ?: "unknown error"}", update)
            }
        }
    }

    suspend fun loadMessages() {
        val response = rpc("GET", "/v1/messages")
        requireOk(response)
        val array = response.body.optJSONArray("messages") ?: JSONArray()
        messages.value = (0 until array.length()).mapNotNull { array.optJSONObject(it) }
    }

    suspend fun loadDevices() {
        val response = rpc("GET", "/v1/devices")
        requireOk(response)
        val array = response.body.optJSONArray("devices") ?: JSONArray()
        devices.value = (0 until array.length()).mapNotNull { array.optJSONObject(it) }
    }

    suspend fun proposeSetting(key: String, value: Any): PreparedChange {
        val response = rpc(
            "POST", "/v1/settings/propose",
            JSONObject().put("key", key).put("value", value).put("confirmed", true)
        )
        if (response.status != 200 && response.status != 202) throw CompanionException(response.errorMessage())
        val status = response.body.optString("status")
        val change = PreparedChange(
            changeId = response.body.optString("change_id"),
            status = status,
            applied = status == "applied" && response.body.optJSONObject("result")?.optBoolean("applied") == true,
            message = response.body.optString("message").ifBlank {
                if (status == "applied") "Applied and read back from the desktop." else "Waiting for desktop approval. Nothing has changed yet."
            }
        )
        lastChange.value = change
        loadSettings()
        return change
    }

    suspend fun refreshChange(changeId: String) {
        val response = rpc("GET", "/v1/settings/changes/$changeId")
        requireOk(response)
        val change = PreparedChange(
            changeId = changeId,
            status = response.body.optString("status"),
            applied = response.body.optBoolean("applied", false),
            message = response.body.optString("message")
        )
        lastChange.value = change
        loadSettings()
    }

    fun setNotificationPrefs(value: NotificationPrefs) {
        store.saveNotificationPrefs(value)
        notificationPrefs.value = value
    }

    // ---- events and background polling ----------------------------------
    private suspend fun eventLoop(transport: DesktopTransport) {
        while (kotlin.coroutines.coroutineContext.isActive) {
            try {
                val wait = if (transport.kind == TransportKind.WIFI) 20 else 0
                var response = transport.execute("GET", "/v1/events?after=$lastSeq&wait=$wait", null, activeToken)
                if (response.status == 401) {
                    val record = activeRecord ?: return
                    val token = authenticate(transport, record.desktopId)
                    activeToken = token
                    store.saveToken(token)
                    response = transport.execute("GET", "/v1/events?after=$lastSeq&wait=$wait", null, token)
                }
                requireOk(response)
                val events = response.body.optJSONArray("events") ?: JSONArray()
                var revoked = false
                for (i in 0 until events.length()) {
                    val event = events.optJSONObject(i) ?: continue
                    val seq = event.optLong("seq", 0)
                    if (seq > lastSeq) lastSeq = seq
                    if (handleEvent(event)) revoked = true
                }
                response.body.optLong("last_seq", lastSeq).let { if (it > lastSeq) lastSeq = it }
                if (revoked) return
                if (transport.kind == TransportKind.BLUETOOTH) delay(2_500)
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                if (activeTransport === transport) {
                    val record = activeRecord
                    val wasConnected = connection.value.status == ConnectionStatus.CONNECTED
                    disconnect("Connection lost: ${e.message ?: "the desktop could not be reached."}")
                    if (wasConnected && notificationPrefs.value.connection) {
                        Notifications.alert(context, "VOTUSTEL Companion", "Connection to ${record?.desktopName ?: "the desktop"} ended. Open the app to reconnect.", notificationPrefs.value.sound)
                    }
                }
                return
            }
        }
    }

    /** Returns true when this phone was revoked by the desktop. */
    private suspend fun handleEvent(event: JSONObject): Boolean {
        val type = event.optString("type")
        val data = event.optJSONObject("data") ?: JSONObject()
        when (type) {
            "message" -> {
                val id = data.optString("id")
                if (id.isNotBlank() && messages.value.none { it.optString("id") == id }) {
                    messages.value = messages.value + data
                }
                if (notificationPrefs.value.messages) {
                    Notifications.alert(context, "Message from the desktop", data.optString("text"), notificationPrefs.value.sound)
                }
            }
            "device_revoked" -> {
                if (data.optString("device_id") == identity.deviceId && data.optString("by") == "desktop") {
                    val name = activeRecord?.desktopName ?: "the desktop"
                    disconnect("This phone was unpaired from $name by the desktop.")
                    store.clear()
                    savedConnection.value = null
                    pendingPairing?.let { it.transport.close() }
                    failMessage("This phone was unpaired from $name by the desktop. Pair again to reconnect.")
                    return true
                }
                try { loadDevices() } catch (_: Exception) {}
            }
            "setting_change", "device_paired" -> {
                try { loadSettings(); loadDevices() } catch (_: Exception) {}
            }
            "update_available" -> {
                try { loadUpdates() } catch (_: Exception) {}
                if (notificationPrefs.value.updates) {
                    Notifications.alert(context, "VOTUSTEL update", "Update available. Your patience is appreciated.", notificationPrefs.value.sound)
                }
            }
            "connection" -> {
                if (data.optString("device_id") != identity.deviceId) {
                    try { loadDevices() } catch (_: Exception) {}
                }
            }
        }
        return false
    }

    // ---- local discovery -------------------------------------------------
    private fun addDiscovered(device: PeerDevice) {
        val current = discovered.value
        if (current.none { it.id == device.id && it.transport == device.transport }) {
            discovered.value = current + device
        }
    }

    fun startWifiDiscovery() {
        discovered.value = emptyList()
        scanningWifi.value = true
        discovery.startWifi(
            onFound = { addDiscovered(it) },
            onFinished = { scanningWifi.value = false },
            onError = { failMessage(it) }
        )
    }

    fun stopWifiDiscovery() {
        discovery.stopWifi()
        scanningWifi.value = false
    }

    fun startBluetoothDiscovery() {
        scanningBluetooth.value = true
        discovery.startBluetooth(
            onFound = { addDiscovered(it) },
            onFinished = { scanningBluetooth.value = false },
            onError = { failMessage(it) }
        )
    }

    fun stopBluetoothDiscovery() {
        discovery.stopBluetooth()
        scanningBluetooth.value = false
    }

    fun stopDiscovery() {
        discovery.stopAll()
        scanningWifi.value = false
        scanningBluetooth.value = false
    }

    companion object {
        const val ACTION_INSTALL_RESULT = "org.votustel.companion.INSTALL_RESULT"
    }
}
