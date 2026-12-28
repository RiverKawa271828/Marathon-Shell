#!/bin/sh
# Only inside the private QEMU machine created by cli-test.py.
[ "$$" = 1 ] && [ -x /qemu ] && [ -f /tools.apk ] || exit 1
export PATH=/bin
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sys /sys
mount -t devtmpfs dev /dev
trap 'echo FAILED; poweroff -f' EXIT
set -ex
insmod /fmt.ko
mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc
echo ':aarch64:M::\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x02\x00\xb7\x00:\xff\xff\xff\xff\xff\xff\xff\x00\xff\xff\xff\xff\xff\xff\xff\xff\xfe\xff\xff\xff:/qemu:F' >/proc/sys/fs/binfmt_misc/register
mount -t ext4 /dev/vda /disk
mkdir -p /disk/input
mount -t ext4 -o ro,noload /dev/vdb /disk/input
for d in dev sys proc; do mount --bind /$d /disk/$d; done
/apk --root /disk --arch aarch64 --allow-untrusted --no-network --no-scripts add /tools.apk
cp /disk/usr/lib/apk/db/installed /live.db
cp /disk/usr/bin/ringlight-gui /gui
app=/usr/libexec/meizu20-update.pyz
echo user-data >/disk/home/probe
if [ -f /guest_test.py ]; then
    cp /esp /disk/lab-esp
    cp /guest_test.py /disk/
    chroot /disk /usr/bin/python3 -IB /guest_test.py stage
    ln -s /disk /sysroot
    . /disk/hook
    touch /disk/lab-running
    cmp /disk/usr/bin/ringlight-gui /gui
    grep 26122802 /disk/usr/lib/os-release
    chroot /disk /usr/bin/python3 -IB /guest_test.py confirm
    umount /disk/var/lib/systemd-apk/installed.units
    umount /disk/boot
    umount /disk/usr
    mv /disk/lab-running /disk/lab-ended
    chroot /disk /usr/bin/python3 -IB /guest_test.py discard
    cmp /disk/lab-esp /esp
    grep 26122801 /disk/usr/lib/os-release
    cmp /disk/usr/lib/apk/db/installed /live.db
    grep user-data /disk/home/probe
    sync
    echo SUCCESS
    trap - EXIT
    poweroff -f
fi
chroot /disk /usr/bin/python3 -IB "$app" upgrade /input
mkdir -p /disk/run/gen /disk/run/early /disk/run/late
chroot /disk /usr/lib/systemd/system-generators/systemd-system-update-generator /run/gen /run/early /run/late
ls -l /disk/run/early
export INVOCATION_ID=test
chroot /disk /usr/bin/python3 -IB /var/lib/meizu20-local-update/update.pyz offline
chroot /disk /usr/bin/python3 -IB "$app" --gui status
cmp /disk/usr/bin/ringlight-gui /gui
/apk --root /disk --arch aarch64 list --installed meizu20-tools | grep r64
grep 26122802 /disk/usr/lib/os-release
chroot /disk /usr/bin/python3 -IB "$app" --gui rollback
chroot /disk /usr/bin/python3 -IB /var/lib/meizu20-local-update/update.pyz offline
cmp /disk/usr/lib/apk/db/installed /live.db
grep user-data /disk/home/probe
sync
echo SUCCESS
trap - EXIT
poweroff -f
