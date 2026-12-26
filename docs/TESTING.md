# Testing and verification report

This document records what was tested for VOTUSTEL Linux 1.0 "No Signal",
what passed, and what remains untested. The image was built and tested
inside an Ubuntu 24.04 LTS KVM virtual machine (the build VM), using a
separate QEMU/KVM virtual machine for boot and install tests.

## 1. Final ISO

| Item | Value |
| --- | --- |
| File | `iso/VOTUSTEL-Linux-1.0-amd64.iso` |
| Size | **1,670,340,608 bytes** (1.6 GiB) |
| SHA-256 | `7aec2ff8e592eac44d1d797308f658a307d96c73596f5f9c5777a0d370e74447` |
| Checksum file | `iso/VOTUSTEL-Linux-1.0-amd64.iso.sha256` (`sha256sum -c`: OK) |
| Package manifest | `iso/VOTUSTEL-Linux-1.0-amd64.manifest` (1266 packages) |
| Base | Ubuntu 24.04 LTS (noble), amd64, kernel 6.8.0-163-generic |
| Boot | Hybrid BIOS + UEFI (Ubuntu signed shim + GRUB, appended FAT ESP) |
| Base build | Clean full build (`scripts/build-iso.sh --no-render`), finished 22:10 UTC, 25 Dec 2026 |
| Final repack | Squashfs and ISO repacked from that build at 00:26 UTC, 26 Dec 2026 from `build/iso-root` with the updated overlay, recompiled dconf data and generated GDM theme |
| Build logs | `build/vm/logs-final.tgz` (`build.log`, `build/logs/*`, repack logs) |

The base image was built from scratch in a nested Ubuntu 24.04 KVM guest with
the Ubuntu archive mirror `http://azure.archive.ubuntu.com/ubuntu`. The package
lists contain 173 entries; the default image installs 148 packages (the
optional 90-dev-cyber list is not included in this ISO). Follow-up live and
installed tests found branding defects; the final squashfs and ISO repack those
fixes into the same base build at 00:26 UTC on 26 Dec 2026. A fresh
`sudo scripts/build-iso.sh --no-render` with this source runs the same stages
(including `scripts/brand-gdm-theme.sh` and `dconf update`), but the full
debootstrap pipeline was not re-run after the final repack.

## 2. Test summary

| Check | Result |
| --- | --- |
| Python test suite | **Passed** — 71 tests |
| Package lists validated against noble archive index | **Passed** — 173 entries, 0 missing (earlier validation; package lists unchanged) |
| Clean full ISO build | **Passed** — base ISO built and checksummed; final ISO repacked with post-test fixes |
| BIOS boot of final ISO in QEMU/KVM | **Passed** — GRUB theme/menu, GNOME live desktop, autologin, branded dock/desktop icons |
| UEFI boot in QEMU/KVM (OVMF, Secure Boot disabled) | **Passed** on the same boot chain (earlier build of this source); UEFI menu shows 5 entries and boots to the GNOME desktop |
| Secure Boot enforcement | **Not verified** — see section 6 |
| Live network / DNS | **Passed** — `NetworkManager`, `systemd-resolved`, `polkit`, `gdm3` active; HTTPS and Ubuntu security repository return HTTP 200 |
| VOTUSTEL apps (Network Status, Support Centre, Speed Test); About page; Epiphany start page/bookmarks | **Passed** visually on the base build of this source; files/settings were re-checked on the final ISO (windows were not re-opened there) |
| Plymouth boot splash | **Theme registration/packaging passed; splash not visually captured** — theme files, `default.plymouth` alternative and initramfs are in live/installed rootfs; see section 6 |
| Calamares launch without password | **Passed** — `pkexec calamares` opens the installer as live user `votustel` |
| Calamares full install of final ISO to virtual disk | **Passed** — see section 4 |
| Installed system boots and logs in | **Passed** — VOTUSTEL GDM wallpaper/logo without overlap, password login, GNOME desktop, VOTUSTEL theme/apps/icon overrides, Calamares removed, hostname `test-standardpc`, working Ubuntu repositories and updates |
| Persistent live (`casper-rw`) | **Not tested** |
| Real hardware (Wi-Fi, Bluetooth, audio, suspend, USB write) | **Not tested** |

## 3. Live session checks (final ISO)

Verified in the final ISO booted with QEMU/KVM (BIOS, 2 CPUs, 3 GiB RAM):

