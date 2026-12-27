# Testing and verification report

This document records what was tested for VOTUSTEL Linux 1.0.1 "kit", the
VOTUSTEL Linux 1.0.2 "kit" patch release and the VOTUSTEL Linux 1.1.0
"Global Roaming" release, what passed, and what remains untested. The 1.0.1
image was built in an Ubuntu 24.04 LTS KVM build VM and tested in separate
QEMU/KVM virtual machines for the live session and the installed system.
VOTUSTEL Linux 1.0.2 is a package-only patch; no 1.0.2 ISO was built, and its
update path was tested in a clean 1.0.1 VM (section 8). VOTUSTEL Linux 1.1.0
"Global Roaming" adds the simulated US Roaming mode (AT&TT), the Support
Centre Point Nemo easter egg, the blanket disclaimer, live hostname
`votustel-global-roaming` and the smart anti-bloat Updater; it was built and
published on 27 Dec 2026 and live-boot-checked in QEMU/KVM (BIOS and UEFI).
Its checks are in section 9.

## 1. Final ISO and packages

| Item | Value |
| --- | --- |
| File | `iso/VOTUSTEL-Linux-1.0.1-amd64.iso` |
| Size | **1,670,961,152 bytes** |
| SHA-256 | `eb39c05f7bafefef0739f6b6d87d01850ed70f74c9361a71771d8e809954945a` |
| Checksum file | `iso/VOTUSTEL-Linux-1.0.1-amd64.iso.sha256` (`sha256sum -c`: OK) |
| Package manifest | `iso/VOTUSTEL-Linux-1.0.1-amd64.manifest` (1268 packages) |
| Packages in manifest | `votustel-desktop 1.0.1`, `votustel-updater 1.0.1` |
| Base | Ubuntu 24.04 LTS (noble), amd64, kernel 6.8.0-163-generic |
| Boot | Hybrid BIOS + UEFI (Ubuntu signed shim + GRUB, appended FAT ESP) |
| Build | Full build in Ubuntu 24.04 KVM VM; finished 04:47 UTC, 26 Dec 2026 |
| Build logs | `build/vm/101-logs.tgz` |

Package files built from the same source:

| File | Size (bytes) | SHA-256 |
| --- | ---: | --- |
| `votustel-desktop_1.0.1_all.deb` | 2,331,392 | `2a0a1a93b2eac6035548f56dfe5b9d96b2772054a2d79cfeac17ec057026d9f3` |
| `votustel-updater_1.0.1_all.deb` | 35,234 | `56778b37b65f0d07477d3ef90a1e617c2d8718d844229c5926c142ccc38b4600` |
| `votustel-dev-cyber_1.0.1_all.deb` | 2,618 | `e208387a4bfa47cb6a8fe1bf6ee16bdf707ebde0e4a69d7ff1027c7911fddcd4` |

`sha256sum -c SHA256SUMS.debs` passes for all three packages. The standalone
updater 1.0.2 package is listed in section 7; the 1.0.1 ISO and its assets are
unchanged.

VOTUSTEL Linux 1.0.2 patch release packages (no 1.0.2 ISO was built):

| File | Package | Size (bytes) | SHA-256 |
| --- | --- | ---: | --- |
| `votustel-desktop_1.0.2_all.deb` | `votustel-desktop-kit` 1.0.2 | 2,359,996 | `d6ea43a8ab5e2376e592633ef951965c0cead66e369f9a36680867496f53c287` |
| `votustel-updater_1.0.2_all.deb` | `votustel-updater` 1.0.2 | 40,026 | `2793c8125efb117a3fb215e27970065f29e73418594110920dcf9cdd5d5b7835` |
| `votustel-dev-cyber_1.0.2_all.deb` | `votustel-dev-cyber` 1.0.2 | 2,632 | `acb673909886c8d0a9f88610c0ae59f859b41b0cb2d5f760a6564cc5174516a8` |

The v1.0.2 GitHub release carries `votustel-desktop_1.0.2_all.deb`; the
standalone updater package is on the `updater-v1.0.2` release; the optional
dev-cyber package was built locally and not uploaded to a release.

## 2. Test summary

