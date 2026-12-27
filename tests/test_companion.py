"""Tests for the VOTUSTEL Mobile Companion desktop service.

These tests exercise real cryptography, TLS, API behaviour and the encrypted
Bluetooth framing over local sockets. They do NOT test Bluetooth hardware,
BlueZ registration, mDNS or real phones.
"""

from __future__ import annotations

import hashlib
import json
import socket
import ssl
import threading
import time
import urllib.request
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from votustel_companion.admin import AdminServer, admin_request
from votustel_companion.bluetooth_server import (
    DESKTOP_TO_PHONE,
    PHONE_TO_DESKTOP,
    recv_frame,
    send_frame,
    serve_bt_stream,
)
from votustel_companion.crypto import (
    CryptoError,
    b64d,
    b64e,
    decrypt_frame,
    derive_bt_key,
    derive_channel_binding,
    ecdh_shared,
    encrypt_frame,
    generate_ec_private_pem,
    load_public_key,
    pairing_code,
    pairing_transcript,
    public_b64_from_private_pem,
)
from votustel_companion.lan_server import LanServer, is_private_ipv4
from votustel_companion.service import CompanionService
from votustel_companion.settings import SettingsError
from votustel_companion.store import CompanionStore
from votustel_companion.updates import (
    UpdateError,
    UpdateManager,
    pinned_public_key,
    verify_package_file,
    verify_signed_manifest,
)


class Phone:
    def __init__(self, device_id: str = "phone-test-0001", name: str = "Test Phone") -> None:
        self.device_id = device_id
        self.name = name
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.pub = b64e(
            self.key.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            )
        )

    def sign(self, message: bytes) -> str:
        return b64e(self.key.sign(message, ec.ECDSA(__import__("cryptography.hazmat.primitives.hashes", fromlist=["SHA256"]).SHA256())))


class FakeSettings:
    def __init__(self) -> None:
        self.values = {
            ("org.gnome.desktop.interface", "color-scheme"): "'default'",
            ("org.gnome.desktop.interface", "clock-show-seconds"): "false",
            ("org.gnome.desktop.interface", "enable-animations"): "true",
            ("org.gnome.desktop.interface", "text-scaling-factor"): "1.0",
            ("org.gnome.desktop.notifications", "show-banners"): "true",
            ("org.gnome.desktop.screensaver", "lock-enabled"): "true",
            ("org.gnome.desktop.session", "idle-delay"): "uint32 300",
        }
        self.ignore = False

    def get(self, schema: str, key: str) -> str:
        return self.values[(schema, key)]

    def set(self, schema: str, key: str, value: str) -> None:
        if not self.ignore:
            if key == "idle-delay":
                value = "uint32 " + value
            self.values[(schema, key)] = value


@pytest.fixture
def env(tmp_path):
    store = CompanionStore(tmp_path / "state")
    backend = FakeSettings()
    service = CompanionService(
        store=store,
        settings_backend=backend,
        update_manager=UpdateManager(public_key=ed25519.Ed25519PrivateKey.generate().public_key()),
    )
    phone = Phone()
    return service, phone, backend, store


def pair_wifi(service, phone, approve=True):
    service.open_pairing()
    status, start = service.handle(
        "POST", "/v1/pair/start",
        {
            "device_id": phone.device_id,
            "device_name": phone.name,
            "device_pub": phone.pub,
            "client_nonce": b64e(b"n" * 16),
            "channel_binding": service.store.cert_fingerprint,
        },
        transport="wifi",
    )
    assert status == 200, start
    assert start["transcript"]["channel_binding"] == service.store.cert_fingerprint
    code = pairing_code(pairing_transcript(start["transcript"]))
    confirm = {
        "pairing_id": start["pairing_id"],
        "device_id": phone.device_id,
        "transcript_hash": hashlib.sha256(pairing_transcript(start["transcript"])).hexdigest(),
        "code": code,
    }
    # The hash in the protocol is base64, not hex.
    from votustel_companion.crypto import sha256_b64

    th = sha256_b64(pairing_transcript(start["transcript"]))
    confirm["transcript_hash"] = th
    confirm["signature"] = phone.sign(b"VOTUSTEL-PAIR-CONFIRM-V1|" + th.encode())
    status, first = service.handle("POST", "/v1/pair/confirm", confirm)
    assert status == 202
    if approve:
        service.approve_pairing(start["pairing_id"], True)
        status, second = service.handle("POST", "/v1/pair/confirm", confirm)
        assert status == 200, second
        assert second["status"] == "paired"
        return second["token"], code, start
    return None, code, start


