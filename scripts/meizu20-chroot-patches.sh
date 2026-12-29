#!/usr/bin/env bash
# Re-apply the two session-local chroot patches the meizu20 build depends
# on. Both live in chroot_native (the buildroot has no crossdirect of its
# own; its PATH reaches the native chroot through /native). pmbootstrap
# recreates chroot_native from the unpatched alpine/crossdirect packages
# whenever it bootstraps chroots (first run, pmbootstrap zap, crossdirect
# pkg upgrade), so run this after ANY chroot_native recreation:
#   sudo -n bash scripts/meizu20-chroot-patches.sh
# Idempotent. Needs: python3, patchelf, readelf, sudo (for chroot-owned
# files). Background: HANDOFF.md "Local build rounds 9-12", traps 15/16.
set -u
workspace=$(CDPATH= cd "$(dirname "$0")/../.." && pwd) || exit 1
PMB_D=${PMOS_DIR:-$workspace/pmos_linux/pmos}/.pmbootstrap
RUSTC_SH=$PMB_D/chroot_native/usr/lib/crossdirect/rustc.sh
LIBCLANG=$PMB_D/chroot_native/usr/lib/llvm23/lib/libclang.so.23.1.7

if [ ! -e "$RUSTC_SH" ]; then
	echo "rustc.sh: chroot_native missing — bootstrap chroots first, then rerun"
	exit 1
fi

# Patch 0: custom apk signing keys. A chroot_native bootstrapped via
# 'pmbootstrap chroot' does NOT receive them (only the full build-env
# setup path installs keys), so 'pmbootstrap index' then rejects every
# apk as UNTRUSTED (2026-12-08 round 22, after the storm rebuild).
for k in "$PMB_D"/config_apk_keys/*.rsa.pub; do
	[ -e "$k" ] || continue
	case "$(basename "$k")" in
		alpine-*) continue ;;
	esac
	if [ ! -e "$PMB_D/chroot_native/etc/apk/keys/$(basename "$k")" ]; then
		sudo -n cp "$k" "$PMB_D/chroot_native/etc/apk/keys/" \
			&& echo "keys: installed $(basename "$k")"
	fi
done

# Patch 0b: /etc/abuild.conf needs PACKAGER_PRIVKEY or 'pmbootstrap
# index' dies in abuild-sign with fopen(""): the key file itself is
# bind-mounted at /home/pmos/.abuild (pmos-owned, readable), but a
# chroot recreated via 'pmbootstrap chroot' never got the conf line.
PRIVKEY_LINE='PACKAGER_PRIVKEY="/home/pmos/.abuild/pmos@local-6b172ec8.rsa"'
if [ -e "$PMB_D/config_abuild/pmos@local-6b172ec8.rsa" ] \
	&& ! sudo -n grep -q "^PACKAGER_PRIVKEY" \
		"$PMB_D/chroot_native/etc/abuild.conf"; then
	echo "$PRIVKEY_LINE" \
		| sudo -n tee -a "$PMB_D/chroot_native/etc/abuild.conf" >/dev/null \
		&& echo "abuild.conf: PACKAGER_PRIVKEY added"
fi

# Patch 1: crossdirect rustc.sh — the target branch used to put
# -Clinker=rust-qemu-linker BEFORE "$@", so any user/meson '-C linker=cc'
# came later and won; cc then runs under qemu with LD_LIBRARY_PATH=/native
# and dies relocating x86_64 libs ("Unknown compiler", liblzma spam).
# New order: user args first, shim linker last (last -C wins).
if ! python3 - "$RUSTC_SH" <<'EOF'
import sys
p = sys.argv[1]
s = open(p).read()
old = "\tLD_LIBRARY_PATH=/native/lib:/native/usr/lib \\\n\t\t/native/usr/bin/rustc \\\n\t\t-Clinker=/native/usr/lib/crossdirect/rust-qemu-linker \\\n\t\t--sysroot=/usr \\\n\t\t\"$@\""
new = "\tLD_LIBRARY_PATH=/native/lib:/native/usr/lib \\\n\t\t/native/usr/bin/rustc \\\n\t\t--sysroot=/usr \\\n\t\t\"$@\" \\\n\t\t-Clinker=/native/usr/lib/crossdirect/rust-qemu-linker"
if new in s:
    print("rustc.sh: already patched")
elif old in s:
    open(p, "w").write(s.replace(old, new))
    print("rustc.sh: PATCHED")
else:
    print("rustc.sh: PATTERN NOT FOUND - upstream changed, inspect manually")
    raise SystemExit(1)
EOF
then exit 1; fi

# Patch 2: libclang RUNPATH — baked-in absolute /usr/lib/llvm23/lib
# resolves the aarch64 libLLVM when libclang is dlopened from the
# buildroot view (bindgen build scripts): "unsupported relocation type
# 1026". $ORIGIN keeps LLVM next to libclang (x86_64).
if [ ! -e "$LIBCLANG" ]; then
	echo "libclang: not present yet — rerun after the native chroot installs llvm"
	exit 1
fi
command -v patchelf >/dev/null || { echo "patchelf missing on host (dnf install patchelf)"; exit 1; }
CUR=$(readelf -d "$LIBCLANG" 2>/dev/null | grep -o 'runpath: \[[^]]*\]')
case "$CUR" in
	*'$ORIGIN'*) echo "libclang: already patched ($CUR)" ;;
	*)
		cp "$LIBCLANG" /tmp/libclang-p.so
		patchelf --set-rpath '$ORIGIN:/native/usr/lib:/usr/lib' /tmp/libclang-p.so
		install -m755 /tmp/libclang-p.so "$LIBCLANG"
		rm -f /tmp/libclang-p.so
		echo "libclang: PATCHED"
		;;
esac
echo "chroot patches done"
