# VOTUSTEL Updater

`votustel-updater` is a small companion package for VOTUSTEL Linux. It is a
manual update checker and installer for the VOTUSTEL `votustel-desktop`
package. It has no background service, no automatic checks and no automatic
installs.

- Project: <https://github.com/DDRX7GR/votustel-linux>
- v1.0.2 release (kit): <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0.2>
- v1.0.1 release (kit): <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0.1>
- Updater 1.0.2 release: <https://github.com/DDRX7GR/votustel-linux/releases/tag/updater-v1.0.2>
- v1.0 release: <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0>

## What it does

- Shows the installed VOTUSTEL version, read from the installed
  `votustel-desktop` package (or from the VOTUSTEL identity module when that
  package entry is absent). No version string is hardcoded in the app.
- Checks update sources only when the user clicks **Check for updates**. It
  tries these sources in order and stops at the first one that answers:
  1. **GitHub releases API** — the original source.
  2. **GitHub releases Atom feed** —
     <https://github.com/DDRX7GR/votustel-linux/releases.atom>. It is served by
     `github.com` and is not under the API's 60 requests per hour limit. The
     feed includes the release notes, so the version, notes, `.deb` filename
     and SHA-256 come from the same GitHub release.
  3. **VOTUSTEL update manifest** — a small static JSON file hosted outside
     GitHub on Freebuff Sites:
     - production: <https://votustel-updater-manifest-syg93f.freebuff.site/manifest.json>
     - preview (live now): <https://votustel-updater-manifest-syg93f-preview.freebuff.site/manifest.json>

     The manifest has the version, release notes, asset URL and SHA-256 for
     `votustel-desktop`. The preview site also mirrors
     `votustel-desktop_1.0.2_all.deb` so the fallback does not need GitHub for
     the download.
- The window shows which source answered, for example `Answer from GitHub
  releases API.` or `Answer from VOTUSTEL update manifest.`
- If every source fails, the window shows one calm message: `Could not check
  for updates. GitHub may be rate limiting requests, or this network is
  blocking GitHub. Try again later.`
- Finds the newest non-draft, non-prerelease release. If that version is older
  than or equal to the installed version, it says **You are up to date** and
  does nothing else, even when that release ships only an ISO and no `.deb`
  (the original v1.0 release ships only the ISO; v1.0.1 ships both the ISO and
  `votustel-desktop_1.0.2_all.deb`).
- For a newer release it needs a VOTUSTEL OS `.deb` asset. A
  `votustel-desktop_<version>_all.deb` asset is preferred and other
  `votustel_*` / `votustel-linux_*` OS packages are accepted from the GitHub
  sources. Unrelated `.deb` files, `votustel-dev-cyber` and the updater-only
  `votustel-updater` package are ignored. The static manifest must name a
  `votustel-desktop_<version>_all.deb` package; it cannot name an unrelated or
  updater-only package.
- If a newer version is available, it shows the new version number and the
  release notes. After the user clicks **Download and install update**, it
  downloads the `.deb`, verifies its SHA-256 against the trusted checksum for
  that source, and installs only that `.deb`. On a checksum mismatch it stops,
  deletes the download and does not install.
- Installs with the normal desktop PolicyKit helper:
  `pkexec apt-get install -y --no-install-recommends /path/to/update.deb`.
  The admin password is requested by `pkexec` only at install time. The
  command does not use `--no-upgrade`, because apt-get skips the VOTUSTEL
  package itself with that flag. It does not use `--no-remove` either, because
  a 1.0.1 system with standalone Updater 1.0.2 installed must let apt remove
  the old `votustel-desktop` and `votustel-updater` packages through
  Breaks/Replaces when `votustel-desktop-kit` is installed. Only the local
  VOTUSTEL `.deb` is passed; no Ubuntu package is named, Ubuntu packages are
  left alone and no system upgrade or repository refresh is run. The installed
  version comes from `votustel-desktop-kit`, the older `votustel-desktop`
  package, or the identity module.
- Never runs `dist-upgrade` or `upgrade`, never changes Ubuntu repositories,
  and leaves Ubuntu security updates to the system updater.
- Shows the project link, the v1.0.2 release link and this line:
  `SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra`.

## Where each checksum comes from

- **GitHub releases API**: the SHA-256 extracted from the release notes body
  returned by `api.github.com` for the `votustel-desktop` asset.
- **GitHub releases Atom feed**: the SHA-256 extracted from the same release
  notes rendered in `releases.atom`, served by `github.com`.
- **Static manifest**: the `sha256` field in `manifest.json`, served over HTTPS
  from the Freebuff Sites manifest site.

