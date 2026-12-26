#!/usr/bin/env bash
# Build the VOTUSTEL Linux 1.0.1 "kit" live/installer ISO (amd64, hybrid BIOS/UEFI).
#
# Usage:
#   scripts/build-iso.sh --prepare            no root needed: render assets and
#                                             assemble the overlay in build/overlay
#   sudo scripts/build-iso.sh                 full ISO build (needs root and tools)
#   sudo scripts/build-iso.sh --with-dev-cyber  full ISO plus optional dev/cyber tools
#   scripts/build-iso.sh --clean              remove build/ intermediate files
#
# Options:
#   --no-render        do not run scripts/render-assets.sh (uses existing PNGs)
#   --with-dev-cyber   add packages/lists/90-dev-cyber.list and the
#                      votustel-dev-cyber metapackage to the image
#   --resume           reuse an existing build/chroot from an interrupted run
#                      and skip debootstrap and apt-get install
#   -h, --help         show this help
#
# Environment:
#   VOTUSTEL_UBUNTU_MIRROR           default http://archive.ubuntu.com/ubuntu
#   VOTUSTEL_UBUNTU_SECURITY_MIRROR  default http://security.ubuntu.com/ubuntu
#   SOURCE_DATE_EPOCH                default 1767225600 (2026-01-01T00:00:00Z)
#
# Host requirements for a full build (Ubuntu 24.04+):
#   sudo apt-get install -y debootstrap squashfs-tools xorriso dosfstools mtools \
#        rsync dpkg-dev ubuntu-keyring libglib2.0-bin libglib2.0-dev-bin
# Full builds need root, about 12 GiB free disk, and network access.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="1.0.1"
ISO_NAME="VOTUSTEL-Linux-1.0.1-amd64.iso"
ISO_LABEL="VOTUSTEL 1.0.1 amd64"
MIRROR="${VOTUSTEL_UBUNTU_MIRROR:-http://archive.ubuntu.com/ubuntu}"
SECURITY_MIRROR="${VOTUSTEL_UBUNTU_SECURITY_MIRROR:-http://security.ubuntu.com/ubuntu}"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1767225600}"

MODE="build"
WITH_DEV_CYBER=0
DO_RENDER=1
RESUME=0
BUILD="$ROOT/build"
CHROOT="$BUILD/chroot"
WORK="$BUILD/work"
ISODIR="$BUILD/iso-root"
OUTDIR="$ROOT/iso"
LOG_DIR="$BUILD/logs"
MOUNTS_DONE=0
KEYRING="/usr/share/keyrings/ubuntu-archive-keyring.gpg"

usage() {
    sed -n '2,27p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

log() {
    printf '\n==> %s\n' "$*"
}

die() {
    echo "build-iso: ERROR: $*" >&2
    exit 1
}

for arg in "$@"; do
    case "$arg" in
        --prepare) MODE="prepare" ;;
        --clean) MODE="clean" ;;
        --with-dev-cyber) WITH_DEV_CYBER=1 ;;
        --resume) RESUME=1 ;;
        --no-render) DO_RENDER=0 ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "unknown option: $arg" ;;
    esac
done

cleanup_mounts() {
    set +e
    if [[ "$MOUNTS_DONE" == "1" ]]; then
        # Lazy unmount detaches the whole rbind subtree (including pts, shm,
        # mqueue and cgroup mounts) before the chroot is removed or squashed.
        umount -l "$CHROOT/dev" 2>/dev/null
        umount -l "$CHROOT/proc" 2>/dev/null
        umount -l "$CHROOT/sys" 2>/dev/null
        MOUNTS_DONE=0
    fi
}
trap cleanup_mounts EXIT
trap 'cleanup_mounts; exit 130' INT TERM

# ---------------------------------------------------------------------------
# --clean and --prepare never need root.
# ---------------------------------------------------------------------------
if [[ "$MODE" == "clean" ]]; then
    case "$BUILD" in
        "$ROOT/build") ;;
        *) die "refusing to clean unexpected path: $BUILD" ;;
    esac
    rm -rf -- "$BUILD"
    echo "build-iso: removed $BUILD (built artifacts in iso/ were left untouched)"
    exit 0
fi

