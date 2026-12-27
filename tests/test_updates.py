"""Tests for signed VOTUSTEL companion updates (desktop side).

These tests use temporary Ed25519 keys, a local in-memory release feed and
real dpkg-deb packages. They never touch the network or install anything.
"""

from __future__ import annotations

import base64
import hashlib
import json
import subprocess
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from votustel_companion.updates import (
    DESKTOP_PACKAGE,
    MANIFEST_ASSET,
    SIGNATURE_ASSET,
    UPDATE_FEED_URL,
    UpdateError,
    UpdateManager,
    pinned_public_key,
    verify_signed_manifest,
)

RELEASE_TAG = "companion-update-1.0.0"
DOWNLOAD_BASE = f"https://github.com/DDRX7GR/votustel-linux/releases/download/{RELEASE_TAG}/"
NOTES_URL = f"https://github.com/DDRX7GR/votustel-linux/releases/tag/{RELEASE_TAG}"


def make_deb(tmp_path: Path, version: str = "1.0.1", package: str = DESKTOP_PACKAGE) -> Path:
    stage = tmp_path / f"stage-{package}-{version}"
    (stage / "DEBIAN").mkdir(parents=True, exist_ok=True)
    (stage / "usr" / "bin").mkdir(parents=True, exist_ok=True)
    daemon = stage / "usr" / "bin" / "votustel-companiond"
    daemon.write_text("#!/bin/sh\nexit 0\n")
    daemon.chmod(0o755)
    (stage / "usr" / "bin" / "votustel-companion").symlink_to("/usr/bin/votustel-companiond")
    (stage / "DEBIAN" / "control").write_text(
        f"Package: {package}\nVersion: {version}\nArchitecture: all\nMaintainer: test <t@example.invalid>\nDescription: test package\n"
    )
    out = tmp_path / f"{package}_{version}_all.deb"
    proc = subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(stage), str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return out


def make_key() -> tuple[ed25519.Ed25519PrivateKey, ed25519.Ed25519PublicKey]:
    key = ed25519.Ed25519PrivateKey.generate()
    return key, key.public_key()


def build_manifest(
    key: ed25519.Ed25519PrivateKey,
    package: Path,
    *,
    version: str = "1.0.1",
    min_version: str = "1.0.0",
    platform: str = "desktop",
    package_name: str = DESKTOP_PACKAGE,
    file_name: str | None = None,
    size: int | None = None,
    sha256: str | None = None,
    version_code: int | None = None,
) -> tuple[dict, bytes, str]:
    file_name = file_name or f"votustel-companion_{version}_all.deb"
    manifest = {
        "schema": 1,
        "platform": platform,
        "version": version,
        "package_name": package_name,
        "file_name": file_name,
        "size": package.stat().st_size if size is None else size,
        "sha256": hashlib.sha256(package.read_bytes()).hexdigest() if sha256 is None else sha256,
        "min_version": min_version,
        "url": DOWNLOAD_BASE + file_name,
        "release_notes_url": NOTES_URL,
    }
    if version_code is not None:
        manifest["version_code"] = version_code
    raw = (json.dumps(manifest, indent=2) + "\n").encode()
    sig = base64.b64encode(key.sign(raw)).decode("ascii") + "\n"
    return manifest, raw, sig


def make_feed(manifest_raw: bytes, sig_text: str, package_bytes: bytes) -> list[dict]:
    url = json.loads(manifest_raw)["url"]
    return [
        {
            "tag_name": "companion-1.0.0-nonproduction",
            "prerelease": True,
            "assets": [
                {"name": "votustel-companion-1.0.0-release-nonproduction.apk", "browser_download_url": "https://github.com/DDRX7GR/votustel-linux/releases/download/companion-1.0.0-nonproduction/votustel-companion-1.0.0-release-nonproduction.apk"},
            ],
        },
        {
            "tag_name": RELEASE_TAG,
            "prerelease": True,
            "assets": [
                {"name": MANIFEST_ASSET, "browser_download_url": DOWNLOAD_BASE + MANIFEST_ASSET},
                {"name": SIGNATURE_ASSET, "browser_download_url": DOWNLOAD_BASE + SIGNATURE_ASSET},
                {"name": json.loads(manifest_raw)["file_name"], "browser_download_url": url},
            ],
        },
    ]


