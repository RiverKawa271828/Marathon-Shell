#!/usr/bin/env bash
# Build the Meizu 20 (m2381) image (devices/meizu/meizu20/BRINGUP.md, Path B).
#
# The Marathon rootfs is one ext4 image for the phone's whole userdata
# partition (sda22; it grows to fill on first boot). The ESP and kernel
# go through nura's Mu-UEFI chain. The paired Mu image is copied into the
# build output for a manual boot_b update:
#
#   ESP (recovery_a, 100 MiB FAT32 - nura's v4d/v6 recipe)
#     \EFI\BOOT\BOOTAA64.EFI   the kernel apk's boot/vmlinuz-efi (zboot PE;
#                              MsBootPolicy only tries the standard path)
#     \nura\boot.conf          main entry: the kernel's CONFIG_CMDLINE with
#                              root=UUID=<this root>, plus the initramfs;
#                              rescue entry: no initrd, no command line
#                              (the kernel's built-in root=/dev/sda22 wins)
#     \nura\initramfs.img      the root image's /boot/initramfs (mkinitfs)
#
# Output, in $MEIZU20_IMAGE_OUT (default $MARATHON_BUILD_DIR/meizu20):
#   meizu20-duranium-<date>-<rev>.mu.img        matches Mu's FdtBlob
#   meizu20-duranium-<date>-<rev>.esp.img       flash to recovery_a
#   meizu20-duranium-<date>-<rev>.root.ext4.zst compressed userdata
#   meizu20-duranium-<date>-<rev>.SHA256SUMS
# The uncompressed root remains available locally for the image gate.
# scripts/flash/flash-meizu20.sh flashes them (manual fastboot; red lines:
# never touch xbl/abl/tz/modem/dtbo_b/super/modemst*/persist/boot_b).
#
# The two-legs rule (BRINGUP.md): the ESP kernel and the root's
# /usr/lib/modules must come from the same kernel apk build. Compare the
# installed APK identity and check its DTB against the paired Mu firmware.
#
# Arguments go to scripts/build-image.sh.
#
# Env:
#   MARATHON_BUILD_DIR        as for scripts/build-image.sh
#   MARATHON_LAYERS=1         also emit offline EROFS layers, without changing Mu boot
#   MEIZU20_SYSTEM_IMAGE      optional existing system EROFS for a device-only split
#   MEIZU20_IMAGE_OUT         output directory
#   MEIZU20_NO_SPACE_CHECK    skip the free-space check
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$SCRIPT_DIR")"

DEST="${MEIZU20_IMAGE_OUT:-${MARATHON_BUILD_DIR:-$HOME/.cache/marathon-build}/meizu20}"

required=12
if [ "${MARATHON_LAYERS:-0}" = 1 ]; then
    required=18
fi
if [ -z "${MEIZU20_NO_SPACE_CHECK:-}" ]; then
    # GiB the parts need, summed per filesystem (root 8G, its zst ~4G, the
    # ESP ~0, mkosi's workspace/output on top).
    #
    # Probe the nearest existing ancestor instead of mkdir -p: duranium/
    # must not exist before stage 2's bootstrap.sh runs, and its
    # unbootstrapped-tree guard rejects any pre-created skeleton with
    # "exists but has no Marathon patches applied" (that empty dir was
    # this check's own leftover, recreated on every run). df on the
    # ancestor reports the same filesystem the child will land on.
    for dir in "$DEST" "${MARATHON_BUILD_DIR:-$HOME/.cache/marathon-build}/duranium/mkosi.output"; do
        probe="$dir"
        while [ ! -d "$probe" ]; do probe="$(dirname "$probe")"; done
        avail=$(df --output=avail -BG "$probe" | tail -1 | tr -dc 0-9)
        [ "$avail" -ge "$required" ] || {
            echo "error: $dir has ${avail} GiB free; the build needs ~$required GiB there" >&2
            exit 1
        }
    done
fi