def login(service, phone, transport="wifi"):
    status, challenge = service.handle("POST", "/v1/auth/challenge", {"device_id": phone.device_id}, transport=transport)
    assert status == 200, challenge
    message = f"VOTUSTEL-AUTH-V1|{transport}|{phone.device_id}|{challenge['nonce']}".encode()
    status, verified = service.handle(
        "POST", "/v1/auth/verify",
        {"device_id": phone.device_id, "nonce": challenge["nonce"], "signature": phone.sign(message)},
        transport=transport,
    )
    assert status == 200, verified
    return verified["token"]


def test_store_is_private_and_identity_is_stable(tmp_path):
    store = CompanionStore(tmp_path / "state")
    assert (store.identity_path.stat().st_mode & 0o077) == 0
    assert (store.tls_key_path.stat().st_mode & 0o077) == 0
    assert store.cert_fingerprint == CompanionStore(tmp_path / "state").cert_fingerprint
    assert "PRIVATE KEY" not in json.dumps(store.info())
    assert store.info()["cert_fingerprint"] == store.cert_fingerprint


def test_pairing_code_is_deterministic_and_short():
    fields = {"a": 1, "b": "x"}
    code = pairing_code(pairing_transcript(fields))
    assert code.isdigit() and len(code) == 6
    assert code == pairing_code(pairing_transcript({"b": "x", "a": 1}))
    assert code != pairing_code(pairing_transcript({"a": 2, "b": "x"}))


def test_wifi_pairing_requires_open_window_and_correct_tls_binding(env):
    service, phone, _, _ = env
    body = {"device_id": phone.device_id, "device_name": phone.name, "device_pub": phone.pub, "client_nonce": b64e(b"n" * 16), "channel_binding": service.store.cert_fingerprint}
    status, payload = service.handle("POST", "/v1/pair/start", body, transport="wifi")
    assert status == 403 and payload["error"]["code"] == "pairing_closed"
    service.open_pairing()
    status, payload = service.handle("POST", "/v1/pair/start", {**body, "channel_binding": "0" * 64}, transport="wifi")
    assert status == 400 and payload["error"]["code"] == "channel_binding_mismatch"
    status, payload = service.handle("POST", "/v1/pair/start", {**body, "device_pub": "AAAA"}, transport="wifi")
    assert status == 400 and payload["error"]["code"] == "invalid_public_key"


def test_full_wifi_pairing_login_and_revocation(env):
    service, phone, _, store = env
    token, code, _start = pair_wifi(service, phone)
    assert len(code) == 6
    assert token and len(store.list_devices()) == 1
    assert token not in store.state_path.read_text()
    token2 = login(service, phone)
    status, info = service.handle("GET", "/v1/system/info", token=token2)
    assert status == 200 and info["system"]["hostname"]
    assert info["system"]["connection"]["method"] == "wifi"
    status, denied = service.handle("GET", "/v1/system/info", token="not-a-token")
    assert status == 401
    assert store.revoke_device(phone.device_id) is True
    assert service.handle("GET", "/v1/system/info", token=token2)[0] == 401
    assert service.handle("POST", "/v1/auth/challenge", {"device_id": phone.device_id}, transport="wifi")[0] == 403


