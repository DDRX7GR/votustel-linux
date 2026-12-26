# Upstream licences and attribution notes

VOTUSTEL Linux is a derivative distribution. The original VOTUSTEL code is MIT
and the original VOTUSTEL artwork is CC BY-SA 4.0, but the operating system it
builds is made of Ubuntu 24.04 LTS packages under their own upstream licences.
This page records the main upstream projects and how VOTUSTEL uses them.

## Ubuntu 24.04 LTS (noble)

- **Owner:** Canonical Ltd. and Ubuntu contributors.
- **Licences:** mixed. The base system and many packages are GPL-2.0-only,
  GPL-2.0-or-later, GPL-3.0-or-later, LGPL-2.1-or-later, MIT, BSD-2/3-Clause,
  Apache-2.0, or MPL-2.0. Each installed package carries its licence in
  `/usr/share/doc/<package>/copyright` on the built system.
- **Trademarks:** "Ubuntu", the Ubuntu logo and "Canonical" are trademarks of
  Canonical Ltd. VOTUSTEL uses the Ubuntu archive and reports
  `ID=votustel`, `ID_LIKE="ubuntu debian"` and `UBUNTU_CODENAME=noble` in
  `/etc/os-release` for a coherent identity and tool compatibility. Ubuntu
  logos are not used as VOTUSTEL branding (About-page and launcher logos are
  replaced with original VOTUSTEL artwork), and VOTUSTEL is not endorsed by
  Canonical. The Ubuntu name appears in VOTUSTEL documentation and package
  metadata only to describe the base and keep required attribution.
- **Redistribution:** packages are fetched from the official archive at build
  time; this repository does not bundle Ubuntu packages.
- **Sources:** Ubuntu source packages are available from the archive (`deb-src`
  entries) and at https://launchpad.net/ubuntu.

## GNOME 46

- **Owner:** The GNOME Project and contributors.
- **Licences:** GNOME Shell, gnome-session, gnome-control-center, Nautilus,
  GNOME Terminal, GNOME Text Editor, GNOME Software and related apps are
  predominantly GPL-2.0-or-later; libraries such as GTK 4, libadwaita and
  GLib are LGPL-2.1-or-later. Individual files carry their own notices.
- **Trademarks:** GNOME is a trademark of the GNOME Foundation. VOTUSTEL is not
  affiliated with or endorsed by the GNOME Foundation.
- **Use here:** unmodified Ubuntu GNOME packages from the archive, configured
  with VOTUSTEL dconf defaults, a derived GNOME Shell/GTK theme, original
  wallpapers, icons, start page and browser bookmarks.

## GTK 4, libadwaita and PyGObject

- GTK 4 and libadwaita: LGPL-2.1-or-later (some parts MIT/BSD-style).
- PyGObject (`python3-gi`): LGPL-2.1-or-later.
- VOTUSTEL's GTK apps are Python programs that link against these libraries at
  runtime; the libraries are installed from Ubuntu (`gir1.2-gtk-4.0`,
  `gir1.2-adw-1`, `python3-gi`) and are not bundled in this repository.

## Yaru theme (the only vendored upstream code in this repo)

`branding/themes/Votustel-Dark/gnome-shell/gnome-shell.css` is derived from
the Yaru GNOME Shell theme, specifically the compiled `gnome-shell.css` from
Ubuntu 24.04's `yaru-theme-gnome-shell` package (version 24.04.2-0ubuntu1),
with original VOTUSTEL overrides appended at the end.

`branding/themes/Votustel-Dark/gtk-3.0/gtk.css`, `gtk-dark.css` and the
matching `gtk-4.0/` files are small VOTUSTEL-authored wrappers that import
Yaru-dark's stylesheet from `resource:///com/ubuntu/themes/Yaru-dark/` and add
the VOTUSTEL teal accent overrides. At image build time `chroot-setup.sh`
copies the installed `gtk.gresource` from `/usr/share/themes/Yaru-dark/` into
`/usr/share/themes/Votustel-Dark/`; the Yaru resource itself is not vendored
in this repository.

- **Upstream:** Yaru theme, by the Ubuntu community and Canonical design.
- **Upstream licence:** GPL-3.0-or-later (theme code); Yaru artwork is
  generally CC BY-SA 4.0. The derived CSS file is therefore distributed under
  GPL-3.0-or-later.
- **Files kept with the derived work:**
  - `branding/themes/Votustel-Dark/NOTICE.md` — provenance, licence and a
    summary of changes.
  - `branding/themes/Votustel-Dark/COPYING-GPL-3` — the GNU GPL v3 text.
- **Corresponding source:** the upstream Yaru source is available from Ubuntu's
  archive (`apt-get source yaru-theme` on Ubuntu 24.04) and from
  https://github.com/ubuntu/yaru. The unmodified base CSS is available by
  extracting `yaru-theme-gnome-shell`; the VOTUSTEL changes are the block
  appended below the original content, marked `VOTUSTEL - No Signal`. For GTK,
  the Yaru-dark `gtk.gresource` comes from the installed `yaru-theme-gtk`
  package and is only copied beside the VOTUSTEL wrapper CSS at build time.
- **GDM greeter theme resource:** `scripts/brand-gdm-theme.sh` extracts the
  compiled greeter resource from the installed `yaru-theme-gnome-shell`
  package, appends the VOTUSTEL `#lockDialogGroup` wallpaper rule to its CSS,
  embeds the VOTUSTEL background PNG, recompiles
  `/usr/share/votustel/branding/gdm-theme.gresource`, and selects it through
  the `gdm-theme.gresource` alternative. That generated resource contains Yaru
  CSS and is therefore distributed in the built image under GPL-3.0-or-later;
  the Yaru resource itself is not vendored here and its source is available
  from the Ubuntu archive / https://github.com/ubuntu/yaru.
