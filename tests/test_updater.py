"""Tests for the VOTUSTEL Updater core logic, packaging and metadata."""

from __future__ import annotations

import hashlib
import io
import json
import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
UPDATER = ROOT / "updater"
if str(UPDATER) not in sys.path:
    sys.path.insert(0, str(UPDATER))

from votustel_updater.core import (  # noqa: E402
    ALL_SOURCES_FAILED_MESSAGE,
    DEFAULT_MANIFEST_URLS,
    DISCLAIMER_LINE,
    ENV_ATOM_URL,
    ENV_MANIFEST_URL,
    ENV_RELEASES_URL,
    PROJECT_URL,
    RELEASES_API_URL,
    RELEASES_ATOM_URL,
    SOURCE_GITHUB_API,
    SOURCE_GITHUB_FEED,
    SOURCE_MANIFEST,
    V1_RELEASE_URL,
    AllSourcesFailed,
    ChecksumMismatch,
    FetchError,
    InstalledVersion,
    ReleaseInfo,
    UpdateAsset,
    UpdateError,
    Version,
    asset_version_from_name,
    check_for_update,
    download_update,
    extract_sha256_for_asset,
    fetch_releases_atom,
    fetch_update_manifest,
    find_update_release,
    install_command,
    install_update,
    installed_votustel_version,
    manifest_url,
    manifest_urls,
    parse_releases_atom,
    parse_update_manifest,
    releases_api_url,
    releases_atom_url,
    select_update_asset,
    sha256_file,
)
from xml.sax.saxutils import escape as xml_escape  # noqa: E402


def _installed(version: str = "1.0.0") -> InstalledVersion:
    return InstalledVersion(Version.parse(version), version, "identity")


def _release(tag: str, assets: list[dict], body: str = "", **extra):
    data = {
        "tag_name": tag,
        "name": f"VOTUSTEL Linux {tag}",
        "body": body,
        "draft": False,
        "prerelease": False,
        "html_url": f"https://example.test/releases/{tag}",
        "assets": assets,
    }
    data.update(extra)
    return data


def _deb_asset(name: str = "votustel-desktop_1.1.0_all.deb", url: str = "https://example.test/update.deb"):
    return {"name": name, "browser_download_url": url, "size": 12345}


def _dpkg_runner(returncode: int, stdout: str = "", stderr: str = ""):
    def runner(args, **kwargs):
        runner.calls.append(list(args))
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)

    runner.calls = []
    return runner


# ---------------------------------------------------------------------------
# Installed version and version comparison
# ---------------------------------------------------------------------------


def test_installed_version_comes_from_dpkg_package_when_installed():
    runner = _dpkg_runner(0, "install ok installed\t3.1.0-1ubuntu1\n")
    installed = installed_votustel_version(runner=runner)
    assert installed.source == "dpkg"
    assert installed.raw == "3.1.0-1ubuntu1"
    assert installed.version == Version.parse("3.1.0")
    assert runner.calls[0][:2] == ["dpkg-query", "-W"]
    assert runner.calls[0][-1] == "votustel-desktop-kit"


def test_installed_version_falls_back_to_legacy_desktop_package():
    calls = []

    def runner(args, **kwargs):
        calls.append(list(args))
        if args[-1] == "votustel-desktop-kit":
            return SimpleNamespace(returncode=1, stdout="", stderr="no package")
        return SimpleNamespace(returncode=0, stdout="install ok installed\t1.0.2\n", stderr="")

    installed = installed_votustel_version(runner=runner)
    assert installed.source == "dpkg"
    assert installed.raw == "1.0.2"
    assert [call[-1] for call in calls] == ["votustel-desktop-kit", "votustel-desktop"]


def test_installed_version_falls_back_to_identity_module(tmp_path: Path):
    identity = tmp_path / "identity.py"
    identity.write_text('VERSION = "2.4.1"\nCODENAME = "No Signal"\n', encoding="utf-8")
    runner = _dpkg_runner(1)
    installed = installed_votustel_version(identity_path=identity, runner=runner)
    assert installed.source == "identity"
    assert installed.raw == "2.4.1"
    assert installed.version == Version.parse("2.4.1")


def test_installed_version_never_uses_a_hardcoded_fallback(tmp_path: Path):
    runner = _dpkg_runner(1)
    with pytest.raises(UpdateError, match="identity module is missing"):
        installed_votustel_version(identity_path=tmp_path / "missing.py", runner=runner)


def test_version_comparison_normalises_tag_v_prefix_and_trailing_zero():
    assert Version.parse("v1.0") == Version.parse("1.0.0")
    assert Version.parse("1.2.0") > Version.parse("1.1.9")
    assert Version.parse("2.0.0-rc1") < Version.parse("2.0.0")
    assert Version.parse("1.0.0-1ubuntu1") == Version.parse("1.0.0")
    with pytest.raises(ValueError):
        Version.parse("not-a-version")


# ---------------------------------------------------------------------------
# Release selection and checksum extraction
# ---------------------------------------------------------------------------


