package org.votustel.companion.security

import org.json.JSONArray
import org.json.JSONObject
import java.math.BigInteger
import java.nio.charset.StandardCharsets
import java.security.MessageDigest
import java.util.Base64

class UpdateException(val code: String, message: String) : Exception(message)

data class VerifiedAppUpdate(
    val version: String,
    val versionCode: Int,
    val packageName: String,
    val fileName: String,
    val size: Long,
    val sha256: String,
    val minVersion: String,
    val url: String,
    val releaseNotesUrl: String
)

/**
 * Signed update verification for the Android companion app. The Ed25519 public
 * key is pinned in this file and matches the desktop companion key and
 * apps/votustel_companion/update-signing-key.pub.
 *
 * The Ed25519 check is implemented here with BigInteger so it works on
 * Android 10 (API 29) and newer, where the platform Ed25519 provider is not
 * always available.
 */
object UpdateVerifier {
    const val FEED_URL = "https://api.github.com/repos/DDRX7GR/votustel-linux/releases?per_page=30"
    const val MANIFEST_ASSET = "votustel-update-android.json"
    const val SIGNATURE_ASSET = "votustel-update-android.json.sig"
    const val PINNED_PUBLIC_KEY_HEX = "1963de1d9c42c2dc293a18d7cbf6338491eff374e2179fca7d40d1ac51836c91"
    const val EXPECTED_PACKAGE = "org.votustel.companion"
    private const val DOWNLOAD_BASE = "https://github.com/DDRX7GR/votustel-linux/releases/download/"
    private const val NOTES_BASE = "https://github.com/DDRX7GR/votustel-linux/releases/tag/"
    const val MAX_PACKAGE_BYTES = 200L * 1024L * 1024L
    private val VERSION_RE = Regex("^[0-9]+(\\.[0-9]+){1,3}$")
    private val SHA256_RE = Regex("^[0-9a-f]{64}$")
    private val TAG_RE = Regex("^[0-9A-Za-z._+-]+$")
    private val APK_RE = Regex("^votustel-companion-[0-9][0-9A-Za-z.+~_-]*\\.apk$")
    private val APP_PACKAGE_RE = Regex("^[a-z][a-z0-9_]*(\\.[a-z][a-z0-9_]*)+$")

