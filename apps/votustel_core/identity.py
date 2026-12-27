"""Project identity and fixed notices.

VOTUSTEL is a fictional telecommunications brand created for this parody
distribution. It is not connected with any real-world telecommunications
provider anywhere in the world.
"""

NAME = "VOTUSTEL Linux"
SHORT_NAME = "VOTUSTEL"
CODENAME = "Global Roaming"
VERSION = "1.1.0"
DISPLAY_VERSION = "1.1.0"
BASE = "Ubuntu 24.04 LTS (noble), x86_64"
UPSTREAM = "Ubuntu 24.04 LTS and GNOME 46"

DISCLAIMER = (
    "VOTUSTEL Linux is a non-commercial parody project and is not affiliated "
    "with, endorsed by, or connected to any real-world telecommunications "
    "provider anywhere in the world. VOTUSTEL is a made-up brand. Vodafone, "
    "Optus and Telstra are real providers; VOTUSTEL is not connected with "
    "them. The US Roaming joke (AT&TT, America's Terrible & Trusted Telco) is "
    "parody and is not connected with AT&T or any other real provider."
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
