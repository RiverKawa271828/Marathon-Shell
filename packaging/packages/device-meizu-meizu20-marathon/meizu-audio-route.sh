#!/bin/sh
# Meizu 20 (m2381) daily-use playback routing - audio DSP round S2 (2026-12-05),
# r104 calibration-delivery fixes (2026-12-06 offline verdict + live repro).
# Two jobs, both required for a desktop that makes sound after every boot:
#
# 1. BIND RETRY. The snd-sc8280xp machine driver does not autoprobe (of
#    modalias T(null)) and a single early bind write fails with -EAGAIN
#    while the ADSP/q6 components are still down (~90s boot). Poll-retry
#    the bind until card0 exists. The separate meizu-sndcard-bind unit
#    stays as a harmless early belt-and-braces attempt.
#
# 2. DSP SPEAKER-PROTECTION PATH AS THE DELIVERY (12-04 user verdict:
#    "no direct drive as delivery, align upstream/stock").  Both CS35L45
#    amps run their CSPL protection DSP (DACPCM=DSP_TX1), exactly like
#    stock Flyme.
#
#    CALIBRATION = stock "DSP Set" semantics via the S1 kernel controls
#    (fork bb11065041eb).  The "SPK/RCV DSP Set CAL_*" mixer controls
#    only update driver-side cache (safe at any time, no firmware or
#    preload needed, PA cannot interfere); the kernel pushes them into
#    the CSPL XM coefficients at every DSP boot (pre_run, before core
#    start) and logs "DSP1: CSPL state=... CAL_R_SELECTED=...".  So the
#    whole runtime Preload 0 -> cd CAL_* -> Preload 1 dance is GONE.
#    The kernel-side flow also makes the r177 "wrote CAL while running"
#    hazard structurally impossible.
#
#    r104 ORDERING (12-06 verdict, journal-proven): the cset loop below
#    powers the amps (AMP Enable:on) and boots the DSP (Firmware
#    toggle) BEFORE anything set the calibration - boot #1 ran with the
#    driver cache still at the 8392 defaults, CSPL init latched
#    SEL=8392, and no later power cycle applied the real values (cache
#    writes alone never reach the DSP; only a boot does).  Stock HAL
#    writes "DSP Set" BEFORE enabling the speaker path - we now do the
#    same: DSP Set FIRST, then the mixer loop, so every boot applies
#    9599/8626 from the very first one.
#
#    r104 VERIFY: the old verify_amp() read "$2" inside the nested
#    function - i.e. verify_amp's own (empty) second argument - so the
#    CAL_R_SELECTED check degenerated to "any values= line matches"
#    and verification reported SUCCESS while SEL was still 8392
#    (00:13:34 boot log: "RUNNING" + telemetry SELECTED=0x20c8 in the
#    same second).  The expected byte string is now an explicit
#    argument and dsp_is anchors on the ': values=' output line.
#
#    r104 SENTINEL: the drift self-heal parsed its spec with cut -d:
#    -f6-9/-f10/-f11 against a 5-field spec, fed dsp_set_cal empty
#    values and bailed on the first cset - the "self-heal" was a
#    silent no-op since r33 (journal: zero pre_run lines from every
#    sentinel fire).  Explicit fields now; a decay re-runs the full
#    calibration boot (Preload 0/1 + powered pulse = a real power
#    cycle, which is the only thing that applies the cache).
#
#    Values = THIS UNIT's factory calibration from the Flyme forensics
#    dump (same m2381): SPK 9599 / RCV 8626, ambient 30;
#    checksum = CAL_R + 1 (kernel derives it on the CAL_R write too).
#    Re-measure if the amps or speakers are ever replaced.
#
#    r107 DACPCM IN THE DELIVERY PATH: CSPL init only completes when the
#    DSP TX path is in the DAPM graph (DACPCM=DSP_TX1) - with the mux
#    elsewhere a stream powers the amp but the CSPL init never finishes
#    (SEL stays 0; "CSPL running" fast-switch lines are a stale RUNNING
#    report, proven 12-06: pin DACPCM + one pulse = SEL 9599/8626).  The
#    old "gate DACPCM on calibration success" design was self-defeating
#    (the calibration itself cannot complete ungated) and left the
#    power-on default ASP_RX2 = literal direct routing on failure, which
#    the 12-04 verdict forbids.  DACPCM=DSP_TX1 is now pinned in the
#    mixer loop: the delivery is always the protected DSP path, and a
#    failed calibration still cannot fall back to direct drive.
#
#    Operating point (r44/r46 loudness round, user-tested): stream
#    volume 12740 (slider 60% = flyme 100% cap), SPK Digital 409 /
#    Analog 3, RCV Digital 375 / Analog 3.  The 44-char truncated name
#    below IS the real control name (the full "...Playback Volume"
#    name does not exist - set it and you silently keep zero).
# Idempotent; pure userspace; opens no PCM device (pulseaudio may own
# hw:0,0) - amixer only touches controls.

