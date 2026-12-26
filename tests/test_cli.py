"""End-to-end tests for the installed command names via subprocess."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin"


def _env(tmp_path: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "HOME": str(tmp_path / "home"),
            "XDG_CONFIG_HOME": str(tmp_path / "config"),
            "XDG_STATE_HOME": str(tmp_path / "state"),
            "NO_COLOR": "1",
            "LC_ALL": "C.UTF-8",
        }
    )
    if extra:
        env.update(extra)
    return env


def run_cli(tmp_path: Path, name: str, *args: str, env_extra: dict[str, str] | None = None):
    env = _env(tmp_path, env_extra)
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [sys.executable, str(BIN / name), *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_all_command_help_and_launcher_help(tmp_path: Path):
    for name in (
        "votustel-status",
        "votustel-support",
        "votustel-signal",
        "votustel-outage",
        "votustel-speedtest",
        "votustel-toast",
        "votustel-about",
    ):
        proc = run_cli(tmp_path, name, "--help")
        assert proc.returncode == 0, (name, proc.stderr)
        assert "usage:" in proc.stdout.lower()
    proc = run_cli(tmp_path, "votustel", "--help")
    assert proc.returncode == 0
    for command in ("status", "support", "signal", "outage", "speedtest", "toast", "about"):
        assert command in proc.stdout
    proc = run_cli(tmp_path, "votustel", "--version")
    assert proc.returncode == 0
    assert 'VOTUSTEL Linux 1.0.1 "kit"' in proc.stdout


def test_status_json_saves_state_and_launcher_reuses_it(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-status", "--state", "no-signal", "--save", "--json")
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["tool"] == "votustel-status"
    assert payload["simulated"] is True
    assert payload["simulated_status"]["key"] == "no_signal"
    assert payload["simulated_status"]["simulated"] is True
    assert "SIMULATED" in payload["simulated_status"]["notice"]
    assert payload["real"]["simulated"] is False
    assert payload["real"]["summary"] in {
        "connected",
        "limited",
        "no-internet",
        "route-only",
        "no-route",
        "unknown",
    }
    assert (tmp_path / "config" / "votustel" / "state.json").exists()

    proc2 = run_cli(tmp_path, "votustel", "status", "--json")
    assert proc2.returncode == 0
    payload2 = json.loads(proc2.stdout)
    assert payload2["simulated_status"]["key"] == "no_signal"

    # A selected state without --save does not overwrite the saved one.
    proc3 = run_cli(tmp_path, "votustel-status", "--state", "outage", "--json")
    assert json.loads(proc3.stdout)["simulated_status"]["key"] == "outage"
    proc4 = run_cli(tmp_path, "votustel-status", "--json")
    assert json.loads(proc4.stdout)["simulated_status"]["key"] == "no_signal"


def test_status_text_keeps_simulated_and_real_sections_distinct(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-status", "--state", "maintenance")
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout
    assert "REAL CONNECTION (read from this computer)" in out
    assert "SIMULATED VOTUSTEL STATUS - not your real connection" in out
    assert "Maintenance in progress [SIMULATED]" in out
    assert "does not describe or change your real network" in out
    assert out.index("REAL CONNECTION") < out.index("SIMULATED VOTUSTEL STATUS")
    # No ANSI escapes in a pipe.
    assert "\033[" not in out


def test_status_save_without_state_is_an_error(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-status", "--save")
    assert proc.returncode == 2
    assert "--save needs --state" in proc.stderr
    proc = run_cli(tmp_path, "votustel-status", "--state", "not-a-state")
    assert proc.returncode == 2
    assert "unknown state" in proc.stderr


def test_support_cli_json_actions_and_seed(tmp_path: Path):
    overview = run_cli(tmp_path, "votustel-support", "--json")
    assert overview.returncode == 0
    data = json.loads(overview.stdout)
    assert data["simulated"] is True
    assert "SATIRE" in data["notice"]
    assert len(data["queues"]) == 5

    join1 = run_cli(tmp_path, "votustel-support", "--join", "outages", "--seed", "7", "--json")
    join2 = run_cli(tmp_path, "votustel-support", "--join", "outages", "--seed", "7", "--json")
    assert join1.returncode == 0 and join2.returncode == 0
    ticket = json.loads(join1.stdout)["ticket"]
    ticket2 = json.loads(join2.stdout)["ticket"]
    # Everything except the real timestamp must repeat for the same seed.
    assert {k: v for k, v in ticket.items() if k != "joined_at"} == {
        k: v for k, v in ticket2.items() if k != "joined_at"
    }
    assert ticket["reference"].startswith("SIM-Q-OUT-")
    assert ticket["simulated"] is True

    reply = run_cli(tmp_path, "votustel-support", "--message", "I want to cancel", "--seed", "3", "--json")
    reply_data = json.loads(reply.stdout)
    assert "Fictional automated reply" in reply_data["reply"]
    assert "real support agent" in reply_data["reply"]

    plan = run_cli(tmp_path, "votustel-support", "--troubleshoot", "no-internet", "--json")
    plan_data = json.loads(plan.stdout)["plan"]
    assert plan_data["simulated"] is True
    assert len(plan_data["steps"]) >= 5

    bad = run_cli(tmp_path, "votustel-support", "--troubleshoot", "real-problem", "--json")
    assert bad.returncode == 2
    assert "Unknown issue" in bad.stderr

    both = run_cli(tmp_path, "votustel-support", "--join", "outages", "--message", "hi")
    assert both.returncode == 2
    assert "one action at a time" in both.stderr


def test_support_cli_text_and_interactive_chat(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-support", "--troubleshoot", "bill-shock", "--seed", "2")
    assert proc.returncode == 0
    assert "SATIRE ONLY" in proc.stdout
    assert "The Fictional Bill Calming Assistant" in proc.stdout
    proc = run_cli(tmp_path, "votustel-support", "--join", "billing", "--seed", "2")
    assert "Joined fictional queue" in proc.stdout
    assert "high call volumes" in proc.stdout

    env = _env(tmp_path)
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    chat = subprocess.run(
        [sys.executable, str(BIN / "votustel-support"), "--chat", "--seed", "4"],
        cwd=str(ROOT),
        env=env,
        input="hello\nmy internet is down\nquit\n",
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert chat.returncode == 0, chat.stderr
    assert "SATIRE ONLY" in chat.stdout
    assert "Leaving" not in chat.stdout
    assert "Thank you for choosing VOTUSTEL" in chat.stdout
    assert "Fictional automated reply" in chat.stdout


def test_signal_cli_json_is_real_only(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-signal", "--json")
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["tool"] == "votustel-signal"
    assert data["simulated"] is False
    assert isinstance(data["readings"], list)
    for reading in data["readings"]:
        assert reading["simulated"] is False
        assert reading["kind"] in {"wifi", "ethernet", "mobile"}
    text = run_cli(tmp_path, "votustel-signal")
    assert text.returncode == 0
    assert "real data only" in text.stdout.lower() or "real data only" in text.stdout


def test_outage_report_and_listing(tmp_path: Path):
    proc = run_cli(
        tmp_path,
        "votustel-outage",
        "--report",
        "--state",
        "outage",
        "--note",
        "A fictional cable looked tired.",
        "--json",
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    report_path = Path(data["report_path"])
    assert report_path.exists()
    assert report_path.is_relative_to(tmp_path / "state" / "votustel" / "reports")
    text = report_path.read_text(encoding="utf-8")
    assert "# VOTUSTEL Outage Report (SIMULATED)" in text
    assert "Unexpected outage [SIMULATED]" in text
    assert "A fictional cable looked tired." in text
    assert "## Real connection observed on this computer" in text
    assert str(report_path) == data["report_path"]

    listing = run_cli(tmp_path, "votustel-outage", "--list", "--json")
    assert listing.returncode == 0
    listed = json.loads(listing.stdout)
    assert listed["reports"] == [str(report_path)]

    empty = run_cli(tmp_path, "votustel-outage", "--list")
    assert empty.returncode == 0
    assert "Local VOTUSTEL outage reports" in empty.stdout


def test_outage_board_json(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-outage", "--seed", "12", "--json")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["simulated"] is True
    assert "SIMULATED OUTAGE BOARD" in data["notice"]
    assert len(data["incidents"]) == 5
    assert all(item["simulated"] is True for item in data["incidents"])
    again = run_cli(tmp_path, "votustel-outage", "--seed", "12", "--json")
    assert json.loads(again.stdout) == data


def test_outage_report_uses_saved_state_by_default(tmp_path: Path):
    run_cli(tmp_path, "votustel-status", "--state", "limited", "--save")
    proc = run_cli(tmp_path, "votustel-outage", "--report", "--json")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["simulated_status"]["key"] == "limited"
    assert "Limited connectivity [SIMULATED]" in Path(data["report_path"]).read_text(encoding="utf-8")


def test_toast_cli_dry_run_and_daily_dedupe_with_fake_notify_send(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-toast", "--login", "--dry-run", "--json")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["status"] == "dry-run"
    assert data["summary"].startswith("Satire: VOTUSTEL")
    assert data["body"].endswith("Real system alerts are not affected.")
    assert data["urgency"] == "low"

    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    log = tmp_path / "notify.log"
    fake = fakebin / "notify-send"
    fake.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" >> {log}\nexit 0\n", encoding="utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    path = f"{fakebin}:{os.environ.get('PATH', '')}"

    first = run_cli(tmp_path, "votustel-toast", "--login", "--json", env_extra={"PATH": path})
    assert first.returncode == 0, first.stderr
    assert json.loads(first.stdout)["status"] == "sent"
    assert log.exists()
    sent_args = log.read_text(encoding="utf-8")
    assert "--urgency=low" in sent_args
    assert "Satire: VOTUSTEL" in sent_args
    assert "Fictional notice. Real system alerts are not affected." in sent_args

    second = run_cli(tmp_path, "votustel-toast", "--login", "--json", env_extra={"PATH": path})
    assert json.loads(second.stdout)["status"] == "already-shown"
    assert log.read_text(encoding="utf-8") == sent_args  # no second notification

    forced = run_cli(tmp_path, "votustel-toast", "--login", "--force", "--json", env_extra={"PATH": path})
    assert json.loads(forced.stdout)["status"] == "sent"
    assert log.read_text(encoding="utf-8").count("Satire: VOTUSTEL") == 2


def test_speedtest_failure_is_honest_and_invents_nothing(tmp_path: Path):
    proc = run_cli(
        tmp_path,
        "votustel-speedtest",
        "--server",
        "http://127.0.0.1:1",
        "--download-bytes",
        "1000",
        "--upload-bytes",
        "1000",
        "--latency-samples",
        "1",
        "--json",
        "--quiet",
    )
    assert proc.returncode == 1
    data = json.loads(proc.stdout)
    assert data["ok"] is False
    assert data["simulated"] is False
    assert "result" not in data
    assert "No result was invented" in data["notice"]
    assert "failed" in data["error"].lower()


def test_about_cli(tmp_path: Path):
    proc = run_cli(tmp_path, "votustel-about", "--json")
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["name"] == "VOTUSTEL Linux"
    assert data["codename"] == "kit"
    assert data["version"] == "1.0.1"
    assert "not affiliated" in data["disclaimer"]
    assert "Ubuntu 24.04 LTS" in data["base"]
    assert "permission" in data["data_safety_note"]
