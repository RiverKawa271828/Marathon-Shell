#!/usr/bin/env bash
# Final queue v3: like v2 (single attempt, classify the pmbootstrap log
# delta on failure, QUEUE-FAIL markers for the watching agent) with the
# misclassification fixed: v2's bare "SSL" pattern matched the harmless
# "check_version_constraints: ignoring libssl3" line, so EVERY failure
# looked transient and got blind-retried 3x again. v3 matches real
# network/transport signatures only, filters version-constraint noise,
# and transient-exhausted failures carry the first real error line too.
# Package list can be overridden on the command line:
#   meizu20-pmb-queue3.sh [pkg ...]
set -u
PMB=/home/ri/work/pmos_linux/pmos/pmbootstrap-meizu.sh
QUEUE_CFG=/home/ri/work/pmos_linux/pmos/pmbootstrap-meizu-queue.cfg
WT=/home/ri/ubuntu/.cache/marathon-build/pmaports-marathon-kernel
OUT=/home/ri/ubuntu/.cache/marathon-build/duranium/mkosi.packages
REPO=/home/ri/work/pmos_linux/pmos/.pmbootstrap/packages/edge/aarch64
PMB_LOG=/home/ri/work/pmos_linux/pmos/.pmbootstrap/log.txt

# real transient/transport failures only (checked case-insensitively
# against the log delta, version-constraint noise lines removed first)
TRANSIENT='spurious network error|TLS|SSL_(error|connect|read|handshake|failure)|SSL (error|connect|read|handshake|failure)|Temporary failure in name resolution|timed out|out of memory|No space left|unable to select packages|IO error|fetch.*(failed|error)|could not connect'

sudo -n install -m644 /tmp/Marathon-Shell-main.tar.gz \
	/home/ri/work/pmos_linux/pmos/.pmbootstrap/cache_distfiles/ || exit 1

FAILED=""
# NB: "${@:-list}" would collapse the default list into ONE word; go
# through an explicit branch instead.
if [ "$#" -gt 0 ]; then
	PKG_LIST="$*"
else
	PKG_LIST="mesa marathon-shell pacific deckard marathon-shipwright-apps device-meizu-meizu20-marathon postmarketos-ui-marathon"
fi
for p in $PKG_LIST; do
	ok=0
	T0=$(date +%s)
	if ! "$PMB" -c "$QUEUE_CFG" -p "$WT" checksum "$p" >/dev/null 2>&1; then
		echo "QUEUE-FAIL $p checksum $(date +%H:%M:%S)"
		FAILED="$FAILED $p"
		continue
	fi
	base=$(wc -l < "$PMB_LOG" 2>/dev/null || echo 0)
	echo "=== [$p] build start $(date +%H:%M:%S)"
	attempt=0
	while :; do
		attempt=$((attempt + 1))
		if "$PMB" -c "$QUEUE_CFG" -p "$WT" build "$p" --arch aarch64 --force --lax; then
			ok=1
			break
		fi
		delta=$(tail -n +"$((base + 1))" "$PMB_LOG" 2>/dev/null \
			| sed 's/\x1b\[[0-9;]*m//g' | grep -v 'check_version_constraints')
		first_err=$(printf '%s\n' "$delta" 2>/dev/null | grep -Eim1 'error|failed' | tail -c 160)
		if [ -n "$delta" ] && printf '%s\n' "$delta" | grep -Eqi "$TRANSIENT"; then
			if [ "$attempt" -lt 3 ]; then
				first=$(printf '%s\n' "$delta" | grep -Eim1 "$TRANSIENT" | tail -c 160)
				echo "=== [$p] transient failure (attempt $attempt): $first — retry in 20s"
				sleep 20
				base=$(wc -l < "$PMB_LOG")
				continue
			fi
			echo "QUEUE-FAIL $p attempt=$attempt transient-exhausted: ${first_err:-unclassified} $(date +%H:%M:%S)"
		else
			echo "QUEUE-FAIL $p attempt=$attempt deterministic: ${first_err:-unclassified} $(date +%H:%M:%S)"
		fi
		break
	done
	if [ "$ok" = 1 ]; then
		n=0
		for f in $(find "$REPO" -name "*.apk" -newermt "@$T0" 2>/dev/null); do
			cp -f "$f" "$OUT"/ && chown ri:ri "$OUT/$(basename "$f")" && n=$((n + 1))
		done
		echo "=== [$p] OK, copied $n apk(s)"
	else
		FAILED="$FAILED $p"
	fi
done
echo "QUEUE DONE $(date +%H:%M:%S). FAILED:${FAILED:- none}"
