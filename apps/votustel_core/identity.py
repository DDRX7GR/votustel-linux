"""Project identity and fixed notices.

VOTUSTEL is a fictional telecommunications brand created for this parody
distribution. It is not connected with any real telecommunications company.
"""

NAME = "VOTUSTEL Linux"
SHORT_NAME = "VOTUSTEL"
CODENAME = "No Signal"
VERSION = "1.0.0"
DISPLAY_VERSION = "1.0"
BASE = "Ubuntu 24.04 LTS (noble), x86_64"
UPSTREAM = "Ubuntu 24.04 LTS and GNOME 46"

DISCLAIMER = (
    "VOTUSTEL Linux is an independent, satirical parody of the Australian "
    "telecommunications industry. It is not affiliated with, endorsed by, or "
    "sponsored by any real telecommunications provider."
)

SIMULATED_NOTICE = "SIMULATED - not your real connection"
SATIRE_NOTICE = "SATIRE ONLY - fictional support, not a real service"
REAL_NOTICE = "REAL MEASUREMENT - taken from this computer"
DATA_SAFETY_NOTE = (
    "Security tools must be used only on systems and networks where you have "
    "permission. VOTUSTEL does not monitor, filter, or moderate your content."
)


def version_line() -> str:
    return f'{NAME} {DISPLAY_VERSION} "{CODENAME}" (v{VERSION})'
