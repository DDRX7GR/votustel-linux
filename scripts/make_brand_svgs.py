#!/usr/bin/env python3
"""Generate VOTUSTEL's original SVG artwork and theme templates.

Everything here is drawn from code with simple shapes and gradients so the
artwork is original, reproducible, and free of any third-party marks. Run:

    python3 scripts/make_brand_svgs.py

The PNG assets used by GRUB, Plymouth, Calamares, GDM, and GNOME are rendered
from these SVGs by scripts/render-assets.mjs.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRANDING = ROOT / "branding"

NAVY_950 = "#030812"
NAVY_900 = "#071426"
NAVY_800 = "#0b1f38"
NAVY_700 = "#102c4c"
NAVY_600 = "#183f66"
LINE = "#274a6e"
TEAL = "#2dd4bf"
TEAL_BRIGHT = "#5eead4"
TEAL_DIM = "#0f766e"
AMBER = "#f6b84b"
AMBER_SOFT = "#fcd38a"
WHITE = "#f4f8fc"
MIST = "#a9bfd6"
MUTED = "#6f8aa6"


def save(relative: str, text: str) -> None:
    path = BRANDING / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")


def svg_open(width: int, height: int, viewbox: str | None = None, extra: str = "") -> str:
    vb = viewbox or f"0 0 {width} {height}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="{vb}" {extra}>'
    )


# ---------------------------------------------------------------------------
# Logo mark and wordmark
# ---------------------------------------------------------------------------

def mark_group(prefix: str) -> str:
    """Original VOTUSTEL mark: a split-colour V with a suspended amber packet."""
    return f"""
  <defs>
    <linearGradient id="{prefix}-navy" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#143a61"/>
      <stop offset="0.5" stop-color="#0b1f38"/>
      <stop offset="1" stop-color="#040c19"/>
    </linearGradient>
    <linearGradient id="{prefix}-teal" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{TEAL_BRIGHT}"/>
      <stop offset="1" stop-color="#14b8a6"/>
    </linearGradient>
    <linearGradient id="{prefix}-amber" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{AMBER_SOFT}"/>
      <stop offset="1" stop-color="{AMBER}"/>
    </linearGradient>
    <radialGradient id="{prefix}-glow" cx="30%" cy="18%" r="85%">
      <stop offset="0" stop-color="#5eead4" stop-opacity="0.32"/>
      <stop offset="0.55" stop-color="#2dd4bf" stop-opacity="0.05"/>
      <stop offset="1" stop-color="#2dd4bf" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="8" y="8" width="240" height="240" rx="56" fill="url(#{prefix}-navy)"/>
  <rect x="10" y="10" width="236" height="236" rx="54" fill="url(#{prefix}-glow)"/>
  <rect x="8" y="8" width="240" height="240" rx="56" fill="none" stroke="{LINE}" stroke-width="3"/>
  <path d="M 76 80 L 128 181" fill="none" stroke="{WHITE}" stroke-width="25" stroke-linecap="round"/>
  <path d="M 128 181 L 180 80" fill="none" stroke="url(#{prefix}-teal)" stroke-width="25" stroke-linecap="round"/>
  <circle cx="128" cy="56" r="27" fill="none" stroke="{AMBER}" stroke-width="3" opacity="0.42"/>
  <circle cx="128" cy="56" r="16.5" fill="url(#{prefix}-amber)"/>
"""


def wordmark_paths(color: str = WHITE, stroke: float = 14.0) -> str:
    """A hand-built monoline wordmark for VOTUSTEL in a 666 x 68 box."""
    letters = [
        "M 0 0 L 32 68 L 64 0",  # V
        None,  # O
        "M 0 0 H 68 M 34 0 V 68",  # T
        "M 0 0 V 38 C 0 78 64 78 64 38 V 0",  # U
        "M 62 13 C 52 -2 10 -2 6 16 C 2 34 64 32 64 52 C 64 72 12 72 0 56",  # S
        "M 0 0 H 68 M 34 0 V 68",  # T
        "M 58 0 H 0 V 68 H 60 M 0 36 H 48",  # E
        "M 0 0 V 68 H 56",  # L
    ]
    parts = []
    x = 0.0
    for index, path in enumerate(letters):
        if path is None:
            parts.append(
                f'<rect x="{x:.1f}" y="0" width="64" height="68" rx="30" '
                f'fill="none" stroke="{color}" stroke-width="{stroke}"/>'
            )
        else:
            parts.append(
                f'<path d="{path}" transform="translate({x:.1f} 0)" fill="none" '
                f'stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" '
                f'stroke-linejoin="round"/>'
            )
        x += 86.0
    return "\n  ".join(parts)


def make_logos() -> None:
    save(
        "logo/votustel-mark.svg",
        f"""{svg_open(256, 256)}
{mark_group("vtmark")}
</svg>""",
    )
    save(
        "logo/votustel-logo.svg",
        f"""{svg_open(960, 240)}
  <g transform="translate(18 20) scale(0.8)">
  {mark_group("vtlogo")}
  </g>
  <g transform="translate(252 86)">
  {wordmark_paths()}
  </g>
</svg>""",
    )
    save(
        "logo/votustel-wordmark.svg",
        f"""{svg_open(700, 100, "0 0 680 84")}
  <g transform="translate(4 8)">
  {wordmark_paths(WHITE, 14)}
  </g>
</svg>""",
    )
    # Lockups sized for GNOME's About page pixmaps. The "light" file uses dark
    # lettering for light backgrounds; the "dark" file uses white lettering.
    save(
        "pixmaps/votustel-logo-light.svg",
        f"""{svg_open(260, 91)}
  <g transform="translate(4 15) scale(0.235)">
  {mark_group("vtpxlight")}
  </g>
  <g transform="translate(74 37) scale(0.264)">
  {wordmark_paths(NAVY_900, 14)}
  </g>
</svg>""",
    )
    save(
        "pixmaps/votustel-logo-dark.svg",
        f"""{svg_open(256, 89)}
  <g transform="translate(2 14) scale(0.23)">
  {mark_group("vtpxdark")}
  </g>
  <g transform="translate(70 36) scale(0.26)">
  {wordmark_paths(WHITE, 14)}
  </g>
</svg>""",
    )
    save(
        "pixmaps/ubuntu-logo.svg",
        f"""{svg_open(32, 32)}
  <g transform="scale(0.125)">
  {mark_group("vtpxmark")}
  </g>