def test_select_update_asset_prefers_votustel_desktop_and_ignores_dev_cyber():
    assets = [
        {"name": "notes.txt", "browser_download_url": "https://example.test/notes.txt"},
        {"name": "votustel-dev-cyber_1.1.0_all.deb", "browser_download_url": "https://example.test/dev.deb"},
        {"name": "votustel-updater_1.1.0_all.deb", "browser_download_url": "https://example.test/updater.deb"},
        {"name": "votustel-desktop_1.1.0_all.deb", "browser_download_url": "https://example.test/desktop.deb", "size": 999},
    ]
    asset = select_update_asset(assets)
    assert asset is not None
    assert asset.name == "votustel-desktop_1.1.0_all.deb"
    assert asset.url == "https://example.test/desktop.deb"
    assert asset.size == 999
    assert asset_version_from_name(asset.name) == "1.1.0"


def test_select_update_asset_rejects_unrelated_and_updater_only_debs():
    assert select_update_asset(
        [{"name": "unrelated_1.1.0_amd64.deb", "browser_download_url": "https://example.test/unrelated.deb"}]
    ) is None
    assert select_update_asset(
        [{"name": "votustel-updater_1.1.0_all.deb", "browser_download_url": "https://example.test/updater.deb"}]
    ) is None
    assert select_update_asset(
        [{"name": "votustel-dev-cyber_1.1.0_all.deb", "browser_download_url": "https://example.test/dev.deb"}]
    ) is None
    fallback = select_update_asset(
        [{"name": "votustel-linux_1.1.0_all.deb", "browser_download_url": "https://example.test/os.deb"}]
    )
    assert fallback is not None
    assert fallback.name == "votustel-linux_1.1.0_all.deb"
    assert find_update_release([
        _release("v1.1.0", [{"name": "unrelated_1.1.0_amd64.deb", "browser_download_url": "https://example.test/unrelated.deb"}])
    ]) is None


def test_find_update_release_skips_releases_without_a_deb_asset_and_drafts():
    releases = [
        _release("v2.0.0", [{"name": "VOTUSTEL-Linux-2.0.iso", "browser_download_url": "https://example.test/iso"}]),
        _release("v1.9.0", [_deb_asset("votustel-desktop_1.9.0_all.deb")], draft=True),
        _release("v1.8.0", [_deb_asset("votustel-desktop_1.8.0_all.deb")], prerelease=True),
        _release(
            "v1.7.0",
            [_deb_asset("votustel-desktop_1.7.0_all.deb", "https://example.test/1.7.deb")],
            body="Notes\nSHA-256: " + "a" * 64,
        ),
    ]
    release = find_update_release(releases)
    assert release is not None
    assert release.version_text == "1.7.0"
    assert release.asset.name == "votustel-desktop_1.7.0_all.deb"
    assert release.checksum == "a" * 64


def test_extract_sha256_from_single_line_and_named_deb_line():
    digest = "0123456789abcdef" * 4
    assert extract_sha256_for_asset(f"Changes\nSHA-256: {digest}\n", "votustel-desktop_1.1.0_all.deb") == digest

    iso_digest = "a" * 64
    deb_digest = "b" * 64
    updater_digest = "c" * 64
    notes = (
        f"VOTUSTEL-Linux-1.1.0-amd64.iso\nSHA-256: {iso_digest}\n\n"
        f"votustel-desktop_1.1.0_all.deb\nSHA-256: {deb_digest}\n"
    )
    assert extract_sha256_for_asset(notes, "votustel-desktop_1.1.0_all.deb") == deb_digest

    assets = (
        ("VOTUSTEL-Linux-1.1.0-amd64.iso", iso_digest),
        ("votustel-desktop_1.1.0_all.deb", deb_digest),
        ("votustel-updater_1.1.0_all.deb", updater_digest),
    )
    adjacent_bullets = "".join(
        f"- `{name}` — {size} bytes — SHA-256 `{sha}`\n"
        for size, (name, sha) in enumerate(assets, start=1)
    )
    markdown_table = (
        "| Asset | Bytes | SHA-256 |\n"
        "| --- | --- | --- |\n"
        + "".join(
            f"| `{name}` | {size} | `{sha}` |\n"
            for size, (name, sha) in enumerate(assets, start=1)
        )
    )
    for release_notes in (adjacent_bullets, markdown_table):
        for name, sha in assets:
            assert extract_sha256_for_asset(release_notes, name) == sha


def test_extract_sha256_returns_none_when_ambiguous_or_missing():
    notes = f"ISO SHA-256: {'a' * 64}\nOther SHA-256: {'b' * 64}\n"
    assert extract_sha256_for_asset(notes, "votustel-desktop_1.1.0_all.deb") is None
    assert extract_sha256_for_asset("No checksum here", "votustel-desktop_1.1.0_all.deb") is None
    assert extract_sha256_for_asset(None, "votustel-desktop_1.1.0_all.deb") is None


# ---------------------------------------------------------------------------
# Check flow
# ---------------------------------------------------------------------------


