#!/usr/bin/env bash
# 26122801 offline layout rehearsal only. Never mount, flash or export an image.
set -euo pipefail
export LC_ALL=C
[[ $# == 2 && -f $1 && -f $2 ]] || { echo "usage: bash esp-lab.sh ROOT.ext4 ESP.img" >&2; exit 2; }
root=$(realpath -- "$1")
esp=$(realpath -- "$2")
[[ $(stat -c %s "$esp") == 104857600 ]]
lab=$(mktemp -d)
trap 'rm -rf -- "$lab"' EXIT
cd "$lab"
cp -- "$esp" lab.img
readroot() { debugfs -R "cat $1" "$root" 2>/dev/null; }
readfat() { mcopy -i lab.img "::$1" -; }
check() { readfat "$1" | cmp - "$2"; }
uuid=$(blkid -p -s UUID -o value "$root")
[[ $uuid =~ ^[0-9a-f-]{36}$ ]]
readroot /etc/fstab | grep -E "^UUID=$uuid[[:space:]]+/[[:space:]]+ext4[[:space:]]"
readfat /nura/boot.conf > original
grep -Fx 'default=0' original
[[ $(grep -E '^\[' original) == $'[0]\n[1]' ]]
[[ $(grep -Fc 'kernel=\EFI\BOOT\BOOTAA64.EFI' original) == 2 ]]
grep -Fx 'initrd=\nura\initramfs.img' original
grep -F " root=UUID=$uuid " original | grep -F ' marathon.entry=0 dtb=\nura\sm8550-meizu-20.dtb'
readroot /boot/vmlinuz-efi > k.efi
readroot /boot/initramfs > init.img
zstd -dc init.img > init.cpio
cpio -it < init.cpio 2>/dev/null | grep -E '^usr/lib/modules/7[.]4[.]0/.*[.]ko[.]zst$' > modules
[[ $(wc -l < modules) == 9 ]]
while read -r module; do
    cpio -i --to-stdout "$module" < init.cpio 2>/dev/null > module.zst
    [[ -s module.zst ]]
    readroot "/$module" | cmp - module.zst
done < modules
echo '9 initramfs modules match root'
readroot /boot/dtbs/qcom/sm8550-meizu-20.dtb > board.dtb
readroot /boot/sm8550-meizu-20.dtb | cmp - board.dtb
baseline() {
    check /EFI/BOOT/BOOTAA64.EFI k.efi
    check /nura/initramfs.img init.img
    check /nura/sm8550-meizu-20.dtb board.dtb
}
baseline
fsck.fat -n lab.img
# Duplicate the same build to measure FAT overhead. This is not a new kernel.
mmd -i lab.img ::/nura/trial
for f in k.efi init.img board.dtb; do
    [[ -s $f ]]
    mcopy -i lab.img "$f" "::/nura/trial/$f"
done
check /nura/boot.conf original
{
    cat original
    printf '\n[2]\ntitle=Trial copy\nkernel=\\nura\\trial\\k.efi\ninitrd=\\nura\\trial\\init.img\n'
    sed -n '/^cmdline=.* marathon.entry=0 /s/marathon.entry=0 dtb=.*/marathon.entry=2 dtb=\\nura\\trial\\board.dtb/p' original
} > trial
grep -F 'marathon.entry=2 dtb=\nura\trial\board.dtb' trial
mcopy -o -i lab.img trial ::/nura/boot.conf
check /nura/boot.conf trial
baseline
for f in k.efi init.img board.dtb; do check "/nura/trial/$f" "$f"; done
fsck.fat -n lab.img
mdir -i lab.img ::/nura/trial
mcopy -o -i lab.img original ::/nura/boot.conf
check /nura/boot.conf original
baseline
fsck.fat -n lab.img
echo 'Original menu and boot payloads verified. No boot or power-loss test.'