| Check | Result |
| --- | --- |
| Python test suite | **1.0.2: Passed** — **124 tests** (109 at the 1.0.1 build, 13 updater fallback tests, plus 2 for the 1.0.2 package rename/legacy detection), including 4 metainfo/copyright tests; `appstreamcli validate --no-net --no-color --strict` passed on all 5 VOTUSTEL metainfo files. **1.1.0: 191 passed** with `appstreamcli` 1.0.2 installed (the earlier cloud-workspace run without `appstreamcli` was 190 passed, 1 failed; the only failure was the AppStream strict test; section 9) |
| Full ISO build | **Passed** — debootstrap, apt, chroot setup, initramfs, `mksquashfs`, signed ESP and `xorriso` completed |
| BIOS boot of final ISO in QEMU/KVM | **Passed** — live desktop reached at 1280x800 |
| Live desktop branding | **Passed** — VOTUSTEL 1.0.1 "kit" identity, wallpaper, Votustel-Dark and Votustel themes, branded dock and Show Apps icon |
| Bundled Updater in live session | **Passed** — package 1.0.1 installed; opened from dock; "Check for updates" showed **You are up to date**; real API core returned `up_to_date` |
| Quick Fix in live session | **Passed** — REAL network details, Refresh, Restart network without a password prompt (live polkit rule); NetworkManager MainPID changed 1074 -> 2306 and stayed connected |
| Installer shortcut in live session | **Passed** — clicking the Installer dock icon opened Calamares as root with no password prompt |
| Calamares full install | **Passed** — erase disk, 25 GiB virtio disk, Finish page: VOTUSTEL Linux 1.0.1 "kit" has been installed |
| Installed system boot and login | **Passed** — VOTUSTEL GDM wallpaper/logo, `Test User` login, VOTUSTEL desktop |
| Updater in installed menu and dock | **Passed** — app search lists Updater, Network Status, Support Centre, Speed Test and Quick Fix; Installer entry is hidden (Calamares removed, TryExec missing) |
| Updater in installed system | **Passed** — reads installed version 1.0.1 from the package; Check for updates showed **You are up to date** |
| Quick Fix in installed system | **Passed** — real details, Refresh, Restart network showed the administrator password dialog (`Authentication Required` for `/usr/bin/systemctl restart NetworkManager`); after password entry, polkit logged one-shot authorization for user `testu`, NetworkManager MainPID changed 497 -> 3378 and stayed connected |
| Installed AppStream metadata | **Passed** — `appstreamcli validate --no-net --no-color --strict` on all 5 installed VOTUSTEL metainfo files: rc=0, only 1 pedantic notice each |
| Machine-readable copyright | **Passed** — DEP-5 `copyright` files installed for desktop, updater and dev-cyber; `License: MIT` present |
| Updater 1.0.0 package metadata rebuild | **Passed** — rebuilt 1.0.0 package validated strict; 35,192 bytes, SHA-256 `8ae27dd19ce1cc2e16f9ebaa8be2d2968b2654c24a76e95b9752a0ff229c175a`; replaces the asset on `updater-v1.0.0` |
| UEFI boot (OVMF, Secure Boot disabled) | Verified on the 1.0 boot chain (same shim/GRUB layout); not re-run on the 1.0.1 VM test |
| Secure Boot enforcement | **Not verified** |
| Plymouth boot splash | Theme packaged and in initramfs; splash not visually captured |
| Network Status, Support Centre, Speed Test windows on 1.0.1 | Not re-opened in the 1.0.1 VM test; desktop entries and icons were checked and search lists them |

## 3. Build and metadata fixes

- **AppStream metadata**: added `config/metainfo/` for Network Status, Support
  Centre, Speed Test and Quick Fix, and updated the Updater metainfo. All five
  files include `<categories><category>Utility</category></categories>`,
  `<content_rating type="oars-1.1"/>`, a developer block and MIT licence.
  `tests/test_metainfo.py` validates XML structure, package shipping and
  `appstreamcli validate --no-net --no-color --strict` on every file.
- **Machine-readable copyright**: added DEP-5 `copyright` files for
  `votustel-desktop`, `votustel-desktop-kit`, `votustel-updater` and
  `votustel-dev-cyber` with `License: MIT`; the updater package also installs
  `LICENSE-ARTWORK`.
- **Icon packaging conflict**: current Ubuntu `epiphany-browser-data` owns
  `/usr/share/icons/hicolor/scalable/apps/org.gnome.Epiphany.svg`. The overlay
  now installs stock GNOME app icon overrides only in
  `/usr/share/icons/Votustel/`; `hicolor` fallbacks are kept only for VOTUSTEL
  app icons (`org.votustel.*`, `votustel-logo.svg`). This avoids overwriting
  Ubuntu package files while keeping the branded dock icons.
- **1.0.0 updater rebuild**: the `updater-v1.0.0` package was rebuilt with the
  metadata and copyright fixes only (same 1.0.0 app code/version) and the
  release asset and notes were updated. The v1.0 release notes gained the
  install-the-updater line; its assets were not changed.

## 4. Live session test details

QEMU/KVM (BIOS, 2 vCPU, 3 GiB RAM, 1280x800, blank 25 GiB virtio disk
attached), final ISO. Evidence: `build/vm/101-evidence/`.

- **Identity** (`live101.txt`): `/etc/os-release`, `lsb_release`, hostname and
  `/etc/votustel/release` show VOTUSTEL Linux 1.0.1 "kit"; session is live user
  `votustel`; Desktop entries for all apps are installed.
- **Packages**: `votustel-desktop 1.0.1 install ok installed`;
  `votustel-updater 1.0.1 install ok installed`. No VOTUSTEL systemd units or
  background services exist.
- **Network**: NetworkManager, systemd-resolved and polkit are active;
  `enp0s2` is connected with IP 10.0.2.15, gateway 10.0.2.2 and DNS 10.0.2.3.
- **Updater** (`live-updater-open2.png`, `live-updater-uptodate.png`): opened
  from the dock. It shows installed version 1.0.1 read from the installed
  package; after **Check for updates** it shows **You are up to date**. The
  installed core queried the real GitHub API and returned `status: up_to_date`,
  `message: You are up to date`.
- **Quick Fix** (`live-quickfix-open.png`, `live-quickfix-refresh.png`,
  `live-quickfix-restart.png`, `live101-qf.txt`): opened from the dock; REAL
  details showed IP 10.0.2.15 (enp0s2), gateway 10.0.2.2, DNS 10.0.2.3, no
  active Wi-Fi and internet "Yes - TCP 1.1.1.1:443 answered". Refresh updated
  the timestamp. **Restart network** completed without a password prompt in
  the live session; UI said "NetworkManager restarted. Details refreshed.",
  NetworkManager MainPID changed 1074 -> 2306 and the network stayed connected.
- **Installer shortcut** (`live-calamares-click2.png`): clicking the Installer
  icon in the dock launched Calamares with no password prompt. The Welcome page
  shows the VOTUSTEL Linux 1.0.1 "kit" installer.