def test_check_for_update_reports_up_to_date_and_does_nothing_else():
    digest = "c" * 64
    releases = [
        _release(
            "v1.0",
            [_deb_asset("votustel-desktop_1.0.0_all.deb")],
            body=f"SHA-256: {digest}",
        )
    ]

    def fetch(url):
        fetch.calls.append(url)
        return json.dumps(releases).encode()

    fetch.calls = []
    result = check_for_update(_installed("1.0.0"), releases_url="https://mock.test/releases", fetch=fetch)
    assert result.status == "up_to_date"
    assert result.message == "You are up to date"
    assert result.latest is not None
    assert result.latest.version_text == "1.0"
    assert fetch.calls == ["https://mock.test/releases"]


def test_check_for_update_reports_up_to_date_for_latest_iso_only_release():
    # The real v1.0 release has only an ISO asset. An installed 1.0.0 system
    # must still be told that it is up to date and nothing else.
    releases = [
        _release(
            "v1.0",
            [{"name": "VOTUSTEL-Linux-1.0-amd64.iso", "browser_download_url": "https://example.test/iso"}],
            body="VOTUSTEL Linux 1.0 release (ISO only).",
        )
    ]

    def fetch(url):
        return json.dumps(releases).encode()

    result = check_for_update(_installed("1.0.0"), releases_url="https://mock.test/releases", fetch=fetch)
    assert result.status == "up_to_date"
    assert result.message == "You are up to date"
    assert result.latest is None


def test_check_for_update_reports_no_asset_when_only_newer_release_has_no_os_deb():
    releases = [
        _release("v1.1.0", [{"name": "VOTUSTEL-Linux-1.1-amd64.iso", "browser_download_url": "https://example.test/iso"}]),
        _release(
            "v1.0",
            [_deb_asset("votustel-desktop_1.0.0_all.deb")],
            body=f"SHA-256: {'c' * 64}",
        ),
    ]

    def fetch(url):
        return json.dumps(releases).encode()

    result = check_for_update(_installed("1.0.0"), releases_url="https://mock.test/releases", fetch=fetch)
    assert result.status == "no_update_asset"
    assert result.latest is None
    assert "package" in result.message.lower()


def test_check_for_update_shows_newer_version_and_release_notes():
    digest = "d" * 64
    releases = [
        _release("v1.2.0", [{"name": "VOTUSTEL-Linux-1.2.iso", "browser_download_url": "https://example.test/iso"}]),
        _release(
            "v1.1.0",
            [_deb_asset("votustel-desktop_1.1.0_all.deb", "https://example.test/votustel-desktop_1.1.0_all.deb")],
            body=f"## Fixes\n- Branding polish\n\nSHA-256: {digest}\n",
        ),
    ]

    def fetch(url):
        return json.dumps(releases).encode()

    result = check_for_update(_installed("1.0.0"), releases_url="https://mock.test/releases", fetch=fetch)
    assert result.status == "update_available"
    assert result.latest is not None
    assert result.latest.version_text == "1.1.0"
    assert "Branding polish" in result.latest.notes
    assert result.latest.checksum == digest
    assert result.latest.asset.url.endswith("votustel-desktop_1.1.0_all.deb")
    assert "1.1.0" in result.message


def test_check_for_update_handles_no_release_with_deb_asset_and_http_errors():
    def fetch_empty(url):
        return b"[]"

    result = check_for_update(_installed("1.0.0"), fetch=fetch_empty)
    assert result.status == "no_update_asset"
    assert result.latest is None

    def fetch_broken(url):
        raise RuntimeError("network down")

    with pytest.raises(UpdateError, match="network down"):
        check_for_update(_installed("1.0.0"), fetch=fetch_broken)


def test_releases_url_defaults_to_github_and_accepts_test_override(monkeypatch):
    monkeypatch.delenv(ENV_RELEASES_URL, raising=False)
    assert releases_api_url() == RELEASES_API_URL
    assert "api.github.com/repos/DDRX7GR/votustel-linux/releases" in RELEASES_API_URL
    monkeypatch.setenv(ENV_RELEASES_URL, "http://127.0.0.1:8765/releases")
    assert releases_api_url() == "http://127.0.0.1:8765/releases"


# ---------------------------------------------------------------------------
# Fallback sources: Atom feed and static manifest
# ---------------------------------------------------------------------------


def _notes_html(
    version: str = "1.0.1",
    digest: str = "d" * 64,
    iso_digest: str = "a" * 64,
    updater_digest: str = "c" * 64,
) -> str:
    return (
        f"<p>VOTUSTEL Linux {version} — fixes.</p>\n"
        "<h2>Assets (size and SHA-256)</h2>\n<ul>\n"
        f"<li><p><code>VOTUSTEL-Linux-{version}-amd64.iso</code> — 1 bytes — "
        f"SHA-256 <code>{iso_digest}</code></p></li>\n"
        f"<li><p><code>votustel-desktop_{version}_all.deb</code> — 2 bytes — "
        f"SHA-256 <code>{digest}</code></p></li>\n"
        f"<li><p><code>votustel-updater_{version}_all.deb</code> — 3 bytes — "
        f"SHA-256 <code>{updater_digest}</code></p></li>\n"
        "</ul>\n<h2>What changed</h2>\n<ul><li>Backup update sources.</li></ul>"
    )