</svg>""",
    )


# ---------------------------------------------------------------------------
# App and installer icons (128 x 128, consistent navy tile)
# ---------------------------------------------------------------------------

def _icon_open() -> str:
    return f"""{svg_open(128, 128)}
  <defs>
    <linearGradient id="tile" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#18426c"/>
      <stop offset="0.55" stop-color="#0c2140"/>
      <stop offset="1" stop-color="#050f1f"/>
    </linearGradient>
    <radialGradient id="tileglow" cx="28%" cy="16%" r="90%">
      <stop offset="0" stop-color="#5eead4" stop-opacity="0.25"/>
      <stop offset="0.6" stop-color="#2dd4bf" stop-opacity="0.04"/>
      <stop offset="1" stop-color="#2dd4bf" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="4" y="4" width="120" height="120" rx="28" fill="url(#tile)"/>
  <rect x="5" y="5" width="118" height="118" rx="27" fill="url(#tileglow)"/>
  <rect x="4" y="4" width="120" height="120" rx="28" fill="none" stroke="{LINE}" stroke-width="2.5"/>
"""


def make_icons() -> None:
    save(
        "icons/org.votustel.NetworkStatus.svg",
        _icon_open()
        + f"""
  <path d="M 32 73 A 39 39 0 0 1 96 73" fill="none" stroke="{TEAL}" stroke-width="8" stroke-linecap="round" opacity="0.35"/>
  <path d="M 43 82 A 25 25 0 0 1 85 82" fill="none" stroke="{TEAL}" stroke-width="8" stroke-linecap="round" opacity="0.7"/>
  <path d="M 53 91 A 12 12 0 0 1 75 91" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="8" stroke-linecap="round"/>
  <circle cx="64" cy="101" r="6" fill="{WHITE}"/>
  <circle cx="98" cy="31" r="8" fill="{AMBER}"/>
  <circle cx="98" cy="31" r="13" fill="none" stroke="{AMBER}" stroke-width="2" opacity="0.5"/>
</svg>""",
    )
    save(
        "icons/org.votustel.SupportCentre.svg",
        _icon_open()
        + f"""
  <path d="M 31 68 V 58 A 33 33 0 0 1 97 58 V 68" fill="none" stroke="{WHITE}" stroke-width="8" stroke-linecap="round"/>
  <rect x="23" y="61" width="17" height="29" rx="8.5" fill="{TEAL}"/>
  <rect x="88" y="61" width="17" height="29" rx="8.5" fill="{TEAL}"/>
  <path d="M 95 86 C 93 99 81 103 67 103" fill="none" stroke="{AMBER}" stroke-width="6" stroke-linecap="round"/>
  <circle cx="63" cy="103" r="6.5" fill="{AMBER}"/>
  <circle cx="64" cy="45" r="5" fill="{TEAL_BRIGHT}"/>
</svg>""",
    )
    save(
        "icons/org.votustel.SpeedTest.svg",
        _icon_open()
        + f"""
  <path d="M 27 84 A 39 39 0 1 1 101 84" fill="none" stroke="#2b4d6d" stroke-width="9" stroke-linecap="round"/>
  <path d="M 27 84 A 39 39 0 0 1 86 43" fill="none" stroke="{TEAL}" stroke-width="9" stroke-linecap="round"/>
  <path d="M 40 72 L 44 75 M 41 55 L 46 54 M 64 45 L 64 50 M 84 73 L 80 76" stroke="{WHITE}" stroke-width="4" stroke-linecap="round"/>
  <path d="M 64 82 L 85 60" fill="none" stroke="{AMBER}" stroke-width="7" stroke-linecap="round"/>
  <circle cx="64" cy="82" r="8" fill="{WHITE}"/>
  <circle cx="64" cy="82" r="3.5" fill="{NAVY_800}"/>
</svg>""",
    )
    save(
        "icons/org.votustel.QuickFix.svg",
        _icon_open()
        + f"""
  <path d="M 24 63 A 47 47 0 0 1 88 29" fill="none" stroke="#2b4d6d" stroke-width="8" stroke-linecap="round"/>
  <path d="M 37 76 A 31 31 0 0 1 79 47" fill="none" stroke="{TEAL}" stroke-width="8" stroke-linecap="round"/>
  <circle cx="53" cy="90" r="7" fill="{WHITE}"/>
  <path d="M 56 94 L 88 65" fill="none" stroke="{AMBER}" stroke-width="11" stroke-linecap="round"/>
  <path d="M 94 38 A 18 18 0 1 1 110 63" fill="none" stroke="{AMBER}" stroke-width="10" stroke-linecap="round"/>
</svg>""",
    )
    save(
        "icons/org.votustel.Installer.svg",
        _icon_open()
        + f"""
  <path d="M 64 25 V 74" fill="none" stroke="{WHITE}" stroke-width="10" stroke-linecap="round"/>
  <path d="M 43 55 L 64 76 L 85 55" fill="none" stroke="{WHITE}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M 30 84 V 96 H 98 V 84" fill="none" stroke="{TEAL}" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="98" cy="31" r="7" fill="{AMBER}"/>
</svg>""",
    )
    # A generic logo icon so panels and menus can show the VOTUSTEL mark.
    save(
        "icons/votustel-logo.svg",
        f"""{svg_open(256, 256)}
{mark_group("vticon")}
</svg>""",
    )
    # GNOME's distributor logo fallback used by About and system panels.
    save(
        "icons/distributor-logo.svg",
        f"""{svg_open(256, 256)}
{mark_group("vtdist")}
</svg>""",
    )
    save(
        "icons/start-here.svg",
        f"""{svg_open(256, 256)}
{mark_group("vtstart")}
</svg>""",
    )
    # Symbolic Show Apps icon for Ubuntu Dock and the app grid. The theme maps
    # this source over Yaru's view-app-grid-ubuntu-symbolic symlink (the white
    # Ubuntu circle-of-friends) and the generic view-app-grid-symbolic icon.
    save(
        "icons/show-apps-symbolic.svg",
        f"""{svg_open(16, 16)}
  <path d="M 3.2 3.4 L 8 12.8 L 12.8 3.4" fill="none" stroke="#808080" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="8" cy="1.9" r="1.25" fill="#808080"/>