- **Calamares install** (`cal-users-filled.png`, `cal-install-state3.png`,
  `cal-finish.png`): erase-disk to the 25 GiB virtio disk; user `Test User`,
  login `testu`, hostname `test-standardpc`; install reached 100% and Finish:
  "All done. VOTUSTEL Linux 1.0.1 \"kit\" has been installed on your computer."

## 5. Installed system test details

The installed disk was booted without the ISO. Evidence:
`build/vm/101-evidence/` (`inst-gdm2.png`, `inst-desktop2.png`,
`inst-appgrid-search.png`, `inst-updater-uptodate.png`,
`inst-quickfix-*.png`, `inst101.txt`, `inst101-qf.txt`, `inst101-meta.txt`).

- **GDM/login**: VOTUSTEL wallpaper and logo, `Test User` selected; password
  `votustel1` logged in to the VOTUSTEL desktop with branded dock and desktop
  icons.
- **Identity** (`inst101.txt`): hostname `test-standardpc`; VOTUSTEL Linux
  1.0.1 "kit"; `votustel-desktop 1.0.1` and `votustel-updater 1.0.1` installed;
  `calamares` not installed; Installer desktop entry present with
  `TryExec=calamares` missing, so it is hidden. No VOTUSTEL systemd units or
  background services.
- **Menu/app grid** (`inst-appgrid-search.png`): searching "votustel" shows
  VOTUSTEL Updater, Speed Test, Support Centre, Quick Fix and Network Status
  icons. The Installer is not listed.
- **Updater** (`inst-updater-open.png`, `inst-updater-uptodate.png`): opened
  from app search; shows installed version 1.0.1 read from the installed
  `votustel-desktop` package; **Check for updates** shows **You are up to
  date**; the installed core queried the real GitHub API and returned
  `up_to_date`.
- **Quick Fix** (`inst-quickfix-open.png`, `inst-quickfix-refresh.png`,
  `inst-quickfix-auth.png`, `inst-quickfix-restarted.png`): opened from the
  dock; REAL details show the same real connection values as the live session.
  Refresh worked. **Restart network** opened the GNOME policykit dialog
  "Authentication Required" for `/usr/bin/systemctl restart NetworkManager` as
  super user. After entering the password, polkitd logged a successful one-shot
  authorization for `org.freedesktop.policykit.exec` owned by `testu` for
  `python3 /usr/bin/votustel-quick-fix`; UI said "NetworkManager restarted.
  Details refreshed."; NetworkManager MainPID changed 497 -> 3378 and the
  network stayed connected.
- **AppStream validation** (`inst101-meta.txt`): `appstreamcli` is installed
  in the image; `appstreamcli validate --no-net --no-color --strict` returned
  rc=0 for all five `/usr/share/metainfo/org.votustel.*.metainfo.xml` files
  (one pedantic notice each). `License: MIT` is present in both installed
  VOTUSTEL copyright files.
- **GRUB**: installed-system boot showed the VOTUSTEL GRUB theme title and
  background before booting the default entry to GDM. Ubuntu repositories and
  updates were not re-run on this 1.0.1 VM test.

## 6. Fixes found during this build/test cycle

- Fixed the live installer desktop entry (`Exec=/usr/bin/pkexec
  /usr/libexec/votustel-installer`; no shell variables in `Exec`).
- Bundled the Updater package into the live/installed image and added it and
  Quick Fix to menu and dock favourites.
- Added the new Quick Fix GTK 4/libadwaita app, core network reader and icon.
- Kept VOTUSTEL 1.0.1 "kit" identity in `/etc/os-release`, `/etc/issue`,
  `/etc/votustel/release`, themes, GRUB and Plymouth labels.
- Added AppStream metainfo for all five apps, DEP-5 copyright files, and a
  strict validation test.
- Fixed the `votustel-desktop` / `epiphany-browser-data` hicolor icon file
  conflict found in this build.
- Build robustness: lazy unmount cleanup in `cleanup_mounts()`; completed an
  interrupted apt configuration and resumed with `--resume --no-render`.

## 7. Updater 1.0.2 fallback verification

The standalone updater package `votustel-updater_1.0.2_all.deb` was built with
`scripts/build-deb.sh --no-render --updater-only` for the fallback-source
change. The 1.0.1 ISO and its assets were not rebuilt or changed.

| Check | Result |
| --- | --- |
| Package | `iso/votustel-updater_1.0.2_all.deb` — originally **39,408 bytes**, SHA-256 `b38ec12fa69e880021acd79f219c52325f3757c785421ed7f7dd9eec7152b787`; refreshed in the 1.0.2 delivery cycle to **40,026 bytes**, SHA-256 `2793c8125efb117a3fb215e27970065f29e73418594110920dcf9cdd5d5b7835` (section 8) |
| AppStream metainfo | `appstreamcli validate --no-net --no-color --strict` returned rc=0 (1 pedantic notice) |
| Python test suite | **Passed** — 122 tests at this stage (124 after the 1.0.2 package fix), including real HTTP 403 mapping, API down, bad JSON and JSON error objects/junk lists, missing feed, Atom prerelease skipping, missing/invalid manifest checksum, bad checksum download, up-to-date fallbacks and the calm all-sources-failed message |
| Real GitHub API | Extracted 1.0.2 core returned `up_to_date` for installed 1.0.1, source `GitHub releases API` |
| Real Atom fallback | API forced to HTTP 403; real `releases.atom` returned `update_available`, source `GitHub releases feed`, checksum `2a0a1a93b2eac6035548f56dfe5b9d96b2772054a2d79cfeac17ec057026d9f3` |
| Real manifest fallback | API 403 and feed 404; real manifest returned `update_available`, source `VOTUSTEL update manifest`; downloaded `votustel-desktop_1.0.1_all.deb` from the manifest mirror: 2,331,392 bytes, SHA-256 `2a0a1a93b2eac6035548f56dfe5b9d96b2772054a2d79cfeac17ec057026d9f3` |
| Up to date via fallback | Installed 1.0.1 with API 403 and feed 404 returned `up_to_date`, source `VOTUSTEL update manifest` |
| All sources failed | `AllSourcesFailed` user message: `Could not check for updates. GitHub may be rate limiting requests, or this network is blocking GitHub. Try again later.` |

