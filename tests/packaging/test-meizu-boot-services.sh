#!/bin/sh
# Exercise the package migration and automatic probe contract without a phone.
set -eu
cd "$(dirname "$0")/../../packaging/packages/device-meizu-meizu20-marathon"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Existing installations keep both configuration files across slot changes.
grep -Fxq 'ro.sf.lcd_density = 450' deckard.cfg
grep -Fxq 'ExecStartPre=/usr/libexec/marathon/meizu20-deckard-display' 50-meizu20-deckard-display.conf
(
    migrate="$PWD/meizu20-deckard-display"
    cd "$work"
    "$migrate" "$PWD"
    test ! -e deckard.cfg
    printf '[properties]\nkeep = yes\n[deckard]\n' > deckard.cfg
    printf 'keep=yes\n' > deckard_base.prop
    "$migrate" "$PWD"
    "$migrate" "$PWD"
    printf '[properties]\nro.sf.lcd_density = 450\nkeep = yes\n[deckard]\n' | cmp - deckard.cfg
    printf 'ro.sf.lcd_density=450\nkeep=yes\n' | cmp - deckard_base.prop
    printf '[properties]\nro.sf.lcd_density = 420\n' > deckard.cfg
    printf 'keep=yes\n' > deckard_base.prop
    "$migrate" "$PWD"
    printf 'keep=yes\n' | cmp - deckard_base.prop
    printf '[properties]\n' > deckard.cfg
    printf 'ro.sf.lcd_density=420\n' > deckard_base.prop
    "$migrate" "$PWD"
    printf '[properties]\n' | cmp - deckard.cfg
    printf 'ro.sf.lcd_density=420\n' | cmp - deckard_base.prop
)
preset=50-device-meizu-meizu20-marathon.preset
grep -Fxq 'enable qbootctl.service' "$preset"
grep -qw qbootctl-systemd APKBUILD
# Keep the downstream retry policy without delaying modem startup for IPA.
test ! -e meizu-wait-ipa
if grep -Fq 'meizu-wait-ipa' APKBUILD; then exit 1; fi
grep -Fq '"$pkgdir/usr/lib/systemd/system/rmtfs.service.d/10-unlimited-retry.conf"' APKBUILD
printf '[Unit]\nStartLimitIntervalSec=0\n' | cmp - 10-unlimited-retry.conf
test ! -e cell-mm-rescue.service
test ! -e cell-mm-rescue.sh
test ! -e meizu20-retire-mmrescue.conf
if grep -Eq 'cell-mm-rescue|meizu20-retire-mmrescue' "$preset" APKBUILD meizu-cell-health; then exit 1; fi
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
grep -Fxq 'enable meizu-gnss-qrtr-wait.service' "$preset"
grep -Fxq 'Before=ModemManager.service' meizu-gnss-qrtr-wait.service
grep -Fxq 'WantedBy=ModemManager.service' meizu-gnss-qrtr-wait.service
grep -Fxq 'ExecStart=/usr/lib/meizu20/meizu-gnss-qrtr-wait' meizu-gnss-qrtr-wait.service
grep -Fq 'install -Dm755 "$srcdir/meizu-gnss-qrtr-wait" "$pkgdir/usr/lib/meizu20/meizu-gnss-qrtr-wait"' APKBUILD
grep -Fxq 'kernel.printk = 1 4 1 7' 60-meizu20-console.conf
grep -Fq '../systemd-growfs-root.service "$units/multi-user.target.wants/"' APKBUILD
for file in meizu20-uinput.conf nm-initrd-generator.sh; do
    test ! -e "$file"
    if grep -Fq "$file" APKBUILD; then exit 1; fi
done
for u in quiet grow-rootfs touch amps retimer bind-nfc-haptics sndcard-bind noswr sensors-ready sensors-barrier power-config memsleep wowlan; do
    test ! -e "meizu-$u.service"
    if grep -Fq "meizu-$u.service" "$preset" APKBUILD; then exit 1; fi
done

