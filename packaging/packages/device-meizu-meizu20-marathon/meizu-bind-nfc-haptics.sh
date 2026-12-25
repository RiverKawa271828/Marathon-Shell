#!/bin/sh
# Meizu 20 (m2381): bind the boot-orphan GENI SE 994000 (i2c_hub_5,
# haptics AW8697 @0x5a).
# 2026-10-04 device day: verified safe with live traffic on-device
# (994000: bus scan + chip ID read over i2c). It never auto-binds at
# boot (autoprobe race family, same disease as 988000 pre-retimer-unit).
# 880000 stays LETHAL - do NOT extend.
autoprobe=/sys/bus/platform/drivers_autoprobe
original=$(cat "$autoprobe") || exit 1
trap 'echo "$original" > "$autoprobe"' EXIT
echo 0 > "$autoprobe" || exit 1
modprobe i2c_qcom_geni 2>/dev/null || true
driver=/sys/bus/platform/drivers/geni_i2c
for bus in 994000.i2c a80000.i2c; do
    [ -L "$driver/$bus" ] || echo "$bus" > "$driver/bind" || exit 1
done
echo "$original" > "$autoprobe" || exit 1
trap - EXIT
modprobe nxp_nci_i2c
# The I2C child was created while automatic probing was suspended.
for chip in /sys/bus/i2c/devices/*-0028; do
    [ -e "$chip/of_node/compatible" ] || continue
    grep -q 'nxp,nxp-nci-i2c' "$chip/of_node/compatible" || continue
    [ -L "$chip/driver" ] || echo "${chip##*/}" > /sys/bus/i2c/drivers_probe
done
