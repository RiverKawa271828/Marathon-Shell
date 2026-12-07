#!/usr/bin/env bash
# Optimized final queue (log /tmp/pmb-queue15.log): the 7 remaining packages.
# vs pmb-queue14.sh: --lax (keep the warm buildroot + native chroot with its
# 719-pkg mega-install payload; saves ~5-10 min of zap+reinstall per package
# and per attempt), mesa first (longest cold compile), 3 attempts.
set -u
PMB=/home/ri/work/pmos_linux/pmos/pmbootstrap-meizu.sh
QUEUE_CFG=/home/ri/work/pmos_linux/pmos/pmbootstrap-meizu-queue.cfg
WT=/home/ri/ubuntu/.cache/marathon-build/pmaports-marathon-kernel
OUT=/home/ri/ubuntu/.cache/marathon-build/duranium/mkosi.packages
REPO=/home/ri/work/pmos_linux/pmos/.pmbootstrap/packages/edge/aarch64

sudo -n install -m644 /tmp/Marathon-Shell-main.tar.gz \
	/home/ri/work/pmos_linux/pmos/.pmbootstrap/cache_distfiles/ || exit 1

FAILED=""
for p in mesa marathon-shell pacific deckard marathon-shipwright-apps \
	device-meizu-meizu20-marathon postmarketos-ui-marathon; do
	ok=0
	for attempt in 1 2 3; do
		echo "=== [$p] attempt ${attempt} checksum $(date +%H:%M:%S)"
		if ! "$PMB" -c "$QUEUE_CFG" -p "$WT" checksum "$p" >/dev/null 2>&1; then
			echo "=== [$p] checksum failed"
			continue
		fi
		T0=$(date +%s)
		echo "=== [$p] attempt ${attempt} build $(date +%H:%M:%S)"
		if "$PMB" -c "$QUEUE_CFG" -p "$WT" build "$p" --arch aarch64 --force --lax; then
			ok=1
			break
		fi
		echo "=== [$p] attempt failed, sleeping 20s"
		sleep 20
	done
	if [ "$ok" = 1 ]; then
		n=0
		for f in $(find "$REPO" -name "*.apk" -newermt "@$T0" 2>/dev/null); do
			cp -f "$f" "$OUT"/ && chown ri:ri "$OUT/$(basename "$f")" && n=$((n + 1))
		done
		echo "=== [$p] OK, copied $n apk(s)"
	else
		echo "=== [$p] BUILD FAILED (all attempts)"
		FAILED="$FAILED $p"
	fi
done
echo "QUEUE DONE $(date +%H:%M:%S). FAILED:${FAILED:- none}"