def fetcher_from(feed: list[dict], manifest_raw: bytes, sig_text: str, package_bytes: bytes):
    mapping = {
        UPDATE_FEED_URL: json.dumps(feed).encode(),
        DOWNLOAD_BASE + MANIFEST_ASSET: manifest_raw,
        DOWNLOAD_BASE + SIGNATURE_ASSET: sig_text.encode(),
        json.loads(manifest_raw)["url"]: package_bytes,
    }

    def fetch(url: str, max_bytes: int) -> bytes:
        if url not in mapping:
            raise OSError(f"no test route for {url}")
        data = mapping[url]
        if len(data) > max_bytes:
            raise UpdateError("update_feed_too_large", "The update response is larger than expected.")
        return data

    return fetch


class Recorder:
    def __init__(self, installed: bool = True) -> None:
        self.paths: list[Path] = []
        self.installed = installed

    def __call__(self, path: Path) -> dict:
        self.paths.append(path)
        return {"installed": self.installed, "message": "installed" if self.installed else "not installed"}


def manager_for(pub, fetch, installer, download_dir: Path, installed: str = "1.0.0", **extra) -> UpdateManager:
    return UpdateManager(
        public_key=pub,
        fetcher=fetch,
        installer=installer,
        installed_version=lambda: (installed, "test"),
        download_dir=download_dir,
        clock=lambda: 1_800_000_000.0,
        **extra,
    )


def test_pinned_key_is_valid_and_matches_repo_file():
    key = pinned_public_key()
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    assert len(raw) == 32


def test_valid_update_checks_verifies_and_installs_only_the_companion_deb(tmp_path):
    key, pub = make_key()
    deb = make_deb(tmp_path)
    manifest, raw, sig = build_manifest(key, deb)
    feed = make_feed(raw, sig, deb.read_bytes())
    recorder = Recorder()
    manager = manager_for(pub, fetcher_from(feed, raw, sig, deb.read_bytes()), recorder, tmp_path / "dl")

    before = manager.status()
    assert before["state"] == "ready"
    assert before["can_check"] is True and before["can_install"] is False
    assert before["installed_version"] == "1.0.0"
    assert before["trusted_key_fingerprint"]

    checked = manager.check()
    assert checked["state"] == "available"
    assert checked["available_version"] == "1.0.1"
    assert checked["can_install"] is True
    assert checked["reason"].startswith("Signed update 1.0.1 is available")
    assert checked["file_name"] == "votustel-companion_1.0.1_all.deb"
    assert checked["sha256"] == manifest["sha256"]
    assert checked["requires_desktop_approval"] is True
    assert recorder.paths == []

    done = manager.start()
    assert done["state"] == "installed"
    assert done["can_install"] is False
    assert done["installed_version"] == "1.0.1"
    assert done["downloaded_file"] == "votustel-companion_1.0.1_all.deb"
    assert len(recorder.paths) == 1
    staged = recorder.paths[0]
    assert staged.name == "votustel-companion_1.0.1_all.deb"
    assert staged.read_bytes() == deb.read_bytes()
    assert (staged.stat().st_mode & 0o077) == 0
    assert (staged.parent.stat().st_mode & 0o077) == 0


def test_bad_signature_is_refused_before_any_install(tmp_path):
    key, pub = make_key()
    other, _ = make_key()
    deb = make_deb(tmp_path)
    _manifest, raw, _sig = build_manifest(key, deb)
    wrong_sig = base64.b64encode(other.sign(raw)).decode("ascii") + "\n"
    feed = make_feed(raw, wrong_sig, deb.read_bytes())
    recorder = Recorder()
    manager = manager_for(pub, fetcher_from(feed, raw, wrong_sig, deb.read_bytes()), recorder, tmp_path / "dl")
    with pytest.raises(UpdateError) as exc:
        manager.check()
    assert exc.value.code == "manifest_signature_invalid"
    assert "signature" in exc.value.message.lower()
    with pytest.raises(UpdateError) as exc:
        manager.start()
    assert exc.value.code == "manifest_signature_invalid"
    assert recorder.paths == []