if [[ "$MODE" == "prepare" ]]; then
    mkdir -p "$BUILD"
    if [[ "$DO_RENDER" == "1" ]]; then
        log "Rendering original SVG assets to PNG (branding/generated)"
        bash "$ROOT/scripts/render-assets.sh"
    else
        log "Skipping asset rendering (--no-render)"
    fi
    log "Assembling the live overlay (no root required)"
    bash "$ROOT/scripts/assemble-overlay.sh" "$BUILD/overlay" --live
    log "Compiling Python sources to check syntax"
    python3 -m compileall -q "$ROOT/apps" "$ROOT/scripts" "$ROOT/tests"
    log "Prepare stage complete"
    cat <<EOF
Overlay ready at: $BUILD/overlay
Full ISO build is the next step on a machine with root and the build tools:
  sudo apt-get install -y debootstrap squashfs-tools xorriso dosfstools mtools rsync dpkg-dev ubuntu-keyring libglib2.0-bin libglib2.0-dev-bin
  sudo scripts/build-iso.sh
Preview packages (optional, no root needed):
  scripts/build-deb.sh
EOF
    exit 0
fi

# ---------------------------------------------------------------------------
# Full build starts here.
# ---------------------------------------------------------------------------
if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
    die "a full ISO build needs root (debootstrap, chroot, mount). Re-run with sudo, or use 'scripts/build-iso.sh --prepare' without root."
fi

log "Checking host build tools and prerequisites"
missing=()
for tool in debootstrap chroot mountpoint mksquashfs xorriso mcopy rsync dpkg-deb awk sed find sort cp gresource glib-compile-resources update-alternatives readlink; do
    command -v "$tool" >/dev/null 2>&1 || missing+=("$tool")
done
if ! command -v mkfs.fat >/dev/null 2>&1 && ! command -v mkfs.vfat >/dev/null 2>&1; then
    missing+=("mkfs.fat (dosfstools)")
