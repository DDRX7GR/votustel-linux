"""Low-priority satirical desktop notifications.

Notifications use the freedesktop notification daemon through notify-send.
They are always labelled "Satire", use low urgency, expire quickly, and never
replace or suppress real system alerts.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from .paths import state_dir

SUMMARY_PREFIX = "Satire: VOTUSTEL"
FOOTER = "Fictional notice. Real system alerts are not affected."

MESSAGES: tuple[str, ...] = (
    "We are experiencing high fictional call volumes. Our pretend hold music is standing by.",
    "Your simulated router has been nominated for a fictional uptime award. It did not attend.",
    "Reminder: your imaginary data rollover expires when you stop thinking about it.",
    "A fictional engineer has glanced at a cabinet near you. No real cable was harmed.",
    "Today's made-up network tip: a window is just a door that has not been trained.",
    "Our fictional outage board is now 100% teal. Teal means everything is fine, probably.",
    "The pretend billing team has applied a loyalty discount to someone else's imaginary account.",
    "Congratulations! You have been upgraded to a fictional plan with more adjectives.",
)


@dataclass(frozen=True)
class ToastPlan:
    summary: str
    body: str
    urgency: str = "low"
    expire_ms: int = 9000
    icon: str = "org.votustel.SupportCentre"
    simulated: bool = True


def message_for_day(day: date | None = None) -> str:
    day = day or datetime.now(timezone.utc).date()
    # Rotate through the bank by calendar day: deterministic and never repeats
    # two days in a row.
    return MESSAGES[day.toordinal() % len(MESSAGES)]


def plan_toast(day: date | None = None) -> ToastPlan:
    return ToastPlan(
        summary=f"{SUMMARY_PREFIX}: high call volumes (fictional)",
        body=f"{message_for_day(day)} {FOOTER}",
    )


def _marker_path() -> Path:
    return state_dir() / "last-toast-date"


def last_shown_date() -> str | None:
    try:
        return _marker_path().read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def mark_shown(day: date | None = None) -> None:
    day = day or datetime.now(timezone.utc).date()
    path = _marker_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(day.isoformat() + "\n", encoding="utf-8")


def send_toast(plan: ToastPlan) -> bool:
    """Send a low-urgency notification. Returns False if notify-send is absent."""
    binary = shutil.which("notify-send")
    if not binary:
        return False
    try:
        proc = subprocess.run(
            [
                binary,
                "--app-name=VOTUSTEL",
                f"--urgency={plan.urgency}",
                f"--expire-time={plan.expire_ms}",
                f"--icon={plan.icon}",
                plan.summary,
                plan.body,
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def run_toast(
    *,
    login: bool = False,
    dry_run: bool = False,
    day: date | None = None,
    force_send: bool = False,
) -> tuple[str, ToastPlan]:
    """Return (status, plan).

    Status is one of: "dry-run", "already-shown", "sent", "notify-send-missing",
    or "failed". A dry run never updates the daily marker.
    """
    day = day or datetime.now(timezone.utc).date()
    plan = plan_toast(day)
    if login and not force_send and last_shown_date() == day.isoformat():
        return "already-shown", plan
    if dry_run:
        return "dry-run", plan
    ok = send_toast(plan)
    binary = shutil.which("notify-send")
    if not binary:
        return "notify-send-missing", plan
    if not ok:
        return "failed", plan
    if login:
        mark_shown(day)
    return "sent", plan


def plan_to_dict(plan: ToastPlan) -> dict:
    return asdict(plan)
