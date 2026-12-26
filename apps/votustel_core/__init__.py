"""Shared logic for VOTUSTEL Linux apps and command-line tools.

This package is deliberately free of third-party Python dependencies so the
command-line utilities work on a minimal Ubuntu system. The GTK apps use the
system PyGObject bindings, but all measurable and testable logic lives here.
"""

from .identity import CODENAME, DISPLAY_VERSION, VERSION

__all__ = ["CODENAME", "DISPLAY_VERSION", "VERSION"]
