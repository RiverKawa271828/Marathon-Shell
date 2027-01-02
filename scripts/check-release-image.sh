#!/usr/bin/env bash
# The release gate for a root image built to go to other people's phones.
#
#   check-release-image.sh ROOT.ext4 SHA256SUMS [APORT...]
#
# Fails unless:
#   - root's password field in /etc/shadow is "*" (rootfs or base confext);
#   - no authorized_keys are baked in and sshd is not preset on
#     (MARATHON_DEV_SSH_KEY was empty); with DEV_SSH_KEY=<public key>, a
#     developer image, never released: root and the user may log in with
#     that key alone, and sshd is preset on;
#   - no NetworkManager connection is baked in;
#   - /sbin/init is systemd;
#   - the Meizu 20 image uses the PAS/IPA blacklist override, carrier APN
#     profiles, the PHY-based WoWLAN unit, the Deckard start rule and the
#     matching camera, GN5 autofocus and toolbox files;
#   - every file SHA256SUMS lists is a regular file beside it, not a
#     symlink, and matches its hash;
#   - each APORT named is installed at the pkgver-pkgrel of its APKBUILD in
#     packaging/packages, so no stale cached apk went in;
#   - with RELEASE_APKS=DIR (the apks this commit's CI built), every package
#     the image holds that DIR has a build of is that very build: the same
#     version and the same apk identity (scripts/ci/apk-identity). A version
#     alone can't tell two builds of one pkgrel apart.
set -uo pipefail
ROOT=${1:?usage: check-release-image.sh ROOT.ext4 SHA256SUMS [APORT...]}
SUMS=${2:?usage: check-release-image.sh ROOT.ext4 SHA256SUMS [APORT...]}
shift 2
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APORTS="$(dirname "$HERE")/packaging/packages"
CONFEXT=/usr/lib/confexts/duranium-base-config
fail=0
bad() { echo "FAIL $*"; fail=1; }
cat_img() { debugfs -R "cat $1" "$ROOT" 2> /dev/null; }
exists() { debugfs -R "stat $1" "$ROOT" 2>&1 | grep -q '^Inode:'; }

found=0
for p in /etc/shadow $CONFEXT/etc/shadow; do
    exists "$p" || continue
    found=1
    field=$(cat_img "$p" | awk -F: '$1 == "root" { print $2; n++ } END { if (n != 1) exit 1 }') ||
        { bad "shadow: $p has no single root entry"; continue; }
    if [ "$field" = '*' ]; then echo "ok   shadow: $p root field '*'"; else bad "shadow: $p root field '$field'"; fi
done
[ $found = 1 ] || bad "shadow: no /etc/shadow in the rootfs or the base confext"

if [ -n "${DEV_SSH_KEY:-}" ]; then
    for f in /usr/share/factory/root/.ssh/authorized_keys /usr/share/factory/home/user/.ssh/authorized_keys; do
        if [ "$(cat_img "$f")" = "$DEV_SSH_KEY" ]; then echo "ok   ssh: $f is the developer key"; else bad "ssh: $f is not the developer key alone"; fi
    done
    if cat_img /usr/lib/systemd/system-preset/10-marathon.preset | grep -q '^enable sshd.service'; then
        echo "ok   ssh: sshd is preset on"
    else
        bad "ssh: sshd is not preset on"
    fi
fi
keys=0
[ -z "${DEV_SSH_KEY:-}" ] || keys=dev
for d in /root/.ssh /home/user/.ssh /etc/ssh/authorized_keys.d /usr/share/factory/root/.ssh \
         $CONFEXT/etc/ssh/authorized_keys.d; do
    if exists "$d" && debugfs -R "ls $d" "$ROOT" 2> /dev/null | grep -q authorized_keys; then
        [ $keys = dev ] || { bad "ssh: authorized keys under $d"; keys=1; }
    fi
done
if [ $keys != dev ] && cat_img /usr/lib/systemd/system-preset/10-marathon.preset | grep -q '^enable sshd.service'; then
    bad "ssh: sshd is preset on"; keys=1