def test_wrong_pairing_signature_is_rejected_and_code_mismatch_detected(env):
    service, phone, _, _ = env
    service.open_pairing()
    status, start = service.handle("POST", "/v1/pair/start", {"device_id": phone.device_id, "device_name": phone.name, "device_pub": phone.pub, "client_nonce": b64e(b"n" * 16), "channel_binding": service.store.cert_fingerprint})
    th = service.pairing_pending()
    assert th == []  # desktop is not asked until the phone confirms
    wrong_body = {"pairing_id": start["pairing_id"], "device_id": phone.device_id, "transcript_hash": "bad", "signature": "AAAA"}
    assert service.handle("POST", "/v1/pair/confirm", wrong_body)[0] == 400
    from votustel_companion.crypto import sha256_b64

    good_hash = sha256_b64(pairing_transcript(start["transcript"]))
    other = Phone("phone-other-01")
    bad_sig = other.sign(b"VOTUSTEL-PAIR-CONFIRM-V1|" + good_hash.encode())
    status, payload = service.handle("POST", "/v1/pair/confirm", {"pairing_id": start["pairing_id"], "device_id": phone.device_id, "transcript_hash": good_hash, "signature": bad_sig})
    assert status == 403 and payload["error"]["code"] == "bad_signature"


def test_pairing_rejection_and_duplicate_device(env):
    service, phone, _, _ = env
    token, _, _ = pair_wifi(service, phone)
    assert token
    service.open_pairing()
    status, payload = service.handle("POST", "/v1/pair/start", {"device_id": phone.device_id, "device_name": phone.name, "device_pub": phone.pub, "client_nonce": b64e(b"n" * 16), "channel_binding": service.store.cert_fingerprint})
    assert status == 409 and payload["error"]["code"] == "already_paired"
    # A different phone can be rejected by the desktop.
    other = Phone("phone-other-02")
    status, start = service.handle("POST", "/v1/pair/start", {"device_id": other.device_id, "device_name": other.name, "device_pub": other.pub, "client_nonce": b64e(b"n" * 16), "channel_binding": service.store.cert_fingerprint})
    assert status == 200
    service.approve_pairing(start["pairing_id"], False)
    assert service.store.device(other.device_id) is None


def test_login_is_bound_to_transport_and_device(env):
    service, phone, _, _ = env
    pair_wifi(service, phone)
    status, challenge = service.handle("POST", "/v1/auth/challenge", {"device_id": phone.device_id}, transport="wifi")
    nonce = challenge["nonce"]
    # A signature over the Bluetooth context must not work on Wi-Fi.
    message = f"VOTUSTEL-AUTH-V1|bluetooth|{phone.device_id}|{nonce}".encode()
    status, payload = service.handle("POST", "/v1/auth/verify", {"device_id": phone.device_id, "nonce": nonce, "signature": phone.sign(message)}, transport="wifi")
    assert status == 403 and payload["error"]["code"] == "device_not_authorised"
    # Replaying a consumed challenge fails.
    token = login(service, phone)
    status, payload = service.handle("POST", "/v1/auth/verify", {"device_id": phone.device_id, "nonce": nonce, "signature": phone.sign(f"VOTUSTEL-AUTH-V1|wifi|{phone.device_id}|{nonce}".encode())}, transport="wifi")
    assert status == 403
    assert token


def test_token_expiry_and_unknown_device(env):
    service, phone, _, store = env
    pair_wifi(service, phone)
    token = login(service, phone)
    for meta in store._state["tokens"].values():
        meta["expires_at"] = int(time.time()) - 1
    assert service.handle("GET", "/v1/messages", token=token)[0] == 401
    assert service.handle("POST", "/v1/auth/challenge", {"device_id": "phone-unknown"}, transport="wifi")[0] == 403


