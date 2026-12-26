package org.votustel.companion.security

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.spec.ECGenParameterSpec
import java.security.spec.X509EncodedKeySpec

class CompanionCryptoTest {
    @Test
    fun canonicalJsonSortsKeysAndEscapesAscii() {
        val value = JSONObject()
            .put("v", 1)
            .put("channel_binding", "FP")
            .put("name", "café")
            .put("nested", JSONObject().put("b", true).put("a", JSONObject.NULL))
        assertEquals(
            "{\"channel_binding\":\"FP\",\"name\":\"caf\\u00e9\",\"nested\":{\"a\":null,\"b\":true},\"v\":1}",
            CompanionCrypto.canonicalJson(value)
        )
    }

    @Test
    fun pairingCodeMatchesDesktopVector() {
        // Same fixed transcript encoded and hashed by the Python desktop code.
        val transcript = JSONObject()
            .put("v", 1)
            .put("pairing_id", "abc123")
            .put("transport", "wifi")
            .put("device_id", "phone-test-0001")
            .put("device_name", "Test Phone")
            .put("device_pub", "PUB")
            .put("client_nonce", "NONCE")
            .put("desktop_id", "dt-123")
            .put("desktop_pubkey", "DPUB")
            .put("desktop_nonce", "DNONCE")
            .put("channel_binding", "FP")
        assertEquals(
            "{\"channel_binding\":\"FP\",\"client_nonce\":\"NONCE\",\"desktop_id\":\"dt-123\",\"desktop_nonce\":\"DNONCE\",\"desktop_pubkey\":\"DPUB\",\"device_id\":\"phone-test-0001\",\"device_name\":\"Test Phone\",\"device_pub\":\"PUB\",\"pairing_id\":\"abc123\",\"transport\":\"wifi\",\"v\":1}",
            CompanionCrypto.canonicalJson(transcript)
        )
        assertEquals("810797", CompanionCrypto.pairingCode(transcript))
    }

    @Test
    fun hkdfMatchesRfc5869TestCaseOne() {
        val ikm = ByteArray(22) { 0x0b }
        val salt = hex("000102030405060708090a0b0c")
        val info = hex("f0f1f2f3f4f5f6f7f8f9")
        assertEquals(
            "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf",
            CompanionCrypto.hex(CompanionCrypto.hkdfSha256(ikm, salt, info))
        )
    }

    @Test
    fun bothSidesDeriveTheSameBluetoothKeyAndBinding() {
        val generator = KeyPairGenerator.getInstance("EC")
        generator.initialize(ECGenParameterSpec("secp256r1"))
        val phone = generator.generateKeyPair()
        val desktop = generator.generateKeyPair()
        val factory = KeyFactory.getInstance("EC")
        val desktopPub = factory.generatePublic(X509EncodedKeySpec(desktop.public.encoded))
        val phonePub = factory.generatePublic(X509EncodedKeySpec(phone.public.encoded))
        val sharedPhone = CompanionCrypto.ecdh(phone.private, desktopPub.encoded)
        val sharedDesktop = CompanionCrypto.ecdh(desktop.private, phonePub.encoded)
        assertEquals(CompanionCrypto.hex(sharedPhone), CompanionCrypto.hex(sharedDesktop))
        val clientNonce = ByteArray(16) { 3 }
        val serverNonce = ByteArray(32) { 7 }
        val phoneKey = CompanionCrypto.hkdfSha256(
            sharedPhone, clientNonce + serverNonce, "VOTUSTEL-BT-V1".toByteArray()
        )
        val desktopKey = CompanionCrypto.hkdfSha256(
            sharedDesktop, clientNonce + serverNonce, "VOTUSTEL-BT-V1".toByteArray()
        )
        assertEquals(CompanionCrypto.hex(phoneKey), CompanionCrypto.hex(desktopKey))
        assertEquals(32, phoneKey.size)
        val binding = CompanionCrypto.btBinding(phoneKey)
        assertEquals(binding, binding.lowercase())
        assertTrue(binding.endsWith("="))
    }

    private fun hex(text: String): ByteArray =
        text.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
}