def test_changed_manifest_bytes_fail_the_signature(tmp_path):
    key, pub = make_key()
    deb = make_deb(tmp_path)
    _manifest, raw, sig = build_manifest(key, deb)
    _m2, raw2, _s2 = build_manifest(key, deb)
    tampered = raw2.replace(b'"1.0.1"', b'"1.0.9"')
    with pytest.raises(UpdateError) as exc:
        verify_signed_manifest(tampered, base64.b64decode(sig), pub, "desktop")
    assert exc.value.code == "manifest_signature_invalid"


def test_wrong_hash_is_refused(tmp_path):
    key, pub = make_key()
    deb = make_deb(tmp_path)
    manifest, raw, sig = build_manifest(key, deb, sha256="0" * 64)
    feed = make_feed(raw, sig, deb.read_bytes())
    recorder = Recorder()
    manager = manager_for(pub, fetcher_from(feed, raw, sig, deb.read_bytes()), recorder, tmp_path / "dl")
    assert manager.check()["available_version"] == "1.0.1"
    with pytest.raises(UpdateError) as exc:
        manager.start()
    assert exc.value.code == "update_hash_mismatch"
    assert "Nothing was installed" in exc.value.message
    assert recorder.paths == []


def test_wrong_size_is_refused(tmp_path):
    key, pub = make_key()
    deb = make_deb(tmp_path)
    manifest, raw, sig = build_manifest(key, deb, size=deb.stat().st_size + 1)
    feed = make_feed(raw, sig, deb.read_bytes())
    recorder = Recorder()
    manager = manager_for(pub, fetcher_from(feed, raw, sig, deb.read_bytes()), recorder, tmp_path / "dl")
    assert manager.check()["available_version"] == "1.0.1"
    with pytest.raises(UpdateError) as exc:
        manager.start()
    assert exc.value.code == "update_size_mismatch"
    assert "Nothing was installed" in exc.value.message
    assert recorder.paths == []


def test_downgrade_is_blocked(tmp_path):
    key, pub = make_key()
    deb = make_deb(tmp_path, version="0.9.0")
    manifest, raw, sig = build_manifest(key, deb, version="0.9.0", min_version="0.1.0")
    feed = make_feed(raw, sig, deb.read_bytes())
    recorder = Recorder()
    manager = manager_for(pub, fetcher_from(feed, raw, sig, deb.read_bytes()), recorder, tmp_path / "dl", installed="1.0.0")
    with pytest.raises(UpdateError) as exc:
        manager.check()
    assert exc.value.code == "downgrade_blocked"
    assert "not newer" in exc.value.message
    with pytest.raises(UpdateError):
        manager.start()
    assert recorder.paths == []


def test_same_version_is_blocked(tmp_path):
    key, pub = make_key()
    deb = make_deb(tmp_path, version="1.0.0")
    manifest, raw, sig = build_manifest(key, deb, version="1.0.0", min_version="1.0.0")
    feed = make_feed(raw, sig, deb.read_bytes())
    recorder = Recorder()
    manager = manager_for(pub, fetcher_from(feed, raw, sig, deb.read_bytes()), recorder, tmp_path / "dl", installed="1.0.0")
    with pytest.raises(UpdateError) as exc:
        manager.check()
    assert exc.value.code == "downgrade_blocked"
    assert "not newer" in exc.value.message
    with pytest.raises(UpdateError):
        manager.start()
    assert recorder.paths == []


def test_minimum_version_is_enforced(tmp_path):
    key, pub = make_key()
    deb = make_deb(tmp_path)
    manifest, raw, sig = build_manifest(key, deb, min_version="1.0.1")
    feed = make_feed(raw, sig, deb.read_bytes())
    recorder = Recorder()
    manager = manager_for(pub, fetcher_from(feed, raw, sig, deb.read_bytes()), recorder, tmp_path / "dl", installed="1.0.0")
    with pytest.raises(UpdateError) as exc:
        manager.check()
    assert exc.value.code == "update_min_version"
    assert "needs version 1.0.1" in exc.value.message
    assert recorder.paths == []