Every source is fetched over HTTPS. The updater downloads the `.deb` and
compares its SHA-256 with the expected checksum before it starts `pkexec`.
A corrupted, truncated or swapped download fails this check and is deleted.
The checksum does not protect against a compromised source that can change
both its manifest and its file. The GitHub sources are protected by the
GitHub repository account and TLS. The third source is protected by the
Freebuff Sites account that controls the manifest site and by TLS. Keep that
account secure. The manifest asset URL must use HTTPS and the package name
must be a `votustel-desktop` `.deb`.

## Update manifest format

```json
{
  "schema": 1,
  "version": "1.0.2",
  "tag_name": "v1.0.2",
  "name": "VOTUSTEL Linux 1.0.2 (kit)",
  "asset_name": "votustel-desktop_1.0.2_all.deb",
  "asset_url": "https://votustel-updater-manifest-syg93f-preview.freebuff.site/votustel-desktop_1.0.2_all.deb",
  "size": 0,
  "sha256": "<SHA-256 of votustel-desktop_1.0.2_all.deb>",
  "release_notes": "Release notes shown in the updater."
}
```

`asset_name` is optional when the asset URL path ends in the
`votustel-desktop` `.deb` filename. The manifest must be updated, and the
mirrored `.deb` replaced, for each new VOTUSTEL release. The manifest site is
managed in the Freebuff Sites project `VOTUSTEL Updater manifest`.

## Release notes checksum format

A future VOTUSTEL release should include the `.deb` checksum in its release
notes, for example:

```text
SHA-256: 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
```

If the notes contain several checksums, include the `.deb` filename on the
same line or nearby so the updater can pick the right one.

## Build and run

From VOTUSTEL Linux 1.0.2 the Updater is included in the desktop package.
The asset file is named `votustel-desktop_1.0.2_all.deb`, but its dpkg package
name is `votustel-desktop-kit`. Updater 1.0.1 runs apt-get with
`--no-upgrade`, which silently skips a package with the same name as an
installed package. The new package name lets apt install the update in one
step. The package has:

- `Breaks: votustel-desktop (<= 1.0.1), votustel-updater (<= 1.0.2)`
- `Replaces: votustel-desktop (<= 1.0.1), votustel-updater (<= 1.0.2)`
- `Provides: votustel-desktop (= 1.0.2), votustel-updater (= 1.0.2)`

When Updater 1.0.1 on a 1.0.1 system installs the v1.0.2 asset, apt removes
the old `votustel-desktop` and `votustel-updater` packages and installs
`votustel-desktop-kit` with the new Updater files in one transaction. Open
the Updater again: it reports version 1.0.2 from the installed
`votustel-desktop-kit` package and has the fallback update sources.

```bash
# Default build: builds desktop 1.0.2 (with the Updater), dev-cyber 1.0.2 and
# the standalone Updater package for older systems.
scripts/build-deb.sh --no-render
# Standalone Updater package only (for VOTUSTEL Linux 1.0.1):
scripts/build-deb.sh --no-render --updater-only
```

The 1.0.1 ISO and its updater package are unchanged. On a 1.0.1 system, use
**Check for updates** in Updater 1.0.1 to get VOTUSTEL Linux 1.0.2 and the
new Updater together. You can also install the released `.deb` by hand:
`sudo apt-get install -y ./votustel-desktop_1.0.2_all.deb`.

The source tree can also be run directly:

```bash
./updater/votustel-updater
```

The app icon is `updater/votustel-updater.svg` and
`updater/votustel-updater.png` (navy `#0e2038`, accent `#2eb872`). The package
installs the same icon under the `org.votustel.Updater` and
`votustel-updater` names for the application menu and package metadata.

## Mocking the update sources for tests

Set `VOTUSTEL_UPDATER_RELEASES_URL` to a local JSON endpoint that returns a
GitHub-style releases list. Set `VOTUSTEL_UPDATER_ATOM_URL` to a local Atom
feed and `VOTUSTEL_UPDATER_MANIFEST_URL` to a local manifest JSON to test the
fallback sources. These are test hooks only; the normal defaults are the
GitHub API, the GitHub releases Atom feed and the Freebuff Sites manifest
listed above.

## Licence and disclaimer

Original code and documentation: MIT (see `LICENSE`). The updater icon is
original VOTUSTEL artwork: CC BY-SA 4.0 (see `LICENSE-ARTWORK`).

SIMULATED telco branding, free non-commercial fan project, not affiliated with
Vodafone, Optus or Telstra.
