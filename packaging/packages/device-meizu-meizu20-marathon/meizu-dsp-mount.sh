#!/bin/sh
# Mu sysa/sysb select the Linux root. DSP firmware follows the GPT boot slot.
set -eu
parts=/dev/disk/by-partlabel
# The GPT may still be appearing during coldplug. Wait only on this disk.
udevadm wait --timeout=10 "$parts/boot_a" "$parts/boot_b"
if ! selection=$(qbootctl -c); then
	# Some Mu command lines omit slot_suffix. Ask GPT for the active slot.
	selection=$(qbootctl -a)
fi
case "${selection##* }" in
	a|_a) slot=a ;;
	b|_b) slot=b ;;
	*) echo "meizu-dsp-mount: unknown boot slot" >&2; exit 1 ;;
esac
dev="$parts/dsp_$slot"
udevadm wait --timeout=10 "$dev"
test -b "$dev"
mkdir -p /mnt/dsp
if ! mountpoint -q /mnt/dsp; then
	mount -t ext4 -o ro "$dev" /mnt/dsp
fi
# Never accept a stale mount from the opposite slot or an existing writable one.
source=$(findmnt -rn -M /mnt/dsp -o SOURCE)
test "$(readlink -f "$source")" = "$(readlink -f "$dev")"
findmnt -rn -M /mnt/dsp -t ext4 -O ro >/dev/null
test -d /mnt/dsp/adsp
echo "meizu-dsp-mount: verified dsp_$slot ($source) read-only"
