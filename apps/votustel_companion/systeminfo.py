"""Read-only system information for the companion API."""

from __future__ import annotations

import os
import shutil
import socket
import time
from typing import Any

from votustel_core.identity import DISPLAY_VERSION, VERSION


def _uptime_seconds() -> int | None:
    try:
        return int(float(open("/proc/uptime", encoding="utf-8").read().split()[0]))
    except (OSError, ValueError, IndexError):
        return None


def _meminfo() -> dict[str, int | None]:
    values: dict[str, int] = {}
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                key, _, rest = line.partition(":")
                parts = rest.split()
                if parts and parts[0].isdigit():
                    values[key] = int(parts[0]) * 1024
    except OSError:
        return {"total_bytes": None, "available_bytes": None, "used_bytes": None, "percent": None}
    total = values.get("MemTotal")
    available = values.get("MemAvailable", values.get("MemFree"))
    if not total or available is None:
        return {"total_bytes": total, "available_bytes": None, "used_bytes": None, "percent": None}
    used = max(0, total - available)
    return {
        "total_bytes": total,
        "available_bytes": available,
        "used_bytes": used,
        "percent": round(used * 100 / total, 1),
    }


def _cpu_usage(sample_seconds: float = 0.15) -> float | None:
    def sample() -> tuple[int, int] | None:
        try:
            with open("/proc/stat", encoding="utf-8") as handle:
                first = handle.readline().split()
            if not first or first[0] != "cpu":
                return None
            parts = [int(x) for x in first[1:]]
            idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
            total = sum(parts)
            return total, idle
        except (OSError, ValueError, IndexError):
            return None

    first = sample()
    if first is None:
        return None
    time.sleep(max(0.0, min(sample_seconds, 0.5)))
    second = sample()
    if second is None:
        return None
    total_delta = second[0] - first[0]
    idle_delta = second[1] - first[1]
    if total_delta <= 0:
        return None
    return round(max(0.0, min(100.0, (total_delta - idle_delta) * 100 / total_delta)), 1)


def connection_quality(rssi_dbm: int | None, link_speed_mbps: int | None) -> dict[str, Any]:
    """Report quality only when the phone supplies a real measurement."""
    if rssi_dbm is not None and -120 <= rssi_dbm <= 0:
        if rssi_dbm >= -55:
            level = "excellent"
        elif rssi_dbm >= -67:
            level = "good"
        elif rssi_dbm >= -75:
            level = "fair"
        else:
            level = "weak"
        return {"level": level, "rssi_dbm": rssi_dbm, "link_speed_mbps": link_speed_mbps}
    return {"level": "unknown", "rssi_dbm": rssi_dbm, "link_speed_mbps": link_speed_mbps}


def installed_votustel_version() -> tuple[str, str]:
    """Return (version, source). No package call is needed for the version.

    The stable releases read the installed package in the Updater. For display
    here the identity module is authoritative for this source tree, and a
    dpkg-query lookup is only a fallback check when it disagrees.
    """
    return VERSION, "votustel_core.identity"


def collect_system_info(transport: str, rssi_dbm: int | None = None, link_speed_mbps: int | None = None) -> dict[str, Any]:
    try:
        usage = shutil.disk_usage("/")
        storage = {
            "total_bytes": usage.total,
            "free_bytes": usage.free,
            "used_bytes": usage.used,
            "percent": round(usage.used * 100 / usage.total, 1) if usage.total else None,
        }
    except OSError:
        storage = {"total_bytes": None, "free_bytes": None, "used_bytes": None, "percent": None}
    return {
        "hostname": socket.gethostname(),
        "version": DISPLAY_VERSION,
        "version_source": "votustel_core.identity",
        "os_name": "VOTUSTEL Linux",
        "uptime_seconds": _uptime_seconds(),
        "cpu_percent": _cpu_usage(),
        "memory": _meminfo(),
        "storage": storage,
        "connection": {"method": transport, **connection_quality(rssi_dbm, link_speed_mbps)},
        "generated_at": int(time.time()),
    }
