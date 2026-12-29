#!/bin/sh
# marathon-fingerprint against fake fprintd-enroll and fprintd-delete that
# log their arguments.
# Usage: test-fingerprint.sh <path to marathon-fingerprint>
set -eu

here=$(cd "$(dirname "$0")" && pwd)
source_helper=$1
PKEXEC_UID=$(id -u)
[ "$PKEXEC_UID" -ge 1000 ] || { echo "SKIP: needs a uid of 1000 or more"; exit 0; }
user=$(id -un)
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
mkdir "$W/bin"
# Point this test copy at a private device config. The installed helper uses
# the packaged absolute path even when invoked through pkexec.
helper=$W/marathon-fingerprint
sed -e "s|/etc/marathon/fingerprint-sensor.conf|$W/fingerprint-sensor.conf|g" \
    -e "s|/usr/bin/marathon-fp-hal|$W/bin/marathon-fp-hal|g" \
    -e "s|/etc/marathon-fingerprint/hal.conf|$W/hal.conf|g" "$source_helper" > "$helper"
cat > "$W/bin/fprintd-enroll" <<EOF2
#!/bin/sh
echo "\$*" > "$W/enroll-args"
echo "Using device /net/reactivated/Fprint/Device/0"
echo "Enrolling \$2 finger."
if [ -n "\${HANG:-}" ]; then
	sleep 30 &
	delay=\$!
	trap 'kill "\$delay" 2>/dev/null; wait "\$delay" 2>/dev/null; echo stopped > "$W/enroll-stopped"; exit 1' TERM
fi
echo "Enroll result: enroll-stage-passed"
[ -z "\${HANG:-}" ] || wait "\$delay"
echo "Enroll result: enroll-retry-scan"
echo "Enroll result: enroll-stage-passed"
echo "Enroll result: \${LAST:-enroll-completed}"
[ "\${LAST:-enroll-completed}" = enroll-completed ]
EOF2
cat > "$W/bin/fprintd-delete" <<EOF2
#!/bin/sh
echo "\$*" > "$W/delete-args"
[ -z "\${DELETE_FAIL:-}" ]
EOF2
cat > "$W/bin/marathon-fp-hal" <<EOF2
#!/bin/sh
if [ "\$3" = --delete ]; then
	echo "\$4 \$5" > "$W/removed"
	[ -z "\${REMOVE_FAIL:-}" ] || exit 1
	exit 0
fi
echo "\$*" > "$W/arm-args"
if [ -n "\${ARM_FAIL:-}" ]; then
	echo "arm: ERR sensor unavailable"
	exit 1
fi
sleep 30 &
trap 'echo stopped > "$W/arm-stopped"; exit 1' TERM
wait
EOF2
chmod +x "$W/bin/fprintd-enroll" "$W/bin/fprintd-delete" "$W/bin/marathon-fp-hal"
: > "$W/hal.conf"
PATH="$W/bin:$PATH"
export PATH PKEXEC_UID

fail() {
	echo "FAIL: $*" >&2
	exit 1
}

# Like the shell's pkexec pipe, stdin stays open: at end of input the
# helper stops the enrolment.
mkfifo "$W/stdin"
exec 5<> "$W/stdin"

run() {
	rc=0
	sh "$helper" "$@" < "$W/stdin" > "$W/out" 2> "$W/err" || rc=$?
}

# A device that opts out of enrollment (no trusted HAL) is refused before
# ever launching the independent fprintd backend. The Meizu 20 config
# itself no longer disables enrollment: its HAL is shipped in the image.
cp "$here/../../packaging/packages/device-meizu-meizu20-marathon/fingerprint-sensor.conf" "$W/"
printf 'enrollment-disabled=true\n' >> "$W/fingerprint-sensor.conf"
run enroll right-index-finger
[ "$rc" = 1 ] || fail "disabled enrollment exited $rc"
grep -q 'trusted fingerprint enrollment authorization is unavailable' "$W/err" ||
	fail "unexpected rejection: $(cat "$W/err")"
[ ! -e "$W/enroll-args" ] && [ ! -s "$W/out" ] ||
	fail "enrollment reached the backend despite being disabled"
rm "$W/fingerprint-sensor.conf"

run enroll right-index-finger
[ "$rc" = 0 ] || fail "enroll exited $rc: $(cat "$W/err")"
[ "$(cat "$W/enroll-args")" = "-f right-index-finger $user" ] || fail "enroll ran with $(cat "$W/enroll-args")"
printf 'enroll-stage-passed\nenroll-retry-scan\nenroll-stage-passed\nenroll-completed\n' | cmp -s - "$W/out" ||
	fail "enroll printed $(cat "$W/out")"
