#!/bin/sh
# ALSA UCM owns the mixer. Only observe the active speaker path here.
# Keep the unit name and success message for the offline self-check.
CARD=MEIZU20
FAILFLAG=/run/nura-audio/dsp-path-failed

dsp_is() {	# $1 amp, $2 ctl suffix, $3 expected byte string
	# r104: anchor on the ': values=' output line.  amixer also prints
	# "; type=BYTES,access=...,values=4" (the element WIDTH) on read
	# errors, and matching that bare "values=" line is exactly how the
	# old verify passed green on an EPERM'd/unset control.
	amixer -c "$CARD" cget "name=$1 DSP1 Protection cd $2" 2>/dev/null \
		| grep -q ": values=$3$"
}

voice_idle() {
	for route in /sys/bus/aprbus/devices/*/voice_route; do
		[ -e "$route" ] || continue
		[ "$(cat "$route")" = off ] || return 1
	done
}

play_silence() {
	su -s /bin/sh user -c '
		export XDG_RUNTIME_DIR="/run/user/$(id -u)"
		export PULSE_SERVER="unix:$XDG_RUNTIME_DIR/pulse/native"
		[ -S "$XDG_RUNTIME_DIR/pulse/native" ] || exit 2
		sink=alsa_output.platform-sound.HiFi__Speaker__sink
		# The Pulse socket can exist before WirePlumber publishes the card.
		timeout 3 pactl get-sink-mute "$sink" >/dev/null 2>&1 || exit 2
		# Three seconds of stereo S16_LE. Never leave a raw file in /tmp.
		dd if=/dev/zero bs=19200 count=30 2>/dev/null |
			timeout 8 pacat --playback --format=s16le --rate=48000 --channels=2 \
				--device="$sink"
	'
}

verify_amp() {
	dsp_is "$1" CSPL_STATE "0x00,0x00,0x00,0x00" &&
		dsp_is "$1" CAL_R_SELECTED "$2" &&
		amixer -c "$CARD" cget "name=$1 DACPCM Source" 2>/dev/null |
			grep -q ': values=3$'
}

powered_verify() {
	voice_idle || return 2
	play_silence &
	player=$!
	verified=1
	# Volatile controls return EPERM once PipeWire suspends the card.
	for tick in 1 2 3; do
		sleep 1
		kill -0 "$player" 2>/dev/null || break
		if verify_amp SPK "0x00,0x00,0x25,0x7f" &&
		   verify_amp RCV "0x00,0x00,0x21,0xb2"; then
			verified=0
			break
		fi
	done
	wait "$player" || return 2
	return "$verified"
}

# Do not block the graphical session. Wait for ASoC to register the card,
# then allow the user's PipeWire session to publish the built-in sink.
mkdir -p /run/nura-audio
n=0
while [ ! -d "/proc/asound/$CARD" ] && [ "$n" -lt 150 ]; do
	sleep 3
	n=$((n + 1))
done
if [ -d "/proc/asound/$CARD" ]; then
	n=0
	while [ "$n" -lt 12 ]; do
		if powered_verify; then
			rm -f "$FAILFLAG"
			echo "meizu-audio-route: CSPL protection RUNNING (CAL_R SPK 9599 / RCV 8626), DACPCM=DSP_TX1"
			exit 0
		else
			result=$?
		fi
		if [ "$result" = 1 ]; then
			echo "meizu-audio-route: powered DSP readback did not match"
			break
		fi
		n=$((n + 1))
		[ "$n" -ge 12 ] || sleep 5
	done
fi
touch "$FAILFLAG"
echo "meizu-audio-route: DSP PATH FAILED (verification) - flag $FAILFLAG"
exit 1