CARD=MEIZU20
BIND=/sys/bus/platform/drivers/snd-sc8280xp/bind
FAILFLAG=/run/nura-audio/dsp-path-failed

# --legacy keeps the r100 runtime cd CAL_* dance (transition insurance
# for a kernel without the S1 "DSP Set" controls; normal boots must not
# set this).
LEGACY=0
[ "$1" = "--legacy" ] && LEGACY=1

# r27: 150 x 3s = 450s budget. The ADSP boot (which the machine probe
# waits for) has been observed anywhere between ~75s and ~290s after
# boot (meizu-pas starts late on some boots); the first S3 attempt had
# a 270s budget and missed the ADSP by one retry cycle.
i=0
while [ $i -lt 150 ]; do
	test -d "/proc/asound/$CARD" && break
	echo sound > "$BIND" 2>/dev/null
	i=$((i + 1))
	sleep 3
done
test -d "/proc/asound/$CARD" || {
	echo "meizu-audio-route: card $CARD never appeared (ADSP up? amps bound?)"
	exit 1
}

mkdir -p /run/nura-audio
rm -f "$FAILFLAG"

# --- CSPL speaker protection calibration helpers ----------------------
# cd CAL_* XM words (debugfs .../DSP1/controls): CAL_R=7, CAL_AMBIENT=8,
# CAL_STATUS=9, CAL_CHECKSUM=10, CAL_R_SELECTED=11, CSPL_STATE=2.
DSP1=/sys/kernel/debug/asoc/MEIZU20

dsp_cset() {	# $1 amp, $2 ctl suffix, $3 byte value
	amixer -c 0 cset "name=$1 DSP1 Protection cd $2" "$3" >/dev/null 2>&1
}

dsp_has() {	# $1 amp, $2 ctl suffix -> control exists
	amixer -c 0 cget "name=$1 DSP1 Protection cd $2" >/dev/null 2>&1
}

dsp_is() {	# $1 amp, $2 ctl suffix, $3 expected byte string
	# r104: anchor on the ': values=' output line.  amixer also prints
	# "; type=BYTES,access=...,values=4" (the element WIDTH) on read
	# errors, and matching that bare "values=" line is exactly how the
	# old verify passed green on an EPERM'd/unset control.
	amixer -c 0 cget "name=$1 DSP1 Protection cd $2" 2>/dev/null \
		| grep -q ": values=$3"
}

be4() {	# $1 decimal -> MSB-first byte string as amixer prints it
	printf "0x%02x,0x%02x,0x%02x,0x%02x" \
		$(($1 >> 24 & 255)) $(($1 >> 16 & 255)) $(($1 >> 8 & 255)) $(($1 & 255))
}

# Stock "DSP Set" write: cache only, any time.  Kernel applies at boot.
dsp_set_cal() {	# $1 amp, $2 CAL_R decimal, $3 CAL_CHECKSUM decimal
	amixer -c 0 cset "name=$1 DSP Set CAL_AMBIENT" 30 >/dev/null 2>&1 || return 1
	amixer -c 0 cset "name=$1 DSP Set CAL_R" "$2" >/dev/null 2>&1 || return 1
	amixer -c 0 cset "name=$1 DSP Set CAL_STATUS" 1 >/dev/null 2>&1 || return 1
	amixer -c 0 cset "name=$1 DSP Set CAL_CHECKSUM" "$3" >/dev/null 2>&1 || return 1
	echo "meizu-audio-route: $1 DSP Set CAL_R=$2 CHECKSUM=$3 (cache; kernel applies at boot)"
	return 0
}

# r104 CALIBRATION FIRST (stock shape: HAL writes DSP Set before enabling
# the path).  The mixer loop below powers the amps and boots both DSPs;
# with the cache already supplied, even boot #1 applies the real values.
if dsp_set_cal "SPK" 9599 9600 && dsp_set_cal "RCV" 8626 8627; then
	: cal cache primed
