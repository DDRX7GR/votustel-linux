# Architecture

VOTUSTEL Linux is an Ubuntu 24.04 LTS (noble) amd64 live and installer image
with GNOME 46, assembled by an explicit script pipeline. The published ISO is
still VOTUSTEL Linux 1.0.1 "kit"; VOTUSTEL Linux 1.0.2 "kit" was a package-only
patch delivered through the Updater and included the bundled Updater 1.0.2.
VOTUSTEL Linux 1.1.0 "Global Roaming" is the current source version: a feature update
that adds the simulated US Roaming mode (AT&TT), the Support Centre Point
Nemo easter egg and the smart anti-bloat VOTUSTEL Updater. It has not been
tagged or released. This document explains
how the pieces fit together and where the line between real system behaviour
and fictional parody sits.

## 1. Build pipeline at a glance

```
branding/*.svg ──(render-assets)──► branding/generated/*.png
apps/, bin/, config/, branding/ ──(assemble-overlay.sh)──► build/overlay/
                                                              │
debootstrap noble minbase ──► build/chroot/                   │
        │                                                     │
        ├─ apt-get install lists (base, desktop, hardware, live, [dev-cyber])
        ├─ build-deb.sh ► votustel-desktop-kit 1.1.0 (asset votustel-desktop_1.1.0_all.deb, includes Updater 1.1.0); install in chroot
        ├─ cp -a build/overlay/. build/chroot/
        ├─ chroot: chroot-setup.sh (locale, dconf, Plymouth, El Torito, initramfs)
        ├─ collect vmlinuz/initrd, manifest, GRUB modules, signed EFI files
        ├─ umount binds, clean tmp
        ├─ mksquashfs build/chroot ► build/iso-root/casper/filesystem.squashfs
        ├─ ESP FAT image: shim + mmx64 + grubx64 (gcdx64.efi.signed)
        └─ xorriso -as mkisofs ► iso/VOTUSTEL-Linux-1.1.0-amd64.iso
```

Reasons for each major choice:

