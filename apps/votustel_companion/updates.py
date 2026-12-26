"""Update verification and the intentionally disabled install path.

VOTUSTEL does not yet publish an Ed25519 update signing key or a signed
manifest. No trusted key is shipped here. Update checking and installation stay
disabled on real systems until Ohe places a trusted public key at the
system-owned path below and publishes a signed manifest.

The verification helpers are real: tests use temporary, test-only keys.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .systeminfo import installed_votustel_version

TRUSTED_KEY_PATH = Path("/etc/votustel/update-signing-key.pub")
PACKAGE_RE = re.compile(r"^votustel-desktop_[0-9][0-9A-Za-z.+~_-]*_all\.deb$")
VERSION_RE = re.compile(r"^[0-9]+(\.[0-9]+){1,3}$")


class UpdateError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def version_tuple(version: str) -> tuple[int, ...]:
    if not isinstance(version, str) or not VERSION_RE.match(version):
        raise UpdateError("bad_version", "The update version is not valid.")
    return tuple(int(part) for part in version.split("."))


def load_trusted_key(path: Path | str = TRUSTED_KEY_PATH) -> Ed25519PublicKey | None:
    """Load a system-owned Ed25519 public key. Never create or replace it."""
    path = Path(path)
    try:
        info = path.stat()
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022:
        raise UpdateError("trusted_key_insecure", "The update signing key file must be owned by root and not writable by others.")
    try:
        key = serialization.load_ssh_public_key(path.read_bytes())
        if isinstance(key, Ed25519PublicKey):
            return key
    except Exception:  # noqa: BLE001 - try PEM next
        pass
    try:
        key = serialization.load_pem_public_key(path.read_bytes())
        if isinstance(key, Ed25519PublicKey):
            return key
    except Exception as exc:  # noqa: BLE001
        raise UpdateError("trusted_key_invalid", "The update signing key file is not a valid Ed25519 public key.") from exc
    raise UpdateError("trusted_key_invalid", "The update signing key file is not a valid Ed25519 public key.")


def verify_signed_manifest(manifest_bytes: bytes, signature: bytes, public_key: Ed25519PublicKey) -> dict[str, Any]:
    """Verify a detached Ed25519 signature over the exact manifest bytes."""
    try:
        public_key.verify(signature, manifest_bytes)
    except InvalidSignature as exc:
        raise UpdateError("manifest_signature_invalid", "The update manifest signature is not valid. Nothing was installed.") from exc
    try:
        data = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise UpdateError("manifest_invalid", "The update manifest is not valid JSON.") from exc
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise UpdateError("manifest_invalid", "The update manifest has an unsupported format.")
    version = data.get("version")
    version_tuple(version)
    package = data.get("package_name")
    if not isinstance(package, str) or not PACKAGE_RE.match(package):
        raise UpdateError("manifest_invalid", "The update manifest does not name a valid VOTUSTEL desktop package.")
    sha256 = data.get("sha256")
    if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise UpdateError("manifest_invalid", "The update manifest does not contain a valid SHA-256 checksum.")
    url = data.get("url")
    if not isinstance(url, str) or not url.startswith("https://"):
        raise UpdateError("manifest_invalid", "The update download address must use HTTPS.")
    return data


def verify_package_file(path: Path, manifest: dict[str, Any], installed_version: str) -> None:
    """Verify the staged file before the local administrator prompt."""
    version_tuple(manifest["version"])
    if version_tuple(manifest["version"]) <= version_tuple(installed_version):
        raise UpdateError("downgrade_blocked", "The offered update is not newer than the installed version.")
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise UpdateError("update_file_unreadable", "The downloaded update file could not be read.") from exc
    if digest.hexdigest() != manifest["sha256"]:
        raise UpdateError("update_hash_mismatch", "The update file hash does not match the signed manifest. Nothing was installed.")


class UpdateManager:
    def __init__(self, trusted_key_path: Path | str = TRUSTED_KEY_PATH) -> None:
        self.trusted_key_path = Path(trusted_key_path)

    def _key_or_reason(self) -> tuple[Ed25519PublicKey | None, str | None]:
        try:
            key = load_trusted_key(self.trusted_key_path)
        except UpdateError as exc:
            return None, exc.message
        if key is None:
            return None, (
                "Update installation is disabled until VOTUSTEL publishes a trusted Ed25519 "
                "update signing key and a signed update manifest. No trusted key is installed."
            )
        return key, None

    def status(self) -> dict[str, Any]:
        version, source = installed_votustel_version()
        key, reason = self._key_or_reason()
        return {
            "installed_version": version,
            "installed_version_source": source,
            "available_version": None,
            "state": "available" if key else "disabled_unsigned_updates",
            "can_check": bool(key),
            "can_install": False,
            "reason": reason,
            "supported_package": "votustel-desktop_<version>_all.deb",
            "requires_desktop_approval": True,
        }

    def require_key(self) -> Ed25519PublicKey:
        key, reason = self._key_or_reason()
        if key is None:
            raise UpdateError("update_signing_not_configured", reason or "Update signing is not configured.")
        return key

    def verify_manifest(self, manifest_bytes: bytes, signature: bytes) -> dict[str, Any]:
        return verify_signed_manifest(manifest_bytes, signature, self.require_key())

    def check(self) -> dict[str, Any]:
        self.require_key()
        raise UpdateError("update_source_not_configured", "No signed update source is configured for this release.")

    def start(self) -> dict[str, Any]:
        self.require_key()
        raise UpdateError("update_source_not_configured", "No signed update source is configured for this release.")


def encode_signature(signature: bytes) -> str:
    return base64.b64encode(signature).decode("ascii")
