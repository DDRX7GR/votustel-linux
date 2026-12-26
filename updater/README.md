# VOTUSTEL Updater

`votustel-updater` is a small companion package for VOTUSTEL Linux. It is a
manual update checker and installer for the VOTUSTEL `votustel-desktop`
package. It has no background service, no automatic checks and no automatic
installs.

- Project: <https://github.com/DDRX7GR/votustel-linux>
- v1.0.1 release (kit): <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0.1>
- v1.0 release: <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0>

## What it does

- Shows the installed VOTUSTEL version, read from the installed
  `votustel-desktop` package (or from the VOTUSTEL identity module when that
  package entry is absent). No version string is hardcoded in the app.
- Checks the GitHub releases API for `DDRX7GR/votustel-linux` only when the
  user clicks **Check for updates**.
- Finds the newest non-draft, non-prerelease release. If that version is
  older than or equal to the installed version, it says **You are up to date**
  and does nothing else, even when that release ships only an ISO and no
  `.deb` (the original v1.0 release ships only the ISO; v1.0.1 ships both the ISO
  and `votustel-desktop_1.0.1_all.deb`).
- For a newer release it needs a VOTUSTEL OS `.deb` asset. A
  `votustel-desktop_<version>_all.deb` asset is preferred and other
  `votustel_*` / `votustel-linux_*` OS packages are accepted. Unrelated `.deb`
  files, `votustel-dev-cyber` and the updater-only `votustel-updater` package
  are ignored. If a newer release has no eligible `.deb`, it reports that no
  update package was found.
- If a newer version is available, it shows the new version number and the
  release notes. After the user clicks **Download and install update**, it
  downloads the `.deb`, verifies its SHA-256 against the checksum in the
  release notes, and installs only that `.deb`. On a checksum mismatch it
  stops, deletes the download and does not install.
- Installs with the normal desktop PolicyKit helper:
  `pkexec apt-get install -y --no-install-recommends --no-upgrade /path/to/update.deb`.
  The admin password is requested by `pkexec` only at install time.
  `--no-upgrade` stops apt from upgrading already-installed Ubuntu packages.
- Never runs `dist-upgrade` or `upgrade`, never changes Ubuntu repositories,
  and leaves Ubuntu security updates to the system updater.
- Shows the project link, the v1.0.1 release link and this line:
  `SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra`.

## Release notes checksum format

A future VOTUSTEL release should include the `.deb` checksum in its release
notes, for example:

```text
SHA-256: 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
```

If the notes contain several checksums, include the `.deb` filename on the
same line or nearby so the updater can pick the right one.

## Build and run

```bash
scripts/build-deb.sh --no-render --updater-only
# VOTUSTEL Linux 1.0.1 also installs this package in the live ISO and target system.
sudo apt-get install -y ./iso/votustel-updater_1.0.1_all.deb
votustel-updater
```

The source tree can also be run directly:

```bash
./updater/votustel-updater
```

The app icon is `updater/votustel-updater.svg` and
`updater/votustel-updater.png` (navy `#0e2038`, accent `#2eb872`). The package
installs the same icon under the `org.votustel.Updater` and
`votustel-updater` names for the application menu and package metadata.

## Mocking the releases API for tests

Set `VOTUSTEL_UPDATER_RELEASES_URL` to a local JSON endpoint that returns a
GitHub-style releases list. The GUI then uses that URL for **Check for
updates**. This is a test hook only; the normal default is
`https://api.github.com/repos/DDRX7GR/votustel-linux/releases?per_page=30`.

## Licence and disclaimer

Original code and documentation: MIT (see `LICENSE`). The updater icon is
original VOTUSTEL artwork: CC BY-SA 4.0 (see `LICENSE-ARTWORK`).

SIMULATED telco branding, free non-commercial fan project, not affiliated with
Vodafone, Optus or Telstra.