</svg>""",
    )
    # Branded tile icons for the default GNOME apps shown in the dock.
    save(
        "icons/org.gnome.Epiphany.svg",
        _icon_open()
        + f"""
  <circle cx="64" cy="68" r="32" fill="#040c19" stroke="{WHITE}" stroke-width="5.5"/>
  <ellipse cx="64" cy="68" rx="14" ry="32" fill="none" stroke="{TEAL}" stroke-width="4.5"/>
  <path d="M 32 57 H 96 M 32 79 H 96" fill="none" stroke="{TEAL}" stroke-width="4.5"/>
  <circle cx="97" cy="32" r="7.5" fill="{AMBER}"/>
</svg>""",
    )
    save(
        "icons/org.gnome.Nautilus.svg",
        _icon_open()
        + f"""
  <path d="M 24 44 C 24 39 28 36 33 36 H 52 L 61 46 H 95 C 100 46 104 50 104 55 V 88 C 104 93 100 96 95 96 H 33 C 28 96 24 92 24 88 Z" fill="{TEAL_DIM}" fill-opacity="0.35" stroke="{WHITE}" stroke-width="5" stroke-linejoin="round"/>
  <path d="M 24 57 H 104" stroke="{TEAL_BRIGHT}" stroke-width="5" stroke-linecap="round"/>
  <path d="M 54 68 L 64 86 L 74 68" fill="none" stroke="{AMBER}" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="97" cy="32" r="7" fill="{AMBER}"/>
</svg>""",
    )
    save(
        "icons/org.gnome.Terminal.svg",
        _icon_open()
        + f"""
  <rect x="25" y="34" width="78" height="60" rx="10" fill="#040c19" stroke="{WHITE}" stroke-width="5"/>
  <path d="M 39 51 L 53 63 L 39 75" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M 61 77 H 86" stroke="{AMBER}" stroke-width="6" stroke-linecap="round"/>
  <circle cx="97" cy="32" r="7" fill="{TEAL}"/>
</svg>""",
    )
    save(
        "icons/org.gnome.TextEditor.svg",
        _icon_open()
        + f"""
  <rect x="34" y="26" width="60" height="78" rx="8" fill="#0b1f38" stroke="{WHITE}" stroke-width="5"/>
  <path d="M 47 47 H 79 M 47 62 H 79 M 47 77 H 68" stroke="{TEAL_BRIGHT}" stroke-width="5" stroke-linecap="round"/>
  <path d="M 78 26 V 46 L 85 40 L 92 46 V 26" fill="{AMBER}"/>
  <circle cx="98" cy="86" r="6" fill="{AMBER}"/>
</svg>""",
    )
    save(
        "icons/org.gnome.Software.svg",
        _icon_open()
        + f"""
  <path d="M 32 46 H 96 L 102 98 H 26 Z" fill="{TEAL_DIM}" fill-opacity="0.35" stroke="{WHITE}" stroke-width="5" stroke-linejoin="round"/>
  <path d="M 46 52 V 44 A 18 18 0 0 1 82 44 V 52" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="6" stroke-linecap="round"/>
  <path d="M 53 66 L 64 85 L 75 66" fill="none" stroke="{AMBER}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
</svg>""",
    )
    save(
        "icons/org.gnome.Settings.svg",
        _icon_open()
        + f"""
  <circle cx="64" cy="66" r="19" fill="#040c19" stroke="{WHITE}" stroke-width="7"/>
  <circle cx="64" cy="66" r="7.5" fill="{TEAL_BRIGHT}"/>
  {" ".join(f'<path d="M {64 + 27 * math.cos(i * math.pi / 4):.1f} {66 + 27 * math.sin(i * math.pi / 4):.1f} L {64 + 36 * math.cos(i * math.pi / 4):.1f} {66 + 36 * math.sin(i * math.pi / 4):.1f}" stroke="{WHITE}" stroke-width="7" stroke-linecap="round"/>' for i in range(8))}
  <circle cx="98" cy="32" r="6" fill="{AMBER}"/>
</svg>""",
    )
    # Home and trash icons for desktop icons (DING) and file manager sidebars.
    save(
        "icons/user-home.svg",
        _icon_open()
        + f"""
  <path d="M 26 65 L 64 31 L 102 65" fill="none" stroke="{WHITE}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M 36 59 V 96 H 92 V 59" fill="{TEAL_DIM}" fill-opacity="0.35" stroke="{TEAL_BRIGHT}" stroke-width="6" stroke-linejoin="round"/>
  <rect x="56" y="72" width="16" height="24" rx="2.5" fill="{AMBER}"/>
  <circle cx="64" cy="46" r="5" fill="{AMBER}"/>
</svg>""",
    )
    save(
        "icons/user-trash.svg",
        _icon_open()
        + f"""
  <path d="M 34 44 H 94 L 88 98 H 40 Z" fill="{TEAL_DIM}" fill-opacity="0.35" stroke="{WHITE}" stroke-width="5" stroke-linejoin="round"/>
  <path d="M 28 44 H 100" stroke="{WHITE}" stroke-width="6" stroke-linecap="round"/>
  <path d="M 50 44 V 34 H 78 V 44" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="6" stroke-linejoin="round"/>
  <path d="M 52 59 V 84 M 64 59 V 84 M 76 59 V 84" stroke="{AMBER}" stroke-width="5" stroke-linecap="round"/>
