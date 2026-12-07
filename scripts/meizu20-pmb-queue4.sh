#!/usr/bin/env bash
# Final queue v4: the 7 remaining packages.
# vs v3: the transient/deterministic classifier is GONE — its regexes
# misfired four times (bare SSL matched openssl/libssl3, TLS matched
# riscv64-tls.patch and gnutls, 'error|failed' matched thiserror and
# -Werror=), so every failure looked transient and got blind-retried.
# v4 runs ONE attempt per package; genuine flakes just get a fresh
# queue invocation, which is one command.
# Also: the script's own markers go to an append-only marker file.
# The systemd stdout log is UNRELIABLE for watching: 'file:' reopens
# WITHOUT truncation on unit restart, so new output overwrites the
# head of the old file in place, mixing runs and breaking every
# line-number or count baseline built on it (three blind watchers).
# Watch queue-markers.log instead: append-only, monotonically growing.
# Package list can be overridden: meizu20-pmb-queue4.sh [pkg ...]
set -u
PMB=/home/ri/work/pmos_linux/pmos/pmbootstrap-meizu.sh
QUEUE_CFG=/home/ri/work/pmos_linux/pmos/pmbootstrap-meizu-queue.cfg
WT=/home/ri/ubuntu/.cache/marathon-build/pmaports-marathon-kernel
OUT=/home/ri/ubuntu/.cache/marathon-build/duranium/mkosi.packages
REPO=/home/ri/work/pmos_linux/pmos/.pmbootstrap/packages/edge/aarch64
MARKERS=/home/ri/ubuntu/.cache/marathon-build/queue-markers.log

say() { echo "$*"; echo "$*" >> "$MARKERS"; }

# Seed our tree under EVERY name an APKBUILD distfile expects: the
# marathon-shell/pacific APKBUILDs rename the same repo archive
# ($pkgname-$pkgver.tar.gz::.../Marathon-Shell/archive/main.tar.gz).
# Seeding only the upstream name let abuild fall back to DOWNLOADING
# patrickjquinn main and silently build the wrong tree (round 21).
for _n in Marathon-Shell-main.tar.gz marathon-shell-1.0.0.tar.gz pacific-1.0.0.tar.gz; do
	sudo -n install -m644 /tmp/Marathon-Shell-main.tar.gz \
		/home/ri/work/pmos_linux/pmos/.pmbootstrap/cache_distfiles/$_n || exit 1
done

if [ "$#" -gt 0 ]; then
	PKG_LIST="$*"
else
	PKG_LIST="mesa marathon-shell pacific deckard marathon-shipwright-apps device-meizu-meizu20-marathon postmarketos-ui-marathon"
fi

FAILED=""
for p in $PKG_LIST; do
	T0=$(date +%s)
	if ! "$PMB" -c "$QUEUE_CFG" -p "$WT" checksum "$p" >/dev/null 2>&1; then
		say "QUEUE-FAIL $p checksum $(date +%H:%M:%S)"
		FAILED="$FAILED $p"
		continue
	fi
	say "=== [$p] build start $(date +%H:%M:%S)"
	if "$PMB" -c "$QUEUE_CFG" -p "$WT" build "$p" --arch aarch64 --force --lax; then
		n=0
		for f in $(find "$REPO" -name "*.apk" -newermt "@$T0" 2>/dev/null); do
			cp -f "$f" "$OUT"/ && chown ri:ri "$OUT/$(basename "$f")" && n=$((n + 1))
		done
		say "=== [$p] OK, copied $n apk(s) $(date +%H:%M:%S)"
	else
		say "QUEUE-FAIL $p attempt=1 $(date +%H:%M:%S) — see $PMB log.txt for the real error"
		FAILED="$FAILED $p"
	fi
done
say "QUEUE DONE $(date +%H:%M:%S). FAILED:${FAILED:- none}"