# The root-only layout: the image is the root ext4 alone (not bootable);
# the ESP is assembled here from the kernel apk + the root's /boot.
# That assembly needs mtools + e2fsprogs + zstd — check before the
# hour-long kernel build, not after it. --packages-only stops before
# assembly and skips this.
for a in "$@"; do
    case "$a" in --packages-only|--plan) PACKAGES_ONLY=1 ;; esac
done
if [ "${PACKAGES_ONLY:-0}" -eq 0 ]; then
    for t in mformat mmd mcopy mdir zstd debugfs e2fsck blkid truncate curl python3; do
        command -v "$t" >/dev/null 2>&1 || {
            echo "error: image assembly needs '$t'" >&2
            exit 1
        }
    done
    WORK="$(mktemp -d)"
    trap 'rm -rf "$WORK"' EXIT
    read -r MU_SHA256 MU_URL < "$REPO/devices/meizu/meizu20/mu-image.pin"
    echo "==> fetching the paired Meizu 20 Mu firmware"
    curl -fsSL --retry 3 --retry-all-errors --max-time 90 "$MU_URL" -o "$WORK/mu.img"
    printf '%s  %s\n' "$MU_SHA256" "$WORK/mu.img" | sha256sum -c -
fi
export MARATHON_IMAGE_LAYOUT=root-only

# Foreign-arch apks: the target is aarch64. On an arm64 host the native
# container platform already matches and nothing is needed (CI). On an
# x86_64 host the nura recipe applies — qemu-user binfmt runs arm64
# containers — with one twist: the registered binfmt entry lacks the F
# flag, so the static interpreter must be bind-mounted into each
# container (pmbootstrap does the same for its buildroot_aarch64
# chroot). Builders expand ${MARATHON_PODMAN_ARCH_ARGS:-}; empty on
# arm64, where this stays a no-op.
if [ "$(uname -m)" != "aarch64" ]; then
    export MARATHON_PODMAN_ARCH_ARGS="--platform linux/arm64 -v /usr/bin/qemu-aarch64-static:/usr/bin/qemu-aarch64-static:ro"
    echo "==> foreign-arch apk builds: arm64 containers under qemu-user binfmt (emulated; expect slow first builds, ccache warms them)"
fi

# Meizu boots an ext4 root. Never select carrier initramfs or OTA templates.
MARATHON_LAYERS=0 bash "$SCRIPT_DIR/build-image.sh" meizu-meizu20 "$@"
[ "${PACKAGES_ONLY:-0}" -eq 0 ] || exit 0

DURANIUM_DIR="${MARATHON_BUILD_DIR:-$HOME/.cache/marathon-build}/duranium"
OUT_DIR="$DURANIUM_DIR/mkosi.output/meizu-meizu20_marathon_edge"
VERSION="$(cat "$DURANIUM_DIR/mkosi.version")"
set -- "$OUT_DIR/meizu-meizu20_marathon_edge_$VERSION".root-*.raw
ROOT_RAW="$1"
NAME="meizu20-duranium-$(date +%Y%m%d)-$(git -C "$REPO" rev-parse --short HEAD)"
mkdir -p "$DEST"

