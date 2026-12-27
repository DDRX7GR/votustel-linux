"""VOTUSTEL Mobile Companion desktop service.

Local-only companion service for the Android app. It shares the same JSON API
over HTTPS on the local network and over an encrypted Bluetooth byte stream.
"""

from __future__ import annotations

from votustel_core.identity import DISPLAY_VERSION, VERSION

SERVICE_NAME = "votustel-companiond"
COMPANION_VERSION = "1.0.0"
PROTOCOL_VERSION = 1
DEFAULT_PORT = 38465
BT_UUID = "6f1c6f8e-5b8a-4f0e-9e3d-7c2b1a0d4e51"
MDNS_SERVICE = "_votustel._tcp.local."
DISCLAIMER = (
    "SIMULATED telco branding, free non-commercial fan project, not affiliated "
    "with Vodafone, Optus or Telstra"
)

__all__ = [
    "DISCLAIMER",
    "SERVICE_NAME",
    "COMPANION_VERSION",
    "PROTOCOL_VERSION",
    "DEFAULT_PORT",
    "BT_UUID",
    "MDNS_SERVICE",
    "VERSION",
    "DISPLAY_VERSION",
]
