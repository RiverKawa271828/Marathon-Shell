#!/usr/bin/env bash
# Host prerequisite check. Sourced by build-image.sh / build-qemu-image.sh.
#
# Usage: check-host.sh [packages|qemu]     (default: qemu)
#
#   packages   what --packages-only and real-device bakes actually need:
#              podman + git + python3 (rootless apk builds + mkosi).
#   qemu       everything, incl. the aarch64 QEMU emulator, sshpass and
#              EFI firmware that only the QEMU boot/verify harness uses.
#
# The split matters on hosts that flash to hardware without a QEMU
# stack, and in container split-brain setups where the podman-capable
# side is not the QEMU-capable side (the meizu20 bring-up host, where
# the unconditional QEMU requirements blocked builds that never boot
# QEMU — 2026-12-07).
#
# Exit non-zero if a required tool is missing, after printing the
# install hint for the user's package manager (best-effort).

set -euo pipefail

MODE="${1:-qemu}"
case "$MODE" in
    packages) ;;
    qemu) ;;
    *) echo "usage: check-host.sh [packages|qemu]" >&2; exit 64 ;;
esac

REQUIRED=(
    "podman:podman:Container runtime for rootless apk builds. dnf install podman / apt install podman / pacman -S podman."
    "git:git:Source control."
    "python3:python3:Used by mkosi + the image build wrapper."
)
if [ "$MODE" = qemu ]; then
    REQUIRED+=(
        "qemu-system-aarch64:qemu-system-aarch64:aarch64 QEMU emulator. dnf install qemu-system-aarch64 / apt install qemu-system-arm / pacman -S qemu-emulators-full."
        "sshpass:sshpass:Non-interactive SSH password auth for QEMU verify scripts. dnf install sshpass / apt install sshpass / pacman -S sshpass."
    )
fi
# nc is provided by either nmap-ncat or openbsd-netcat depending on
# distro; not enforced here.

# Optional but strongly recommended: mkosi. We vendor it under
# $MARATHON_BUILD_DIR/mkosi-src so no system install is required.
# Only flag if neither vendored nor on PATH.

missing=0
for entry in "${REQUIRED[@]}"; do
    bin="${entry%%:*}"
    rest="${entry#*:}"
    name="${rest%%:*}"
    hint="${rest#*:}"
    if ! command -v "$bin" >/dev/null 2>&1; then
        echo "missing host tool: $name" >&2
        echo "  $hint" >&2
        missing=1
    fi
done

# EFI firmware for aarch64 QEMU — varies by distro path. Look in the
# canonical locations. QEMU-mode only: an image baked for a real device
# is flashed from files, nothing here boots an emulator.
if [ "$MODE" = qemu ]; then
    EFI_CANDIDATES=(
        /usr/share/edk2/aarch64/QEMU_EFI-pflash.qcow2
        /usr/share/AAVMF/AAVMF_CODE.fd
        /usr/share/qemu-efi-aarch64/QEMU_EFI.fd
        /usr/share/qemu/edk2-aarch64-code.fd
        /usr/share/qemu/aavmf-aarch64-code.bin
    )
    HAVE_EFI=0
    for c in "${EFI_CANDIDATES[@]}"; do
        [ -f "$c" ] && HAVE_EFI=1 && break
    done
    if [ "$HAVE_EFI" -eq 0 ]; then
        echo "missing host data: aarch64 EFI firmware for QEMU" >&2
        echo "  dnf install edk2-aarch64 / apt install qemu-efi-aarch64 / pacman -S edk2-armvirt / zypper install qemu-uefi-aarch64" >&2
        missing=1
    fi
fi

if [ "$missing" -ne 0 ]; then
    echo
    echo "Install the listed dependencies and re-run." >&2
    exit 1
fi