# A Type=dbus dependency here would indirectly block login again.
if grep -Fq 'multi-user.target.wants/iio-sensor-proxy.service' APKBUILD; then exit 1; fi
grep -Fq 'SYSTEMD_WANTS}="meizu-sensorspd.service"' 72-meizu20-fastrpc-sensorspd.rules

# Exercise only the rootfs firmware policy. Never use the host's /etc.
grep -qw postmarketos-duranium-initramfs APKBUILD
# The APN migration uses a temporary file, unlike the policy directory.
mkdir "$work/profiles"
sed -n '/^for profile in /,/^done$/p' *.post-install |
    sed "s|/etc/NetworkManager/system-connections|$work/profiles|g" > "$work/apn"
profile="$work/profiles/legacy.nmconnection"
printf '%s\n' '[connection]' 'uuid=30e37ba8-54b4-4df5-953d-9570be1d05c8' \
    'autoconnect=true' '[gsm]' 'apn=cbnet' > "$profile"
sed 's/cbnet/cmnet/' "$profile" > "$work/profiles/mobile.nmconnection"
cp "$work/profiles/mobile.nmconnection" "$work/original"
sh "$work/apn"
grep -Fxq 'autoconnect=false' "$profile"
grep -Fxq 'sim-operator-id=46015' "$profile"
test "$(stat -c %a "$profile")" = 600
cp "$profile" "$work/migrated"
sh "$work/apn"
cmp "$profile" "$work/migrated"
cmp "$work/profiles/mobile.nmconnection" "$work/original"
test -z "$(find "$work/profiles" -name '.meizu20-apn.*')"

sed '/^# NetworkManager can save/,$d' *.post-install |
    sed "s|/etc/modprobe.d|$work/etc/modprobe.d|g;s|/usr/lib/modprobe.d|$work/vendor-modules|g" > "$work/policy"
mkdir "$work/vendor-modules"
vendor="$work/vendor-modules/no-firmware.conf"
policy="$work/etc/modprobe.d/no-firmware.conf"
cat > "$vendor" <<'VENDOR'
# Keep non-PAS/IPA rules in their original order.
blacklist ipa
blacklist qcom_q6v5_pas
  blacklist qcom-q6v5-pas
blacklist ipa_extra
blacklist btusb
options example debug=0
VENDOR
cp "$vendor" "$work/original"
sh "$work/policy"
cmp "$vendor" "$work/original"
sed '2,4d' "$vendor" > "$work/expected"
tail -n +2 "$policy" | cmp - "$work/expected"
test "$(stat -c %a "$policy")" = 644
echo 'blacklist another_module' >> "$vendor"
sh "$work/policy"
grep -Fxq 'blacklist another_module' "$policy"
echo '# local change' >> "$policy"
cp "$policy" "$work/custom"
sh "$work/policy"
cmp "$policy" "$work/custom"
unlink "$policy"
ln -s "$work/nonexistent" "$policy"
sh "$work/policy"
test -L "$policy" && test ! -e "$work/nonexistent"
unlink "$policy"
cat > "$policy" <<'PRIOR'
# device-meizu-meizu20-marathon: shadow of mkinitfs's no-firmware.conf
# with the qcom_q6v5_pas and ipa entries dropped.
# Everything else stays exactly as mkinitfs shipped it.
blacklist ath11k
blacklist btintel
blacklist btqca
blacklist btusb
blacklist venus_core
PRIOR
sh "$work/policy"
grep -Fxq 'blacklist another_module' "$policy"
cp "$policy" "$work/saved"
: > "$vendor"
if sh "$work/policy" 2>/dev/null; then exit 1; fi
cmp "$work/saved" "$policy"
test -z "$(find "$work/etc/modprobe.d" -name '.meizu-policy.*')"

# Run only the isolated symlink migration against a disposable filesystem.
mkdir "$work/graphical.target.wants" "$work/multi-user.target.wants" "$work/sysinit.target.wants" "$work/vendor"
sed -n '/^wants=/,/^if \[ -d \/run/{ /^if \[ -d \/run/!p; }' *.post-install |
    sed "s|/etc/systemd/system-generators/|$work/generators/|g;s|/etc/systemd/system/|$work/|g;s|/usr/lib/systemd/system|$work/vendor|g" > "$work/migrate"
