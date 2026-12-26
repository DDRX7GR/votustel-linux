"""Read the real network state of this computer.

The probe is read-only. It uses iproute2 JSON output and, when available,
NetworkManager (nmcli) and iw. Every missing tool is reported as "unknown"
rather than being filled with simulated data.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, Sequence

Runner = Callable[[Sequence[str], float], "str | None"]


def default_runner(args: Sequence[str], timeout: float = 2.5) -> str | None:
    """Run a read-only command. Return stdout, or None if it cannot be run."""
    if not shutil.which(args[0]):
        return None
    try:
        proc = subprocess.run(
            list(args),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def _split_nmcli(line: str) -> list[str]:
    """Split nmcli terse output, honouring backslash-escaped colons."""
    parts: list[str] = []
    current: list[str] = []
    escaped = False
    for char in line:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return parts


def _as_int(value: str) -> int | None:
    try:
        return int(value.strip().rstrip("%"))
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class InterfaceInfo:
    name: str
    operstate: str
    mac: str | None
    ipv4: tuple[str, ...]
    ipv6: tuple[str, ...]
    is_wireless: bool
    speed_mbps: int | None = None

    def to_dict(self) -> dict:
        data = asdict(self)
        data["ipv4"] = list(self.ipv4)
        data["ipv6"] = list(self.ipv6)
        return data


@dataclass(frozen=True)
class WifiInfo:
    ssid: str
    signal_percent: int | None
    signal_dbm: int | None = None
    interface: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RealNetworkState:
    checked_at: str
    summary: str
    interfaces: list[InterfaceInfo] = field(default_factory=list)
    default_interface: str | None = None
    gateway: str | None = None
    wifi: WifiInfo | None = None
    nm_state: str | None = None
    nm_connectivity: str | None = None
    nm_devices: list[dict[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    simulated: bool = False

    @property
    def summary_label(self) -> str:
        return SUMMARY_LABELS.get(self.summary, SUMMARY_LABELS["unknown"])

    @property
    def active_interface(self) -> InterfaceInfo | None:
        if self.default_interface:
            for iface in self.interfaces:
                if iface.name == self.default_interface:
                    return iface
        for iface in self.interfaces:
            if iface.name != "lo" and iface.operstate == "up":
                return iface
        return None

    def to_dict(self) -> dict:
        active = self.active_interface
        return {
            "simulated": False,
            "checked_at": self.checked_at,
            "summary": self.summary,
            "summary_label": self.summary_label,
            "default_interface": self.default_interface,
            "gateway": self.gateway,
            "active_interface": active.to_dict() if active else None,
            "interfaces": [iface.to_dict() for iface in self.interfaces],
            "wifi": self.wifi.to_dict() if self.wifi else None,
            "nm_state": self.nm_state,
            "nm_connectivity": self.nm_connectivity,
            "nm_devices": self.nm_devices,
            "notes": list(self.notes),
        }


SUMMARY_LABELS: dict[str, str] = {
    "connected": "Connected (NetworkManager reports full connectivity)",
    "limited": "Limited connectivity (NetworkManager reports a captive portal or limited access)",
    "no-internet": "No internet connectivity (NetworkManager reports none)",
    "route-only": "Interface and default route present; internet reachability was not tested",
    "no-route": "No default route (no active internet path was found)",
    "unknown": "Unknown (network tools returned no usable data)",
}


def _parse_wireless_proc(text: str | None) -> dict[str, tuple[int | None, int | None]]:
    """Parse /proc/net/wireless into interface -> (quality percent, dBm)."""
    result: dict[str, tuple[int | None, int | None]] = {}
    if not text:
        return result
    for line in text.splitlines():
        match = re.match(r"^\s*([^:\s]+):\s+\S+\s+([\d.]+)\s+([-\d.]+)", line)
        if not match:
            continue
        name, quality_raw, level_raw = match.groups()
        try:
            quality = float(quality_raw)
            percent = max(0, min(100, round(quality / 70.0 * 100)))
        except ValueError:
            percent = None
        try:
            dbm = round(float(level_raw))
        except ValueError:
            dbm = None
        result[name] = (percent, dbm)
    return result


class NetworkProbe:
    """Read-only probe with injectable runner and filesystem readers for tests."""

    def __init__(
        self,
        runner: Runner | None = None,
        *,
        wireless_check: Callable[[str], bool] | None = None,
        read_text: Callable[[str], str | None] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._default_runner = runner is None
        self.runner: Runner = runner or default_runner
        self._wireless_check = wireless_check
        self._read_text = read_text or self._read_sysfs
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    @staticmethod
    def _read_sysfs(path: str) -> str | None:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                return handle.read()
        except OSError:
            return None

    def _is_wireless(self, name: str) -> bool:
        if self._wireless_check is not None:
            return self._wireless_check(name)
        return os.path.isdir(f"/sys/class/net/{name}/wireless") or os.path.exists(
            f"/sys/class/net/{name}/phy80211"
        )

    def _speed(self, name: str) -> int | None:
        raw = self._read_text(f"/sys/class/net/{name}/speed")
        if raw is None:
            return None
        value = _as_int(raw.strip())
        return value if value is not None and value > 0 else None

    def _ip_interfaces(self, notes: list[str]) -> list[InterfaceInfo]:
        raw = self.runner(["ip", "-j", "addr", "show"], 2.5)
        if raw is None:
            raw = self.runner(["ip", "-j", "address", "show"], 2.5)
        if not raw:
            notes.append("iproute2 JSON output was not available.")
            return []
        try:
            data = json.loads(raw)
        except ValueError:
            notes.append("iproute2 JSON output could not be parsed.")
            return []
        interfaces: list[InterfaceInfo] = []
        if not isinstance(data, list):
            return interfaces
        for item in data:
            if not isinstance(item, dict) or not item.get("ifname"):
                continue
            name = str(item["ifname"])
            if name == "lo":
                continue
            ipv4: list[str] = []
            ipv6: list[str] = []
            for addr in item.get("addr_info") or []:
                if not isinstance(addr, dict) or "local" not in addr:
                    continue
                if addr.get("family") == "inet":
                    ipv4.append(str(addr["local"]))
                elif addr.get("family") == "inet6" and not str(addr["local"]).startswith("fe80"):
                    ipv6.append(str(addr["local"]))
            interfaces.append(
                InterfaceInfo(
                    name=name,
                    operstate=str(item.get("operstate") or "UNKNOWN").lower(),
                    mac=item.get("address") if isinstance(item.get("address"), str) else None,
                    ipv4=tuple(ipv4),
                    ipv6=tuple(ipv6),
                    is_wireless=self._is_wireless(name),
                    speed_mbps=self._speed(name) if not self._is_wireless(name) else None,
                )
            )
        return interfaces

    def _default_route(self) -> tuple[str | None, str | None]:
        raw = self.runner(["ip", "-j", "route", "show", "default"], 2.5)
        if not raw:
            return None, None
        try:
            data = json.loads(raw)
        except ValueError:
            return None, None
        if isinstance(data, list):
            for route in data:
                if isinstance(route, dict) and route.get("dst") == "default":
                    return route.get("dev"), route.get("gateway")
        return None, None

    def _nm_state(self, notes: list[str]) -> tuple[str | None, str | None, list[dict[str, str]]]:
        if self._default_runner and not shutil.which("nmcli"):
            notes.append("NetworkManager (nmcli) is not installed or not on PATH.")
            return None, None, []
        state = self.runner(["nmcli", "-t", "-f", "STATE", "general"], 2.5)
        connectivity = self.runner(["nmcli", "-t", "general", "connectivity"], 2.5)
        if state is None and connectivity is None:
            notes.append("NetworkManager did not return a state.")
            return None, None, []
        devices: list[dict[str, str]] = []
        raw_devices = self.runner(
            ["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"], 2.5
        )
        if raw_devices:
            for line in raw_devices.splitlines():
                parts = _split_nmcli(line)
                if len(parts) >= 3:
                    devices.append(
                        {
                            "device": parts[0],
                            "type": parts[1],
                            "state": parts[2],
                            "connection": parts[3] if len(parts) > 3 else "",
                        }
                    )
        return (
            state.strip().lower() if state else None,
            connectivity.strip().lower().splitlines()[-1] if connectivity else None,
            devices,
        )

    def _nm_wifi(self) -> WifiInfo | None:
        raw = self.runner(["nmcli", "-t", "-f", "active,ssid,signal", "device", "wifi"], 2.5)
        if not raw:
            return None
        for line in raw.splitlines():
            parts = _split_nmcli(line)
            if len(parts) >= 3 and parts[0].strip().lower() in ("yes", "*"):
                ssid = parts[1].strip()
                if not ssid or ssid == "--":
                    continue
                return WifiInfo(ssid=ssid, signal_percent=_as_int(parts[2]))
        return None

    def _iw_wifi(self, interfaces: list[InterfaceInfo]) -> tuple[WifiInfo | None, str | None]:
        """Return (wifi, matched interface) using iw, then /proc/net/wireless."""
        proc = _parse_wireless_proc(self._read_text("/proc/net/wireless"))
        for iface in interfaces:
            if not iface.is_wireless:
                continue
            raw = self.runner(["iw", "dev", iface.name, "link"], 2.0)
            if raw:
                ssid_match = re.search(r"^\s*SSID:\s*(.+)$", raw, re.M)
                signal_match = re.search(r"^\s*signal:\s*(-?\d+)", raw, re.M)
                if ssid_match:
                    dbm = int(signal_match.group(1)) if signal_match else None
                    return (
                        WifiInfo(
                            ssid=ssid_match.group(1).strip(),
                            signal_percent=None,
                            signal_dbm=dbm,
                            interface=iface.name,
                        ),
                        iface.name,
                    )
            if iface.name in proc:
                percent, dbm = proc[iface.name]
                return (
                    WifiInfo(
                        ssid="(SSID unavailable)",
                        signal_percent=percent,
                        signal_dbm=dbm,
                        interface=iface.name,
                    ),
                    iface.name,
                )
        return None, None

    def collect(self) -> RealNetworkState:
        notes: list[str] = []
        interfaces = self._ip_interfaces(notes)
        default_iface, gateway = self._default_route()
        nm_state, nm_connectivity, nm_devices = self._nm_state(notes)
        wifi = self._nm_wifi()
        if wifi is not None:
            wifi = WifiInfo(
                ssid=wifi.ssid,
                signal_percent=wifi.signal_percent,
                interface=None,
            )
        else:
            wifi, wifi_iface = self._iw_wifi(interfaces)
            if wifi is not None and wifi_iface is not None and wifi.interface is None:
                wifi = WifiInfo(
                    ssid=wifi.ssid,
                    signal_percent=wifi.signal_percent,
                    signal_dbm=wifi.signal_dbm,
                    interface=wifi_iface,
                )
        if wifi is not None and wifi.interface is None and nm_devices:
            for device in nm_devices:
                if device.get("type") == "wifi" and device.get("state", "").startswith("connected"):
                    wifi = WifiInfo(
                        ssid=wifi.ssid,
                        signal_percent=wifi.signal_percent,
                        signal_dbm=wifi.signal_dbm,
                        interface=device.get("device"),
                    )
                    break

        active_any = bool(default_iface) or any(i.operstate == "up" for i in interfaces)
        if nm_connectivity == "full":
            summary = "connected"
        elif nm_connectivity in ("limited", "portal"):
            summary = "limited"
        elif nm_connectivity == "none":
            summary = "no-internet"
        elif default_iface:
            summary = "route-only"
        elif active_any:
            summary = "no-route"
        else:
            summary = "unknown"

        checked_at = self._clock().astimezone(timezone.utc).isoformat(timespec="seconds")
        return RealNetworkState(
            checked_at=checked_at,
            summary=summary,
            interfaces=interfaces,
            default_interface=default_iface,
            gateway=gateway,
            wifi=wifi,
            nm_state=nm_state,
            nm_connectivity=nm_connectivity,
            nm_devices=nm_devices,
            notes=notes,
        )


def collect_real_state() -> RealNetworkState:
    """Convenience wrapper for the default, read-only system probe."""
    return NetworkProbe().collect()
