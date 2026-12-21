#!/bin/sh
# Give the background SSC discovery time to re-announce SensorProxy for
# the shell's initial accelerometer check. Let greetd start if it is late.
read -r uptime _ < /proc/uptime
deadline=$(( ${uptime%%.*} + 30 ))
while [ "${uptime%%.*}" -lt "$deadline" ]; do
	if [ "$(busctl --timeout=1s get-property net.hadess.SensorProxy /net/hadess/SensorProxy \
		net.hadess.SensorProxy HasAccelerometer 2>/dev/null)" = 'b true' ]
	then
		exit 0
	fi
	sleep 1
	read -r uptime _ < /proc/uptime
done
echo "Accelerometer still unavailable after 30 seconds; starting the desktop."
exit 0