mkdir "$work/generators"
stub="$work/generators/nm-initrd-generator.sh"
cat > "$stub" <<'LEGACY'
#!/bin/sh
# Meizu 20 (device pkg r51): shadows networkmanager-systemd initrd generator
# (nm-initrd-generator.sh exits 1 on this non-initrd system every boot).
# We never boot via an initrd; do nothing, exit 0.
exit 0
LEGACY
cd "$work/multi-user.target.wants"
for unit in devshell.service qbootctl-meizu.service meizu-quiet.service meizu-grow-rootfs.service meizu-audio-route.service; do
    ln -s "$work/vendor/$unit" "$unit"
done
ln -s "$work/vendor/meizu-noswr.service" "$work/sysinit.target.wants/meizu-noswr.service"
ln -s "$work/vendor/meizu-sensors-ready.service" meizu-sensors-ready.service
ln -s "$work/vendor/meizu-sensors-barrier.service" "$work/graphical.target.wants/meizu-sensors-barrier.service"
ln -s "$work/vendor/meizu-power-config.service" "$work/graphical.target.wants/meizu-power-config.service"
ln -s "$work/vendor/meizu-wowlan.service" meizu-wowlan.service
ln -s "$work/vendor/meizu-memsleep.service" meizu-memsleep.service
for unit in touch amps retimer bind-nfc-haptics sndcard-bind; do
    ln -s "$work/vendor/meizu-$unit.service" "meizu-$unit.service"
done
if sh "$work/migrate"; then exit 1; fi
test -L qbootctl-meizu.service
test ! -e "$stub"
echo local > "$stub"
touch "$work/vendor/qbootctl.service"
ln -s "$work/vendor/cell-mm-rescue.service" cell-mm-rescue.service
ln -s "$work/vendor/cell-mm-rescue.service" "$work/graphical.target.wants/cell-mm-rescue.service"
sh "$work/migrate"
grep -Fxq local "$stub"
unlink "$stub"
ln -s /dev/null "$stub"
test ! -L cell-mm-rescue.service
test ! -L "$work/graphical.target.wants/cell-mm-rescue.service"
test -f qbootctl.service
# A file trial can leave both slot markers enabled in shared /etc.
ln -s "$work/vendor/qbootctl-meizu.service" qbootctl-meizu.service
sh "$work/migrate"
test "$(readlink qbootctl.service)" = "$work/vendor/qbootctl.service"
test ! -L qbootctl-meizu.service
test ! -L meizu-audio-route.service
test ! -L meizu-quiet.service
test ! -L meizu-grow-rootfs.service
for unit in touch amps retimer bind-nfc-haptics sndcard-bind; do
    test ! -L "meizu-$unit.service"
done
test ! -L "$work/graphical.target.wants/meizu-power-config.service"
test ! -L meizu-memsleep.service
test ! -L meizu-wowlan.service
test ! -L meizu-sensors-ready.service
test ! -L "$work/graphical.target.wants/meizu-sensors-barrier.service"
test ! -L "$work/sysinit.target.wants/meizu-noswr.service"
test ! -L qbootctl-meizu.service
test ! -L devshell.service
ln -s /dev/null devshell.service
ln -s /dev/null meizu-grow-rootfs.service
ln -s /etc/systemd/system/local-rescue.service "$work/graphical.target.wants/cell-mm-rescue.service"
sh "$work/migrate"
test "$(readlink "$work/graphical.target.wants/cell-mm-rescue.service")" = /etc/systemd/system/local-rescue.service
test "$(readlink "$stub")" = /dev/null
test "$(readlink devshell.service)" = /dev/null
test "$(readlink meizu-grow-rootfs.service)" = /dev/null
cd - >/dev/null
echo "Meizu boot service checks passed"
