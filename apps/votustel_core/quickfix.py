"""Real network details for the VOTUSTEL Quick Fix app.

This module is stdlib-only so it can be tested without GTK or a display server.
Every displayed value is read from the local machine or from a direct TCP
probe. Nothing here is simulated and no result is invented when the machine is
offline.
"""

from __future__ import annotations

import ipaddress
import socket
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Sequence

from .netstate import RealNetworkState, WifiInfo, collect_real_state

Runner = Callable[[Sequence[str], float], str | None]
Reader = Callable[[str], str | None]
Connector = Callable[[tuple[str, int], float], bool]

INTERNET_TARGETS: tuple[tuple[str, int], ...] = (("1.1.1.1", 443), ("8.8.8.8", 53))
INTERNET_TIMEOUT = 1.5
RESTART_COMMAND: tuple[str, ...] = (
    "/usr/bin/pkexec",
    "/usr/bin/systemctl",
    "restart",
    "NetworkManager",
)

SUMMARY_TEXT: dict[str, str] = {
    "connected": "Connected (NetworkManager reports full connectivity)",
    "limited": "Limited connectivity (NetworkManager reports limited access)",
    "no-internet": "Connected to a network, but NetworkManager reports no internet",
    "route-only": "Interface and default route found",
    "no-route": "No default route found",
    "unknown": "Unknown (network tools returned no usable data)",
}


def restart_network_command() -> tuple[str, ...]:
    """Return the command that restarts networking through pkexec/admin auth."""
    return RESTART_COMMAND