[ "$(cat "$W/arm-args")" = "--config $W/hal.conf --arm-enroll $user" ] ||
	fail "HAL arm ran with $(cat "$W/arm-args")"
i=0
while [ ! -e "$W/arm-stopped" ] && [ $i -lt 20 ]; do sleep 0.1; i=$((i + 1)); done
[ -e "$W/arm-stopped" ] || fail "HAL arm was not stopped after enrollment"
rm -f "$W/arm-stopped" "$W/arm-args"

LAST=enroll-failed run enroll left-thumb
[ "$rc" = 1 ] || fail "a failed enrolment exited $rc"
[ "$(tail -n 1 "$W/out")" = enroll-failed ] || fail "a failed enrolment printed $(cat "$W/out")"

# A dead HAL must end the pending fprintd request while stdin stays open.
rc=0
ARM_FAIL=1 HANG=1 timeout 5 sh "$helper" enroll right-thumb < "$W/stdin" > "$W/out" 2> "$W/err" || rc=$?
[ "$rc" = 1 ] || fail "failed arm exited $rc"
grep -q 'sensor unavailable' "$W/err" || fail "lost HAL error"
rm -f "$W/enroll-stopped"

# Closing stdin stops the enrolment.
mkfifo "$W/in"
rc=0
: > "$W/out"
HANG=1 sh "$helper" enroll right-thumb < "$W/in" > "$W/out" 2> "$W/err" &
pid=$!
exec 4> "$W/in"
for _ in 1 2 3 4 5 6 7 8 9 10; do
	[ -s "$W/out" ] && break
	sleep 0.2
done
[ "$(cat "$W/out")" = enroll-stage-passed ] || fail "before the stop it printed $(cat "$W/out")"
exec 4>&-
wait "$pid" || rc=$?
[ "$rc" = 1 ] || fail "a stopped enrolment exited $rc"
[ -e "$W/enroll-stopped" ] || fail "fprintd-enroll was not interrupted"
i=0
while [ ! -e "$W/arm-stopped" ] && [ $i -lt 20 ]; do sleep 0.1; i=$((i + 1)); done
[ -e "$W/arm-stopped" ] || fail "HAL arm was not interrupted on cancel"
rm -f "$W/arm-stopped" "$W/arm-args"

# An already closed pipe also cancels the request without hanging.
rc=0
HANG=1 timeout 5 sh "$helper" enroll right-thumb < /dev/null > "$W/out" 2> "$W/err" || rc=$?
[ "$rc" = 1 ] || fail "enrollment with closed stdin exited $rc"

# A new request after cancellation can run to completion.
run enroll right-thumb
[ "$rc" = 0 ] || fail "retry after cancellation exited $rc"
[ "$(tail -n 1 "$W/out")" = enroll-completed ] || fail "retry did not complete"

REMOVE_FAIL=1 run delete right-thumb
[ "$rc" = 1 ] && [ ! -e "$W/delete-args" ] || fail "HAL failure lost the stub"
run delete right-thumb
[ "$(cat "$W/removed")" = "$user right-thumb" ] || fail "wrong finger requested"
[ "$rc" = 0 ] && [ ! -e "$W/delete-args" ] || fail "helper deleted the stub directly"
run delete
[ "$rc" = 0 ] && [ "$(cat "$W/removed")" = "$user all" ] || fail "wrong HAL bulk request"
[ ! -e "$W/delete-args" ] || fail "helper bypassed HAL for bulk removal"
rm "$W/hal.conf" "$W/removed"
DELETE_FAIL=1 run delete right-thumb
[ "$rc" = 1 ] || fail "ignored ordinary reader failure"
run delete right-thumb
[ "$rc" = 0 ] && [ "$(cat "$W/delete-args")" = "$user -f right-thumb" ] || fail "ordinary reader single"
run delete
[ "$rc" = 0 ] && [ ! -e "$W/removed" ] || fail "ordinary reader required a HAL"
[ "$(cat "$W/delete-args")" = "$user" ] || fail "delete all ran with $(cat "$W/delete-args")"

run enroll ring-finger
[ "$rc" = 2 ] || fail "an unknown finger exited $rc"
run delete right-thumb left-thumb
[ "$rc" = 2 ] || fail "two fingers exited $rc"
PKEXEC_UID=0 run delete
[ "$rc" = 2 ] || fail "root's own prints exited $rc"
echo PASS