else
	echo "meizu-audio-route: FAILED DSP Set cache prime (controls missing? kernel < r179?)"
fi

# -- pin the daily operating point --------------------------------------
# r30: no output suppression - every cset result is logged so a boot
# log doubles as mixer-state evidence.
for c in \
	'SECONDARY_MI2S_RX Audio Mixer MultiMedia1:on,off' \
	'stream0.vol_ctrl0 MultiMedia1 Playback Volu:12740' \
	'SPK AMP Enable Switch:on' \
	'RCV AMP Enable Switch:on' \
	'SPK Digital PCM Volume:409' \
	'RCV Digital PCM Volume:375' \
	'SPK Analog PCM Volume:3' \
	'RCV Analog PCM Volume:3' \
	'SPK DSP1 Firmware:Protection' \
	'RCV DSP1 Firmware:Protection' \
	'SPK DACPCM Source:DSP_TX1' \
	'RCV DACPCM Source:DSP_TX1' \
	'SPK DSP_RX1 Source:ASP_RX1' \
	'SPK DSP_RX2 Source:ASP_RX2' \
	'SPK DSP_RX3 Source:VMON' \
	'SPK DSP_RX4 Source:IMON' \
	'SPK DSP_RX5 Source:VDD_BATTMON' \
	'SPK DSP_RX6 Source:VDD_BSTMON' \
	'SPK DSP_RX7 Source:CLASSH_TGT' \
	'SPK DSP_RX8 Source:VDD_BATTMON' \
	'RCV DSP_RX1 Source:ASP_RX1' \
	'RCV DSP_RX2 Source:ASP_RX2' \
	'RCV DSP_RX3 Source:VMON' \
	'RCV DSP_RX4 Source:IMON' \
	'RCV DSP_RX5 Source:VDD_BATTMON' \
	'RCV DSP_RX6 Source:VDD_BSTMON' \
	'RCV DSP_RX7 Source:CLASSH_TGT' \
	'RCV DSP_RX8 Source:VDD_BATTMON' \
	'SPK ASP_TX1 Source:DSP_TX2' \
	'MultiMedia3 Mixer TX_CODEC_DMA_TX_3:on,off' \
	'VA_AIF1_CAP Mixer DEC0:on' \
	'VA DMIC MUX0:2' \
	'VA DEC0 MUX:0'
