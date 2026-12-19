#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Presets enable the shake service at first install without starting it.
# Start it on a running system and reload its binary and unit on upgrades.
systemctl daemon-reload 2>/dev/null || true
if systemctl --quiet is-active multi-user.target &&
	systemctl --quiet is-enabled ringlight-sensor.service; then
	systemctl restart ringlight-sensor.service 2>/dev/null || true
else
	systemctl try-restart ringlight-sensor.service 2>/dev/null || true
fi
# prox-guard was retired in r52 (pocket blanking belongs in the shell, while
# the proximity sensor driver itself stays active via iio-sensor-proxy). Clean
# up any leftover user-unit enablement/running instance on upgrade across all
# active user runtimes (UID 10000 on pmOS/Plasma, UID 1000 on Marathon, etc.).
rm -f /etc/systemd/user/graphical-session.target.wants/prox-guard.service \
	/home/*/.config/systemd/user/graphical-session.target.wants/prox-guard.service \
	2>/dev/null || true
for rundir in /run/user/*; do
	[ -d "$rundir" ] || continue
	uid=${rundir##*/}
	case "$uid" in *[!0-9]*|"") continue ;; esac
	uname=$(awk -F: -v u="$uid" '$3 == u { print $1; exit }' /etc/passwd 2>/dev/null || true)
	[ -n "$uname" ] || continue
	if command -v runuser >/dev/null 2>&1; then
		runuser -u "$uname" -- env XDG_RUNTIME_DIR="$rundir" \
			systemctl --user stop prox-guard.service 2>/dev/null || true
		runuser -u "$uname" -- env XDG_RUNTIME_DIR="$rundir" \
			systemctl --user daemon-reload 2>/dev/null || true
	fi
done
exit 0
