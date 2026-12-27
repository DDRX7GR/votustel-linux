"""Tests for the simulated US Roaming state machine and fee alerts.

Everything here is local parody state. The config file lives in a temporary
directory and no test touches the real network, real permissions or the system.
"""

from __future__ import annotations

import inspect
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from votustel_core import paths, roaming
from votustel_core.roaming import (
    ACCEPT_LABEL,
    ACCEPTED_MESSAGE,
    CARRIER_DEFAULT,
    CARRIER_ROAMING,
    COOLDOWN_HOURS,
    DECLINE_LABEL,
    DECLINED_MESSAGE,
    FEE_ALERT_MAX_DELAY_SECONDS,
    FEE_ALERT_MIN_DELAY_SECONDS,
    FEE_ALERT_TITLE,
    RESET_MESSAGE,
    ROAMING_NOTICE,
    TARIFF_BODY,
    TARIFF_DIALOG_TITLE,
    TARIFF_HEADER,
    RoamingCooldownError,
    SurpriseRoamingFee,
    accept_tariffs,
    decline_tariffs,
    fee_alert,
    fee_alert_delay,
    fee_alerts_enabled,
    format_cooldown,
    leave_us_roaming,
    maybe_fee_alert,
    request_us_roaming,
    reset_roaming,
    roaming_state,
)

NOW = datetime(2026, 12, 27, 9, 0, 0, tzinfo=timezone.utc)


def test_tariff_dialog_text_and_labels_are_exact_and_simulated():
    assert TARIFF_HEADER == "US Roaming: America's Terrible & Trusted Telco (AT&TT)"
    assert TARIFF_BODY == (
        "Signal: 1 Bar (5G E-ish) | Roaming Tariff: 400% Extra Data Tax. "
        "Accept tariffs to continue roaming?"
    )
    assert ACCEPT_LABEL == "Accept Tariffs"
    assert DECLINE_LABEL == "Decline Tariffs"
    assert "(Simulated)" in TARIFF_DIALOG_TITLE
    assert "(Simulated)" in ROAMING_NOTICE
    assert "(Simulated)" in ACCEPTED_MESSAGE
    assert "(Simulated)" in RESET_MESSAGE
    assert DECLINED_MESSAGE == (
        "Deported from US Roaming — Returning to VOTUSTEL (No Signal) for 24 hours"
    )
    assert CARRIER_DEFAULT == "VOTUSTEL (No Signal)"
    assert CARRIER_ROAMING == "AT&TT (US Roaming)"
    assert COOLDOWN_HOURS == 24


