# iso/ — build outputs

This directory is the output location for build artifacts. Generated binaries
are ignored by Git (see `.gitignore`), so a fresh checkout of this repository
does **not** contain an ISO.

## Current release: 1.1.0 "Global Roaming"

VOTUSTEL Linux 1.1.0 "Global Roaming" is the current release (feature update:
the simulated US Roaming mode (AT&TT), the Support Centre Point Nemo easter
egg, the blanket disclaimer, live hostname `votustel-global-roaming` and the
smart anti-bloat VOTUSTEL Updater). A fresh build produces
`VOTUSTEL-Linux-1.1.0-amd64.iso`, `votustel-desktop_1.1.0_all.deb`,
`votustel-dev-cyber_1.1.0_all.deb` and `votustel-updater_1.1.0_all.deb`.
Download the published files from the
[VOTUSTEL Linux 1.1.0 download section](../README.md#download-110-global-roaming)
or the [v1.1.0 release page](https://github.com/DDRX7GR/votustel-linux/releases/tag/v1.1.0).

## Files produced by a 1.1.0 build

| File | Produced by | Notes |
| --- | --- | --- |
| `VOTUSTEL-Linux-1.1.0-amd64.iso` | `sudo scripts/build-iso.sh` | Hybrid BIOS/UEFI live + installer ISO (amd64, Ubuntu 24.04 LTS base). |
| `VOTUSTEL-Linux-1.1.0-amd64.iso.sha256` | `sudo scripts/build-iso.sh` | SHA-256 checksum line for `sha256sum -c`. |
| `VOTUSTEL-Linux-1.1.0-amd64.manifest` | `sudo scripts/build-iso.sh` | `dpkg-query` package manifest from the image. |
| `votustel-desktop_1.1.0_all.deb` | `scripts/build-deb.sh` | Desktop package (dpkg name `votustel-desktop-kit` 1.1.0): apps, CLI, theme, artwork and the VOTUSTEL Updater 1.1.0. |
| `votustel-dev-cyber_1.1.0_all.deb` | `scripts/build-deb.sh` | Optional dev/cyber metapackage (not installed by default, not uploaded). |
| `votustel-updater_1.1.0_all.deb` | `scripts/build-deb.sh` | Standalone manual VOTUSTEL Updater 1.1.0 package. |
| `SHA256SUMS.debs` | `scripts/build-deb.sh` | SHA-256 lines for all three `.deb` files. |

`--updater-only` builds only the updater package and also writes
`votustel-updater_<version>_all.deb.sha256`.

## Status of this build (1.1.0 "Global Roaming")

The final 1.1.0 outputs in this directory are:

- [VOTUSTEL-Linux-1.1.0-amd64.iso](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/VOTUSTEL-Linux-1.1.0-amd64.iso)
  — **1,670,375,424 bytes**, SHA-256
  `1a0e3daa3396368f12648675e33a6724cc1a8563fa5f4e25cc9cf9f40af7b727`
- `VOTUSTEL-Linux-1.1.0-amd64.iso.sha256` — `sha256sum -c` passes
- `VOTUSTEL-Linux-1.1.0-amd64.manifest` — 1267 packages, including
  `votustel-desktop-kit 1.1.0`
- [votustel-desktop_1.1.0_all.deb](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/votustel-desktop_1.1.0_all.deb)
  — **2,384,124 bytes**, SHA-256
  `78a6a03298cf2c46e6c5e16a0d75d29dcecf05c5a4f91765b4701d22b8a48c21`
- [votustel-updater_1.1.0_all.deb](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/votustel-updater_1.1.0_all.deb)
  — **56,068 bytes**, SHA-256
  `7ffeaebf570b0945f6aaf6e02028974531fb780869be543bb931650ce6a6118f`
- `votustel-dev-cyber_1.1.0_all.deb` — **2,618 bytes**, SHA-256
  `447434fbeefb8937a28f194ff409649c51e4a994ce3e147dd83adb25c9eab366`
- `SHA256SUMS.debs` — `sha256sum -c` passes for all three `.deb` files

The full build ran in an Ubuntu 24.04 LTS KVM build VM (4 vCPU, 8 GiB RAM).
The first run stopped at the VOTUSTEL package stage because the tar transfer
kept mode 0700 on repository directories; after fixing the source tree modes
the build resumed with `sudo scripts/build-iso.sh --resume --no-render` and
finished at 10:36 UTC on 27 Dec 2026. The build logs are in
`build/vm/110-logs.tgz`. The ISO passed host-side content checks
(`build/verify-iso.py`, log `build/iso-check.log`) and a QEMU/KVM boot check:
BIOS boot to the GNOME live desktop, 1.1.0 packages, Updater window opened
showing 1.1.0, and UEFI boot with OVMF (Secure Boot disabled) to GRUB and the
live desktop. Evidence is in `build/vm/110-evidence/`; see
[docs/TESTING.md](../docs/TESTING.md).

The three `.deb` files are separate, unsigned packages built by
`scripts/build-deb.sh` from the same source; they are not needed to boot or
install the ISO. The published 1.1.0 release assets are the
[VOTUSTEL-Linux-1.1.0-amd64.iso](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/VOTUSTEL-Linux-1.1.0-amd64.iso),
[votustel-desktop_1.1.0_all.deb](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/votustel-desktop_1.1.0_all.deb),
[votustel-updater_1.1.0_all.deb](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/votustel-updater_1.1.0_all.deb)
(also in the [updater-v1.1.0 release](https://github.com/DDRX7GR/votustel-linux/releases/tag/updater-v1.1.0))
and a [SHA256SUMS](https://github.com/DDRX7GR/votustel-linux/releases/download/v1.1.0/SHA256SUMS)
file listing those three files.

Do not commit ISO or `.deb` binaries to this repository.

## Earlier build status (1.0.1 "kit")

The final 1.0.1 outputs were:

- `VOTUSTEL-Linux-1.0.1-amd64.iso` — **1,670,961,152 bytes**, SHA-256
  `eb39c05f7bafefef0739f6b6d87d01850ed70f74c9361a71771d8e809954945a`
- `VOTUSTEL-Linux-1.0.1-amd64.iso.sha256` — `sha256sum -c` passes
- `VOTUSTEL-Linux-1.0.1-amd64.manifest` — 1268 packages, including
  `votustel-desktop 1.0.1` and `votustel-updater 1.0.1`
- `votustel-desktop_1.0.1_all.deb` — **2,331,392 bytes**, SHA-256
  `2a0a1a93b2eac6035548f56dfe5b9d96b2772054a2d79cfeac17ec057026d9f3`
- `votustel-updater_1.0.1_all.deb` — **35,234 bytes**, SHA-256
  `56778b37b65f0d07477d3ef90a1e617c2d8718d844229c5926c142ccc38b4600`
- `votustel-dev-cyber_1.0.1_all.deb` — **2,618 bytes**, SHA-256
  `e208387a4bfa47cb6a8fe1bf6ee16bdf707ebde0e4a69d7ff1027c7911fddcd4`
- `SHA256SUMS.debs` — `sha256sum -c` passes for all three `.deb` files

The full 1.0.1 build ran in an Ubuntu 24.04 KVM build VM (4 vCPU, 4 GiB RAM)
and finished at 04:47 UTC on 26 Dec 2026. The build logs are in
`build/vm/101-logs.tgz`. The 1.0.1 ISO was tested in QEMU/KVM: BIOS boot,
GNOME live desktop, bundled Updater ("You are up to date"), Quick Fix (real
details, Refresh and network restart), installer dock click opening Calamares,
a full erase-disk install to a 25 GiB virtual disk, reboot to the installed
system, installed Updater/Quick Fix checks (including the administrator password
prompt for Quick Fix network restart), and AppStream validation of all five
installed metainfo files with `appstreamcli validate --strict`. Evidence is in
`build/vm/101-evidence/`; see [docs/TESTING.md](../docs/TESTING.md). The 1.0.1
assets are published and unchanged.

The older `VOTUSTEL-Linux-1.0-amd64.iso` and 1.0.0 `.deb` files may still be
present locally but are not part of the 1.0.1 or 1.1.0 releases.

## Verifying a build

```bash
cd iso
sha256sum -c VOTUSTEL-Linux-1.1.0-amd64.iso.sha256
sha256sum -c SHA256SUMS.debs
file VOTUSTEL-Linux-1.1.0-amd64.iso             # should report ISO 9660 + bootable
```

`file` and a successful `xorriso` run are not a substitute for booting the
image in a VM. See [docs/TESTING.md](../docs/TESTING.md).