def _atom_feed(entries: list[tuple[str, str, str]]) -> bytes:
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<feed xmlns="http://www.w3.org/2005/Atom">',
    ]
    for tag, title, body_html in entries:
        parts.append(
            "  <entry>\n"
            f"    <id>tag:github.com,2008:Repository/1/{tag}</id>\n"
            "    <link rel=\"alternate\" type=\"text/html\" "
            f"href=\"https://github.com/DDRX7GR/votustel-linux/releases/tag/{tag}\"/>\n"
            f"    <title>{xml_escape(title)}</title>\n"
            f"    <content type=\"html\">{xml_escape(body_html)}</content>\n"
            "  </entry>"
        )
    parts.append("</feed>")
    return "\n".join(parts).encode("utf-8")


def _manifest_payload(
    version: str = "1.0.1",
    checksum: str = "d" * 64,
    *,
    asset_name: str | None = None,
    asset_url: str | None = None,
    notes: str = "Fallback release notes.",
) -> bytes:
    name = asset_name or f"votustel-desktop_{version}_all.deb"
    url = asset_url or f"https://updates.example.test/{name}"
    return json.dumps(
        {
            "schema": 1,
            "version": version,
            "tag_name": f"v{version}",
            "name": f"VOTUSTEL Linux {version}",
            "asset_name": name,
            "asset_url": url,
            "size": 12345,
            "sha256": checksum,
            "release_notes": notes,
        }
    ).encode("utf-8")


def _api_403(url: str) -> bytes:
    raise FetchError("GitHub refused the release request (HTTP 403).")


def _feed_missing(url: str) -> bytes:
    raise FetchError("GitHub releases feed returned HTTP 404.")


def test_check_for_update_falls_back_to_atom_feed_when_api_returns_403():
    digest = "d" * 64
    calls: list[str] = []

    def api_fetch(url: str) -> bytes:
        calls.append("api")
        return _api_403(url)

    def feed_fetch(url: str) -> bytes:
        calls.append("feed")
        return _atom_feed(
            [
                ("v1.0.1", "VOTUSTEL Linux 1.0.1 (kit)", _notes_html("1.0.1", digest)),
                ("v1.0", "VOTUSTEL Linux 1.0 (No Signal)", "<p>ISO only.</p>"),
                ("updater-v1.0.0", "VOTUSTEL Updater 1.0.0", "<p>Updater only.</p>"),
            ]
        )

    result = check_for_update(
        _installed("1.0.0"),
        releases_url="https://api.example.test/releases",
        atom_url="https://feed.example.test/releases.atom",
        fetch=api_fetch,
        atom_fetch=feed_fetch,
        manifest_fetch=lambda url: pytest.fail("manifest must not be used when the feed answers"),
    )
    assert calls == ["api", "feed"]
    assert result.status == "update_available"
    assert result.source == SOURCE_GITHUB_FEED
    assert result.message == "Version 1.0.1 is available."
    assert result.latest is not None
    assert result.latest.version_text == "1.0.1"
    assert result.latest.asset.name == "votustel-desktop_1.0.1_all.deb"
    assert result.latest.asset.url == (
        "https://github.com/DDRX7GR/votustel-linux/releases/download/v1.0.1/"
        "votustel-desktop_1.0.1_all.deb"
    )
    assert result.latest.checksum == digest
    assert "Backup update sources." in result.latest.notes
    assert "Assets (size and SHA-256)" in result.latest.notes


def test_check_for_update_falls_back_when_api_returns_bad_data():
    digest = "d" * 64
    feed = _atom_feed(
        [("v1.0.1", "VOTUSTEL Linux 1.0.1 (kit)", _notes_html("1.0.1", digest))]
    )
    for bad_payload in (
        b"<html>not JSON</html>",
        b'{"message": "API rate limit exceeded"}',
        b"[1, 2, 3]",
        b"[{}]",
        b"[{\"tag_name\": \"v1.0.1\", \"assets\": \"not-a-list\"}]",
    ):
        result = check_for_update(
            _installed("1.0.0"),
            fetch=lambda url, payload=bad_payload: payload,
            atom_fetch=lambda url: feed,
            manifest_fetch=lambda url: pytest.fail("manifest must not be used when the feed answers"),
            manifest_url="https://updates.example.test/manifest.json",
        )
        assert result.status == "update_available"
        assert result.source == SOURCE_GITHUB_FEED
        assert result.latest is not None and result.latest.checksum == digest


def test_check_for_update_uses_real_http_403_mapping_then_atom_fallback(monkeypatch):
    digest = "d" * 64
    feed = _atom_feed(
        [("v1.0.1", "VOTUSTEL Linux 1.0.1 (kit)", _notes_html("1.0.1", digest))]
    )
    requested: list[str] = []

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()
            return False

    def fake_urlopen(request, timeout=None):
        url = request.full_url
        requested.append(url)
        if url.startswith("https://api.github.com/"):
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        if url == RELEASES_ATOM_URL:
            return Response(feed)
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.delenv(ENV_RELEASES_URL, raising=False)
    monkeypatch.delenv(ENV_ATOM_URL, raising=False)
    monkeypatch.delenv(ENV_MANIFEST_URL, raising=False)
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    result = check_for_update(_installed("1.0.0"))
    assert requested[0].startswith(
        "https://api.github.com/repos/DDRX7GR/votustel-linux/releases"
    )
    assert requested[1] == RELEASES_ATOM_URL
    assert result.status == "update_available"
    assert result.source == SOURCE_GITHUB_FEED
    assert result.latest is not None and result.latest.checksum == digest


