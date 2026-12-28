# Lab only. Run in the candidate initramfs, after mounting the physical root
# and before any use of the target system. Never fall through into the old OS.
select_trial() {
    case " $(cat /proc/cmdline) " in
        *" marathon.entry=2 "*) ;;
        *) return 1 ;;
    esac
    slot=/sysroot/.marathon-trial
    test -d "$slot" && test ! -L "$slot" || return 1
    test -f "$slot/armed" && test ! -e "$slot/tried" || return 1
    # Consume before the first use of candidate userspace. A second attempt
    # needs a new authorization from the old OS.
    mv "$slot/armed" "$slot/tried" && sync || return 1
    (cd "$slot" && sha256sum -c .trial-checks >/dev/null) || return 1
    mkdir /trial || return 1
    mount --bind "$slot" /trial || return 1
    mount --bind /sysroot/home /trial/home || return 1
    mount -o remount,bind,ro /trial/home || return 1
    grep -q ' /trial/home ro,' /proc/self/mountinfo || return 1
    umount /sysroot || return 1
    mount -o move /trial /sysroot || return 1
}
select_trial || {
    echo "TRIAL BLOCKED" >/dev/console
    sync
    reboot -f
    while :; do sleep 1; done
}