## 8. VOTUSTEL Linux 1.0.2 delivery verification

VOTUSTEL Linux 1.0.2 is a patch release that delivers VOTUSTEL Updater 1.0.2
with fallback update sources to existing 1.0.1 systems through Updater 1.0.1,
with no manual updater install. No 1.0.2 ISO was built. The v1.0 and v1.0.1
releases, ISOs and assets were not changed.

### 8.1 Package-name and install-command fixes found in the VM test and audit

Updater 1.0.1 runs `apt-get install -y --no-install-recommends --no-upgrade
<local deb>`. `--no-upgrade` tells apt-get to skip a package that is already
installed under the same name and still exit 0. A v1.0.2 package named
`votustel-desktop` was therefore skipped on a 1.0.1 system: Updater 1.0.1
reported success, but `votustel-desktop` and `votustel-updater` stayed at 1.0.1.

The fix keeps the asset filename `votustel-desktop_1.0.2_all.deb` and names the
dpkg package `votustel-desktop-kit` 1.0.2:

- `Breaks: votustel-desktop (<= 1.0.1), votustel-updater (<= 1.0.2)`
- `Replaces: votustel-desktop (<= 1.0.1), votustel-updater (<= 1.0.2)`
- `Provides: votustel-desktop (= 1.0.2), votustel-updater (= 1.0.2)`

When Updater 1.0.1 installs the v1.0.2 asset, one apt transaction removes the
old `votustel-desktop 1.0.1` and `votustel-updater 1.0.1` packages and installs
`votustel-desktop-kit 1.0.2` with Updater 1.0.2 and its own
`/usr/share/doc/votustel-desktop-kit/` files.

The bundled and standalone Updater 1.0.2 use
`pkexec apt-get install -y --no-install-recommends <local deb>` for future
updates. They do not pass `--no-upgrade`, because it skips the installed
VOTUSTEL package itself. They also do not pass `--no-remove`: an earlier
revision used `--no-remove`, which blocks the manual path where a 1.0.1 system
has the standalone Updater 1.0.2 installed and must let apt remove
`votustel-desktop` and `votustel-updater` through Breaks/Replaces to install
`votustel-desktop-kit`. Only the local VOTUSTEL `.deb` is passed; no Ubuntu
package is named, Ubuntu packages are never upgraded or removed, no repository
refresh is run, and the SHA-256 is checked before install. Updater 1.0.2 reads
the installed version from `votustel-desktop-kit`, then the older
`votustel-desktop`, then the identity module.

The Ubuntu builder VM simulated both apt transactions with fake packages and
the final command: (a) fake `votustel-desktop 1.0.1` + `votustel-updater 1.0.2`
with the local kit `.deb` produced `Remv votustel-desktop [1.0.1]`,
`Remv votustel-updater [1.0.2]`, `Inst votustel-desktop-kit (1.0.2
local-deb [all])`; (b) fake kit `1.0.2` with a local kit 1.0.3 `.deb` produced
`1 upgraded, 0 newly installed, 0 to remove` and `Inst votustel-desktop-kit
[1.0.2] (1.0.3 local-deb [all])`. The fake packages were removed afterwards.

### 8.2 Clean 1.0.1 VM update proof

Test setup: the unchanged `iso/VOTUSTEL-Linux-1.0.1-amd64.iso` (SHA-256
`eb39c05f7bafefef0739f6b6d87d01850ed70f74c9361a71771d8e809954945a`) booted in
QEMU/KVM (BIOS, 2 vCPU, 4 GiB RAM, 1280x800, blank 20 GiB virtio disk),
GitHub reachable. The Updater was opened from GNOME app search, as a desktop
user would, not from a shell background job. The proof was repeated against
the final published asset (2,359,996 bytes, SHA-256 `d6ea43a8…f53c287`).
Evidence screenshots are in `build/vm/102-evidence/` (`01-…` to `10-…`). The
earlier run against the previous build is kept in
`build/vm/102-evidence/previous-build/`.