def test_atom_feed_skips_prerelease_versions():
    prerelease_digest = "9" * 64
    stable_digest = "d" * 64
    feed = _atom_feed(
        [
            (
                "v1.9.0-rc1",
                "VOTUSTEL Linux 1.9.0-rc1",
                _notes_html("1.9.0-rc1", prerelease_digest),
            ),
            (
                "v1.0.1",
                "VOTUSTEL Linux 1.0.1 (kit)",
                _notes_html("1.0.1", stable_digest),
            ),
        ]
    )
    parsed = parse_releases_atom(feed)
    by_tag = {release["tag_name"]: release for release in parsed}
    assert by_tag["v1.9.0-rc1"]["prerelease"] is True
    assert by_tag["v1.0.1"]["prerelease"] is False

    result = check_for_update(
        _installed("1.0.1"),
        fetch=_api_403,
        atom_fetch=lambda url: feed,
        manifest_fetch=lambda url: pytest.fail("manifest must not be used when the feed answers"),
        manifest_url="https://updates.example.test/manifest.json",
    )
    assert result.status == "up_to_date"
    assert result.message == "You are up to date"
    assert result.source == SOURCE_GITHUB_FEED
    assert result.latest is not None
    assert result.latest.version_text == "1.0.1"
    assert result.latest.checksum == stable_digest


def test_check_for_update_falls_back_to_manifest_when_api_down_and_feed_missing():
    digest = "e" * 64
    calls: list[str] = []

    def api_fetch(url: str) -> bytes:
        calls.append("api")
        raise RuntimeError("network down")

    def feed_fetch(url: str) -> bytes:
        calls.append("feed")
        return _feed_missing(url)

    def manifest_fetch(url: str) -> bytes:
        calls.append("manifest")
        return _manifest_payload(
            "1.0.1", digest, notes="Manifest fallback notes."
        )

    manifest_endpoint = "https://updates.example.test/manifest.json"
    result = check_for_update(
        _installed("1.0.0"),
        fetch=api_fetch,
        atom_fetch=feed_fetch,
        manifest_fetch=manifest_fetch,
        manifest_url=manifest_endpoint,
    )
    assert calls == ["api", "feed", "manifest"]
    assert result.status == "update_available"
    assert result.source == SOURCE_MANIFEST
    assert result.message == "Version 1.0.1 is available."
    assert result.latest is not None
    assert result.latest.version_text == "1.0.1"
    assert result.latest.asset.name == "votustel-desktop_1.0.1_all.deb"
    assert result.latest.asset.url == (
        "https://updates.example.test/votustel-desktop_1.0.1_all.deb"
    )
    assert result.latest.checksum == digest
    assert result.latest.notes == "Manifest fallback notes."


def test_check_for_update_keeps_up_to_date_behaviour_with_fallbacks():
    feed = _atom_feed(
        [("v1.0.1", "VOTUSTEL Linux 1.0.1 (kit)", _notes_html("1.0.1"))]
    )
    feed_result = check_for_update(
        _installed("1.0.1"),
        fetch=_api_403,
        atom_fetch=lambda url: feed,
        manifest_fetch=lambda url: pytest.fail("manifest must not be used when the feed answers"),
        manifest_url="https://updates.example.test/manifest.json",
    )
    assert feed_result.status == "up_to_date"
    assert feed_result.message == "You are up to date"
    assert feed_result.source == SOURCE_GITHUB_FEED
    assert feed_result.latest is not None
    assert feed_result.latest.version_text == "1.0.1"

    manifest_result = check_for_update(
        _installed("1.0.1"),
        fetch=_api_403,
        atom_fetch=_feed_missing,
        manifest_fetch=lambda url: _manifest_payload("1.0.1"),
        manifest_url="https://updates.example.test/manifest.json",
    )
    assert manifest_result.status == "up_to_date"
    assert manifest_result.message == "You are up to date"
    assert manifest_result.source == SOURCE_MANIFEST
    assert manifest_result.latest is not None
    assert manifest_result.latest.version_text == "1.0.1"


def test_check_for_update_falls_back_when_atom_feed_lacks_a_checksum():
    notes_without_checksum = (
        "<p>VOTUSTEL Linux 1.0.2</p><ul><li>"
        "<code>votustel-desktop_1.0.2_all.deb</code> — 2 bytes</li></ul>"
    )
    feed = _atom_feed(
        [("v1.0.2", "VOTUSTEL Linux 1.0.2", notes_without_checksum)]
    )
    manifest_called: list[str] = []

    def manifest_fetch(url: str) -> bytes:
        manifest_called.append(url)
        return _manifest_payload("1.0.1", "f" * 64)

    result = check_for_update(
        _installed("1.0.0"),
        fetch=_api_403,
        atom_fetch=lambda url: feed,
        manifest_fetch=manifest_fetch,
        manifest_url="https://updates.example.test/manifest.json",
    )
    assert manifest_called == ["https://updates.example.test/manifest.json"]
    assert result.status == "update_available"
    assert result.source == SOURCE_MANIFEST
    assert result.latest is not None
    assert result.latest.version_text == "1.0.1"
    assert result.latest.checksum == "f" * 64


