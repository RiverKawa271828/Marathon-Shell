#!/bin/sh
# Meizu 20 (m2381): safe i2c_qcom_geni load - 988000 (i2c_hub_2) only.
# VERDICT 2026-09-30 (unattended round): 988000.i2c is SAFE (whitelist candidate)
# - bind returned instantly, i2c-3 adapter appeared, nb7vpq904m typec-retimer
# bound ("inverted data lanes mapping"), fsa4480@42 -ENODEV (harmless).
# 880000.i2c remains LETHAL - do NOT extend this to it.
# Same pattern as meizu-touch-load.sh; binding is session-only (lost on reboot).
# Touch normally binds this controller first. Keep a fallback for a missed bind.
driver=/sys/bus/platform/drivers/geni_i2c
[ -L "$driver/988000.i2c" ] && exit 0
autoprobe=/sys/bus/platform/drivers_autoprobe
original=$(cat "$autoprobe") || exit 1
trap 'echo "$original" > "$autoprobe" || exit 1' EXIT
trap 'exit 1' HUP INT TERM
echo 0 > "$autoprobe" || exit 1
modprobe i2c_qcom_geni || exit 1
[ -L "$driver/988000.i2c" ] || echo 988000.i2c > "$driver/bind"