do
	name=${c%%:*}
	val=${c#*:}
	amixer -c 0 cset "name=$name" "$val" >/dev/null \
		|| echo "meizu-audio-route: FAILED cset '$name' '$val'"
done

# If pulseaudio already claimed the sinks (manual re-run while playing),
# park them for the duration; PA un-suspends on the next stream itself.
if su -s /bin/sh user -c "XDG_RUNTIME_DIR=/run/user/10000 pactl list sinks" 2>/dev/null \
	| grep -q "State: RUNNING"; then
	echo "meizu-audio-route: sinks busy (PA) - suspending for calibration"
	su -s /bin/sh user -c "XDG_RUNTIME_DIR=/run/user/10000 pactl suspend meizu-spk 1" >/dev/null 2>&1
	su -s /bin/sh user -c "XDG_RUNTIME_DIR=/run/user/10000 pactl suspend alsa_output.platform-sound.HiFi__Speaker__sink 1" >/dev/null 2>&1
fi

cal_amp() {	# $1 amp, $2 CAL_R bytes, $3 CAL_CHECKSUM bytes,
		# $4 CAL_R decimal, $5 CAL_CHECKSUM decimal
	amp=$1

	if [ "$LEGACY" = "1" ]; then
		# r100 dance: preload -> stop -> raw cd CAL_* -> preload -> verify
		amixer -c 0 cset "name=$amp DSP1 Preload Switch" 1 >/dev/null 2>&1
		j=0
		while [ $j -lt 20 ]; do
			dsp_has "$amp" CAL_R && break
			j=$((j + 1))
			sleep 1
		done
		dsp_has "$amp" CAL_R || return 1
		amixer -c 0 cset "name=$amp DSP1 Preload Switch" 0 >/dev/null 2>&1
		dsp_cset "$amp" CAL_AMBIENT "0x00,0x00,0x00,0x1e" || return 1
		dsp_cset "$amp" CAL_R "$2" || return 1
		dsp_cset "$amp" CAL_STATUS "0x00,0x00,0x00,0x01" || return 1
		dsp_cset "$amp" CAL_CHECKSUM "$3" || return 1
		amixer -c 0 cset "name=$amp DSP1 Preload Switch" 1 >/dev/null 2>&1
	else
		# S1 kernel path: cache already primed (r104 writes it before the
		# mixer loop); re-assert and force the boot.  The CSPL
		# init/select only completes with the amp POWERED (it measures
		# VMON/IMON during init) - an unpowered boot leaves the
		# protection inert (SEL=0, telemetry disabled, observed 12-05).
		# So after the boot we power the graph with a short silent
		# pulse via PA (stock shape: calibration + path enable happen
		# together).
		dsp_set_cal "$amp" "$4" "$5" || return 1
		amixer -c 0 cset "name=$amp DSP1 Preload Switch" 1 >/dev/null 2>&1
	fi

	# verify inside the just-booted (awake) window: poll, not single-shot
	# (CSPL_STATE ctl appears at firmware load, values settle at core start).
	# r104: the expected CAL_R byte string is an explicit argument.  The
	# old nested "$2" resolved to verify_amp's OWN (empty) argument and
	# the SEL check matched any "values=" line - a blind green light.
	verify_amp() {	# $1 expected CAL_R byte string
		dsp_is "$amp" CSPL_STATE "0x00,0x00,0x00,0x00" &&
			dsp_is "$amp" CAL_R_SELECTED "$1"
	}

	powered_pulse() {	# 3s silence: powers the DAPM graph so the CSPL
				# init (Re/ambient measurement) completes.  r106:
				# was 0.6s - the DSP boot eats ~0.4s of it and the
				# init regularly missed the powered window (GLOBAL_EN
				# dropped mid-init, SEL stayed 0; every cold-boot
				# attempt failed while XM itself was correct).
		python3 -c "
import array
sr=48000; a=array.array(\"h\")
for i in range(sr * 3):
    a.append(0); a.append(0)
open(\"/tmp/nura-silence.raw\",\"wb\").write(a.tobytes())
" 2>/dev/null || return 0
		su -s /bin/sh user -c "XDG_RUNTIME_DIR=/run/user/10000 pacat --playback --format=s16le --rate=48000 --channels=2 --device=meizu-spk /tmp/nura-silence.raw" >/dev/null 2>&1
		rm -f /tmp/nura-silence.raw
	}

	j=0
	while [ $j -lt 20 ]; do
		verify_amp "$2" && return 0
		[ $j -eq 2 ] && powered_pulse
		j=$((j + 1))
		sleep 1
	done

	# already-booted amp (powered before the cache was primed): park,
	# settle, boot again, and this time complete the init under power
	# with the real calibration.  One retry (card §0.7).  Preload 0 is
	# what actually tears the DSP down - cache writes alone never reach
	# a running DSP, only a boot does (12-06 verdict).
	echo "meizu-audio-route: $amp verify failed - retry with forced reboot"
	amixer -c 0 cset "name=$amp DSP1 Preload Switch" 0 >/dev/null 2>&1
	sleep 3
	amixer -c 0 cset "name=$amp DSP1 Preload Switch" 1 >/dev/null 2>&1
	powered_pulse
	j=0
	while [ $j -lt 20 ]; do
		verify_amp "$2" && return 0
		j=$((j + 1))
		sleep 1
	done

	return 1
}

# r104 cold-boot reality: this unit runs Before=plasma, so pulseaudio (and
# with it the powered_pulse player) is usually NOT up at the first attempt -
# the honest verify then fails where the old blind verify "passed".  Retry
# the calibration pair with a bounded budget: PA comes up ~90s into the
# boot, and the first successful pulse completes CSPL init for real.
ok=0
n=0
while [ "$n" -lt 6 ]; do
	if cal_amp "SPK" "0x00,0x00,0x25,0x7f" "0x00,0x00,0x25,0x80" 9599 9600 &&
	   cal_amp "RCV" "0x00,0x00,0x21,0xb2" "0x00,0x00,0x21,0xb3" 8626 8627; then
		ok=1
		break
	fi
	n=$((n + 1))
	echo "meizu-audio-route: calibration attempt $n failed (pulseaudio up yet?) - retry in 45s"
	sleep 45
done

if [ "$ok" = 1 ]; then
	amixer -c 0 cset "name=SPK DACPCM Source" DSP_TX1 >/dev/null 2>&1
	amixer -c 0 cset "name=RCV DACPCM Source" DSP_TX1 >/dev/null 2>&1
	echo "meizu-audio-route: CSPL protection RUNNING (CAL_R SPK 9599 / RCV 8626), DACPCM=DSP_TX1"
	echo "meizu-audio-route: telemetry SPK SEL=$(amixer -c 0 cget 'name=SPK DSP1 Protection cd CAL_R_SELECTED' 2>/dev/null | grep ': values' | head -1) RCV SEL=$(amixer -c 0 cget 'name=RCV DSP1 Protection cd CAL_R_SELECTED' 2>/dev/null | grep ': values' | head -1)"
	echo "meizu-audio-route: fast-switch: $(dmesg 2>/dev/null | grep 'fast-switch' | tail -2 | tr '\n' ' ')"
else
	touch "$FAILFLAG"
	echo "meizu-audio-route: DSP PATH FAILED (calibration/verification) - flag $FAILFLAG"
	echo "meizu-audio-route: NO fallback pin (12-04 verdict); direct drive = manual diagnostic only"
fi

# r33 drift re-pin + S2 DACPCM sentinel: pulseaudio applies UCM once it
# claims the card and again on every profile enable; re-assert the
# amp-side operating point AND the DSP path when they drift.
# DACPCM enum: 0=Zero 1=ASP_RX1 2=ASP_RX2 3=DSP_TX1 4=DSP_TX2.
i=0
while [ $i -lt 20 ]; do
	sleep 30
	for pair in "RCV:375" "SPK:409"; do
		amp=${pair%%:*}
		target=${pair#*:}
		cur=$(amixer -c 0 cget "name=$amp Digital PCM Volume" 2>/dev/null \
			| grep -o "values=[0-9]*" | tail -1 | cut -d= -f2)
		if [ "$cur" != "$target" ]; then
			amixer -c 0 cset "name=$amp Digital PCM Volume" "$target" >/dev/null \
				|| echo "meizu-audio-route: FAILED re-pin $amp Digital"
			if [ "$amp" = "RCV" ]; then
				amixer -c 0 cset "name=RCV Analog PCM Volume" 3 >/dev/null \
					|| echo "meizu-audio-route: FAILED re-pin RCV Analog"
			fi
			echo "meizu-audio-route: re-pinned $amp (was $cur, target $target)"
		fi
	done
	# DACPCM sentinel: UCM does not touch it (r100), but any stray
	# writer pulling it back to direct drive is caught here.
	for pair in "SPK:3" "RCV:3"; do
		amp=${pair%%:*}
		cur=$(amixer -c 0 cget "name=$amp DACPCM Source" 2>/dev/null \
			| grep -o "values=[0-9]*" | tail -1 | cut -d= -f2)
		if [ "$cur" != "3" ]; then
			amixer -c 0 cset "name=$amp DACPCM Source" DSP_TX1 >/dev/null \
				|| echo "meizu-audio-route: FAILED DACPCM re-pin $amp"
			echo "meizu-audio-route: DACPCM SENTINEL $amp was $cur - re-pinned DSP_TX1"
		fi
	done
	# CAL_R_SELECTED sentinel (12-05 night: SEL can sit at boot-#1
	# defaults when every boot so far predates the cache prime; wrong
	# Re = over-eager limiting = quiet + bad sound).  r104: explicit
	# spec fields - the old cut -f6-9/-f10/-f11 parse yielded empty
	# values, dsp_set_cal bailed, and this heal never ran once (journal:
	# zero pre_run lines from any sentinel fire).  The heal re-runs the
	# full calibration boot: cache re-assert + Preload 0/1 + powered
	# pulse = a real power cycle, the only thing that applies the cache.
	for spec in "SPK:9599" "RCV:8626"; do
		amp=${spec%%:*}
		rdec=${spec#*:}
		cdec=$((rdec + 1))
		rbytes=$(be4 "$rdec")
		cbytes=$(be4 "$cdec")
		sel=$(amixer -c 0 cget "name=$amp DSP1 Protection cd CAL_R_SELECTED" 2>/dev/null \
			| grep "^  : values")
		if [ -n "$sel" ] && ! echo "$sel" | grep -q ": values=$rbytes"; then
			echo "meizu-audio-route: CAL SENTINEL $amp SEL decayed - re-running calibration"
			cal_amp "$amp" "$rbytes" "$cbytes" "$rdec" "$cdec"
		fi
	done
	i=$((i + 1))
done
