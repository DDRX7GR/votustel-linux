"""Local-only administration socket and client."""

from __future__ import annotations

import json
import os
import socket
import socketserver
import threading
from pathlib import Path
from typing import Any

from votustel_core.paths import config_dir

from .updates import UpdateError

MAX_ADMIN_BYTES = 16 * 1024


def admin_socket_path() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime and Path(runtime).is_dir():
        folder = Path(runtime) / "votustel-companion"
    else:
        # Keep Unix socket path short. This is still inside the user's folder.
        folder = Path("/tmp") / f"votustel-companion-{os.getuid()}"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(folder, 0o700)
    return folder / "admin.sock"


def admin_request(payload: dict[str, Any], path: Path | None = None, timeout: float = 5.0) -> dict[str, Any]:
    target = str(path or admin_socket_path())
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(timeout)
        conn.connect(target)
        conn.sendall(json.dumps(payload).encode("utf-8") + b"\n")
        chunks = bytearray()
        while b"\n" not in chunks and len(chunks) < MAX_ADMIN_BYTES:
            data = conn.recv(4096)
            if not data:
                break
            chunks.extend(data)
    if not chunks:
        raise ConnectionError("The companion daemon closed the admin connection.")
    return json.loads(bytes(chunks).split(b"\n", 1)[0].decode("utf-8"))


class _AdminHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:  # noqa: D401 - socketserver API
        line = self.rfile.readline(MAX_ADMIN_BYTES)
        if not line:
            return
        try:
            request = json.loads(line.decode("utf-8"))
            response = self.server.dispatch(request)  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001 - never leak a traceback to the socket
            response = {"ok": False, "error": str(exc)}
        self.wfile.write(json.dumps(response).encode("utf-8") + b"\n")


class _UnixServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


class AdminServer:
    def __init__(self, service: Any, path: Path | None = None) -> None:
        self.service = service
        self.path = Path(path) if path else admin_socket_path()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        self.server = _UnixServer(str(self.path), _AdminHandler)
        os.chmod(self.path, 0o600)
        self.server.dispatch = self.dispatch  # type: ignore[attr-defined]
        self.thread = threading.Thread(target=self.server.serve_forever, name="votustel-admin", daemon=True)

    def dispatch(self, request: dict[str, Any]) -> dict[str, Any]:
        cmd = request.get("cmd")
        if cmd == "status":
            return {"ok": True, "desktop_id": self.service.store.desktop_id, "pairing_open": self.service.clock() < self.service.pairing_until, "devices": len(self.service.store.list_devices())}
        if cmd == "pairing_open":
            until = self.service.open_pairing(request.get("seconds"))
            return {"ok": True, "seconds": int(max(0, until - self.service.clock()))}
        if cmd == "pairing_close":
            self.service.close_pairing()
            return {"ok": True}
        if cmd == "pairing_pending":
            return {"ok": True, "pending": self.service.pairing_pending()}
        if cmd == "pairing_decide":
            return {"ok": True, **self.service.approve_pairing(str(request.get("pairing_id", "")), bool(request.get("approve")))}
        if cmd == "devices":
            return {"ok": True, "devices": self.service.store.list_devices()}
        if cmd == "revoke":
            device_id = str(request.get("device_id", ""))
            revoked = self.service.store.revoke_device(device_id)
            if revoked:
                self.service._emit("device_revoked", {"device_id": device_id, "by": "desktop"})
            return {"ok": True, "revoked": revoked}
        if cmd == "changes_pending":
            return {"ok": True, "pending": self.service.pending_changes()}
        if cmd == "change_decide":
            return {"ok": True, **self.service.approve_change(str(request.get("change_id", "")), bool(request.get("approve")))}
        if cmd == "message":
            message = self.service.post_desktop_message(str(request.get("text", "")))
            return {"ok": True, "message": message}
        if cmd == "update_status":
            return {"ok": True, "updates": self.service.updates.status()}
        if cmd in ("update_check", "update_install"):
            try:
                result = self.service.updates.check() if cmd == "update_check" else self.service.updates.start()
            except UpdateError as exc:
                return {"ok": False, "code": exc.code, "error": exc.message}
            return {"ok": True, "updates": result}
        return {"ok": False, "error": f"Unknown admin command: {cmd}"}

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
