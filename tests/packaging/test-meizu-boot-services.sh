#!/bin/sh
# Exercise the package migration and retimer fallback without a phone.
set -eu
cd "$(dirname "$0")/../../packaging/packages/device-meizu-meizu20-marathon"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
preset=50-device-meizu-meizu20-marathon.preset
grep -Fxq 'enable qbootctl.service' "$preset"
grep -qw qbootctl-systemd APKBUILD
if grep -Eq 'devshell|qbootctl-meizu' "$preset" APKBUILD; then exit 1; fi
if grep -q 'systemctl unmask' meizu-wowlan.service; then exit 1; fi
grep -Fxq 'ConditionPathExists=/sys/bus/platform/drivers/qcom-soundwire/6d30000.soundwire' meizu-noswr.service

# Run only the isolated symlink migration against a disposable filesystem.
mkdir "$work/wants" "$work/vendor"
sed -n '/^wants=/,/^done$/p' *.post-install |
    sed "s|/etc/systemd/system/multi-user.target.wants|$work/wants|g;s|/usr/lib/systemd/system|$work/vendor|g" > "$work/migrate"
cd "$work/wants"
for unit in devshell.service qbootctl-meizu.service; do
    ln -s "$work/vendor/$unit" "$unit"
done
if sh "$work/migrate"; then exit 1; fi
test -L qbootctl-meizu.service
touch "$work/vendor/qbootctl.service"
sh "$work/migrate"
test -f qbootctl.service
test ! -L qbootctl-meizu.service
test ! -L devshell.service
ln -s /dev/null devshell.service
sh "$work/migrate"
test "$(readlink devshell.service)" = /dev/null
cd - >/dev/null

mkdir -p "$work/drivers/geni_i2c"
driver=$work/drivers/geni_i2c
sed "s|/sys/bus/platform|$work|g;s|^modprobe i2c_qcom_geni|test -f $work/module|" meizu-bind-988000.sh > "$work/bind"
ln -s "$work" "$driver/988000.i2c"
sh "$work/bind"
test ! -e "$driver/bind"
unlink "$driver/988000.i2c"
for initial in 0 1; do
    echo "$initial" > "$work/drivers_autoprobe"
    if sh "$work/bind"; then exit 1; fi
    test "$(cat "$work/drivers_autoprobe")" = "$initial"
    touch "$work/module"
    sh "$work/bind"
    test "$(cat "$driver/bind")" = 988000.i2c
    test "$(cat "$work/drivers_autoprobe")" = "$initial"
    unlink "$work/module"
done
echo "Meizu boot service checks passed"