</svg>""",
    )
    # Branded folder icons so Nautilus avoids the orange Yaru folders.
    folder_emblems = {
        "v": f'<path d="M 52 59 L 64 85 L 76 59" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>',
        "download": f'<path d="M 64 56 V 80 M 52 70 L 64 82 L 76 70 M 47 91 H 81" fill="none" stroke="{AMBER}" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>',
        "documents": f'<path d="M 50 57 H 78 M 50 68 H 78 M 50 79 H 78 M 50 90 H 68" stroke="{WHITE}" stroke-width="5" stroke-linecap="round"/>',
        "music": f'<path d="M 54 82 V 60 L 76 55 V 77" fill="none" stroke="{AMBER}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="50" cy="83" r="6" fill="{AMBER}"/><circle cx="72" cy="78" r="6" fill="{AMBER}"/>',
        "pictures": f'<rect x="46" y="56" width="36" height="32" rx="4" fill="none" stroke="{WHITE}" stroke-width="5"/><path d="M 48 83 L 59 71 L 67 79 L 73 73 L 81 82" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="4.5" stroke-linejoin="round"/><circle cx="73" cy="64" r="4" fill="{AMBER}"/>',
        "videos": f'<circle cx="64" cy="72" r="18" fill="none" stroke="{WHITE}" stroke-width="5"/><path d="M 58 62 L 74 72 L 58 82 Z" fill="{AMBER}"/>',
        "desktop": f'<rect x="46" y="55" width="36" height="26" rx="4" fill="none" stroke="{WHITE}" stroke-width="5"/><path d="M 64 81 V 92 M 52 92 H 76" stroke="{TEAL_BRIGHT}" stroke-width="5" stroke-linecap="round"/>',
        "templates": f'<rect x="48" y="56" width="14" height="14" rx="2" fill="none" stroke="{WHITE}" stroke-width="4.5"/><rect x="66" y="56" width="14" height="14" rx="2" fill="none" stroke="{WHITE}" stroke-width="4.5"/><rect x="48" y="74" width="14" height="14" rx="2" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="4.5"/><rect x="66" y="74" width="14" height="14" rx="2" fill="{AMBER}"/>',
        "publicshare": f'<circle cx="64" cy="60" r="7" fill="{AMBER}"/><circle cx="46" cy="82" r="7" fill="{TEAL_BRIGHT}"/><circle cx="82" cy="82" r="7" fill="{WHITE}"/><path d="M 59 66 L 51 76 M 69 66 L 77 76 M 53 82 H 75" stroke="{WHITE}" stroke-width="4.5" stroke-linecap="round"/>',
        "recent": f'<circle cx="64" cy="72" r="17" fill="none" stroke="{WHITE}" stroke-width="5"/><path d="M 64 62 V 72 L 72 78" fill="none" stroke="{AMBER}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>',
        "network": f'<circle cx="64" cy="72" r="17" fill="none" stroke="{WHITE}" stroke-width="5"/><ellipse cx="64" cy="72" rx="8" ry="17" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="4"/><path d="M 47 72 H 81" stroke="{TEAL_BRIGHT}" stroke-width="4"/>',
        "remote": f'<path d="M 45 82 A 27 27 0 0 1 83 82" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="5" stroke-linecap="round"/><path d="M 52 90 A 17 17 0 0 1 76 90" fill="none" stroke="{WHITE}" stroke-width="5" stroke-linecap="round"/><circle cx="64" cy="93" r="4.5" fill="{AMBER}"/>',
        "visiting": f'<path d="M 48 68 H 74 M 66 59 L 75 68 L 66 77 M 80 76 V 88 H 48" fill="none" stroke="{AMBER}" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>',
        "saved-search": f'<circle cx="60" cy="67" r="13" fill="none" stroke="{WHITE}" stroke-width="5"/><path d="M 70 77 L 85 92" stroke="{TEAL_BRIGHT}" stroke-width="6" stroke-linecap="round"/>',
    }
    folder_keys = [
        "folder", "folder-open", "folder-download", "folder-documents", "folder-music",
        "folder-pictures", "folder-videos", "folder-desktop", "folder-templates",
        "folder-publicshare", "folder-recent", "folder-network", "folder-remote",
        "folder-visiting", "folder-saved-search",
    ]
    for name in folder_keys:
        emblem = "v"
        if name.startswith("folder-") and name != "folder-open":
            emblem = name.split("-", 1)[1]
        if name == "folder-open":
            body = f"""
  <path d="M 22 43 C 22 38 26 35 31 35 H 51 L 60 45 H 96 C 101 45 105 49 105 54 V 62 H 38 L 22 92 Z" fill="{TEAL_DIM}" fill-opacity="0.38" stroke="{WHITE}" stroke-width="5" stroke-linejoin="round"/>
  <path d="M 22 92 L 38 63 H 112 L 96 96 H 26 C 23 96 22 94 22 92 Z" fill="#102c4c" stroke="{WHITE}" stroke-width="5" stroke-linejoin="round"/>"""
        else:
            body = f"""
  <path d="M 22 43 C 22 38 26 35 31 35 H 51 L 60 45 H 96 C 101 45 105 49 105 54 V 90 C 105 95 101 98 96 98 H 31 C 26 98 22 94 22 90 Z" fill="{TEAL_DIM}" fill-opacity="0.38" stroke="{WHITE}" stroke-width="5" stroke-linejoin="round"/>"""
        save(
            f"icons/{name}.svg",
            _icon_open() + body + f"\n  {folder_emblems[emblem]}\n</svg>",
        )


# ---------------------------------------------------------------------------
# Wallpapers (2560 x 1440)
# ---------------------------------------------------------------------------

def make_wallpaper_night() -> None:
    rng = random.Random(2026)
    stars = []
    for _ in range(140):
        x = rng.randrange(0, 2560)
        y = rng.randrange(0, 860)
        r = rng.choice([1.0, 1.0, 1.4, 1.8, 2.4])
        opacity = round(rng.uniform(0.18, 0.75) * (1 - y / 1300), 2)
        color = rng.choice([WHITE, WHITE, MIST, TEAL_BRIGHT])
        stars.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}" opacity="{opacity}"/>')
    rings = []
    for radius, opacity, dash in ((250, 0.42, "2 18"), (460, 0.30, ""), (700, 0.24, "3 26"), (980, 0.16, ""), (1290, 0.10, "2 30")):
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        rings.append(
            f'<circle cx="2110" cy="820" r="{radius}" fill="none" stroke="{TEAL_BRIGHT}" '
            f'stroke-width="2.5" opacity="{opacity}"{dash_attr}/>'
        )
    save(
        "wallpapers/no-signal-night.svg",
        f"""{svg_open(2560, 1440)}
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#020812"/>
      <stop offset="0.42" stop-color="#06162b"/>
      <stop offset="0.78" stop-color="#0b2747"/>
      <stop offset="1" stop-color="#081a30"/>
    </linearGradient>
    <radialGradient id="tealGlow" cx="82%" cy="52%" r="62%">
      <stop offset="0" stop-color="#2dd4bf" stop-opacity="0.34"/>
      <stop offset="0.45" stop-color="#147d8e" stop-opacity="0.14"/>
      <stop offset="1" stop-color="#06162b" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="amberGlow" cx="15%" cy="86%" r="48%">
      <stop offset="0" stop-color="{AMBER}" stop-opacity="0.26"/>
      <stop offset="0.5" stop-color="#b65a2e" stop-opacity="0.10"/>
      <stop offset="1" stop-color="#06162b" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="beam" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{WHITE}" stop-opacity="0.10"/>
      <stop offset="0.6" stop-color="{TEAL_BRIGHT}" stop-opacity="0.03"/>
      <stop offset="1" stop-color="{TEAL_BRIGHT}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="floor" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#061426" stop-opacity="0"/>
      <stop offset="1" stop-color="#020811" stop-opacity="0.92"/>
    </linearGradient>
  </defs>
  <rect width="2560" height="1440" fill="url(#sky)"/>
  <rect width="2560" height="1440" fill="url(#tealGlow)"/>
  <rect width="2560" height="1440" fill="url(#amberGlow)"/>
  <polygon points="1560,0 2180,0 2560,1080 2560,1440 2140,1440" fill="url(#beam)"/>
  <polygon points="1200,0 1360,0 760,1440 480,1440" fill="url(#beam)" opacity="0.55"/>
  {" ".join(stars)}
  <!-- large translucent V watermark on the left -->
  <path d="M 250 300 L 660 1130" fill="none" stroke="{WHITE}" stroke-width="64" stroke-linecap="round" opacity="0.055"/>
  <path d="M 1070 300 L 660 1130" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="64" stroke-linecap="round" opacity="0.075"/>
  <circle cx="660" cy="402" r="50" fill="{AMBER}" opacity="0.22"/>
  <circle cx="660" cy="402" r="92" fill="none" stroke="{AMBER}" stroke-width="3" opacity="0.20"/>
  <!-- signal arcs radiating from off-screen right -->
  {" ".join(rings)}
  <path d="M 1310 430 A 520 520 0 0 1 2040 290" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="5" stroke-linecap="round" opacity="0.55"/>
  <path d="M 1440 470 A 360 360 0 0 1 1980 380" fill="none" stroke="{TEAL}" stroke-width="4" stroke-linecap="round" opacity="0.42"/>
  <circle cx="1996" cy="866" r="15" fill="{AMBER}"/>
  <circle cx="1996" cy="866" r="36" fill="none" stroke="{AMBER}" stroke-width="3" opacity="0.5"/>
  <circle cx="1908" cy="678" r="7" fill="{WHITE}" opacity="0.7"/>
  <rect x="0" y="1040" width="2560" height="400" fill="url(#floor)"/>
  <path d="M 0 1238 H 2560" stroke="{LINE}" stroke-width="1.5" opacity="0.35"/>
  <path d="M 150 1238 V 1310 M 370 1238 V 1284 M 2560 1238 V 0" stroke="{TEAL}" stroke-width="2" opacity="0.25"/>
  <rect x="150" y="1310" width="240" height="3" fill="{AMBER}" opacity="0.8"/>
  <rect x="150" y="1326" width="96" height="3" fill="{TEAL}" opacity="0.6"/>