- GRUB menu shows the VOTUSTEL theme and entries:
  `Try VOTUSTEL Linux 1.0 "No Signal"`, safe graphics, persistent live.
- GDM autologin starts the `votustel` session; GNOME Shell uses the
  Votustel-Dark theme, VOTUSTEL wallpaper, Votustel icons and dock favourites.
  The dock's Show Apps icon is the VOTUSTEL V mark, and the Home/Trash desktop
  icons use the VOTUSTEL icon overrides.
- Probe results on the final live session:
  - `/etc/update-manager/release-upgrades` sets `Prompt=never`.
  - `/usr/share/icons/Votustel/scalable/actions/` contains the three
    `view-app-grid*` overrides and `scalable/places/start-here-symbolic.svg`;
    no stale `icon-theme.cache` is shipped.
  - `/usr/share/gnome-shell/gdm-theme.gresource` resolves to
    `/usr/share/votustel/branding/gdm-theme.gresource`;
    `/etc/dconf/db/gdm` is compiled (1596 bytes) and `DCONF_PROFILE=gdm`
    gsettings report `votustel-mark-128.png` and the VOTUSTEL Night wallpaper
    for screensaver.
  - `/etc/apt/sources.list` has `noble`, `noble-updates` and `noble-security`
    entries on `http://azure.archive.ubuntu.com/ubuntu`;
    `Unattended-Upgrade::Allowed-Origins` includes `Ubuntu:noble`,
    `Ubuntu:noble-security` and `Ubuntu:noble-updates`.
  - `/etc/os-release` and `lsb_release` show VOTUSTEL Linux 1.0 "No Signal"
    (`ID=votustel`, `UBUNTU_CODENAME=noble`); GTK/icon themes are
    `Votustel-Dark`/`Votustel`; fonts are Cantarell 11 and DejaVu Sans Mono 12;
    Epiphany homepage is `file:///usr/share/votustel/start/index.html`.
  - Wayland session names are `VOTUSTEL Linux` / `VOTUSTEL Linux on Wayland`;
    Settings sidebar name is `VOTUSTEL Desktop`; MOTD is VOTUSTEL text;
    bookmarks file `/etc/skel/.local/share/epiphany/bookmarks.gvdb` exists.
  - `curl -sI https://speed.cloudflare.com` and
    `http://azure.archive.ubuntu.com/ubuntu/dists/noble-security/InRelease`
    both return HTTP 200.
- `pkexec calamares` starts without a password prompt (polkit rule for the
  live user `votustel`). The Calamares Welcome page shows the VOTUSTEL logo and
  title; Partition page shows `Erase disk` with the preview
  `root 24.99 GiB ext4`; the Install page shows the branded slideshow.
- On the base build of this source, the live session was also checked visually
  for the Epiphany VOTUSTEL start page, the VOTUSTEL bookmarks, the Settings
  About page, and the VOTUSTEL app windows. On the final ISO these were checked
  only through files/settings (homepage URL, bookmarks file, About pixmaps,
  app desktop entries); those windows were not re-opened on the final ISO.

## 4. Installer test (Calamares)

Tested with a blank 25 GiB virtio disk using the final ISO and erase-disk:

1. Welcome → Location → Keyboard → Partitions (Erase disk, ext4, root
   partition 24.99 GiB) → Users (`Test User`, login `testu`, hostname
   `test-standardpc`) → Summary → Install → Install Now.
2. Installer stages ran: partition table, mount, unpackfs, users, bootloader,
   packages, umount, finished. The Install page showed the VOTUSTEL slideshow
   and progress up to 100%, then the Finish page: **"All done. VOTUSTEL Linux
   1.0 \"No Signal\" has been installed on your computer."**
