package org.votustel.companion.security

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import org.json.JSONArray
import org.json.JSONObject
import java.math.BigInteger
import java.nio.charset.StandardCharsets
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.security.spec.X509EncodedKeySpec
import java.util.Base64
import java.util.Locale
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyAgreement
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/** Non-exportable P-256 phone identity in Android Keystore. */
class PhoneIdentity(context: Context) {
    private val prefs = context.getSharedPreferences("votustel_identity", Context.MODE_PRIVATE)
    private val keyStore: KeyStore = KeyStore.getInstance(KEYSTORE).apply { load(null) }

    val deviceId: String
        get() = prefs.getString("device_id", null) ?: UUID.randomUUID().toString().also {
            prefs.edit().putString("device_id", it).apply()
        }

    init {
        if (!keyStore.containsAlias(SIGN_ALIAS)) {
            val generator = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, KEYSTORE)
            generator.initialize(
                KeyGenParameterSpec.Builder(SIGN_ALIAS, KeyProperties.PURPOSE_SIGN)
                    .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
                    .setDigests(KeyProperties.DIGEST_SHA256)
                    .build()
            )
            generator.generateKeyPair()
        }
    }

    fun publicKeyBase64(): String {
        val encoded = keyStore.getCertificate(SIGN_ALIAS).publicKey.encoded
        return Base64.getEncoder().encodeToString(encoded)
    }

    fun signBase64(message: ByteArray): String {
        val privateKey = (keyStore.getEntry(SIGN_ALIAS, null) as KeyStore.PrivateKeyEntry).privateKey
        val signer = Signature.getInstance("SHA256withECDSA")
        signer.initSign(privateKey)
        signer.update(message)
        return Base64.getEncoder().encodeToString(signer.sign())
    }

    companion object {
        private const val KEYSTORE = "AndroidKeyStore"
        private const val SIGN_ALIAS = "votustel_identity_p256_v1"
    }
}

/** Encrypts the short-lived bearer token at rest with an AES-GCM Keystore key. */
class TokenCipher {
    private val keyStore: KeyStore = KeyStore.getInstance(KEYSTORE).apply { load(null) }

    init {
        ensureAesKey()
    }

    private fun ensureAesKey() {
        if (keyStore.containsAlias(AES_ALIAS)) return
        val generator = javax.crypto.KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE)
        generator.init(
            KeyGenParameterSpec.Builder(
                AES_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
        )
        generator.generateKey()
    }

    private fun key(): javax.crypto.SecretKey = (keyStore.getEntry(AES_ALIAS, null) as KeyStore.SecretKeyEntry).secretKey

    fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val encrypted = cipher.doFinal(plain.toByteArray(StandardCharsets.UTF_8))
        val combined = cipher.iv + encrypted
        return Base64.getEncoder().encodeToString(combined)
    }

    fun decrypt(encoded: String): String? {
        return try {
            val combined = Base64.getDecoder().decode(encoded)
            if (combined.size < 13) return null
            val iv = combined.copyOfRange(0, 12)
            val ciphertext = combined.copyOfRange(12, combined.size)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv))
            String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8)
        } catch (e: Exception) {
            null
        }
    }

    companion object {
        private const val KEYSTORE = "AndroidKeyStore"
        private const val AES_ALIAS = "votustel_token_aes_v1"
    }
}

/** Protocol helpers shared with the desktop service (JVM-testable). */
object CompanionCrypto {
    fun b64(bytes: ByteArray): String = Base64.getEncoder().encodeToString(bytes)
    fun b64d(text: String): ByteArray = Base64.getDecoder().decode(text)

    fun hex(bytes: ByteArray): String = bytes.joinToString("") { "%02x".format(it) }

    fun sha256(bytes: ByteArray): ByteArray = MessageDigest.getInstance("SHA-256").digest(bytes)

    fun sha256Base64(bytes: ByteArray): String = b64(sha256(bytes))

    fun sha256Hex(bytes: ByteArray): String = hex(sha256(bytes))

    /** Canonical JSON with sorted keys and ASCII escaping, matching Python's json.dumps. */
    fun canonicalJson(value: Any?): String = when (value) {
        null, JSONObject.NULL -> "null"
        is JSONObject -> {
            val keys = value.keys().asSequence().toList().sorted()
            keys.joinToString(prefix = "{", postfix = "}", separator = ",") { key ->
                quoteAscii(key) + ":" + canonicalJson(value.opt(key))
            }
        }
        is JSONArray -> (0 until value.length()).joinToString(prefix = "[", postfix = "]", separator = ",") {
            canonicalJson(value.opt(it))
        }
        is String -> quoteAscii(value)
        is Boolean -> if (value) "true" else "false"
        is Int, is Long, is Short, is Byte -> value.toString()
        is Float -> if (value.isFinite()) value.toString() else "null"
        is Double -> if (value.isFinite()) value.toString() else "null"
        is Number -> value.toString()
        else -> quoteAscii(value.toString())
    }

    private fun quoteAscii(text: String): String {
        val out = StringBuilder("\"")
        for (ch in text) {
            when (ch) {
                '"' -> out.append("\\\"")
                '\\' -> out.append("\\\\")
                '\b' -> out.append("\\b")
                '\u000C' -> out.append("\\f")
                '\n' -> out.append("\\n")
                '\r' -> out.append("\\r")
                '\t' -> out.append("\\t")
                else -> if (ch.code < 0x20 || ch.code > 0x7E) {
                    out.append("\\u").append(String.format(Locale.US, "%04x", ch.code))
                } else {
                    out.append(ch)
                }
            }
        }
        return out.append('"').toString()
    }

    fun pairingCode(transcriptFields: JSONObject): String {
        val digest = sha256(("VOTUSTEL-PAIR-CODE-V1|" + canonicalJson(transcriptFields)).toByteArray(StandardCharsets.UTF_8))
        val number = BigInteger(1, digest.copyOfRange(0, 8)).mod(BigInteger.valueOf(1_000_000))
        return String.format(Locale.US, "%06d", number)
    }

    /** HKDF-SHA256 with one 32-byte output block (enough for AES-256). */
    fun hkdfSha256(ikm: ByteArray, salt: ByteArray, info: ByteArray): ByteArray {
        val extract = Mac.getInstance("HmacSHA256")
        extract.init(SecretKeySpec(salt, "HmacSHA256"))
        val prk = extract.doFinal(ikm)
        val expand = Mac.getInstance("HmacSHA256")
        expand.init(SecretKeySpec(prk, "HmacSHA256"))
        expand.update(info)
        expand.update(1.toByte())
        return expand.doFinal().copyOf(32)
    }

    fun ecdh(privateKey: PrivateKey, peerPublicDer: ByteArray): ByteArray {
        val peer = KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(peerPublicDer))
        val agreement = KeyAgreement.getInstance("ECDH")
        agreement.init(privateKey)
        agreement.doPhase(peer, true)
        return agreement.generateSecret()
    }

    fun btBinding(sessionKey: ByteArray): String =
        sha256Base64("VOTUSTEL-BT-BIND-V1".toByteArray(StandardCharsets.UTF_8) + sessionKey).lowercase(Locale.US)
}