- **Why not vendor all of Yaru?** Only the derived GNOME Shell CSS and the
  small GTK wrapper CSS live in this repository; the Yaru GTK resources, GDM
  greeter resource and icon theme are installed unmodified from Ubuntu
  packages (`yaru-theme-gtk`, `yaru-theme-icon`,
  `yaru-theme-gnome-shell`), so this repository does not need to carry their
  source.

## Plymouth, GRUB, shim, casper and Calamares

| Project | Role in VOTUSTEL | Licence (upstream) | VOTUSTEL changes |
| --- | --- | --- | --- |
| Plymouth | Boot splash | GPL-2.0-or-later | Original VOTUSTEL `votustel.plymouth` theme file, watermark and 12 SVG spinner frames under `branding/plymouth/` (CC BY-SA 4.0). Uses the upstream `two-step` plugin. |
| GRUB 2 | BIOS El Torito and UEFI bootloader | GPL-3.0-or-later | Original VOTUSTEL `branding/grub/theme.txt` and background, plus `config/iso/grub.cfg` and `loopback.cfg`. GRUB binaries come from Ubuntu. |
| shim | UEFI first-stage loader | BSD-3-Clause-like (shim); signed binaries redistributed by Canonical | Unmodified from Ubuntu `shim-signed`, placed on the ISO's appended ESP as `BOOTX64.EFI` with `mmx64.efi`. |
| GRUB EFI signed (`gcdx64.efi.signed`) | UEFI second stage | GPL-3.0-or-later, signed by Canonical | Unmodified from Ubuntu `grub-efi-amd64-signed`, placed as `grubx64.efi` on the ESP. |
| casper | Live session boot hooks | GPL-2.0-or-later | No code changes. VOTUSTEL supplies `/etc/casper.conf`. |
| Calamares | Installer | GPL-3.0-or-later | Original configuration and branding under `config/overlay/etc/calamares/` and `branding/calamares/`. Calamares binaries come from Ubuntu; removed from the installed target by `packages.conf`. |
| initramfs-tools, systemd, dconf, NetworkManager, PipeWire, BlueZ, CUPS | Base services | GPL-2.0/3.0, LGPL-2.1+, MIT/BSD-style | Configured through overlay files and chroot commands; binaries unmodified from Ubuntu. |

The GRUB and shim components on the ISO are the signed Ubuntu binaries. This
project does not have its own UEFI signing key and does not modify signed
binaries.

## Fonts

- **Cantarell** (`fonts-cantarell`): SIL Open Font License 1.1. Default
  VOTUSTEL interface and document font (`Cantarell 11`).
- **DejaVu** (`fonts-dejavu-core`): DejaVu Fonts Licence (Bitstream Vera
  derivative), permissive. Default VOTUSTEL monospace font
  (`DejaVu Sans Mono 12`).
- **Ubuntu font family** (`fonts-ubuntu`): Ubuntu Font Licence 1.0. Remains
  installed as a dependency of Ubuntu packages and for applications that
  request it; the VOTUSTEL wordmark itself is an original VOTUSTEL SVG, not
  the Ubuntu font.
- **Noto Color Emoji** (`fonts-noto-color-emoji`): SIL Open Font License 1.1.

Fonts are installed unmodified from the Ubuntu archive.

## Optional development and cybersecurity set

See [SECURITY-TOOLS.md](SECURITY-TOOLS.md) for the 25 packages and their roles.
Licence highlights:

- Python (PSF-2.0), Git (GPL-2.0-only), OpenSSH client (BSD-style), tmux
  (ISC), jq (MIT/CC BY-SA for docs), vim (Vim licence, GPL-compatible),
  binwalk (MIT).
- Wireshark: GPL-2.0-or-later. Nmap: Nmap Public Source Licence (GPL-2.0
  compatible for the bundled version; check its `--with-zenmap`/NPSL terms if
  redistributing). tcpdump: BSD-3-Clause.
- Docker Engine (`docker.io`): Apache-2.0; `docker-compose-v2`: Apache-2.0.
- VirtualBox guest utilities: GPL-2.0 (the upstream VirtualBox Guest Additions
  have additional terms; the Ubuntu-patched `virtualbox-guest-utils` packages
  are installed unmodified).
- GNU build and debug tools (`build-essential`, gdb, strace, ltrace, mtr,
  traceroute): GPL/LGPL/BSD-style; see package copyright files.

They are installed from Ubuntu only when you opt in; none are bundled here.

## What VOTUSTEL adds on top

Original work owned by the VOTUSTEL contributors:

- The VOTUSTEL name, fictional brand, mark, wordmark, app icons, wallpapers,
  GRUB/Calamares/Plymouth artwork and their rendered PNGs (CC BY-SA 4.0).
- All Python code under `apps/`, `bin/`, `scripts/`, `tests/` and build/config
  files (MIT, except the upstream Yaru-derived CSS and quoted licence texts).
- Documentation in this repository (MIT, except quoted licence texts and the CC
  BY-SA legal code in `LICENSE-ARTWORK`).

Upstream projects remain under their own licences; nothing here claims
ownership of Ubuntu, GNOME, Yaru, GRUB, shim, Calamares, Plymouth or any other
third-party work.
