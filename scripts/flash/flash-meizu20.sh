#!/usr/bin/env bash
# Flash a Marathon image to the Meizu 20 (m2381, SM8550), Path B
# (devices/meizu/meizu20/BRINGUP.md, docs/install/MEIZU20.md).
#
# Exactly two partitions are written, and nothing else:
#   recovery_a  <- the 100 MiB FAT32 ESP (\nura\boot.conf + EFI-stub kernel
#                  + initramfs) that nura's Mu-UEFI firmware (boot_b) loads
#   userdata    <- the Marathon root ext4 (the whole partition; the root
#                  service grows it to fill on first boot)
#
# RED LINES (nura's, and Marathon's): never write boot_b/xbl/abl/tz/modem/
# dtbo_b/super/modemst*/persist. boot_b holds the Mu firmware with the
# device tree baked in; this script never touches it. Reverting to nura =
# re-flash nura's release ESP + rootfs (the r131 artifact set is public).
#
# Expected artifacts from scripts/build-meizu20-image.sh, auto-detected
# (override with env / flags):
#   ESP=<path>   defaults to the newest meizu20-duranium-*.esp.img
#   ROOT=<path>  defaults to the newest meizu20-duranium-*.root.ext4
#
# Phone prep: boot nura (or any OS), enable USB networking or just reboot
# to the bootloader from the running system: `adb reboot bootloader` /
# `fastboot reboot bootloader`. `fastboot devices` must list the phone.
#
# This script erases the running nura rootfs on userdata. That is the
# point of Path B, but it is worth saying twice.

set -euo pipefail

CACHE="${MARATHON_BUILD_DIR:-$HOME/.cache/marathon-build}"
DEST="$CACHE/meizu20"

ESP="${ESP:-}"
ROOT="${ROOT:-}"
DRY_RUN=0
ROOT_ONLY=0
NO_REBOOT=0
YES=0
usage() {
    cat <<USAGE
Usage: flash-meizu20.sh [--esp PATH] [--root PATH] [--root-only] [--dry-run] [--yes] [--no-reboot]

  --esp PATH     ESP image (default: newest $DEST/meizu20-duranium-*.esp.img)
  --root PATH    root ext4 (default: newest $DEST/meizu20-duranium-*.root.ext4)
  --root-only    skip recovery_a; re-flash userdata only (kernel unchanged)
  --dry-run      print every fastboot command, run none
  --yes          skip the final "this erases the phone" confirmation
USAGE
    exit 64
}
while [ $# -gt 0 ]; do
    case "$1" in
        --esp) ESP="$2"; shift 2 ;;
        --root) ROOT="$2"; shift 2 ;;
        --root-only) ROOT_ONLY=1; shift ;;
        --dry-run) DRY_RUN=1; shift ;;
        --no-reboot) NO_REBOOT=1; shift ;;
        --yes) YES=1; shift ;;
        -h|--help) usage ;;
        *) echo "unknown arg: $1" >&2; usage ;;
    esac
done

# shellcheck disable=SC2010
[ -n "$ESP" ] || ESP=$(ls -1t "$DEST"/meizu20-duranium-*.esp.img 2>/dev/null | head -1 || true)
# shellcheck disable=SC2010
[ -n "$ROOT" ] || ROOT=$(ls -1t "$DEST"/meizu20-duranium-*.root.ext4 2>/dev/null | grep -v '\.zst$' | head -1 || true)
if [ "$ROOT_ONLY" -eq 0 ]; then
    [ -n "$ESP" ] && [ -f "$ESP" ] || { echo "error: ESP image not found; pass --esp or build first" >&2; exit 1; }
fi
[ -n "$ROOT" ] && [ -f "$ROOT" ] || { echo "error: root image not found; pass --root or build first" >&2; exit 1; }

need() { command -v "$1" >/dev/null || { echo "missing tool: $1" >&2; exit 1; }; }
need fastboot
need img2simg   # android-tools / e2fsprogs-extra

# The write whitelist. Anything not on it must never reach fastboot.
flash_partition() {
    local part="$1" img="$2"
    case "$part" in
        recovery_a|userdata) ;;
        *)
            echo "REFUSING: '$part' is not on the whitelist (recovery_a, userdata)" >&2
            exit 1
            ;;
    esac
    echo "==> fastboot flash $part ($(du -h "$img" | awk '{print $1}'))"
    [ "$DRY_RUN" -eq 1 ] || fastboot flash "$part" "$img"
}

if [ "$DRY_RUN" -eq 0 ]; then
    echo "==> waiting for fastboot device"
    fastboot devices
    PRODUCT=$(fastboot getvar product 2>&1 | awk -F': ' '/^product:/ {print $2}')
    echo "==> fastboot reports product=$PRODUCT (expect something like m2381 / meizu20)"
    if [ "$YES" -ne 1 ]; then
        printf 'This ERASES userdata (the running nura rootfs) and writes Marathon. Continue? [type YES] '
        read -r answer
        [ "$answer" = "YES" ] || { echo "aborted"; exit 1; }
    fi
fi

if [ "$ROOT_ONLY" -eq 0 ]; then
    flash_partition recovery_a "$ESP"
fi

# The Meizu 20's fastboot max-download-size is unproven; a multi-GiB raw
# root needs sparse format regardless (same as the OnePlus 6).
SPARSE="${ROOT%.ext4}.sparse.raw"
if [ ! -f "$SPARSE" ] || [ "$ROOT" -nt "$SPARSE" ]; then
    echo "==> sparse-converting root ($(du -h "$ROOT" | awk '{print $1}'))"
    [ "$DRY_RUN" -eq 1 ] || img2simg "$ROOT" "$SPARSE"
fi
flash_partition userdata "$SPARSE"

if [ "$DRY_RUN" -eq 0 ] && [ "$NO_REBOOT" -eq 0 ]; then
    echo "==> rebooting"
    fastboot reboot
fi

cat <<'EOF'

Flash complete. First boot: Mu (boot_b) -> \nura\boot.conf -> EFI-stub
kernel + initramfs -> Marathon on sda22 (grown to fill on first boot).
ADSP firmware takes up to ~75 s, so audio/sensors/modem settle late.

Diagnostics:
  - No boot at all: Volume-Up during reset = Mu's UEFI boot menu; the
    rescue entry boots the kernel's built-in cmdline (root=/dev/sda22).
  - Slot trouble (reboots fall to fastboot): qbootctl marks the slot
    from inside Marathon; the first successful boot arms it.
  - Serial console: ttyMSM0 115200 8N1 (CONFIG_CMDLINE carries it).
EOF