def _default_runner(argv: Sequence[str], timeout: float) -> str | None:
    try:
        proc = subprocess.run(
            list(argv),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0 and not proc.stdout.strip():
        return None
    return proc.stdout


def _read_file(path: str) -> str | None:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


def _clean_ip(token: str) -> str | None:
    value = token.strip().strip(",;()[]")
    if not value:
        return None
    if "%" in value:
        value = value.split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return None
    if addr.is_loopback or addr.is_link_local:
        return None
    return str(addr)


def parse_resolvectl_dns(text: str | None) -> tuple[str, ...]:
    """Extract upstream DNS server addresses from ``resolvectl dns`` output."""
    if not text:
        return ()
    servers: list[str] = []
    for line in text.splitlines():
        for token in line.replace(",", " ").split():
            cleaned = _clean_ip(token)
            if cleaned and cleaned not in servers:
                servers.append(cleaned)
    return tuple(servers)


def parse_nmcli_dns(text: str | None) -> tuple[str, ...]:
    """Extract DNS servers from ``nmcli -t ... device show`` output."""
    if not text:
        return ()
    servers: list[str] = []
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        if "DNS" not in key.upper():
            continue
        value = value.strip().replace("\\:", ":").replace("\\ ", " ")
        for token in value.replace(",", " ").split():
            cleaned = _clean_ip(token)
            if cleaned and cleaned not in servers:
                servers.append(cleaned)
    return tuple(servers)


def parse_resolv_conf(text: str | None) -> tuple[str, ...]:
    """Parse nameserver lines from /etc/resolv.conf, skipping the local stub."""
    if not text:
        return ()
    servers: list[str] = []
    stub_only = False
    for line in text.splitlines():
        stripped = line.split("#", 1)[0].strip()
        if not stripped:
            continue
        parts = stripped.split()
        if len(parts) < 2 or parts[0] != "nameserver":
            continue
        raw = parts[1]
        try:
            addr = ipaddress.ip_address(raw.split("%", 1)[0])
        except ValueError:
            continue
        if str(addr) in ("127.0.0.53", "127.0.0.1", "::1"):
            stub_only = True
            continue
        cleaned = str(addr)
        if cleaned not in servers:
            servers.append(cleaned)
    if not servers and stub_only:
        return ("127.0.0.53 (local systemd-resolved stub)",)
    return tuple(servers)


def collect_dns_servers(
    runner: Runner,
    read_text: Reader,
    notes: list[str],
) -> tuple[str, ...]:
    """Read real DNS servers, preferring systemd-resolved and NetworkManager."""
    raw = runner(["resolvectl", "dns"], 2.5)
    servers = parse_resolvectl_dns(raw)
    if servers:
        return servers

    for field in ("IP4.DNS", "IP6.DNS"):
        raw = runner(["nmcli", "-t", "-f", field, "device", "show"], 2.5)
        servers = parse_nmcli_dns(raw)
        if servers:
            return servers

    servers = parse_resolv_conf(read_text("/etc/resolv.conf"))
    if servers:
        if len(servers) == 1 and "local systemd-resolved stub" in servers[0]:
            notes.append(
                "Only the local systemd-resolved stub address was visible; upstream DNS servers were not reported."
            )
        return servers

    notes.append("DNS servers were not available from resolvectl, nmcli or /etc/resolv.conf.")
    return ()


@dataclass(frozen=True)
class InternetCheck:
    answers: bool
    detail: str


def _default_connect(target: tuple[str, int], timeout: float) -> bool:
    with socket.create_connection(target, timeout=timeout):
        return True


def probe_internet(
    connect: Connector | None = None,
    *,
    targets: Sequence[tuple[str, int]] = INTERNET_TARGETS,
    timeout: float = INTERNET_TIMEOUT,
) -> InternetCheck:
    """Run a real direct TCP probe to check whether the internet answers."""
    connector = connect or _default_connect
    for host, port in targets:
        try:
            if connector((host, port), timeout):
                return InternetCheck(True, f"TCP {host}:{port} answered")
        except OSError:
            continue
    target_text = " or ".join(f"{host}:{port}" for host, port in targets)
    return InternetCheck(False, f"No TCP answer from {target_text}")


@dataclass(frozen=True)
class QuickFixState:
    checked_at: str
    summary: str
    summary_label: str
    interface_name: str | None
    ip_addresses: tuple[str, ...]
    gateway: str | None
    dns_servers: tuple[str, ...]
    wifi: WifiInfo | None
    internet_answers: bool
    internet_detail: str
    notes: tuple[str, ...] = ()

    @property
    def connection_label(self) -> str:
        return SUMMARY_TEXT.get(self.summary, SUMMARY_TEXT["unknown"])

    @property
    def ip_label(self) -> str:
        if not self.ip_addresses:
            return "No IP address detected"
        addresses = ", ".join(self.ip_addresses)
        if self.interface_name:
            return f"{addresses} ({self.interface_name})"
        return addresses

    @property
    def gateway_label(self) -> str:
        return self.gateway or "None detected"

    @property
    def dns_label(self) -> str:
        return ", ".join(self.dns_servers) if self.dns_servers else "None detected"

    @property
    def wifi_name_label(self) -> str:
        if self.wifi is None:
            return "No active Wi-Fi connection"
        ssid = self.wifi.ssid.strip() or "(SSID unavailable)"
        if self.wifi.interface:
            return f'"{ssid}" [{self.wifi.interface}]'
        return f'"{ssid}"'

    @property
    def wifi_signal_label(self) -> str:
        if self.wifi is None:
            return "Not available (no active Wi-Fi)"
        percent = self.wifi.signal_percent
        dbm = self.wifi.signal_dbm
        if percent is not None and dbm is not None:
            return f"{percent}% ({dbm} dBm)"
        if percent is not None:
            return f"{percent}%"
        if dbm is not None:
            return f"{dbm} dBm"
        return "Connected (signal not reported)"

    @property
    def internet_label(self) -> str:
        prefix = "Yes" if self.internet_answers else "No"
        return f"{prefix} - {self.internet_detail}"


def collect_quickfix_state(
    *,
    real: RealNetworkState | None = None,
    runner: Runner | None = None,
    read_text: Reader | None = None,
    connect: Connector | None = None,
    clock: Callable[[], datetime] | None = None,
) -> QuickFixState:
    """Collect the real network details shown by Quick Fix."""
    network = real if real is not None else collect_real_state()
    notes = list(network.notes)
    dns_servers = collect_dns_servers(runner or _default_runner, read_text or _read_file, notes)
    internet = probe_internet(connect)

    active = network.active_interface
    if active is not None:
        ip_addresses = active.ipv4 or active.ipv6
        interface_name: str | None = active.name
    else:
        ip_addresses = ()
        interface_name = None

    checked_at = network.checked_at
    if not checked_at:
        now = clock or (lambda: datetime.now(timezone.utc))
        checked_at = now().astimezone(timezone.utc).isoformat(timespec="seconds")

    return QuickFixState(
        checked_at=checked_at,
        summary=network.summary,
        summary_label=network.summary_label,
        interface_name=interface_name,
        ip_addresses=tuple(ip_addresses),
        gateway=network.gateway,
        dns_servers=dns_servers,
        wifi=network.wifi,
        internet_answers=internet.answers,
        internet_detail=internet.detail,
        notes=tuple(notes),
    )
