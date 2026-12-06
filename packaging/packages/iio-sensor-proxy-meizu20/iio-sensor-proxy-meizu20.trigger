#!/bin/sh
# Upgrade = binary swap WITHOUT process restart (r15 lesson: proxy upgrades
# r4-r7 all landed while PID 934 kept running the r3 binary — and the
# pinned-subpackage orphan purge had eaten the unit file too; deploy rule
# now: main+systemd+udev always together, plus this auto-restart).
systemctl try-restart iio-sensor-proxy.service 2>/dev/null || true
exit 0