</svg>""",
    )


def _pylon(x: float, base_y: float, height: float, color: str = "#030c18") -> str:
    """A simple lattice transmission tower silhouette."""
    top = base_y - height
    half_top = height * 0.05
    half_base = height * 0.16
    parts = [
        f'<path d="M {x - half_base:.1f} {base_y:.1f} L {x - half_top:.1f} {top:.1f} L {x + half_top:.1f} {top:.1f} L {x + half_base:.1f} {base_y:.1f} Z" fill="none" stroke="{color}" stroke-width="7" stroke-linejoin="round"/>',
    ]
    levels = 6
    for level in range(1, levels):
        t = level / levels
        y = top + height * t
        half = half_top + (half_base - half_top) * t
        parts.append(
            f'<path d="M {x - half:.1f} {y:.1f} H {x + half:.1f}" stroke="{color}" stroke-width="4"/>'
        )
        prev_y = top + height * ((level - 1) / levels)
        prev_half = half_top + (half_base - half_top) * ((level - 1) / levels)
        parts.append(
            f'<path d="M {x - prev_half:.1f} {prev_y:.1f} L {x + half:.1f} {y:.1f} '
            f'M {x + prev_half:.1f} {prev_y:.1f} L {x - half:.1f} {y:.1f}" '
            f'stroke="{color}" stroke-width="3" opacity="0.9"/>'
        )
    # Cross-arms and insulators.
    for arm_y, arm_half, tip in ((top + height * 0.20, height * 0.22, height * 0.035), (top + height * 0.36, height * 0.30, height * 0.035)):
        parts.append(f'<path d="M {x - arm_half:.1f} {arm_y:.1f} H {x + arm_half:.1f}" stroke="{color}" stroke-width="7" stroke-linecap="round"/>')
        for side in (-1, 1):
            tip_x = x + side * arm_half
            parts.append(f'<path d="M {tip_x:.1f} {arm_y:.1f} V {arm_y + tip:.1f}" stroke="{color}" stroke-width="6" stroke-linecap="round"/>')
    parts.append(f'<path d="M {x - half_top:.1f} {top:.1f} L {x:.1f} {top - height * 0.07:.1f} L {x + half_top:.1f} {top:.1f}" fill="none" stroke="{color}" stroke-width="6" stroke-linejoin="round"/>')
    return "\n  ".join(parts)


def make_wallpaper_dusk() -> None:
    rng = random.Random(77)
    stars = []
    for _ in range(90):
        x = rng.randrange(0, 2560)
        y = rng.randrange(0, 520)
        r = rng.choice([1.0, 1.2, 1.8, 2.2])
        stars.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{WHITE}" opacity="{round(rng.uniform(0.2, 0.65), 2)}"/>')

    houses = []
    house_no = 0
    x = -40
    while x < 2600:
        w = rng.randint(110, 190)
        h = rng.randint(55, 105)
        top = 1180 - h
        roof = rng.randint(28, 52)
        houses.append(
            f'<path d="M {x} 1440 V {top} H {x + w} V 1440 Z" fill="#030b17"/>'
            f'<path d="M {x - 12} {top} L {x + w / 2:.0f} {top - roof} L {x + w + 12} {top} Z" fill="#04101f"/>'
        )
        # Lit windows, like far-off loungeroom TVs.
        for _ in range(rng.randint(1, 3)):
            wx = x + rng.randint(18, max(22, w - 34))
            wy = top + rng.randint(18, max(20, h - 24))
            houses.append(
                f'<rect x="{wx}" y="{wy}" width="17" height="12" rx="1.5" fill="{AMBER}" opacity="{round(rng.uniform(0.55, 0.95), 2)}"/>'
            )
        # A rooftop antenna on some houses.
        if rng.random() < 0.45:
            ax = x + w * 0.68
            ay = top - roof * 0.45
            houses.append(
                f'<path d="M {ax:.0f} {ay:.0f} V {ay - 46:.0f} M {ax - 17:.0f} {ay - 37:.0f} H {ax + 17:.0f} M {ax - 12:.0f} {ay - 25:.0f} H {ax + 12:.0f}" '
                f'stroke="#04101f" stroke-width="4" stroke-linecap="round"/>'
            )
        x += w + rng.randint(18, 60)
        house_no += 1

    save(
        "wallpapers/south-west-dusk.svg",
        f"""{svg_open(2560, 1440)}
  <defs>
    <linearGradient id="duskSky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#030a16"/>
      <stop offset="0.30" stop-color="#0a1e3a"/>
      <stop offset="0.54" stop-color="#273053"/>
      <stop offset="0.68" stop-color="#6d3d58"/>
      <stop offset="0.80" stop-color="#c86b4d"/>
      <stop offset="0.88" stop-color="#f0a85c"/>
      <stop offset="1" stop-color="#f6c77e"/>
    </linearGradient>
    <radialGradient id="sunHalo" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="#ffe2a6" stop-opacity="0.85"/>
      <stop offset="0.35" stop-color="{AMBER}" stop-opacity="0.38"/>
      <stop offset="1" stop-color="{AMBER}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="sunDisc" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#fff0c2"/>
      <stop offset="0.55" stop-color="#ffc96b"/>
      <stop offset="1" stop-color="#ef7f4d"/>
    </linearGradient>
    <linearGradient id="duskHaze" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#07162a" stop-opacity="0"/>
      <stop offset="1" stop-color="#07162a" stop-opacity="0.72"/>
    </linearGradient>
  </defs>
  <rect width="2560" height="1440" fill="url(#duskSky)"/>
  {" ".join(stars)}
  <circle cx="1760" cy="1010" r="430" fill="url(#sunHalo)"/>
  <circle cx="1760" cy="1000" r="182" fill="url(#sunDisc)"/>
  <!-- high cloud bands -->
  <path d="M 0 770 C 380 730 640 770 980 748 C 1260 730 1480 760 1780 738 C 2080 716 2320 750 2560 724 V 790 C 2260 810 2000 788 1740 800 C 1400 816 1200 790 900 804 C 560 820 280 792 0 830 Z" fill="#f3b77c" opacity="0.18"/>
  <path d="M 0 862 C 460 832 760 864 1200 846 C 1640 828 2080 858 2560 834 V 884 C 2060 908 1620 880 1180 898 C 740 916 400 886 0 916 Z" fill="#ffd49a" opacity="0.22"/>
  <rect y="880" width="2560" height="360" fill="url(#duskHaze)"/>
  <!-- distant ranges -->
  <path d="M 0 1058 C 260 1000 450 1024 700 1062 C 900 1090 1100 1012 1360 1028 C 1620 1044 1840 990 2100 1018 C 2300 1040 2450 1060 2560 1036 V 1440 H 0 Z" fill="#0b2036"/>
  <path d="M 0 1120 C 360 1060 620 1100 900 1128 C 1240 1162 1500 1092 1820 1110 C 2140 1128 2360 1130 2560 1100 V 1440 H 0 Z" fill="#07172b"/>
  <!-- pylons and wires -->
  {_pylon(330, 1160, 430, "#04101f")}
  {_pylon(1130, 1160, 500, "#040e1b")}
  {_pylon(2080, 1160, 450, "#04101f")}
  <g fill="none" stroke="#04101f" stroke-linecap="round">
    <path d="M 240 840 C 520 930 880 860 1130 760" stroke-width="4" opacity="0.9"/>
    <path d="M 1130 760 C 1450 900 1800 880 2080 820" stroke-width="4" opacity="0.9"/>
    <path d="M 2080 820 C 2300 790 2460 770 2560 760" stroke-width="4" opacity="0.9"/>
    <path d="M 190 935 C 520 1000 880 900 1130 850" stroke-width="3" opacity="0.7"/>
    <path d="M 1130 850 C 1460 985 1800 950 2150 895" stroke-width="3" opacity="0.7"/>
    <path d="M 180 725 C 500 800 870 760 1130 668" stroke-width="3" opacity="0.75"/>
    <path d="M 1130 668 C 1460 780 1800 760 2080 730" stroke-width="3" opacity="0.75"/>
  </g>
  <rect x="0" y="1140" width="2560" height="300" fill="#030b17" opacity="0.34"/>
  {" ".join(houses)}
  <path d="M 0 1440 V 1338 C 420 1310 780 1348 1200 1330 C 1640 1312 2060 1346 2560 1318 V 1440 Z" fill="#020912"/>