def test_check_for_update_all_sources_fail_uses_one_calm_user_message():
    with pytest.raises(AllSourcesFailed) as excinfo:
        check_for_update(
            _installed("1.0.0"),
            fetch=_api_403,
            atom_fetch=lambda url: (_ for _ in ()).throw(
                FetchError("GitHub releases feed returned HTTP 503.")
            ),
            manifest_fetch=lambda url: (_ for _ in ()).throw(
                FetchError("VOTUSTEL update manifest returned HTTP 404.")
            ),
            manifest_url="https://updates.example.test/manifest.json",
        )
    error = excinfo.value
    assert error.user_message == ALL_SOURCES_FAILED_MESSAGE
    assert "rate limiting" in error.user_message
    assert "blocking GitHub" in error.user_message
    assert "GitHub releases API" in str(error)
    assert "GitHub releases feed" in str(error)
    assert "VOTUSTEL update manifest" in str(error)
    assert [name for name, _detail in error.attempts] == [
        SOURCE_GITHUB_API,
        SOURCE_GITHUB_FEED,
        f"{SOURCE_MANIFEST} (https://updates.example.test/manifest.json)",
    ]


def test_fallback_manifest_bad_checksum_stops_before_install(tmp_path: Path):
    payload = b"fake desktop package from the manifest fallback"
    manifest = _manifest_payload("1.0.1", "0" * 64, notes="Bad checksum test.")
    result = check_for_update(
        _installed("1.0.0"),
        fetch=_api_403,
        atom_fetch=_feed_missing,
        manifest_fetch=lambda url: manifest,
        manifest_url="https://updates.example.test/manifest.json",
    )
    assert result.status == "update_available"
    assert result.source == SOURCE_MANIFEST
    assert result.latest is not None
    assert result.latest.checksum == "0" * 64

    downloads: list[str] = []

    def downloader(url: str, path: Path) -> None:
        downloads.append(url)
        Path(path).write_bytes(payload)

    with pytest.raises(ChecksumMismatch, match="not installed"):
        download_update(result.latest, tmp_path, downloader=downloader)
    assert downloads == [result.latest.asset.url]
    assert list(tmp_path.iterdir()) == []


def test_fallback_manifest_rejects_invalid_checksum_format():
    for bad_checksum in ("not-a-sha256", "abc123", ""):
        manifest = _manifest_payload("1.0.1", bad_checksum)
        with pytest.raises(AllSourcesFailed) as excinfo:
            check_for_update(
                _installed("1.0.0"),
                fetch=_api_403,
                atom_fetch=_feed_missing,
                manifest_fetch=lambda url, data=manifest: data,
                manifest_url="https://updates.example.test/manifest.json",
            )
        assert excinfo.value.user_message == ALL_SOURCES_FAILED_MESSAGE


def test_manifest_requires_votustel_desktop_deb_and_https_asset_url():
    with pytest.raises(FetchError, match="votustel-desktop"):
        parse_update_manifest(
            _manifest_payload(
                "1.0.1",
                asset_name="votustel-updater_1.0.1_all.deb",
                asset_url="https://updates.example.test/votustel-updater_1.0.1_all.deb",
            )
        )
    with pytest.raises(FetchError, match="votustel-desktop"):
        parse_update_manifest(
            _manifest_payload(
                "1.0.1",
                asset_name="unrelated_1.0.1_all.deb",
                asset_url="https://updates.example.test/unrelated_1.0.1_all.deb",
            )
        )
    with pytest.raises(FetchError, match="asset URL"):
        parse_update_manifest(
            _manifest_payload(
                "1.0.1",
                asset_url="http://updates.example.test/votustel-desktop_1.0.1_all.deb",
            )
        )


def test_manifest_minimal_fields_and_derived_asset_name():
    raw = json.dumps(
        {
            "version": "1.0.2",
            "release_notes": "Minimal manifest notes.",
            "asset_url": "https://updates.example.test/votustel-desktop_1.0.2_all.deb",
            "sha256": "e" * 64,
        }
    ).encode("utf-8")
    release = parse_update_manifest(raw)
    assert release.tag_name == "v1.0.2"
    assert release.version_text == "1.0.2"
    assert release.asset.name == "votustel-desktop_1.0.2_all.deb"
    assert release.asset.url == "https://updates.example.test/votustel-desktop_1.0.2_all.deb"
    assert release.notes == "Minimal manifest notes."
    assert release.checksum == "e" * 64


def test_manifest_urls_default_outside_github_and_accept_overrides(monkeypatch):
    monkeypatch.delenv(ENV_MANIFEST_URL, raising=False)
    monkeypatch.delenv(ENV_ATOM_URL, raising=False)
    urls = manifest_urls()
    assert urls == DEFAULT_MANIFEST_URLS
    assert all(url.startswith("https://") for url in urls)
    assert all("github.com" not in url for url in urls)
    assert "freebuff.site" in manifest_url()
    assert releases_atom_url() == RELEASES_ATOM_URL
    assert "github.com/DDRX7GR/votustel-linux/releases.atom" in RELEASES_ATOM_URL

    monkeypatch.setenv(ENV_MANIFEST_URL, "https://manifest.example.test/manifest.json")
    assert manifest_urls() == ("https://manifest.example.test/manifest.json",)
    monkeypatch.setenv(ENV_ATOM_URL, "http://127.0.0.1:8765/releases.atom")
    assert releases_atom_url() == "http://127.0.0.1:8765/releases.atom"