fi
[ $keys != 0 ] || echo "ok   ssh: no authorized keys, sshd not preset on"

nm=0
for d in /etc/NetworkManager/system-connections $CONFEXT/etc/NetworkManager/system-connections; do
    if exists "$d" && debugfs -R "ls $d" "$ROOT" 2> /dev/null | grep -q '\.nmconnection'; then
        bad "wifi: baked connection under $d"; nm=1
    fi
done
[ $nm = 1 ] || echo "ok   wifi: no baked connections"

# The pmOS initramfs calls switch_root with /sbin/init. An unpacked
# package can replace the top-level /sbin symlink while /usr/sbin/init
# still points to systemd, so check the path used at boot as well.
for path in /usr/sbin/init /sbin/init; do
    init=$(debugfs -R "stat $path" "$ROOT" 2> /dev/null | sed -n 's/^Fast link dest: "\(.*\)"$/\1/p')
    case $init in
        *systemd) echo "ok   init: $path -> $init" ;;
        *) bad "init: $path must point to systemd (found '${init:-no symlink}')" ;;
    esac
done

dir=$(dirname "$SUMS")
[ -s "$SUMS" ] || bad "sums: $SUMS is empty"
while read -r _ name; do
    if [ -L "$dir/$name" ] || [ ! -f "$dir/$name" ]; then bad "sums: $name is not a regular file"; fi
done < "$SUMS"
if (cd "$dir" && sha256sum --quiet -c "$(basename "$SUMS")"); then
    echo "ok   sums: $(wc -l < "$SUMS") files match $(basename "$SUMS")"
else
    bad "sums: a file does not match $(basename "$SUMS")"
fi

db=$(cat_img /usr/lib/apk/db/installed)
[ -n "$db" ] || db=$(cat_img /lib/apk/db/installed)
[ -n "$db" ] || bad "packages: no apk database in the image"
for aport in "$@"; do
    # shellcheck source=/dev/null disable=SC2154 # pkgver and pkgrel come from the APKBUILD
    want=$(cd "$APORTS/$aport" && set +u && . ./APKBUILD > /dev/null 2>&1 && echo "$pkgver-r$pkgrel")
    have=$(printf '%s\n' "$db" | awk -v p="$aport" '/^P:/ { n = substr($0, 3) } /^V:/ && n == p { print substr($0, 3) }')
    if [ "$have" = "$want" ]; then echo "ok   package: $aport $have"; else bad "package: $aport is '${have:-not installed}', its aport is $want"; fi
    if [ "$aport" = device-meizu-meizu20-marathon ]; then
        # The Android user image and its combined policy must ship together.
        for file in sepolicy file_contexts images/system.img images/vendor.img; do
            exists "/usr/share/deckard/$file" || bad "meizu20: missing Deckard $file"
        done
        cat_img /usr/share/marathon/deckard.cfg | grep -Fx 'ro.sf.lcd_density = 450' >/dev/null ||
            bad "meizu20: missing Deckard display density"
        for path in /usr/libexec/marathon/meizu20-deckard-display /usr/lib/systemd/system/deckard-container.service.d/50-meizu20-deckard-display.conf; do
            exists "$path" || bad "meizu20: missing Deckard density migration $path"
        done
        for path in /usr/bin/lxc-start /usr/bin/python3 /usr/libexec/marathon/meizu20-deckard/lxc-start; do
            exists "$path" || bad "meizu20: missing Deckard launch dependency $path"
        done
        cat_img /usr/lib/systemd/system/deckard-container.service.d/51-meizu20-deckard-gpu.conf |
            grep -Fx 'Environment=PATH=/usr/libexec/marathon/meizu20-deckard:/usr/local/bin:/usr/bin' >/dev/null ||
            bad "meizu20: missing Deckard GPU launch path"
        # Verify the stock loader can discover Turnip without VK_DRIVER_FILES.
        for pkg in mesa-vulkan-freedreno vulkan-loader libdisplay-info; do
            grep -Fxq "P:$pkg" <<< "$db" || bad "meizu20: missing Vulkan package $pkg"
        done
        for path in /usr/lib/libvulkan.so.1 /usr/lib/libvulkan_freedreno.so; do
            exists "$path" || bad "meizu20: missing Vulkan library $path"
        done
        if cat_img /usr/share/vulkan/icd.d/freedreno_icd.aarch64.json |
            python3 -c 'import json, sys
