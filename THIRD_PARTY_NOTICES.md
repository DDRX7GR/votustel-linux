# Third-party notices and upstream licences

VOTUSTEL Linux is an independent project built on Ubuntu 24.04 LTS. It is not
affiliated with or endorsed by Canonical, the GNOME Foundation, or any real
telecommunications provider. VOTUSTEL, its logo, its wordmark, its icon set and
its wallpapers are original works created for this project (see
`LICENSE-ARTWORK`). "Vodafone", "Optus", "Telstra" and other real brand names
belong to their respective owners and are only mentioned in documentation to
state clearly that this project is not connected to them.

## What this repository contains

| Part | Licence | Notes |
| --- | --- | --- |
| Original code in `apps/`, `bin/`, `scripts/`, `tests/`, `config/`, `packages/`, `Makefile` | MIT (`LICENSE`) | Original VOTUSTEL source. |
| Original artwork: `branding/logo/`, `branding/icons/`, `branding/wallpapers/`, `branding/plymouth/`, `branding/grub/`, `branding/calamares/`, `branding/pixmaps/`, `branding/generated/`, `config/start/` | CC BY-SA 4.0 (`LICENSE-ARTWORK`) | Original SVGs, the PNGs rendered from them, and the local VOTUSTEL start page artwork. |
| `branding/themes/Votustel-Dark/gnome-shell/gnome-shell.css` | GPL-3.0-or-later | Derived from the Yaru GNOME Shell theme's compiled CSS and modified with VOTUSTEL colour overrides. See `branding/themes/Votustel-Dark/NOTICE.md` and `COPYING-GPL-3`. |
| `branding/themes/Votustel-Dark/gtk-3.0/*.css`, `gtk-4.0/*.css` | GPL-3.0-or-later | VOTUSTEL wrapper CSS importing Yaru-dark's GPL stylesheet from the Yaru `gtk.gresource` (copied from Ubuntu's installed `yaru-theme-gtk` at build time) and adding teal accent overrides. See `branding/themes/Votustel-Dark/NOTICE.md`. |
| Build-time `/usr/share/votustel/branding/gdm-theme.gresource` | GPL-3.0-or-later | Compiled by `scripts/brand-gdm-theme.sh` from Ubuntu's installed Yaru greeter gresource (`yaru-theme-gnome-shell`) with a VOTUSTEL wallpaper rule and embedded `gdm-background.png`. Not vendored in this repository. |
| `branding/themes/Votustel-Dark/COPYING-GPL-3` | GPL-3.0 | Upstream licence text copied verbatim from the Yaru source package. |
| Documentation (`README.md`, `BUILDING.md`, `docs/`, notices) | MIT for text, except quoted licence texts | Licence texts remain under their own terms. |

## Software installed from Ubuntu 24.04 at build time

The ISO build installs unmodified Ubuntu 24.04 LTS packages from the official
Ubuntu archive. Those packages are **not redistributed in this repository**;
they are fetched by `debootstrap` and `apt-get` when you run the build. Their
licences are the upstream licences recorded in each package's
`/usr/share/doc/<package>/copyright` on the built system.

The main components installed by `packages/lists/` include:

- **Ubuntu base and packages** - Canonical Ltd. and contributors; mixed free
  licences (GPL-2.0/3.0, LGPL, MIT, Apache-2.0, permissive). Ubuntu is a
  trademark of Canonical Ltd.
- **Linux kernel** (`linux-image-generic`) - GPL-2.0-only.
- **GNOME** (`gnome-shell`, `gnome-session`, `gnome-control-center`, Nautilus,
  GNOME Terminal, Text Editor, Software, etc.) - GPL-2.0-or-later and
  LGPL-2.0-or-later, plus permissive licences for some parts. GNOME is a
  trademark of the GNOME Foundation.
- **GTK 4 and libadwaita** - LGPL-2.1-or-later.
- **PyGObject** (`python3-gi`) - LGPL-2.1-or-later.
- **Yaru theme** (`yaru-theme-gtk`, `yaru-theme-icon`,
  `yaru-theme-gnome-shell`) - GPL-3.0-or-later / CC BY-SA 4.0 (Ubuntu
  Artwork). VOTUSTEL ships the derived `Votustel-Dark` GNOME Shell theme and
  GTK 3/GTK 4 overrides on the Yaru-dark base; their notices are in
  `branding/themes/Votustel-Dark/`. See `docs/UPSTREAM-LICENCES.md`.
- **Plymouth** (`plymouth`, `plymouth-themes`) - GPL-2.0-or-later.
- **GRUB, shim and signed bootloaders** (`grub-common`, `grub-pc-bin`,
  `grub-efi-amd64-bin`, `grub-efi-amd64-signed`, `shim-signed`) - GPL-3.0-or-later
  and GPL-2.0-or-later (GRUB); shim is BSD-3-Clause-like; the Microsoft-signed
  binaries are redistributed by Canonical under their upstream terms.
  `shim-signed` and `grub-efi-amd64-signed` are installed from the Ubuntu
  archive at build time.
- **casper, Calamares, initramfs-tools, squashfs-tools, systemd, NetworkManager,
  PipeWire, BlueZ, CUPS, PipeWire, Mesa, PulseAudio compatibility layers** -
  mostly GPL/LGPL/BSD-style; see each package's copyright file.
- **Fonts**: Cantarell (`fonts-cantarell`, SIL Open Font License 1.1),
  DejaVu (`fonts-dejavu-core`, Bitstream Vera / DejaVu licence), Ubuntu font
  family (`fonts-ubuntu`, Ubuntu Font Licence 1.0, retained as an Ubuntu
  dependency), Noto Color Emoji (`fonts-noto-color-emoji`, SIL Open Font
  License 1.1).
- **Optional dev/cyber set** (`packages/lists/90-dev-cyber.list`): Python, Git,
  OpenSSH, Wireshark (GPL-2.0-or-later), Nmap (Nmap Public Source Licence /
  GPL-2.0), tcpdump (BSD-3-Clause), Docker (Apache-2.0), VirtualBox guest
  utilities (GPL-2.0), and GNU tools. Not installed in the default image.

## External services used at runtime

- **Speed Test app and `votustel-speedtest`** contact Cloudflare's public speed
  test endpoints (`speed.cloudflare.com/__down` and `/__up`) over HTTPS. No
  account or API key is used. Cloudflare is not affiliated with this project;
  see Cloudflare's terms and privacy policy before relying on it. You can
  point the CLI at another compatible endpoint with
  `votustel-speedtest --server URL` (for example a self-hosted LibreSpeed
  server's base URL); the app uses the default Cloudflare endpoints.
- **`votustel-toast`** calls the desktop's own `notify-send` (libnotify) to
  show a clearly labelled, low-urgency satirical notification. Real system
  notifications are not intercepted or suppressed.
- **`votustel-support`, `votustel-outage`, `votustel status` and the desktop
  apps** make no network requests for their simulated content. Support replies
  are generated by a small local keyword script in `apps/votustel_core/support.py`.

## Trademark statement

VOTUSTEL is a fictional brand created for parody. No real telecommunications
provider has sponsored, approved, or contributed to this project. If you
believe a piece of artwork infringes a mark, open an issue and it will be
reviewed and, where appropriate, replaced.