# ---------------------------------------------------------------------------
# Download, checksum verification and install
# ---------------------------------------------------------------------------


def _release_with_checksum(payload: bytes, checksum: str | None = None) -> ReleaseInfo:
    digest = hashlib.sha256(payload).hexdigest() if checksum is None else checksum
    return ReleaseInfo(
        tag_name="v1.1.0",
        version=Version.parse("1.1.0"),
        version_text="1.1.0",
        name="VOTUSTEL Linux 1.1.0",
        notes=f"SHA-256: {digest}",
        asset=UpdateAsset(
            name="votustel-desktop_1.1.0_all.deb",
            url="https://example.test/votustel-desktop_1.1.0_all.deb",
            size=len(payload),
        ),
        checksum=digest,
    )


def test_download_update_verifies_matching_sha256(tmp_path: Path):
    payload = b"fake deb content for checksum test"
    release = _release_with_checksum(payload)

    def downloader(url, path):
        assert url == release.asset.url
        Path(path).write_bytes(payload)

    path = download_update(release, tmp_path, downloader=downloader)
    assert path == tmp_path / "votustel-desktop_1.1.0_all.deb"
    assert path.read_bytes() == payload
    assert sha256_file(path) == release.checksum
    assert not (tmp_path / "votustel-desktop_1.1.0_all.deb.part").exists()


def test_download_update_stops_and_deletes_on_checksum_mismatch(tmp_path: Path):
    payload = b"tampered deb content"
    release = _release_with_checksum(payload, checksum="0" * 64)

    def downloader(url, path):
        Path(path).write_bytes(payload)

    with pytest.raises(ChecksumMismatch, match="not installed"):
        download_update(release, tmp_path, downloader=downloader)
    assert list(tmp_path.iterdir()) == []


def test_download_update_requires_a_valid_release_notes_checksum(tmp_path: Path):
    called = []

    def downloader(url, path):
        called.append(url)
        Path(path).write_bytes(b"x")

    release = _release_with_checksum(b"x", checksum=None)
    release = ReleaseInfo(
        tag_name=release.tag_name,
        version=release.version,
        version_text=release.version_text,
        name=release.name,
        notes="No checksum in these notes",
        asset=release.asset,
        checksum=None,
    )
    with pytest.raises(UpdateError, match="SHA-256"):
        download_update(release, tmp_path, downloader=downloader)
    assert called == []


def test_install_command_uses_pkexec_and_only_the_local_deb(tmp_path: Path):
    deb = tmp_path / "votustel-desktop_1.1.0_all.deb"
    deb.write_bytes(b"fake")
    command = install_command(deb)
    assert "pkexec" in command[0]
    assert "apt-get" in command[1]
    assert command[2:5] == ["install", "-y", "--no-install-recommends"]
    assert command[5] == str(deb.resolve())
    # --no-upgrade would skip the installed VOTUSTEL package itself.
    assert "--no-upgrade" not in command
    # --no-remove would block the 1.0.1 + standalone Updater 1.0.2 transition,
    # where apt must remove old votustel-desktop and votustel-updater packages.
    assert "--no-remove" not in command
    # The only package argument is the verified local VOTUSTEL .deb.
    assert [arg for arg in command if arg.endswith(".deb")] == [str(deb.resolve())]
    assert "upgrade" not in command and "dist-upgrade" not in command
    joined = " ".join(command).lower()
    for forbidden in ("dist-upgrade", "apt-get update", "sources.list", "install -y " + "ubuntu"):
        assert forbidden not in joined


def test_install_update_runs_command_and_reports_success_or_failure(tmp_path: Path):
    deb = tmp_path / "votustel-desktop_1.1.0_all.deb"
    deb.write_bytes(b"fake")
    calls = []

    def ok_runner(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="done", stderr="")

    result = install_update(deb, runner=ok_runner)
    assert result.ok is True
    assert calls == [install_command(deb)]

    def fail_runner(command, **kwargs):
        return SimpleNamespace(returncode=1, stdout="", stderr="package failed")

    failed = install_update(deb, runner=fail_runner)
    assert failed.ok is False
    assert failed.returncode == 1
    assert "not installed" in failed.message
    assert "package failed" in failed.message


# ---------------------------------------------------------------------------
# Links, disclaimer, icon and package metadata
# ---------------------------------------------------------------------------