def test_system_info_reports_real_values_and_quality(env):
    service, phone, _, _ = env
    token = pair_wifi(service, phone)[0]
    status, payload = service.handle("GET", "/v1/system/info", token=token, query={"rssi_dbm": "-60", "link_speed_mbps": "433"})
    system = payload["system"]
    assert status == 200
    assert system["version"]
    assert system["memory"]["total_bytes"] is None or system["memory"]["total_bytes"] > 0
    assert system["storage"]["total_bytes"] is None or system["storage"]["total_bytes"] > 0
    assert system["connection"] == {"method": "wifi", "level": "good", "rssi_dbm": -60, "link_speed_mbps": 433}
    status, payload = service.handle("GET", "/v1/system/info", token=token)
    assert payload["system"]["connection"]["level"] == "unknown"


def test_settings_allowlist_and_applied_readback(env):
    service, phone, backend, _ = env
    token = pair_wifi(service, phone)[0]
    status, listing = service.handle("GET", "/v1/settings", token=token)
    assert status == 200 and len(listing["settings"]) == 7
    assert any(item["key"] == "lock-enabled" and item["sensitive"] for item in listing["settings"])
    # Unlisted key and missing confirmation are rejected.
    assert service.handle("POST", "/v1/settings/propose", {"key": "exec", "value": "rm -rf /", "confirmed": True}, token=token)[0] == 400
    assert service.handle("POST", "/v1/settings/propose", {"key": "clock-show-seconds", "value": True}, token=token)[0] == 400
    status, applied = service.handle("POST", "/v1/settings/propose", {"key": "clock-show-seconds", "value": True, "confirmed": True}, token=token)
    assert status == 200 and applied["status"] == "applied" and applied["result"]["applied"] is True
    assert backend.values[("org.gnome.desktop.interface", "clock-show-seconds")] == "true"
    status, applied = service.handle("POST", "/v1/settings/propose", {"key": "color-scheme", "value": "prefer-dark", "confirmed": True}, token=token)
    assert applied["result"]["current"] == "prefer-dark"
    # Invalid values never reach the backend.
    assert service.handle("POST", "/v1/settings/propose", {"key": "idle-delay", "value": 5, "confirmed": True}, token=token)[0] == 400
    backend.ignore = True
    status, applied = service.handle("POST", "/v1/settings/propose", {"key": "enable-animations", "value": False, "confirmed": True}, token=token)
    assert status == 200 and applied["status"] == "not_applied" and applied["result"]["applied"] is False


def test_sensitive_setting_needs_desktop_approval(env):
    service, phone, backend, _ = env
    token = pair_wifi(service, phone)[0]
    status, pending = service.handle("POST", "/v1/settings/propose", {"key": "lock-enabled", "value": False, "confirmed": True}, token=token)
    assert status == 202 and pending["status"] == "pending_desktop_approval"
    assert backend.values[("org.gnome.desktop.screensaver", "lock-enabled")] == "true"
    status, change = service.handle("GET", f"/v1/settings/changes/{pending['change_id']}", token=token)
    assert change["status"] == "pending_desktop_approval" and change["applied"] is False
    assert len(service.pending_changes()) == 1
    assert service.approve_change(pending["change_id"], True)["status"] == "applied"
    status, change = service.handle("GET", f"/v1/settings/changes/{pending['change_id']}", token=token)
    assert change["status"] == "applied" and change["applied"] is True
    assert backend.values[("org.gnome.desktop.screensaver", "lock-enabled")] == "false"
    # Desktop rejection leaves the setting unchanged and reports it honestly.
    status, pending = service.handle("POST", "/v1/settings/propose", {"key": "show-banners", "value": False, "confirmed": True}, token=token)
    assert service.approve_change(pending["change_id"], False)["status"] == "rejected_on_desktop"
    status, change = service.handle("GET", f"/v1/settings/changes/{pending['change_id']}", token=token)
    assert change["applied"] is False and change["status"] == "rejected_on_desktop"
    assert backend.values[("org.gnome.desktop.notifications", "show-banners")] == "true"