fi
if [[ ${#missing[@]} -gt 0 ]]; then
    printf 'build-iso: missing host tools: %s\n' "${missing[*]}" >&2
    cat >&2 <<'EOF'
Install them on Ubuntu 24.04 with:
  sudo apt-get install -y debootstrap squashfs-tools xorriso dosfstools mtools rsync dpkg-dev ubuntu-keyring libglib2.0-bin libglib2.0-dev-bin
EOF
    exit 1
fi
[[ -f "$KEYRING" ]] || die "missing $KEYRING; install the ubuntu-keyring package"
MKFS_FAT="$(command -v mkfs.fat || command -v mkfs.vfat)"

avail_kb="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
if [[ -z "$avail_kb" || "$avail_kb" -lt 12000000 ]]; then
    die "not enough free disk space under $ROOT (need about 12 GiB; have $((avail_kb / 1024)) MiB)"
fi

mkdir -p "$LOG_DIR" "$WORK" "$OUTDIR"

if [[ "$DO_RENDER" == "1" ]]; then
    log "Stage 0/8: rendering original SVG assets to PNG"
    bash "$ROOT/scripts/render-assets.sh"
else
    log "Stage 0/8: skipping asset rendering (--no-render)"
fi

log "Stage 1-2/8: assembling the live overlay"
bash "$ROOT/scripts/assemble-overlay.sh" "$BUILD/overlay" --live

log "Stage 3/8: debootstrap Ubuntu 24.04 LTS (noble) minimal root"
if [[ "$RESUME" == "1" ]]; then
    [[ -d "$CHROOT/etc" && -x "$CHROOT/usr/bin/python3" ]] \
        || die "--resume needs an existing build/chroot from an earlier run (not found in $CHROOT)"
    echo "    --resume: keeping the existing chroot; debootstrap and apt install are skipped"
    rm -rf "$ISODIR" "$WORK"
    mkdir -p "$WORK"
    rm -f "$CHROOT/tmp/votustel-chroot-setup.sh" "$CHROOT/tmp/votustel-eltorito.img" \
          "$CHROOT/tmp/votustel-dev-cyber.deb" \
          "$CHROOT/tmp/votustel-desktop_1.0.1_all.deb" "$CHROOT/tmp/votustel-updater_1.0.2_all.deb"
    # The chroot may have been left without a resolver or policy-rc.d by an interruption.
    [[ -f "$CHROOT/usr/sbin/policy-rc.d" ]] || { printf '#!/bin/sh\nexit 101\n' > "$CHROOT/usr/sbin/policy-rc.d"; chmod 0755 "$CHROOT/usr/sbin/policy-rc.d"; }
    rm -f "$CHROOT/etc/resolv.conf"
    cp -L /etc/resolv.conf "$CHROOT/etc/resolv.conf"
else
    rm -rf "$CHROOT" "$ISODIR"
    if ! debootstrap --arch=amd64 --variant=minbase --components=main,universe \
            --keyring="$KEYRING" noble "$CHROOT" "$MIRROR" >"$LOG_DIR/debootstrap.log" 2>&1; then
        tail -n 60 "$LOG_DIR/debootstrap.log" >&2
        die "debootstrap failed (log: $LOG_DIR/debootstrap.log)"
    fi

    cat > "$CHROOT/etc/apt/sources.list" <<EOF
# VOTUSTEL Linux build sources (Ubuntu 24.04 LTS noble)
deb $MIRROR noble main restricted universe multiverse
deb $MIRROR noble-updates main restricted universe multiverse
deb $SECURITY_MIRROR noble-security main restricted universe multiverse
EOF

    # Live USB builds must not start services via maintainer scripts inside the chroot.
    cat > "$CHROOT/usr/sbin/policy-rc.d" <<'EOF'
#!/bin/sh
exit 101
EOF
    chmod 0755 "$CHROOT/usr/sbin/policy-rc.d"

    rm -f "$CHROOT/etc/resolv.conf"
    cp -L /etc/resolv.conf "$CHROOT/etc/resolv.conf"
fi

log "Stage 4/8: mounting virtual filesystems in the chroot"
cleanup_mounts
# --rbind also works when the build runs as root inside an unprivileged user
# namespace (where a plain bind mount of devtmpfs/sysfs is not permitted).
mount --rbind /dev "$CHROOT/dev"
mount --rbind /dev/pts "$CHROOT/dev/pts"
mount --bind /proc "$CHROOT/proc"
mount --rbind /sys "$CHROOT/sys"
MOUNTS_DONE=1

packages_from() {
    local list
    for list in "$@"; do
        sed -e 's/#.*//' -e 's/[[:space:]]//g' "$ROOT/packages/lists/$list.list"
    done | sed '/^$/d'
}

LISTS=("00-base" "10-desktop" "20-hardware" "30-live-installer")
if [[ "$WITH_DEV_CYBER" == "1" ]]; then
    LISTS+=("90-dev-cyber")
fi
mapfile -t PACKAGES < <(packages_from "${LISTS[@]}")
[[ ${#PACKAGES[@]} -gt 0 ]] || die "no packages found in package lists"
echo "    installing ${#PACKAGES[@]} packages: ${LISTS[*]}"

if [[ "$RESUME" == "1" ]]; then
    log "Stage 5/8: --resume: skipping apt-get update and install"
else
    log "Stage 5/8: updating apt and installing the Ubuntu 24.04 + GNOME base"
    if ! chroot "$CHROOT" env DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8 \
            apt-get update >"$LOG_DIR/apt-update.log" 2>&1; then
        tail -n 60 "$LOG_DIR/apt-update.log" >&2
        die "apt-get update failed (log: $LOG_DIR/apt-update.log)"
    fi
    if ! chroot "$CHROOT" env DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8 \
            apt-get install -y --no-install-recommends "${PACKAGES[@]}" \
            >"$LOG_DIR/apt-install.log" 2>&1; then
        tail -n 80 "$LOG_DIR/apt-install.log" >&2
        die "apt-get install failed (log: $LOG_DIR/apt-install.log)"
    fi
fi

for must in usr/bin/python3 usr/bin/gnome-shell usr/bin/calamares \
            usr/lib/systemd/systemd-resolved \
            usr/share/initramfs-tools/scripts/casper \
            usr/share/gnome-shell/extensions/user-theme@gnome-shell-extensions.gcampax.github.com \
            usr/lib/shim/shimx64.efi.signed.latest usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed \
            usr/lib/shim/mmx64.efi \
            usr/lib/grub/i386-pc/boot_hybrid.img usr/share/grub/unicode.pf2; do
    [[ -e "$CHROOT/$must" ]] || die "expected file missing from chroot after package install: /$must"
done

log "Stage 5b/8: building and installing VOTUSTEL packages into the image"
if ! bash "$ROOT/scripts/build-deb.sh" --no-render >"$LOG_DIR/build-deb.log" 2>&1; then
    tail -n 60 "$LOG_DIR/build-deb.log" >&2
    die "building the VOTUSTEL .deb packages failed (log: $LOG_DIR/build-deb.log)"
fi
desktop_deb="$OUTDIR/votustel-desktop_1.0.1_all.deb"
updater_deb="$OUTDIR/votustel-updater_1.0.2_all.deb"
for deb in "$desktop_deb" "$updater_deb"; do
    [[ -f "$deb" ]] || die "missing built package: $deb"
    install -m 0644 "$deb" "$CHROOT/tmp/$(basename "$deb")"
done
if ! chroot "$CHROOT" env DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8 \
        apt-get install -y --no-install-recommends \
        "/tmp/$(basename "$desktop_deb")" "/tmp/$(basename "$updater_deb")" \
        >"$LOG_DIR/votustel-packages-install.log" 2>&1; then
    tail -n 80 "$LOG_DIR/votustel-packages-install.log" >&2
    die "installing votustel-desktop/votustel-updater into the chroot failed (log: $LOG_DIR/votustel-packages-install.log)"
fi
rm -f "$CHROOT/tmp/$(basename "$desktop_deb")" "$CHROOT/tmp/$(basename "$updater_deb")"
echo "    installed votustel-desktop 1.0.1 and votustel-updater 1.0.2 into the live/installed image"

if [[ "$WITH_DEV_CYBER" == "1" ]]; then
    log "Stage 5c/8: adding the optional dev/cyber metapackage"
    dpkg-deb --root-owner-group --build "$ROOT/packages/votustel-dev-cyber" \
        "$WORK/votustel-dev-cyber_1.0.1_all.deb" >"$LOG_DIR/dev-cyber-deb.log" 2>&1 \
        || die "could not build votustel-dev-cyber metapackage"
    install -m 0644 "$WORK/votustel-dev-cyber_1.0.1_all.deb" "$CHROOT/tmp/votustel-dev-cyber.deb"
    if ! chroot "$CHROOT" env DEBIAN_FRONTEND=noninteractive dpkg -i /tmp/votustel-dev-cyber.deb \
            >"$LOG_DIR/dev-cyber-install.log" 2>&1; then
        tail -n 40 "$LOG_DIR/dev-cyber-install.log" >&2
        die "installing votustel-dev-cyber failed (log: $LOG_DIR/dev-cyber-install.log)"
    fi
    rm -f "$CHROOT/tmp/votustel-dev-cyber.deb"
fi

log "Stage 6/8: applying the VOTUSTEL overlay and configuring the image inside the chroot"
# The overlay is staged with the build user's ownership; the live and installed
# systems need root-owned /etc, /usr and /boot files.
chown -R root:root "$BUILD/overlay"
cp -a "$BUILD/overlay/." "$CHROOT/"
for must in usr/share/plymouth/themes/votustel/votustel.plymouth \
            etc/dconf/db/local.d/00-votustel etc/calamares/settings.conf etc/casper.conf \
            usr/share/themes/Votustel-Dark/gnome-shell/gnome-shell.css \
            usr/share/applications/org.votustel.NetworkStatus.desktop \
            usr/share/applications/org.votustel.QuickFix.desktop \
            usr/share/applications/org.votustel.Updater.desktop \
            usr/share/metainfo/org.votustel.Updater.metainfo.xml \
            usr/share/metainfo/org.votustel.QuickFix.metainfo.xml \
            usr/share/doc/votustel-desktop/copyright \
            usr/share/doc/votustel-updater/copyright \
            usr/libexec/votustel-installer \
            usr/bin/votustel-status usr/bin/votustel-network-status \
            usr/bin/votustel-quick-fix usr/bin/votustel-updater; do
    # /usr/bin/votustel-* are absolute symlinks into /usr/lib/votustel, so
    # they are valid only inside the chroot and must be checked with -L.
    [[ -e "$CHROOT/$must" || -L "$CHROOT/$must" ]] \
        || die "expected file missing from chroot after overlay copy: /$must"
done
[[ -x "$CHROOT/usr/libexec/votustel-installer" ]] \
    || die "installer wrapper /usr/libexec/votustel-installer is missing or not executable"
log "Stage 6b/8: building the VOTUSTEL GDM greeter theme resource"
bash "$ROOT/scripts/brand-gdm-theme.sh" "$CHROOT"

install -m 0755 "$ROOT/scripts/chroot-setup.sh" "$CHROOT/tmp/votustel-chroot-setup.sh"
if ! chroot "$CHROOT" env DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8 \
        /tmp/votustel-chroot-setup.sh >"$LOG_DIR/chroot-setup.log" 2>&1; then
    tail -n 80 "$LOG_DIR/chroot-setup.log" >&2
    die "chroot setup failed (log: $LOG_DIR/chroot-setup.log)"
fi
rm -f "$CHROOT/tmp/votustel-chroot-setup.sh"

# Guard against bad resume/build states: /etc must be root:root 0755 (non-root
# services such as polkitd read it) and pkexec/sudo must keep their setuid bit.
# A chown -R on an extracted chroot clears setuid bits and breaks pkexec.
etc_state="$(stat -c '%u:%g %a' "$CHROOT/etc")"
[[ "$etc_state" == "0:0 755" ]] || die "/etc in chroot must be root:root 0755 (found $etc_state)"
for suid_bin in usr/bin/pkexec usr/bin/sudo; do
    [[ -u "$CHROOT/$suid_bin" && "$(stat -c %u "$CHROOT/$suid_bin")" == "0" ]] \
        || die "/$suid_bin must be setuid root in the chroot"
done
# Non-root system users (gdm, polkitd) must be able to read all overlay /etc
# directories; /usr/share/gdm/greeter/applications is required for the GDM
# greeter to find its GNOME session components on the private greeter bus.
xdg_state="$(stat -c '%u:%g %a' "$CHROOT/etc/xdg/autostart")"
[[ "$xdg_state" == "0:0 755" ]] || die "/etc/xdg/autostart in chroot must be root:root 0755 (found $xdg_state)"
[[ -f "$CHROOT/usr/share/gdm/greeter/applications/org.gnome.Shell.desktop" ]] \
    || die "GDM greeter desktop files were not staged in /usr/share/gdm/greeter/applications"
[[ -f "$CHROOT/usr/share/votustel/branding/gdm-theme.gresource" ]] \
    || die "VOTUSTEL GDM theme resource is missing from the chroot"
gdm_theme_target="$(chroot "$CHROOT" readlink -f /usr/share/gnome-shell/gdm-theme.gresource)"
[[ "$gdm_theme_target" == "/usr/share/votustel/branding/gdm-theme.gresource" ]] \
    || die "gdm-theme.gresource alternative is not set to the VOTUSTEL theme (found $gdm_theme_target)"

# Collect artifacts from the configured chroot before unmounting and squashing.
[[ -f "$CHROOT/tmp/votustel-eltorito.img" ]] || die "chroot did not produce the El Torito GRUB image"
cp "$CHROOT/tmp/votustel-eltorito.img" "$WORK/eltorito.img"
rm -f "$CHROOT/tmp/votustel-eltorito.img"
cp "$CHROOT/usr/lib/grub/i386-pc/boot_hybrid.img" "$WORK/boot_hybrid.img"

chroot "$CHROOT" env LC_ALL=C.UTF-8 dpkg-query -W --showformat='${Package} ${Version}\n' \
    | sort > "$WORK/filesystem.manifest" || die "could not generate the package manifest"

shopt -s nullglob
kernels=("$CHROOT"/boot/vmlinuz-*)
shopt -u nullglob
[[ ${#kernels[@]} -gt 0 ]] || die "no kernel found under $CHROOT/boot"
mapfile -t kernels < <(printf '%s\n' "${kernels[@]}" | sort -V)
KERNEL="${kernels[${#kernels[@]}-1]}"
KERNEL_VER="${KERNEL##*/vmlinuz-}"
INITRD="$CHROOT/boot/initrd.img-$KERNEL_VER"
[[ -f "$INITRD" ]] || die "missing initramfs: $INITRD"
echo "    kernel: $(basename "$KERNEL")"

log "Stage 7/8: unmounting chroot filesystems, then building casper files and the squashfs"
cleanup_mounts
# Keep the managed /etc/resolv.conf symlink that chroot-setup.sh installs for
# systemd-resolved; only remove the regular file copied from the build host.
if [[ -f "$CHROOT/etc/resolv.conf" && ! -L "$CHROOT/etc/resolv.conf" ]]; then
    rm -f "$CHROOT/etc/resolv.conf"
fi
rm -f "$CHROOT/usr/sbin/policy-rc.d"
rm -rf "$CHROOT/tmp"/* "$CHROOT/var/tmp"/* 2>/dev/null || true

mkdir -p "$ISODIR/casper" "$ISODIR/boot/grub/themes/votustel" "$ISODIR/boot/grub/fonts" \
         "$ISODIR/.disk" "$ISODIR/boot/grub/i386-pc" "$ISODIR/boot/grub/x86_64-efi"
install -m 0644 "$KERNEL" "$ISODIR/casper/vmlinuz"
install -m 0644 "$INITRD" "$ISODIR/casper/initrd"
install -m 0644 "$WORK/filesystem.manifest" "$ISODIR/casper/filesystem.manifest"
: > "$ISODIR/casper/filesystem.manifest-remove"

# BIOS GRUB modules, UEFI GRUB modules, font, theme, configs and volume info.
cp -a "$CHROOT/usr/lib/grub/i386-pc/." "$ISODIR/boot/grub/i386-pc/"
cp -a "$CHROOT/usr/lib/grub/x86_64-efi/." "$ISODIR/boot/grub/x86_64-efi/"
install -m 0644 "$WORK/eltorito.img" "$ISODIR/boot/grub/i386-pc/eltorito.img"
install -m 0644 "$CHROOT/usr/share/grub/unicode.pf2" "$ISODIR/boot/grub/fonts/unicode.pf2"
install -m 0644 "$ROOT/branding/grub/theme.txt" "$ISODIR/boot/grub/themes/votustel/theme.txt"
install -m 0644 "$ROOT/branding/generated/grub/background.png" "$ISODIR/boot/grub/themes/votustel/background.png"
install -m 0644 "$ROOT/config/iso/grub.cfg" "$ISODIR/boot/grub/grub.cfg"
install -m 0644 "$ROOT/config/iso/loopback.cfg" "$ISODIR/boot/grub/loopback.cfg"
install -m 0644 "$ROOT/config/iso/README" "$ISODIR/README"
printf 'VOTUSTEL Linux 1.0.1 "kit" - Release amd64 (Ubuntu 24.04 LTS base)\n' > "$ISODIR/.disk/info"
: > "$ISODIR/.disk/base_installable"

# The installed-system disk gets the squashfs size for casper's sanity checks.
filesystem_size="$(du -sx --block-size=1 "$CHROOT" | cut -f1)"
printf '%s\n' "$filesystem_size" > "$ISODIR/casper/filesystem.size"

echo "    building filesystem.squashfs with mksquashfs (this takes several minutes)"
# mksquashfs 4.6 refuses to combine the SOURCE_DATE_EPOCH environment variable
# with explicit -mkfs-time/-all-time flags. Unset the variable for this command
# and pass the same epoch explicitly to both flags instead.
if ! env -u SOURCE_DATE_EPOCH mksquashfs "$CHROOT" "$ISODIR/casper/filesystem.squashfs" \
        -noappend -comp xz -b 1M \
        -mkfs-time "$SOURCE_DATE_EPOCH" -all-time "$SOURCE_DATE_EPOCH" -no-xattrs \
        >"$LOG_DIR/mksquashfs.log" 2>&1; then
    tail -n 30 "$LOG_DIR/mksquashfs.log" >&2
    die "mksquashfs failed (log: $LOG_DIR/mksquashfs.log)"
fi
install -m 0644 "$WORK/filesystem.manifest" "$OUTDIR/VOTUSTEL-Linux-1.0.1-amd64.manifest"

# ---------------------------------------------------------------------------
# EFI System Partition image (appended GPT partition 2) with Ubuntu's signed
# shim and the CD variant of Ubuntu's signed GRUB.
# ---------------------------------------------------------------------------
log "Stage 8/8: building the signed EFI System Partition and the hybrid ISO"

SHIM="$CHROOT/usr/lib/shim/shimx64.efi.signed.latest"
[[ -f "$SHIM" ]] || SHIM="$CHROOT/usr/lib/shim/shimx64.efi.signed"
MM="$CHROOT/usr/lib/shim/mmx64.efi"
GCD="$CHROOT/usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed"
for f in "$SHIM" "$MM" "$GCD"; do
    [[ -f "$f" ]] || die "signed EFI bootloader file missing from chroot: ${f#"$CHROOT"}"
done

ESP="$WORK/esp"
rm -rf "$ESP" "$WORK/efi.img"
mkdir -p "$ESP/EFI/BOOT"
cp "$SHIM" "$ESP/EFI/BOOT/BOOTX64.EFI"
cp "$MM"   "$ESP/EFI/BOOT/mmx64.efi"
cp "$GCD"  "$ESP/EFI/BOOT/grubx64.efi"
esp_kb="$(( $(du -s --apparent-size --block-size=1024 "$ESP" | cut -f1) + 2048 ))"
if ! "$MKFS_FAT" -n ESP -C "$WORK/efi.img" "$esp_kb" >"$LOG_DIR/mkfs-fat.log" 2>&1; then
    cat "$LOG_DIR/mkfs-fat.log" >&2
    die "could not create the FAT EFI System Partition image"
fi
if ! (cd "$ESP" && mcopy -s -i "$WORK/efi.img" EFI ::/) >"$LOG_DIR/mcopy.log" 2>&1; then
    cat "$LOG_DIR/mcopy.log" >&2
    die "could not copy EFI files into the ESP image"
fi

# The chroot is no longer needed once the squashfs, manifest and signed EFI
# files have been copied out. Freeing it now keeps disk use low while xorriso
# writes the ISO. VOTUSTEL_TRIM_WORK=1 also asks the filesystem to release the
# space (useful on sparse/thin disks; harmless when unsupported).
rm -rf "$CHROOT"
sync
if [[ "${VOTUSTEL_TRIM_WORK:-0}" == "1" ]]; then
    fstrim "$BUILD" 2>/dev/null || true
fi

ISO_PATH="$OUTDIR/$ISO_NAME"
rm -f "$ISO_PATH"
if ! xorriso -as mkisofs \
        -J -joliet-long -l -r \
        -V "$ISO_LABEL" \
        -A "VOTUSTEL Linux 1.0.1 kit amd64" \
        -publisher "VOTUSTEL Linux contributors" \
        -b boot/grub/i386-pc/eltorito.img -no-emul-boot -boot-load-size 4 -boot-info-table \
        --grub2-boot-info --grub2-mbr "$WORK/boot_hybrid.img" \
        -append_partition 2 0xef "$WORK/efi.img" \
        -appended_part_as_gpt --mbr-force-bootable \
        -eltorito-alt-boot -e --interval:appended_partition_2:all:: -no-emul-boot \
        -partition_offset 16 \
        -o "$ISO_PATH" "$ISODIR" >"$LOG_DIR/xorriso.log" 2>&1; then
    tail -n 40 "$LOG_DIR/xorriso.log" >&2
    die "xorriso failed (log: $LOG_DIR/xorriso.log)"
fi

( cd "$OUTDIR" && sha256sum "$ISO_NAME" > "$ISO_NAME.sha256" )

log "Build complete"
ls -lh "$ISO_PATH"
cat "$OUTDIR/$ISO_NAME.sha256"
cat <<EOF

Outputs:
  ISO:        $ISO_PATH
  SHA-256:    $OUTDIR/$ISO_NAME.sha256
  Packages:   $OUTDIR/VOTUSTEL-Linux-1.0.1-amd64.manifest
  Logs:       $LOG_DIR/

Test it in a VM (see README.md):
  qemu-system-x86_64 -enable-kvm -m 4096 -smp 2 -boot d -cdrom "$ISO_PATH"
  or create a VirtualBox VM (Linux / Ubuntu 24.04, 4 GB RAM, 25 GB disk) and attach the ISO.
Write the ISO to a USB stick only with a tool such as Rufus, balenaEtcher or
'cp' to a whole device after checking the device name; this was not tested here.
EOF
