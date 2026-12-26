#!/usr/bin/env bash
# Run INSIDE the VOTUSTEL build chroot by scripts/build-iso.sh.
# Do not run directly on your host. It configures locale, caches, dconf,
# Plymouth, GRUB's BIOS El Torito image and the casper initramfs.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
export LC_ALL=C.UTF-8

echo "[chroot] configuring locale and timezone"
locale-gen en_AU.UTF-8 en_US.UTF-8 >/dev/null
update-locale LANG=en_AU.UTF-8 >/dev/null
ln -snf /usr/share/zoneinfo/Australia/Sydney /etc/localtime
printf 'Australia/Sydney\n' > /etc/timezone

echo "[chroot] enabling desktop services"
systemctl enable NetworkManager.service systemd-resolved.service gdm3.service bluetooth.service cups.service >/dev/null 2>&1 || true
systemctl set-default graphical.target >/dev/null 2>&1 || true

# DNS: NetworkManager hands DNS settings to systemd-resolved in the live session
# and on the installed system. Point /etc/resolv.conf at resolved's stub file
# (the standard Ubuntu desktop layout); build-iso.sh preserves this symlink.
echo "[chroot] pointing /etc/resolv.conf at systemd-resolved"
ln -sf ../run/systemd/resolve/stub-resolv.conf /etc/resolv.conf

# Overlay files are copied with the build user's ownership, and cp -a can copy
# a restrictive mode from the checkout onto /etc itself. /etc must stay
# root:root 0755: non-root system users (polkitd, systemd-resolve, ...) cannot
# read their configuration from a 0700 /etc, which makes polkit.service fail.
chown root:root /etc
chmod 0755 /etc
chown root:root /etc/polkit-1
chmod 0755 /etc/polkit-1

# Overlay files are copied with the build user's ownership. These two files are
# read by system services (NetworkManager, polkitd) and must stay root-owned.
for f in /etc/NetworkManager/conf.d/10-globally-managed-devices.conf \
         /etc/polkit-1/rules.d/44-votustel-live.rules; do
    if [ -e "$f" ]; then
        chown root:root "$f"
        chmod 0644 "$f"
    fi
done

# GDM runs the greeter as gnome-session on a private dbus-run-session bus,
# where org.freedesktop.systemd1 cannot be activated. gnome-session then uses
# its builtin service manager, which looks up required components such as
# org.gnome.Shell and org.gnome.SettingsDaemon.* as .desktop files in
# XDG_DATA_DIRS. GDM puts /usr/share/gdm/greeter first, so stage copies of
# those files there (with X-GNOME-HiddenUnderSystemd removed) to let the
# greeter start. Do not touch the originals used by logged-in user sessions.
echo "[chroot] staging GDM greeter session components"
install -d /usr/share/gdm/greeter/applications
if [ -f /usr/share/applications/org.gnome.Shell.desktop ]; then
    sed '/^X-GNOME-HiddenUnderSystemd=/d' /usr/share/applications/org.gnome.Shell.desktop \
        > /usr/share/gdm/greeter/applications/org.gnome.Shell.desktop
    chmod 0644 /usr/share/gdm/greeter/applications/org.gnome.Shell.desktop
fi
for component in /etc/xdg/autostart/org.gnome.SettingsDaemon.*.desktop; do
    [ -f "$component" ] || continue
    dest="/usr/share/gdm/greeter/applications/$(basename "$component")"
    sed '/^X-GNOME-HiddenUnderSystemd=/d' "$component" > "$dest"
    chmod 0644 "$dest"
done

# Overlay files under /usr/share are copied with the build user's ownership.
# Keep them root-owned so the installed user (usually uid 1000) cannot modify
# system themes, icons or launch entries.
echo "[chroot] fixing ownership of staged theme, icon and desktop files"
for d in /usr/share/themes/Votustel-Dark /usr/share/icons/Votustel \
         /usr/share/icons/hicolor/scalable/apps /usr/share/votustel \
         /usr/lib/votustel /usr/lib/votustel-updater \
         /usr/share/backgrounds/votustel /usr/share/applications \
         /usr/share/pixmaps /usr/share/gnome-background-properties \
         /usr/share/epiphany-browser /usr/share/plymouth/themes/votustel \
         /usr/share/grub/themes/votustel /boot/grub/themes/votustel /etc/skel; do
    [ -e "$d" ] && chown -R root:root "$d"
done

# Keep the installer wrapper root-owned and executable; the desktop entry
# runs it through pkexec.
if [ -e /usr/libexec/votustel-installer ]; then
    chown root:root /usr/libexec /usr/libexec/votustel-installer
    chmod 0755 /usr/libexec /usr/libexec/votustel-installer
fi

