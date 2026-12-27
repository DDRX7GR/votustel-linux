"""Long-running desktop service entry point and CLI command handlers."""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from . import DEFAULT_PORT, SERVICE_NAME
from .admin import AdminServer, admin_request
from .lan_server import LanServer
from .service import APIError, CompanionService
from .store import CompanionStore


def notify_send(title: str, text: str) -> None:
    binary = shutil.which("notify-send")
    if not binary:
        return
    try:
        subprocess.Popen([binary, "--app-name=VOTUSTEL Companion", title, text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def run_daemon(args: argparse.Namespace) -> int:
    store = CompanionStore(Path(args.state_dir) if args.state_dir else None)
    service = CompanionService(store=store, notifier=notify_send)
    admin = AdminServer(service, Path(args.admin_socket) if args.admin_socket else None)
    admin.start()
    lan: LanServer | None = None
    try:
        addresses = args.bind if args.bind else None
        lan = LanServer(service, addresses=addresses, port=args.port, mdns=not args.no_mdns)
        if lan.addresses:
            lan.start()
            for address in lan.addresses:
                print(f"{SERVICE_NAME}: HTTPS listening on https://{address}:{args.port}", flush=True)
        else:
            print(f"{SERVICE_NAME}: no private LAN address found; HTTPS was not started", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"{SERVICE_NAME}: LAN server failed: {exc}", file=sys.stderr, flush=True)
        if args.bind:
            admin.stop()
            return 2
    bluetooth = None
    if not args.no_bluetooth:
        try:
            from .bluetooth_server import BluetoothProfileServer

            bluetooth = BluetoothProfileServer(service)
            bluetooth.start()
            print(f"{SERVICE_NAME}: Bluetooth RFCOMM profile registered (hardware use is untested by the project)", flush=True)
        except Exception as exc:  # noqa: BLE001
            bluetooth = None
            print(f"{SERVICE_NAME}: Bluetooth transport not started: {exc}", flush=True)
    print(f"{SERVICE_NAME}: desktop id {store.desktop_id}; admin socket {admin.path}", flush=True)
    stop = threading.Event()

    def _stop(_signum: int, _frame: Any) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    while not stop.is_set():
        stop.wait(0.5)
    if lan:
        lan.stop()
    if bluetooth:
        bluetooth.stop()
    admin.stop()
    return 0


def _prompt_yes(question: str) -> bool:
    try:
        answer = input(question + " [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in ("y", "yes")


def pair_command(args: argparse.Namespace) -> int:
    try:
        opened = admin_request({"cmd": "pairing_open", "seconds": args.seconds})
    except OSError:
        print("The companion service is not running. Start it with: systemctl --user start votustel-companion")
        return 1
    print(f"Pairing window open for {opened.get('seconds', args.seconds)} seconds.")
    if args.bluetooth:
        print("Make this computer discoverable in Bluetooth settings or with: bluetoothctl discoverable on")
    print("On the phone: Devices > Discover, pick this computer, then compare the six-digit code.")
    seen: set[str] = set()
    deadline = time.monotonic() + int(opened.get("seconds", args.seconds))
    try:
        while time.monotonic() < deadline:
            pending = admin_request({"cmd": "pairing_pending"}).get("pending", [])
            for item in pending:
                if item["pairing_id"] in seen:
                    continue
                seen.add(item["pairing_id"])
                print(f"\nPhone: {item['device_name']} ({item['transport']})")
                print(f"Code shown on the phone: {item['code']}")
                approve = _prompt_yes("Does the phone show the same code?")
                result = admin_request({"cmd": "pairing_decide", "pairing_id": item["pairing_id"], "approve": approve})
                print("Paired. Return to the app." if approve and result.get("ok") else "Request rejected.")
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            admin_request({"cmd": "pairing_close"})
        except OSError:
            pass
    return 0


def cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="votustel-companion", description="VOTUSTEL Mobile Companion desktop controls")
    sub = parser.add_subparsers(dest="command")
    pair = sub.add_parser("pair", help="open a pairing window and confirm a phone code")
    pair.add_argument("--seconds", type=int, default=180)
    pair.add_argument("--bluetooth", action="store_true", help="show a reminder to make Bluetooth discoverable")
    pair.set_defaults(func=pair_command)

    sub.add_parser("status", help="show service status")
    sub.add_parser("devices", help="list paired phones")

    revoke = sub.add_parser("revoke", help="unpair a phone")
    revoke.add_argument("device_id")

    notify = sub.add_parser("notify", help="send a message to paired phones")
    notify.add_argument("text", nargs="+")

    changes = sub.add_parser("changes", help="review setting changes waiting for desktop approval")
    sub.add_parser("update-status", help="show the signed companion update state")
    sub.add_parser("update-check", help="check the signed GitHub release feed for a newer companion")
    sub.add_parser("update-install", help="download, verify and install the offered companion update")
    sub.add_parser("daemon", help="run the service in the foreground")

    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        if args.command == "status":
            data = admin_request({"cmd": "status"})
            print(f"Service running. Desktop ID: {data['desktop_id']}. Paired devices: {data['devices']}. Pairing window: {'open' if data['pairing_open'] else 'closed'}.")
        elif args.command == "devices":
            for device in admin_request({"cmd": "devices"}).get("devices", []):
                print(f"{device['device_id']}  {device['name']}  paired={time.strftime('%Y-%m-%d %H:%M', time.localtime(device['paired_at']))}  last_seen={time.strftime('%Y-%m-%d %H:%M', time.localtime(device['last_seen']))}")
        elif args.command == "revoke":
            if not _prompt_yes(f"Unpair {args.device_id}?"):
                print("Cancelled.")
                return 0
            data = admin_request({"cmd": "revoke", "device_id": args.device_id})
            print("Device revoked." if data.get("revoked") else "Device not found.")
        elif args.command == "notify":
            data = admin_request({"cmd": "message", "text": " ".join(args.text)})
            print(f"Message sent to paired phones: {data['message']['text']}")
        elif args.command == "changes":
            pending = admin_request({"cmd": "changes_pending"}).get("pending", [])
            if not pending:
                print("No setting changes are waiting.")
            for item in pending:
                print(f"\n{item['change_id']}: {item['label']} -> {item['value']}")
                approve = _prompt_yes("Apply this change on the desktop?")
                result = admin_request({"cmd": "change_decide", "change_id": item["change_id"], "approve": approve})
                print(f"Result: {result.get('status')}")
        elif args.command in ("update-status", "update-check", "update-install"):
            cmd = {"update-status": "update_status", "update-check": "update_check", "update-install": "update_install"}[args.command]
            data = admin_request({"cmd": cmd})
            if not data.get("ok"):
                print(f"Update refused ({data.get('code', 'error')}): {data.get('error')}")
                return 1
            u = data["updates"]
            print(f"State: {u['state']}")
            print(f"Installed companion: {u['installed_version']} ({u['installed_version_source']})")
            print(f"Available version: {u.get('available_version') or 'none'}")
            print(f"Can check: {u['can_check']}; can install: {u['can_install']}")
            print(f"Reason: {u['reason']}")
            if u.get("file_name"):
                print(f"Package: {u['file_name']} ({u.get('size')} bytes)")
                print(f"SHA-256: {u.get('sha256')}")
                print(f"Release notes: {u.get('release_notes_url')}")
        elif args.command == "pair":
            return pair_command(args)
        elif args.command == "daemon":
            return run_daemon(argparse.Namespace(state_dir=None, admin_socket=None, bind=[], port=DEFAULT_PORT, no_mdns=False, no_bluetooth=False))
    except OSError as exc:
        print(f"Cannot reach the companion service: {exc}. Start it with: systemctl --user start votustel-companion")
        return 1
    except APIError as exc:
        print(exc.message)
        return 1
    return 0


def daemon_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="votustel-companiond", description="VOTUSTEL Mobile Companion desktop service")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--bind", action="append", default=[], help="private IPv4 address to bind (repeatable); default is automatic private addresses")
    parser.add_argument("--state-dir", default=None, help="override private state folder (tests only)")
    parser.add_argument("--admin-socket", default=None, help="override local admin socket (tests only)")
    parser.add_argument("--no-mdns", action="store_true")
    parser.add_argument("--no-bluetooth", action="store_true")
    args = parser.parse_args(argv)
    return run_daemon(args)