</svg>""",
    )


def make_wallpaper_grid() -> None:
    rng = random.Random(404)
    nodes: list[tuple[float, float]] = []
    # A loose constellation sweeping from the lower left to the upper right.
    for _ in range(52):
        t = rng.random()
        x = 140 + t * 1900 + rng.uniform(-300, 300)
        y = 1260 - t * 880 + rng.uniform(-360, 360)
        x = max(120, min(2380, x))
        y = max(120, min(1300, y))
        if all((x - nx) ** 2 + (y - ny) ** 2 > 105 ** 2 for nx, ny in nodes):
            nodes.append((x, y))
    links: list[tuple[int, int]] = []
    for i, (x1, y1) in enumerate(nodes):
        nearest = sorted(
            ((math.hypot(x1 - x2, y1 - y2), j) for j, (x2, y2) in enumerate(nodes) if j != i)
        )[:2]
        for dist, j in nearest:
            if dist < 520 and (min(i, j), max(i, j)) not in links:
                links.append((min(i, j), max(i, j)))
    link_svg = []
    for i, j in links:
        x1, y1 = nodes[i]
        x2, y2 = nodes[j]
        opacity = round(rng.uniform(0.12, 0.34), 2)
        link_svg.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{TEAL}" stroke-width="2" opacity="{opacity}"/>'
        )
    node_svg = []
    for index, (x, y) in enumerate(nodes):
        if index == 0:
            continue
        r = rng.choice([4, 5, 5.5, 7, 9])
        fill = TEAL_BRIGHT if rng.random() < 0.35 else WHITE
        opacity = round(rng.uniform(0.45, 0.9), 2)
        node_svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" opacity="{opacity}"/>')
        if index % 7 == 0:
            node_svg.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 12}" fill="none" stroke="{TEAL}" stroke-width="2" opacity="0.28"/>'
            )
    # The offline node is amber, ringed with a dashed circle, and sits apart.
    ox, oy = 2030.0, 380.0
    save(
        "wallpapers/signal-grid.svg",
        f"""{svg_open(2560, 1440)}
  <defs>
    <linearGradient id="gridBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#03101e"/>
      <stop offset="0.5" stop-color="#071a32"/>
      <stop offset="1" stop-color="#0d2b4d"/>
    </linearGradient>
    <radialGradient id="gridGlowA" cx="74%" cy="24%" r="60%">
      <stop offset="0" stop-color="#2dd4bf" stop-opacity="0.28"/>
      <stop offset="1" stop-color="#2dd4bf" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="gridGlowB" cx="16%" cy="82%" r="55%">
      <stop offset="0" stop-color="#1d4ed8" stop-opacity="0.24"/>
      <stop offset="1" stop-color="#1d4ed8" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="amberHalo" cx="50%" cy="50%" r="50%">
      <stop offset="0" stop-color="{AMBER}" stop-opacity="0.42"/>
      <stop offset="0.4" stop-color="{AMBER}" stop-opacity="0.12"/>
      <stop offset="1" stop-color="{AMBER}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="fineGrid" width="80" height="80" patternUnits="userSpaceOnUse">
      <path d="M 80 0 H 0 V 80" fill="none" stroke="{LINE}" stroke-width="1" opacity="0.22"/>
    </pattern>
  </defs>
  <rect width="2560" height="1440" fill="url(#gridBg)"/>
  <rect width="2560" height="1440" fill="url(#fineGrid)" opacity="0.55"/>
  <rect width="2560" height="1440" fill="url(#gridGlowA)"/>
  <rect width="2560" height="1440" fill="url(#gridGlowB)"/>
  <circle cx="2020" cy="470" r="620" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="2" opacity="0.10"/>
  <circle cx="2020" cy="470" r="880" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="2" opacity="0.07"/>
  {" ".join(link_svg)}
  {" ".join(node_svg)}
  <!-- dropped-signal node -->
  <circle cx="{ox:.0f}" cy="{oy:.0f}" r="250" fill="url(#amberHalo)"/>
  <line x1="{ox - 110:.0f}" y1="{oy + 110:.0f}" x2="{ox - 330:.0f}" y2="{oy + 330:.0f}" stroke="{AMBER}" stroke-width="2" stroke-dasharray="4 14" opacity="0.45"/>
  <circle cx="{ox:.0f}" cy="{oy:.0f}" r="72" fill="none" stroke="{AMBER}" stroke-width="3" stroke-dasharray="10 16" opacity="0.8"/>
  <circle cx="{ox:.0f}" cy="{oy:.0f}" r="34" fill="none" stroke="{AMBER}" stroke-width="2.5" opacity="0.55"/>
  <circle cx="{ox:.0f}" cy="{oy:.0f}" r="17" fill="{AMBER}"/>
  <path d="M {ox + 112:.0f} {oy - 22:.0f} A 120 120 0 0 1 {ox + 112:.0f} {oy + 22:.0f}" fill="none" stroke="{AMBER}" stroke-width="3" stroke-linecap="round" opacity="0.45"/>
  <!-- corner accents -->
  <rect x="110" y="1180" width="250" height="4" fill="{TEAL}" opacity="0.8"/>
  <rect x="110" y="1198" width="92" height="4" fill="{AMBER}" opacity="0.85"/>
  <path d="M 110 120 V 200 M 110 120 H 190" fill="none" stroke="{TEAL}" stroke-width="3" opacity="0.6"/>
  <path d="M 2450 1320 V 1240 M 2450 1320 H 2370" fill="none" stroke="{TEAL}" stroke-width="3" opacity="0.6"/>
