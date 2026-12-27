# Building VOTUSTEL Linux

This document explains how to produce the live/installer ISO and the preview
`.deb` packages from a fresh checkout, what the build does at each stage, and
what the original cloud build environment could and could not test.

## 1. Prerequisites

### Host system for a full ISO build

Use Ubuntu 24.04 LTS (or a close Debian/Ubuntu derivative) on amd64 with:

- root access (the build needs `chroot`, bind mounts and `debootstrap`);
- network access to the Ubuntu archive (and a configured DNS/resolver);
- about **12 GiB free disk** under the repository (a full build keeps the
  chroot, squashfs and ISO at the same time; the script requires at least
  ~12 GiB available and refuses to start otherwise);
- 4 GiB RAM or more, 2+ CPUs recommended;
- the host tools:

```bash
sudo apt-get update
sudo apt-get install -y debootstrap squashfs-tools xorriso dosfstools mtools \
    rsync dpkg-dev ubuntu-keyring libglib2.0-bin libglib2.0-dev-bin nodejs npm
```

`nodejs`/`npm` are only needed to re-render the PNGs from SVGs. The generated
PNGs are committed, so a build with `--no-render` does not need Node.

Host tools and why:

| Tool | Used for |
| --- | --- |
| `debootstrap` + `ubuntu-keyring` | Bootstrap an Ubuntu 24.04 (noble) `minbase` root from the signed archive. |
| `mount`, `chroot` | Enter the build root to install packages, build initramfs and GRUB's El Torito image. |
| `mksquashfs` (`squashfs-tools`) | Build `casper/filesystem.squashfs` (xz, 1 MiB blocks, fixed timestamps). |
| `mkfs.fat` (`dosfstools`), `mcopy` (`mtools`) | Create the FAT EFI System Partition image and copy shim/GRUB into it. |
| `xorriso` | Create the hybrid ISO with BIOS El Torito, appended GPT ESP and Joliet/Rock Ridge data. |
| `dpkg-deb` (`dpkg`/`dpkg-dev`) | Build the preview and optional metapackage `.deb` files. |
| `gresource`, `glib-compile-resources` (`libglib2.0-bin`, `libglib2.0-dev-bin`) | Extract Yaru's greeter resource and compile the VOTUSTEL `gdm-theme.gresource` in `scripts/brand-gdm-theme.sh`. |
| `rsync` | Listed as a general build utility; the ISO stage uses `cp -a`. |

The build also expects `/usr/share/keyrings/ubuntu-archive-keyring.gpg` from
`ubuntu-keyring`. On Debian hosts the keyring path or package name can differ;
use an Ubuntu 24.04 host/container for the least surprises.

### No-root checks

`scripts/build-iso.sh --prepare` (and `scripts/build-deb.sh`) need no root and
no Ubuntu build tools. They only need Python 3 (with `pytest` and `appstreamcli` from the
`appstream` package for the tests), `dpkg-deb`, and optionally Node + npm for
asset rendering.

### Defaults and environment variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `VOTUSTEL_UBUNTU_MIRROR` | `http://archive.ubuntu.com/ubuntu` | Base archive for `debootstrap` and `sources.list` (`noble`, `noble-updates`). |
| `VOTUSTEL_UBUNTU_SECURITY_MIRROR` | `http://security.ubuntu.com/ubuntu` | Security pocket mirror (`noble-security`). |
| `SOURCE_DATE_EPOCH` | `1767225600` (2026-01-01T00:00:00Z) | Timestamp passed to `mksquashfs` for reproducible filesystem metadata. |

For a faster Australian build you can point `VOTUSTEL_UBUNTU_MIRROR` at a
local mirror. Make sure the mirror also carries `noble-updates`.

## 2. Build steps

### Step A — render original artwork (optional if PNGs are current)

```bash
npm install --no-audit --no-fund
scripts/render-assets.sh
```

