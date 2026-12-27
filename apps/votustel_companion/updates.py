"""Signed update checking and installation for the VOTUSTEL Mobile Companion.

The desktop companion pins an Ed25519 public key. It reads the signed update
manifests from the VOTUSTEL GitHub releases feed, verifies the detached
signature over the exact manifest bytes, checks the package size and SHA-256,
refuses downgrades and same-version offers, inspects the .deb control data and
installs only the verified VOTUSTEL companion package through the local
administrator prompt.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import COMPANION_VERSION

UPDATE_FEED_URL = "https://api.github.com/repos/DDRX7GR/votustel-linux/releases?per_page=30"
RELEASES_TAG_BASE = "https://github.com/DDRX7GR/votustel-linux/releases/tag/"
RELEASES_DOWNLOAD_BASE = "https://github.com/DDRX7GR/votustel-linux/releases/download/"
MANIFEST_ASSET = "votustel-update-desktop.json"
SIGNATURE_ASSET = MANIFEST_ASSET + ".sig"
PINNED_KEY_FILE = Path(__file__).with_name("update-signing-key.pub")
PINNED_PUBLIC_KEY_HEX = "1963de1d9c42c2dc293a18d7cbf6338491eff374e2179fca7d40d1ac51836c91"
DESKTOP_PACKAGE = "votustel-companion"
PACKAGE_RE = re.compile(r"^votustel-companion_[0-9][0-9A-Za-z.+~_-]*_all\.deb$")
APK_RE = re.compile(r"^votustel-companion-[0-9][0-9A-Za-z.+~_-]*\.apk$")
APP_PACKAGE_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
VERSION_RE = re.compile(r"^[0-9]+(\.[0-9]+){1,3}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
TAG_RE = re.compile(r"^[0-9A-Za-z._+-]+$")
MAX_FEED_BYTES = 4 * 1024 * 1024
MAX_MANIFEST_BYTES = 64 * 1024
MAX_SIGNATURE_BYTES = 4096
MAX_PACKAGE_BYTES = 200 * 1024 * 1024
USER_AGENT = "VOTUSTEL-Companion/1.0.0"


class UpdateError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def version_tuple(version: str) -> tuple[int, ...]:
    if not isinstance(version, str) or not VERSION_RE.match(version):
        raise UpdateError("bad_version", "The update version is not valid.")
    parts = tuple(int(part) for part in version.split("."))
    return parts + (0,) * (4 - len(parts))


def compare_versions(left: str, right: str) -> int:
    a, b = version_tuple(left), version_tuple(right)
    return (a > b) - (a < b)


def pinned_public_key() -> Ed25519PublicKey:
    """Return the Ed25519 update signing key pinned by this package."""
    try:
        stored = PINNED_KEY_FILE.read_text(encoding="ascii").strip().lower()
    except OSError:
        stored = PINNED_PUBLIC_KEY_HEX
    if not SHA256_RE.match(stored):
        raise UpdateError("update_key_invalid", "The pinned update signing key is not valid.")
    if PINNED_KEY_FILE.exists() and PINNED_PUBLIC_KEY_HEX != stored:
        raise UpdateError("update_key_invalid", "The pinned update signing key does not match this release.")
    try:
        return Ed25519PublicKey.from_public_bytes(bytes.fromhex(stored))
    except ValueError as exc:
        raise UpdateError("update_key_invalid", "The pinned update signing key is not valid.") from exc


def key_fingerprint(key: Ed25519PublicKey) -> str:
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()


def decode_signature(signature_text: bytes | str) -> bytes:
    if isinstance(signature_text, bytes):
        try:
            signature_text = signature_text.decode("ascii")
        except UnicodeDecodeError as exc:
            raise UpdateError("manifest_signature_invalid", "The update manifest signature is not valid. Nothing was installed.") from exc
    try:
        signature = base64.b64decode(signature_text.strip(), validate=True)
    except Exception as exc:  # noqa: BLE001 - normalise base64 errors
        raise UpdateError("manifest_signature_invalid", "The update manifest signature is not valid. Nothing was installed.") from exc
    if len(signature) != 64:
        raise UpdateError("manifest_signature_invalid", "The update manifest signature is not valid. Nothing was installed.")
    return signature


def verify_signed_manifest(
    manifest_bytes: bytes,
    signature: bytes,
    public_key: Ed25519PublicKey,
    expected_platform: str = "desktop",
) -> dict[str, Any]:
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
    if data.get("platform") != expected_platform:
        raise UpdateError("manifest_invalid", "The update manifest is for a different platform.")
    version = data.get("version")
    version_tuple(version)
    package = data.get("package_name")
    file_name = data.get("file_name")
    min_version = data.get("min_version")
    version_tuple(min_version)
    if compare_versions(min_version, version) > 0:
        raise UpdateError("manifest_invalid", "The update manifest minimum version is newer than the update itself.")
    if expected_platform == "desktop":
        if package != DESKTOP_PACKAGE:
            raise UpdateError("manifest_invalid", "The update manifest does not name the VOTUSTEL companion package.")
        if not isinstance(file_name, str) or not PACKAGE_RE.match(file_name) or file_name != f"votustel-companion_{version}_all.deb":
            raise UpdateError("manifest_invalid", "The update manifest does not name a valid VOTUSTEL companion package file.")
    else:
        if not isinstance(package, str) or not APP_PACKAGE_RE.match(package):
            raise UpdateError("manifest_invalid", "The update manifest does not name a valid Android package.")
        if not isinstance(file_name, str) or not APK_RE.match(file_name) or f"votustel-companion-{version}" not in file_name:
            raise UpdateError("manifest_invalid", "The update manifest does not name a valid VOTUSTEL companion APK.")
        version_code = data.get("version_code")
        if not isinstance(version_code, int) or isinstance(version_code, bool) or version_code <= 0:
            raise UpdateError("manifest_invalid", "The update manifest does not contain a valid Android version code.")
    size = data.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0 or size > MAX_PACKAGE_BYTES:
        raise UpdateError("manifest_invalid", "The update manifest does not contain a valid package size.")
    sha256 = data.get("sha256")
    if not isinstance(sha256, str) or not SHA256_RE.match(sha256):
        raise UpdateError("manifest_invalid", "The update manifest does not contain a valid SHA-256 checksum.")
    url = data.get("url")
    if not isinstance(url, str) or not _release_asset_url(url, file_name):
        raise UpdateError("manifest_invalid", "The update download address is not a VOTUSTEL release asset over HTTPS.")
    notes = data.get("release_notes_url")
    if not isinstance(notes, str) or not _release_notes_url(notes):
        raise UpdateError("manifest_invalid", "The update release notes address is not a VOTUSTEL release page over HTTPS.")
    return data


def _release_tag_from_download(url: str) -> str | None:
    if not url.startswith(RELEASES_DOWNLOAD_BASE):
        return None
    rest = url[len(RELEASES_DOWNLOAD_BASE):]
    if "/" not in rest:
        return None
    tag, name = rest.split("/", 1)
    return tag if TAG_RE.match(tag) and name else None


def _release_asset_url(url: str, file_name: str) -> bool:
    tag = _release_tag_from_download(url)
    return bool(tag) and url == f"{RELEASES_DOWNLOAD_BASE}{tag}/{file_name}"


def _release_notes_url(url: str) -> bool:
    if not url.startswith(RELEASES_TAG_BASE):
        return False
    tag = url[len(RELEASES_TAG_BASE):]
    return bool(TAG_RE.match(tag))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_package_file(
    path: Path,
    manifest: dict[str, Any],
    installed_version: str,
    *,
    check_min_version: bool = True,
) -> None:
    """Verify the downloaded package before any installation step."""
    version = manifest["version"]
    if compare_versions(version, installed_version) <= 0:
        raise UpdateError("downgrade_blocked", f"The offered update {version} is not newer than the installed version {installed_version}.")
    if check_min_version and compare_versions(installed_version, manifest["min_version"]) < 0:
        raise UpdateError(
            "update_min_version",
            f"This update needs version {manifest['min_version']} or newer. The installed version is {installed_version}.",
        )
    try:
        actual_size = path.stat().st_size
    except OSError as exc:
        raise UpdateError("update_file_unreadable", "The downloaded update file could not be read.") from exc
    if actual_size != manifest["size"]:
        raise UpdateError("update_size_mismatch", "The update file size does not match the signed manifest. Nothing was installed.")
    try:
        actual_hash = sha256_file(path)
    except OSError as exc:
        raise UpdateError("update_file_unreadable", "The downloaded update file could not be read.") from exc
    if actual_hash != manifest["sha256"]:
        raise UpdateError("update_hash_mismatch", "The update file hash does not match the signed manifest. Nothing was installed.")


def verify_companion_deb(path: Path, manifest: dict[str, Any]) -> None:
    """Check the .deb control name, version and file list before install."""
    dpkg_deb = shutil.which("dpkg-deb")
    if not dpkg_deb:
        raise UpdateError("package_check_unavailable", "dpkg-deb is not available. The package cannot be checked, so nothing was installed.")
    try:
        control = subprocess.run(
            [dpkg_deb, "-f", str(path), "Package", "Version"],
            capture_output=True, text=True, timeout=30,
        )
        listing = subprocess.run(
            [dpkg_deb, "-c", str(path)],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise UpdateError("package_invalid", "The update is not a readable Debian package. Nothing was installed.") from exc
    if control.returncode != 0 or listing.returncode != 0:
        raise UpdateError("package_invalid", "The update is not a readable Debian package. Nothing was installed.")
    fields: dict[str, str] = {}
    for line in control.stdout.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    if fields.get("Package") != DESKTOP_PACKAGE:
        raise UpdateError("package_invalid", "The update package is not the VOTUSTEL companion package. Nothing was installed.")
    if fields.get("Version") != manifest["version"]:
        raise UpdateError("package_invalid", "The update package version does not match the signed manifest. Nothing was installed.")
    has_daemon = False
    for line in listing.stdout.splitlines():
        if not line.strip():
            continue
        # Symlink lines look like: ... ./usr/bin/x -> /usr/lib/y. Check the member, not the target.
        entry = line.split(" -> ", 1)[0]
        member = entry.rsplit(" ", 1)[-1].strip()
        if member != "./" and (not member.startswith("./usr/") or ".." in member.split("/")):
            raise UpdateError("package_invalid", "The update package contains a file outside the VOTUSTEL companion paths. Nothing was installed.")
        if member == "./usr/bin/votustel-companiond":
            has_daemon = True
    if not has_daemon:
        raise UpdateError("package_invalid", "The update package does not contain the VOTUSTEL companion service. Nothing was installed.")


def installed_companion_version() -> tuple[str, str]:
    """Return (version, source) for the installed companion package."""
    binary = shutil.which("dpkg-query")
    if binary:
        try:
            proc = subprocess.run(
                [binary, "-W", "-f=${Version}", DESKTOP_PACKAGE],
                capture_output=True, text=True, timeout=5,
            )
            version = proc.stdout.strip()
            if proc.returncode == 0 and VERSION_RE.match(version):
                return version, "dpkg-query votustel-companion"
        except (OSError, subprocess.SubprocessError):
            pass
    return COMPANION_VERSION, "votustel_companion.COMPANION_VERSION"


def http_get(url: str, max_bytes: int = MAX_FEED_BYTES, timeout: float = 20.0) -> bytes:
    """Fetch one HTTPS URL with a size cap. Never follows non-HTTPS links."""
    if not isinstance(url, str) or not url.startswith("https://"):
        raise UpdateError("update_feed_unreachable", "The update download address must use HTTPS.")
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json, application/json;q=0.9, */*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            final_url = response.geturl()
            if not final_url.startswith("https://"):
                raise UpdateError("update_feed_unreachable", "The update feed tried to redirect to an insecure address.")
            chunks = bytearray()
            while True:
                block = response.read(64 * 1024)
                if not block:
                    break
                chunks.extend(block)
                if len(chunks) > max_bytes:
                    raise UpdateError("update_feed_too_large", "The update response is larger than expected.")
            return bytes(chunks)
    except UpdateError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError("update_feed_unreachable", "The update feed could not be reached. Check the internet connection and try again.") from exc


def default_installer(path: Path) -> dict[str, Any]:
    """Install one verified local .deb through the local administrator prompt."""
    pkexec = shutil.which("pkexec")
    apt = shutil.which("apt-get")
    if not pkexec or not apt:
        raise UpdateError(
            "installer_unavailable",
            "The administrator prompt (pkexec) or apt-get is not available. The update was verified but not installed.",
        )
    try:
        proc = subprocess.run(
            [pkexec, apt, "install", "-y", "--no-install-recommends", str(path)],
            capture_output=True, text=True, timeout=600,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise UpdateError("install_failed", "The desktop could not start the update installation. Nothing else was installed.") from exc
    if proc.returncode != 0:
        raise UpdateError("install_failed", "The desktop did not install the verified update. Nothing else was installed.")
    return {"installed": True, "message": "The signed VOTUSTEL companion update was installed."}


class UpdateManager:
    def __init__(
        self,
        public_key: Ed25519PublicKey | None = None,
        *,
        feed_url: str = UPDATE_FEED_URL,
        fetcher: Callable[[str, int], bytes] | None = None,
        installer: Callable[[Path], dict[str, Any]] | None = None,
        installed_version: Callable[[], tuple[str, str]] | None = None,
        clock: Callable[[], float] = time.time,
        download_dir: Path | str | None = None,
    ) -> None:
        self._public_key = public_key
        self.feed_url = feed_url
        self.fetcher = fetcher or http_get
        self.installer = installer or default_installer
        self._installed_version = installed_version or installed_companion_version
        self.clock = clock
        self.download_dir = Path(download_dir) if download_dir else None
        self._lock = threading.RLock()
        self._latest: dict[str, Any] | None = None
        self.last_checked_at: int | None = None
        self.state = "ready"
        self.reason = "Signed update checks are enabled from the VOTUSTEL GitHub releases feed."
        self.last_error: str | None = None

    def key(self) -> Ed25519PublicKey:
        if self._public_key is None:
            self._public_key = pinned_public_key()
        return self._public_key

    def _fetch(self, url: str, max_bytes: int) -> bytes:
        try:
            return self.fetcher(url, max_bytes)
        except UpdateError:
            raise
        except Exception as exc:  # noqa: BLE001 - injected fetchers use their own exception types
            raise UpdateError("update_feed_unreachable", "The update feed could not be reached. Check the internet connection and try again.") from exc

    def _discover(self) -> dict[str, Any]:
        feed_bytes = self._fetch(self.feed_url, MAX_FEED_BYTES)
        try:
            feed = json.loads(feed_bytes.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise UpdateError("update_feed_invalid", "The update feed did not return valid JSON.") from exc
        if not isinstance(feed, list):
            raise UpdateError("update_feed_invalid", "The update feed did not return a release list.")
        candidates: list[tuple[dict[str, Any], dict[str, str]]] = []
        for release in feed:
            if not isinstance(release, dict):
                continue
            assets = release.get("assets")
            if not isinstance(assets, list):
                continue
            by_name: dict[str, str] = {}
            for asset in assets:
                if not isinstance(asset, dict):
                    continue
                name = asset.get("name")
                url = asset.get("browser_download_url")
                if isinstance(name, str) and isinstance(url, str) and url.startswith("https://"):
                    by_name[name] = url
            if MANIFEST_ASSET in by_name and SIGNATURE_ASSET in by_name:
                candidates.append((by_name[MANIFEST_ASSET], by_name[SIGNATURE_ASSET]))
        if not candidates:
            raise UpdateError("update_manifest_missing", "The update feed has no signed manifest for the VOTUSTEL companion.")
        verified: list[dict[str, Any]] = []
        for manifest_url, signature_url in candidates:
            manifest_bytes = self._fetch(manifest_url, MAX_MANIFEST_BYTES)
            signature_text = self._fetch(signature_url, MAX_SIGNATURE_BYTES)
            verified.append(
                verify_signed_manifest(manifest_bytes, decode_signature(signature_text), self.key(), "desktop")
            )
        verified.sort(key=lambda item: version_tuple(item["version"]), reverse=True)
        return verified[0]

    def _version_and_source(self) -> tuple[str, str]:
        version, source = self._installed_version()
        if not VERSION_RE.match(version):
            raise UpdateError("bad_version", "The installed companion version is not valid.")
        return version, source

    def _status(self, **overrides: Any) -> dict[str, Any]:
        installed, source = self._version_and_source()
        latest = overrides.pop("manifest", self._latest)
        key = self.key()
        data: dict[str, Any] = {
            "installed_version": installed,
            "installed_version_source": source,
            "available_version": latest["version"] if latest else None,
            "state": self.state,
            "can_check": True,
            "can_install": bool(latest) and self.state == "available",
            "reason": overrides.pop("reason", self.reason),
            "feed_url": self.feed_url,
            "trusted_key_fingerprint": key_fingerprint(key),
            "supported_package": f"votustel-companion_<version>_all.deb",
            "requires_desktop_approval": True,
            "last_checked_at": self.last_checked_at,
        }
        if latest:
            data.update(
                {
                    "file_name": latest["file_name"],
                    "size": latest["size"],
                    "sha256": latest["sha256"],
                    "release_notes_url": latest["release_notes_url"],
                    "min_version": latest["min_version"],
                }
            )
        data.update(overrides)
        return data

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status()

    def check(self) -> dict[str, Any]:
        with self._lock:
            self._latest = None
            self.last_checked_at = int(self.clock())
            try:
                manifest = self._discover()
                installed, _source = self._version_and_source()
                if compare_versions(manifest["version"], installed) <= 0:
                    raise UpdateError(
                        "downgrade_blocked",
                        f"The offered update {manifest['version']} is not newer than the installed version {installed}.",
                    )
                if compare_versions(installed, manifest["min_version"]) < 0:
                    raise UpdateError(
                        "update_min_version",
                        f"This update needs version {manifest['min_version']} or newer. The installed version is {installed}.",
                    )
                self._latest = manifest
                self.state = "available"
                self.last_error = None
                self.reason = f"Signed update {manifest['version']} is available from the VOTUSTEL release feed."
                return self._status()
            except UpdateError as exc:
                self.state = "error"
                self.last_error = exc.message
                self.reason = exc.message
                raise

    def start(self) -> dict[str, Any]:
        with self._lock:
            status = self.check()
            manifest = self._latest
            if manifest is None:
                raise UpdateError("update_manifest_missing", "No verified update is available.")
            downloaded = self._fetch(manifest["url"], MAX_PACKAGE_BYTES)
            if len(downloaded) != manifest["size"]:
                raise UpdateError("update_size_mismatch", "The update file size does not match the signed manifest. Nothing was installed.")
            base = self.download_dir
            if base is not None:
                base.mkdir(parents=True, exist_ok=True, mode=0o700)
                os.chmod(base, 0o700)
            folder = Path(tempfile.mkdtemp(prefix="votustel-update-", dir=str(base) if base else None))
            os.chmod(folder, 0o700)
            path = folder / manifest["file_name"]
            path.write_bytes(downloaded)
            os.chmod(path, 0o600)
            try:
                verify_package_file(path, manifest, status["installed_version"])
                verify_companion_deb(path, manifest)
                result = self.installer(path)
            except UpdateError as exc:
                self.state = "error"
                self.last_error = exc.message
                self.reason = exc.message
                raise
            except Exception as exc:  # noqa: BLE001 - installer errors are reported, never hidden
                self.state = "error"
                self.last_error = str(exc)
                self.reason = "The desktop did not install the verified update."
                raise UpdateError("install_failed", self.reason) from exc
            if not isinstance(result, dict) or not result.get("installed"):
                self.state = "error"
                self.reason = "The desktop did not install the verified update."
                self.last_error = self.reason
                raise UpdateError("install_failed", self.reason)
            self._latest = None
            self.state = "installed"
            self.last_error = None
            self.reason = f"The signed VOTUSTEL companion update {manifest['version']} was installed. Restart the service to use it."
            return self._status(reason=self.reason, downloaded_file=path.name, installed_version=manifest["version"])


def encode_signature(signature: bytes) -> str:
    return base64.b64encode(signature).decode("ascii")