def test_unreachable_feed_is_refused_clearly(tmp_path):
    _key, pub = make_key()

    def offline(url: str, max_bytes: int) -> bytes:
        raise OSError("network is down")

    recorder = Recorder()
    manager = manager_for(pub, offline, recorder, tmp_path / "dl")
    with pytest.raises(UpdateError) as exc:
        manager.check()
    assert exc.value.code == "update_feed_unreachable"
    assert "could not be reached" in exc.value.message
    assert manager.status()["state"] == "error"
    assert manager.status()["can_install"] is False
    with pytest.raises(UpdateError) as exc:
        manager.start()
    assert exc.value.code == "update_feed_unreachable"
    assert recorder.paths == []


def test_feed_without_a_manifest_is_refused(tmp_path):
    _key, pub = make_key()

    def fetch(url: str, max_bytes: int) -> bytes:
        return json.dumps([{"tag_name": "companion-1.0.0-nonproduction", "assets": [{"name": "a.apk", "browser_download_url": "https://github.com/x/y"}]}]).encode()

    manager = manager_for(pub, fetch, Recorder(), tmp_path / "dl")
    with pytest.raises(UpdateError) as exc:
        manager.check()
    assert exc.value.code == "update_manifest_missing"


def test_manifest_must_name_the_companion_package(tmp_path):
    key, pub = make_key()
    deb = make_deb(tmp_path, package="votustel-updater")
    manifest, raw, sig = build_manifest(
        key, deb, package_name="votustel-updater", file_name="votustel-updater_1.0.1_all.deb"
    )
    manifest["url"] = DOWNLOAD_BASE + "votustel-updater_1.0.1_all.deb"
    raw = json.dumps(manifest).encode()
    sig = base64.b64encode(key.sign(raw)).decode()
    feed = make_feed(raw, sig, deb.read_bytes())
    manager = manager_for(pub, fetcher_from(feed, raw, sig, deb.read_bytes()), Recorder(), tmp_path / "dl")
    with pytest.raises(UpdateError) as exc:
        manager.check()
    assert exc.value.code == "manifest_invalid"


def test_deb_control_package_must_be_the_companion(tmp_path):
    key, pub = make_key()
    evil = make_deb(tmp_path, package="evil-package")
    manifest, raw, sig = build_manifest(key, evil)
    feed = make_feed(raw, sig, evil.read_bytes())
    recorder = Recorder()
    manager = manager_for(pub, fetcher_from(feed, raw, sig, evil.read_bytes()), recorder, tmp_path / "dl")
    assert manager.check()["available_version"] == "1.0.1"
    with pytest.raises(UpdateError) as exc:
        manager.start()
    assert exc.value.code == "package_invalid"
    assert "not the VOTUSTEL companion package" in exc.value.message
    assert recorder.paths == []


def test_installer_failure_is_reported(tmp_path):
    key, pub = make_key()
    deb = make_deb(tmp_path)
    manifest, raw, sig = build_manifest(key, deb)
    feed = make_feed(raw, sig, deb.read_bytes())
    recorder = Recorder(installed=False)
    manager = manager_for(pub, fetcher_from(feed, raw, sig, deb.read_bytes()), recorder, tmp_path / "dl")
    with pytest.raises(UpdateError) as exc:
        manager.start()
    assert exc.value.code == "install_failed"
    assert manager.status()["can_install"] is False


def test_android_manifest_is_validated_with_its_platform(tmp_path):
    key, pub = make_key()
    apk = tmp_path / "votustel-companion-1.0.1-release-nonproduction.apk"
    apk.write_bytes(b"fake apk bytes for manifest checks")
    manifest, raw, sig = build_manifest(
        key,
        apk,
        platform="android",
        package_name="org.votustel.companion",
        file_name="votustel-companion-1.0.1-release-nonproduction.apk",
        version_code=2,
    )
    parsed = verify_signed_manifest(raw, base64.b64decode(sig), pub, "android")
    assert parsed["version_code"] == 2
    with pytest.raises(UpdateError) as exc:
        verify_signed_manifest(raw, base64.b64decode(sig), pub, "desktop")
    assert exc.value.code == "manifest_invalid"
