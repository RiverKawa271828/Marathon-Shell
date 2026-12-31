#!/bin/sh
# Run as root on M2381. Arguments: new /run directory, duration in seconds.
# Drive the workload separately. Never remove devices or change PM policy here.
set -eu
umask 077
out=${1:?specify a new directory directly under /run}
duration=${2:-20}
case "$out" in /run/*) ;; *) exit 2 ;; esac
case "${out#/run/}" in ""|*/*) exit 2 ;; esac
case "$duration" in ""|*[!0-9]*) exit 2 ;; esac
[ "$duration" -gt 0 ] && [ "$duration" -le 120 ] || exit 2

d=/sys/kernel/debug
f=/sys/kernel/tracing/instances/m20clk_$$
mkdir "$out"
cd "$out"
mkdir "$f"
cleanup() {
    set +e
    echo 0 > "$f/tracing_on"
    echo 0 > "$f/events/enable"
    rmdir "$f"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
echo 0 > "$f/tracing_on"
echo 2048 > "$f/buffer_size_kb"
for event in clk_prepare clk_unprepare clk_enable clk_disable; do
    p=$f/events/clk/$event
    echo 'name ~ "gcc_gpu_*" || name ~ "*pcie*" || name ~ "gpu_cc_*"' > "$p/filter"
    echo 1 > "$p/enable"
done
for event in clk_enable clk_disable; do
    echo 'stacktrace:4 if name == "gcc_gpu_snoc_dvm_gfx_clk"' > "$f/events/clk/$event/trigger"
done
for event in rpm_status rpm_suspend rpm_resume; do
    p=$f/events/rpm/$event
    echo 'name ~ "*3da0000*" || name ~ "*3d6a000*" || name ~ "*3d00000*" || name ~ "*1c00000*" || name ~ "*1c06000*" || name == "0000:01:00.0" || name == "0000:00:00.0" || name == "100000.clock-controller"' > "$p/filter"
    echo 1 > "$p/enable"
done

snapshot() {
    echo "$1" > "$f/trace_marker"
    # clk_summary resumes providers. Read the raw counts only, even at zero.
    for path in "$d"/clk/gcc_gpu_* "$d"/clk/gcc_*pcie* "$d"/clk/gpu_cc_*; do
        read -r prepared < "$path/clk_prepare_count"
        read -r enabled < "$path/clk_enable_count"
        echo "${path##*/} $prepared $enabled"
    done > "$1.clocks"
    for path in /sys/bus/platform/devices/3da0000.iommu /sys/bus/platform/devices/3d00000.gpu \
                /sys/bus/platform/devices/100000.clock-controller /sys/bus/platform/devices/1c00000.pcie \
                /sys/bus/platform/devices/1c06000.phy /sys/bus/pci/devices/0000:01:00.0; do
        if [ -d "$path/power" ]; then
            echo "${path##*/} $(cat "$path/power/runtime_status") $(cat "$path/power/runtime_usage")"
        fi
    done > "$1.pm"
    cat "$d/pm_genpd/pm_genpd_summary" > "$1.dom"
    cat "$d/interconnect/interconnect_summary" > "$1.icc"
    grep 'active=' "$d/dri/0/state" > "$1.screen"
}
echo 1 > "$f/tracing_on"
snapshot before
sleep "$duration"
snapshot after
echo 0 > "$f/tracing_on"
cat "$f/trace" > trace
awk '/entries-in-buffer\/entries-written:/ {
    split($3, n, "/")
    ok = n[1] == n[2] && n[1] > 0
}
END { exit !ok }' trace || {
    echo "Incomplete trace, shorten the capture." >&2
    exit 1
}