3. Rebooted from the installed disk with the ISO removed:
   - GDM shows the VOTUSTEL No Signal Night wallpaper on the login screen, the
     128 px VOTUSTEL mark at the bottom without overlapping the password field,
     and the `Test User` account.
   - Password login (`testu`) opens the GNOME desktop with VOTUSTEL wallpaper,
     theme, dock icons (including the VOTUSTEL Show Apps V mark), branded
     Home/Trash icons, and VOTUSTEL apps. No Ubuntu release-upgrade
     notification appeared during the observation window after login.
   - Installed probe results:
     - `/etc/update-manager/release-upgrades` has `Prompt=never`; bookmarks were
       copied to `/home/testu/.local/share/epiphany/bookmarks.gvdb`.
     - `/usr/share/gnome-shell/gdm-theme.gresource` resolves to
       `/usr/share/votustel/branding/gdm-theme.gresource`;
       `/etc/dconf/db/gdm` is 1596 bytes; gsettings as `gdm` report
       `votustel-mark-128.png`, VOTUSTEL screensaver wallpaper and VOTUSTEL
       desktop wallpaper.
     - `calamares` is not installed and `/usr/share/applications/calamares.desktop`
       is absent; `/usr/share/applications/org.votustel.Installer.desktop`
       remains.
     - GRUB menu entry is `VOTUSTEL Linux GNU/Linux` with
       `GRUB_DISTRIBUTOR="VOTUSTEL Linux"` and
       `GRUB_THEME="/boot/grub/themes/votustel/theme.txt"`; the theme files are
       installed.
     - `/etc/os-release` shows VOTUSTEL Linux 1.0 "No Signal"; session names,
       `VOTUSTEL Desktop` panel name, VOTUSTEL MOTD, Votustel-Dark GTK
       `gtk.gresource` files, icons and action overrides are present.
     - `systemctl is-active polkit systemd-resolved NetworkManager gdm3` prints
       `active` for all four.
     - `apt-get update` exits 0 (`APT_UPDATE_RC=0`) and hits `noble`,
       `noble-updates` and `noble-security` on the Azure Ubuntu mirror.
       `apt-get -s upgrade` reports 32 upgradable packages, including
       `noble-updates`/`noble-security` candidates such as coreutils and
       diffutils. HTTPS and the noble-security InRelease both return HTTP 200.
   - `unattended-upgrade --dry-run --debug` was run on an earlier installed
     build with the same package set and APT configuration. It listed and
     simulated 31 pending Ubuntu updates (including noble-security), reported
     `Option --dry-run given, *not* performing real actions` and
     `All upgrades installed`, and exited with status 1 (the dry-run sanity
     check skipped `base-files` because of a conffile prompt). Real unattended
     upgrades were not run on the test VM.

## 5. Fixes found during build/VM testing

These defects were found and fixed during testing; the final ISO includes all
of them:

- **GRUB theme black box**: removed `terminal-left/top/width/height/border`
  from the theme so the menu entries are visible.
- **Casper overlay boot failure** (`/cow format specified as 'overlay' and no
  support found`): `/etc/casper.conf` now sets `BUILD_SYSTEM="Ubuntu"` (was the
  VOTUSTEL name, which made casper run `modprobe "" -b overlay`).
- **NetworkManager ignored wired Ethernet**: added
  `/etc/NetworkManager/conf.d/10-globally-managed-devices.conf` with
  `except:type:ethernet`; `nmcli` now shows `ens3` connected.
- **No DNS in live session**: added `systemd-resolved` to package lists,
  enabled it and made `/etc/resolv.conf` the resolved stub symlink;
  `build-iso.sh` keeps that symlink when assembling the squashfs.
- **`pkexec calamares` asked for a password / failed**: added live-session
  polkit rule `/etc/polkit-1/rules.d/44-votustel-live.rules` for user
  `votustel`.
- **`polkit.service` failed at boot and GDM autologin did not start**: overlay
  `/etc` ownership/mode fixes in `chroot-setup.sh`, `assemble-overlay.sh` and
  `build-iso.sh` keep directories `root:root 0755` and files readable.
- **Installed system showed the GDM fail whale instead of the login screen**:
  staged greeter desktop files in `/usr/share/gdm/greeter/applications` and
  kept `/etc/xdg/autostart` and `/etc/dconf` readable by `gdm`.
- **Calamares install failure** (`rsync failed with error code 11`, `/tmp`
  filled): `partition.conf` now defines a one-partition root layout (100%,
  ext4, msdos, luks1).
- **Calamares slideshow blank / QML errors**: replaced the QML slideshow with
  the built-in image slideshow using
  `/etc/calamares/branding/votustel/welcome.png`; added the required
  `slideshow:` key to `branding.desc`.
- **Dock Show Apps icon showed the Ubuntu logo**: added VOTUSTEL
  `view-app-grid*-symbolic.svg` and `start-here-symbolic.svg` overrides in the
  Votustel icon theme.
