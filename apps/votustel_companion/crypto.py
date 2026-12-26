"""Small, explicit cryptographic helpers for VOTUSTEL Mobile Companion.

Long-term device keys are ECDSA P-256 keys. The phone keeps its private key in
Android Keystore. Pairing and login use signatures over server nonces. The
Bluetooth transport uses ephemeral ECDH, HKDF-SHA256 and AES-256-GCM.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.x509.oid import NameOID


class CryptoError(ValueError):
    """Raised when a key, signature or encrypted frame is not valid."""


def b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64d(text: str) -> bytes:
    if not isinstance(text, str):
        raise CryptoError("expected base64 text")
    try:
        return base64.b64decode(text, validate=True)
    except Exception as exc:  # noqa: BLE001 - normalise all parse failures
        raise CryptoError("invalid base64") from exc


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_b64(data: bytes) -> str:
    return b64e(hashlib.sha256(data).digest())


def generate_ec_private_pem() -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def public_b64_from_private_pem(private_pem: bytes) -> str:
    key = serialization.load_pem_private_key(private_pem, password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise CryptoError("desktop identity key must be EC P-256")
    return b64e(
        key.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )


def load_public_key(public_b64: str) -> ec.EllipticCurvePublicKey:
    try:
        key = serialization.load_der_public_key(b64d(public_b64))
    except Exception as exc:  # noqa: BLE001 - malformed DER is untrusted input
        raise CryptoError("device key must be EC P-256") from exc
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise CryptoError("device key must be EC P-256")
    return key


def verify_signature(public_b64: str, message: bytes, signature_b64: str) -> bool:
    try:
        key = load_public_key(public_b64)
        key.verify(b64d(signature_b64), message, ec.ECDSA(hashes.SHA256()))
        return True
    except (CryptoError, InvalidSignature, ValueError, TypeError):
        return False


def ecdh_shared(private_pem: bytes, peer_public_b64: str) -> bytes:
    key = serialization.load_pem_private_key(private_pem, password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise CryptoError("ephemeral key must be EC P-256")
    return key.exchange(ec.ECDH(), load_public_key(peer_public_b64))


def derive_bt_key(shared: bytes, client_nonce: bytes, server_nonce: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=client_nonce + server_nonce,
        info=b"VOTUSTEL-BT-V1",
    ).derive(shared)


def derive_channel_binding(key: bytes) -> str:
    return sha256_b64(b"VOTUSTEL-BT-BIND-V1" + key)


def encrypt_frame(key: bytes, plaintext: bytes, aad: bytes) -> dict[str, str]:
    nonce = os.urandom(12)
    return {"n": b64e(nonce), "c": b64e(AESGCM(key).encrypt(nonce, plaintext, aad))}


def decrypt_frame(key: bytes, frame: dict[str, Any], aad: bytes) -> bytes:
    try:
        nonce = b64d(frame["n"])
        ciphertext = b64d(frame["c"])
        if len(nonce) != 12:
            raise CryptoError("bad nonce length")
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except CryptoError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise CryptoError("could not decrypt frame") from exc


def pairing_transcript(fields: dict[str, Any]) -> bytes:
    return canonical_json(fields)


def pairing_code(transcript: bytes) -> str:
    digest = hashlib.sha256(b"VOTUSTEL-PAIR-CODE-V1|" + transcript).digest()
    value = int.from_bytes(digest[:8], "big") % 1_000_000
    return f"{value:06d}"


def generate_self_signed_cert(private_pem: bytes, common_name: str) -> bytes:
    key = serialization.load_pem_private_key(private_pem, password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise CryptoError("TLS key must be EC P-256")
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name[:64])])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=3650))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("votustel.local")]), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM)


def cert_fingerprint(cert_pem: bytes) -> str:
    cert = x509.load_pem_x509_certificate(cert_pem)
    return sha256_hex(cert.public_bytes(serialization.Encoding.DER))


def random_token() -> str:
    return secrets.token_urlsafe(32)


def random_nonce(size: int = 32) -> str:
    return b64e(os.urandom(size))