- **Custom explicit pipeline instead of `live-build`.** Ubuntu's noble
  `live-build` package is the legacy Debian fork with an older single-BIOS
  boot path. The explicit pipeline mirrors Ubuntu's current
  `cd-boot-images-amd64` + casper layout, supports hybrid BIOS/UEFI with signed
  binaries, and makes squashfs reproducible flags and cleanup deterministic.
  See [BUILDING.md](../BUILDING.md#5-why-not-live-build).
- **`casper` for the live session.** Ubuntu's own casper hook reads
  `/etc/casper.conf`, creates the live user (`votustel`) at boot, sets the
  hostname (`votustel-global-roaming`), and triggers GDM autologin. No live user is
  baked into `/etc/passwd` or `/etc/shadow`.
- **Calamares for installation.** The live image carries Calamares with
  distro configs under `/etc/calamares/`. It unpacks the live squashfs to the
  chosen disk, configures fstab, locale, keyboard, user, GDM, network, GRUB
  (BIOS or UEFI with `efiBootloaderId: votustel`), and removes itself from the
  target. The target keeps the VOTUSTEL branding, theme and apps because they
  are part of the unpacked filesystem.

## 2. ISO boot layout

```
/                       ISO9660 + Joliet + Rock Ridge (xorriso -J -joliet-long -l -r)
├── .disk/info          "VOTUSTEL Linux 1.1.0 "Global Roaming" - Release amd64 (...)"
├── .disk/base_installable
├── README
├── casper/
│   ├── vmlinuz                     kernel from the chroot (/boot/vmlinuz-*)
│   ├── initrd                      initramfs from the chroot (contains casper hook)
│   ├── filesystem.squashfs         xz, 1 MiB blocks, fixed timestamps
│   ├── filesystem.size
│   ├── filesystem.manifest         dpkg-query output, sorted
│   └── filesystem.manifest-remove  empty placeholder
└── boot/grub/
    ├── grub.cfg                    menu entries written in this repo
    ├── loopback.cfg                ISO-in-GRUB entry using iso-scan
    ├── fonts/unicode.pf2
    ├── themes/votustel/{theme.txt,background.png}
    ├── i386-pc/                    BIOS GRUB modules + eltorito.img (+ boot_hybrid.img)
    └── x86_64-efi/                 UEFI GRUB modules
```

### BIOS path (legacy / CSM)

`xorriso` writes `boot/grub/i386-pc/eltorito.img` as a no-emulation El Torito
boot image with `-boot-info-table` and `--grub2-boot-info`. `eltorito.img` is
built inside the chroot by:

```
grub-mkimage --directory /usr/lib/grub/i386-pc --prefix /boot/grub \
  --output /tmp/votustel-eltorito.img --format i386-pc-eltorito \
  --compression auto biosdisk iso9660
```

`--grub2-mbr "$WORK/boot_hybrid.img"` gives the ISO a hybrid MBR so the same
image can also be written to USB. With `--prefix /boot/grub`, GRUB loads
`($root)/boot/grub/grub.cfg` from the ISO filesystem and modules from
`/boot/grub/i386-pc/`.

### UEFI path

A FAT ESP is built in a file (`efi.img`) and appended as GPT partition 2 with
`-append_partition 2 0xef ... -appended_part_as_gpt --mbr-force-bootable`. It
contains only:

| ESP path | Source in the chroot |
| --- | --- |
| `/EFI/BOOT/BOOTX64.EFI` | `/usr/lib/shim/shimx64.efi.signed.latest` (fallback `.signed`) |
| `/EFI/BOOT/mmx64.efi` | `/usr/lib/shim/mmx64.efi` (shim's MokManager fallback) |
| `/EFI/BOOT/grubx64.efi` | `/usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed` (CD variant) |

No `grub.cfg` is placed inside the ESP. Ubuntu's signed `gcdx64.efi.signed`
searches the ISO for `.disk/info`, sets `$root` to the ISO filesystem, and loads
`($root)/boot/grub/grub.cfg`. `-eltorito-alt-boot -e
--interval:appended_partition_2:all:: -no-emul-boot` registers the appended ESP
as an El Torito EFI boot image so CD-ROM style EFI firmware sees it too.
`-partition_offset 16` makes the ISO friendly to tools that expect a partition
table offset. The shim and signed GRUB are extracted from the Ubuntu packages
installed in the chroot (`shim-signed`, `grub-efi-amd64-signed`); this project
does not ship or re-sign them.

Because shim is Ubuntu's Microsoft-signed first stage and GRUB is Canonical's
signed second stage, the chain is the one Ubuntu itself uses. **UEFI boot was
verified in QEMU/KVM with OVMF** (Secure Boot disabled): the 5-entry UEFI
GRUB menu appears and boots to the GNOME live desktop. **Secure Boot
enforcement was not verified** — the OVMF `secboot` test setup did not produce
a usable display — so on a Secure Boot machine the image may be refused. If
that happens, disable Secure Boot in firmware or use the UEFI settings entry
and report the message.

## 3. GRUB menu and boot parameters

`config/iso/grub.cfg` provides:

- Default: `linux /casper/vmlinuz boot=casper quiet splash ---` + `/casper/initrd`.
- Safe graphics: adds `nomodeset`.
- Persistent live: adds `persistent`; casper stores changes on a partition
  labelled `casper-rw` on the boot medium.
- UEFI only (`$grub_platform = efi`): "Boot from next volume" (`exit 1`) and
  "UEFI Firmware Settings" (`fwsetup`).

The GRUB theme is loaded with `set theme=($root)/boot/grub/themes/votustel/theme.txt`
and `loadfont unicode`; the theme uses the generated `background.png` and the
navy/teal palette. The ISO's `boot/grub/fonts/unicode.pf2` comes from
`grub-common` in the chroot.

`config/iso/loopback.cfg` lets an existing GRUB boot the ISO file from another
filesystem with `iso-scan/filename=...`.

## 4. Root filesystem overlay (`scripts/assemble-overlay.sh`)

The overlay builder has two modes:

- **`--package`** (safe preview): apps, CLI, branding, wallpapers, themes,
  icons, four app desktop entries and docs. It never writes `/etc`, Plymouth,
  GRUB or installer files, so it is safe to install as a `.deb` on a normal
  Ubuntu 24.04 machine.
- **`--live`**: everything in `--package`, plus the live overlay
  (`config/overlay/`), the installer desktop entry, Plymouth theme, installed
  GRUB theme and Calamares branding images.

Overlay mapping (live):

| Installed path | Source / notes |
| --- | --- |
| `/usr/lib/votustel/apps/` | `apps/` (core, shared UI, CSS, four GTK apps), `__pycache__` stripped. |
| `/usr/lib/votustel/bin/` | `bin/` launchers and symlinks, executable. |
| `/usr/bin/<tool>` | Symlinks to `/usr/lib/votustel/bin/<tool>` for all 12 names. `/usr/bin/votustel-updater` is installed separately by the updater `.deb`. |
| `/usr/share/votustel/branding/` | `branding/{logo,wallpapers,icons,generated}`. |
| `/usr/share/backgrounds/votustel/` | Generated wallpapers. |
| `/usr/share/themes/Votustel-Dark/` | Derived GNOME Shell + GTK 3/GTK 4 theme, notices. `chroot-setup.sh` copies Yaru-dark's `gtk.gresource` beside the CSS. |
| `/usr/share/icons/Votustel/` | `index.theme` + `scalable/apps/*.svg` (apps, dock, home/trash and folder icons). VOTUSTEL app icons also go in `hicolor/scalable/apps` as fallback; stock GNOME app overrides stay only in the Votustel theme so they do not conflict with Ubuntu package files. |
| `/usr/share/applications/` | Four app entries (+ installer entry in live mode); the updater `.deb` adds `org.votustel.Updater.desktop`. The live overlay also replaces `gnome-ubuntu-panel.desktop` (renamed VOTUSTEL Desktop) and `org.gnome.Epiphany.desktop` (opens the start page). |
| `/usr/libexec/votustel-installer` | Live installer wrapper (live only). The installer desktop entry runs it through `/usr/bin/pkexec` with no `$VAR` expansion. It derives the calling user's `DISPLAY` and `XAUTHORITY` from that user's session (with GDM `/run/user/<uid>/gdm/Xauthority` and `.mutter-Xwaylandauth.*` fallbacks), sets `QT_QPA_PLATFORM=xcb` and `exec`s `calamares`. |
| `/usr/share/pixmaps/` | VOTUSTEL lockups replacing `ubuntu-logo-text.png`, `ubuntu-logo-text-dark.png` and `ubuntu-logo.svg` (live only). |
| `/usr/share/votustel/start/` | Local offline VOTUSTEL start page: 5 HTML pages + `style.css`. |
| `/usr/share/doc/votustel-desktop/` | README, LICENSE, LICENSE-ARTWORK, THIRD_PARTY_NOTICES, BRANDING-AUDIT. |
| `/usr/share/doc/votustel-desktop-kit/` | README, copyright and licence documentation for the 1.1.0 desktop package. |
| `/usr/share/plymouth/themes/votustel/` | Theme file + watermark + 12 animation frames (live only). |
| `/usr/share/grub/themes/votustel/` | `theme.txt` + `background.png` (live only). |
| `/etc/...` | `config/overlay/etc` (live only): identity, casper, dconf, GDM, autostart, Calamares, APT, GRUB defaults. |
| `/etc/calamares/branding/votustel/*.png` | Generated Calamares art (live only). |

Apps find assets in the source tree first and then under
`/usr/share/votustel/branding/` (`apps/votustel_ui.py: asset_path`). Launchers
compute the project root from their own real path (`/usr/lib/votustel/bin/..`),
which is why they live in `/usr/lib/votustel/bin` with `/usr/bin` symlinks.

## 5. Identity and desktop configuration

### OS identity (`/etc`)

- `/etc/os-release`: `PRETTY_NAME="VOTUSTEL Linux 1.1.0 \"Global Roaming\""`,
  `ID=votustel`, `ID_LIKE="ubuntu debian"`, `VERSION_ID="1.1.0"`,
  `VERSION="1.1.0 \"Global Roaming\""`, `VERSION_CODENAME=noble`,
  `UBUNTU_CODENAME=noble`. The same file is staged at `/usr/lib/os-release`
  (Ubuntu's `/etc/os-release` is a symlink to it). `ID_LIKE` and the codenames
  keep Ubuntu repositories and derivative tooling working; explicit Ubuntu
  archive origins for `unattended-upgrades` are set in
  `/etc/apt/apt.conf.d/51unattended-upgrades-votustel` because the distro ID
  is no longer `ubuntu`. No fake URLs are advertised.
- `/etc/lsb-release`: `DISTRIB_ID=VOTUSTEL`, `DISTRIB_RELEASE=1.1.0`,
  `DISTRIB_CODENAME="Global Roaming"`, `DISTRIB_DESCRIPTION="VOTUSTEL Linux 1.1.0 \"Global Roaming\""`.
  Ubuntu 24.04's `lsb_release` reads `os-release` instead and prints
  `Codename: noble`.
- `/etc/votustel/release`: plain key/value identity record.
- `/etc/issue`, `/etc/issue.net`: branded text with the independent-parody
  note.
- `/etc/hostname`: `votustel`; `/etc/hosts` has the matching `127.0.1.1` line.
- `/etc/casper.conf`: live user `votustel`, full name `VOTUSTEL Live User`,
  host `votustel-global-roaming`, build system `VOTUSTEL Linux`, flavour `VOTUSTEL`.

### dconf and GDM

- `/etc/dconf/profile/user` → `user-db:user`, `system-db:local`.
  `/etc/dconf/db/local.d/00-votustel` sets `Votustel-Dark` GTK, `Votustel`
  icons, Cantarell 11 interface/document fonts, DejaVu Sans Mono 12 monospace,
  dark preference, navy VOTUSTEL wallpaper (`picture-uri` and
  `picture-uri-dark`), enabled GNOME Shell extensions (user-theme, Ubuntu dock,
  desktop icons-ng, appindicator), user-theme `Votustel-Dark`, dock favourites
  including the four VOTUSTEL apps, the updater and the installer, the Epiphany
  `homepage-url` pointing at the local start page, and the default `VOTUSTEL`
  GNOME Terminal profile.
- `/etc/dconf/profile/gdm` → `user-db:user`, `system-db:gdm`, plus GDM
  greeter defaults. `/etc/dconf/db/gdm.d/00-votustel` and
  `/etc/gdm3/greeter.dconf-defaults` set the GDM logo to the generated 128 px
  VOTUSTEL mark, `Votustel-Dark` GTK, `Votustel` icons, and the navy login
  wallpaper (background and screensaver keys).
- `dconf update` compiles both system databases inside the chroot after the
  overlay is copied.
- GDM loads its own greeter theme resource, not the user Shell theme.
  `scripts/brand-gdm-theme.sh` rebuilds `/usr/share/votustel/branding/gdm-theme.gresource`
  from Yaru's greeter resource with the VOTUSTEL wallpaper rule and embedded
  background, then selects it with `update-alternatives` (priority 20).

**`Votustel-Dark` is the default GTK and GNOME Shell theme.** Its GNOME Shell
CSS layers navy/teal/amber overrides on Yaru's compiled Shell CSS. Its GTK 3
and GTK 4 `gtk.css` / `gtk-dark.css` import the Yaru-dark stylesheet from
Yaru's `gtk.gresource` (copied beside the CSS at build time by
`chroot-setup.sh`) and override the selected/accent colours with VOTUSTEL
teal. App interiors use `apps/votustel_apps.css` for the VOTUSTEL palette.
The live overlay also replaces GNOME Settings' `gnome-ubuntu-panel.desktop`
title with "VOTUSTEL Desktop" and hides Calamares's upstream launcher
(`NoDisplay=true` in `chroot-setup.sh`). GNOME's Ubuntu session entries keep
their filenames and `DesktopNames=ubuntu` but their visible names are changed
to VOTUSTEL Linux.

### GDM autologin

Casper's `15autologin` hook configures GDM to log the live user in
automatically during a live boot. Installed systems created by Calamares use
normal GDM login (`doAutologin: false` in `users.conf`).

### Autostart and notifications

`/etc/xdg/autostart/votustel-toast.desktop` runs `/usr/bin/votustel-toast --login`
25 seconds after GNOME starts, only in GNOME. `toast.py` rotates eight fictional
messages by `date.toordinal() % 8`, sends with low urgency and a 9-second
timeout via `notify-send` (`-u low -t 9000`), uses summary
`Satire: VOTUSTEL: ... (fictional)` and footer
`Fictional notice. Real system alerts are not affected.`, and records
`last-toast-date` under `$XDG_STATE_HOME/votustel/` so it appears at most once
per day. If `notify-send` is missing or fails, it does not block anything; real
system notifications are untouched.

### Update management

`unattended-upgrades` is installed with `/etc/apt/apt.conf.d/20auto-upgrades`
(periodic update lists, downloads, autoclean, unattended upgrades). Because
`/etc/os-release` now uses `ID=votustel`, `/etc/apt/apt.conf.d/51unattended-upgrades-votustel`
clears `Allowed-Origins` and lists the Ubuntu origins explicitly
(`Ubuntu:noble`, `Ubuntu:noble-security`, `Ubuntu:noble-updates`, plus the ESM
origins) and sets `Unattended-Upgrade::DevRelease "false"`. Ubuntu APT sources
are untouched. GNOME Software, Update Manager, Synaptic and `apt` are all
present; no snap store is required by the image.

The bundled `votustel-updater` app is separate from Ubuntu update management.
The 1.0.1 ISO and target install `votustel-updater 1.0.1`. From 1.0.2 the
Updater is inside the desktop package `votustel-desktop-kit`; the current
source version is 1.1.0 (asset `votustel-desktop_1.1.0_all.deb`), and the
standalone package is `votustel-updater 1.1.0`. It runs only when opened. On
startup it checks Ubuntu security updates immediately (read-only, warning
banner only), shows a soft ISO age reminder when `/etc/votustel-release` is
over 180 days old, resumes a queued update if `pending_update.json` exists,
and otherwise runs the routine VOTUSTEL check when 14 days have passed since
`last_check` in `updater.json`. A manual **Check for updates** click always
checks now; the GitHub releases API, releases Atom feed and static manifest
on Freebuff Sites are tried in that order. It installs only a verified local
VOTUSTEL `.deb` through `pkexec apt-get`, never installs Ubuntu packages, and
does not replace or change `unattended-upgrades` or Ubuntu security updates.

## 6. Plymouth

`branding/plymouth/votustel.plymouth` uses the `two-step` plugin (from
`plymouth-theme-spinner`, pulled in by `plymouth-themes`), with
`ImageDir=/usr/share/plymouth/themes/votustel`, background `0x071426` →
`0x030812`, and progress colour `0x2dd4bf`. The overlay installs
`watermark.png` and `animation-0001.png` … `animation-0012.png`.
`chroot-setup.sh` registers the theme with `update-alternatives` and sets the
`default.plymouth` alternative to `votustel.plymouth` (Ubuntu 24.04's plymouth
package has no `plymouth-set-default-theme`), writes `FRAMEBUFFER=y` to
`/etc/initramfs-tools/conf.d/votustel-splash.conf`, and regenerates the
initramfs so the theme is included.

## 7. Calamares configuration

The live desktop entry `config/applications/org.votustel.Installer.desktop` runs
`/usr/bin/pkexec /usr/libexec/votustel-installer`. A `.desktop` `Exec` line has
no shell and does not expand `$DISPLAY` or `$XAUTHORITY`, so the wrapper (in
`config/overlay/usr/libexec/`) does the environment lookup: it reads
`PKEXEC_UID`, finds the caller's `DISPLAY` and `XAUTHORITY` from the caller's
session processes (falling back to `/run/user/<uid>/gdm/Xauthority`,
`.mutter-Xwaylandauth.*`, `~/.Xauthority` and `/tmp/.X11-unix/X*`), sets
`QT_QPA_PLATFORM=xcb` and runs `calamares`. In the live session the polkit rule
`44-votustel-live.rules` matches the generic `org.freedesktop.policykit.exec`
action used by plain `pkexec` for user `votustel`; another user (for example on
an installed system with Calamares available) falls through to the normal
admin-password prompt.

`config/overlay/etc/calamares/` provides a complete Ubuntu amd64 settings set:

- `settings.conf`: `modules-search: [ local, /usr/lib/x86_64-linux-gnu/calamares/modules ]`,
  show sequence `welcome → locale → keyboard → partition → users → summary`,
  exec sequence `partition → mount → unpackfs → machineid → fstab → locale →
  keyboard → localecfg → users → displaymanager → networkcfg → hwclock →
  grubcfg → bootloader → packages → umount`, then `finished`; branding
  `votustel`; `prompt-install: true`; `dont-chroot: false`;
  `disable-cancel: false`; `disable-cancel-during-exec: true`.
- `modules/unpackfs.conf`: `source: /cdrom/casper/filesystem.squashfs`,
  `sourcefs: squashfs`.
- `modules/bootloader.conf`: GRUB, `grub-install`, `grub-mkconfig`,
  `efiBootloaderId: votustel`.
- `modules/displaymanager.conf`: `gdm3`, no basic/sysconfig setup.
- `modules/users.conf`: no autologin, no root password, sudo group, default
  groups, `/bin/bash`.
- `modules/packages.conf`: apt backend, removes `calamares` from the target.
- `modules/locale.conf`: region Australia, zone Sydney, GeoIP off so the
  installer does not require a network lookup.
- `modules/welcome.conf`: GeoIP off, storage/RAM/root checks, no support or
  donate URLs.
- `modules/partition.conf`, `mount.conf`, `fstab.conf`, `grubcfg.conf`,
  `machineid.conf`, `finished.conf`: standard values matching Ubuntu's
  installer conventions.

Calamares configs were modelled on the Lubuntu 24.04 settings package
(`calamares-settings-ubuntu-common` / `calamares-settings-lubuntu`) and the
Calamares 3.3 configuration documentation. Debian's settings package does not
ship a `locale.conf`, a `keyboard.conf` or a `networkcfg.conf`, which shows
that Calamares supplies usable defaults for those modules when no file is
present; this project still supplies `locale.conf` (Australia/Sydney) because
it sets a non-default value. These configs have been tested end to end in
QEMU/KVM: erase-disk install to a 25 GiB virtio disk, Finish page, reboot from
the installed disk and login. `partition.conf` defines an explicit one-
partition root layout, and the branding uses Calamares' built-in image
slideshow with the generated `welcome.png`. See [TESTING.md](TESTING.md).

## 8. Applications and core library

`apps/votustel_core/` is stdlib-only Python. GUI modules import GTK 4 and
libadwaita lazily inside the app entry points, so the core, CLI and tests work
on machines without PyGObject.

| Module | Responsibility |
| --- | --- |
| `identity.py` | Fixed names, version (1.1.0), disclaimers and notice strings (`SIMULATED_NOTICE`, `SATIRE_NOTICE`, `REAL_NOTICE`, `DATA_SAFETY_NOTE`). The main disclaimer is a blanket non-affiliation notice that names Vodafone, Optus and Telstra, and AT&T only in the US Roaming parody context. |
| `paths.py` | XDG state/config paths (`$XDG_STATE_HOME/votustel`, saved simulated state, reports directory, and `~/.config/votustel/roaming.json` honouring `XDG_CONFIG_HOME`). |
| `roaming.py` | Simulated US Roaming state machine: `VOTUSTEL (No Signal)` / `AT&TT (US Roaming)` carrier state, tariff accept/decline, quoted 24-hour cooldown, reset, and simulated Surprise Roaming Fee alert helpers. Stdlib-only; stores state only in `~/.config/votustel/roaming.json`; no network, subprocess or privilege calls. |
| `simulated.py` | The five simulated states (`connected`, `limited`, `maintenance`, `outage`, `no_signal`) with descriptions, `SIM-VTS-*` references and the simulated notice. Pure functions, seeded RNG where needed. |
| `netstate.py` | Real network probe: `ip -j addr`, `ip -j route show default`, `nmcli`, `iw`, `/proc/net/wireless`; parses interface state, addresses, default gateway, Wi-Fi SSID/signal and NetworkManager connectivity. Missing tools produce notes and `unknown`/`route-only`, never fabricated data. |
| `signal.py` | Real signal readings only: Wi-Fi quality/dBm, Ethernet link speed/duplex, ModemManager (`mmcli`) signal/operator when available. |
| `speedtest.py` | Real HTTPS measurements: N-byte GET download, N-byte POST upload, repeated small GET latency probes (one unmeasured warm-up), latency mean, jitter (mean absolute difference between consecutive samples) and loss (failed probes / total probes). Pluggable transport for tests; default uses Cloudflare public endpoints. Results carry a real-measurement notice and a separate, clearly satirical comment string. |
| `quickfix.py` | Real network details for Quick Fix: reuses `netstate.collect_real_state()` for active IP, gateway and Wi-Fi, reads DNS from `resolvectl`, `nmcli` or `/etc/resolv.conf`, and runs a direct TCP probe to check whether the internet answers. `restart_network_command()` returns `/usr/bin/pkexec /usr/bin/systemctl restart NetworkManager`. Missing data is shown as unavailable/No, never simulated. |
| `support.py` | Fictional queues (`residential`, `mobile`, `outages`, `billing`, `retention`), seeded wait times, queue tickets, keyword-based automated replies with the fixed footer `[Fictional automated reply. No real support agent or AI saw this message.]`, troubleshooting plans (including honest advice such as contacting a real provider or emergency services for life-threatening issues), and the simulated Point Nemo call screen (`PointNemoCall`, random agent status, `Call Dropped (Error: Whale Interference)`). Nothing is dialled. |
| `outage.py` | Deterministic fictional incident board (`SIM-INC-*`), and local Markdown report writer. The report is headed as simulated and appends a clearly separated real-connection section. |
| `toast.py` | Daily rotating satirical notification plan, dedupe marker, `notify-send` invocation. |
| `cli.py` | Argument parsing and terminal formatting, dispatched by `argv[0]` or `votustel <command>`. `votustel-status` has `--us-roaming`, `--accept-tariffs`, `--decline-tariffs`, `--roaming-status`, `--reset-roaming` and `--json`; `votustel-support` has `--call-point-nemo`. |

### GTK apps

- `apps/votustel_ui.py` centralises the PyGObject imports, CSS loading,
  header bar, "SIMULATED" banner, cards, key/value rows, buttons, pills and
  logo widget, resolving repo vs installed paths.
- `apps/votustel_network_status/app.py` (app id `org.votustel.NetworkStatus`):
  shows the real connection state and lets the user preview each simulated
  state with an unmistakable banner and simulated reference code. It also has
  the optional, off-by-default simulated US Roaming card: a toggle, a
  `(Simulated)` tariff dialog with Accept Tariffs / Decline Tariffs, a
  dismissible Surprise Roaming Fee banner driven by a random local timer, the
  simulated carrier/cooldown rows, and a **Reset US Roaming (Simulated)**
  button. It does not change NetworkManager state or any system setting;
  "simulated" never means "pretend to break the real network".
- `apps/votustel_support_centre/app.py` (`org.votustel.SupportCentre`):
  fictional queues, ticket joining, wait times, keyword chat and troubleshooting
  with the satire notice always visible. Its **Call International Call Centre
  (Point Nemo)** button opens a non-modal `(Simulated)` call window with the
  exact routing, ping and wait-time lines, a random agent status line, a
  delayed `Call Dropped (Error: Whale Interference)` message and a **Hang Up /
  Close** button. Nothing is dialled.
- `apps/votustel_speed_test/app.py` (`org.votustel.SpeedTest`): runs the real
  `SpeedTester` on a worker thread, shows download/upload/latency/jitter/loss
  as real measurements, and displays satirical commentary in a separately
  labelled area.
- `apps/votustel_quick_fix/app.py` (`org.votustel.QuickFix`): a small GTK 4 /
  libadwaita window with a **REAL** card (connection, IP address, gateway, DNS
  servers, Wi-Fi name, Wi-Fi signal, internet answers), a **DISPLAY ONLY** card
  explaining that these readings are read-only, a **Refresh** button and a
  **Restart network** button that runs the pkexec command above on a worker
  thread. Offline probes report No/unavailable; no simulated data is shown.

The GTK apps are compiled with `compileall` and covered indirectly by the core
tests, but were **not launched** in the cloud environment (no PyGObject/GTK 4
or display server). See [TESTING.md](TESTING.md).

### VOTUSTEL Updater (bundled companion app and separate package)

`votustel-updater` is a companion app for VOTUSTEL Linux. Since 1.0.2 its
files are bundled in the desktop package `votustel-desktop-kit`; the current
release version is 1.1.0 "Global Roaming" (asset
`votustel-desktop_1.1.0_all.deb`). The standalone `votustel-updater` package
remains for older systems and manual use. `scripts/build-iso.sh` installs
`votustel-desktop-kit` into the chroot so Quick Fix and the Updater are
present in the live session and in every Calamares-installed system; its
desktop entry, icon and `/usr/bin/votustel-updater` launcher are available in
the menu for every user, and it is in the dock favourites. It has no
background service or persistent daemon. The published 1.0.1 ISO carries
updater 1.0.1; the standalone updater in the current source tree is 1.1.0. Its source, icon,
launcher, desktop entry, AppStream metadata and documentation live in
`updater/`; the desktop package metadata is in `packages/votustel-desktop/`
with the kit copyright in `packages/votustel-desktop-kit/`, and
`scripts/build-deb.sh --updater-only` builds
`iso/votustel-updater_1.1.0_all.deb`. Its release-link constant points to
the `v1.1.0` release; the standalone package is on `updater-v1.1.0`.

- `updater/votustel_updater/core.py` is stdlib-only. It reads the installed
  VOTUSTEL version from the `votustel-desktop-kit` dpkg package, then the
  older `votustel-desktop` dpkg package, or from
  `/usr/lib/votustel/apps/votustel_core/identity.py` (or the source checkout's
  identity module). There is no hardcoded version fallback.
- `check_for_update` tries sources in order: (1) the GitHub releases API at
  `https://api.github.com/repos/DDRX7GR/votustel-linux/releases?per_page=30`;
  (2) the repository releases Atom feed at
  `https://github.com/DDRX7GR/votustel-linux/releases.atom`, outside the API
  rate limit; (3) the static JSON manifest hosted outside GitHub, at
  `https://votustel-updater-manifest-syg93f.freebuff.site/manifest.json` with
  the live preview URL
  `https://votustel-updater-manifest-syg93f-preview.freebuff.site/manifest.json`
  as the second manifest address (the preview environment is the currently
  published one; production is unpublished pending approval).
  `VOTUSTEL_UPDATER_RELEASES_URL`, `VOTUSTEL_UPDATER_ATOM_URL` and
  `VOTUSTEL_UPDATER_MANIFEST_URL` are test-only overrides for local mocked
  responses. The Atom feed and manifest are used only when the earlier source
  fails or lacks valid data.
  If the newest stable release version is older than or equal to the installed
  version, the result is `You are up to date` even when that release has no
  `.deb` asset (the original v1.0 release ships only the ISO). For a newer
  update it accepts only VOTUSTEL OS `.deb` assets: `votustel-desktop_<version>_all.deb`
  is preferred and `votustel_*` / `votustel-linux_*` packages are accepted from
  GitHub sources; unrelated `.deb` files, the updater-only `votustel-updater`
  package and `votustel-dev-cyber` are ignored. The manifest must name a
  `votustel-desktop` `.deb` and use an HTTPS asset URL.
- If the release version equals the installed version, the window shows
  `You are up to date` and hides the update controls; it does not download or
  install anything. It also shows which source answered. If it is newer and
  has an eligible `.deb`, the window shows the version number, the source that
  answered and the release notes. The checksum is read from the release notes
  for the GitHub sources, or from the manifest `sha256` field for the manifest
  source; if it is missing or ambiguous the update is refused. If every source
  fails, the window shows one calm message about rate limits or a blocked
  network.
- On user action the app downloads the `.deb` to a temporary directory and
  checks its SHA-256 with `hmac.compare_digest`. A mismatch deletes the file,
  reports the mismatch and stops; the installer is never called.
- A verified `.deb` is installed with only
  `pkexec apt-get install -y --no-install-recommends <path-to-.deb>`.
  PolicyKit asks for the admin password only at that point. The command does
  not use `--no-upgrade` (it would skip the installed VOTUSTEL package itself)
  or `--no-remove` (it would block the 1.0.1 + standalone Updater 1.0.2
  transition, where apt must remove the old `votustel-desktop` and
  `votustel-updater` packages through Breaks/Replaces). Only the local
  VOTUSTEL `.deb` is passed; no Ubuntu package is named, Ubuntu packages are
  left alone, and the app never runs `dist-upgrade` or `upgrade`, never
  changes APT sources or Ubuntu repositories, never runs an Ubuntu package
  upgrade, and leaves Ubuntu security updates to `unattended-upgrades` and the
  system updater.
- **Smart Anti-Bloat Updater (1.1.0).** `ROUTINE_UPDATE_INTERVAL_DAYS = 14`
  and `ISO_AGE_REMINDER_DAYS = 180`. User state lives in
  `${XDG_CONFIG_HOME:-~/.config}/votustel/updater.json` (`last_check`,
  `iso_reminder_dismissed_for`, `peripherals` Yes/No answers) and
  `pending_update.json` (queued update details); writes are atomic.
  `decide_app_update_check(manual=...)` allows a routine check at most once
  every 14 days and a manual **Check for updates** click always checks now;
  `record_check_time` stores the timestamp after a completed check.
- Ubuntu security updates are checked immediately on every run with
  `check_ubuntu_security_updates`: it runs Ubuntu's read-only `apt-check`
  helper (`/usr/lib/update-notifier/apt-check`) or, when that helper is
  missing, `apt-get -s upgrade` (simulation only). A warning banner appears
  when critical security patches are pending. No Ubuntu package is ever
  installed, downloaded or upgraded by the updater.
- `iso_age_reminder` reads `BUILD_DATE` from `/etc/votustel-release`
  (packaged from `config/overlay/etc/votustel-release`) and returns a soft,
  dismissible banner when the base image is over 180 days old. It never blocks
  an update check or an install.
- `updater/votustel_updater/drivers.py` is stdlib-only. It detects internal
  GPU, chipset, audio, Ethernet and Wi-Fi devices from `lspci -Dnn` and
  `/sys/bus/pci/devices`, queues only drivers that match detected internal
  hardware, and never queues absent hardware. `detect_chassis` uses
  `hostnamectl`, DMI, `/sys/class/dmi/id/chassis_type` codes 8, 9, 10, 14, 31
  and 32, and `/sys/class/power_supply/BAT*`; `--force-laptop`,
  `--force-desktop` and the UI mode switcher override it for testing.
  Desktop (Anti-Bloat Mode) keeps external/network peripheral entries
  unchecked by default and asks `Do you own a device from [Brand]?` with Yes /
  No saved in `updater.json`; Laptop (Mobility Mode) pre-checks them and the
  toolbar **Uncheck Drivers** button clears all optional drivers in one click.
  Driver entries are a checklist only: the updater never installs drivers.
- `save_pending_update` writes `pending_update.json` when a check finds an
  update or a download fails mid-transfer. `resume_pending_update` downloads
  the queued `.deb`, verifies its SHA-256 and stops before install;
  `install_verified_update` checks the SHA-256 again before calling the
  installer, so the installer never starts on a mismatch. The pending file is
  cleared after a successful install or when the user clicks **Dismiss**.
- No persistent daemon: `/usr/libexec/votustel-updater-resume` is a one-shot
  shell helper that exits at once unless `pending_update.json` exists, then
  runs `votustel-updater --resume-pending`. It is started by the login
  autostart entry `/etc/xdg/autostart/votustel-updater-resume.desktop` and by
  the NetworkManager dispatcher hook
  `/etc/NetworkManager/dispatcher.d/90-votustel-updater-resume` (only on
  `up`, `dhcp4-change`, `dhcp6-change` and `connectivity-change`). Both exit
  with no idle memory cost when nothing is pending. When a queued update
  resumes, the window shows `Signal restored — resuming queued update`,
  verifies the `.deb` SHA-256 and enables **Install update**.
- `updater/votustel_updater/app.py` is a GTK 4/libadwaita window
  (`org.votustel.Updater`) with an installed-version card, a manual
  **Check for updates** button, update card, driver-queue card, links card,
  a toolbar with the chassis mode switcher and **Uncheck Drivers**, and
  warning banners for Ubuntu security updates, the ISO age reminder and the
  queued-update resume message. On startup it runs the security check, the
  ISO reminder, a pending resume (when `pending_update.json` exists) or the
  paced routine VOTUSTEL check. It has no background service and no timer.
- The package installs `/usr/bin/votustel-updater`, the app (including
  `drivers.py`) under `/usr/lib/votustel-updater/`, the one-shot helper in
  `/usr/libexec/`, the autostart desktop entry in `/etc/xdg/autostart/`, the
  NetworkManager dispatcher hook in `/etc/NetworkManager/dispatcher.d/`, the
  desktop entry `org.votustel.Updater.desktop`, AppStream metainfo and the
  attached icon (`updater/votustel-updater.svg` and `.png`) in hicolor and
  pixmaps under both `org.votustel.Updater` and `votustel-updater` names. The
  package is architecture `all`, version `1.1.0` (the published 1.0.1 ISO
  ships 1.0.1), and appears in the applications menu for every user in the
  live and installed systems.

### Deliberate non-features

- No content moderation, keyword auto-bans, or filtering. `DATA_SAFETY_NOTE`
  in `identity.py` and the optional-tools docs say tools must be used only
  with permission.
- No fake modifications to NetworkManager, DNS, firewall or system settings.
- US Roaming never locks the screen, blocks login, changes system permissions
  or interrupts normal desktop use; it changes only the simulated carrier state
  inside VOTUSTEL apps and local config. Point Nemo never dials any real
  service.
- No analytics, telemetry, accounts, or network calls from the simulated
  support/outage features.

## 9. Signing and release engineering

This project does not have code-signing keys and does not sign packages. The
ISO's UEFI chain relies on Ubuntu's signed shim and GRUB from the archive.
Preview `.deb` files are unsigned; install them only if you built them
yourself or trust the source. `iso/SHA256SUMS.debs` and
`iso/*.iso.sha256` are plain integrity checks, not signatures.