def test_default_state_is_off_and_config_is_under_dot_config_votustel(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    expected = home / ".config" / "votustel" / "roaming.json"
    assert paths.roaming_file() == expected
    assert paths.config_dir() == home / ".config" / "votustel"

    state = roaming_state(now=NOW)
    assert state.carrier == CARRIER_DEFAULT
    assert state.us_roaming_active is False
    assert state.cooldown_active is False
    assert state.cooldown_until is None
    assert state.cooldown_remaining_seconds == 0
    assert state.simulated is True
    assert state.config_path == str(expected)
    assert state.label == "VOTUSTEL (No Signal) (Simulated)"
    assert "(Simulated)" in state.notice
    assert not expected.exists(), "default state must not write a file"
    assert fee_alerts_enabled(state) is False


def test_xdg_config_home_selects_the_roaming_config_file(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert paths.roaming_file() == tmp_path / "xdg" / "votustel" / "roaming.json"


def test_request_shows_tariff_dialog_without_changing_state(tmp_path: Path):
    config = tmp_path / "config" / "votustel" / "roaming.json"
    request = request_us_roaming(now=NOW, path=config)
    assert request.allowed is True
    assert request.dialog_title == TARIFF_DIALOG_TITLE
    assert request.header == TARIFF_HEADER
    assert request.body == TARIFF_BODY
    assert request.accept_label == ACCEPT_LABEL
    assert request.decline_label == DECLINE_LABEL
    assert request.simulated is True
    assert "(Simulated)" in request.notice
    dialog = request.dialog_dict()
    assert dialog["buttons"] == ["Accept Tariffs", "Decline Tariffs"]
    assert dialog["simulated"] is True
    assert request.state.carrier == CARRIER_DEFAULT
    assert request.state.us_roaming_active is False
    assert not config.exists(), "opening the tariff dialog must not store anything"


def test_accept_tariffs_switches_carrier_and_persists_to_config(tmp_path: Path):
    config = tmp_path / "config" / "votustel" / "roaming.json"
    state = accept_tariffs(now=NOW, path=config)
    assert state.carrier == CARRIER_ROAMING
    assert state.us_roaming_active is True
    assert state.cooldown_active is False
    assert state.cooldown_until is None
    assert state.simulated is True
    assert state.label == "AT&TT (US Roaming) (Simulated)"
    assert "(Simulated)" in state.notice
    assert fee_alerts_enabled(state) is True
    assert config.is_file()

    raw = json.loads(config.read_text(encoding="utf-8"))
    assert raw["simulated"] is True
    assert raw["carrier"] == CARRIER_ROAMING
    assert raw["us_roaming"] is True
    assert raw["cooldown_until"] is None
    assert "(Simulated)" in raw["notice"]

    reloaded = roaming_state(now=NOW, path=config)
    assert reloaded.carrier == CARRIER_ROAMING
    assert reloaded.us_roaming_active is True
    assert request_us_roaming(now=NOW, path=config).allowed is True


def test_decline_tariffs_sets_24_hour_cooldown_and_blocks_roaming(tmp_path: Path):
    config = tmp_path / "config" / "votustel" / "roaming.json"
    state = decline_tariffs(now=NOW, path=config)
    expected_until = (NOW + timedelta(hours=24)).isoformat(timespec="seconds")
    assert state.carrier == CARRIER_DEFAULT
    assert state.us_roaming_active is False
    assert state.cooldown_active is True
    assert state.cooldown_until == expected_until
    assert state.cooldown_remaining_seconds == 24 * 60 * 60
    assert state.label == "VOTUSTEL (No Signal) (Simulated)"
    assert state.simulated is True

    raw = json.loads(config.read_text(encoding="utf-8"))
    assert raw["carrier"] == CARRIER_DEFAULT
    assert raw["us_roaming"] is False
    assert raw["cooldown_until"] == expected_until

    later = NOW + timedelta(hours=1)
    reloaded = roaming_state(now=later, path=config)
    assert reloaded.cooldown_active is True
    assert reloaded.cooldown_remaining_seconds == 23 * 60 * 60

    request = request_us_roaming(now=later, path=config)
    assert request.allowed is False
    assert "(Simulated)" in request.message
    assert "cooldown" in request.message.lower()
    assert "23 h 0 min" in request.message
    assert request.state.carrier == CARRIER_DEFAULT
    assert request.show_tariff_dialog is False
    assert request.dialog_dict() is None

    with pytest.raises(RoamingCooldownError):
        accept_tariffs(now=later, path=config)
    after = roaming_state(now=later, path=config)
    assert after.carrier == CARRIER_DEFAULT
    assert after.us_roaming_active is False
    assert after.cooldown_active is True

    # Declining again during the cooldown must not extend it.
    with pytest.raises(RoamingCooldownError):
        decline_tariffs(now=NOW + timedelta(hours=2), path=config)
    after_decline = roaming_state(now=NOW + timedelta(hours=2), path=config)
    assert after_decline.carrier == CARRIER_DEFAULT
    assert after_decline.cooldown_until == expected_until
    assert after_decline.cooldown_remaining_seconds == 22 * 60 * 60


def test_cooldown_expires_after_exactly_24_hours(tmp_path: Path):
    config = tmp_path / "roaming.json"
    decline_tariffs(now=NOW, path=config)

    almost = NOW + timedelta(hours=24) - timedelta(seconds=1)
    state = roaming_state(now=almost, path=config)
    assert state.cooldown_active is True
    assert state.cooldown_remaining_seconds == 1
    assert request_us_roaming(now=almost, path=config).allowed is False

    expired = NOW + timedelta(hours=24)
    state = roaming_state(now=expired, path=config)
    assert state.cooldown_active is False
    assert state.cooldown_remaining_seconds == 0
    assert state.cooldown_until is None
    assert request_us_roaming(now=expired, path=config).allowed is True

    accepted = accept_tariffs(now=expired, path=config)
    assert accepted.carrier == CARRIER_ROAMING
    assert accepted.us_roaming_active is True


def test_reset_roaming_clears_cooldown_and_carrier_immediately(tmp_path: Path):
    config = tmp_path / "config" / "votustel" / "roaming.json"
    decline_tariffs(now=NOW, path=config)
    assert request_us_roaming(now=NOW + timedelta(minutes=5), path=config).allowed is False

    reset = reset_roaming(now=NOW + timedelta(minutes=5), path=config)
    assert reset.carrier == CARRIER_DEFAULT
    assert reset.us_roaming_active is False
    assert reset.cooldown_active is False
    assert reset.cooldown_until is None
    assert reset.cooldown_remaining_seconds == 0
    assert reset.simulated is True
    raw = json.loads(config.read_text(encoding="utf-8"))
    assert raw["cooldown_until"] is None
    assert raw["us_roaming"] is False
    assert raw["carrier"] == CARRIER_DEFAULT

    request = request_us_roaming(now=NOW + timedelta(minutes=5), path=config)
    assert request.allowed is True
    accepted = accept_tariffs(now=NOW + timedelta(minutes=5), path=config)
    assert accepted.carrier == CARRIER_ROAMING
    assert accepted.us_roaming_active is True

    reset_again = reset_roaming(now=NOW + timedelta(minutes=6), path=config)
    assert reset_again.carrier == CARRIER_DEFAULT
    assert reset_again.us_roaming_active is False
    assert reset_again.cooldown_active is False


def test_leave_us_roaming_turns_roaming_off_without_a_cooldown(tmp_path: Path):
    config = tmp_path / "roaming.json"
    accept_tariffs(now=NOW, path=config)
    left = leave_us_roaming(now=NOW + timedelta(minutes=1), path=config)
    assert left.carrier == CARRIER_DEFAULT
    assert left.us_roaming_active is False
    assert left.cooldown_active is False
    assert request_us_roaming(now=NOW + timedelta(minutes=1), path=config).allowed is True


def test_corrupt_or_unknown_config_falls_back_safely(tmp_path: Path):
    config = tmp_path / "roaming.json"
    config.write_text("{not valid json", encoding="utf-8")
    state = roaming_state(now=NOW, path=config)
    assert state.carrier == CARRIER_DEFAULT
    assert state.cooldown_active is False

    config.write_text(json.dumps(["not", "a", "dict"]), encoding="utf-8")
    assert roaming_state(now=NOW, path=config).carrier == CARRIER_DEFAULT

    config.write_text(
        json.dumps({"carrier": "Some Real Carrier", "cooldown_until": "not-a-date"}),
        encoding="utf-8",
    )
    state = roaming_state(now=NOW, path=config)
    assert state.carrier == CARRIER_DEFAULT
    assert state.us_roaming_active is False
    assert state.cooldown_active is False
    assert state.cooldown_until is None


def test_fee_alerts_are_simulated_harmless_and_dismissible():
    seen_messages: set[str] = set()
    for seed in range(25):
        alert = fee_alert(random.Random(seed))
        assert isinstance(alert, SurpriseRoamingFee)
        assert alert.title == FEE_ALERT_TITLE
        assert "Surprise Roaming Fee" in alert.title
        assert "(Simulated)" in alert.title
        assert alert.simulated is True
        assert alert.dismissible is True
        assert "(Simulated)" in alert.notice
        assert "No real charge" in alert.message or "harmless parody" in alert.message.lower()
        seen_messages.add(alert.message)
    assert fee_alert(random.Random(4)) == fee_alert(random.Random(4))
    assert len(seen_messages) > 1, "fee alerts should vary between random intervals"


def test_fee_alert_delay_is_a_random_bounded_interval():
    delays = set()
    for seed in range(30):
        delay = fee_alert_delay(random.Random(seed))
        assert isinstance(delay, int)
        assert FEE_ALERT_MIN_DELAY_SECONDS <= delay <= FEE_ALERT_MAX_DELAY_SECONDS
        delays.add(delay)
    assert len(delays) > 1, "fee alert intervals should be random"
    assert fee_alert_delay(random.Random(7)) == fee_alert_delay(random.Random(7))
    with pytest.raises(ValueError):
        fee_alert_delay(min_seconds=0)
    with pytest.raises(ValueError):
        fee_alert_delay(min_seconds=30, max_seconds=10)


def test_maybe_fee_alert_only_fires_while_simulated_roaming_is_on(tmp_path: Path):
    config = tmp_path / "roaming.json"
    off_state = roaming_state(now=NOW, path=config)
    assert maybe_fee_alert(off_state, random.Random(1), chance=1.0) is None

    on_state = accept_tariffs(now=NOW, path=config)
    assert fee_alerts_enabled(on_state) is True
    never = maybe_fee_alert(on_state, random.Random(1), chance=0.0)
    assert never is None
    alert = maybe_fee_alert(on_state, random.Random(1), chance=1.0)
    assert alert is not None
    assert "(Simulated)" in alert.title
    assert alert.dismissible is True
    # A seeded generator repeats the same outcome.
    assert maybe_fee_alert(on_state, random.Random(9)) == maybe_fee_alert(on_state, random.Random(9))

    left = leave_us_roaming(now=NOW + timedelta(minutes=1), path=config)
    assert maybe_fee_alert(left, random.Random(1), chance=1.0) is None


def test_format_cooldown_reads_naturally():
    assert format_cooldown(24 * 60 * 60) == "24 h 0 min"
    assert format_cooldown(23 * 60 * 60 + 59 * 60) == "23 h 59 min"
    assert format_cooldown(14 * 60 + 5) == "14 min 5 s"
    assert format_cooldown(9) == "9 s"
    assert format_cooldown(0) == "0 s"


def test_roaming_module_cannot_touch_real_network_permissions_or_system():
    source = inspect.getsource(roaming)
    for forbidden in (
        "subprocess",
        "socket",
        "urllib",
        "requests",
        "http.client",
        "pkexec",
        "systemctl",
        "nmcli",
        "os.system",
        "Popen",
        "chmod",
        "chown",
        "pwd",
        "crypt",
    ):
        assert forbidden not in source, f"roaming.py must not use {forbidden}"
    # The only file it writes is the local user config file passed to it.
    assert "os.replace" in source
    assert "roaming_file" in source
