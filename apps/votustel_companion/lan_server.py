"""HTTPS transport on local addresses and optional mDNS advertisement."""

from __future__ import annotations

import ipaddress
import json
import shutil
import socket
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import DEFAULT_PORT, DISCLAIMER
from .crypto import cert_fingerprint

MAX_BODY = 256 * 1024
ALLOWED_METHODS = {"GET", "POST", "DELETE"}


class _HTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "VOTUSTELCompanion/1"
    sys_version = ""

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        return

    def _send(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _handle(self, method: str) -> None:
        if method not in ALLOWED_METHODS:
            self._send(405, {"ok": False, "error": {"code": "method_not_allowed", "message": "Use GET, POST or DELETE."}})
            return
        parsed = urlparse(self.path)
        if not parsed.path.startswith("/v1/"):
            self._send(404, {"ok": False, "error": {"code": "not_found", "message": "Unknown endpoint."}})
            return
        body: dict[str, Any] = {}
        if method in ("POST", "DELETE"):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY:
                self._send(413, {"ok": False, "error": {"code": "request_too_large", "message": "The request is too large for the LAN control API. File transfer is not implemented in this release."}})
                return
            if length:
                raw = self.rfile.read(length)
                try:
                    decoded = json.loads(raw.decode("utf-8"))
                    if not isinstance(decoded, dict):
                        raise ValueError("object expected")
                    body = decoded
                except (UnicodeDecodeError, ValueError):
                    self._send(400, {"ok": False, "error": {"code": "invalid_json", "message": "The request body must be a JSON object."}})
                    return
        auth = self.headers.get("Authorization", "")
        token = auth[7:].strip() if auth.startswith("Bearer ") else None
        query = {k: v[-1] for k, v in parse_qs(parsed.query).items() if v}
        status, payload = self.server.service.handle(  # type: ignore[attr-defined]
            method, parsed.path, body, transport="wifi", token=token, query=query
        )
        self._send(status, payload)

    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle("DELETE")


def is_private_ipv4(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.version == 4 and (ip.is_private or ip.is_loopback or ip.is_link_local)


def lan_addresses() -> list[str]:
    """Find private IPv4 addresses on this computer. Never bind public addresses."""
    addresses: list[str] = []
    ip_bin = shutil.which("ip")
    if ip_bin:
        try:
            output = subprocess.run([ip_bin, "-j", "-4", "addr", "show", "up"], capture_output=True, text=True, timeout=5, check=False)
            for item in json.loads(output.stdout or "[]"):
                for info in item.get("addr_info", []):
                    local = info.get("local")
                    if isinstance(local, str) and is_private_ipv4(local) and not local.startswith("127.") and local not in addresses:
                        addresses.append(local)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    if not addresses:
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                local = info[4][0]
                if is_private_ipv4(local) and not local.startswith("127.") and local not in addresses:
                    addresses.append(local)
        except OSError:
            pass
    return addresses


class LanServer:
    def __init__(self, service: Any, addresses: list[str] | None = None, port: int = DEFAULT_PORT, mdns: bool = True) -> None:
        self.service = service
        self.addresses = list(addresses) if addresses is not None else lan_addresses()
        self.port = port
        self.mdns = mdns
        self.servers: list[_HTTPServer] = []
        self.threads: list[threading.Thread] = []
        self.mdns_process: subprocess.Popen[bytes] | None = None
        for address in self.addresses:
            if not is_private_ipv4(address):
                raise ValueError(f"Refusing to bind non-local address: {address}")
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_3
        self.context.load_cert_chain(str(service.store.tls_cert_path), str(service.store.tls_key_path))
        self.context.set_alpn_protocols(["http/1.1"])

    def start(self) -> None:
        for address in self.addresses:
            if not is_private_ipv4(address):
                raise ValueError(f"Refusing to bind non-local address: {address}")
            try:
                server = _HTTPServer((address, self.port), _Handler)
            except OSError as exc:
                raise RuntimeError(f"Cannot listen on {address}:{self.port}: {exc}") from exc
            server.service = self.service  # type: ignore[attr-defined]
            server.socket = self.context.wrap_socket(server.socket, server_side=True)
            self.servers.append(server)
            thread = threading.Thread(target=server.serve_forever, name=f"votustel-lan-{address}", daemon=True)
            thread.start()
            self.threads.append(thread)
        if self.mdns:
            self._start_mdns()

    def _start_mdns(self) -> None:
        avahi = shutil.which("avahi-publish-service")
        if not avahi:
            return
        name = f"VOTUSTEL {socket.gethostname()[:32]}"
        try:
            self.mdns_process = subprocess.Popen(
                [
                    avahi, name, "_votustel._tcp", str(self.port),
                    f"id={self.service.store.desktop_id}",
                    f"name={socket.gethostname()}",
                    f"fp={self.service.store.cert_fingerprint}",
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except OSError:
            self.mdns_process = None

    def stop(self) -> None:
        if self.mdns_process is not None:
            self.mdns_process.terminate()
            try:
                self.mdns_process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.mdns_process.kill()
            self.mdns_process = None
        for server in self.servers:
            server.shutdown()
            server.server_close()
        self.servers.clear()


__all__ = ["DEFAULT_PORT", "LanServer", "lan_addresses", "is_private_ipv4", "cert_fingerprint", "DISCLAIMER"]
