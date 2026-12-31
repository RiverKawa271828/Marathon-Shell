#!/bin/sh
# Exercise the package migration and automatic probe contract without a phone.
set -eu
cd "$(dirname "$0")/../../packaging/packages/device-meizu-meizu20-marathon"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
preset=50-device-meizu-meizu20-marathon.preset
grep -Fxq 'enable qbootctl.service' "$preset"
grep -qw qbootctl-systemd APKBUILD
if grep -Eq 'devshell|qbootctl-meizu' "$preset" APKBUILD; then exit 1; fi
if grep -Eq 'systemctl unmask|/bin/sh|sleep |net-devices-' meizu-wowlan@.service; then exit 1; fi
grep -Fxq 'ExecStart=/usr/sbin/iw phy %I wowlan enable magic-packet' meizu-wowlan@.service
grep -Fxq 'w! /sys/power/mem_sleep - - - - s2idle' meizu20-power.conf
grep -Fq 'ENV{marathon.entry}!="0|2"' 85-meizu20-power.rules
grep -Fq 'KERNELS=="1d84000.ufshc"' 85-meizu20-power.rules
grep -Fq 'ATTR{power/wakeup}=="enabled"' 85-meizu20-power.rules
grep -Fxq 'Wants=meizu-background-ceiling.service' meizu-background-a510.conf
grep -Fxq 'Wants=meizu-session-floor.service' meizu-session.conf
grep -Fxq 'ExecStart=/usr/bin/echo 50' meizu-background-ceiling.service
grep -Fxq 'ExecStart=/usr/bin/echo 15' meizu-session-floor.service
test ! -e meizu-power-config.sh
grep -Fxq 'CONFIG_I2C_QCOM_GENI=y' ../linux-meizu-meizu20/config-meizu-meizu20.aarch64
if grep -Eq 'blacklist[[:space:]]+i2c[-_]qcom[-_]geni' ../device-meizu-meizu20/modprobe.conf; then exit 1; fi
if grep -En '/drivers_autoprobe|/drivers_probe|/drivers/[^/]+/(un)?bind' ./*.sh ./*.service; then exit 1; fi
for u in touch amps retimer bind-nfc-haptics sndcard-bind noswr sensors-ready sensors-barrier power-config memsleep wowlan; do
    test ! -e "meizu-$u.service"
    if grep -Fq "meizu-$u.service" "$preset" APKBUILD; then exit 1; fi
done

# A Type=dbus dependency here would indirectly block login again.
if grep -Fq 'multi-user.target.wants/iio-sensor-proxy.service' APKBUILD; then exit 1; fi
grep -Fq 'SYSTEMD_WANTS}="meizu-sensorspd.service"' 72-meizu20-fastrpc-sensorspd.rules

# Run only the isolated symlink migration against a disposable filesystem.
mkdir "$work/graphical" "$work/wants" "$work/vendor" "$work/sysinit"
sed -n '/^wants=/,/^done$/p' *.post-install |
    sed "s|/etc/systemd/system/multi-user.target.wants|$work/wants|g;s|/etc/systemd/system/sysinit.target.wants|$work/sysinit|g;s|/etc/systemd/system/graphical.target.wants|$work/graphical|g;s|/usr/lib/systemd/system|$work/vendor|g" > "$work/migrate"
cd "$work/wants"
for unit in devshell.service qbootctl-meizu.service; do
    ln -s "$work/vendor/$unit" "$unit"
done
ln -s "$work/vendor/meizu-noswr.service" "$work/sysinit/meizu-noswr.service"
ln -s "$work/vendor/meizu-sensors-ready.service" meizu-sensors-ready.service
ln -s "$work/vendor/meizu-sensors-barrier.service" "$work/graphical/meizu-sensors-barrier.service"
ln -s "$work/vendor/meizu-power-config.service" "$work/graphical/meizu-power-config.service"
ln -s "$work/vendor/meizu-wowlan.service" meizu-wowlan.service
ln -s "$work/vendor/meizu-memsleep.service" meizu-memsleep.service
ln -s "$work/vendor/meizu-touch.service" meizu-touch.service
if sh "$work/migrate"; then exit 1; fi
test -L qbootctl-meizu.service
touch "$work/vendor/qbootctl.service"
sh "$work/migrate"
test -f qbootctl.service
test ! -L meizu-touch.service
test ! -L "$work/graphical/meizu-power-config.service"
test ! -L meizu-memsleep.service
test ! -L meizu-wowlan.service
test ! -L meizu-sensors-ready.service
test ! -L "$work/graphical/meizu-sensors-barrier.service"
test ! -L "$work/sysinit/meizu-noswr.service"
test ! -L qbootctl-meizu.service
test ! -L devshell.service
ln -s /dev/null devshell.service
sh "$work/migrate"
test "$(readlink devshell.service)" = /dev/null
cd - >/dev/null
echo "Meizu boot service checks passed"
