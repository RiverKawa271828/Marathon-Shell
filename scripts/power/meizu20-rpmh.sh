#!/bin/sh
# Meizu 20 r222 ARM64. Run as root on the phone, preferably from systemd-run.
# Arguments: new output directory under /run, settling seconds, sample seconds.
# The caller controls USB and the display. No radio or PM policy changes here.
set -eu
umask 077
out=${1:?supply a new /run/ directory}
delay=${2:-15}
duration=${3:-22}
case "$out" in /run/*) ;; *) exit 2 ;; esac
case "${out#/run/}" in ""|*/*) exit 2 ;; esac
for n in "$delay" "$duration"; do
    case "$n" in ""|*[!0-9]*) exit 2 ;; esac
    [ "$n" -le 300 ] || exit 2
done
[ "$duration" -gt 0 ] || exit 2
[ "$(uname -m)" = aarch64 ]
d=/sys/kernel/debug
t=/sys/kernel/tracing
g=m20rpmh_$$
f=$t/instances/$g
mkdir "$out"
cd "$out"
cat "$d/cmd-db" > db
grep -q '^0x30000: cx.lvl ' db
mkdir "$f"
vote=0
flush=0
cleanup() {
    set +e
    echo 0 > "$f/tracing_on"
    echo 0 > "$f/events/enable"
    rmdir "$f"
    if [ "$flush" = 1 ]; then echo "-:$g/flush" >> "$t/kprobe_events"; fi
    if [ "$vote" = 1 ]; then echo "-:$g/vote" >> "$t/kprobe_events"; fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
echo 0 > "$f/tracing_on"
echo 2048 > "$f/buffer_size_kb"
# rpmh_write_async(dev, state, struct tcs_cmd *cmds, n). Read the first command.
echo "p:$g/vote rpmh_write_async state=%x1:u32 addr=+0(%x2):x32 data=+4(%x2):x32" >> "$t/kprobe_events"
vote=1
echo "r:$g/flush rpmh_flush ret=\$retval:s32" >> "$t/kprobe_events"
flush=1
echo 'addr == 196608' > "$f/events/$g/vote/filter"
echo 1 > "$f/events/$g/enable"
event=$f/events/rpmh/rpmh_send_msg
echo 'state != 2 || addr == 196608 || (addr >= 327680 && addr < 327936)' > "$event/filter"
echo 1 > "$event/enable"
echo 1 > "$f/tracing_on"
echo settling > "$f/trace_marker"
sleep "$delay"
for i in a b; do
    echo "$i" > "$f/trace_marker"
    for item in apss cxsd aosd modem ddr_stats; do
        cat "$d/qcom_stats/$item" > "$i.$item"
    done
    cat "$d/pm_genpd/pm_genpd_summary" > "$i.dom"
    cat "$d/interconnect/interconnect_summary" > "$i.icc"
    cat /sys/bus/platform/devices/a600000.usb/power/runtime_status > "$i.usb"
    cat /sys/class/udc/a600000.usb/state >> "$i.usb"
    grep 'active=' "$d/dri/0/state" > "$i.screen"
    cat /sys/bus/platform/devices/100000.clock-controller/power/runtime_usage > "$i.gcc"
    # clk_summary would resume providers. These are raw debugfs counters.
    for path in "$d"/clk/gcc_*/clk_prepare_count; do
        read -r count < "$path"
        if [ "$count" -gt 0 ]; then
            clock=${path%/*}
            read -r enabled < "$clock/clk_enable_count"
            echo "${clock##*/} $count $enabled"
        fi
    done > "$i.clocks"
    if [ "$i" = a ]; then sleep "$duration"; fi
done
echo 0 > "$f/tracing_on"
cat "$f/trace" > trace
awk '/entries-in-buffer\/entries-written:/ {
    split($3, entries, "/")
    ok = entries[1] == entries[2] && entries[1] > 0
}
END { exit !ok }' trace || {
    echo "Trace incomplete. Use a shorter interval." >&2
    exit 1
}
