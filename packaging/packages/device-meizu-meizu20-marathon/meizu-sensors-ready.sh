#!/bin/sh
# Meizu 20 (m2381): SSC readiness gate + iio-sensor-proxy re-announce.
#
# The sensors PD (ADSP sensor_pd) registers its sns_client QRTR service
# (0x190) long after boot; iio-sensor-proxy runs earlier, scans, finds
# nothing and exits ("No sensors or missing kernel drivers") - and D-Bus
# name activation does NOT retry afterwards, so the proxy stays dead
# until something restarts it (liuqin pitfall
# docs/meizu20/liuqin-slpi-sensors-mining.md section 3.1).
#
# Start probing immediately. The ADSP can be ready well before the old
# 20-second delay. Keep the slow retry path for late firmware boots.
n=0
while [ "$n" -lt 35 ]; do
	if timeout 4 ssccli --sensor accelerometer --timeout 1 2>/dev/null \
		| grep -q "Accelerometer sensor measurement"
	then
		# plain restart: the boot-time proxy exited ("no sensors"), and
		# try-restart is a no-op on an inactive unit - the exact case
		# this gate exists for.
		systemctl restart iio-sensor-proxy.service 2>/dev/null || true
		exit 0
	fi
	n=$((n + 1))
	if [ "$n" -lt 12 ]; then
		sleep 1
	else
		sleep 10
	fi
done
echo "SSC sensors never became ready; iio-sensor-proxy not re-announced" >&2
exit 0
