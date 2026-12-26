"""Tests for real network probes and real signal parsing."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from votustel_core.netstate import (
    InterfaceInfo,
    NetworkProbe,
    RealNetworkState,
    WifiInfo,
    _parse_wireless_proc,
    _split_nmcli,
)
from votustel_core.signal import collect_signal_readings, SignalReading
from votustel_core.simulated import (
    STATE_KEYS,
    key_for_label,
    normalize_state_key,
    simulate_state,
    state_labels,
)

FIXED_TIME = datetime(2026, 5, 1, 9, 30, 0, tzinfo=timezone.utc)

IP_ADDR = json.dumps(
    [
        {"ifname": "lo", "operstate": "UNKNOWN", "address": "00:00:00:00:00:00", "addr_info": []},
        {
            "ifname": "enp0s3",
            "operstate": "UP",
            "address": "08:00:27:aa:bb:cc",
            "addr_info": [
                {"family": "inet", "local": "192.168.1.20", "prefixlen": 24},
                {"family": "inet6", "local": "fe80::1", "prefixlen": 64},
                {"family": "inet6", "local": "2001:db8::20", "prefixlen": 64},
            ],
        },
        {
            "ifname": "wlan0",
            "operstate": "UP",
            "address": "aa:bb:cc:dd:ee:ff",
            "addr_info": [{"family": "inet", "local": "192.168.1.21", "prefixlen": 24}],
        },
    ]
)
IP_ROUTE = json.dumps([{"dst": "default", "gateway": "192.168.1.1", "dev": "enp0s3"}])


def _probe_runner(*, nmcli_present=True, connectivity="full", nm_state="connected", wifi="yes:TestNet:72"):
    calls: list[tuple[str, ...]] = []

    def runner(args, timeout):
        key = tuple(args)
        calls.append(key)
        if args[:2] == ["ip", "-j"] and args[2:4] == ["addr", "show"]:
            return IP_ADDR
        if args[:2] == ["ip", "-j"] and args[2:4] == ["route", "show"]:
            return IP_ROUTE
        if args[0] == "nmcli":
            if not nmcli_present:
                return None
            if args[-2:] == ["-f", "STATE"] or "STATE" in args and "general" in args:
                return nm_state
            if "connectivity" in args:
                return connectivity
            if "DEVICE,TYPE,STATE,CONNECTION" in args:
                return (
                    "enp0s3:ethernet:connected:wired\n"
                    "wlan0:wifi:connected:TestNet\n"
                )
            if "active,ssid,signal" in args:
                return wifi
            return None
        if args[0] == "iw":
            if not nmcli_present:
                return None
            return 'Connected to aa:bb:cc:dd:ee:ff\n\tSSID: IWNet\n\tsignal: -55 dBm\n'
        return None

    return runner, calls


def test_probe_uses_real_tools_and_nmcli_connectivity():
    runner, _ = _probe_runner()
    probe = NetworkProbe(
        runner=runner,
        wireless_check=lambda name: name == "wlan0",
        read_text=lambda path: "1000\n" if path.endswith("/enp0s3/speed") else None,
        clock=lambda: FIXED_TIME,
    )
    state = probe.collect()
    assert state.summary == "connected"
    assert state.default_interface == "enp0s3"
    assert state.gateway == "192.168.1.1"
    assert state.wifi is not None
    assert state.wifi.ssid == "TestNet"
    assert state.wifi.signal_percent == 72
    assert state.wifi.interface == "wlan0"  # matched from nmcli device status
    assert state.checked_at == "2026-05-01T09:30:00+00:00"
    eth = next(i for i in state.interfaces if i.name == "enp0s3")
    wlan = next(i for i in state.interfaces if i.name == "wlan0")
    assert eth.ipv4 == ("192.168.1.20",)
    assert eth.ipv6 == ("2001:db8::20",)  # link-local is filtered
    assert eth.speed_mbps == 1000
    assert not eth.is_wireless and wlan.is_wireless
    assert all(iface.name != "lo" for iface in state.interfaces)
    data = state.to_dict()
    assert data["simulated"] is False
    assert data["summary"] == "connected"
    assert data["wifi"]["ssid"] == "TestNet"


def test_probe_without_nmcli_reports_route_only_not_fake_connected():
    runner, _ = _probe_runner(nmcli_present=False)
    probe = NetworkProbe(
        runner=runner,
        wireless_check=lambda name: name == "wlan0",
        read_text=lambda path: None,
        clock=lambda: FIXED_TIME,
    )
    state = probe.collect()
    assert state.summary == "route-only"
    assert state.nm_connectivity is None
    assert state.nm_state is None
    assert state.wifi is None
    assert any("NetworkManager" in note for note in state.notes)
    assert "not tested" in state.summary_label


def test_probe_limited_and_no_internet_and_unknown():
    for connectivity, expected in (("limited", "limited"), ("portal", "limited"), ("none", "no-internet")):
        runner, _ = _probe_runner(connectivity=connectivity)
        probe = NetworkProbe(
            runner=runner,
            wireless_check=lambda name: False,
            read_text=lambda path: None,
            clock=lambda: FIXED_TIME,
        )
        assert probe.collect().summary == expected

    def empty_runner(args, timeout):
        return None

    state = NetworkProbe(
        runner=empty_runner,
        wireless_check=lambda name: False,
        read_text=lambda path: None,
        clock=lambda: FIXED_TIME,
    ).collect()
    assert state.summary == "unknown"
    assert state.interfaces == []
    assert state.active_interface is None
    assert "Unknown" in state.summary_label


def test_probe_ignores_failed_nm_wifi_and_falls_back_to_iw():
    def runner(args, timeout):
        if args[0] == "ip":
            return IP_ADDR if "addr" in args else IP_ROUTE
        if args[0] == "nmcli":
            if args[-2:] == ["-f", "STATE"] or ("STATE" in args and "general" in args):
                return "connected"
            if "connectivity" in args:
                return "unknown"
            return None  # no nmcli wifi list
        if args[0] == "iw" and args[1:3] == ["dev", "wlan0"]:
            return "Connected to aa:bb:cc:dd:ee:ff\n\tSSID: IWNet\n\tsignal: -55 dBm\n"
        return None

    state = NetworkProbe(
        runner=runner,
        wireless_check=lambda name: name == "wlan0",
        read_text=lambda path: None,
        clock=lambda: FIXED_TIME,
    ).collect()
    assert state.summary == "route-only"  # connectivity unknown + default route present
    # The iw fallback must carry real parsed values.
    assert state.wifi is not None
    assert state.wifi.ssid == "IWNet"
    assert state.wifi.signal_dbm == -55
    assert state.wifi.interface == "wlan0"


def test_nmcli_escaping_and_wireless_proc_parsing():
    assert _split_nmcli(r"wlan0:wifi:connected:My\:Network\:5G") == [
        "wlan0",
        "wifi",
        "connected",
        "My:Network:5G",
    ]
    parsed = _parse_wireless_proc(
        "Inter-| sta-|   Quality        |   Discarded packets               | Missed | WE\n"
        " face | tus | link level noise |  nwid  crypt   frag  retry   misc | beacon | 22\n"
        " wlan0: 0000   60.  -50.  -256        0      0      0      0      0        0\n"
    )
    percent, dbm = parsed["wlan0"]
    assert percent == 86
    assert dbm == -50
    assert _parse_wireless_proc(None) == {}


def test_simulated_states_are_five_and_clearly_labelled():
    assert STATE_KEYS == ("connected", "limited", "maintenance", "outage", "no_signal")
    assert len(state_labels()) == 5
    for key in STATE_KEYS:
        status = simulate_state(key, day="2026-05-01")
        assert status.simulated is True
        assert status.reference.startswith("SIM-VTS-")
        assert "SIMULATED" in status.notice
        assert "SIMULATED" in status.restoration or "Simulated" in status.restoration
        assert status.label in state_labels()
        assert key_for_label(status.label) == key
    assert simulate_state("outage", day="2026-05-01") == simulate_state("outage", day="2026-05-01")
    assert simulate_state("outage", day="2026-05-01") != simulate_state("outage", day="2026-05-02")
    assert normalize_state_key("No Signal") == "no_signal"
    assert normalize_state_key("unexpected outage") == "outage"
    assert normalize_state_key("made-up-state") is None


def test_signal_readings_use_real_values_and_do_not_invent_missing_ones():
    state = RealNetworkState(
        checked_at="2026-05-01T09:30:00+00:00",
        summary="connected",
        interfaces=[
            InterfaceInfo("enp0s3", "up", "08:00:27:aa:bb:cc", ("192.168.1.20",), (), False, 1000),
            InterfaceInfo("wlan0", "up", "aa:bb:cc:dd:ee:ff", ("192.168.1.21",), (), True),
            InterfaceInfo("wlan1", "down", "aa:bb:cc:dd:ee:00", (), (), True),
        ],
        default_interface="enp0s3",
        gateway="192.168.1.1",
        wifi=WifiInfo(ssid="TestNet", signal_percent=72, signal_dbm=-51, interface="wlan0"),
    )

    def runner(args, timeout):
        if args[0] == "mmcli" and args[1:] == ["-L"]:
            return "/org/freedesktop/ModemManager1/Modem/0 [Fictional] LTE stick"
        if args[0] == "mmcli" and args[1:] == ["-m", "0"]:
            return "  -------------------------\n  General  | state: registered\n  -------------------------\n  Signal   | signal quality: 64% (recent)\n  -------------------------\n  Signal   | access tech: lte\n"
        return None

    readings = collect_signal_readings(state, runner=runner)
    by_iface = {r.interface: r for r in readings}
    assert by_iface["enp0s3"].kind == "ethernet"
    assert by_iface["enp0s3"].link_speed_mbps == 1000
    assert by_iface["enp0s3"].signal_percent is None  # never invented for Ethernet
    assert by_iface["wlan0"].kind == "wifi"
    assert by_iface["wlan0"].ssid == "TestNet"
    assert by_iface["wlan0"].signal_percent == 72
    assert by_iface["wlan0"].signal_dbm == -51
    assert "signal" in by_iface["wlan1"].summary
    assert by_iface["modem0"].kind == "mobile"
    assert by_iface["modem0"].signal_percent == 64
    assert "lte" in by_iface["modem0"].summary
    assert all(r.simulated is False for r in readings)

    with_real = [SignalReading("eth0", "ethernet", "link up")]
    assert with_real[0].simulated is False
