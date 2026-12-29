#!/usr/bin/env bash
# Exercise all three entry points without a real build tree or sudo.
set -eu
CDPATH= cd "$(dirname "$0")/../.."
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
export PMOS_DIR="$t/pm os" MARATHON_BUILD_DIR="$t/build cache" MARATHON_ARCHIVE="$t/source.tar.gz" PATH="$t:$PATH"
wt=$MARATHON_BUILD_DIR/pmaports-marathon-kernel
out=$MARATHON_BUILD_DIR/duranium/mkosi.packages
mkdir -p "$PMOS_DIR/.pmbootstrap/"{cache_distfiles,packages/edge/aarch64} "$wt/temp" "$out"
echo data > "$MARATHON_ARCHIVE"
printf '#!/bin/sh\nshift; exec "$@"\n' > "$t/sudo"
echo '#!/bin/sh' > "$t/sleep"
cat > "$PMOS_DIR/pmbootstrap-meizu.sh" <<'END'
#!/bin/bash
set -eu
cd "$PMOS_DIR/.pmbootstrap"
if [[ "$5" == checksum ]]; then [[ "$6" != badsum ]]; exit; fi
case $6 in
    fail)
        echo 'timed out' >> log.txt
        echo attempt >> failures
        exit 1
        ;;
    retry) if [[ ! -e retried ]]; then touch retried; echo 'timed out' >> log.txt; exit 1; fi ;;
esac
touch "packages/edge/aarch64/$6.apk"
END
chmod +x "$t/sudo" "$t/sleep" "$PMOS_DIR/pmbootstrap-meizu.sh"
for pkg in modemmanager iio-sensor-proxy; do
    mkdir -p "$wt/device/downstream/$pkg-meizu20"
    printf 'pkgname=%s-meizu20\npkgrel=2\npkgver=1\nsource=github.com/patrickjquinn/Marathon-Shell/archive/main.tar.gz\n' "$pkg" > "$wt/device/downstream/$pkg-meizu20/APKBUILD"
done
scripts/meizu20-pmb-queue.sh > "$t/log"
test "$(find "$out" -name '*.apk' | wc -l)" = 7
scripts/meizu20-pmb-queue3.sh retry > "$t/log"
grep 'retry in' "$t/log"
test -e "$out/retry.apk"
if scripts/meizu20-pmb-queue4.sh badsum fail good > "$t/log"; then exit 1; fi
grep 'FAILED: badsum fail' "$MARATHON_BUILD_DIR/queue-markers.log"
test -e "$out/good.apk"
test "$(wc -l < "$PMOS_DIR/.pmbootstrap/failures")" = 1
test -e "$PMOS_DIR/.pmbootstrap/cache_distfiles/modemmanager-meizu20-1.tar.gz"
grep '^pkgrel=9' "$wt/temp/iio-sensor-proxy/APKBUILD"
scripts/meizu20-pmb-queue4.sh good > "$t/log"
test "$(grep -c 'QUEUE DONE' "$MARATHON_BUILD_DIR/queue-markers.log")" = 2
echo PASS
