#!/bin/sh
# Only PID 1 in a private test VM. Never run this on a phone.
[ "$$" = 1 ] && [ -d /disk ] && [ -x /bin/busybox ] || exit 1
export PATH=/bin
/bin/busybox --install -s /bin
mount -t proc proc /proc
grep -qw 'lab=meizu-image-only' /proc/cmdline || exit 1
mount -t sysfs sys /sys
mount -t devtmpfs dev /dev
trap 'echo LAB FAILED; poweroff -f' EXIT
set -eu
for d in a0 b1 c2 d3 e4 f5; do
    test "$(cat /sys/block/vd${d%?}/serial)" = "lab${d#?}"
done
mount -t ext4 -o ro,noload /dev/vdb /new
mount -t ext4 -o ro,noload /dev/vdc /old
mount -t ext4 /dev/vda /disk
action=$(sed -n 's/.* action=\([^ ]*\).*/\1/p' /proc/cmdline)
cut=$(sed -n 's/.* cut=\([^ ]*\).*/\1/p' /proc/cmdline)
cd /disk
T=/disk/.nura-lab
unit=var/lib/systemd-apk/installed.units
say() { echo "LAB $*"; }
checkpoint() {
    if [ "$cut" = "$1" ]; then
        say "CUT $1"
        sleep 300
        exit 1
    fi
}
# All reads and writes below refer to private virtio drives in the lab VM.
hash() { sha256sum "$1" >/tmp/hash; cut -d' ' -f1 /tmp/hash; }
state() {
    echo "$1" > "$T/next"
    sync
    mv "$T/next" "$T/state"
    sync
    say "state $1"
}
probes="home/lab/photo.bin home/lab/messages.db etc/NetworkManager/system-connections/lab.nmconnection etc/lab.conf var/lib/deckard/lab.db var/lib/bluetooth/lab.info var/lib/flatpak/lab.app etc/shadow etc/passwd etc/machine-id etc/fstab etc/apk/world var/log/apk.log"
snapshot() {
    for f in $probes; do
        stat -c '%n %u %g %a %s %i' "$f"
        sha256sum "$f"
    done
}
seed() {
    test ! -e "$T"
    mkdir -m 700 "$T"
    mkdir -p home/lab etc/NetworkManager/system-connections
    dd if=/dev/urandom of=home/lab/photo.bin bs=1M count=3 2>/dev/null
    cp /messages.db home/lab/messages.db
    cp /messages.db var/lib/deckard/lab.db
    chown -R 1000:1000 home/lab
    echo 'ssid=lab' >etc/NetworkManager/system-connections/lab.nmconnection
    echo 'personal setting' >etc/lab.conf
    echo 'bond' >var/lib/bluetooth/lab.info
    echo 'extra application' >var/lib/flatpak/lab.app
    chmod 600 etc/NetworkManager/system-connections/lab.nmconnection home/lab/messages.db
    snapshot > "$T/probes"
    sync
}
checkdata() {
    snapshot >/tmp/now
    cmp "$T/probes" /tmp/now
    cmp home/lab/messages.db /messages.db
    cmp etc/fstab /old/etc/fstab
    if [ -f home/lab/after ]; then grep -qx retained home/lab/after; fi
}
match() {
    rsync -aHAXcni --numeric-ids --delete "$1/" "$2/" >/tmp/changes
    if [ -s /tmp/changes ]; then head /tmp/changes; exit 1; fi
}
verify() {
    checkdata
    for p in usr boot; do match "$1/$p" "$p"; done
    cmp "$1/$unit" "$unit"
    cmp "$2" /dev/vdd
    say "verified $1 system, ESP and data"
}
stage() {
    seed
    verify /old /dev/vdf
    rsync -aHAXcni --numeric-ids --no-times --delete --exclude=/usr --exclude=/boot \
      --exclude=/etc/fstab --exclude=/var/cache/fontconfig --exclude=/var/log/apk.log \
      --exclude=/var/lib/systemd-apk/installed.units /old/ /new/ >/tmp/other
    test ! -s /tmp/other || { head /tmp/other; exit 1; }
    state staging
    dd if=/dev/vdd of="$T/esp.saved" bs=1M 2>/dev/null
    cmp "$T/esp.saved" /dev/vdf
    mkdir -p "$T/usr" "$T/boot" "$T/var/lib/systemd-apk"
    if [ "$cut" = staging ]; then
        rsync -aHAX --numeric-ids /new/usr/bin/ "$T/usr/bin/"
        checkpoint staging
    fi
    for p in usr boot; do
        rsync -aHAX --numeric-ids /new/$p/ "$T/$p/"
        match /new/$p "$T/$p"
    done
    cp -a "/new/$unit" "$T/$unit"
    for p in usr boot "$unit"; do
        echo "$p $(stat -c %i "$p") $(stat -c %i "$T/$p")"
    done >"$T/inodes"
    sha256sum "$T/inodes" "$T/probes" "$T/esp.saved" >"$T/checks"
    sync
    df -k /disk |tail -1 |sed 's/^/LAB free /'
    state ready
}
switch_path() {
    pair=$(stat -c %i "$1" "$T/$1" | xargs)
    oldpair=$(awk -v p="$1" '$1==p {print $2,$3}' "$T/inodes")
    newpair=$(awk -v p="$1" '$1==p {print $3,$2}' "$T/inodes")
    case "$2:$pair" in
        "old:$oldpair"|"new:$newpair") return ;;
        "old:$newpair"|"new:$oldpair") exchange "$1" "$T/$1" ;;
        *) say "unknown inode $1"; exit 1 ;;
    esac
}
apply() {
    test "$(cat "$T/state")" = ready
    sha256sum -c "$T/checks" >/dev/null || { say "bad recovery material"; exit 1; }
    checkdata
    state pending
    checkpoint pending
    switch_path usr new
    checkpoint exchange
    sync
    checkpoint usr
    switch_path boot new
    switch_path "$unit" new
    sync
    checkpoint boot
    # Stop after a prefix containing the FAT and the beginning of the payload.
    dd if=/dev/vde of=/dev/vdd bs=1M count=15 conv=fsync 2>/dev/null
    checkpoint partial-esp
    dd if=/dev/vde of=/dev/vdd bs=1M conv=fsync 2>/dev/null
    cmp /dev/vde /dev/vdd
    checkpoint esp
    verify /new /dev/vde
    state trying
    echo retained > home/lab/after
    sync
    checkpoint trying
    # Only a simulated health approval, never a real Meizu boot.
    state committed
    checkpoint committed
}
recover() {
    s=$(cat "$T/state")
    say "restart $s"
    case "$s" in
        staging|ready|rolledback) verify /old /dev/vdf ;;
        committed) verify /new /dev/vde ;;
        pending|trying|restoring)
            sha256sum -c "$T/checks" >/dev/null || { say "bad recovery material"; exit 1; }
            checkdata
            state restoring
            switch_path usr old
            sync
            checkpoint restore-usr
            switch_path boot old
            switch_path "$unit" old
            sync
            dd if="$T/esp.saved" of=/dev/vdd bs=1M count=5 conv=fsync 2>/dev/null
            checkpoint restore-esp
            dd if="$T/esp.saved" of=/dev/vdd bs=1M conv=fsync 2>/dev/null
            verify /old /dev/vdf
            state rolledback ;;
        *) say 'unknown journal'; exit 1 ;;
    esac
}
case "$action" in
    stage) stage ;;
    apply) apply ;;
    recover) recover ;;
    *) exit 1 ;;
esac
cd /
sync
umount /disk
say DONE
trap - EXIT
poweroff -f
