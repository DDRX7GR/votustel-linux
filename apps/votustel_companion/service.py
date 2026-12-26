"""Shared authenticated API for both companion transports."""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any, Callable

from votustel_core.identity import DISPLAY_VERSION

from . import DEFAULT_PORT, DISCLAIMER, PROTOCOL_VERSION, SERVICE_NAME
from .crypto import (
    CryptoError,
    b64d,
    load_public_key,
    pairing_code,
    pairing_transcript,
    random_nonce,
    sha256_b64,
    verify_signature,
)
from .settings import SettingsError, apply_setting, read_settings, validate_setting
from .store import CompanionStore
from .systeminfo import collect_system_info
from .updates import UpdateError, UpdateManager


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _error(status: int, code: str, message: str) -> tuple[int, dict[str, Any]]:
    return status, {"ok": False, "error": {"code": code, "message": message}}


class CompanionService:
    PAIRING_WINDOW = 180
    TOKEN_TTL = 3600
    CHALLENGE_TTL = 90

    def __init__(
        self,
        store: CompanionStore | None = None,
        settings_backend: Any = None,
        update_manager: UpdateManager | None = None,
        notifier: Callable[[str, str], None] | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.store = store or CompanionStore()
        self.settings_backend = settings_backend
        if self.settings_backend is None:
            from .settings import GioBackend

            self.settings_backend = GioBackend()
        self.updates = update_manager or UpdateManager()
        self.notifier = notifier or (lambda _title, _text: None)
        self.clock = clock
        self.lock = threading.RLock()
        self.cond = threading.Condition(self.lock)
        self.pairing_until = 0.0
        self.pairings: dict[str, dict[str, Any]] = {}
        self.challenges: dict[str, dict[str, Any]] = {}
        self.changes: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = [
            {"seq": 0, "type": "service_started", "data": {"desktop_id": self.store.desktop_id}, "time": int(self.clock())}
        ]

    # ---- local desktop controls -----------------------------------------
    def open_pairing(self, seconds: int | None = None) -> float:
        with self.lock:
            self.pairing_until = self.clock() + min(600, max(30, int(seconds or self.PAIRING_WINDOW)))
            return self.pairing_until

    def close_pairing(self) -> None:
        with self.lock:
            self.pairing_until = 0.0
            self.pairings.clear()

    def pairing_pending(self) -> list[dict[str, Any]]:
        now = self.clock()
        with self.lock:
            result = []
            for item in self.pairings.values():
                if item["expires_at"] > now and item["phone_confirmed"] and not item["desktop_confirmed"]:
                    result.append(
                        {
                            "pairing_id": item["pairing_id"],
                            "device_name": item["device_name"],
                            "transport": item["transport"],
                            "code": item["code"],
                        }
                    )
            return result

    def approve_pairing(self, pairing_id: str, approve: bool) -> dict[str, Any]:
        with self.lock:
            item = self.pairings.get(pairing_id)
            if item is None or item["expires_at"] <= self.clock():
                raise APIError(404, "pairing_not_found", "That pairing request is no longer active.")
            if not approve:
                self.pairings.pop(pairing_id, None)
                self.cond.notify_all()
                return {"status": "rejected"}
            item["desktop_confirmed"] = True
            self._finalize_pairing(item)
            self.cond.notify_all()
            return {"status": "approved"}

    def pending_changes(self) -> list[dict[str, Any]]:
        with self.lock:
            return [
                {"change_id": c["change_id"], "key": c["key"], "value": c["value"], "label": c["label"]}
                for c in self.changes.values()
                if c["status"] == "pending_desktop_approval"
            ]

    def approve_change(self, change_id: str, approve: bool) -> dict[str, Any]:
        with self.lock:
            change = self.changes.get(change_id)
            if change is None or change["status"] != "pending_desktop_approval":
                raise APIError(404, "change_not_found", "That setting change is no longer pending.")
            if not approve:
                change["status"] = "rejected_on_desktop"
                change["result"] = {"applied": False, "message": "Rejected on the desktop."}
                self.cond.notify_all()
                return {"status": change["status"]}
        try:
            result = apply_setting(self.settings_backend, change["key"], change["value"])
            status = "applied" if result["applied"] else "not_applied"
            outcome = {"applied": bool(result["applied"]), "result": result, "message": "Applied and read back." if result["applied"] else "The desktop did not keep the new value."}
        except SettingsError as exc:
            status, outcome = "not_applied", {"applied": False, "result": None, "message": exc.message}
        with self.lock:
            change["status"] = status
            change["result"] = outcome
            self._emit("setting_change", {"change_id": change_id, "key": change["key"], "status": status, "result": outcome})
            self.cond.notify_all()
        return {"status": status}

    def post_desktop_message(self, text: str) -> dict[str, Any]:
        try:
            message = self.store.add_message(text, "desktop")
        except ValueError as exc:
            raise APIError(400, "invalid_message", str(exc)) from exc
        with self.lock:
            event = {"seq": message["seq"], "type": "message", "data": message, "time": message["time"]}
            self._append_event(event)
            self._notify("VOTUSTEL Companion", message["text"])
        return message

    # ---- helpers ---------------------------------------------------------
    def _notify(self, title: str, text: str) -> None:
        try:
            self.notifier(title, text)
        except Exception:  # noqa: BLE001 - desktop notification is best effort
            pass

    def _append_event(self, event: dict[str, Any]) -> None:
        self.events.append(event)
        self.events = self.events[-300:]
        self.cond.notify_all()

    def _emit(self, kind: str, data: dict[str, Any]) -> dict[str, Any]:
        with self.cond:
            seq = self.store.next_event_seq()
            event = {"seq": seq, "type": kind, "data": data, "time": int(self.clock())}
            self.events.append(event)
            self.events = self.events[-300:]
            self.cond.notify_all()
            return event

    def _finalize_pairing(self, item: dict[str, Any]) -> None:
        if item.get("token") or not (item["phone_confirmed"] and item["desktop_confirmed"]):
            return
        try:
            self.store.add_device(item["device_id"], item["device_name"], item["device_pub"], item["transport"])
        except ValueError:
            # A retried finalisation for the same pending request is fine.
            if self.store.device(item["device_id"]) is None:
                raise
        token = self.store.issue_token(item["device_id"], self.TOKEN_TTL)
        item["token"] = token
        item["token_expires_in"] = self.TOKEN_TTL
        # One successful pairing closes the window for every other request.
        self.pairing_until = 0.0
        for other_id in [k for k in self.pairings if k != item["pairing_id"]]:
            self.pairings.pop(other_id, None)
        self.store.touch_device(item["device_id"])
        self._emit("device_paired", {"device_id": item["device_id"], "name": item["device_name"], "transport": item["transport"]})
        self.cond.notify_all()

    def _auth_device(self, token: str | None) -> str:
        device_id = self.store.check_token(token or "")
        if not device_id:
            raise APIError(401, "not_authenticated", "This session is not authenticated. Pair again or reconnect.")
        return device_id

    def _require_wifi(self, transport: str) -> None:
        if transport != "wifi":
            raise APIError(403, "wifi_required", "This operation needs a Wi-Fi/LAN connection. Bluetooth cannot carry it.")

    # ---- request entry point --------------------------------------------
    def handle(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        transport: str = "wifi",
        token: str | None = None,
        query: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        body = body or {}
        query = query or {}
        method = method.upper()
        path = path.split("?", 1)[0].rstrip("/") or "/"
        try:
            status, payload = self._dispatch(method, path, body, transport, token, query)
        except APIError as exc:
            return _error(exc.status, exc.code, exc.message)
        except SettingsError as exc:
            return _error(409 if exc.code == "settings_unavailable" else 400, exc.code, exc.message)
        except UpdateError as exc:
            code = 403 if exc.code == "update_signing_not_configured" else 409
            return _error(code, exc.code, exc.message)
        except CryptoError as exc:
            return _error(400, "invalid_crypto", str(exc))
        return status, {"ok": True, **payload}

    def _dispatch(self, method: str, path: str, body: dict[str, Any], transport: str, token: str | None, query: dict[str, str]) -> tuple[int, dict[str, Any]]:
        if method == "GET" and path == "/v1/info":
            return 200, {
                "service": SERVICE_NAME,
                "protocol_version": PROTOCOL_VERSION,
                "display_version": DISPLAY_VERSION,
                "disclaimer": DISCLAIMER,
                "pairing_open": self.clock() < self.pairing_until,
                **self.store.info(),
            }
        if method == "POST" and path == "/v1/pair/start":
            return self._pair_start(body, transport)
        if method == "POST" and path == "/v1/pair/confirm":
            return self._pair_confirm(body)
        if method == "POST" and path == "/v1/auth/challenge":
            return self._auth_challenge(body, transport)
        if method == "POST" and path == "/v1/auth/verify":
            return self._auth_verify(body, transport)

        device_id = self._auth_device(token)
        self.store.touch_device(device_id)

        if method == "GET" and path == "/v1/system/info":
            rssi = _optional_int(query.get("rssi_dbm"), -120, 0)
            speed = _optional_int(query.get("link_speed_mbps"), 0, 100000)
            return 200, {"system": collect_system_info(transport, rssi, speed)}
        if method == "GET" and path == "/v1/settings":
            return 200, {"settings": read_settings(self.settings_backend), "pending_changes": self.pending_changes()}
        if method == "POST" and path == "/v1/settings/propose":
            return self._propose_setting(body)
        if method == "GET" and path.startswith("/v1/settings/changes/"):
            return self._get_change(path.rsplit("/", 1)[-1])
        if method == "GET" and path == "/v1/updates/status":
            return 200, {"updates": self.updates.status()}
        if method == "POST" and path == "/v1/updates/check":
            self._require_wifi(transport)
            return 200, {"updates": self.updates.check()}
        if method == "POST" and path == "/v1/updates/start":
            self._require_wifi(transport)
            return 200, {"updates": self.updates.start()}
        if method == "GET" and path == "/v1/messages":
            return 200, {"messages": self.store.messages()}
        if method == "GET" and path == "/v1/events":
            after = _optional_int(query.get("after"), 0, 10**9) or 0
            wait = _optional_int(query.get("wait"), 0, 25) or 0
            return 200, {"events": self._wait_events(after, wait), "last_seq": self.store.event_seq}
        if method == "GET" and path == "/v1/devices":
            return 200, {"devices": self.store.list_devices(), "this_device_id": device_id}
        if method == "DELETE" and path.startswith("/v1/devices/"):
            target = path.rsplit("/", 1)[-1]
            if target == "self":
                target = device_id
            if target != device_id:
                raise APIError(403, "desktop_approval_required", "Unpair another device from the desktop. A phone can only unpair itself.")
            self.store.revoke_device(target)
            self._emit("device_revoked", {"device_id": target, "by": "phone"})
            return 200, {"revoked": target, "this_device_revoked": True}
        if method == "POST" and path == "/v1/messages":
            # The desktop sends messages to the phone. The phone does not send desktop popups.
            raise APIError(405, "method_not_allowed", "Messages are sent from the desktop in this release.")
        raise APIError(404, "not_found", "Unknown companion API endpoint.")

    # ---- pairing ---------------------------------------------------------
    def _pair_start(self, body: dict[str, Any], transport: str) -> tuple[int, dict[str, Any]]:
        if transport not in ("wifi", "bluetooth"):
            raise APIError(400, "bad_transport", "Pairing requires Wi-Fi/LAN or Bluetooth.")
        if self.clock() >= self.pairing_until:
            raise APIError(403, "pairing_closed", "Pairing is not open on the desktop. Start pairing on the desktop first.")
        device_id = body.get("device_id")
        if not isinstance(device_id, str) or not (8 <= len(device_id) <= 64) or not all(c.isalnum() or c in "-_" for c in device_id):
            raise APIError(400, "invalid_device_id", "The device identifier is not valid.")
        if self.store.device(device_id) is not None:
            raise APIError(409, "already_paired", "This phone is already paired. Unpair it on the desktop before pairing again.")
        name = body.get("device_name")
        if not isinstance(name, str) or not (1 <= len(name.strip()) <= 64):
            raise APIError(400, "invalid_device_name", "Enter a phone name of 1 to 64 characters.")
        pubkey = body.get("device_pub")
        if not isinstance(pubkey, str):
            raise APIError(400, "invalid_public_key", "The phone public key is missing.")
        try:
            load_public_key(pubkey)
        except CryptoError as exc:
            raise APIError(400, "invalid_public_key", "The phone public key is not a valid P-256 key.") from exc
        binding = body.get("channel_binding")
        if not isinstance(binding, str) or not (32 <= len(binding) <= 128):
            raise APIError(400, "missing_channel_binding", "The secure channel binding is missing.")
        if transport == "wifi" and binding.lower() != self.store.cert_fingerprint.lower():
            raise APIError(400, "channel_binding_mismatch", "The secure channel does not match this desktop. Start pairing again.")
        client_nonce = body.get("client_nonce")
        try:
            if len(b64d(client_nonce)) < 16:
                raise CryptoError("short nonce")
        except (CryptoError, TypeError) as exc:
            raise APIError(400, "invalid_nonce", "The phone nonce is not valid.") from exc
        now = self.clock()
        with self.lock:
            # Keep at most five live requests so a local attacker cannot fill memory.
            self.pairings = {k: v for k, v in self.pairings.items() if v["expires_at"] > now}
            if len(self.pairings) >= 5:
                raise APIError(429, "too_many_pairings", "Too many pairing requests are waiting. Try again shortly.")
            pairing_id = uuid.uuid4().hex
            desktop_nonce = random_nonce(32)
            transcript_fields = {
                "v": 1,
                "pairing_id": pairing_id,
                "transport": transport,
                "device_id": device_id,
                "device_name": name.strip(),
                "device_pub": pubkey,
                "client_nonce": client_nonce,
                "desktop_id": self.store.desktop_id,
                "desktop_pubkey": self.store.public_b64,
                "desktop_nonce": desktop_nonce,
                "channel_binding": binding.lower(),
            }
            transcript = pairing_transcript(transcript_fields)
            code = pairing_code(transcript)
            item = {
                "pairing_id": pairing_id,
                "device_id": device_id,
                "device_name": name.strip(),
                "device_pub": pubkey,
                "transport": transport,
                "transcript_fields": transcript_fields,
                "transcript_hash": sha256_b64(transcript),
                "code": code,
                "phone_confirmed": False,
                "desktop_confirmed": False,
                "token": None,
                "created_at": now,
                "expires_at": now + 120,
            }
            self.pairings[pairing_id] = item
            self._notify("VOTUSTEL Companion", f"Pairing request from {name.strip()}. Open a terminal and run: votustel-companion pair")
            return 200, {
                "pairing_id": pairing_id,
                "expires_in": 120,
                "transcript": transcript_fields,
                "security_note": "Compare the six-digit code shown on both screens. If it differs, cancel.",
            }

    def _pair_confirm(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        pairing_id = body.get("pairing_id")
        with self.lock:
            item = self.pairings.get(pairing_id) if isinstance(pairing_id, str) else None
            if item is None or item["expires_at"] <= self.clock():
                raise APIError(404, "pairing_not_found", "That pairing request has expired. Start again.")
            if body.get("device_id") != item["device_id"] or body.get("transcript_hash") != item["transcript_hash"]:
                raise APIError(400, "pairing_mismatch", "The pairing confirmation does not match this request.")
            signature = body.get("signature")
            if not isinstance(signature, str):
                raise APIError(400, "missing_signature", "The pairing confirmation is not signed.")
            message = b"VOTUSTEL-PAIR-CONFIRM-V1|" + item["transcript_hash"].encode("ascii")
            if not verify_signature(item["device_pub"], message, signature):
                item["failed_attempts"] = item.get("failed_attempts", 0) + 1
                if item["failed_attempts"] >= 5:
                    self.pairings.pop(pairing_id, None)
                raise APIError(403, "bad_signature", "The phone could not prove its pairing key.")
            item["phone_confirmed"] = True
            if item["desktop_confirmed"]:
                self._finalize_pairing(item)
            if item["token"]:
                return 200, {
                    "status": "paired",
                    "device_id": item["device_id"],
                    "token": item["token"],
                    "expires_in": item["token_expires_in"],
                    "desktop_id": self.store.desktop_id,
                    "desktop_name": self.store.info()["desktop_name"],
                }
            return 202, {"status": "waiting_for_desktop", "message": "Confirm the same code on the desktop."}

    # ---- login -----------------------------------------------------------
    def _auth_challenge(self, body: dict[str, Any], transport: str) -> tuple[int, dict[str, Any]]:
        device_id = body.get("device_id")
        device = self.store.device(device_id) if isinstance(device_id, str) else None
        if device is None:
            # Same generic answer for unknown and revoked devices.
            raise APIError(403, "device_not_authorised", "This device is not paired with that desktop. Pair it again.")
        nonce = random_nonce(32)
        expires = self.clock() + self.CHALLENGE_TTL
        with self.lock:
            now = self.clock()
            for key in [k for k, v in self.challenges.items() if v["expires_at"] <= now]:
                del self.challenges[key]
            if len(self.challenges) > 100:
                raise APIError(429, "too_many_challenges", "Too many login attempts are waiting. Try again shortly.")
            self.challenges[device_id + ":" + nonce] = {"device_id": device_id, "transport": transport, "expires_at": expires, "attempts": 0}
        return 200, {"nonce": nonce, "expires_in": self.CHALLENGE_TTL, "device_id": device_id, "desktop_id": self.store.desktop_id}

    def _auth_verify(self, body: dict[str, Any], transport: str) -> tuple[int, dict[str, Any]]:
        device_id = body.get("device_id")
        nonce = body.get("nonce")
        signature = body.get("signature")
        if not all(isinstance(x, str) for x in (device_id, nonce, signature)):
            raise APIError(400, "invalid_login", "The login response is incomplete.")
        with self.lock:
            challenge = self.challenges.get(device_id + ":" + nonce)
            if challenge is None or challenge["device_id"] != device_id or challenge["transport"] != transport or challenge["expires_at"] <= self.clock():
                raise APIError(403, "challenge_invalid", "The login challenge is invalid or expired. Request a new one.")
            challenge["attempts"] += 1
            device = self.store.device(device_id)
            message = f"VOTUSTEL-AUTH-V1|{transport}|{device_id}|{nonce}".encode("utf-8")
            if device is None or not verify_signature(device["public_key"], message, signature):
                # Any bad proof burns this nonce. A new challenge is required.
                self.challenges.pop(device_id + ":" + nonce, None)
                raise APIError(403, "device_not_authorised", "This device is not paired with that desktop. Pair it again.")
            del self.challenges[device_id + ":" + nonce]
            token = self.store.issue_token(device_id, self.TOKEN_TTL)
            self.store.touch_device(device_id)
            self._emit("connection", {"device_id": device_id, "name": device["name"], "transport": transport, "state": "authenticated"})
            return 200, {"token": token, "expires_in": self.TOKEN_TTL, "device_id": device_id, "desktop_id": self.store.desktop_id}

    # ---- settings --------------------------------------------------------
    def _propose_setting(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        key, value = body.get("key"), body.get("value")
        if not isinstance(key, str):
            raise APIError(400, "setting_not_supported", "That desktop setting is not supported by VOTUSTEL.")
        if body.get("confirmed") is not True:
            raise APIError(400, "confirmation_required", "Confirm the change in the app before sending it.")
        clean = validate_setting(key, value)
        setting = __import__("votustel_companion.settings", fromlist=["BY_KEY"]).BY_KEY[key]
        if setting.sensitive:
            change_id = "chg-" + uuid.uuid4().hex[:12]
            with self.lock:
                self.changes[change_id] = {
                    "change_id": change_id,
                    "key": key,
                    "label": setting.label,
                    "value": clean,
                    "status": "pending_desktop_approval",
                    "result": None,
                    "created_at": int(self.clock()),
                }
            self._notify("VOTUSTEL Companion", f"Approve {setting.label} from the companion terminal command.")
            return 202, {
                "status": "pending_desktop_approval",
                "change_id": change_id,
                "message": "Waiting for approval on the desktop. Nothing has changed yet.",
            }
        result = apply_setting(self.settings_backend, key, clean)
        status = "applied" if result["applied"] else "not_applied"
        change_id = "chg-" + uuid.uuid4().hex[:12]
        with self.lock:
            self.changes[change_id] = {"change_id": change_id, "key": key, "label": setting.label, "value": clean, "status": status, "result": {"applied": bool(result["applied"]), "result": result, "message": "Applied and read back." if result["applied"] else "The desktop did not keep the new value."}, "created_at": int(self.clock())}
            self._emit("setting_change", {"change_id": change_id, "key": key, "status": status, "applied": bool(result["applied"])})
        return 200, {
            "status": status,
            "change_id": change_id,
            "result": result,
            "message": "Applied and read back from the desktop." if result["applied"] else "The desktop did not keep the new value. The setting was not applied.",
        }

    def _get_change(self, change_id: str) -> tuple[int, dict[str, Any]]:
        with self.lock:
            change = self.changes.get(change_id)
            if change is None:
                raise APIError(404, "change_not_found", "That setting change was not found.")
            status = change["status"]
            result = change["result"] or {}
            return 200, {
                "change_id": change_id,
                "key": change["key"],
                "status": status,
                "applied": bool(result.get("applied")) if status in ("applied", "not_applied") else False,
                "message": result.get("message") or ("Waiting for approval on the desktop. Nothing has changed yet." if status == "pending_desktop_approval" else "Rejected on the desktop."),
            }

    # ---- events ----------------------------------------------------------
    def _wait_events(self, after: int, wait: int) -> list[dict[str, Any]]:
        deadline = time.monotonic() + max(0, min(wait, 25))
        with self.cond:
            while True:
                pending = [e for e in self.events if e["seq"] > after]
                if pending or wait <= 0:
                    return pending[:100]
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return []
                self.cond.wait(timeout=remaining)


def _optional_int(raw: str | None, low: int, high: int) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    if value < low or value > high:
        return None
    return value