def test_update_status_is_enabled_and_check_fails_closed_offline(env):
    service, phone, _, _ = env

    def offline(url: str, max_bytes: int) -> bytes:
        raise OSError("network is down")

    service.updates = UpdateManager(public_key=pinned_public_key(), fetcher=offline)
    token = pair_wifi(service, phone)[0]
    status, payload = service.handle("GET", "/v1/updates/status", token=token)
    updates = payload["updates"]
    assert status == 200
    assert updates["state"] == "ready"
    assert updates["can_check"] is True and updates["can_install"] is False
    assert "feed" in updates["reason"].lower()
    assert updates["trusted_key_fingerprint"]
    assert updates["installed_version"]
    status, payload = service.handle("POST", "/v1/updates/check", token=token)
    assert status == 409 and payload["error"]["code"] == "update_feed_unreachable"
    assert "could not be reached" in payload["error"]["message"]
    status, payload = service.handle("POST", "/v1/updates/start", token=token)
    assert status == 409 and payload["error"]["code"] == "update_feed_unreachable"


def test_update_requires_wifi_for_check_and_install(env):
    service, phone, _, _ = env
    token = pair_wifi(service, phone)[0]
    status, payload = service.handle("POST", "/v1/updates/check", token=token, transport="bluetooth")
    assert status == 403 and payload["error"]["code"] == "wifi_required"
    status, payload = service.handle("POST", "/v1/updates/start", token=token, transport="bluetooth")
    assert status == 403 and payload["error"]["code"] == "wifi_required"


def test_update_manifest_signature_hash_and_downgrade_checks(tmp_path):
    key = ed25519.Ed25519PrivateKey.generate()
    public = key.public_key()
    package = tmp_path / "votustel-companion_1.0.1_all.deb"
    package.write_bytes(b"test package bytes")
    manifest = {
        "schema": 1,
        "platform": "desktop",
        "version": "1.0.1",
        "package_name": "votustel-companion",
        "file_name": "votustel-companion_1.0.1_all.deb",
        "size": package.stat().st_size,
        "sha256": hashlib.sha256(package.read_bytes()).hexdigest(),
        "min_version": "1.0.0",
        "url": "https://github.com/DDRX7GR/votustel-linux/releases/download/companion-update-1.0.0/votustel-companion_1.0.1_all.deb",
        "release_notes_url": "https://github.com/DDRX7GR/votustel-linux/releases/tag/companion-update-1.0.0",
    }
    raw = json.dumps(manifest, separators=(",", ":")).encode()
    signature = key.sign(raw)
    assert verify_signed_manifest(raw, signature, public)["version"] == "1.0.1"
    with pytest.raises(UpdateError) as exc:
        verify_signed_manifest(raw + b" ", signature, public)
    assert exc.value.code == "manifest_signature_invalid"
    other = ed25519.Ed25519PrivateKey.generate()
    with pytest.raises(UpdateError):
        verify_signed_manifest(raw, other.sign(raw), public)
    verify_package_file(package, manifest, "1.0.0")
    with pytest.raises(UpdateError) as exc:
        verify_package_file(package, manifest, "1.0.1")
    assert exc.value.code == "downgrade_blocked"
    package.write_bytes(b"tampered")
    with pytest.raises(UpdateError) as exc:
        verify_package_file(package, manifest, "1.0.0")
    assert exc.value.code == "update_size_mismatch"
    bad_pkg = {**manifest, "package_name": "votustel-updater"}
    bad_raw = json.dumps(bad_pkg).encode()
    with pytest.raises(UpdateError) as exc:
        verify_signed_manifest(bad_raw, key.sign(bad_raw), public)
    assert exc.value.code == "manifest_invalid"
    bad_url = {**manifest, "url": "http://example.invalid/a.deb"}
    bad_raw = json.dumps(bad_url).encode()
    with pytest.raises(UpdateError):
        verify_signed_manifest(bad_raw, key.sign(bad_raw), public)


