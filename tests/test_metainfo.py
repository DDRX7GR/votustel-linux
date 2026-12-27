"""AppStream metadata and machine-readable copyright checks."""

from __future__ import annotations

import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
METAINFO_DIR = ROOT / "config/metainfo"
UPDATER_METAINFO = ROOT / "updater/org.votustel.Updater.metainfo.xml"

APP_METAINFO = {
    "org.votustel.NetworkStatus": "votustel-network-status",
    "org.votustel.SupportCentre": "votustel-support-centre",
    "org.votustel.SpeedTest": "votustel-speed-test",
    "org.votustel.QuickFix": "votustel-quick-fix",
    "org.votustel.Updater": "votustel-updater",
}

COPYRIGHT_FILES = {
    "votustel-desktop": ROOT / "packages/votustel-desktop/usr/share/doc/votustel-desktop/copyright",
    "votustel-desktop-kit": ROOT / "packages/votustel-desktop-kit/usr/share/doc/votustel-desktop-kit/copyright",
    "votustel-updater": ROOT / "packages/votustel-updater/usr/share/doc/votustel-updater/copyright",
    "votustel-dev-cyber": ROOT / "packages/votustel-dev-cyber/usr/share/doc/votustel-dev-cyber/copyright",
}


def _metainfo_files() -> list[Path]:
    return sorted(METAINFO_DIR.glob("*.metainfo.xml")) + [UPDATER_METAINFO]


def test_every_app_has_metainfo_with_license_categories_and_content_rating() -> None:
    files = _metainfo_files()
    assert len(files) == 5, f"expected metainfo for five apps, found: {[p.name for p in files]}"

    seen: set[str] = set()
    for path in files:
        root = ET.parse(path).getroot()
        app_id = root.findtext("id")
        assert root.tag == "component", f"{path.name}: root is not <component>"
        assert root.attrib.get("type") == "desktop-application", f"{path.name}: not a desktop-application"
        assert app_id in APP_METAINFO, f"{path.name}: unexpected app id {app_id}"
        seen.add(app_id or "")
        assert root.findtext("name"), f"{path.name}: missing name"
        assert root.findtext("summary"), f"{path.name}: missing summary"
        developer = root.find("developer")
        assert developer is not None and developer.attrib.get("id") == "org.votustel"
        assert developer.findtext("name") == "VOTUSTEL Linux contributors"
        assert root.findtext("metadata_license") == "CC0-1.0", f"{path.name}: bad metadata_license"
        assert root.findtext("project_license") == "MIT", f"{path.name}: project_license must be MIT"
        categories = [node.text for node in root.findall("categories/category")]
        assert "Utility" in categories, f"{path.name}: Utility category is missing"
        rating = root.find("content_rating")
        assert rating is not None and rating.attrib.get("type") == "oars-1.1", (
            f"{path.name}: OARS 1.1 content rating is missing"
        )
        assert root.find("description") is not None, f"{path.name}: description is missing"
        launchable = root.find("launchable")
        assert launchable is not None and launchable.attrib.get("type") == "desktop-id"
        assert launchable.text == f"{app_id}.desktop", f"{path.name}: bad launchable desktop id"
        icon = root.find("icon")
        assert icon is not None and icon.attrib.get("type") == "stock", f"{path.name}: bad icon"
        assert icon.text == app_id, f"{path.name}: icon should use the app id"
        assert root.findtext("provides/binary") == APP_METAINFO[app_id]
        if app_id == "org.votustel.Updater":
            desktop = ROOT / "updater" / f"{app_id}.desktop"
        else:
            desktop = ROOT / "config/applications" / f"{app_id}.desktop"
        assert desktop.is_file(), f"{path.name}: desktop file {desktop.name} is missing"

    assert seen == set(APP_METAINFO)


def test_metainfo_is_installed_in_its_package() -> None:
    overlay = (ROOT / "scripts/assemble-overlay.sh").read_text(encoding="utf-8")
    for app_id in APP_METAINFO:
        if app_id == "org.votustel.Updater":
            continue
        filename = f"{app_id}.metainfo.xml"
        assert (METAINFO_DIR / filename).is_file()
        assert filename in overlay
    assert "usr/share/metainfo" in overlay
    assert "packages/votustel-desktop/usr/share/doc/votustel-desktop/copyright" in overlay

    build_deb = (ROOT / "scripts/build-deb.sh").read_text(encoding="utf-8")
    assert "updater/org.votustel.Updater.metainfo.xml" in build_deb
    assert "usr/share/metainfo" in build_deb
    assert "packages/votustel-updater/usr/share/doc/votustel-updater/copyright" in build_deb
    assert "install_updater_tree \"$STAGE\"" in build_deb
    assert "LICENSE-ARTWORK" in build_deb


def test_package_copyright_files_are_machine_readable() -> None:
    for package, path in COPYRIGHT_FILES.items():
        assert path.is_file(), f"missing copyright file for {package}"
        text = path.read_text(encoding="utf-8")
        assert text.startswith(
            "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n"
        ), f"{package}: copyright is not in Debian machine-readable format"
        assert re.search(r"^Upstream-Name: \S+", text, re.M), f"{package}: missing Upstream-Name"
        assert re.search(r"^Files: \*$", text, re.M), f"{package}: missing Files stanza"
        assert re.search(r"^Copyright: ", text, re.M), f"{package}: missing Copyright line"
        assert re.search(r"^License: MIT$", text, re.M), f"{package}: missing License: MIT line"
        assert "Permission is hereby granted" in text, f"{package}: missing MIT licence text"
        assert (
            "SIMULATED telco branding, free non-commercial fan project, not affiliated\n"
            " with Vodafone, Optus or Telstra."
        ) in text, f"{package}: disclaimer wording changed"


def test_1_1_0_metainfo_releases_name_global_roaming_and_keep_older_entries() -> None:
    for path in _metainfo_files():
        root = ET.parse(path).getroot()
        releases = {rel.attrib.get("version"): rel for rel in root.findall("releases/release")}
        assert "1.1.0" in releases, f"{path.name}: missing 1.1.0 release entry"
        text = " ".join("".join(releases["1.1.0"].itertext()).split())
        assert 'VOTUSTEL Linux 1.1.0 "Global Roaming"' in text, (
            f"{path.name}: 1.1.0 release entry must name Global Roaming"
        )
        assert "1.0.2" in releases, f"{path.name}: older 1.0.2 release entry must stay"


def test_appstreamcli_validate_passes_for_every_metainfo_file() -> None:
    appstreamcli = shutil.which("appstreamcli")
    if appstreamcli is None:
        pytest.fail("appstreamcli is not installed; install the appstream package to validate metainfo")

    for path in _metainfo_files():
        result = subprocess.run(
            [appstreamcli, "validate", "--no-net", "--no-color", "--strict", str(path)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        output = (result.stdout + result.stderr).strip()
        assert result.returncode == 0, f"appstreamcli validate failed for {path.name}:\n{output}"
        assert "Validation failed" not in output, output
