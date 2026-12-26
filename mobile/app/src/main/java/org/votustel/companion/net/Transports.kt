package org.votustel.companion.net

import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import org.votustel.companion.model.TransportKind
import org.votustel.companion.security.CompanionCrypto
import org.votustel.companion.security.PhoneIdentity
import java.io.Closeable
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.charset.StandardCharsets
import java.security.KeyPairGenerator
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.security.spec.ECGenParameterSpec
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

const val COMPANION_PORT = 38465
const val BT_UUID = "6f1c6f8e-5b8a-4f0e-9e3d-7c2b1a0d4e51"
const val MDNS_SERVICE = "_votustel._tcp."

class CompanionException(message: String) : Exception(message)

data class ApiResponse(val status: Int, val body: JSONObject) {
    val ok: Boolean get() = status in 200..299 && body.optBoolean("ok", false)
    fun errorMessage(): String =
        body.optJSONObject("error")?.optString("message")?.takeIf { it.isNotBlank() }
            ?: "The desktop returned HTTP $status."
}

interface DesktopTransport : Closeable {
    val kind: TransportKind
    var desktopId: String?
    var desktopName: String?
    var desktopPubkey: String?
    suspend fun execute(method: String, path: String, body: JSONObject? = null, token: String? = null): ApiResponse
}

/**
 * HTTPS with a self-signed desktop certificate pinned by its SHA-256 fingerprint.
 * A custom trust manager is required because the desktop certificate is not
 * issued by a public CA. It is not a trust-all manager: when a pin exists, any
 * different leaf certificate is rejected.
 */
@SuppressLint("CustomX509TrustManager")
class WifiTransport(
    private val host: String,
    private val port: Int,
    private val pinFingerprint: String? = null
) : DesktopTransport {
    override val kind = TransportKind.WIFI
    override var desktopId: String? = null
    override var desktopName: String? = null
    override var desktopPubkey: String? = null
    @Volatile var observedFingerprint: String? = null
        private set

    private val trust = object : X509TrustManager {
        override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {
            throw CertificateException("Client certificates are not used")
        }

        override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
            val leaf = chain?.firstOrNull() ?: throw CertificateException("No server certificate")
            val actual = CompanionCrypto.sha256Hex(leaf.encoded)
            observedFingerprint = actual
            if (pinFingerprint != null && !actual.equals(pinFingerprint, ignoreCase = true)) {
                throw CertificateException("Desktop certificate fingerprint does not match the paired computer")
            }
        }

        override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
    }

    private val sslContext: SSLContext = SSLContext.getInstance("TLS").apply {
        init(null, arrayOf<TrustManager>(trust), SecureRandom())
    }

    override suspend fun execute(method: String, path: String, body: JSONObject?, token: String?): ApiResponse = withContext(Dispatchers.IO) {
        if (!path.startsWith("/v1/")) throw CompanionException("Invalid API path")
        val connection = (URL("https://$host:$port$path").openConnection() as HttpsURLConnection).apply {
            requestMethod = method
            connectTimeout = 6_000
            readTimeout = if (path.contains("/v1/events")) 32_000 else 25_000
            instanceFollowRedirects = false
            useCaches = false
            sslSocketFactory = sslContext.socketFactory
            hostnameVerifier = HostnameVerifier { _, _ -> pinFingerprint == null || observedFingerprint.equals(pinFingerprint, ignoreCase = true) }
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Connection", "close")
            if (token != null) setRequestProperty("Authorization", "Bearer $token")
        }
        try {
            if (method != "GET") {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                val bytes = (body ?: JSONObject()).toString().toByteArray(StandardCharsets.UTF_8)
                connection.outputStream.use { it.write(bytes) }
            }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.bufferedReader(StandardCharsets.UTF_8)?.use { it.readText() }.orEmpty()
            val json = if (text.isBlank()) JSONObject() else JSONObject(text)
            if (json.optBoolean("ok", false) && path.startsWith("/v1/info")) {
                desktopId = json.optString("desktop_id")
                desktopName = json.optString("desktop_name")
                desktopPubkey = json.optString("desktop_pubkey")
            }
            ApiResponse(status, json)
        } catch (e: javax.net.ssl.SSLException) {
            throw CompanionException("Secure connection failed. The desktop certificate may have changed, or the computer is not the one you paired with.")
        } catch (e: IOException) {
            throw CompanionException("Could not reach the desktop over Wi-Fi/LAN. Check the address, port and network.")
        } finally {
            connection.disconnect()
        }
    }

    override fun close() = Unit
}