def test_messages_and_long_poll_events(env):
    service, phone, _, _ = env
    token = pair_wifi(service, phone)[0]
    after = service.store.event_seq
    result = {}

    def wait():
        result["value"] = service.handle("GET", "/v1/events", token=token, query={"after": str(after), "wait": "3"})[1]

    thread = threading.Thread(target=wait)
    thread.start()
    time.sleep(0.1)
    message = service.post_desktop_message("Line one is working. Probably.")
    thread.join(timeout=5)
    assert result["value"]["events"][-1]["type"] == "message"
    assert result["value"]["events"][-1]["data"]["text"] == message["text"]
    status, payload = service.handle("GET", "/v1/messages", token=token)
    assert status == 200 and payload["messages"][-1]["id"] == message["id"]
    with pytest.raises(Exception):
        service.post_desktop_message("   ")
    # Phone cannot send desktop popups.
    assert service.handle("POST", "/v1/messages", {"text": "hi"}, token=token)[0] == 405


def test_devices_endpoint_and_self_unpair(env):
    service, phone, _, _ = env
    token = pair_wifi(service, phone)[0]
    status, payload = service.handle("GET", "/v1/devices", token=token)
    assert status == 200 and payload["this_device_id"] == phone.device_id and len(payload["devices"]) == 1
    status, payload = service.handle("DELETE", "/v1/devices/self", token=token)
    assert status == 200 and payload["revoked"] == phone.device_id
    assert service.handle("GET", "/v1/devices", token=token)[0] == 401


def test_https_transport_with_pinned_certificate_and_api(env):
    service, phone, _, _ = env
    token = pair_wifi(service, phone)[0]
    lan = LanServer(service, addresses=["127.0.0.1"], port=0, mdns=False)
    lan.start()
    try:
        port = lan.servers[0].server_address[1]
        import http.client

        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        conn = http.client.HTTPSConnection("127.0.0.1", port, context=context, timeout=5)
        conn.connect()
        peer = conn.sock.getpeercert(binary_form=True)
        assert hashlib.sha256(peer).hexdigest() == service.store.cert_fingerprint
        conn.request("GET", "/v1/info")
        info = json.loads(conn.getresponse().read())
        conn.close()
        assert info["cert_fingerprint"] == service.store.cert_fingerprint
        assert info["pairing_open"] is False
        request = urllib.request.Request(
            f"https://127.0.0.1:{port}/v1/system/info",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(request, context=context, timeout=5) as response:
            data = json.loads(response.read())
        assert data["ok"] and data["system"]["connection"]["method"] == "wifi"
        # No token gets a clear 401 from the real TLS listener.
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"https://127.0.0.1:{port}/v1/messages", context=context, timeout=5)
        assert exc.value.code == 401
    finally:
        lan.stop()


def test_lan_refuses_public_bind_address():
    assert is_private_ipv4("192.168.1.20") and is_private_ipv4("10.0.0.5")
    assert not is_private_ipv4("8.8.8.8") and not is_private_ipv4("2001:4860:4860::8888")
    with pytest.raises(ValueError):
        LanServer(type("S", (), {"store": CompanionStore.__new__(CompanionStore)})(), addresses=["8.8.8.8"], port=0, mdns=False)


