# VOTUSTEL Updater

`votustel-updater` is a small companion package for VOTUSTEL Linux. It is a
smart anti-bloat update checker and installer for the VOTUSTEL
`votustel-desktop` package. It has no background service and no persistent
daemon, and no automatic installs. Since 1.1.0 it paces routine VOTUSTEL
checks to at most once every 14 days, checks Ubuntu security updates
immediately on every run (and only warns about them), detects internal
hardware and chassis with zero clicks, and resumes a queued update after
login or network reconnect.

- Project: <https://github.com/DDRX7GR/votustel-linux>
- v1.1.0 release (Global Roaming): <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.1.0>
- Updater 1.1.0 release: <https://github.com/DDRX7GR/votustel-linux/releases/tag/updater-v1.1.0>
- v1.0.2 release (kit): <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0.2>
- v1.0.1 release (kit): <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0.1>
- Updater 1.0.2 release: <https://github.com/DDRX7GR/votustel-linux/releases/tag/updater-v1.0.2>
- v1.0 release: <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0>

## What it does

- Shows the installed VOTUSTEL version, read from the installed
  `votustel-desktop` package (or from the VOTUSTEL identity module when that
  package entry is absent). No version string is hardcoded in the app.
- Stores the last check time in `~/.config/votustel/updater.json` (honouring
  `XDG_CONFIG_HOME`). Routine, non-critical VOTUSTEL update checks run at most
  once every 14 days. A manual **Check for updates** click always checks now,
  with no date delay.
- Checks Ubuntu security updates immediately on every run, with no delay. When
  critical security patches are available it shows a clear warning banner and
  leaves installing them to Ubuntu's own updater. **The updater never installs
  Ubuntu packages.** It only ever installs the VOTUSTEL `.deb`, and only after
  the SHA-256 check passes.
- Reads the base build date from `/etc/votustel-release`. When the base image
  is over 180 days old, it shows a soft, dismissible ISO age banner. The
  banner blocks nothing.
- Detects internal GPU, chipset, internal audio, internal Ethernet and internal
  Wi-Fi hardware from `lspci` and `/sys/bus` with zero clicks, and queues only
  driver entries that match detected internal hardware. A driver for hardware
  that is not present is not queued.
- Detects the chassis from `hostnamectl`, DMI, `/sys/class/dmi/id/chassis_type`
  codes 8, 9, 10, 14, 31 and 32, and `/sys/class/power_supply/BAT*`. Desktop
  PCs use **Desktop (Anti-Bloat Mode)**: external and network peripheral
  drivers (printers, USB adapters, VoIP / Bluetooth) stay unchecked by default,
  and the window asks `Do you own a device from [Brand Name]?` with **Yes** /
  **No** buttons, saving the answer in `~/.config/votustel/updater.json`.
  Laptops use **Laptop (Mobility Mode)**: optional peripheral drivers are
  pre-checked by default, and a prominent **Uncheck Drivers** button in the
  toolbar clears all optional drivers in one click. The toolbar mode switcher,
  `--force-laptop` and `--force-desktop` override detection for testing.
  Driver entries are a checklist only; the updater never installs drivers or
  Ubuntu packages.
- If it finds an update, or the internet drops mid-download, it saves the
  pending update details in `~/.config/votustel/pending_update.json`. A small
  login autostart entry (`/etc/xdg/autostart/votustel-updater-resume.desktop`)
  and a NetworkManager dispatcher hook
  (`/etc/NetworkManager/dispatcher.d/90-votustel-updater-resume`) both check
  for that file and exit at once when nothing is pending. No background process
  stays in memory. When the network returns on the next boot or reconnect, the
  one-shot helper `/usr/libexec/votustel-updater-resume` opens
  `votustel-updater --resume-pending` with the message
  `Signal restored — resuming queued update`, verifies the `.deb` SHA-256, and
  lets the user click **Install update**. `install_verified_update` checks the
  SHA-256 again before starting the installer. `pending_update.json` is cleared
  after the install finishes or the user clicks **Dismiss**.
- Checks update sources only when the user clicks **Check for updates** or when
  the 14-day routine check is due. It tries these sources in order and stops at
  the first one that answers:
  1. **GitHub releases API** — the original source.
  2. **GitHub releases Atom feed** —
     <https://github.com/DDRX7GR/votustel-linux/releases.atom>. It is served by
     `github.com` and is not under the API's 60 requests per hour limit. The
     feed includes the release notes, so the version, notes, `.deb` filename
     and SHA-256 come from the same GitHub release.
  3. **VOTUSTEL update manifest** — a small static JSON file hosted outside
     GitHub on Freebuff Sites:
     - production (live): <https://votustel-updater-manifest-syg93f.freebuff.site/manifest.json>
     - preview (live): <https://votustel-updater-manifest-syg93f-preview.freebuff.site/manifest.json>

     The manifest has the version, release notes, asset URL and SHA-256 for
     `votustel-desktop`. Both environments serve the current 1.1.0 manifest and
     mirror `votustel-desktop_1.1.0_all.deb` so the fallback does not need
     GitHub for the download; the manifest `asset_url` uses the production host.
- The window shows which source answered, for example `Answer from GitHub
  releases API.` or `Answer from VOTUSTEL update manifest.`