| Step | Command / action | Result | Evidence |
| --- | --- | --- | --- |
| 1. Before update | `echo pre-102; dpkg-query -W votustel-desktop votustel-updater; dpkg-query -W votustel-desktop-kit; sha256sum /usr/lib/votustel-updater/votustel_updater/core.py` | `votustel-desktop 1.0.1`, `votustel-updater 1.0.1`; kit not found; old core SHA-256 `c5fd25535965413a209c70a35223f4e2627533c0222f5b549e5c859bfbaa4229` | `01-pre-update-101.png` |
| 2. Updater 1.0.1 check | Clicked **Check for updates** | Window showed Installed VOTUSTEL version `1.0.1` (read from `votustel-desktop`), offered Version `1.0.2` with the new release notes, asset size 2,359,996 bytes and SHA-256 `d6ea43a8…f53c287` | `02-offer-102.png`, `03-release-notes-hash.png` |
| 3. Install click | Clicked **Download and install update** | Updater 1.0.1 downloaded the asset, verified SHA-256, ran apt, and showed Installed VOTUSTEL version `1.0.2` with "Update installed. Reopen VOTUSTEL Updater to see the new version." | `04-installed-message.png` |
| 4. Apt transaction | `tail -12 /var/log/apt/history.log` | `Commandline: /usr/bin/apt-get install -y --no-install-recommends --no-upgrade /tmp/votustel-updater-o9fbpe48/votustel-desktop_1.0.2_all.deb`; `Requested-By: votustel (1000)`; `Install: votustel-desktop-kit:amd64 (1.0.2)`; `Remove: votustel-updater:amd64 (1.0.1), votustel-desktop:amd64 (1.0.1)`; `End-Date: 2026-12-26 19:09:33`; no Ubuntu package upgraded or removed | `05-dpkg-apt-history-core-hash.png` |
| 5. Package state | `dpkg -l votustel-desktop votustel-updater votustel-desktop-kit \| tail -6` | `ii votustel-desktop-kit 1.0.2 all`; `un votustel-desktop` and `un votustel-updater` | `05-dpkg-apt-history-core-hash.png` |
| 6. Installed updater hash | `sha256sum /usr/lib/votustel-updater/votustel_updater/core.py` | `84909573e574b4ce2d6422dde428f747ab39ae89fdd3f526748fa9770d6291a3`, equal to the bundled core in `votustel-desktop_1.0.2_all.deb` and the refreshed standalone updater package | `05-dpkg-apt-history-core-hash.png` |
| 7. Reopened Updater 1.0.2 | Opened from GNOME app search | Shows Installed VOTUSTEL version `1.0.2`, "Read from the installed VOTUSTEL package.", the v1.0.2 release link, and the disclaimer naming only Vodafone, Optus and Telstra | `06-reopened-102.png` |
| 8. Real GitHub API | Clicked **Check for updates** | `You are up to date`; `Answer from GitHub releases API.` | `07-updater-102-api.png` |
| 9. API forced to HTTP 403 | Confirmed `https://httpbin.org/status/403` returns `403`; launched Updater with `VOTUSTEL_UPDATER_RELEASES_URL=https://httpbin.org/status/403`; clicked **Check for updates** | `You are up to date`; `Answer from GitHub releases feed.` | `08-fallback-feed-api403.png`, `10-commands-403.png` |
| 10. API and feed forced to HTTP 403 | Launched Updater with both `VOTUSTEL_UPDATER_RELEASES_URL` and `VOTUSTEL_UPDATER_ATOM_URL` set to `https://httpbin.org/status/403`; clicked **Check for updates** | `You are up to date`; `Answer from VOTUSTEL update manifest.` | `09-fallback-manifest-api-feed403.png`, `10-commands-403.png` |

The fallback manifest used in step 10 is the Freebuff Sites preview manifest:

- URL: `https://votustel-updater-manifest-syg93f-preview.freebuff.site/manifest.json`
- `version`: `1.0.2`; `tag_name`: `v1.0.2`; `asset_name`: `votustel-desktop_1.0.2_all.deb`
- `size`: `2359996`; `sha256`: `d6ea43a8ab5e2376e592633ef951965c0cead66e369f9a36680867496f53c287`
- Mirror: `https://votustel-updater-manifest-syg93f-preview.freebuff.site/votustel-desktop_1.0.2_all.deb` — downloaded over HTTPS, 2,359,996 bytes, SHA-256 `d6ea43a8…f53c287`, matches the release asset and manifest.
- The manifest release notes include the simulated-features note, licences, the Vodafone/Optus/Telstra-only disclaimer and the updated install-command wording (`does not use --no-remove`). The production environment of the Sites project remains unpublished pending Ohe's approval; the preview URL is live.
- Snapshot: `build/vm/102-evidence/live-manifest.json`.

### 8.3 Published release checks

| Item | Value |
| --- | --- |
| GitHub release | `v1.0.2` ("VOTUSTEL Linux 1.0.2"), <https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.0.2> |
| Release asset | `votustel-desktop_1.0.2_all.deb` — 2,359,996 bytes — SHA-256 `d6ea43a8ab5e2376e592633ef951965c0cead66e369f9a36680867496f53c287`; downloaded from GitHub (`releases/download/v1.0.2/…`) and hash checked |
| Standalone updater release | `updater-v1.0.2`, <https://github.com/DDRX7GR/votustel-linux/releases/tag/updater-v1.0.2>; refreshed asset `votustel-updater_1.0.2_all.deb` — 40,026 bytes — SHA-256 `2793c8125efb117a3fb215e27970065f29e73418594110920dcf9cdd5d5b7835`; downloaded from GitHub (`releases/download/updater-v1.0.2/…`) and hash checked |
| Release notes | `build/vm/102-evidence/release-body.md`; includes what changed (including why `--no-remove` is not used), asset sizes/SHA-256, simulated features, licences and the exact Vodafone/Optus/Telstra disclaimer |
| Unchanged releases | v1.0 and v1.0.1 release records, ISOs, desktop/updater 1.0.1 assets and updater-v1.0.0 asset verified unchanged. The standalone updater asset on `updater-v1.0.2` and the `updater-v1.0.2` tag follow the final 1.0.2 source commit; v1.0 and v1.0.1 were not touched. |
| AppStream strict | `appstreamcli validate --no-net --no-color --strict` passes on all 5 metainfo files (rc=0) |
| Python tests | **124 passed** |

The refreshed standalone updater package was not installed separately in a VM;
its updater files are byte-identical to the bundled updater files tested in the
clean 1.0.1 VM (`core.py` `84909573…` in both).

## 9. VOTUSTEL Linux 1.1.0 "Global Roaming" release