def test_links_disclaimer_and_ui_source_contract():
    assert PROJECT_URL == "https://github.com/DDRX7GR/votustel-linux"
    assert V1_RELEASE_URL == "https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.1.0"
    assert DISCLAIMER_LINE == (
        "SIMULATED telco branding, free non-commercial fan project, not affiliated "
        "with Vodafone, Optus or Telstra"
    )
    assert "NBN" not in DISCLAIMER_LINE and "TPG" not in DISCLAIMER_LINE

    app_source = (UPDATER / "votustel_updater" / "app.py").read_text(encoding="utf-8")
    for text in (
        "Check for updates",
        "You are up to date",
        "Version ",
        "Release notes",
        "Download and install update",
        "SHA-256",
        "No background service",
        "AllSourcesFailed",
        "ALL_SOURCES_FAILED_MESSAGE",
        "Answer from ",
        "result.source",
    ):
        assert text in app_source
    assert "DISCLAIMER_LINE" in app_source
    assert "PROJECT_URL" in app_source
    assert "V1_RELEASE_URL" in app_source
    assert "Could not check for updates." in ALL_SOURCES_FAILED_MESSAGE
    assert "rate limiting" in ALL_SOURCES_FAILED_MESSAGE
    assert "blocking GitHub" in ALL_SOURCES_FAILED_MESSAGE


def test_attached_icon_is_copied_unchanged_as_svg_and_png():
    svg = (UPDATER / "votustel-updater.svg").read_text(encoding="utf-8")
    assert '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="512" height="512">' in svg
    assert 'fill="#0e2038"' in svg
    assert 'stroke="#2eb872"' in svg and 'fill="#2eb872"' in svg
    assert 'stroke-width="4"' in svg
    assert 'M68 64 L128 152 L188 64' in svg
    assert 'M100 150 L156 150 L128 214 Z' in svg

    png = (UPDATER / "votustel-updater.png").read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert png[16:24] == (512).to_bytes(4, "big") + (512).to_bytes(4, "big")
    assert len(png) > 5000


def test_updater_desktop_metadata_icon_and_package_control():
    desktop = (UPDATER / "org.votustel.Updater.desktop").read_text(encoding="utf-8")
    lines = desktop.splitlines()
    assert lines[0] == "[Desktop Entry]"
    fields = dict(line.split("=", 1) for line in lines[1:] if "=" in line)
    assert fields["Type"] == "Application"
    assert fields["Name"] == "VOTUSTEL Updater"
    assert fields["Exec"] == "/usr/bin/votustel-updater"
    assert fields["Icon"] == "org.votustel.Updater"
    assert fields["Terminal"] == "false"
    assert "System" in fields["Categories"]

    metainfo = (UPDATER / "org.votustel.Updater.metainfo.xml").read_text(encoding="utf-8")
    assert "<id>org.votustel.Updater</id>" in metainfo
    assert "<project_license>MIT</project_license>" in metainfo
    assert "<category>Utility</category>" in metainfo
    assert '<content_rating type="oars-1.1"/>' in metainfo
    assert "<icon type=\"stock\">org.votustel.Updater</icon>" in metainfo
    assert "org.votustel.Updater.desktop" in metainfo

    copyright_file = ROOT / "packages/votustel-updater/usr/share/doc/votustel-updater/copyright"
    copyright_text = copyright_file.read_text(encoding="utf-8")
    assert copyright_text.startswith("Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/")
    assert "\nLicense: MIT\n" in copyright_text

    control = (ROOT / "packages/votustel-updater/DEBIAN/control").read_text(encoding="utf-8")
    assert "Package: votustel-updater" in control
    assert "Version: 1.1.0" in control
    assert "Architecture: all" in control
    for dep in ("python3", "python3-gi", "gir1.2-gtk-4.0", "gir1.2-adw-1", "pkexec", "apt"):
        assert dep in control
    assert "no background service" in control.lower()
    assert "Vodafone, Optus or Telstra" in control

    postinst = ROOT / "packages/votustel-updater/DEBIAN/postinst"
    assert postinst.is_file()
    assert postinst.stat().st_mode & stat.S_IXUSR
    assert postinst.read_text(encoding="utf-8").startswith("#!/bin/sh")

    launcher = UPDATER / "votustel-updater"
    assert launcher.is_file()
    assert launcher.stat().st_mode & stat.S_IXUSR
    assert "from votustel_updater.app import main" in launcher.read_text(encoding="utf-8")

    build_script = (ROOT / "scripts/build-deb.sh").read_text(encoding="utf-8")
    assert "UPDATER_VERSION=\"1.1.0\"" in build_script
    assert "votustel-updater_${UPDATER_VERSION}_all.deb" in build_script
    assert "votustel-updater_${VERSION}_all.deb" not in build_script
    assert "--updater-only" in build_script


def test_updater_docs_exist():
    readme = (UPDATER / "README.md").read_text(encoding="utf-8")
    assert "Check for updates" in readme
    assert "SHA-256" in readme
    assert "pkexec" in readme
    assert "no background service" in readme.lower()
    assert "https://github.com/DDRX7GR/votustel-linux" in readme
    assert "https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.1.0" in readme
    assert "https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0.2" in readme
    assert "https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0.1" in readme
    assert "updater-v1.0.2" in readme
    assert "votustel-desktop-kit" in readme
    assert "does not use `--no-remove`" in readme
    assert "does not use `--no-upgrade`" in readme
    assert "releases.atom" in readme
    assert "manifest" in readme
    assert "Vodafone, Optus or Telstra" in readme
