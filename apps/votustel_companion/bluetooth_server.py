"""Bluetooth Classic RFCOMM transport with app-layer encryption.

The public functions in this module are covered by tests with in-memory streams
and real sockets. BlueZ D-Bus registration is best-effort and is UNTESTED on
real hardware in this workspace.
"""

from __future__ import annotations

import json
import socket
import struct
import threading
from typing import Any, BinaryIO

from . import BT_UUID
from .crypto import (
    CryptoError,
    b64d,
    b64e,
    decrypt_frame,
    derive_bt_key,
    derive_channel_binding,
    ecdh_shared,
    encrypt_frame,
    generate_ec_private_pem,
    public_b64_from_private_pem,
    random_nonce,
)
from .service import CompanionService

MAX_FRAME = 64 * 1024
PHONE_TO_DESKTOP = b"phone->desktop"
DESKTOP_TO_PHONE = b"desktop->phone"
DIRECTIONS = {PHONE_TO_DESKTOP, DESKTOP_TO_PHONE}


def send_frame(stream: BinaryIO, payload: dict[str, Any]) -> None:
    data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    if len(data) > MAX_FRAME:
        raise ValueError("Bluetooth frame is too large")
    stream.write(struct.pack(">I", len(data)) + data)
    stream.flush()


def _read_exact(stream: BinaryIO, size: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < size:
        data = stream.read(size - len(chunks))
        if not data:
            raise ConnectionError("Bluetooth stream closed")
        chunks.extend(data)
    return bytes(chunks)


def recv_frame(stream: BinaryIO) -> dict[str, Any]:
    (length,) = struct.unpack(">I", _read_exact(stream, 4))
    if length <= 0 or length > MAX_FRAME:
        raise ValueError("Invalid Bluetooth frame length")
    data = json.loads(_read_exact(stream, length).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Bluetooth frame must be a JSON object")
    return data


def _server_hello(service: CompanionService, hello: dict[str, Any]) -> tuple[dict[str, Any], bytes]:
    if hello.get("type") != "hello" or hello.get("version") != 1:
        raise CryptoError("unsupported Bluetooth hello")
    device_id = hello.get("device_id")
    device_pub = hello.get("device_pub")
    client_ephemeral = hello.get("ephemeral_pub")
    if not isinstance(device_id, str) or not isinstance(device_pub, str) or not isinstance(client_ephemeral, str):
        raise CryptoError("incomplete Bluetooth hello")
    try:
        client_nonce = b64d(hello.get("nonce"))
    except CryptoError:
        raise
    if len(client_nonce) < 16:
        raise CryptoError("client nonce is too short")
    from .crypto import load_public_key

    load_public_key(device_pub)
    load_public_key(client_ephemeral)
    ephemeral_pem = generate_ec_private_pem()
    server_nonce = b64d(random_nonce(32))
    shared = ecdh_shared(ephemeral_pem, client_ephemeral)
    key = derive_bt_key(shared, client_nonce, server_nonce)
    info = service.store.info()
    reply = {
        "type": "hello",
        "version": 1,
        "desktop_id": info["desktop_id"],
        "desktop_name": info["desktop_name"],
        "desktop_pubkey": info["desktop_pubkey"],
        "ephemeral_pub": public_b64_from_private_pem(ephemeral_pem),
        "nonce": b64e(server_nonce),
    }
    return reply, key


def serve_bt_stream(service: CompanionService, stream: BinaryIO) -> None:
    """Handle one encrypted RFCOMM-like byte stream. Works with real or fake streams."""
    try:
        hello = recv_frame(stream)
        reply, key = _server_hello(service, hello)
        send_frame(stream, reply)
        binding = derive_channel_binding(key)
        while True:
            encrypted = recv_frame(stream)
            plaintext = decrypt_frame(key, encrypted, PHONE_TO_DESKTOP)
            request = json.loads(plaintext.decode("utf-8"))
            if not isinstance(request, dict):
                raise ValueError("bad request")
            request_id = request.get("id", 0)
            method = str(request.get("method", "GET"))
            path = str(request.get("path", "/"))
            body = request.get("body") if isinstance(request.get("body"), dict) else {}
            if not path.startswith("/v1/"):
                response = {"ok": False, "error": {"code": "not_found", "message": "Unknown endpoint."}}
                status = 404
            else:
                # Pairing over Bluetooth binds the pairing code to this encrypted channel.
                if method.upper() == "POST" and path.rstrip("/") == "/v1/pair/start":
                    body = {**body, "channel_binding": binding}
                status, response = service.handle(
                    method, path, body, transport="bluetooth", token=request.get("token")
                )
            send_frame(stream, encrypt_frame(key, json.dumps({"id": request_id, "status": status, "body": response}, separators=(",", ":")).encode("utf-8"), DESKTOP_TO_PHONE))
    except (ConnectionError, CryptoError, ValueError, json.JSONDecodeError, OSError):
        return


class _SocketStream:
    """File-like wrapper around a connected socket."""

    def __init__(self, conn: socket.socket) -> None:
        self.conn = conn

    def read(self, size: int) -> bytes:
        return self.conn.recv(size)

    def write(self, data: bytes) -> int:
        self.conn.sendall(data)
        return len(data)

    def flush(self) -> None:
        return


def handle_socket(service: CompanionService, conn: socket.socket) -> None:
    try:
        conn.settimeout(30)
        serve_bt_stream(service, _SocketStream(conn))
    finally:
        try:
            conn.close()
        except OSError:
            pass


class BluetoothProfileServer:
    """Register a BlueZ Profile1 external RFCOMM server.

    Needs a working Bluetooth Classic adapter and bluetoothd. Marked untested on
    real hardware. The daemon keeps running without Bluetooth if this fails.
    """

    PROFILE_PATH = "/org/votustel/companion/profile"

    def __init__(self, service: CompanionService) -> None:
        self.service = service
        self.bus: Any = None
        self.loop: Any = None
        self.thread: threading.Thread | None = None
        self.adapter_path: str | None = None
        self.started = False

    def start(self) -> None:
        import dbus  # type: ignore[import-not-found]
        import dbus.mainloop.glib  # type: ignore[import-not-found]
        import dbus.service  # type: ignore[import-not-found]
        from gi.repository import GLib  # type: ignore[import-not-found]

        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        self.bus = dbus.SystemBus()
        manager = dbus.Interface(self.bus.get_object("org.bluez", "/"), "org.freedesktop.DBus.ObjectManager")
        objects = manager.GetManagedObjects()
        for path, interfaces in objects.items():
            if "org.bluez.Adapter1" in interfaces:
                self.adapter_path = str(path)
                break
        if not self.adapter_path:
            raise RuntimeError("No Bluetooth adapter found")
        service = self.service

        class Profile(dbus.service.Object):  # type: ignore[misc, name-defined]
            @dbus.service.method("org.bluez.Profile1", in_signature="", out_signature="")
            def Release(self) -> None:  # noqa: N802
                return

            @dbus.service.method("org.bluez.Profile1", in_signature="", out_signature="")
            def Cancel(self) -> None:  # noqa: N802
                return

            @dbus.service.method("org.bluez.Profile1", in_signature="oha{sv}", out_signature="")
            def NewConnection(self, device: Any, fd: Any, properties: Any) -> None:  # noqa: N802
                try:
                    raw_fd = fd.take()
                    conn = socket.socket(fileno=raw_fd)
                except Exception:  # noqa: BLE001
                    return
                threading.Thread(target=handle_socket, args=(service, conn), name="votustel-bt-conn", daemon=True).start()

            @dbus.service.method("org.bluez.Profile1", in_signature="o", out_signature="")
            def RequestDisconnection(self, device: Any) -> None:  # noqa: N802
                return

        # Android discovery filters for the VOTUSTEL name prefix. Set the adapter alias.
        try:
            properties = dbus.Interface(self.bus.get_object("org.bluez", self.adapter_path), "org.freedesktop.DBus.Properties")
            alias = str(properties.Get("org.bluez.Adapter1", "Alias"))
            if not alias.upper().startswith("VOTUSTEL"):
                properties.Set("org.bluez.Adapter1", "Alias", dbus.String(f"VOTUSTEL {socket.gethostname()[:24]}"))
        except Exception:  # noqa: BLE001 - keep the RFCOMM profile available
            pass
        self.profile = Profile(self.bus, self.PROFILE_PATH)
        self.profile_manager = dbus.Interface(self.bus.get_object("org.bluez", "/org/bluez"), "org.bluez.ProfileManager1")
        options = dbus.Dictionary(
            {
                "Role": "server",
                "Name": "VOTUSTEL Companion",
                "RequireAuthentication": dbus.Boolean(False),
                "RequireAuthorization": dbus.Boolean(False),
            },
            signature="sv",
        )
        self.profile_manager.RegisterProfile(self.PROFILE_PATH, BT_UUID, options)
        self.loop = GLib.MainLoop()
        self.thread = threading.Thread(target=self.loop.run, name="votustel-bt-loop", daemon=True)
        self.thread.start()
        self.started = True

    def set_discoverable(self, seconds: int) -> None:
        if not self.started or not self.adapter_path:
            return
        import dbus  # type: ignore[import-not-found]

        props = dbus.Interface(self.bus.get_object("org.bluez", self.adapter_path), "org.freedesktop.DBus.Properties")
        props.Set("org.bluez.Adapter1", "DiscoverableTimeout", dbus.UInt32(max(30, int(seconds))))
        props.Set("org.bluez.Adapter1", "Discoverable", dbus.Boolean(True))

    def stop(self) -> None:
        if self.loop is not None:
            self.loop.quit()
        if self.started:
            try:
                self.profile_manager.UnregisterProfile(self.PROFILE_PATH)
            except Exception:  # noqa: BLE001
                pass
