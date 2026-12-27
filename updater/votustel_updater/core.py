"""Core logic for the VOTUSTEL Updater.

The module is deliberately stdlib-only so the logic can be tested without GTK
or a display server. The GTK window in :mod:`votustel_updater.app` is a thin
layer over these functions.

The updater checks update sources only when the user asks it to. It reads the
installed VOTUSTEL version from the installed ``votustel-desktop-kit`` package
(or the older ``votustel-desktop`` package, or the VOTUSTEL identity module when
the package database entry is absent), finds
the latest release with a VOTUSTEL ``.deb`` asset, checks the asset's SHA-256
against the expected checksum from that source, and installs only that local
``.deb`` through ``pkexec`` and ``apt-get``. It never runs a system upgrade or
changes Ubuntu repositories.

Sources are tried in order: the GitHub releases API, the repository releases
Atom feed (served by github.com, outside the API rate limit), and a static
update manifest hosted outside GitHub. If every source fails, the UI shows one
calm message about rate limits or a blocked network.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import os
import re
import runpy
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import quote, unquote, urlparse

PROJECT_URL = "https://github.com/DDRX7GR/votustel-linux"
V1_RELEASE_URL = "https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.1.0"
RELEASES_API_URL = (
    "https://api.github.com/repos/DDRX7GR/votustel-linux/releases?per_page=30"
)
RELEASES_ATOM_URL = "https://github.com/DDRX7GR/votustel-linux/releases.atom"
# The third source is outside GitHub. The production URL is used when it is
# published; the preview URL is live now and serves the same manifest.
DEFAULT_MANIFEST_URLS = (
    "https://votustel-updater-manifest-syg93f.freebuff.site/manifest.json",
    "https://votustel-updater-manifest-syg93f-preview.freebuff.site/manifest.json",
)
ENV_RELEASES_URL = "VOTUSTEL_UPDATER_RELEASES_URL"
ENV_ATOM_URL = "VOTUSTEL_UPDATER_ATOM_URL"
ENV_MANIFEST_URL = "VOTUSTEL_UPDATER_MANIFEST_URL"

SOURCE_GITHUB_API = "GitHub releases API"
SOURCE_GITHUB_FEED = "GitHub releases feed"
SOURCE_MANIFEST = "VOTUSTEL update manifest"
ALL_SOURCES_FAILED_MESSAGE = (
    "Could not check for updates. GitHub may be rate limiting requests, "
    "or this network is blocking GitHub. Try again later."
)

# 1.0.2 ships as votustel-desktop-kit so Updater 1.0.1, which runs apt-get with
# --no-upgrade, does not skip the new package as "already installed". The
# older package name is still checked for systems with Updater 1.0.2 installed
# before the transition.
INSTALLED_PACKAGE_NAMES = ("votustel-desktop-kit", "votustel-desktop")
DISCLAIMER_LINE = (
    "SIMULATED telco branding, free non-commercial fan project, not affiliated "
    "with Vodafone, Optus or Telstra"
)

USER_AGENT = "VOTUSTEL-Updater/1.1.0"
DEFAULT_TIMEOUT = 20.0
DOWNLOAD_TIMEOUT = 300.0
INSTALL_TIMEOUT = 600.0

CONFIG_DIR_NAME = "votustel"
UPDATER_CONFIG_FILENAME = "updater.json"
PENDING_UPDATE_FILENAME = "pending_update.json"
VOTUSTEL_RELEASE_FILE = "/etc/votustel-release"
LEGACY_VOTUSTEL_RELEASE_FILE = "/etc/votustel/release"
ROUTINE_UPDATE_INTERVAL_DAYS = 14
ISO_AGE_REMINDER_DAYS = 180
APT_CHECK_PATH = "/usr/lib/update-notifier/apt-check"
RESUME_MESSAGE = "Signal restored — resuming queued update"

_HEX64_RE = re.compile(r"(?<![0-9a-fA-F])([0-9a-fA-F]{64})(?![0-9a-fA-F])")
_VERSION_RE = re.compile(
    r"^[vV]?(?:(\d+):)?(\d+(?:\.\d+)*)(?:([-+~])([0-9A-Za-z.+~-]+))?$"
)
_ASSET_VERSION_RE = re.compile(
    r"_(?P<version>\d+(?::\d+)?(?:\.[0-9A-Za-z]+)*(?:[-+~][0-9A-Za-z.+~-]+)?)_[^_]+\.deb$",
    re.IGNORECASE,
)
_DEB_NAME_RE = re.compile(
    r"(?<![A-Za-z0-9._+-])([A-Za-z0-9][A-Za-z0-9._+-]*\.deb)(?![A-Za-z0-9._+-])",
    re.IGNORECASE,
)
_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


class UpdateError(Exception):
    """Base class for errors shown to the user by the updater."""


class ChecksumMismatch(UpdateError):
    """The downloaded asset did not match the SHA-256 in the release notes."""


class DownloadError(UpdateError):
    """The release asset could not be downloaded."""


class FetchError(UpdateError):
    """An update source could not be read."""


class AllSourcesFailed(FetchError):
    """Every update source failed.

    ``str(error)`` keeps the per-source details for logs and tests. The UI
    shows :data:`ALL_SOURCES_FAILED_MESSAGE`, which is calm and does not expose
    raw HTTP errors.
    """

    def __init__(self, attempts: Sequence[tuple[str, str]]) -> None:
        self.attempts = tuple(attempts)
        details = "; ".join(f"{name}: {detail}" for name, detail in self.attempts)
        super().__init__(f"{ALL_SOURCES_FAILED_MESSAGE} Details: {details}")

    @property
    def user_message(self) -> str:
        return ALL_SOURCES_FAILED_MESSAGE


@dataclass(frozen=True, eq=False)
class Version:
    """A numeric version with optional prerelease suffix.

    ``1.0`` and ``1.0.0`` compare equal. Debian revisions that start with a
    digit (for example ``1.0.0-1ubuntu1``) are ignored for comparison. A
    non-numeric suffix such as ``-rc1`` sorts before the plain release.
    """

    numbers: tuple[int, ...]
    prerelease: str = ""
    raw: str = ""

    @classmethod
    def parse(cls, text: str) -> "Version":
        raw = str(text).strip()
        match = _VERSION_RE.match(raw)
        if match is None:
            raise ValueError(f"invalid version: {text!r}")
        numbers = tuple(int(part) for part in match.group(2).split("."))
        separator = match.group(3) or ""
        suffix = match.group(4) or ""
        prerelease = ""
        if separator == "-" and suffix and not suffix[0].isdigit():
            prerelease = suffix.lower()
        return cls(numbers=numbers, prerelease=prerelease, raw=raw)

    def numbers_padded(self, width: int) -> tuple[int, ...]:
        return self.numbers + (0,) * (width - len(self.numbers))

    def _compare(self, other: "Version") -> int:
        if not isinstance(other, Version):
            return NotImplemented
        width = max(len(self.numbers), len(other.numbers))
        left = self.numbers_padded(width)
        right = other.numbers_padded(width)
        if left < right:
            return -1
        if left > right:
            return 1
        if self.prerelease == other.prerelease:
            return 0
        if not self.prerelease:
            return 1
        if not other.prerelease:
            return -1
        return -1 if self.prerelease < other.prerelease else 1

    def __lt__(self, other: "Version") -> bool:
        result = self._compare(other)
        if result is NotImplemented:
            return NotImplemented
        return result < 0

    def __le__(self, other: "Version") -> bool:
        result = self._compare(other)
        if result is NotImplemented:
            return NotImplemented
        return result <= 0

    def __gt__(self, other: "Version") -> bool:
        result = self._compare(other)
        if result is NotImplemented:
            return NotImplemented
        return result > 0

    def __ge__(self, other: "Version") -> bool:
        result = self._compare(other)
        if result is NotImplemented:
            return NotImplemented
        return result >= 0

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return self._compare(other) == 0


@dataclass(frozen=True)
class InstalledVersion:
    version: Version
    raw: str
    source: str  # "dpkg" or "identity"


@dataclass(frozen=True)
class UpdateAsset:
    name: str
    url: str
    size: int | None = None


@dataclass(frozen=True)
class ReleaseInfo:
    tag_name: str
    version: Version
    version_text: str
    name: str
    notes: str
    asset: UpdateAsset
    checksum: str | None
    html_url: str = ""
    release_id: int | None = None


@dataclass(frozen=True)
class UpdateCheck:
    status: str  # "up_to_date", "update_available" or "no_update_asset"
    installed: InstalledVersion
    latest: ReleaseInfo | None
    message: str
    source: str = ""  # name of the source that answered, shown in the UI


@dataclass(frozen=True)
class InstallResult:
    ok: bool
    returncode: int
    message: str


FetchFn = Callable[[str], bytes]
DownloadFn = Callable[[str, Path], None]
RunnerFn = Callable[..., Any]


def _identity_candidates(identity_path: str | Path | None = None) -> list[Path]:
    if identity_path is not None:
        return [Path(identity_path)]
    module_path = Path(__file__).resolve()
    candidates: list[Path] = [
        Path("/usr/lib/votustel/apps/votustel_core/identity.py"),
    ]
    # Source checkout: updater/votustel_updater/core.py -> repo root / apps.
    if len(module_path.parents) >= 3:
        candidates.append(
            module_path.parents[2] / "apps" / "votustel_core" / "identity.py"
        )
    return candidates


def _read_dpkg_version(runner: RunnerFn | None = None) -> tuple[Version, str] | None:
    runner = runner or subprocess.run
    for package_name in INSTALLED_PACKAGE_NAMES:
        try:
            proc = runner(
                [
                    "dpkg-query",
                    "-W",
                    "-f=${Status}\t${Version}",
                    package_name,
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if getattr(proc, "returncode", 1) != 0:
            continue
        output = (getattr(proc, "stdout", "") or "").strip()
        if "\t" not in output:
            continue
        status, raw_version = output.split("\t", 1)
        if "install ok installed" not in status:
            continue
        raw_version = raw_version.strip()
        if not raw_version:
            continue
        try:
            return Version.parse(raw_version), raw_version
        except ValueError:
            continue
    return None


def _read_identity_version(
    identity_path: str | Path | None = None,
) -> tuple[Version, str] | None:
    for candidate in _identity_candidates(identity_path):
        if not candidate.is_file():
            continue
        try:
            namespace = runpy.run_path(str(candidate))
        except Exception:
            continue
        value = namespace.get("VERSION")
        if not isinstance(value, str) or not value.strip():
            continue
        raw_version = value.strip()
        try:
            return Version.parse(raw_version), raw_version
        except ValueError:
            continue
    return None


def installed_votustel_version(
    *,
    identity_path: str | Path | None = None,
    runner: RunnerFn | None = None,
) -> InstalledVersion:
    """Read the installed VOTUSTEL version, never a hardcoded fallback.

    The ``votustel-desktop-kit`` or legacy ``votustel-desktop`` package version
    is used when dpkg reports it as installed. Otherwise the ``VERSION`` value
    in the VOTUSTEL identity module is read. If neither source exists, an
    :class:`UpdateError` is raised.
    """

    package_version = _read_dpkg_version(runner)
    if package_version is not None:
        version, raw = package_version
        return InstalledVersion(version=version, raw=raw, source="dpkg")

    identity_version = _read_identity_version(identity_path)
    if identity_version is not None:
        version, raw = identity_version
        return InstalledVersion(version=version, raw=raw, source="identity")

    raise UpdateError(
        "Cannot read the installed VOTUSTEL version. "
        "The VOTUSTEL desktop package or the VOTUSTEL identity module is missing."
    )


def _fetch_bytes(url: str, *, timeout: float, label: str, accept: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": accept},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            if label == "GitHub":
                raise FetchError(
                    "GitHub refused the release request (HTTP 403). "
                    "The GitHub API may be rate limited or blocked on this network."
                ) from None
            raise FetchError(
                f"{label} refused the request (HTTP 403). "
                "It may be rate limited or blocked on this network."
            ) from None
        raise FetchError(f"{label} returned HTTP {exc.code}.") from None
    except urllib.error.URLError as exc:
        raise FetchError(f"Could not reach {label}: {exc.reason}") from None
    except (TimeoutError, OSError) as exc:
        raise FetchError(f"Could not reach {label}: {exc}") from None


def default_fetch(url: str, timeout: float = DEFAULT_TIMEOUT) -> bytes:
    return _fetch_bytes(
        url,
        timeout=timeout,
        label="GitHub",
        accept="application/vnd.github+json",
    )


def default_atom_fetch(url: str, timeout: float = DEFAULT_TIMEOUT) -> bytes:
    return _fetch_bytes(
        url,
        timeout=timeout,
        label="GitHub releases feed",
        accept="application/atom+xml, application/xml;q=0.9, */*;q=0.8",
    )


def default_manifest_fetch(url: str, timeout: float = DEFAULT_TIMEOUT) -> bytes:
    return _fetch_bytes(
        url,
        timeout=timeout,
        label="VOTUSTEL update manifest",
        accept="application/json, */*;q=0.8",
    )


def releases_api_url() -> str:
    override = os.environ.get(ENV_RELEASES_URL, "").strip()
    return override or RELEASES_API_URL


def releases_atom_url() -> str:
    override = os.environ.get(ENV_ATOM_URL, "").strip()
    return override or RELEASES_ATOM_URL


def manifest_urls() -> tuple[str, ...]:
    override = os.environ.get(ENV_MANIFEST_URL, "").strip()
    return (override,) if override else DEFAULT_MANIFEST_URLS


def manifest_url() -> str:
    return manifest_urls()[0]


def fetch_releases(
    url: str | None = None, *, fetch: FetchFn | None = None
) -> list[dict[str, Any]]:
    target = url or releases_api_url()
    fetcher = fetch or default_fetch
    try:
        raw = fetcher(target)
    except UpdateError:
        raise
    except Exception as exc:  # noqa: BLE001 - reported to the user cleanly
        raise FetchError(f"Could not get the release list: {exc}") from None
    try:
        text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
        raise FetchError("GitHub sent an invalid release list.") from None
    if isinstance(payload, Mapping):
        # A single release object is fine, but an API error object is not data.
        if "tag_name" not in payload and "assets" not in payload:
            raise FetchError("GitHub sent an error instead of a release list.")
        payload = [payload]
    if not isinstance(payload, list):
        raise FetchError("GitHub sent an invalid release list.")
    releases: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, Mapping):
            raise FetchError("GitHub sent an invalid release list.")
        tag = item.get("tag_name")
        if not isinstance(tag, str) or not tag.strip():
            raise FetchError("GitHub sent an invalid release list.")
        assets = item.get("assets")
        if assets is not None and not isinstance(assets, list):
            raise FetchError("GitHub sent an invalid release list.")
        releases.append(dict(item))
    return releases


class _ReleaseHTMLParser(HTMLParser):
    """Turn GitHub release-note HTML into readable plain text."""

    _BLOCK_TAGS = {
        "blockquote",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "li",
        "ol",
        "p",
        "pre",
        "table",
        "tr",
        "ul",
    }
    _SKIP_TAGS = {"script", "style"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in self._SKIP_TAGS:
            self._skip += 1
            return
        if self._skip:
            return
        if tag == "li":
            self.parts.append("\n- ")
        elif tag == "br":
            self.parts.append("\n")
        elif tag in self._BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self._SKIP_TAGS:
            if self._skip:
                self._skip -= 1
            return
        if self._skip:
            return
        if tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def _html_to_text(value: str) -> str:
    parser = _ReleaseHTMLParser()
    try:
        parser.feed(value)
        parser.close()
    except Exception:  # noqa: BLE001 - keep the raw notes as a last resort
        return value.strip()
    lines: list[str] = []
    for raw_line in "".join(parser.parts).splitlines():
        line = re.sub(r"[ \t]+", " ", raw_line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def _tag_from_release_link(link: str) -> str:
    marker = "/releases/tag/"
    if marker in link:
        return unquote(link.split(marker, 1)[1]).strip("/")
    return ""


def parse_releases_atom(raw: bytes | str) -> list[dict[str, Any]]:
    """Parse the repository releases Atom feed into release records.

    GitHub's Atom feed includes the rendered release notes. The feed is served
    by github.com and is not subject to the API's 60 requests per hour limit.
    """

    try:
        text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
        root = ET.fromstring(text)
    except (UnicodeDecodeError, ET.ParseError, TypeError, ValueError):
        raise FetchError("GitHub sent an invalid releases feed.") from None
    entries = root.findall("atom:entry", _ATOM_NS)
    if not entries:
        raise FetchError("GitHub sent an empty releases feed.")

    releases: list[dict[str, Any]] = []
    for entry in entries:
        href = ""
        for link in entry.findall("atom:link", _ATOM_NS):
            if link.attrib.get("rel", "alternate") == "alternate":
                href = link.attrib.get("href", "").strip()
                break
        tag = _tag_from_release_link(href)
        if not tag:
            entry_id = (entry.findtext("atom:id", default="", namespaces=_ATOM_NS) or "").strip()
            tag = entry_id.rsplit("/", 1)[-1].strip() if entry_id else ""
        if not tag:
            continue
        title = (entry.findtext("atom:title", default="", namespaces=_ATOM_NS) or "").strip()
        content_html = entry.findtext("atom:content", default="", namespaces=_ATOM_NS) or ""
        notes = _html_to_text(content_html) or content_html.strip()
        asset_names: list[str] = []
        for match in _DEB_NAME_RE.finditer(notes):
            name = match.group(1)
            if name not in asset_names and _asset_rank(name) is not None:
                asset_names.append(name)
        assets = [
            {
                "name": name,
                "browser_download_url": (
                    f"{PROJECT_URL}/releases/download/{quote(tag, safe='')}/"
                    f"{quote(name, safe='')}"
                ),
            }
            for name in asset_names
        ]
        html_url = href if href.startswith(("http://", "https://")) else (
            f"{PROJECT_URL}/releases/tag/{quote(tag, safe='')}"
        )
        try:
            prerelease = bool(Version.parse(tag).prerelease)
        except ValueError:
            prerelease = False
        releases.append(
            {
                "tag_name": tag,
                "name": title or tag,
                "body": notes,
                "html_url": html_url,
                "draft": False,
                "prerelease": prerelease,
                "assets": assets,
            }
        )
    if not releases:
        raise FetchError("GitHub releases feed has no release entries.")
    return releases


def fetch_releases_atom(
    url: str | None = None, *, fetch: FetchFn | None = None
) -> list[dict[str, Any]]:
    target = url or releases_atom_url()
    fetcher = fetch or default_atom_fetch
    try:
        raw = fetcher(target)
    except UpdateError:
        raise
    except Exception as exc:  # noqa: BLE001 - reported to the user cleanly
        raise FetchError(f"Could not get the releases feed: {exc}") from None
    return parse_releases_atom(raw)


def parse_update_manifest(raw: bytes | str) -> ReleaseInfo:
    """Parse the static JSON manifest used as the third update source."""

    try:
        text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
        raise FetchError("The update manifest is not valid JSON.") from None
    if not isinstance(payload, Mapping):
        raise FetchError("The update manifest is not a JSON object.")

    tag_name = str(payload.get("tag_name") or "").strip()
    version_raw = str(payload.get("version") or tag_name or "").strip()
    if not version_raw:
        raise FetchError("The update manifest does not name a version.")
    if not tag_name:
        tag_name = version_raw if version_raw[:1] in ("v", "V") else f"v{version_raw}"
    try:
        version = Version.parse(version_raw)
    except ValueError:
        raise FetchError("The update manifest has an invalid version.") from None
    version_text = version_raw[1:] if version_raw[:1] in ("v", "V") else version_raw

    asset_url = str(payload.get("asset_url") or "").strip()
    parsed_url = urlparse(asset_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        raise FetchError("The update manifest has an invalid asset URL.")
    asset_name = str(payload.get("asset_name") or "").strip()
    if not asset_name:
        asset_name = unquote(Path(parsed_url.path).name)
    if _asset_rank(asset_name) != 0:
        raise FetchError(
            "The update manifest must name the votustel-desktop .deb package."
        )

    checksum_raw = str(payload.get("sha256") or payload.get("checksum") or "").strip()
    if not _HEX64_RE.fullmatch(checksum_raw):
        raise FetchError("The update manifest does not contain a valid SHA-256 checksum.")
    checksum = checksum_raw.lower()

    notes = payload.get("release_notes")
    if notes is None:
        notes = payload.get("notes", payload.get("body", ""))
    notes_text = str(notes or "")
    display_name = str(payload.get("name") or f"VOTUSTEL Linux {version_text}").strip()
    raw_size = payload.get("size")
    size = raw_size if isinstance(raw_size, int) and not isinstance(raw_size, bool) and raw_size >= 0 else None
    html_url = str(
        payload.get("html_url")
        or f"{PROJECT_URL}/releases/tag/{quote(tag_name, safe='')}"
    )
    return ReleaseInfo(
        tag_name=tag_name,
        version=version,
        version_text=version_text,
        name=display_name,
        notes=notes_text,
        asset=UpdateAsset(name=asset_name, url=asset_url, size=size),
        checksum=checksum,
        html_url=html_url,
        release_id=None,
    )


def fetch_update_manifest(
    url: str | None = None, *, fetch: FetchFn | None = None
) -> ReleaseInfo:
    target = url or manifest_url()
    fetcher = fetch or default_manifest_fetch
    try:
        raw = fetcher(target)
    except UpdateError:
        raise
    except Exception as exc:  # noqa: BLE001 - reported to the user cleanly
        raise FetchError(f"Could not get the update manifest: {exc}") from None
    return parse_update_manifest(raw)


def asset_version_from_name(name: str) -> str | None:
    match = _ASSET_VERSION_RE.search(Path(name).name)
    if match is None:
        return None
    return match.group("version")


def _asset_rank(name: str) -> int | None:
    lower = name.lower()
    if not lower.endswith(".deb"):
        return None
    if "dev-cyber" in lower:
        return None
    if lower.startswith("votustel-updater_"):
        # The updater package updates only this app, not the VOTUSTEL system.
        return None
    if lower.startswith("votustel-desktop_"):
        return 0
    if lower.startswith(("votustel-linux_", "votustel_")):
        return 1
    return None


def select_update_asset(assets: Sequence[Mapping[str, Any]] | None) -> UpdateAsset | None:
    """Choose the VOTUSTEL OS ``.deb`` asset from a release.

    A ``votustel-desktop_<version>_all.deb`` asset is preferred and other
    VOTUSTEL OS packages (``votustel-linux_*`` or ``votustel_*``) are
    accepted. Unrelated ``.deb`` files, ``votustel-dev-cyber`` and the
    updater-only ``votustel-updater`` package are never selected.
    """

    best: tuple[int, UpdateAsset] | None = None
    for item in assets or []:
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name") or "").strip()
        url = str(item.get("browser_download_url") or "").strip()
        if not name or not url:
            continue
        rank = _asset_rank(name)
        if rank is None:
            continue
        raw_size = item.get("size")
        size = raw_size if isinstance(raw_size, int) and raw_size >= 0 else None
        candidate = UpdateAsset(name=name, url=url, size=size)
        if best is None or rank < best[0]:
            best = (rank, candidate)
    return best[1] if best is not None else None


def extract_sha256_for_asset(notes: str | None, asset_name: str) -> str | None:
    """Extract the SHA-256 checksum for ``asset_name`` from release notes.

    Supports lines such as ``SHA-256: <hash>``, a ``sha256sum`` line containing
    the asset filename, and Markdown tables. If the notes contain one hash,
    that hash is used. If there are several hashes, the one associated with
    the asset filename (or clearly labelled as the ``.deb`` checksum) is used;
    otherwise ``None`` is returned rather than guessing.
    """

    if not notes or not asset_name:
        return None
    lines = str(notes).splitlines()
    hits: list[tuple[int, str, str]] = []
    for index, line in enumerate(lines):
        for match in _HEX64_RE.finditer(line):
            hits.append((index, match.group(1).lower(), line))
    if not hits:
        return None

    asset_lower = Path(asset_name).name.lower()
    stem_match = re.split(r"_\d", asset_lower, maxsplit=1)
    stem = stem_match[0] if stem_match else asset_lower

    def block(index: int) -> str:
        """Return the nearby non-blank paragraph around a hash line."""
        start = index
        while start > 0 and index - start < 2 and lines[start - 1].strip():
            start -= 1
        end = index + 1
        while end < len(lines) and end - index <= 2 and lines[end].strip():
            end += 1
        return "\n".join(lines[start:end]).lower()

    # Prefer a hash on the same line as the asset filename. This keeps
    # adjacent bullets and multi-row Markdown tables correctly paired.
    for index, digest, line in hits:
        if asset_lower in line.lower():
            return digest
    if stem and stem != asset_lower:
        for index, digest, line in hits:
            if stem in line.lower():
                return digest
    for index, digest, _line in hits:
        if asset_lower in block(index):
            return digest
    if stem and stem != asset_lower:
        for index, digest, _line in hits:
            if stem in block(index):
                return digest

    labelled: list[tuple[int, str, str]] = []
    for index, digest, line in hits:
        context = block(index)
        compact = (line + "\n" + context).lower().replace("-", "").replace("_", "").replace(" ", "")
        if "sha256" in compact:
            labelled.append((index, digest, context))

    deb_labelled = {
        digest for _index, digest, line in hits
        if ".deb" in line.lower() or re.search(r"\bdeb\b", line.lower())
    }
    if len(deb_labelled) == 1:
        return next(iter(deb_labelled))

    labelled_hashes = {digest for _index, digest, _context in labelled}
    if len(labelled_hashes) == 1:
        return next(iter(labelled_hashes))

    unique_hashes = list(dict.fromkeys(digest for _index, digest, _line in hits))
    if len(unique_hashes) == 1:
        return unique_hashes[0]

    deb_context = {
        digest for index, digest, _line in hits
        if ".deb" in block(index) or re.search(r"\bdeb\b", block(index))
    }
    if len(deb_context) == 1:
        return next(iter(deb_context))

    return None


def _display_tag_version(tag: str) -> str:
    text = tag.strip()
    if text[:1] in ("v", "V"):
        text = text[1:]
    return text


def find_update_release(
    releases: Sequence[Mapping[str, Any]] | None,
) -> ReleaseInfo | None:
    """Return the newest non-draft, non-prerelease release with an OS `.deb`."""

    best: ReleaseInfo | None = None
    for release in releases or []:
        if not isinstance(release, Mapping):
            continue
        if release.get("draft") or release.get("prerelease"):
            continue
        asset = select_update_asset(release.get("assets") or [])
        if asset is None:
            continue
        body = str(release.get("body") or "")
        tag_name = str(release.get("tag_name") or "").strip()
        version: Version | None = None
        version_text = ""
        if tag_name:
            try:
                version = Version.parse(tag_name)
                version_text = _display_tag_version(tag_name)
            except ValueError:
                version = None
        if version is None:
            asset_version = asset_version_from_name(asset.name)
            if asset_version:
                try:
                    version = Version.parse(asset_version)
                    version_text = asset_version
                except ValueError:
                    version = None
        if version is None:
            continue
        release_id = release.get("id")
        info = ReleaseInfo(
            tag_name=tag_name,
            version=version,
            version_text=version_text or str(version.numbers_padded(1)[0]),
            name=str(release.get("name") or tag_name or version_text),
            notes=body,
            asset=asset,
            checksum=extract_sha256_for_asset(body, asset.name),
            html_url=str(release.get("html_url") or ""),
            release_id=release_id if isinstance(release_id, int) else None,
        )
        if best is None or info.version > best.version:
            best = info
    return best


def _newest_stable_version(releases: Sequence[Mapping[str, Any]] | None) -> Version | None:
    """Return the highest version tag among non-draft, non-prerelease releases."""

    newest: Version | None = None
    for release in releases or []:
        if not isinstance(release, Mapping):
            continue
        if release.get("draft") or release.get("prerelease"):
            continue
        tag_name = str(release.get("tag_name") or "").strip()
        if not tag_name:
            continue
        try:
            version = Version.parse(tag_name)
        except ValueError:
            continue
        if newest is None or version > newest:
            newest = version
    return newest


def _check_releases(
    installed: InstalledVersion,
    releases: Sequence[Mapping[str, Any]] | None,
    *,
    source: str,
) -> UpdateCheck:
    newest_version = _newest_stable_version(releases)
    update_release = find_update_release(releases)

    # If the newest stable release is not newer than the installed system,
    # there is nothing to do, even when that release has no .deb asset (the
    # real v1.0 release ships only the ISO).
    if newest_version is not None and newest_version <= installed.version:
        latest = (
            update_release
            if update_release is not None and update_release.version == newest_version
            else None
        )
        return UpdateCheck(
            status="up_to_date",
            installed=installed,
            latest=latest,
            message="You are up to date",
            source=source,
        )

    if update_release is None:
        return UpdateCheck(
            status="no_update_asset",
            installed=installed,
            latest=None,
            message="No VOTUSTEL update package was found in the latest releases.",
            source=source,
        )
    if update_release.version > installed.version:
        return UpdateCheck(
            status="update_available",
            installed=installed,
            latest=update_release,
            message=f"Version {update_release.version_text} is available.",
            source=source,
        )
    return UpdateCheck(
        status="no_update_asset",
        installed=installed,
        latest=None,
        message="No VOTUSTEL update package newer than the installed version was found.",
        source=source,
    )


def _check_manifest(
    installed: InstalledVersion, release: ReleaseInfo, *, source: str
) -> UpdateCheck:
    if release.version <= installed.version:
        return UpdateCheck(
            status="up_to_date",
            installed=installed,
            latest=release,
            message="You are up to date",
            source=source,
        )
    return UpdateCheck(
        status="update_available",
        installed=installed,
        latest=release,
        message=f"Version {release.version_text} is available.",
        source=source,
    )


def check_for_update(
    installed: InstalledVersion,
    *,
    releases_url: str | None = None,
    fetch: FetchFn | None = None,
    atom_url: str | None = None,
    atom_fetch: FetchFn | None = None,
    manifest_url: str | None = None,
    manifest_fetch: FetchFn | None = None,
) -> UpdateCheck:
    """Check update sources in order and compare with the installed version.

    1. GitHub releases API (the existing source).
    2. GitHub releases Atom feed (github.com, outside the API rate limit).
    3. Static VOTUSTEL update manifest hosted outside GitHub.

    A custom ``fetch`` is used for every source unless a source-specific
    ``atom_fetch`` or ``manifest_fetch`` is supplied.
    """

    attempts: list[tuple[str, str]] = []

    api_fetcher = fetch or default_fetch
    try:
        releases = fetch_releases(releases_url, fetch=api_fetcher)
        return _check_releases(installed, releases, source=SOURCE_GITHUB_API)
    except Exception as exc:  # noqa: BLE001 - keep trying the other sources
        attempts.append((SOURCE_GITHUB_API, str(exc) or exc.__class__.__name__))

    feed_fetcher = atom_fetch or fetch or default_atom_fetch
    try:
        atom_releases = fetch_releases_atom(atom_url, fetch=feed_fetcher)
        result = _check_releases(installed, atom_releases, source=SOURCE_GITHUB_FEED)
        if result.status == "update_available":
            if result.latest is None or not result.latest.checksum:
                raise FetchError(
                    "GitHub releases feed did not include a SHA-256 checksum for the update package."
                )
            return result
        if result.status == "up_to_date":
            return result
        raise FetchError("GitHub releases feed did not include a VOTUSTEL update package.")
    except Exception as exc:  # noqa: BLE001 - keep trying the other sources
        attempts.append((SOURCE_GITHUB_FEED, str(exc) or exc.__class__.__name__))

    manifest_fetcher = manifest_fetch or fetch or default_manifest_fetch
    targets = (manifest_url,) if manifest_url else manifest_urls()
    for target in targets:
        try:
            release = fetch_update_manifest(target, fetch=manifest_fetcher)
            return _check_manifest(installed, release, source=SOURCE_MANIFEST)
        except Exception as exc:  # noqa: BLE001 - keep trying the other manifest URLs
            attempts.append(
                (f"{SOURCE_MANIFEST} ({target})", str(exc) or exc.__class__.__name__)
            )

    raise AllSourcesFailed(attempts)


def default_download(url: str, dest_path: Path, timeout: float = DOWNLOAD_TIMEOUT) -> None:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/octet-stream",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            with open(dest_path, "wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
    except urllib.error.HTTPError as exc:
        raise DownloadError(f"The update download failed with HTTP {exc.code}.") from None
    except urllib.error.URLError as exc:
        raise DownloadError(f"Could not download the update: {exc.reason}") from None
    except OSError as exc:
        raise DownloadError(f"Could not save the update: {exc}") from None


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_update(
    release: ReleaseInfo,
    dest_dir: str | Path,
    *,
    downloader: DownloadFn | None = None,
    expected_sha256: str | None = None,
) -> Path:
    """Download the release .deb and verify it against the release-notes hash.

    On a checksum mismatch the partial file is deleted and
    :class:`ChecksumMismatch` is raised. No installer is ever started here.
    """

    checksum = expected_sha256 if expected_sha256 is not None else release.checksum
    if not checksum or not _HEX64_RE.fullmatch(checksum.strip()):
        raise UpdateError(
            "The release notes do not contain a valid SHA-256 checksum for this update."
        )
    expected = checksum.strip().lower()

    asset_name = Path(release.asset.name).name
    if not asset_name.lower().endswith(".deb"):
        raise UpdateError("The release asset is not a .deb package.")
    destination_dir = Path(dest_dir)
    destination_dir.mkdir(parents=True, exist_ok=True)
    final_path = destination_dir / asset_name
    temp_path = destination_dir / (asset_name + ".part")
    if temp_path.exists():
        temp_path.unlink()
    if final_path.exists():
        final_path.unlink()

    downloader = downloader or default_download
    try:
        downloader(release.asset.url, temp_path)
    except UpdateError:
        temp_path.unlink(missing_ok=True)
        raise
    except Exception as exc:  # noqa: BLE001 - convert to a user-facing error
        temp_path.unlink(missing_ok=True)
        raise DownloadError(f"Could not download the update: {exc}") from None

    if not temp_path.is_file():
        raise DownloadError("The update download did not create a file.")
    actual = sha256_file(temp_path)
    if not hmac.compare_digest(actual, expected):
        temp_path.unlink(missing_ok=True)
        raise ChecksumMismatch(
            f"SHA-256 mismatch for {asset_name}: expected {expected}, got {actual}. "
            "The update was not installed."
        )
    os.replace(temp_path, final_path)
    return final_path


def install_command(deb_path: str | Path) -> list[str]:
    """Return the PolicyKit command that installs only the local .deb.

    The command does not use ``--no-upgrade``: apt-get skips an installed
    package with the same name under that flag, which would block VOTUSTEL
    updates. It does not use ``--no-remove`` either: an existing 1.0.1 system
    with standalone Updater 1.0.2 must let apt remove the old
    ``votustel-desktop`` and ``votustel-updater`` packages through
    Breaks/Replaces when it installs ``votustel-desktop-kit``. Only the local
    VOTUSTEL ``.deb`` is passed; no Ubuntu package is named, and no system
    upgrade, ``dist-upgrade``, repository refresh or APT source change is run.
    """

    pkexec = shutil.which("pkexec") or "/usr/bin/pkexec"
    apt_get = shutil.which("apt-get") or "/usr/bin/apt-get"
    path = Path(deb_path).resolve()
    return [
        pkexec,
        apt_get,
        "install",
        "-y",
        "--no-install-recommends",
        str(path),
    ]


def install_update(
    deb_path: str | Path,
    *,
    runner: RunnerFn | None = None,
) -> InstallResult:
    """Install only ``deb_path`` through the normal desktop package helper."""

    path = Path(deb_path)
    if not path.is_file() or path.suffix.lower() != ".deb":
        raise UpdateError("The downloaded update is not a .deb package.")
    command = install_command(path)
    runner = runner or subprocess.run
    try:
        proc = runner(
            command,
            capture_output=True,
            text=True,
            timeout=INSTALL_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        raise UpdateError("The package installer timed out.") from None
    except FileNotFoundError as exc:
        raise UpdateError(f"The package helper could not be started: {exc}") from None
    except OSError as exc:
        raise UpdateError(f"The package helper could not be started: {exc}") from None

    returncode = int(getattr(proc, "returncode", 1))
    if returncode == 0:
        return InstallResult(True, 0, "The update was installed.")
    detail = (getattr(proc, "stderr", "") or getattr(proc, "stdout", "") or "").strip()
    if len(detail) > 300:
        detail = detail[-300:]
    if returncode in (126, 127):
        message = (
            "The update was not installed. "
            "The admin password prompt was cancelled or not allowed."
        )
    else:
        message = f"The update was not installed. The package helper returned code {returncode}."
    if detail:
        message = f"{message} {detail}"
    return InstallResult(False, returncode, message)


# ---------------------------------------------------------------------------
# Local user config (XDG_CONFIG_HOME/votustel/updater.json)
# ---------------------------------------------------------------------------


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path(os.environ.get("HOME") or Path.home()) / ".config"
    return root / CONFIG_DIR_NAME


def updater_config_path() -> Path:
    return config_dir() / UPDATER_CONFIG_FILENAME


def pending_update_path() -> Path:
    return config_dir() / PENDING_UPDATE_FILENAME


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def load_updater_config(path: str | Path | None = None) -> dict[str, Any]:
    """Read updater.json; a missing or corrupt file is treated as empty."""

    target = Path(path) if path is not None else updater_config_path()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dict(payload) if isinstance(payload, Mapping) else {}


def save_updater_config(data: Mapping[str, Any], path: str | Path | None = None) -> None:
    target = Path(path) if path is not None else updater_config_path()
    _atomic_write_json(target, data)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return _as_utc(datetime.fromisoformat(text))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Pacing: routine VOTUSTEL checks at most once every 14 days
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UpdateCheckDecision:
    check: bool
    reason: str
    next_check_at: datetime | None = None
    days_since_last_check: float | None = None


def last_check_time(path: str | Path | None = None) -> datetime | None:
    return _parse_timestamp(load_updater_config(path).get("last_check"))


def record_check_time(
    when: datetime | None = None, path: str | Path | None = None
) -> datetime:
    """Store the time of a completed update check in updater.json."""

    moment = _as_utc(when or datetime.now(timezone.utc))
    config = load_updater_config(path)
    config["last_check"] = moment.isoformat(timespec="seconds")
    save_updater_config(config, path)
    return moment


def decide_app_update_check(
    *,
    manual: bool = False,
    now: datetime | None = None,
    path: str | Path | None = None,
) -> UpdateCheckDecision:
    """Decide if a VOTUSTEL app update check should run now.

    A manual click always checks immediately. A routine check runs at most
    once every :data:`ROUTINE_UPDATE_INTERVAL_DAYS` days.
    """

    if manual:
        return UpdateCheckDecision(True, "Manual checks always run immediately.")
    current = _as_utc(now or datetime.now(timezone.utc))
    last = last_check_time(path)
    if last is None:
        return UpdateCheckDecision(True, "No previous update check is saved.")
    elapsed = current - last
    next_check = last + timedelta(days=ROUTINE_UPDATE_INTERVAL_DAYS)
    if elapsed >= timedelta(days=ROUTINE_UPDATE_INTERVAL_DAYS):
        return UpdateCheckDecision(
            True,
            f"The last check was more than {ROUTINE_UPDATE_INTERVAL_DAYS} days ago.",
            next_check_at=next_check,
            days_since_last_check=elapsed.total_seconds() / 86400.0,
        )
    return UpdateCheckDecision(
        False,
        f"Routine VOTUSTEL checks run at most once every "
        f"{ROUTINE_UPDATE_INTERVAL_DAYS} days. Use Check for updates to check now.",
        next_check_at=next_check,
        days_since_last_check=elapsed.total_seconds() / 86400.0,
    )


# ---------------------------------------------------------------------------
# Ubuntu security update alert (read-only; never installs Ubuntu packages)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SecurityUpdateStatus:
    checked: bool
    security_count: int = 0
    total_count: int = 0
    source: str = ""
    message: str = ""

    @property
    def has_security_updates(self) -> bool:
        return self.checked and self.security_count > 0


def parse_apt_check_output(text: str | None) -> tuple[int, int] | None:
    """Parse ``apt-check`` output such as ``3;12`` into (security, total)."""

    for line in reversed((text or "").splitlines()):
        match = re.search(r"(\d+)\s*[;\s]\s*(\d+)", line.strip())
        if match is not None:
            return int(match.group(1)), int(match.group(2))
    return None


def parse_apt_upgrade_output(text: str | None) -> tuple[int, int]:
    """Parse simulated ``apt-get -s upgrade`` output into (security, total)."""

    security = 0
    total = 0
    for line in (text or "").splitlines():
        stripped = line.strip()
        if not stripped.startswith("Inst "):
            continue
        total += 1
        if "security" in stripped.lower():
            security += 1
    return security, total


def security_alert_message(status: SecurityUpdateStatus) -> str:
    """Return the warning banner text, or an empty string when calm."""

    if not status.checked or status.security_count <= 0:
        return ""
    patch_word = "patch" if status.security_count == 1 else "patches"
    update_word = "update" if status.total_count == 1 else "updates"
    return (
        f"Ubuntu security updates are available: {status.security_count} critical "
        f"security {patch_word} ({status.total_count} package {update_word} in total). "
        "Install them with Ubuntu's own updater (Software Updater). "
        "VOTUSTEL Updater never installs Ubuntu packages."
    )


def check_ubuntu_security_updates(
    *,
    runner: RunnerFn | None = None,
    apt_check_path: str | Path = APT_CHECK_PATH,
    apt_get: str | None = None,
) -> SecurityUpdateStatus:
    """Check for pending Ubuntu security updates without installing anything.

    It first runs Ubuntu's ``apt-check`` helper (read-only). If that helper is
    missing, it runs ``apt-get -s upgrade``, which is a simulation only. No
    Ubuntu package is downloaded, installed or upgraded by this function.
    """

    run = runner or subprocess.run
    try:
        proc = run(
            [str(apt_check_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except Exception:  # noqa: BLE001 - optional Ubuntu helper
        proc = None
    if proc is not None and int(getattr(proc, "returncode", 1)) == 0:
        text = "\n".join(
            str(part)
            for part in (
                getattr(proc, "stderr", "") or "",
                getattr(proc, "stdout", "") or "",
            )
            if part
        )
        parsed = parse_apt_check_output(text)
        if parsed is not None:
            security, total = parsed
            status = SecurityUpdateStatus(True, security, total, "apt-check")
            return SecurityUpdateStatus(
                True, security, total, "apt-check", security_alert_message(status)
            )

    apt = apt_get or shutil.which("apt-get") or "/usr/bin/apt-get"
    try:
        proc = run(
            [apt, "-s", "upgrade"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except Exception:  # noqa: BLE001 - never break the window
        return SecurityUpdateStatus(
            False, message="Ubuntu security updates could not be checked on this system."
        )
    if int(getattr(proc, "returncode", 1)) != 0:
        return SecurityUpdateStatus(
            False, message="Ubuntu security updates could not be checked on this system."
        )
    security, total = parse_apt_upgrade_output(getattr(proc, "stdout", "") or "")
    status = SecurityUpdateStatus(True, security, total, "apt-get -s upgrade")
    return SecurityUpdateStatus(
        True,
        security,
        total,
        "apt-get -s upgrade",
        security_alert_message(status),
    )


# ---------------------------------------------------------------------------
# Soft ISO age reminder (read BUILD_DATE from /etc/votustel-release)
# ---------------------------------------------------------------------------

_KEY_VALUE_RE = re.compile(
    r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$"
)


def read_key_value_file(path: str | Path) -> dict[str, str]:
    """Read simple ``KEY=VALUE`` shell-style lines into a dictionary."""

    values: dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return values
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = _KEY_VALUE_RE.match(line)
        if match is None:
            continue
        value = match.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[match.group(1)] = value
    return values


def read_base_build_date(release_file: str | Path = VOTUSTEL_RELEASE_FILE) -> date | None:
    """Return the base build date from /etc/votustel-release, if present."""

    candidates = [Path(release_file)]
    if str(release_file) == VOTUSTEL_RELEASE_FILE:
        candidates.append(Path(LEGACY_VOTUSTEL_RELEASE_FILE))
    for candidate in candidates:
        raw = read_key_value_file(candidate).get("BUILD_DATE", "").strip()
        if not raw:
            continue
        try:
            return date.fromisoformat(raw)
        except ValueError:
            continue
    return None


@dataclass(frozen=True)
class IsoAgeReminder:
    build_date: date
    age_days: int
    message: str


ISO_DISMISS_KEY = "iso_reminder_dismissed_for"


def iso_age_reminder(
    *,
    today: date | None = None,
    release_file: str | Path = VOTUSTEL_RELEASE_FILE,
    path: str | Path | None = None,
) -> IsoAgeReminder | None:
    """Return a soft reminder when the base image is over 180 days old."""

    build_date = read_base_build_date(release_file)
    if build_date is None:
        return None
    current = today or date.today()
    age_days = (current - build_date).days
    if age_days <= ISO_AGE_REMINDER_DAYS:
        return None
    if load_updater_config(path).get(ISO_DISMISS_KEY) == build_date.isoformat():
        return None
    message = (
        f"This VOTUSTEL base image was built {age_days} days ago "
        f"({build_date.isoformat()}). Consider a newer VOTUSTEL release and install "
        "Ubuntu security updates with Ubuntu's own updater. This reminder blocks nothing."
    )
    return IsoAgeReminder(build_date=build_date, age_days=age_days, message=message)


def dismiss_iso_reminder(
    build_date: date, path: str | Path | None = None
) -> None:
    """Remember that the reminder for this base build date was dismissed."""

    config = load_updater_config(path)
    config[ISO_DISMISS_KEY] = build_date.isoformat()
    save_updater_config(config, path)


# ---------------------------------------------------------------------------
# Pending update queue: ~/.config/votustel/pending_update.json
# ---------------------------------------------------------------------------


def _valid_checksum(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if not _HEX64_RE.fullmatch(raw):
        raise UpdateError("The pending update does not contain a valid SHA-256 checksum.")
    return raw


@dataclass(frozen=True)
class PendingUpdate:
    version_text: str
    tag_name: str
    name: str
    notes: str
    asset_name: str
    asset_url: str
    checksum: str
    asset_size: int | None = None
    html_url: str = ""
    release_id: int | None = None
    source: str = ""
    reason: str = "update_found"
    saved_at: str = ""

    def to_release(self) -> ReleaseInfo:
        text = (self.tag_name or self.version_text).strip()
        try:
            version = Version.parse(text)
        except ValueError:
            try:
                version = Version.parse(self.version_text)
            except ValueError:
                raise UpdateError("The pending update has an invalid version.") from None
        return ReleaseInfo(
            tag_name=self.tag_name,
            version=version,
            version_text=self.version_text,
            name=self.name,
            notes=self.notes,
            asset=UpdateAsset(
                name=self.asset_name, url=self.asset_url, size=self.asset_size
            ),
            checksum=self.checksum,
            html_url=self.html_url,
            release_id=self.release_id,
        )


def save_pending_update(
    release: ReleaseInfo,
    *,
    reason: str = "update_found",
    source: str = "",
    path: str | Path | None = None,
    when: datetime | None = None,
) -> PendingUpdate:
    """Save an update or an interrupted download to pending_update.json."""

    checksum = _valid_checksum(release.checksum)
    asset_name = Path(release.asset.name).name
    if not asset_name.lower().endswith(".deb"):
        raise UpdateError("Only a VOTUSTEL .deb update can be queued.")
    saved_at = _as_utc(when or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    pending = PendingUpdate(
        version_text=release.version_text,
        tag_name=release.tag_name,
        name=release.name,
        notes=release.notes,
        asset_name=asset_name,
        asset_url=release.asset.url,
        checksum=checksum,
        asset_size=release.asset.size,
        html_url=release.html_url,
        release_id=release.release_id,
        source=source,
        reason=reason,
        saved_at=saved_at,
    )
    target = Path(path) if path is not None else pending_update_path()
    _atomic_write_json(
        target,
        {
            "version": pending.version_text,
            "tag_name": pending.tag_name,
            "name": pending.name,
            "notes": pending.notes,
            "asset_name": pending.asset_name,
            "asset_url": pending.asset_url,
            "asset_size": pending.asset_size,
            "sha256": pending.checksum,
            "html_url": pending.html_url,
            "release_id": pending.release_id,
            "source": pending.source,
            "reason": pending.reason,
            "saved_at": pending.saved_at,
        },
    )
    return pending


def load_pending_update(path: str | Path | None = None) -> PendingUpdate | None:
    """Read pending_update.json; a missing or invalid file returns ``None``."""

    target = Path(path) if path is not None else pending_update_path()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, Mapping):
        return None
    version_text = str(payload.get("version") or "").strip()
    asset_name = str(payload.get("asset_name") or "").strip()
    asset_url = str(payload.get("asset_url") or "").strip()
    try:
        checksum = _valid_checksum(payload.get("sha256") or payload.get("checksum"))
    except UpdateError:
        return None
    url = urlparse(asset_url)
    if (
        not version_text
        or not asset_name.lower().endswith(".deb")
        or url.scheme != "https"
        or not url.netloc
    ):
        return None
    tag_text = str(payload.get("tag_name") or "").strip()
    try:
        Version.parse(tag_text or version_text)
    except ValueError:
        return None
    raw_size = payload.get("asset_size")
    size = (
        raw_size
        if isinstance(raw_size, int) and not isinstance(raw_size, bool) and raw_size >= 0
        else None
    )
    release_id = payload.get("release_id")
    return PendingUpdate(
        version_text=version_text,
        tag_name=str(payload.get("tag_name") or "").strip(),
        name=str(payload.get("name") or f"VOTUSTEL Linux {version_text}").strip(),
        notes=str(payload.get("notes") or ""),
        asset_name=Path(asset_name).name,
        asset_url=asset_url,
        checksum=checksum,
        asset_size=size,
        html_url=str(payload.get("html_url") or ""),
        release_id=release_id if isinstance(release_id, int) else None,
        source=str(payload.get("source") or ""),
        reason=str(payload.get("reason") or "update_found"),
        saved_at=str(payload.get("saved_at") or ""),
    )


def clear_pending_update(path: str | Path | None = None) -> bool:
    target = Path(path) if path is not None else pending_update_path()
    existed = target.is_file()
    target.unlink(missing_ok=True)
    return existed


def has_pending_update(path: str | Path | None = None) -> bool:
    return load_pending_update(path) is not None


def discard_invalid_pending_update(path: str | Path | None = None) -> bool:
    """Remove a pending_update.json file that cannot be read or resumed.

    The login helper and the NetworkManager hook only check for the file's
    existence, so a corrupt file must be cleared once the window opens.
    """

    target = Path(path) if path is not None else pending_update_path()
    if not target.is_file():
        return False
    if load_pending_update(target) is not None:
        return False
    target.unlink(missing_ok=True)
    return True


def verify_deb_sha256(deb_path: str | Path, expected_sha256: str) -> bool:
    """Return True only when ``deb_path`` matches the expected SHA-256."""

    expected = _valid_checksum(expected_sha256)
    path = Path(deb_path)
    if not path.is_file():
        raise UpdateError("The downloaded update file is missing.")
    actual = sha256_file(path)
    return hmac.compare_digest(actual, expected)


def install_verified_update(
    deb_path: str | Path,
    expected_sha256: str,
    *,
    runner: RunnerFn | None = None,
) -> InstallResult:
    """Verify the SHA-256 of a queued .deb before installing it.

    The installer is never called when the checksum does not match.
    """

    path = Path(deb_path)
    try:
        matches = verify_deb_sha256(path, expected_sha256)
    except UpdateError as exc:
        return InstallResult(False, -1, f"{exc} The update was not installed.")
    if not matches:
        return InstallResult(
            False,
            -1,
            f"SHA-256 mismatch for {path.name}. The update was not installed.",
        )
    return install_update(path, runner=runner)


@dataclass(frozen=True)
class ResumeResult:
    pending: PendingUpdate | None
    deb_path: Path | None = None
    verified: bool = False
    message: str = ""
    network_error: bool = False
    checksum_mismatch: bool = False


def resume_pending_update(
    *,
    downloader: DownloadFn | None = None,
    temp_dir: str | Path | None = None,
    path: str | Path | None = None,
) -> ResumeResult:
    """Resume a queued update: download, verify SHA-256, stop before install.

    When the network is still down the pending file stays in place and the
    result has ``network_error=True``. When the SHA-256 matches, the verified
    ``.deb`` path is returned so the window can offer the Install button.
    Nothing is installed here.
    """

    pending = load_pending_update(path)
    if pending is None:
        return ResumeResult(None, None, False, "")
    try:
        release = pending.to_release()
    except UpdateError as exc:
        return ResumeResult(pending, None, False, str(exc))
    created_dir = temp_dir is None
    destination = (
        Path(temp_dir)
        if temp_dir is not None
        else Path(tempfile.mkdtemp(prefix="votustel-updater-resume-"))
    )

    def failed(
        message: str,
        *,
        network_error: bool = False,
        checksum_mismatch: bool = False,
    ) -> ResumeResult:
        if created_dir:
            shutil.rmtree(destination, ignore_errors=True)
        return ResumeResult(
            pending, None, False, message, network_error, checksum_mismatch
        )

    try:
        deb_path = download_update(
            release,
            destination,
            downloader=downloader,
            expected_sha256=pending.checksum,
        )
    except ChecksumMismatch as exc:
        return failed(str(exc), checksum_mismatch=True)
    except DownloadError as exc:
        return failed(str(exc), network_error=True)
    except UpdateError as exc:
        return failed(str(exc))
    try:
        verified = verify_deb_sha256(deb_path, pending.checksum)
    except UpdateError as exc:
        return failed(str(exc))
    if not verified:
        return failed(
            f"SHA-256 mismatch for {pending.asset_name}. The update was not installed.",
            checksum_mismatch=True,
        )
    return ResumeResult(
        pending,
        deb_path,
        True,
        f"SHA-256 verified for {pending.asset_name}. Click Install update to install it.",
    )


# ---------------------------------------------------------------------------
# External peripheral answers saved in updater.json
# ---------------------------------------------------------------------------

PERIPHERAL_ANSWERS_KEY = "peripherals"


def load_peripheral_answers(path: str | Path | None = None) -> dict[str, bool]:
    raw = load_updater_config(path).get(PERIPHERAL_ANSWERS_KEY)
    if not isinstance(raw, Mapping):
        return {}
    return {
        str(brand): value
        for brand, value in raw.items()
        if isinstance(value, bool)
    }


def save_peripheral_answer(
    brand: str, owns: bool, path: str | Path | None = None
) -> dict[str, bool]:
    """Save a Yes/No answer to "Do you own a device from [Brand]?"."""

    config = load_updater_config(path)
    answers = load_peripheral_answers(path)
    answers[str(brand)] = bool(owns)
    config[PERIPHERAL_ANSWERS_KEY] = answers
    save_updater_config(config, path)
    return answers


# ---------------------------------------------------------------------------
# Command-line options
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UpdaterCliOptions:
    force_chassis: str | None = None  # "laptop", "desktop" or None
    resume_pending: bool = False


def parse_cli_options(argv: Sequence[str] | None = None) -> UpdaterCliOptions:
    """Parse the updater's command-line flags.

    ``--force-laptop`` and ``--force-desktop`` override chassis detection for
    testing. ``--resume-pending`` is used by the login and NetworkManager
    resume helpers when a queued update exists.
    """

    parser = argparse.ArgumentParser(
        prog="votustel-updater",
        description="VOTUSTEL Updater: manual, SHA-256 verified VOTUSTEL updates.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--force-laptop",
        dest="force_chassis",
        action="store_const",
        const="laptop",
        help="Treat this computer as a laptop (Mobility Mode) for testing.",
    )
    group.add_argument(
        "--force-desktop",
        dest="force_chassis",
        action="store_const",
        const="desktop",
        help="Treat this computer as a desktop (Anti-Bloat Mode) for testing.",
    )
    parser.add_argument(
        "--resume-pending",
        action="store_true",
        help="Open the window to resume a queued update, if one is pending.",
    )
    namespace = parser.parse_args(list(argv) if argv is not None else None)
    return UpdaterCliOptions(
        force_chassis=namespace.force_chassis,
        resume_pending=bool(namespace.resume_pending),
    )
