#!/bin/sh
# Exercise only the calibration helpers, with no real mixer or session bus.
set -eu
dir=$(CDPATH='' cd -- "$(dirname "$0")" && pwd)
script=$dir/../../packaging/packages/device-meizu-meizu20-marathon/meizu-audio-route.sh
sh -n "$script"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sed -n '/^dsp_is()/,/^}/p; /^voice_idle()/,/^}/p; /^play_silence()/,/^}/p; /^verify_amp()/,/^}/p; /^powered_verify()/,/^}/p; /^cal_amp()/,/^}/p' "$script" |
	sed "s|/sys/bus/aprbus/devices/\*/voice_route|$work/voice_route|" >"$work/helpers"
. "$work/helpers"
CARD=MEIZU20
LEGACY=0
expected=0x00,0x00,0x25,0x7f
echo off >"$work/voice_route"
dsp_set_cal() { :; }
amixer() {
	[ "$2" = MEIZU20 ] || return 1
	if [ "$3" = cset ]; then
		echo "$4 $5" >>"$work/writes"
		return 0
	fi
	echo '  ; type=BYTES,access=r--v----,values=4'
	[ -f "$work/powered" ] || return 1
	case "$4" in
		*CSPL_STATE) echo '  : values=0x00,0x00,0x00,0x00' ;;
		*CAL_R_SELECTED) echo "  : values=$expected" ;;
	esac
}
su() {
	[ "$3" = user ] && [ "$4" = -c ] || return 1
	# Run the actual pulse pipeline with a fake session and output sink.
	id() { echo 2345; }
	timeout() {
		[ "$XDG_RUNTIME_DIR" = /run/user/2345 ] || return 1
		[ "$PULSE_SERVER" = unix:/run/user/2345/pulse/native ] || return 1
		[ "$*" = "8 pacat --playback --format=s16le --rate=48000 --channels=2 --device=alsa_output.platform-sound.HiFi__Speaker__sink" ] || return 1
		[ "$(wc -c)" -eq 576000 ] || return 1
		[ "$session" = up ] || return 1
		touch "$work/powered"
		sleep 2
		rm -f "$work/powered"
	}
	eval "$5"
}
check_amp() { cal_amp SPK "$expected" 0x00,0x00,0x25,0x80 9599 9600; }
session=up
check_amp
[ ! -e "$work/powered" ]
session=down
if check_amp; then exit 1; fi
if grep -q 'Preload Switch 0' "$work/writes"; then exit 1; fi
echo speaker >"$work/voice_route"
rm "$work/writes"
if check_amp; then exit 1; fi
[ ! -e "$work/writes" ]
echo 'Meizu audio route checks passed'
