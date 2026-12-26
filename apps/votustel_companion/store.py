"""Private on-disk state for the desktop companion service.

Nothing here is shipped with a private key. The desktop creates its own key on
first start under the user's VOTUSTEL config directory. Files are mode 0600.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import time
import uuid
from pathlib import Path
from typing import Any

from votustel_core.paths import config_dir

from .crypto import (
    cert_fingerprint,
    generate_ec_private_pem,
    generate_self_signed_cert,
    public_b64_from_private_pem,
    sha256_hex,
)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex[:6])
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        os.chmod(path, 0o600)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


def _private_dir() -> Path:
    path = config_dir() / "companion"
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def _ensure_private(path: Path) -> bytes:
    if not path.exists():
        _atomic_write(path, os.urandom(32))
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return path.read_bytes()


class CompanionStore:
    """Persistent identity, paired devices and short-lived tokens."""

    def __init__(self, directory: Path | None = None) -> None:
        self.dir = Path(directory) if directory is not None else _private_dir()
        self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.dir, 0o700)
        except OSError:
            pass
        self.identity_path = self.dir / "desktop-key.pem"
        self.tls_key_path = self.dir / "tls-key.pem"
        self.tls_cert_path = self.dir / "tls-cert.pem"
        self.state_path = self.dir / "state.json"
        self._ensure_identity()
        self._ensure_tls()
        self._state = self._load_state()

    def _ensure_identity(self) -> None:
        if not self.identity_path.exists():
            _atomic_write(self.identity_path, generate_ec_private_pem())
        else:
            os.chmod(self.identity_path, 0o600)
        self.identity_pem = self.identity_path.read_bytes()
        self.public_b64 = public_b64_from_private_pem(self.identity_pem)
        self.desktop_id = "dt-" + hashlib.sha256(self.public_b64.encode()).hexdigest()[:16]

    def _ensure_tls(self) -> None:
        if not self.tls_key_path.exists():
            _atomic_write(self.tls_key_path, generate_ec_private_pem())
        if not self.tls_cert_path.exists():
            cert = generate_self_signed_cert(self.tls_key_path.read_bytes(), "VOTUSTEL Companion")
            _atomic_write(self.tls_cert_path, cert)
            os.chmod(self.tls_cert_path, 0o644)
        self.tls_key_pem = self.tls_key_path.read_bytes()
        self.tls_cert_pem = self.tls_cert_path.read_bytes()
        self.cert_fingerprint = cert_fingerprint(self.tls_cert_pem)

    def _load_state(self) -> dict[str, Any]:
        if self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("devices", {})
                    data.setdefault("tokens", {})
                    data.setdefault("messages", [])
                    data.setdefault("event_seq", 0)
                    return data
            except (OSError, ValueError):
                pass
        return {"devices": {}, "tokens": {}, "messages": [], "event_seq": 0}

    def save(self) -> None:
        _atomic_write(self.state_path, (json.dumps(self._state, indent=2, sort_keys=True) + "\n").encode())

    def info(self) -> dict[str, Any]:
        return {
            "desktop_id": self.desktop_id,
            "desktop_name": os.uname().nodename,
            "desktop_pubkey": self.public_b64,
            "cert_fingerprint": self.cert_fingerprint,
            "protocol_version": 1,
        }

    # ---- devices ---------------------------------------------------------
    def add_device(self, device_id: str, name: str, public_key: str, transport: str) -> dict[str, Any]:
        devices = self._state["devices"]
        if device_id in devices:
            raise ValueError("device already paired")
        now = int(time.time())
        record = {
            "device_id": device_id,
            "name": name[:64],
            "public_key": public_key,
            "paired_at": now,
            "last_seen": now,
            "paired_transport": transport,
        }
        devices[device_id] = record
        self.save()
        return record

    def device(self, device_id: str) -> dict[str, Any] | None:
        record = self._state["devices"].get(device_id)
        return dict(record) if record else None

    def list_devices(self) -> list[dict[str, Any]]:
        return [dict(v) for v in self._state["devices"].values()]

    def touch_device(self, device_id: str) -> None:
        if device_id in self._state["devices"]:
            self._state["devices"][device_id]["last_seen"] = int(time.time())

    def revoke_device(self, device_id: str) -> bool:
        if device_id not in self._state["devices"]:
            return False
        del self._state["devices"][device_id]
        for token_hash in [h for h, meta in self._state["tokens"].items() if meta.get("device_id") == device_id]:
            del self._state["tokens"][token_hash]
        self.save()
        return True

    # ---- tokens ----------------------------------------------------------
    def issue_token(self, device_id: str, ttl_seconds: int = 3600) -> str:
        from .crypto import random_token

        token = random_token()
        token_hash = sha256_hex(token.encode())
        now = int(time.time())
        self._state["tokens"][token_hash] = {
            "device_id": device_id,
            "issued_at": now,
            "expires_at": now + ttl_seconds,
        }
        self._prune_tokens()
        self.save()
        return token

    def check_token(self, token: str) -> str | None:
        if not token:
            return None
        token_hash = sha256_hex(token.encode())
        meta = self._state["tokens"].get(token_hash)
        if not meta:
            return None
        if meta["expires_at"] <= int(time.time()):
            del self._state["tokens"][token_hash]
            self.save()
            return None
        device_id = meta["device_id"]
        return device_id if device_id in self._state["devices"] else None

    def _prune_tokens(self) -> None:
        now = int(time.time())
        for token_hash in [h for h, meta in self._state["tokens"].items() if meta["expires_at"] <= now]:
            del self._state["tokens"][token_hash]

    # ---- messages and event log -----------------------------------------
    def next_event_seq(self) -> int:
        self._state["event_seq"] += 1
        return self._state["event_seq"]

    def add_message(self, text: str, source: str = "desktop") -> dict[str, Any]:
        clean = " ".join(str(text).split())
        if not clean:
            raise ValueError("message text is empty")
        if len(clean) > 1000:
            raise ValueError("message text is longer than 1000 characters")
        message = {
            "id": "msg-" + uuid.uuid4().hex[:12],
            "seq": self.next_event_seq(),
            "text": clean,
            "source": source,
            "time": int(time.time()),
        }
        self._state["messages"].append(message)
        self._state["messages"] = self._state["messages"][-200:]
        self.save()
        return message

    def messages(self) -> list[dict[str, Any]]:
        return [dict(m) for m in self._state["messages"]]

    @property
    def event_seq(self) -> int:
        return int(self._state["event_seq"])

    def get_or_create_trusted_update_key_path(self) -> Path:
        # Trusted keys live outside the user's own config. Never create one.
        return Path("/etc/votustel/update-signing-key.pub")