echo "==> two-legs check: kernel apk vs root image"
KERNEL=linux-meizu-meizu20
IMG_KERNEL=$(debugfs -R 'cat /usr/lib/apk/db/installed' "$ROOT_RAW" 2>/dev/null |
    awk -v p="$KERNEL" '/^C:/ { c = substr($0, 3) } /^P:/ { n = substr($0, 3) }
        /^V:/ && n == p { print n, substr($0, 3), c }')
read -r _ IMG_VERSION IMG_ID <<< "$IMG_KERNEL"
KERNEL_APK="$DURANIUM_DIR/mkosi.packages/$KERNEL-$IMG_VERSION.apk"
if [ -z "$IMG_ID" ] || [ ! -f "$KERNEL_APK" ] ||
    [ "$(python3 "$SCRIPT_DIR/ci/apk-identity" "$KERNEL_APK")" != "$IMG_KERNEL" ]; then
    echo "error: the ESP kernel APK must match the root image's installed kernel build ($IMG_KERNEL)" >&2
    exit 1
fi
echo "    $IMG_KERNEL"

DTB_PATH=boot/dtbs/qcom/sm8550-meizu-20.dtb
DTB_NAME=sm8550-meizu-20.dtb
tar -xOzf "$KERNEL_APK" "$DTB_PATH" > "$WORK/$DTB_NAME"
if ! debugfs -R "cat /$DTB_PATH" "$ROOT_RAW" 2>/dev/null | cmp -s "$WORK/$DTB_NAME" -; then
    echo "error: the root image's Meizu 20 DTB differs from the kernel APK" >&2
    exit 1
fi
(cd "$WORK" && sha256sum -c "$REPO/devices/meizu/meizu20/mu-fdtblob.sha256")
python3 "$SCRIPT_DIR/ci/check-meizu20-mu-dtb.py" "$WORK/mu.img" "$WORK/$DTB_NAME"

echo "==> extracting kernel + initramfs"
tar -xOzf "$KERNEL_APK" boot/vmlinuz-efi > "$WORK/vmlinuz-efi"
debugfs -R 'cat /boot/initramfs' "$ROOT_RAW" 2>/dev/null > "$WORK/initramfs.img"
[ -s "$WORK/initramfs.img" ] || { echo "error: the root image has no /boot/initramfs" >&2; exit 1; }
tar -xOzf "$KERNEL_APK" boot/config > "$WORK/kernel-config" 2>/dev/null || true

echo "==> writing boot.conf (root=UUID)"
ROOT_UUID="$(blkid -s UUID -o value "$ROOT_RAW")"
[ -n "$ROOT_UUID" ] || { echo "error: no UUID on $ROOT_RAW" >&2; exit 1; }
# mkinitfs 3.x mounts root, then waits 30s for a pmOS_boot-labeled boot
# partition and halts into its debug shell when fstab looks empty (no
# non-comment line) - an old-style separate-/boot install. This layout has
# no boot partition (Mu/ESP chain, root= on the cmdline), so the fstab must
# carry the root line or every boot ends in the initramfs debug shell
# (first flash 2026-12-09: exactly that). Same tool as the two-legs check.
echo "==> writing /etc/fstab (mkinitfs 3.x empty-fstab guard)"
printf '# This file is *not* used to mount / or /boot.\n# More information: https://postmarketos.org/fstab\nUUID=%s / ext4 defaults 0 0\n' "$ROOT_UUID" > "$WORK/fstab"
# debugfs write refuses to replace an existing file ("Ext2 file already
# exists") and the mkosi rootfs ships /etc/fstab with template comments,
# so unlink first. The cat-back below is the gate that proves the new
# content landed (2026-12-09 first flash landed in the initramfs debug
# shell because this file was comments-only).
printf 'rm /etc/fstab\nwrite %s /etc/fstab\n' "$WORK/fstab" > "$WORK/fstab.debugfs"
debugfs -w -f "$WORK/fstab.debugfs" "$ROOT_RAW" >/dev/null 2>&1
debugfs -R 'cat /etc/fstab' "$ROOT_RAW" 2>/dev/null | grep -q "^UUID=$ROOT_UUID " || {
    echo "error: /etc/fstab in the root image does not carry root UUID $ROOT_UUID" >&2
    exit 1
}
# CONFIG_CMDLINE ground truth = the aport's config file (prepare() copies
# it verbatim into .config). The first r0 apk shipped no boot/config for
# the wrapper to read (fixed in the APKBUILD since), so fall back to the
# apk's copy for apks built before that fix.
KERNEL_APK_CONFIG="$REPO/packaging/packages/linux-meizu-meizu20/config-meizu-meizu20.aarch64"
CMDLINE="$(sed -n 's/^CONFIG_CMDLINE="\(.*\)"$/\1/p' "$KERNEL_APK_CONFIG" 2>/dev/null | head -1)"
if [ -z "$CMDLINE" ]; then
    tar -xOzf "$KERNEL_APK" boot/config > "$WORK/kernel-config" 2>/dev/null || true
    CMDLINE="$(sed -n 's/^CONFIG_CMDLINE="\(.*\)"$/\1/p' "$WORK/kernel-config" | head -1)"
fi
[ -n "$CMDLINE" ] || { echo "error: kernel apk's boot/config has no CONFIG_CMDLINE" >&2; exit 1; }
CMDLINE="$(printf '%s\n' "$CMDLINE" | sed -E "s#(^| )root=[^ ]+#\1root=UUID=$ROOT_UUID#")"
# pmos.debug-shell with an initramfs stops in a debug shell instead of
# mounting root (gone from the config since r181; keep the guard).
CMDLINE="$(printf '%s\n' "$CMDLINE" | sed -E 's/ ?pmos\.debug-shell//g')"
{
    printf '# generated by scripts/build-meizu20-image.sh — cmdline mirrors kernel CONFIG_CMDLINE\n'
    printf 'default=0\n'
    printf '[0]\n'
    printf 'title=Marathon (meizu-meizu20)\n'
    printf 'kernel=\\EFI\\BOOT\\BOOTAA64.EFI\n'
    printf 'initrd=\\nura\\initramfs.img\n'
    printf 'cmdline=%s marathon.boot=1 marathon.entry=0\n' "$CMDLINE"
    printf '\n'
    printf '[1]\n'
    printf 'title=Marathon rescue (no initramfs, built-in cmdline)\n'
    printf 'kernel=\\EFI\\BOOT\\BOOTAA64.EFI\n'
    printf 'cmdline=\n'
} > "$WORK/boot.conf"

echo "==> assembling ESP (100 MiB FAT32, nura v4d/v6 geometry)"
RAW_ESP="$WORK/meizu20.esp.img"
truncate -s 100M "$RAW_ESP"
mformat -i "$RAW_ESP" -C -T 204800 -h 16 -s 63 -F ::
mmd -i "$RAW_ESP" ::/EFI ::/EFI/BOOT ::/nura
mcopy -i "$RAW_ESP" "$WORK/vmlinuz-efi" ::/EFI/BOOT/BOOTAA64.EFI
mcopy -i "$RAW_ESP" "$WORK/boot.conf" ::/nura/boot.conf
mcopy -i "$RAW_ESP" "$WORK/initramfs.img" ::/nura/initramfs.img
mdir -s -i "$RAW_ESP" ::/ | sed 's/^/    /'
mkdir -p "$DEST"
mv "$RAW_ESP" "$DEST/$NAME.esp.img"

mv "$ROOT_RAW" "$DEST/$NAME.root.ext4"
# The disk image only wraps the same partition in a GPT, if mkosi made one.
rm -f "$OUT_DIR"/meizu-meizu20_marathon_edge_"$VERSION".raw 2>/dev/null || true
e2fsck -fn "$DEST/$NAME.root.ext4"
zstd -T0 -10 -f "$DEST/$NAME.root.ext4" -o "$DEST/$NAME.root.ext4.zst"
mv "$WORK/mu.img" "$DEST/$NAME.mu.img"
(cd "$DEST" && sha256sum "$NAME.mu.img" "$NAME.esp.img" "$NAME.root.ext4.zst" > "$NAME.SHA256SUMS")
echo "==> $DEST/$NAME.mu.img  (paired Mu for boot_b)"
echo "==> $DEST/$NAME.esp.img  (flash to recovery_a)"
echo "==> $DEST/$NAME.root.ext4  (flash to userdata)"
cat "$DEST/$NAME.SHA256SUMS"

if [ "${MARATHON_LAYERS:-0}" = 1 ]; then
    bash "$SCRIPT_DIR/layers/split-meizu20-image.sh" "$DEST/$NAME.root.ext4" "$VERSION" "$DEST/layers" \
        "${MEIZU20_SYSTEM_IMAGE:-}"
fi