# Votustel-Dark's GTK CSS imports the Yaru-dark stylesheet from Yaru's
# gresource. Copy the gresource next to our CSS so GTK can register it when
# the Votustel-Dark theme is selected. The Yaru resources and licence stay
# untouched under /usr/share/themes/Yaru-dark.
echo "[chroot] installing Votustel-Dark GTK theme resources"
for version in 3.0 4.0; do
    src="/usr/share/themes/Yaru-dark/gtk-$version/gtk.gresource"
    if [ -f "$src" ]; then
        install -d "/usr/share/themes/Votustel-Dark/gtk-$version"
        install -m 0644 "$src" "/usr/share/themes/Votustel-Dark/gtk-$version/gtk.gresource"
    fi
done
chown -R root:root /usr/share/themes/Votustel-Dark

# Rename the Ubuntu GNOME sessions for GDM's session chooser and login screen.
# Keep the filenames, Exec lines and DesktopNames=ubuntu so GNOME's Ubuntu
# session mode, dconf OnlyShowIn=ubuntu rules and Ubuntu Dock still load.
echo "[chroot] branding GNOME session names"
for f in /usr/share/wayland-sessions/ubuntu*.desktop /usr/share/xsessions/ubuntu*.desktop; do
    [ -f "$f" ] || continue
    sed -i \
        -e 's/^Name=Ubuntu on Wayland$/Name=VOTUSTEL Linux on Wayland/' \
        -e 's/^Name=Ubuntu on Xorg$/Name=VOTUSTEL Linux on Xorg/' \
        -e 's/^Name=Ubuntu$/Name=VOTUSTEL Linux/' \
        -e 's/^Comment=This session logs you into Ubuntu$/Comment=This session logs you into VOTUSTEL Linux/' \
        "$f"
done

# Hide Calamares's own "Install System" launcher; VOTUSTEL ships its own
# branded installer launcher in /usr/share/applications/org.votustel.Installer.desktop.
if [ -f /usr/share/applications/calamares.desktop ] && \
   ! grep -q '^NoDisplay=' /usr/share/applications/calamares.desktop; then
    printf '\nNoDisplay=true\n' >> /usr/share/applications/calamares.desktop
fi

echo "[chroot] updating desktop, icon, font and MIME caches"
gtk-update-icon-cache -f -t /usr/share/icons/Votustel >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t /usr/share/icons/hicolor >/dev/null 2>&1 || true
update-desktop-database -q /usr/share/applications || true
update-mime-database /usr/share/mime >/dev/null 2>&1 || true
fc-cache -f >/dev/null 2>&1 || true

echo "[chroot] compiling system dconf databases"
dconf update

echo "[chroot] selecting the VOTUSTEL Plymouth theme"
# Ubuntu 24.04's plymouth package has no plymouth-set-default-theme command.
# The initramfs-tools Plymouth hook reads the default.plymouth alternative,
# so register the theme and make it the active alternative directly.
update-alternatives --install /usr/share/plymouth/themes/default.plymouth \
    default.plymouth /usr/share/plymouth/themes/votustel/votustel.plymouth 500
update-alternatives --set default.plymouth \
    /usr/share/plymouth/themes/votustel/votustel.plymouth
install -d /etc/initramfs-tools/conf.d
printf 'FRAMEBUFFER=y\n' > /etc/initramfs-tools/conf.d/votustel-splash.conf

echo "[chroot] building the BIOS El Torito GRUB image"
# Embed the modules the ISO GRUB config needs so the BIOS core image can read
# the ISO, find grub.cfg, load the font/theme and boot the kernel from any
# firmware, without relying on module autoloading or a separate search pass.
grub-mkimage \
    --directory /usr/lib/grub/i386-pc \
    --prefix /boot/grub \
    --output /tmp/votustel-eltorito.img \
    --format i386-pc-eltorito \
    --compression auto \
    biosdisk iso9660 part_msdos part_gpt fat ext2 normal boot linux \
    configfile loopback search search_fs_file search_fs_uuid search_label \
    font gfxterm gfxterm_background gfxmenu png test all_video terminal

echo "[chroot] regenerating initramfs (includes the casper hook and /etc/casper.conf)"
update-initramfs -c -k all >/dev/null

echo "[chroot] resetting machine identity for a clean live boot"
: > /etc/machine-id
rm -f /var/lib/dbus/machine-id
ln -s /etc/machine-id /var/lib/dbus/machine-id
rm -f /var/lib/systemd/random-seed /var/lib/urandom/random-seed

echo "[chroot] removing the build-time policy-rc.d and cleaning apt caches"
rm -f /usr/sbin/policy-rc.d
apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*.deb

echo "[chroot] setup complete"
