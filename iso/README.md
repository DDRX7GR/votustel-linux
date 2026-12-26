# iso/ — build outputs

This directory is the output location for build artifacts. Generated binaries
are ignored by Git (see `.gitignore`), so a fresh checkout of this repository
does **not** contain an ISO.

## Expected files after a 1.0.1 build

| File | Produced by | Notes |
| --- | --- | --- |
| `VOTUSTEL-Linux-1.0.1-amd64.iso` | `sudo scripts/build-iso.sh` | Hybrid BIOS/UEFI live + installer ISO (amd64). |
| `VOTUSTEL-Linux-1.0.1-amd64.iso.sha256` | `sudo scripts/build-iso.sh` | SHA-256 checksum line for `sha256sum -c`. |
| `VOTUSTEL-Linux-1.0.1-amd64.manifest` | `sudo scripts/build-iso.sh` | `dpkg-query` package manifest from the image. |
| `votustel-desktop_1.0.1_all.deb` | `scripts/build-deb.sh` | Preview package: apps + CLI + theme + artwork; no `/etc`, boot or GDM changes. |
| `votustel-dev-cyber_1.0.1_all.deb` | `scripts/build-deb.sh` | Optional dev/cyber metapackage (not installed by default). |
| `votustel-updater_1.0.1_all.deb` | `scripts/build-deb.sh` | Companion package: manual VOTUSTEL Updater app (also in the ISO live session and installed system). |
| `SHA256SUMS.debs` | `scripts/build-deb.sh` | SHA-256 lines for all three `.deb` files. |

`--updater-only` builds only the updater package and also writes
`votustel-updater_<version>_all.deb.sha256`.

## Status of this build (1.0.1 "kit")

The final 1.0.1 outputs in this directory are:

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

The full build ran in an Ubuntu 24.04 KVM build VM (4 vCPU, 4 GiB RAM) and
finished at 04:47 UTC on 26 Dec 2026. The build logs are in
`build/vm/101-logs.tgz`. The 1.0.1 ISO was tested in QEMU/KVM: BIOS boot,
GNOME live desktop, bundled Updater ("You are up to date"), Quick Fix (real
details, Refresh and network restart), installer dock click opening Calamares,
a full erase-disk install to a 25 GiB virtual disk, reboot to the installed
system, installed Updater/Quick Fix checks (including the administrator password
prompt for Quick Fix network restart), and AppStream validation of all five
installed metainfo files with `appstreamcli validate --strict`. Evidence is in
`build/vm/101-evidence/`; see [docs/TESTING.md](../docs/TESTING.md).

The three `.deb` files are separate, unsigned preview packages built by
`scripts/build-deb.sh` from the same source; they are not needed to boot or
install the ISO. The older `VOTUSTEL-Linux-1.0-amd64.iso` and 1.0.0 `.deb`
files may still be present locally but are not part of the 1.0.1 release.

Do not commit ISO or `.deb` binaries to this repository.

## Verifying a build

```bash
cd iso
sha256sum -c VOTUSTEL-Linux-1.0.1-amd64.iso.sha256
sha256sum -c SHA256SUMS.debs
xz -t VOTUSTEL-Linux-1.0.1-amd64.iso            # optional: test the archive
file VOTUSTEL-Linux-1.0.1-amd64.iso             # should report ISO 9660 + bootable
```

`file` and a successful `xorriso` run are not a substitute for booting the
image in a VM. See [docs/TESTING.md](../docs/TESTING.md).