`scripts/make_brand_svgs.py` writes the original SVG sources in `branding/`.
`scripts/render-assets.mjs` uses `@resvg/resvg-js` to render the 29 PNGs in
`branding/generated/` (logos at several sizes, three wallpapers, GRUB
background, Calamares art, GDM logo, Plymouth watermark and 12 spinner
frames, plus the light/dark VOTUSTEL lockups that replace Ubuntu's GNOME
About pixmaps). The SVG sources and generated PNGs are both committed, so you
can skip this step with `--no-render` unless you changed artwork.

### Step B — prepare (no root)

```bash
scripts/build-iso.sh --prepare
# or
make prepare
```

This runs the renderer (unless `--no-render`), assembles the complete live
overlay into `build/overlay/` via `scripts/assemble-overlay.sh`, and
syntax-checks Python sources with `compileall`. It is the quickest way to check
that the repository is consistent before a long root build.

### Step C — full ISO build (root)

```bash
sudo scripts/build-iso.sh
# optional development/cybersecurity tools included in the image:
sudo scripts/build-iso.sh --with-dev-cyber
```

The script refuses to run as non-root, checks host tools, keyring, free disk
space and free space under the repository, then executes these stages:

| Stage | What happens |
| --- | --- |
| 0 | Render SVG → PNG assets (skipped with `--no-render`). |
| 1–2 | Assemble the live overlay into `build/overlay/` (apps, CLI, branding, themes, icons, start page, pixmaps, `/etc` files, Calamares, Plymouth, GRUB theme). |
| 3 | `debootstrap --arch=amd64 --variant=minbase --components=main,universe noble` into `build/chroot/`. Writes `sources.list` for noble, noble-updates and noble-security, a `policy-rc.d` returning 101 (so maintainer scripts do not start services), and copies the host resolver. |
| 4–5 | Recursively bind-mounts `/dev` and `/sys` and bind-mounts `/proc` into the chroot (the `--rbind` form also works in an unprivileged user namespace); runs `apt-get update`; installs the packages from `00-base`, `10-desktop`, `20-hardware`, `30-live-installer` (plus `90-dev-cyber` with `--with-dev-cyber`) using `--no-install-recommends`. Snap-dependent recommendations are deliberately avoided, keeping the image leaner. |
| 5b | Runs `scripts/build-deb.sh --no-render`, then installs `votustel-desktop_1.1.0_all.deb` (dpkg package `votustel-desktop-kit` 1.1.0, which includes the VOTUSTEL Updater 1.1.0) in the chroot with `apt-get install`. The separate `votustel-updater` deb is not installed. This puts Quick Fix and the updater in the live squashfs and therefore in the installed target. With `--with-dev-cyber`, stage 5c also builds and installs the `votustel-dev-cyber` metapackage. |
| 6 | Copies the overlay into the chroot, runs `scripts/brand-gdm-theme.sh` on the chroot (builds `/usr/share/votustel/branding/gdm-theme.gresource` from Yaru's compiled greeter theme with the VOTUSTEL wallpaper and embeds `gdm-background.png`, then selects it as the `gdm-theme.gresource` alternative), and runs `scripts/chroot-setup.sh` inside it: locale `en_AU.UTF-8`, timezone `Australia/Sydney`, enables NetworkManager/GDM/Bluetooth/CUPS, fixes ownership of staged theme/icon/desktop files, copies Yaru-dark's `gtk.gresource` into `Votustel-Dark`, renames the Ubuntu GNOME session names to VOTUSTEL Linux (filenames and `DesktopNames` stay for compatibility), hides the upstream Calamares launcher, refreshes desktop/icon/font/MIME caches, compiles the dconf system databases, selects the VOTUSTEL Plymouth theme with `update-alternatives`, builds `/tmp/votustel-eltorito.img` with `grub-mkimage --format i386-pc-eltorito`, regenerates the initramfs for every kernel (picking up the casper hook and `/etc/casper.conf`), resets `machine-id` and random seeds, removes `policy-rc.d`, and cleans APT caches. |
| 7 | Copies the El Torito image, hybrid MBR image, kernel/initrd, package manifest, GRUB modules, `unicode.pf2` font, GRUB theme, ISO GRUB configs, `.disk/info` and `README` into `build/iso-root/`. Unmounts the chroot bind mounts, cleans `/tmp`, `/var/tmp`, `/etc/resolv.conf`, then runs `mksquashfs` with fixed timestamps and writes `filesystem.size`. |
| 8 | Builds `build/work/efi.img` (FAT) containing `EFI/BOOT/BOOTX64.EFI` (shim), `mmx64.efi` and `grubx64.efi` (`gcdx64.efi.signed`, the CD variant), then calls `xorriso -as mkisofs` with BIOS El Torito and the appended GPT ESP. Writes the ISO and its `.sha256`. |

Build logs are written to `build/logs/` (`debootstrap.log`, `apt-update.log`,
`apt-install.log`, `chroot-setup.log`, `mksquashfs.log`, `xorriso.log`,
`mkfs-fat.log`, `mcopy.log`). On failure the last lines of the relevant log are
printed and the EXIT trap unmounts any chroot bind mounts that are still
mounted.

### Step D — finish and verify

```bash
ls -lh iso/
cat iso/VOTUSTEL-Linux-1.1.0-amd64.iso.sha256
( cd iso && sha256sum -c VOTUSTEL-Linux-1.1.0-amd64.iso.sha256 )
```

Then test in QEMU or VirtualBox as described in [README.md](README.md). The
script does not claim an ISO is bootable just because xorriso succeeded.

### Other make targets

| Target | Action |
| --- | --- |
| `make render` | Re-render SVGs to PNGs. |
| `make overlay` | Assemble the live overlay only. |
| `make prepare` | `build-iso.sh --prepare`. |
| `make deb` | Build the preview `.deb` packages into `iso/`. |
| `make check-packages` | Validate package lists against the Ubuntu noble archive. |
| `make test` | Run `python3 -m pytest -q tests` (use the venv described below if needed). |
| `make iso` / `make iso-dev` | Full root ISO build (with/without dev/cyber tools). |
| `make clean` | Remove `build/` (built ISO/deb files in `iso/` are kept). |
| `make distclean` | Also remove built ISO/deb/checksum/manifest files from `iso/`. |

## 3. Preview `.deb` packages

`scripts/build-deb.sh` builds three packages with `dpkg-deb --root-owner-group`
(works as an unprivileged user):

- `iso/votustel-desktop_1.1.0_all.deb` — the desktop package containing
  `--package` overlay content: apps under `/usr/lib/votustel/apps`, launchers
  and `/usr/bin` symlinks, original branding, wallpapers, `Votustel-Dark` shell
  theme, icon themes, desktop entries for the four apps (including Quick Fix),
  licence docs, and the VOTUSTEL Updater 1.1.0 files. The file is named
  `votustel-desktop_1.1.0_all.deb`, but its dpkg package name is
  `votustel-desktop-kit` 1.1.0. Updater 1.0.1 installs with
  `apt-get --no-upgrade`, which skips a package already installed under the
  same name. The package has
  `Breaks: votustel-desktop (<= 1.0.2), votustel-updater (<= 1.0.2)`,
  `Replaces: votustel-desktop (<= 1.0.2), votustel-updater (<= 1.0.2)` and
  `Provides: votustel-desktop (= 1.1.0), votustel-updater (= 1.1.0)`, so a
  1.0.1 or 1.0.2 system upgrades the `votustel-desktop-kit` package and the old
  desktop/updater packages are removed in one apt transaction. The package also installs
  `/usr/share/doc/votustel-desktop-kit/{copyright,README.md}`. It does **not**
  ship any `/etc` files, installer desktop entry, GDM config, GRUB config or
  Plymouth theme.
- `iso/votustel-dev-cyber_1.1.0_all.deb` — optional metapackage whose
  `Depends` matches `packages/lists/90-dev-cyber.list` exactly (checked by the
  test suite).
- `iso/votustel-updater_1.1.0_all.deb` — standalone/manual VOTUSTEL Updater
  package (source in `updater/`). Version 1.1.0 keeps the Atom feed and static
  manifest fallback sources (added in 1.0.2), reads the installed version from
  `votustel-desktop-kit` or `votustel-desktop`, installs future updates
  with `pkexec apt-get install -y --no-install-recommends <local .deb>` (no
  `--no-upgrade` or `--no-remove`, so apt can replace older VOTUSTEL packages
  through Breaks/Replaces), and points its release link at v1.1.0. It
  installs the app, launcher, desktop entry, AppStream metadata and icon under
  `/usr/share/applications`, `/usr/bin` and `/usr/share/icons` for all users.
  `scripts/build-iso.sh` installs only `votustel-desktop_1.1.0_all.deb` (which
  already contains the Updater); it does not install the separate updater
  package. The published 1.0.1 ISO still ships updater 1.0.1 and is unchanged.

Use `scripts/build-deb.sh --no-render --updater-only` to build only the
updater package (1.1.0). The 1.0.1 build built all three 1.0.1 packages and
installed the desktop and updater packages in the image; the 1.0.2 patch cycle
built the three 1.0.2 packages without an ISO build. The 1.1.0 build built all
three 1.1.0 packages in the build VM (2,384,124 / 2,618 / 56,068 bytes) and
installed only `votustel-desktop_1.1.0_all.deb` in the image; the separate
updater package is published on `updater-v1.1.0`. Full build and VM checks are
in [docs/TESTING.md](docs/TESTING.md).

## 4. Reproducibility notes

VOTUSTEL aims for repeatable builds and documents what is and is not pinned:

- **Asset rendering** is deterministic: SVG sources plus a pinned
  `@resvg/resvg-js` version (see `package-lock.json`).
- **Squashfs metadata** uses `SOURCE_DATE_EPOCH` (default `1767225600`) for
  `-mkfs-time` and `-all-time`, with `-no-xattrs` and fixed compression
  settings (`-comp xz -b 1M`).
- **Volume metadata** (`-V`, `-A`, `-publisher`) and file order from the
  staging directory are fixed by the script.
- **Not byte-identical:** package versions are not pinned to exact archive
  versions. `apt-get install` resolves the newest noble/noble-updates/
  noble-security versions at build time, and Ubuntu archive contents change
  over time. Two builds on different days will usually differ. Builds on the
  same day against the same mirror state should be close but may still differ
  in package configuration order, log timestamps inside packages, or
  filesystem-internal details. For a bit-reproducible build you would need a
  snapshot mirror (for example a frozen `snapshot.ubuntu.com` timestamp) and
  pinned package versions; that is a possible future improvement, not a claim
  made for the current script.
- `machine-id`, random seeds, APT caches, `/tmp` and `/var/tmp` are cleaned or
  reset so the live image does not carry host-specific identity.

## 5. Why not `live-build`?

Ubuntu's `live-build` package in noble (`3.0~a57-1ubuntu49`) was inspected as
part of designing this project. It is a legacy Debian live-build fork whose
Ubuntu integration still follows an older boot model: a single BIOS-oriented
bootloader stage with `genisoimage`-style output, and Ubuntu's own current
desktop ISOs no longer use it (they use the `cd-boot-images-amd64`/casper
layout that this project follows). To get a clean hybrid BIOS + UEFI image
with Ubuntu's signed shim and GRUB, plus reproducible squashfs settings, the
build is written as an explicit pipeline instead:

- `debootstrap` → chroot `apt-get` → overlay → `initramfs`/casper →
  `mksquashfs` → appended FAT ESP with signed shim + `gcdx64.efi.signed` and
  BIOS El Torito `eltorito.img` → `xorriso` hybrid ISO.

This keeps every stage visible and testable, and avoids depending on a tool
that did not produce UEFI hybrid images in the form needed here.

## 6. Build and verification status

The 1.0.1 full pipeline was run inside an Ubuntu 24.04 LTS KVM build VM
(root, 4 GiB RAM, 4 CPUs, 22 GiB build disk, Ubuntu archive mirror
`http://azure.archive.ubuntu.com/ubuntu`). The build started at 03:23 UTC on
26 Dec 2026; after a runner restart interrupted apt package configuration, the
chroot configuration was completed and the build finished with
`scripts/build-iso.sh --resume --no-render` at 04:47 UTC on 26 Dec 2026. All
stages completed: debootstrap, apt base install, VOTUSTEL package build and
install, overlay/chroot setup, initramfs, `mksquashfs`, signed shim/GRUB ESP,
and `xorriso`. The final artifacts are:

- `iso/VOTUSTEL-Linux-1.0.1-amd64.iso` — **1,670,961,152 bytes**
- SHA-256 `eb39c05f7bafefef0739f6b6d87d01850ed70f74c9361a71771d8e809954945a`
- `iso/VOTUSTEL-Linux-1.0.1-amd64.manifest` — 1268 packages, including
  `votustel-desktop 1.0.1` and `votustel-updater 1.0.1`
- `iso/votustel-desktop_1.0.1_all.deb` — 2,331,392 bytes
- `iso/votustel-updater_1.0.1_all.deb` — 35,234 bytes
- Build logs: `build/vm/101-logs.tgz`
- Standalone updater 1.0.2 built later: `iso/votustel-updater_1.0.2_all.deb` —
  40,026 bytes, SHA-256
  `2793c8125efb117a3fb215e27970065f29e73418594110920dcf9cdd5d5b7835`
  (refreshed with the package detection and install-command fix)
- VOTUSTEL Linux 1.0.2 patch package built without ISO:
  `iso/votustel-desktop_1.0.2_all.deb` (dpkg package `votustel-desktop-kit`) —
  2,359,996 bytes, SHA-256
  `d6ea43a8ab5e2376e592633ef951965c0cead66e369f9a36680867496f53c287`

The 1.0.1 ISO was boot-tested in QEMU/KVM (BIOS): live desktop, bundled
Updater, Quick Fix, installer shortcut click to Calamares, a fresh erase-disk
install to a 25 GiB virtio disk, reboot to the installed GDM/desktop, installed
Updater/Quick Fix checks (including the administrator password prompt), and
AppStream validation of all five installed metainfo files. The Python test
suite passed 109 tests at the 1.0.1 build, 124 tests with the updater fallback
and 1.0.2 package tests (including `test_metainfo.py` with `appstreamcli
validate --strict` on every VOTUSTEL metainfo file), and 191 tests passed for
1.1.0 with `appstreamcli` 1.0.2 installed (the five metainfo files pass
`appstreamcli validate --no-net --no-color --strict`, one pedantic notice
each). See [docs/TESTING.md](docs/TESTING.md) for details and the untested
list (Secure Boot enforcement, Plymouth visual, real hardware, persistent
live, VirtualBox, optional `--with-dev-cyber`).

The 1.1.0 "Global Roaming" full pipeline was run inside an Ubuntu 24.04 LTS
KVM build VM (root, 4 vCPUs, 8 GiB RAM, 24 GiB build disk) started at 09:42 UTC
on 27 Dec 2026. The first run stopped at stage 5b because the tar transfer kept
mode 0700 on repository directories (`dpkg-deb: control directory has bad
permissions 700`); after `chmod` on the VM source tree the build resumed with
`sudo bash scripts/build-iso.sh --resume --no-render` and finished at 10:36 UTC
on 27 Dec 2026. The final 1.1.0 artifacts are:

- `iso/VOTUSTEL-Linux-1.1.0-amd64.iso` — **1,670,375,424 bytes**, SHA-256
  `1a0e3daa3396368f12648675e33a6724cc1a8563fa5f4e25cc9cf9f40af7b727`
- `iso/VOTUSTEL-Linux-1.1.0-amd64.manifest` — 1267 packages, including
  `votustel-desktop-kit 1.1.0`
- `iso/votustel-desktop_1.1.0_all.deb` — 2,384,124 bytes, SHA-256
  `78a6a03298cf2c46e6c5e16a0d75d29dcecf05c5a4f91765b4701d22b8a48c21`
- `iso/votustel-updater_1.1.0_all.deb` — 56,068 bytes, SHA-256
  `7ffeaebf570b0945f6aaf6e02028974531fb780869be543bb931650ce6a6118f`
- `iso/votustel-dev-cyber_1.1.0_all.deb` — 2,618 bytes, SHA-256
  `447434fbeefb8937a28f194ff409649c51e4a994ce3e147dd83adb25c9eab366`
- Build logs: `build/vm/110-logs.tgz`

The 1.1.0 ISO passed host-side content checks (`build/verify-iso.py`: volume
and application ids, El Torito + GPT boot record, casper files, squashfs
branding, live hostname `votustel-global-roaming`, package manifest, installed
updater code, disclaimer) and a QEMU/KVM boot check: BIOS boot to the GNOME
live desktop, 1.1.0 packages, Updater window opened showing 1.1.0, and UEFI
boot (OVMF, Secure Boot disabled) to GRUB and the live desktop. Not checked on
1.1.0: Calamares install to disk, US Roaming/Point Nemo GUI interactions,
Secure Boot enforcement, persistent live, VirtualBox.

Notes from the build environment:

- The 1.0.1 build initially failed while installing `votustel-desktop` because
  the current Ubuntu `epiphany-browser-data` owns
  `/usr/share/icons/hicolor/scalable/apps/org.gnome.Epiphany.svg`. The overlay
  now ships stock GNOME app icon overrides only in the `Votustel` icon theme;
  `hicolor` fallbacks are kept only for VOTUSTEL app icons. This avoids
  overwriting files owned by Ubuntu packages.
- A runner restart stopped the first build while apt was configuring packages.
  `dpkg --configure -a` and `apt-get -f install` completed the chroot, then
  `--resume` rebuilt the packages and finished the ISO. Running
  `sudo scripts/build-iso.sh --clean` with this source rebuilds the same
  content (timestamps and hashes can differ).
- `scripts/build-iso.sh --resume` reuses `build/chroot` and skips debootstrap
  and apt. To resume an interrupted run after the chroot was deleted, extract
  the previous root filesystem from `build/iso-root/casper/filesystem.squashfs`
  with `sudo unsquashfs -d build/chroot …` **as root** and do not `chown -R`
  it: `chown` clears setuid bits (for example on `pkexec`) and will break the
  live session. `build-iso.sh` now refuses to finish unless `/etc` is
  `root:root 0755` and `pkexec`/`sudo` are setuid root.
- `--resume` requires the old chroot to be intact and a clean chroot mount
  table; if unsure, run a clean build (`sudo scripts/build-iso.sh`) and check
  `build/logs/`.

## 7. Common problems

| Symptom | Likely cause / fix |
| --- | --- |
| `build-iso: missing host tools` | Install the apt line shown by the script. |
| `missing /usr/share/keyrings/ubuntu-archive-keyring.gpg` | `sudo apt-get install ubuntu-keyring`. |
| `debootstrap failed` | Check network/DNS, mirror variables, and `build/logs/debootstrap.log`. |
| `apt-get install failed` | Check `build/logs/apt-install.log`; most often a mirror that lacks a pocket or a transient archive change. |
| `xorriso failed` | Check `build/logs/xorriso.log`; ensure `xorriso` is installed and the previous ISO is not mounted. |
| `polkit.service failed` / GDM does not autologin in the live VM | `/etc` in the image is not readable by non-root services. It must be `root:root 0755`; `scripts/chroot-setup.sh` enforces this and `build-iso.sh` checks it. Rebuild (or re-run `--resume` from an unrestored chroot). |
| `pkexec must be setuid root` in the live session | The chroot was `chown -R`'d, which cleared setuid bits. Rebuild cleanly; do not `chown` an extracted chroot. |
| `/etc in chroot must be root:root 0755` or `must be setuid root in the chroot` at the end of the build | The build guard found a bad chroot state (usually from `--resume`). Run a clean build. |
| Missing `mkfs.fat` | `sudo apt-get install dosfstools mtools`. |
| A test fails with `no module named pytest` | Create a venv: `python3 -m venv .venv && . .venv/bin/activate && pip install pytest`. |
| Build left mounts behind after a crash | `mountpoint build/chroot/proc && sudo umount build/chroot/{sys,proc,dev/pts,dev}` or reboot; then `scripts/build-iso.sh --clean`. |

## 8. Cleaning up

```bash
scripts/build-iso.sh --clean     # removes build/ only
make distclean                   # also removes iso/*.iso, iso/*.deb, checksums, manifests
```

`--clean` never touches other paths; it refuses to run if the computed build
path is not exactly `<repo>/build`.