def test_bluetooth_encrypted_channel_pairing_login_and_wifi_only_guard(env):
    service, phone, _, _ = env
    service.open_pairing()
    server_conn, client_conn = socket.socketpair()
    server_file = server_conn.makefile("rwb")
    client_file = client_conn.makefile("rwb")
    def _serve():
        try:
            serve_bt_stream(service, server_file)
        finally:
            server_file.close()
            server_conn.close()

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()
    try:
        client_ephemeral = ec.generate_private_key(ec.SECP256R1())
        client_eph_pub = b64e(client_ephemeral.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo))
        client_nonce = b"c" * 16
        send_frame(client_file, {"type": "hello", "version": 1, "device_id": phone.device_id, "device_pub": phone.pub, "ephemeral_pub": client_eph_pub, "nonce": b64e(client_nonce)})
        hello = recv_frame(client_file)
        assert hello["desktop_id"] == service.store.desktop_id
        assert hello["desktop_pubkey"] == service.store.public_b64
        server_eph_pub = hello["ephemeral_pub"]
        server_nonce = b64d(hello["nonce"])
        server_pub_key = load_public_key(server_eph_pub)
        shared = client_ephemeral.exchange(ec.ECDH(), server_pub_key)
        key = derive_bt_key(shared, client_nonce, server_nonce)
        binding = derive_channel_binding(key)

        def rpc(request_id, method, path, body=None, token=None):
            request = {"id": request_id, "method": method, "path": path, "body": body or {}, "token": token}
            send_frame(client_file, encrypt_frame(key, json.dumps(request).encode(), PHONE_TO_DESKTOP))
            reply_wire = recv_frame(client_file)
            reply = json.loads(decrypt_frame(key, reply_wire, DESKTOP_TO_PHONE).decode())
            assert reply["id"] == request_id
            return reply["status"], reply["body"]

        status, start = rpc(1, "POST", "/v1/pair/start", {"device_id": phone.device_id, "device_name": phone.name, "device_pub": phone.pub, "client_nonce": b64e(client_nonce)})
        assert status == 200, start
        assert start["transcript"]["channel_binding"] == binding.lower()
        from votustel_companion.crypto import sha256_b64

        th = sha256_b64(pairing_transcript(start["transcript"]))
        confirm = {"pairing_id": start["pairing_id"], "device_id": phone.device_id, "transcript_hash": th, "signature": phone.sign(b"VOTUSTEL-PAIR-CONFIRM-V1|" + th.encode())}
        status, first = rpc(2, "POST", "/v1/pair/confirm", confirm)
        assert status == 202
        pending = service.pairing_pending()
        assert pending[0]["code"] == pairing_code(pairing_transcript(start["transcript"]))
        service.approve_pairing(start["pairing_id"], True)
        status, done = rpc(3, "POST", "/v1/pair/confirm", confirm)
        assert status == 200 and done["status"] == "paired"
        token = done["token"]
        status, info = rpc(4, "GET", "/v1/system/info", token=token)
        assert status == 200 and info["system"]["connection"]["method"] == "bluetooth"
        status, off = rpc(5, "POST", "/v1/updates/start", token=token)
        assert status == 403 and off["error"]["code"] == "wifi_required"

        # A changed ciphertext must be rejected without a reply.
        tampered = encrypt_frame(key, b'{"id":9,"method":"GET","path":"/v1/system/info"}', PHONE_TO_DESKTOP)
        tampered["c"] = b64e(bytes([b64d(tampered["c"])[0] ^ 1]) + b64d(tampered["c"])[1:])
        send_frame(client_file, tampered)
        client_conn.settimeout(2)
        assert client_conn.recv(16) == b""
    finally:
        try:
            client_file.close()
        except OSError:
            pass
        client_conn.close()
        thread.join(timeout=3)


def test_admin_socket_is_private_and_controls_service(env, tmp_path):
    service, phone, _, _ = env
    path = tmp_path / "admin.sock"
    admin = AdminServer(service, path)
    admin.start()
    try:
        assert (path.stat().st_mode & 0o077) == 0
        assert admin_request({"cmd": "status"}, path)["ok"] is True
        assert admin_request({"cmd": "pairing_open", "seconds": 60}, path)["ok"] is True
        assert admin_request({"cmd": "status"}, path)["pairing_open"] is True
        data = admin_request({"cmd": "message", "text": "Hello from the desktop"}, path)
        assert data["message"]["text"] == "Hello from the desktop"
        assert admin_request({"cmd": "pairing_close"}, path)["ok"] is True
    finally:
        admin.stop()


def test_public_info_endpoint_has_disclaimer(env):
    service, _, _, _ = env
    status, info = service.handle("GET", "/v1/info")
    assert status == 200
    assert info["disclaimer"] == "SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra"
    assert "token" not in info and "private" not in json.dumps(info).lower()