/**
 * Bluetooth Classic byte stream with an encrypted, authenticated envelope.
 * The Bluetooth adapter, RFCOMM connection and Android runtime permissions are
 * real Android APIs. They are untested on a physical phone in this workspace.
 */
class BluetoothTransport(
    private val mac: String,
    private val identity: PhoneIdentity,
    private val context: Context,
    private var expectedDesktopId: String? = null,
    private var expectedDesktopPubkey: String? = null
) : DesktopTransport {
    override val kind = TransportKind.BLUETOOTH
    override var desktopId: String? = null
    override var desktopName: String? = null
    override var desktopPubkey: String? = null

    private var socket: android.bluetooth.BluetoothSocket? = null
    private var input: DataInputStream? = null
    private var output: DataOutputStream? = null
    private var sessionKey: ByteArray? = null
    private var requestId = 0
    private val lock = Any()

    @SuppressLint("MissingPermission")
    private fun ensureConnected() {
        if (socket?.isConnected == true && sessionKey != null) return
        val manager = context.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager
        val adapter = manager?.adapter ?: throw CompanionException("This phone has no Bluetooth adapter.")
        if (!adapter.isEnabled) throw CompanionException("Turn on Bluetooth, then try again.")
        val remote = try {
            adapter.getRemoteDevice(mac)
        } catch (e: IllegalArgumentException) {
            throw CompanionException("The Bluetooth address is not valid.")
        }
        try {
            adapter.cancelDiscovery()
            val candidate = remote.createRfcommSocketToServiceRecord(UUID.fromString(BT_UUID))
            candidate.connect()
            socket = candidate
            input = DataInputStream(candidate.inputStream)
            output = DataOutputStream(candidate.outputStream)
            handshake()
        } catch (e: SecurityException) {
            close()
            throw CompanionException("Bluetooth permission is missing. Allow Nearby devices in Android settings and try again.")
        } catch (e: IOException) {
            close()
            throw CompanionException("Could not connect over Bluetooth. Check that Bluetooth is on, the desktop service is running, and this computer is paired in Android Bluetooth settings.")
        }
    }

    private fun handshake() {
        val out = output ?: throw CompanionException("Bluetooth socket is not open.")
        val inp = input ?: throw CompanionException("Bluetooth socket is not open.")
        val generator = KeyPairGenerator.getInstance("EC")
        generator.initialize(ECGenParameterSpec("secp256r1"))
        val ephemeral = generator.generateKeyPair()
        val clientNonce = ByteArray(16).also { SecureRandom().nextBytes(it) }
        val hello = JSONObject()
            .put("type", "hello")
            .put("version", 1)
            .put("device_id", identity.deviceId)
            .put("device_pub", identity.publicKeyBase64())
            .put("ephemeral_pub", CompanionCrypto.b64(ephemeral.public.encoded))
            .put("nonce", CompanionCrypto.b64(clientNonce))
        sendWire(out, hello)
        val reply = recvWire(inp)
        if (reply.optString("type") != "hello" || reply.optInt("version") != 1) {
            throw CompanionException("The Bluetooth peer did not answer as a VOTUSTEL desktop.")
        }
        val peerId = reply.optString("desktop_id")
        val peerPub = reply.optString("desktop_pubkey")
        if (peerId.isBlank() || peerPub.isBlank()) throw CompanionException("The Bluetooth peer sent an incomplete identity.")
        if (expectedDesktopId != null && peerId != expectedDesktopId) {
            throw CompanionException("The Bluetooth computer is not the desktop you paired with. Connection refused.")
        }
        if (expectedDesktopPubkey != null && peerPub != expectedDesktopPubkey) {
            throw CompanionException("The Bluetooth desktop identity changed. Unpair and pair again.")
        }
        val ephemeralPub = try {
            CompanionCrypto.b64d(reply.getString("ephemeral_pub"))
        } catch (e: Exception) {
            throw CompanionException("The Bluetooth peer sent an invalid session key.")
        }
        val serverNonce = try {
            CompanionCrypto.b64d(reply.getString("nonce"))
        } catch (e: Exception) {
            throw CompanionException("The Bluetooth peer sent an invalid nonce.")
        }
        val shared = try {
            CompanionCrypto.ecdh(ephemeral.private, ephemeralPub)
        } catch (e: Exception) {
            throw CompanionException("The Bluetooth session key exchange failed.")
        }
        val key = CompanionCrypto.hkdfSha256(shared, clientNonce + serverNonce, "VOTUSTEL-BT-V1".toByteArray(StandardCharsets.UTF_8))
        sessionKey = key
        desktopId = peerId
        desktopName = reply.optString("desktop_name")
        desktopPubkey = peerPub
    }

    private fun sendWire(out: DataOutputStream, payload: JSONObject) {
        val bytes = payload.toString().toByteArray(StandardCharsets.UTF_8)
        if (bytes.size > 65_536) throw CompanionException("The Bluetooth request is too large. Use Wi-Fi for large operations.")
        out.writeInt(bytes.size)
        out.write(bytes)
        out.flush()
    }

    private fun recvWire(inp: DataInputStream): JSONObject {
        val length = inp.readInt()
        if (length <= 0 || length > 65_536) throw CompanionException("The Bluetooth peer sent an invalid frame.")
        val bytes = ByteArray(length)
        inp.readFully(bytes)
        return try {
            JSONObject(String(bytes, StandardCharsets.UTF_8))
        } catch (e: Exception) {
            throw CompanionException("The Bluetooth peer sent an unreadable message.")
        }
    }

    private fun encryptFrame(key: ByteArray, plain: ByteArray, aad: ByteArray): JSONObject {
        val nonce = ByteArray(12).also { SecureRandom().nextBytes(it) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce))
        cipher.updateAAD(aad)
        val encrypted = cipher.doFinal(plain)
        return JSONObject().put("n", CompanionCrypto.b64(nonce)).put("c", CompanionCrypto.b64(encrypted))
    }

    private fun decryptFrame(key: ByteArray, frame: JSONObject, aad: ByteArray): ByteArray {
        return try {
            val nonce = CompanionCrypto.b64d(frame.getString("n"))
            if (nonce.size != 12) throw CompanionException("Bad encrypted frame nonce")
            val ciphertext = CompanionCrypto.b64d(frame.getString("c"))
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce))
            cipher.updateAAD(aad)
            cipher.doFinal(ciphertext)
        } catch (e: CompanionException) {
            throw e
        } catch (e: Exception) {
            throw CompanionException("The Bluetooth message failed its integrity check. It was not accepted.")
        }
    }

    override suspend fun execute(method: String, path: String, body: JSONObject?, token: String?): ApiResponse = withContext(Dispatchers.IO) {
        synchronized(lock) {
            try {
                ensureConnected()
                val key = sessionKey ?: throw CompanionException("The Bluetooth session is not encrypted.")
                val out = output ?: throw CompanionException("Bluetooth socket is not open.")
                val inp = input ?: throw CompanionException("Bluetooth socket is not open.")
                requestId += 1
                val request = JSONObject()
                    .put("id", requestId)
                    .put("method", method)
                    .put("path", path)
                    .put("body", body ?: JSONObject())
                    .put("token", token ?: JSONObject.NULL)
                val sealed = encryptFrame(key, request.toString().toByteArray(StandardCharsets.UTF_8), "phone->desktop".toByteArray(StandardCharsets.UTF_8))
                sendWire(out, sealed)
                val replyWire = recvWire(inp)
                val plain = decryptFrame(key, replyWire, "desktop->phone".toByteArray(StandardCharsets.UTF_8))
                val reply = JSONObject(String(plain, StandardCharsets.UTF_8))
                if (reply.optInt("id") != requestId) throw CompanionException("The Bluetooth reply did not match the request.")
                ApiResponse(reply.optInt("status", 0), reply.optJSONObject("body") ?: JSONObject())
            } catch (e: CompanionException) {
                throw e
            } catch (e: IOException) {
                close()
                throw CompanionException("The Bluetooth connection was lost.")
            }
        }
    }

    override fun close() {
        synchronized(lock) {
            try {
                socket?.close()
            } catch (_: Exception) {
            }
            socket = null
            input = null
            output = null
            sessionKey = null
        }
    }
}

// Keeps ByteBuffer import used for future length-prefixed file transfer over Wi-Fi.
internal fun unsignedFrameLength(prefix: ByteArray): Int =
    ByteBuffer.wrap(prefix).order(ByteOrder.BIG_ENDIAN).int