</svg>""",
    )


# ---------------------------------------------------------------------------
# Branding plates for boot, installer, and the plymouth spinner
# ---------------------------------------------------------------------------

def make_grub_background() -> None:
    save(
        "grub/background.svg",
        f"""{svg_open(1920, 1080)}
  <defs>
    <linearGradient id="grubBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#061426"/>
      <stop offset="0.55" stop-color="#081b33"/>
      <stop offset="1" stop-color="#0d2b4b"/>
    </linearGradient>
    <radialGradient id="grubGlow" cx="88%" cy="20%" r="62%">
      <stop offset="0" stop-color="#2dd4bf" stop-opacity="0.26"/>
      <stop offset="1" stop-color="#2dd4bf" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="1920" height="1080" fill="url(#grubBg)"/>
  <rect width="1920" height="1080" fill="url(#grubGlow)"/>
  <g fill="none" stroke="{TEAL_BRIGHT}" stroke-width="2">
    <circle cx="1700" cy="420" r="180" opacity="0.22"/>
    <circle cx="1700" cy="420" r="330" opacity="0.16" stroke-dasharray="2 14"/>
    <circle cx="1700" cy="420" r="500" opacity="0.10"/>
    <circle cx="1700" cy="420" r="690" opacity="0.06" stroke-dasharray="3 18"/>
  </g>
  <path d="M 1190 260 A 560 560 0 0 1 1880 180" fill="none" stroke="{TEAL}" stroke-width="4" stroke-linecap="round" opacity="0.35"/>
  <circle cx="1700" cy="420" r="15" fill="{AMBER}"/>
  <path d="M 260 700 L 760 1150" fill="none" stroke="{WHITE}" stroke-width="54" stroke-linecap="round" opacity="0.04"/>
  <path d="M 1260 700 L 760 1150" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="54" stroke-linecap="round" opacity="0.05"/>
  <g transform="translate(104 74) scale(0.62)">
  {mark_group("grubmark")}
  </g>
  <g transform="translate(300 124) scale(0.82)">
  {wordmark_paths(WHITE, 14)}
  </g>
  <rect x="104" y="940" width="260" height="4" fill="{AMBER}" opacity="0.9"/>
  <rect x="104" y="958" width="112" height="4" fill="{TEAL}" opacity="0.85"/>
  <path d="M 104 1000 H 1816" stroke="{LINE}" stroke-width="1.5" opacity="0.55"/>