- If every source fails, the window shows one calm message: `Could not check
  for updates. GitHub may be rate limiting requests, or this network is
  blocking GitHub. Try again later.`
- Finds the newest non-draft, non-prerelease release. If that version is older
  than or equal to the installed version, it says **You are up to date** and
  does nothing else, even when that release ships only an ISO and no `.deb`
  (the original v1.0 release ships only the ISO; v1.0.1 ships the ISO and
  `votustel-desktop_1.0.1_all.deb`).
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
  and leaves Ubuntu security updates to the system updater. Security checks use
  Ubuntu's read-only `apt-check` helper or `apt-get -s upgrade` (simulation
  only); no Ubuntu package is ever downloaded, installed or upgraded by the
  updater.
- Shows the project link, the v1.1.0 release link and this line:
  `SIMULATED telco branding, free non-commercial fan project, not affiliated with Vodafone, Optus or Telstra`.

## Smart Anti-Bloat Updater files and flags

- `updater/votustel_updater/core.py`: stdlib-only pacing, security alert, ISO
  age reminder, pending queue, peripheral answers and SHA-256 install guard.
- `updater/votustel_updater/drivers.py`: stdlib-only `lspci` and `/sys/bus`
  internal hardware detection, chassis detection, driver queue and peripheral
  brand questions.
- `updater/votustel-updater-resume`: one-shot login helper. It exits at once
  when `pending_update.json` is missing; otherwise it runs
  `votustel-updater --resume-pending`.
- `updater/votustel-updater-resume.desktop`: login autostart entry installed
  in `/etc/xdg/autostart/`.
- `updater/90-votustel-updater-resume`: NetworkManager dispatcher hook
  installed in `/etc/NetworkManager/dispatcher.d/`. It acts only on `up`,
  `dhcp4-change`, `dhcp6-change` and `connectivity-change`, scans for pending
  update files, and exits at once when none exist.
- Local user files: `~/.config/votustel/updater.json` (last check, ISO reminder
  dismissal, peripheral Yes/No answers) and
  `~/.config/votustel/pending_update.json` (queued update). Both honour
  `XDG_CONFIG_HOME`.
- Base image identity: `/etc/votustel-release` holds `BUILD_DATE` (also
  `NAME`, `VERSION`, `CODENAME`, `BASE`).
- CLI flags: `--force-laptop`, `--force-desktop` and `--resume-pending`.
- UI controls: **Check for updates** (always checks now), toolbar mode
  switcher, **Uncheck Drivers**, peripheral **Yes** / **No** buttons, **Dismiss**
  for the ISO banner and update card, and **Install update** for a queued update
  that passed its SHA-256 check.
- Real desktop checks still needed: the NetworkManager dispatcher hook and the
  login autostart entry in a full GNOME session, real `lspci`/`hostnamectl`/
  DMI hardware detection, GTK layout of the new toolbar and driver card, and
  `apt-check` on a host with pending Ubuntu security updates.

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
  "version": "1.1.0",
  "tag_name": "v1.1.0",
  "name": "VOTUSTEL Linux 1.1.0 \"Global Roaming\"",
  "asset_name": "votustel-desktop_1.1.0_all.deb",
  "asset_url": "https://votustel-updater-manifest-syg93f.freebuff.site/votustel-desktop_1.1.0_all.deb",
  "size": 2384124,
  "sha256": "78a6a03298cf2c46e6c5e16a0d75d29dcecf05c5a4f91765b4701d22b8a48c21",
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
In 1.1.0 the asset file is named `votustel-desktop_1.1.0_all.deb`, but its
dpkg package name is `votustel-desktop-kit` 1.1.0 (the `votustel-desktop-kit`
package name was introduced in 1.0.2). Updater 1.0.1 runs apt-get with
`--no-upgrade`, which silently skips a package with the same name as an
installed package. That package name lets apt install the update in one step. The package has:

- `Breaks: votustel-desktop (<= 1.0.2), votustel-updater (<= 1.0.2)`
- `Replaces: votustel-desktop (<= 1.0.2), votustel-updater (<= 1.0.2)`
- `Provides: votustel-desktop (= 1.1.0), votustel-updater (= 1.1.0)`

When Updater 1.0.1 on a 1.0.1 system installs the v1.0.2 asset (or a later
1.1.0 asset), apt removes the old `votustel-desktop` and `votustel-updater`
packages and installs `votustel-desktop-kit` with the new Updater files in one
transaction. Open the Updater again: it reports the installed version from the
`votustel-desktop-kit` package and has the fallback update sources. VOTUSTEL
Linux 1.1.0 adds US Roaming, the Support Centre Point Nemo easter egg and
the smart anti-bloat Updater to the desktop package.

```bash
# Default build: builds desktop 1.1.0 (with the Updater), dev-cyber 1.1.0 and
# the standalone Updater package for older systems.
scripts/build-deb.sh --no-render
# Standalone Updater package only (for systems before the bundled Updater):
scripts/build-deb.sh --no-render --updater-only
```

The 1.0.1 ISO and its updater package are unchanged. On a 1.0.1 system, use
**Check for updates** in Updater 1.0.1 to get the latest released VOTUSTEL
package and the new Updater together. You can also install a built `.deb` by
hand: `sudo apt-get install -y ./votustel-desktop_1.1.0_all.deb` (after you
build it from this source tree).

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
