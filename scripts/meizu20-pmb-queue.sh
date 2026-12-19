#!/usr/bin/env bash
# Final queue v2: the 7 remaining packages.
# v1 retried every failure 3x — a deterministic compile/link error just
# ran three identical ~25 min attempts. v2 runs ONE attempt per package
# and classifies the pmbootstrap log delta on failure: transient
# patterns (network/SSL/OOM/fetch) earn up to 2 retries; anything else
# fails the package immediately with a QUEUE-FAIL marker carrying the
# first error line, so the watching agent can start diagnosing while
# the queue moves on to the remaining packages.
# Also: --lax (warm buildroot + native chroot, saves the ~5-10 min
# zap+reinstall per package), mesa first (longest cold compile).
set -u
PMB=/home/ri/work/pmos_linux/pmos/pmbootstrap-meizu.sh
QUEUE_CFG=/home/ri/work/pmos_linux/pmos/pmbootstrap-meizu-queue.cfg
WT=/home/ri/ubuntu/.cache/marathon-build/pmaports-marathon-kernel
OUT=/home/ri/ubuntu/.cache/marathon-build/duranium/mkosi.packages
REPO=/home/ri/work/pmos_linux/pmos/.pmbootstrap/packages/edge/aarch64
PMB_LOG=/home/ri/work/pmos_linux/pmos/.pmbootstrap/log.txt

# grep -Ei patterns for failures worth retrying
TRANSIENT='spurious network error|SSL|Temporary failure in name resolution|timed out|out of memory|No space left|unable to select packages|IO error|fetch.*(failed|error)'

sudo -n install -m644 /tmp/Marathon-Shell-main.tar.gz \
	/home/ri/work/pmos_linux/pmos/.pmbootstrap/cache_distfiles/ || exit 1

FAILED=""
for p in mesa marathon-shell pacific deckard marathon-shipwright-apps \
	device-meizu-meizu20-marathon postmarketos-ui-marathon; do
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
		delta=$(tail -n +"$((base + 1))" "$PMB_LOG" 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g')
		if [ -n "$delta" ] && printf '%s\n' "$delta" | grep -Eqi "$TRANSIENT"; then
			if [ "$attempt" -lt 3 ]; then
				first=$(printf '%s\n' "$delta" | grep -Eim1 "$TRANSIENT" | tail -c 160)
				echo "=== [$p] transient failure (attempt $attempt): $first — retry in 20s"
				sleep 20
				base=$(wc -l < "$PMB_LOG")
				continue
			fi
			echo "QUEUE-FAIL $p attempt=$attempt transient-exhausted $(date +%H:%M:%S)"
		else
			first=$(printf '%s\n' "$delta" | grep -Eim1 'error|failed' | tail -c 160)
			echo "QUEUE-FAIL $p attempt=$attempt deterministic: ${first:-unclassified} $(date +%H:%M:%S)"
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