VOTUSTEL Linux 1.1.0 "Global Roaming" adds the simulated US Roaming mode (AT&TT) to
Network Status and `votustel-status`, the "Call International Call Centre
(Point Nemo)" easter egg to Support Centre and `votustel-support`, the blanket
disclaimer, the live hostname `votustel-global-roaming`, and the smart
anti-bloat VOTUSTEL Updater. It was built, checked, boot-tested and published
on 27 Dec 2026. The published release is `v1.1.0` ("VOTUSTEL Linux 1.1.0
(Global Roaming)"),
<https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.1.0>, with
`VOTUSTEL-Linux-1.1.0-amd64.iso` (1,670,375,424 bytes, SHA-256
`1a0e3daa3396368f12648675e33a6724cc1a8563fa5f4e25cc9cf9f40af7b727`),
`votustel-desktop_1.1.0_all.deb` (2,384,124 bytes, SHA-256
`78a6a03298cf2c46e6c5e16a0d75d29dcecf05c5a4f91765b4701d22b8a48c21`),
`votustel-updater_1.1.0_all.deb` (56,068 bytes, SHA-256
`7ffeaebf570b0945f6aaf6e02028974531fb780869be543bb931650ce6a6118f`) and
`SHA256SUMS`. The standalone updater package is also on the `updater-v1.1.0`
release. The v1.0, v1.0.1 and v1.0.2 assets were not changed.

| Check | Result |
| --- | --- |
| Python test suite | **191 passed** with `appstreamcli` 1.0.2 on the PATH. Before `appstreamcli` was available the same suite gave 190 passed, 1 failed; that single failure was `tests/test_metainfo.py::test_appstreamcli_validate_passes_for_every_metainfo_file`. New and updated tests cover the roaming state machine (accept, decline, 24-hour cooldown, expiry, reset, config file path under `~/.config/votustel/`), fee alerts, the Point Nemo call screen content and random agent status, the new CLI flags, the README blanket disclaimer and the 1.1.0 version bump. `tests/test_updater_smart.py` covers the 14-day pacing and manual override, immediate read-only Ubuntu security alerts, the ISO age reminder, chassis detection with `--force-laptop` / `--force-desktop`, internal hardware detection and matching driver queue, peripheral Yes/No answers and desktop unchecked-by-default rules, laptop pre-checks and Uncheck Drivers, the pending queue, NetworkManager dispatcher and login autostart early exit, and the SHA-256 check before Install. |
| AppStream strict validation | **Passed**: `appstreamcli validate --no-net --no-color --strict` (appstream 1.0.2) returned rc=0 on all five metainfo files (`config/metainfo/*.xml` and `updater/org.votustel.Updater.metainfo.xml`), with 1 pedantic notice each. |
| ISO build | **Passed** in an Ubuntu 24.04 LTS KVM build VM (4 vCPU, 8 GiB RAM): `sudo scripts/build-iso.sh --resume --no-render` after the mode-0700 tar-transfer fix; finished 10:36 UTC on 27 Dec 2026. Outputs: ISO 1,670,375,424 bytes (under the 2 GiB GitHub limit), 1267 packages in the manifest including `votustel-desktop-kit 1.1.0`, all three 1.1.0 `.deb` files and `SHA256SUMS.debs`; `sha256sum -c` passes. Logs in `build/vm/110-logs.tgz`. Package metadata: `votustel-desktop-kit` 1.1.0, `Provides: votustel-desktop (= 1.1.0), votustel-updater (= 1.1.0)`, `Breaks`/`Replaces: votustel-desktop (<= 1.0.2), votustel-updater (<= 1.0.2)`; standalone `votustel-updater` 1.1.0. |
| ISO content checks | **Passed** (`build/verify-iso.py`, log `build/iso-check.log`): PVD Volume Id `VOTUSTEL 1.1.0 amd64`, App Id `VOTUSTEL LINUX 1.1.0 GLOBAL ROAMING AMD64`, El Torito + GPT boot record; `.disk/info`, `README` and `grub.cfg` (1.1.0 "Global Roaming" entries, UEFI entries); squashfs `/etc/os-release`, `/etc/lsb-release`, `/etc/issue`, `/etc/hosts`, `/etc/casper.conf`, `/etc/votustel-release`, `/etc/votustel/release`, `/etc/hostname`; GRUB theme, Plymouth theme "VOTUSTEL Global Roaming", GDM theme resource; installed `votustel_core.identity` 1.1.0 "Global Roaming"; all five metainfo files; evaluated `identity.DISCLAIMER` ("not affiliated", real providers Vodafone, Optus and Telstra only, AT&TT/AT&T parody note). Installed `votustel_updater` modules import cleanly; `install_command()` returns `[/usr/bin/pkexec, /usr/bin/apt-get, install, -y, --no-install-recommends, <local .deb>]` with no upgrade flag; Ubuntu security updates are warning-only (`apt-check` is linked to `/bin/true` in the image); the CLI options `--force-laptop`, `--force-desktop` and `--resume-pending` are present. |
| BIOS live boot (QEMU/KVM) | **Passed**: VOTUSTEL GRUB theme menu (1.1.0 "Global Roaming" entries); GNOME live desktop as `votustel`; the live session script reported hostname `votustel-global-roaming`, `os-release` `PRETTY_NAME="VOTUSTEL Linux 1.1.0 \"Global Roaming\""`, `/etc/votustel-release` VERSION 1.1.0 / CODENAME "Global Roaming" / BUILD_DATE 2026-12-27, `dpkg-query`: `votustel-desktop-kit 1.1.0`, `gdm3` and `NetworkManager` active, `apt-check` -> `/bin/true`, resume helper/autostart/dispatcher files present, `drivers.py`/`app.py`/`core.py` installed, and `votustel-updater --help` showing the three new flags. The VOTUSTEL Updater window opened from GNOME search: "Installed VOTUSTEL version 1.1.0", "You are up to date" (GitHub releases API), "Chassis mode Desktop (Anti-Bloat Mode)", the **Uncheck Drivers** button and the driver queue for the real QEMU hardware. Screenshots in `build/vm/110-evidence/01..11-*.png`. |
| UEFI boot (OVMF, Secure Boot disabled) | **Passed**: TianoCore firmware booted the DVD-ROM, the VOTUSTEL GRUB theme menu appeared, then the GNOME live desktop. Screenshots in `build/vm/110-evidence/20..24-uefi-*.png`. Secure Boot enforcement was not tested. |
| Real network, permissions and desktop | **Not touched by design**: the roaming store writes only the local user config file `~/.config/votustel/roaming.json` (atomic replace) and `roaming.py` imports only standard-library modules. `tests/test_roaming.py` checks that the module has no subprocess, socket, NetworkManager or privilege calls. Point Nemo only builds local text; nothing is dialled. |
| Manual CLI smoke checks | **Passed** in the cloud workspace: `votustel-status` default/`--roaming-status`/`--us-roaming`/`--us-roaming --accept-tariffs`/`--us-roaming --decline-tariffs` (with cooldown block)/`--reset-roaming`, plus JSON output, and `votustel-support --call-point-nemo` text and JSON. |
| Syntax check | **Passed**: `python3 -m compileall -q apps updater/votustel_updater scripts`. |
| GUI interactions (US Roaming card, tariff dialog, fee alert banner, reset button; Support Centre Point Nemo call window) | **Not run in the live VM**: the apps are installed and compiled (the Updater window was opened); the US Roaming and Point Nemo GUI interactions were not clicked through in the live session. The core logic is covered by tests; manual checks are listed below. |
| Smart Updater flows not clicked in the live VM (Check for updates click, ISO age banner, driver Yes/No answers, queued update resume after login/reconnect, install flow) | **Not run**: the Updater window opened and showed installed 1.1.0, the Ubuntu security warning line, Desktop (Anti-Bloat Mode) and the driver queue card. Real GNOME login autostart, NetworkManager dispatcher execution with display environment, and a real queued-update install were not exercised. `tests/test_updater_smart.py` checks the scripts' shell logic and the core state machine; `tests/test_updater.py` covers the source fallbacks and the SHA-256 check. |
| Installer flow | **Not run on 1.1.0**: the Calamares install-to-disk flow was verified on the 1.0.1 ISO and not re-run on this ISO; a 1.0.2 -> 1.1.0 in-place update was not run either. |
| Release publication | **Published**: `v1.1.0` with ISO, desktop `.deb`, updater `.deb` and `SHA256SUMS`; `updater-v1.1.0` with the updater `.deb`; updater release feed (manifest site) updated to 1.1.0 with the new desktop `.deb` SHA-256. |

Manual desktop checks still needed:

- Open **Network Status** and confirm **US Roaming** is off by default and the
  card is clearly labelled `(Simulated)`.
- Turn **US Roaming** on: confirm the `(Simulated)` tariff dialog shows header
  `US Roaming: America's Terrible & Trusted Telco (AT&TT)` and body
  `Signal: 1 Bar (5G E-ish) | Roaming Tariff: 400% Extra Data Tax. Accept tariffs to continue roaming?`
  with **Accept Tariffs** and **Decline Tariffs** buttons. Closing the dialog
  without a choice must leave US Roaming off.
- Press **Accept Tariffs**: confirm the simulated carrier becomes
  `AT&TT (US Roaming)` (labelled simulated). Wait for a random **Surprise
  Roaming Fee** banner (about 15–45 seconds while roaming; it may be skipped
  by the random chance) and confirm **Dismiss** hides it without any sound or
  desktop interruption.
- Press **Decline Tariffs** (after reset if needed): confirm the message
  `Deported from US Roaming — Returning to VOTUSTEL (No Signal) for 24 hours`,
  the carrier becomes `VOTUSTEL (No Signal)`, and turning US Roaming on again
  during the cooldown shows the cooldown refusal instead of the tariff dialog.
- Press **Reset US Roaming (Simulated)**: confirm the cooldown clears at once,
  the carrier returns to the default simulated state, and the tariff dialog
  appears again when US Roaming is turned on.
- Open **Support Centre** and press **Call International Call Centre (Point
  Nemo)**: confirm the `(Simulated)` call window shows
  `Routing via submarine cable to Point Nemo (2,688 km from nearest land)...`,
  `Ping: 99,999 ms (Deep Sea Buoy Relay) | Signal: 0.0001 Bars`,
  `Estimated Wait Time: 47 days, 12 hours — Your call is very important to us.`,
  a random agent status line, then (after a short delay)
  `Call Dropped (Error: Whale Interference)` with a **Hang Up / Close** button
  that closes the window. Confirm nothing dials and the rest of the desktop
  stays usable while the window is open.
- While US Roaming is on and while the Point Nemo window is open, confirm
  screen lock, logout/login, the app launcher and other desktop functions work
  normally.
- Smart Updater checks on a real desktop:
  - Open **VOTUSTEL Updater**. Confirm the Ubuntu security check runs
    immediately and shows a warning banner only when critical patches are
    available; confirm no Ubuntu package is ever installed by the updater.
  - Set `last_check` in `~/.config/votustel/updater.json` to "now" and
    reopen: confirm the routine VOTUSTEL check is skipped. Click **Check for
    updates**: confirm it checks immediately.
  - With a build date over 180 days in `/etc/votustel-release`, confirm the
    soft ISO age banner appears, **Dismiss** hides it, and nothing is blocked.
  - Run `votustel-updater --force-desktop` and `--force-laptop`: confirm the
    toolbar mode switcher shows **Desktop (Anti-Bloat Mode)** / **Laptop
    (Mobility Mode)**, desktop peripheral entries are unchecked, laptop
    entries are pre-checked, **Uncheck Drivers** clears them all, and a Yes / No
    answer is saved in `updater.json` and restored after reopening.
  - Check that real internal hardware appears in the driver queue and absent
    hardware never adds an entry.
  - Queue an update (found update or drop the network mid-download), close the
    window, and confirm `~/.config/votustel/pending_update.json` exists.
    Reconnect or log in again: confirm `votustel-updater` opens with
    `Signal restored — resuming queued update`, verifies the `.deb` SHA-256
    and enables **Install update**; confirm **Dismiss** or a finished install
    removes `pending_update.json`. Confirm neither the login helper nor the
    NetworkManager hook stays running when nothing is pending (for example
    `systemctl --user list-units` / `ps` shows no updater helper process).
  - To test the dispatcher by hand: create a pending file and run
    `sudo /etc/NetworkManager/dispatcher.d/90-votustel-updater-resume wlan0 up`
    from a graphical session; confirm the window opens for the logged-in
    user. Run it with no pending file and confirm it exits at once.

## 10. Known limits and untested items

- **Secure Boot**: the ISO carries Ubuntu's signed shim and GRUB; non-Secure-
  Boot UEFI boot was verified on the 1.0 boot chain and on 1.1.0 (section 9).
  Secure Boot acceptance is not verified.
- **Real hardware**: Wi-Fi, Bluetooth, audio, suspend/resume, printers, dual
  boot, and writing the ISO to a USB stick were not tested in this VM.
- **Persistent live**: the `casper-rw` menu entry was not tested.
- **Plymouth splash**: packaged in the image/initramfs; the GRUB splash and
  boot were captured on 1.1.0, but the graphical splash itself was not
  visually captured (the QEMU screen showed a black box during the splash).
- **Optional `--with-dev-cyber` ISO** and dev-cyber install script were not
  run; the preview `.deb` files are tested locally.
- **VirtualBox** was not tested; only QEMU/KVM with `-vga std` was used.
- **Updater 1.0.2 UI**: the GTK window was opened in a clean 1.0.1 VM in
  section 8 and showed installed 1.0.2, the real GitHub API up-to-date result,
  the Atom feed fallback and the manifest fallback. The calm all-sources-failed
  message is covered by `tests/test_updater.py`; the all-three-sources-failed
  case was not separately clicked through in the GTK window. The refreshed
  standalone updater package was not installed separately; its files are
  byte-identical to the bundled updater tested in the VM.
- **Network Status, Support Centre and Speed Test windows** were not re-opened
  in the 1.0.1 VMs; their desktop entries, icons and search results were
  checked.
- **1.1.0 GUI features**: the Updater window was opened in the 1.1.0 live VM
  (section 9) and showed installed 1.1.0, Desktop (Anti-Bloat Mode), the
  driver queue and **You are up to date**. The US Roaming card, tariff dialog,
  fee alert banner, reset button, the Point Nemo call window, the ISO age
  banner, driver Yes/No answers and the queued-update resume/install flow
  were not clicked through in the live session. Their core logic is covered
  by tests; see the manual desktop checklist in section 9.
- **Smart Updater real desktop behaviour**: the NetworkManager dispatcher
  hook, login autostart entry and a real queued-update install were not
  exercised in the live VM. Real hardware detection (`lspci` / `/sys/bus` /
  `hostnamectl` / DMI beyond QEMU's virtual hardware) and a real `apt-check`
  security output still need a real hardware check. The one-shot scripts
  themselves were run in the cloud workspace with temporary pending files and
  test overrides; the driver card was seen in the live VM.
- **AppStream strict validation for 1.1.0** passed with `appstreamcli` 1.0.2
  on all five metainfo files (section 9).
- **1.1.0 installer flow**: the 1.1.0 ISO was booted live (BIOS and UEFI),
  but the Calamares install-to-disk flow and a 1.0.2 -> 1.1.0 in-place
  updater install were not run on this build.
- **Checksums are integrity only**: `iso/*.sha256` and `iso/SHA256SUMS.debs`
  are not signatures.

## 11. Reproducing these checks

```bash
# Python test suite (no root; needs appstreamcli for the metadata test)
sudo apt-get install appstream
python3 -m venv .venv
. .venv/bin/activate
pip install pytest
python -m pytest -q tests

# Validate metainfo files strictly (needs appstreamcli)
appstreamcli validate --no-net --no-color --strict config/metainfo/*.xml updater/org.votustel.Updater.metainfo.xml

# Build packages only (no root)
scripts/build-deb.sh --no-render

# Full build (Ubuntu 24.04 host with root and build tools)
sudo apt-get install -y debootstrap squashfs-tools xorriso dosfstools mtools \
    rsync dpkg-dev ubuntu-keyring libglib2.0-bin libglib2.0-dev-bin appstream
sudo scripts/build-iso.sh --no-render

# Verify and boot the 1.1.0 release ISO
cd iso && sha256sum -c VOTUSTEL-Linux-1.1.0-amd64.iso.sha256
qemu-system-x86_64 -enable-kvm -m 4096 -smp 2 -boot d \
    -cdrom VOTUSTEL-Linux-1.1.0-amd64.iso
```
