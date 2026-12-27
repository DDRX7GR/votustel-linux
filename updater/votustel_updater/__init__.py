"""VOTUSTEL Updater: a small manual update checker for VOTUSTEL Linux."""

from .core import (
    DISCLAIMER_LINE,
    ISO_AGE_REMINDER_DAYS,
    PROJECT_URL,
    RESUME_MESSAGE,
    ROUTINE_UPDATE_INTERVAL_DAYS,
    V1_RELEASE_URL,
    UpdateError,
)

__all__ = [
    "DISCLAIMER_LINE",
    "ISO_AGE_REMINDER_DAYS",
    "PROJECT_URL",
    "RESUME_MESSAGE",
    "ROUTINE_UPDATE_INTERVAL_DAYS",
    "V1_RELEASE_URL",
    "UpdateError",
]