</svg>""",
    )


def make_calamares_welcome() -> None:
    save(
        "calamares/welcome.svg",
        f"""{svg_open(800, 450)}
  <defs>
    <linearGradient id="calBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#071426"/>
      <stop offset="0.55" stop-color="#0b2340"/>
      <stop offset="1" stop-color="#123a61"/>
    </linearGradient>
    <radialGradient id="calGlow" cx="84%" cy="22%" r="62%">
      <stop offset="0" stop-color="#2dd4bf" stop-opacity="0.32"/>
      <stop offset="1" stop-color="#2dd4bf" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="800" height="450" fill="url(#calBg)"/>
  <rect width="800" height="450" fill="url(#calGlow)"/>
  <g fill="none" stroke="{TEAL_BRIGHT}" stroke-width="2">
    <circle cx="680" cy="150" r="90" opacity="0.28"/>
    <circle cx="680" cy="150" r="160" opacity="0.18" stroke-dasharray="2 12"/>
    <circle cx="680" cy="150" r="240" opacity="0.10"/>
  </g>
  <path d="M 470 92 A 260 260 0 0 1 790 70" fill="none" stroke="{TEAL}" stroke-width="3.5" stroke-linecap="round" opacity="0.4"/>
  <circle cx="680" cy="150" r="11" fill="{AMBER}"/>
  <g transform="translate(48 52) scale(0.58)">
  {mark_group("calmark")}
  </g>
  <g transform="translate(214 84) scale(0.62)">
  {wordmark_paths(WHITE, 14)}
  </g>
  <rect x="48" y="384" width="140" height="4" fill="{AMBER}"/>
  <rect x="48" y="400" width="64" height="4" fill="{TEAL}"/>
  <path d="M 48 230 H 430" stroke="{LINE}" stroke-width="2" opacity="0.65"/>
  <path d="M 280 230 L 360 330" fill="none" stroke="{WHITE}" stroke-width="18" stroke-linecap="round" opacity="0.07"/>
  <path d="M 440 230 L 360 330" fill="none" stroke="{TEAL_BRIGHT}" stroke-width="18" stroke-linecap="round" opacity="0.09"/>
</svg>""",
    )


def make_plymouth_assets() -> None:
    # A wide watermark lockup, shown near the bottom of the two-step theme.
    save(
        "plymouth/watermark.svg",
        f"""{svg_open(620, 220, "0 0 620 220")}
  <g transform="translate(12 28) scale(0.64)">
  {mark_group("plymark")}
  </g>
  <g transform="translate(206 84) scale(0.56)">
  {wordmark_paths(WHITE, 15)}
  </g>
</svg>""",
    )
    # Twelve spinner frames: eight dots, one amber dot orbiting.
    for frame in range(12):
        dots = []
        for index in range(8):
            angle = (index / 8.0) * math.tau
            x = 48 + math.cos(angle) * 28
            y = 48 + math.sin(angle) * 28
            highlight = index == (frame % 8)
            # Distance behind the highlight fades the remaining dots.
            distance = (frame % 8 - index) % 8
            opacity = 1.0 if highlight else max(0.18, 0.72 - distance * 0.09)
            radius = 5.2 if highlight else 4.0
            color = AMBER if highlight else TEAL
            dots.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{color}" opacity="{opacity:.2f}"/>'
            )
        save(
            f"plymouth/animation-{frame + 1:04d}.svg",
            f"""{svg_open(96, 96)}
  <circle cx="48" cy="48" r="39" fill="none" stroke="#274a6e" stroke-width="1.5" opacity="0.45"/>
  {" ".join(dots)}
</svg>""",
        )


def make_templates() -> None:
    save(
        "grub/theme.txt",
        """
# VOTUSTEL Linux GRUB theme (GRUB 2.12 / Ubuntu 24.04)
title-text: "VOTUSTEL Linux 1.1.0 - Global Roaming"
title-color: "#f4f8fc"
desktop-image: "background.png"
desktop-color: "#071426"
# No terminal-* geometry here: without a transparent terminal-box pixmap GRUB
# draws an opaque black terminal rectangle over the boot menu entries.
+ boot_menu {
    left = 12%
    top = 34%
    width = 56%
    height = 44%
    item_color = "#b9cde2"
    selected_item_color = "#f6b84b"
    item_height = 36
    item_padding = 12
    item_spacing = 6
    icon_width = 0
    icon_height = 0
}
+ label {
    left = 12%
    top = 84%
    width = 76%
    align = "left"
    color = "#7f9fbe"
    text = "VOTUSTEL Linux 1.1.0 - select an entry or wait 8 seconds."
}
""",
    )
    save(
        "plymouth/votustel.plymouth",
        """
[Plymouth Theme]
Name=VOTUSTEL Global Roaming
Description=Dark navy VOTUSTEL boot splash with an orbiting signal packet.
ModuleName=two-step

[two-step]
Font=Ubuntu 12
TitleFont=Ubuntu Light 28
ImageDir=/usr/share/plymouth/themes/votustel
DialogHorizontalAlignment=.5
DialogVerticalAlignment=.5
TitleHorizontalAlignment=.5
TitleVerticalAlignment=.24
HorizontalAlignment=.5
VerticalAlignment=.5
WatermarkHorizontalAlignment=.5
WatermarkVerticalAlignment=.86
Transition=none
TransitionDuration=0.0
BackgroundStartColor=0x071426
BackgroundEndColor=0x030812
ProgressBarBackgroundColor=0x17324d
ProgressBarForegroundColor=0x2dd4bf
MessageBelowAnimation=true

[boot-up]
UseEndAnimation=false

[shutdown]
UseEndAnimation=false

[reboot]
UseEndAnimation=false

[updates]
SuppressMessages=true
ProgressBarShowPercentComplete=true
UseProgressBar=true
Title=Installing updates...
SubTitle=Do not turn off your computer

[system-upgrade]
SuppressMessages=true
ProgressBarShowPercentComplete=true
UseProgressBar=true
Title=Upgrading VOTUSTEL Linux...
SubTitle=Do not turn off your computer

[firmware-upgrade]
SuppressMessages=true
ProgressBarShowPercentComplete=true
UseProgressBar=true
Title=Upgrading firmware...
SubTitle=Do not turn off your computer
""",
    )


def main() -> None:
    make_logos()
    make_icons()
    make_wallpaper_night()
    make_wallpaper_dusk()
    make_wallpaper_grid()
    make_grub_background()
    make_calamares_welcome()
    make_plymouth_assets()
    make_templates()
    count = sum(1 for _ in BRANDING.rglob("*.svg"))
    print(f"Wrote SVG sources under {BRANDING} ({count} SVG files).")


if __name__ == "__main__":
    main()