- **GDM login screen used the Yaru grey background and a 256 px logo that
  overlapped the password field**: set the greeter logo to
  `votustel-mark-128.png`, added the background/screensaver keys, recompiled
  the dconf database, and added `scripts/brand-gdm-theme.sh` to build a
  VOTUSTEL `gdm-theme.gresource` from Yaru's greeter resource with the
  VOTUSTEL wallpaper rule and embedded `gdm-background.png`.
- **Desktop offered "Ubuntu 26.04.1 LTS Upgrade Available"**: added
  `/etc/update-manager/release-upgrades` with `Prompt=never`.
- **GDM dconf data was stale after an incremental repack**: the compilable
  `.d` sources are compiled with `dconf update` in `chroot-setup.sh` after the
  overlay copy; the final repack ran that compile inside the extracted root.
- **Build robustness**: `--resume` works; known `resolv.conf` symlink is
  preserved; `mksquashfs` runs with `SOURCE_DATE_EPOCH` unset and explicit
  `-mkfs-time`/`-all-time`; Plymouth theme is registered with
  `update-alternatives`; the build checks `/etc` ownership and setuid bits and
  verifies the GDM theme alternative. `scripts/brand-gdm-theme.sh` and the
  chroot `dconf update` were exercised on the extracted rootfs during the
  final repack; the full debootstrap pipeline was not re-run after that step
  was added to `build-iso.sh`.

## 6. Known limits and untested items

- **Secure Boot**: the ISO carries Ubuntu's Microsoft-signed shim and
  Canonical-signed GRUB, and non-Secure-Boot UEFI boot was verified with OVMF.
  A Secure Boot enforcement test was attempted with OVMF `secboot` firmware
  but the QEMU setup did not produce a usable display, so Secure Boot
  acceptance is **not verified**. If Secure Boot blocks the image on your
  machine, disable Secure Boot or use the UEFI firmware settings; please
  report the firmware message.
- **Real hardware**: Wi-Fi, Bluetooth, audio (PipeWire), suspend/resume,
  power management, touchpad, printers, dual boot with Windows, and writing
  the image to a USB stick with dd/Etcher/Rufus were not tested.
- **Persistent live**: the `casper-rw` menu entry was not tested.
- **Plymouth splash**: the VOTUSTEL Plymouth theme is installed, selected as
  the `default.plymouth` alternative and included in the rebuilt initramfs,
  and the `votustel.plymouth` file is present in the final live/installed
  rootfs, but the graphical boot splash was not visually captured in the VM
  (boot was observed through GRUB and the desktop only).
- **Base-build visual checks**: About page, Epiphany start page/bookmarks and
  VOTUSTEL app windows were visually verified on the base build of this source;
  the final repack was checked for those files/settings and for desktop/dock,
  Calamares and GDM behavior.
- **Optional `--with-dev-cyber` ISO** and `install-dev-cyber.sh` were not run.
  Their package lists, metadata and preview `.deb` files are tested locally.
- **VirtualBox**: not available in the test environment; only QEMU/KVM with
  `-vga std` was used.
- **Real unattended upgrades**: only `--dry-run` was tested (see section 4);
  the Software Updater GUI update flow was not run to completion.
- **Checksums are integrity only**: `iso/*.sha256` and `iso/SHA256SUMS.debs`
  are not signatures.

## 7. Reproducing these checks

```bash
# Python test suite (no root)
python3 -m venv .venv
. .venv/bin/activate
pip install pytest
python -m pytest -q tests

# Validate package lists against Ubuntu 24.04 indexes
python3 scripts/validate-package-lists.py

# Full build (Ubuntu 24.04 host with root and build tools)
sudo apt-get install -y debootstrap squashfs-tools xorriso dosfstools mtools \
    rsync dpkg-dev ubuntu-keyring libglib2.0-bin libglib2.0-dev-bin
sudo scripts/build-iso.sh

# Verify and boot the ISO
cd iso && sha256sum -c VOTUSTEL-Linux-1.0-amd64.iso.sha256
qemu-system-x86_64 -enable-kvm -m 4096 -smp 2 -boot d \
    -cdrom VOTUSTEL-Linux-1.0-amd64.iso
```

The Python suite was run in the build VM with 71 tests passing; the full build,
repack and VM tests were run on the build VM and a separate QEMU/KVM test VM
described above.