    fun sha256Hex(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    fun versionTuple(version: String): List<Int> {
        if (!VERSION_RE.matches(version)) throw UpdateException("bad_version", "The update version is not valid.")
        val parts = version.split(".").map { it.toInt() }
        return parts + List(4 - parts.size) { 0 }
    }

    fun compareVersions(left: String, right: String): Int {
        val a = versionTuple(left)
        val b = versionTuple(right)
        for (i in 0 until 4) {
            if (a[i] != b[i]) return if (a[i] > b[i]) 1 else -1
        }
        return 0
    }

    /** Return (manifest URL, signature URL) pairs from a GitHub releases feed. */
    fun findManifestAssets(feedJson: String): List<Pair<String, String>> {
        val feed: JSONArray = try {
            JSONArray(feedJson)
        } catch (e: Exception) {
            throw UpdateException("update_feed_invalid", "The update feed did not return a release list.")
        }
        val result = mutableListOf<Pair<String, String>>()
        for (i in 0 until feed.length()) {
            val release = feed.optJSONObject(i) ?: continue
            val assets = release.optJSONArray("assets") ?: continue
            val byName = mutableMapOf<String, String>()
            for (j in 0 until assets.length()) {
                val asset = assets.optJSONObject(j) ?: continue
                val name = asset.optString("name")
                val url = asset.optString("browser_download_url")
                if (name.isNotEmpty() && url.startsWith("https://")) byName[name] = url
            }
            val manifest = byName[MANIFEST_ASSET]
            val signature = byName[SIGNATURE_ASSET]
            if (manifest != null && signature != null) result.add(manifest to signature)
        }
        if (result.isEmpty()) {
            throw UpdateException("update_manifest_missing", "The update feed has no signed manifest for the VOTUSTEL companion app.")
        }
        return result
    }

    fun decodeSignature(text: String): ByteArray {
        val bytes = try {
            Base64.getDecoder().decode(text.trim())
        } catch (e: Exception) {
            throw UpdateException("manifest_signature_invalid", "The update manifest signature is not valid. Nothing was installed.")
        }
        if (bytes.size != 64) {
            throw UpdateException("manifest_signature_invalid", "The update manifest signature is not valid. Nothing was installed.")
        }
        return bytes
    }

    fun verifySignedManifest(
        manifestBytes: ByteArray,
        signatureText: String,
        publicKeyHex: String = PINNED_PUBLIC_KEY_HEX,
        expectedPackage: String = EXPECTED_PACKAGE
    ): VerifiedAppUpdate {
        val signature = decodeSignature(signatureText)
        val publicKey = try {
            hexToBytes(publicKeyHex)
        } catch (e: Exception) {
            throw UpdateException("update_key_invalid", "The pinned update signing key is not valid.")
        }
        if (publicKey.size != 32 || !ed25519Verify(publicKey, manifestBytes, signature)) {
            throw UpdateException("manifest_signature_invalid", "The update manifest signature is not valid. Nothing was installed.")
        }
        val data = try {
            JSONObject(String(manifestBytes, StandardCharsets.UTF_8))
        } catch (e: Exception) {
            throw UpdateException("manifest_invalid", "The update manifest is not valid JSON.")
        }
        if (data.optInt("schema", -1) != 1) throw UpdateException("manifest_invalid", "The update manifest has an unsupported format.")
        if (data.optString("platform") != "android") throw UpdateException("manifest_invalid", "The update manifest is for a different platform.")
        val version = data.optString("version")
        versionTuple(version)
        val versionCode = data.optInt("version_code", 0)
        if (versionCode <= 0) throw UpdateException("manifest_invalid", "The update manifest does not contain a valid Android version code.")
        val packageName = data.optString("package_name")
        if (!APP_PACKAGE_RE.matches(packageName) || packageName != expectedPackage) {
            throw UpdateException("manifest_invalid", "The update manifest is not for this Android app package.")
        }
        val fileName = data.optString("file_name")
        if (!APK_RE.matches(fileName) || !fileName.contains("votustel-companion-$version")) {
            throw UpdateException("manifest_invalid", "The update manifest does not name a valid VOTUSTEL companion APK.")
        }
        val size = data.optLong("size", 0L)
        if (size <= 0L || size > MAX_PACKAGE_BYTES) throw UpdateException("manifest_invalid", "The update manifest does not contain a valid package size.")
        val sha256 = data.optString("sha256")
        if (!SHA256_RE.matches(sha256)) throw UpdateException("manifest_invalid", "The update manifest does not contain a valid SHA-256 checksum.")
        val minVersion = data.optString("min_version")
        versionTuple(minVersion)
        if (compareVersions(minVersion, version) > 0) throw UpdateException("manifest_invalid", "The update manifest minimum version is newer than the update itself.")
        val url = data.optString("url")
        val tag = releaseTag(url, DOWNLOAD_BASE)
        if (tag == null || url != "$DOWNLOAD_BASE$tag/$fileName") {
            throw UpdateException("manifest_invalid", "The update download address is not a VOTUSTEL release asset over HTTPS.")
        }
        val notes = data.optString("release_notes_url")
        if (releaseTag(notes, NOTES_BASE) == null) {
            throw UpdateException("manifest_invalid", "The update release notes address is not a VOTUSTEL release page over HTTPS.")
        }
        return VerifiedAppUpdate(
            version = version,
            versionCode = versionCode,
            packageName = packageName,
            fileName = fileName,
            size = size,
            sha256 = sha256,
            minVersion = minVersion,
            url = url,
            releaseNotesUrl = notes
        )
    }

    /** Check that a downloaded APK is newer and matches the signed size and hash. */
    fun verifyUpdateBytes(bytes: ByteArray, update: VerifiedAppUpdate, installedVersion: String, installedVersionCode: Int) {
        if (update.versionCode <= installedVersionCode || compareVersions(update.version, installedVersion) <= 0) {
            throw UpdateException(
                "downgrade_blocked",
                "The offered update ${update.version} is not newer than the installed version $installedVersion."
            )
        }
        if (compareVersions(installedVersion, update.minVersion) < 0) {
            throw UpdateException(
                "update_min_version",
                "This update needs version ${update.minVersion} or newer. The installed version is $installedVersion."
            )
        }
        if (bytes.size.toLong() != update.size) {
            throw UpdateException("update_size_mismatch", "The update file size does not match the signed manifest. Nothing was installed.")
        }
        if (sha256Hex(bytes) != update.sha256) {
            throw UpdateException("update_hash_mismatch", "The update file hash does not match the signed manifest. Nothing was installed.")
        }
    }

    private fun releaseTag(url: String, base: String): String? {
        if (!url.startsWith(base)) return null
        val rest = url.substring(base.length)
        if (rest.isEmpty()) return null
        val tag = rest.substringBefore("/")
        return if (TAG_RE.matches(tag)) tag else null
    }

    // ---- Ed25519 verification (RFC 8032) --------------------------------
    private val P: BigInteger = BigInteger.ONE.shiftLeft(255).subtract(BigInteger.valueOf(19))
    private val L: BigInteger = BigInteger.ONE.shiftLeft(252).add(BigInteger("27742317777372353535851937790883648493"))
    private val D: BigInteger = BigInteger.valueOf(-121665).mod(P).multiply(BigInteger.valueOf(121666).modInverse(P)).mod(P)
    private val SQRT_M1: BigInteger = BigInteger.TWO.modPow(P.subtract(BigInteger.ONE).divide(BigInteger.valueOf(4)), P)
    private val BASE: Point = decodePoint(hexToBytes("5866666666666666666666666666666666666666666666666666666666666666"))!!
    private val IDENTITY = Point(BigInteger.ZERO, BigInteger.ONE, BigInteger.ONE, BigInteger.ZERO)

    private data class Point(val x: BigInteger, val y: BigInteger, val z: BigInteger, val t: BigInteger)

    private fun add(a: Point, b: Point): Point {
        val aa = (a.y - a.x).mod(P).multiply((b.y - b.x).mod(P)).mod(P)
        val bb = (a.y + a.x).mod(P).multiply((b.y + b.x).mod(P)).mod(P)
        val cc = BigInteger.TWO.multiply(a.t).multiply(b.t).mod(P).multiply(D).mod(P)
        val dd = BigInteger.TWO.multiply(a.z).multiply(b.z).mod(P)
        val e = (bb - aa).mod(P)
        val f = (dd - cc).mod(P)
        val g = (dd + cc).mod(P)
        val h = (bb + aa).mod(P)
        return Point(e.multiply(f).mod(P), g.multiply(h).mod(P), f.multiply(g).mod(P), e.multiply(h).mod(P))
    }

    private fun multiply(point: Point, scalar: BigInteger): Point {
        var result = IDENTITY
        var addend = point
        var k = scalar
        while (k.signum() > 0) {
            if (k.testBit(0)) result = add(result, addend)
            addend = add(addend, addend)
            k = k.shiftRight(1)
        }
        return result
    }

    private fun encode(point: Point): ByteArray {
        val zInv = point.z.modInverse(P)
        val x = point.x.multiply(zInv).mod(P)
        val y = point.y.multiply(zInv).mod(P)
        val out = ByteArray(32)
        val yBytes = littleEndian(y, 32)
        System.arraycopy(yBytes, 0, out, 0, 32)
        if (x.testBit(0)) out[31] = (out[31].toInt() or 0x80).toByte()
        return out
    }

    private fun decodePoint(bytes: ByteArray): Point? {
        if (bytes.size != 32) return null
        val copy = bytes.copyOf()
        val sign = (copy[31].toInt() ushr 7) and 1
        copy[31] = (copy[31].toInt() and 0x7f).toByte()
        val y = littleEndianToBigInt(copy)
        if (y >= P) return null
        val x = recoverX(y, sign) ?: return null
        return Point(x, y, BigInteger.ONE, x.multiply(y).mod(P))
    }

    private fun recoverX(y: BigInteger, sign: Int): BigInteger? {
        val y2 = y.multiply(y).mod(P)
        val numerator = y2.subtract(BigInteger.ONE).mod(P)
        val denominator = D.multiply(y2).add(BigInteger.ONE).mod(P)
        if (denominator.signum() == 0) return null
        val x2 = numerator.multiply(denominator.modInverse(P)).mod(P)
        var x = x2.modPow(P.add(BigInteger.valueOf(3)).divide(BigInteger.valueOf(8)), P)
        if (x.multiply(x).subtract(x2).mod(P).signum() != 0) x = x.multiply(SQRT_M1).mod(P)
        if (x.multiply(x).subtract(x2).mod(P).signum() != 0) return null
        if (x.testBit(0) != (sign == 1)) x = P.subtract(x).mod(P)
        return x
    }

    fun ed25519Verify(publicKey: ByteArray, message: ByteArray, signature: ByteArray): Boolean {
        if (publicKey.size != 32 || signature.size != 64) return false
        return try {
            val rBytes = signature.copyOfRange(0, 32)
            val s = littleEndianToBigInt(signature.copyOfRange(32, 64))
            if (s >= L) return false
            val a = decodePoint(publicKey) ?: return false
            val r = decodePoint(rBytes) ?: return false
            val digest = MessageDigest.getInstance("SHA-512").digest(rBytes + publicKey + message)
            val h = littleEndianToBigInt(digest).mod(L)
            val lhs = encode(multiply(BASE, s))
            val rhs = encode(add(r, multiply(a, h)))
            lhs.contentEquals(rhs)
        } catch (e: Exception) {
            false
        }
    }

    private fun littleEndian(value: BigInteger, size: Int): ByteArray {
        val raw = value.toByteArray()
        val out = ByteArray(size)
        val start = if (raw.size > size) raw.size - size else 0
        val source = raw.copyOfRange(start, raw.size)
        // BigInteger.toByteArray is big-endian; reverse into little-endian.
        for (i in source.indices) out[i] = source[source.size - 1 - i]
        return out
    }

    private fun littleEndianToBigInt(bytes: ByteArray): BigInteger {
        val reversed = ByteArray(bytes.size + 1)
        reversed[0] = 0
        for (i in bytes.indices) reversed[bytes.size - i] = bytes[i]
        return BigInteger(reversed)
    }

    private fun hexToBytes(hex: String): ByteArray {
        val clean = hex.trim().lowercase()
        require(clean.length % 2 == 0) { "odd hex" }
        return ByteArray(clean.length / 2) { i -> clean.substring(i * 2, i * 2 + 2).toInt(16).toByte() }
    }
}
