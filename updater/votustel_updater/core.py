"""Core logic for the VOTUSTEL Updater.

The module is deliberately stdlib-only so the logic can be tested without GTK
or a display server. The GTK window in :mod:`votustel_updater.app` is a thin
layer over these functions.

The updater checks GitHub releases only when the user asks it to. It reads the
installed VOTUSTEL version from the installed ``votustel-desktop`` package (or
the VOTUSTEL identity module when the package database entry is absent), finds
the latest release with a VOTUSTEL ``.deb`` asset, checks the asset's SHA-256
against the checksum in the release notes, and installs only that local
``.deb`` through ``pkexec`` and ``apt-get``. It never runs a system upgrade or
changes Ubuntu repositories.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import runpy
import shutil
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

PROJECT_URL = "https://github.com/DDRX7GR/votustel-linux"
V1_RELEASE_URL = "https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0.1"
RELEASES_API_URL = (
    "https://api.github.com/repos/DDRX7GR/votustel-linux/releases?per_page=30"
)
ENV_RELEASES_URL = "VOTUSTEL_UPDATER_RELEASES_URL"

INSTALLED_PACKAGE = "votustel-desktop"
DISCLAIMER_LINE = (
    "SIMULATED telco branding, free non-commercial fan project, not affiliated "
    "with Vodafone, Optus or Telstra"
)

USER_AGENT = "VOTUSTEL-Updater/1.0.1"
DEFAULT_TIMEOUT = 20.0
DOWNLOAD_TIMEOUT = 300.0
INSTALL_TIMEOUT = 600.0

_HEX64_RE = re.compile(r"(?<![0-9a-fA-F])([0-9a-fA-F]{64})(?![0-9a-fA-F])")
_VERSION_RE = re.compile(
    r"^[vV]?(?:(\d+):)?(\d+(?:\.\d+)*)(?:([-+~])([0-9A-Za-z.+~-]+))?$"
)
_ASSET_VERSION_RE = re.compile(
    r"_(?P<version>\d+(?::\d+)?(?:\.[0-9A-Za-z]+)*(?:[-+~][0-9A-Za-z.+~-]+)?)_[^_]+\.deb$",
    re.IGNORECASE,
)


class UpdateError(Exception):
    """Base class for errors shown to the user by the updater."""


class ChecksumMismatch(UpdateError):
    """The downloaded asset did not match the SHA-256 in the release notes."""


class DownloadError(UpdateError):
    """The release asset could not be downloaded."""


class FetchError(UpdateError):
    """The GitHub releases response could not be read."""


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
    try:
        proc = runner(
            [
                "dpkg-query",
                "-W",
                "-f=${Status}\t${Version}",
                INSTALLED_PACKAGE,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if getattr(proc, "returncode", 1) != 0:
        return None
    output = (getattr(proc, "stdout", "") or "").strip()
    if "\t" not in output:
        return None
    status, raw_version = output.split("\t", 1)
    if "install ok installed" not in status:
        return None
    raw_version = raw_version.strip()
    if not raw_version:
        return None
    try:
        return Version.parse(raw_version), raw_version
    except ValueError:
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

    The ``votustel-desktop`` package version is used when dpkg reports it as
    installed. Otherwise the ``VERSION`` value in the VOTUSTEL identity module
    is read. If neither source exists, an :class:`UpdateError` is raised.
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
        "The votustel-desktop package or the VOTUSTEL identity module is missing."
    )


def _release_headers() -> dict[str, str]:
    return {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def default_fetch(url: str, timeout: float = DEFAULT_TIMEOUT) -> bytes:
    request = urllib.request.Request(url, headers=_release_headers(), method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            raise FetchError(
                "GitHub refused the release request (HTTP 403). "
                "The GitHub API may be rate limited or blocked on this network."
            ) from None
        raise FetchError(f"GitHub returned HTTP {exc.code}.") from None
    except urllib.error.URLError as exc:
        raise FetchError(f"Could not reach GitHub: {exc.reason}") from None
    except (TimeoutError, OSError) as exc:
        raise FetchError(f"Could not reach GitHub: {exc}") from None


def releases_api_url() -> str:
    override = os.environ.get(ENV_RELEASES_URL, "").strip()
    return override or RELEASES_API_URL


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
        payload = [payload]
    if not isinstance(payload, list):
        raise FetchError("GitHub sent an invalid release list.")
    return [dict(item) for item in payload if isinstance(item, Mapping)]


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


def check_for_update(
    installed: InstalledVersion,
    *,
    releases_url: str | None = None,
    fetch: FetchFn | None = None,
) -> UpdateCheck:
    """Ask the GitHub releases API and compare with the installed version."""

    releases = fetch_releases(releases_url, fetch=fetch)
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
        )

    if update_release is None:
        return UpdateCheck(
            status="no_update_asset",
            installed=installed,
            latest=None,
            message="No VOTUSTEL update package was found in the latest releases.",
        )
    if update_release.version > installed.version:
        return UpdateCheck(
            status="update_available",
            installed=installed,
            latest=update_release,
            message=f"Version {update_release.version_text} is available.",
        )
    return UpdateCheck(
        status="no_update_asset",
        installed=installed,
        latest=None,
        message="No VOTUSTEL update package newer than the installed version was found.",
    )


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

    ``--no-upgrade`` stops apt from upgrading packages that are already
    installed. The command never upgrades the system or refreshes repositories.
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
        "--no-upgrade",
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
