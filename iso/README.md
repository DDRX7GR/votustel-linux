# iso/ — build outputs

This directory is the output location for build artifacts. Generated binaries
are ignored by Git (see `.gitignore`), so a fresh checkout of this repository
does **not** contain an ISO.

## Expected files after a build

| File | Produced by | Notes |
| --- | --- | --- |
| `VOTUSTEL-Linux-1.0-amd64.iso` | `sudo scripts/build-iso.sh` | Hybrid BIOS/UEFI live + installer ISO (amd64). |
| `VOTUSTEL-Linux-1.0-amd64.iso.sha256` | `sudo scripts/build-iso.sh` | SHA-256 checksum line for `sha256sum -c`. |
| `VOTUSTEL-Linux-1.0-amd64.manifest` | `sudo scripts/build-iso.sh` | `dpkg-query` package manifest from the image. |
| `votustel-desktop_1.0.0_all.deb` | `scripts/build-deb.sh` | Preview package: apps + CLI + theme + artwork; no `/etc`, boot or GDM changes. |
| `votustel-dev-cyber_1.0.0_all.deb` | `scripts/build-deb.sh` | Optional dev/cyber metapackage (not installed by default). |
| `votustel-updater_1.0.0_all.deb` | `scripts/build-deb.sh` | Separate companion package: manual VOTUSTEL Updater app. |
| `votustel-updater_1.0.0_all.deb.sha256` | `scripts/build-deb.sh` | SHA-256 line for the updater `.deb`. |
| `SHA256SUMS.debs` | `scripts/build-deb.sh` | SHA-256 lines for all three `.deb` files. |

## Status of this checkout

The ISO in this directory was built and tested:

- `VOTUSTEL-Linux-1.0-amd64.iso` — **1,670,340,608 bytes**, SHA-256
  `7aec2ff8e592eac44d1d797308f658a307d96c73596f5f9c5777a0d370e74447`
- `VOTUSTEL-Linux-1.0-amd64.iso.sha256` — `sha256sum -c` passes
- `VOTUSTEL-Linux-1.0-amd64.manifest` — 1266 packages

A clean `scripts/build-iso.sh --no-render` run in an Ubuntu 24.04 KVM build
VM finished at 22:10 UTC on 25 Dec 2026. Follow-up live and installed tests
found branding defects (dock Show Apps icon, GDM greeter background/logo and
compiled dconf data, Ubuntu release-upgrade prompt); after fixing them the
squashfs and ISO were repacked from that build at 00:26 UTC on 26 Dec 2026.
The final ISO was tested in QEMU/KVM: BIOS boot, GNOME live desktop,
VOTUSTEL apps and branding, DNS/HTTPS, Calamares launch without a password,
Calamares install to a virtual disk and reboot to the installed system with
persistent VOTUSTEL branding. Secure Boot enforcement, real hardware,
persistent live and VirtualBox were not verified; see
[docs/TESTING.md](../docs/TESTING.md).

The three preview `.deb` files are separate, unsigned preview packages built
by `scripts/build-deb.sh`; they are not needed to boot or install the ISO.

Do not commit ISO or `.deb` binaries to this repository.

## Verifying a build

```bash
cd iso
sha256sum -c VOTUSTEL-Linux-1.0-amd64.iso.sha256
sha256sum -c SHA256SUMS.debs
sha256sum -c votustel-updater_1.0.0_all.deb.sha256
xz -t VOTUSTEL-Linux-1.0-amd64.iso            # optional: test the archive
file VOTUSTEL-Linux-1.0-amd64.iso             # should report ISO 9660 + bootable
```

`file` and a successful `xorriso` run are not a substitute for booting the
image in a VM. See [docs/TESTING.md](../docs/TESTING.md).