icd = json.load(sys.stdin)["ICD"]
sys.exit(icd["library_path"] != "/usr/lib/libvulkan_freedreno.so")'; then
            echo "ok   meizu20: Turnip ICD points to libvulkan_freedreno.so"
        else
            bad "meizu20: missing or invalid Turnip ICD manifest"
        fi
        for unit in devshell.service qbootctl-meizu.service cell-mm-rescue.service meizu-{quiet,grow-rootfs,touch,amps,retimer,bind-nfc-haptics,sndcard-bind,noswr,sensors-ready,sensors-barrier,power-config,memsleep,wowlan}.service; do
            for base in /usr/lib/systemd/system /etc/systemd/system "$CONFEXT/etc/systemd/system"; do
                if exists "$base/$unit" || exists "$base/multi-user.target.wants/$unit" ||
                   exists "$base/sysinit.target.wants/$unit" || exists "$base/graphical.target.wants/$unit"; then
                    bad "meizu20: retired unit $unit under $base"
                fi
            done
        done
        for path in systemd/system/systemd-growfs-root.service systemd/systemd-growfs \
            systemd/system-generators/nm-initrd-generator.sh; do
            exists "/usr/lib/$path" || bad "meizu20: missing native provider $path"
        done
        cat_img /usr/lib/sysctl.d/60-meizu20-console.conf |
            grep -Fx 'kernel.printk = 1 4 1 7' >/dev/null ||
            bad "meizu20: missing console sysctl setting"
        exists /usr/lib/meizu20/meizu-gnss-qrtr-wait ||
            bad "meizu20: missing QRTR location helper"
        cat_img /usr/lib/systemd/system/meizu-gnss-qrtr-wait.service |
            grep -Fx 'ExecStart=/usr/lib/meizu20/meizu-gnss-qrtr-wait' >/dev/null ||
            bad "meizu20: missing event-driven location wait"
        cat_img /usr/lib/udev/rules.d/80-meizu20-audio.rules |
            grep -F 'ENV{SYSTEMD_WANTS}+="meizu-audio-route.service"' >/dev/null ||
            bad "meizu20: missing ALSA control device trigger"
        for base in /usr/lib/systemd/system /etc/systemd/system "$CONFEXT/etc/systemd/system"; do
            if exists "$base/multi-user.target.wants/meizu-audio-route.service"; then
                bad "meizu20: obsolete audio startup link under $base"
            fi
        done
        cat_img /usr/lib/meizu20/meizu-dsp-mount.sh |
            grep -F 'udevadm wait --timeout=10 "$dev"' >/dev/null ||
            bad "meizu20: missing DSP partition event wait"
        grow_link=/usr/lib/systemd/system/multi-user.target.wants/systemd-growfs-root.service
        debugfs -R "stat $grow_link" "$ROOT" 2>/dev/null |
            grep -F 'Fast link dest: "../systemd-growfs-root.service"' >/dev/null ||
            bad "meizu20: native root growth is not enabled"
        for module in uinput uhid; do
            cat_img /usr/lib/modules-load.d/bluez.conf | grep -Fx "$module" >/dev/null ||
                bad "meizu20: BlueZ no longer loads $module"
        done
        for path in /etc/systemd/system-generators/nm-initrd-generator.sh \
            "$CONFEXT/etc/systemd/system-generators/nm-initrd-generator.sh" \
            /usr/lib/meizu20/meizu-wait-ipa \
            /usr/lib/modules-load.d/meizu20-uinput.conf; do
            if exists "$path"; then bad "meizu20: obsolete override $path"; fi
        done
        if exists /usr/lib/tmpfiles.d/meizu20-retire-mmrescue.conf; then
            bad "meizu20: old tmpfiles rule would re-enable automatic modem rescue"
        fi
        if exists /usr/lib/systemd/system/multi-user.target.wants/iio-sensor-proxy.service; then
            bad "meizu20: login must not wait for SSC discovery"
        fi
        cat_img /usr/lib/systemd/system/iio-sensor-proxy.service |
            grep -Fx 'Environment=MEIZU_WAIT_FOR_SSC=1' >/dev/null ||
            bad "meizu20: missing QRTR sensor activation"
        exists /usr/lib/systemd/system/qbootctl.service ||
            bad "meizu20: missing boot slot marker from qbootctl-systemd"
        cat_img /usr/lib/systemd/system-preset/50-device-meizu-meizu20-marathon.preset |
            grep -Fx 'enable qbootctl.service' >/dev/null ||
            bad "meizu20: qbootctl.service must be preset on"
        if ! cmp -s <(cat_img /usr/lib/systemd/system/rmtfs.service.d/10-unlimited-retry.conf) \
            "$APORTS/$aport/10-unlimited-retry.conf"; then
            bad "meizu20: rmtfs retry policy differs from the device package"
        fi
        vendor_blacklist=$(cat_img /usr/lib/modprobe.d/no-firmware.conf |
            awk '$1 == "blacklist" && $2 != "qcom_q6v5_pas" && $2 != "qcom-q6v5-pas" && $2 != "ipa" { print $2 }' | sort -u)
        root_blacklist=$(cat_img /etc/modprobe.d/no-firmware.conf |
            awk '$1 == "blacklist" { print $2 }' | sort -u)
        if [ -n "$vendor_blacklist" ] && [ "$root_blacklist" = "$vendor_blacklist" ]; then
            echo "ok   meizu20: PAS/IPA firmware blacklist override"
        else
            bad "meizu20: root firmware blacklist must retain the vendor entries except qcom_q6v5_pas and ipa"
        fi

        for profile in meizu-mobile-data-cbnet.nmconnection meizu-mobile-data-cmnet.nmconnection; do
            if cmp -s <(cat_img "/usr/lib/NetworkManager/system-connections/$profile") \
                "$APORTS/$aport/$profile"; then
                echo "ok   meizu20: $profile matches the device package"
            else
                bad "meizu20: $profile is missing or differs from the device package"
            fi
        done

        for pair in \
            'systemd/system/meizu-wowlan@.service meizu-wowlan@.service' \
            'udev/rules.d/85-meizu20-power.rules 85-meizu20-power.rules' \
            'tmpfiles.d/meizu20-power.conf meizu20-power.conf' \
            'systemd/user/background.slice.d/50-meizu-power.conf meizu-background-a510.conf' \
            'systemd/user/session.slice.d/50-meizu-power.conf meizu-session.conf' \
            'systemd/user/meizu-session-floor.service meizu-session-floor.service' \
            'systemd/user/meizu-background-ceiling.service meizu-background-ceiling.service'; do
            read -r path source_file <<< "$pair"
            cmp -s <(cat_img "/usr/lib/$path") "$APORTS/$aport/$source_file" ||
                bad "meizu20: missing or stale power policy $path"
        done

        if cmp -s <(cat_img /usr/share/polkit-1/rules.d/50-marathon-deckard.rules) \
            "$APORTS/marathon-android/50-marathon-deckard.rules"; then
            echo "ok   meizu20: Deckard Polkit start rule matches marathon-android"
        else
            bad "meizu20: Deckard Polkit start rule is missing or differs from marathon-android"
        fi

        for entry in '/etc/dconf/profile/user dconf-profile-user' \
            '/usr/lib/sysctl.d/60-meizu20-console.conf 60-meizu20-console.conf' \
            '/etc/dconf/db/meizu20.d/50-camera meizu20-camera.dconf' \
            '/usr/lib/udev/rules.d/60-meizu20-ir.rules 60-meizu20-ir.rules' \
            '/usr/lib/udev/rules.d/73-meizu20-dma-heap.rules 73-meizu20-dma-heap.rules' \
            '/etc/libcamera/configuration.yaml libcamera-configuration.yaml'; do
            read -r path source <<< "$entry"
            cmp -s <(cat_img "$path") "$APORTS/$aport/$source" ||
                bad "meizu20: $path is missing or differs from the device package"
        done
        exists /etc/dconf/db/meizu20 || bad "meizu20: compiled camera defaults are missing"
        for sensor in s5kgn5sp s5k3p9sx s5kgd2sp03 s5k5e9yx04; do
            cmp -s <(cat_img "/usr/share/libcamera/ipa/softisp/$sensor.yaml") \
                "$APORTS/libcamera/$sensor.yaml" ||
                bad "meizu20: $sensor tuning is missing or differs from libcamera"
        done

        kernel_release=$(cat_img /usr/share/kernel/meizu-meizu20/kernel.release)
        if ! cat_img "/usr/lib/modules/$kernel_release/modules.builtin" | grep -Fx 'kernel/drivers/i2c/busses/i2c-qcom-geni.ko' >/dev/null; then
            bad "meizu20: GENI I2C is not built in"
        fi
        for script in cell-mm-rescue.sh meizu-{touch-load,amps-load,bind-988000,bind-nfc-haptics,sndcard-bind,sensors-ready,sensors-barrier,power-config}.sh; do
            if exists "/usr/lib/meizu20/$script"; then bad "meizu20: retired script $script"; fi
        done
        module="/usr/lib/modules/$kernel_release/kernel/drivers/media/i2c/dw9768.ko"
        if ! exists "$module.zst" && ! exists "$module"; then
            bad "meizu20: GN5 focus lens module is missing"
        fi
        if ! cat_img /usr/share/libcamera/ipa/softisp/s5kgn5sp.yaml | grep -Fxq '  - Af:'; then
            bad "meizu20: GN5 autofocus tuning is missing"
        fi
        grep -Fxq 'P:gst-iris-meizu20' <<< "$db" || bad "meizu20: Iris first-frame fix is missing"
        exists /usr/lib/gstreamer-1.0/libgstvideo4linux2.so || bad "meizu20: V4L2 plugin is missing"
        for path in /usr/bin/ringlight-gui /usr/share/ringlight/marathon/{Main,GnssPage,LightShowPage,InfraredPage,NfcPage}.qml; do
            exists "$path" || bad "meizu20: toolbox is missing $path"
        done
        if ! cat_img /usr/share/applications/meizu20-tools.desktop | grep -Fxq 'Exec=/usr/bin/ringlight-gui'; then
            bad "meizu20: toolbox desktop launcher is missing or has the wrong command"
        fi
    fi
done

if [ -n "${RELEASE_APKS:-}" ]; then
    built=0 stale=0
    while read -r name version ident; do
        have=$(printf '%s\n' "$db" | awk -v p="$name" '
            /^C:/ { c = substr($0, 3) } /^P:/ { n = substr($0, 3) }
            /^V:/ && n == p { print substr($0, 3), c }')
        [ -n "$have" ] || continue
        built=$((built + 1))
        if [ "$have" != "$version $ident" ]; then
            bad "build: $name is ${have%% *} ${have#* }, this commit's build is $version $ident"
            stale=$((stale + 1))
        fi
    done < <(find "$RELEASE_APKS" -maxdepth 1 -name '*.apk' -print0 | xargs -0 -r python3 "$HERE/ci/apk-identity")
    if [ $built -eq 0 ]; then
        bad "build: no package in the image has a build in $RELEASE_APKS"
    elif [ $stale -eq 0 ]; then
        echo "ok   build: $built packages are this commit's builds in $RELEASE_APKS"
    fi
fi

[ -z "${DEV_SSH_KEY:-}" ] || echo "DEVELOPER IMAGE: never release it"
[ $fail = 0 ] && echo "RESULT: PASS" || echo "RESULT: FAIL"
exit $fail
