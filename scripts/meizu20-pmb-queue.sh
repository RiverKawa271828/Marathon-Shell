#!/usr/bin/env bash
# The original queue retries transient failures. The queue3 and queue4
# entry points select stricter retry rules and single-attempt staging respectively.
# Run from the checkout. Override PMOS_DIR, MARATHON_BUILD_DIR or MARATHON_ARCHIVE
# for nonstandard layouts. Queue4 appends progress to queue-markers.log.
set -eu
mode=2
case ${1:-} in
    --queue3) mode=3; shift ;;
    --queue4) mode=4; shift ;;
esac

# Default to a sibling pmos_linux checkout and the invoking user's build cache.
workspace=$(CDPATH= cd "$(dirname "$0")/../.." && pwd)
owner=${SUDO_USER:-$(id -un)}
home=$(getent passwd "$owner" | cut -d: -f6)
build_dir=${MARATHON_BUILD_DIR:-${home:?}/.cache/marathon-build}
pmos=${PMOS_DIR:-$workspace/pmos_linux/pmos}
PMB=$pmos/pmbootstrap-meizu.sh
QUEUE_CFG=$pmos/pmbootstrap-meizu-queue.cfg
WT=$build_dir/pmaports-marathon-kernel
OUT=$build_dir/duranium/mkosi.packages
REPO=$pmos/.pmbootstrap/packages/edge/aarch64
DIST=$pmos/.pmbootstrap/cache_distfiles
PMB_LOG=$pmos/.pmbootstrap/log.txt
MARKERS=$build_dir/queue-markers.log
archive=${MARATHON_ARCHIVE:-/tmp/Marathon-Shell-main.tar.gz}

say() {
    echo "$*"
    if (( mode == 4 )); then
        echo "$*" >> "$MARKERS"
    fi
}

# pmbootstrap resolves generic dependencies by exact package name. Stage
# the forks under stock names so the unpatched aports cannot win.
stage_fork_as_stock() {
    local fork=$1 stock=$2 spkg=$3 srel=$4
    local dst=$WT/$stock
    if grep -Fqx "# staged-by-queue: fork $fork as stock $spkg (pkgrel=$srel)" "$dst/APKBUILD" 2>/dev/null; then
        return 0
    fi
    [[ -f "$WT/device/downstream/$fork/APKBUILD" ]] || { echo "Missing fork: $fork" >&2; exit 1; }
    rm -rf "$dst"
    cp -r "$WT/device/downstream/$fork" "$dst"
    sed -i -e "s/^pkgname=.*/pkgname=$spkg/" \
           -e "s/^pkgrel=.*/pkgrel=$srel/" \
           -e "/^provides=/d" -e "/^replaces=/d" \
           "$dst/APKBUILD"
    sed -i "1i # staged-by-queue: fork $fork as stock $spkg (pkgrel=$srel)\n" "$dst/APKBUILD"
    echo "staged $fork as $stock (pkgrel=$srel)"
}

# Every tree-sourced aport needs its own alias or abuild fetches upstream main.
seed_aliases() {
    local ap name version
    for ap in "$WT"/device/downstream/*/APKBUILD; do
        grep -Fq "github.com/patrickjquinn/Marathon-Shell/archive/main.tar.gz" "$ap" || continue
        name=$(grep -m1 '^pkgname=' "$ap" | cut -d= -f2 | tr -d '"')
        version=$(grep -m1 '^pkgver=' "$ap" | cut -d= -f2 | tr -d '"')
        sudo -n install -m644 "$archive" "$DIST/$name-$version.tar.gz"
    done
}

# Keep the two historical classifiers for older queues only. Even the
# narrower pattern can match patch names, so queue4 never retries.
build_package() {
    local pkg=$1 attempt base delta first reason
    for attempt in 1 2 3; do
        base=0
        if (( mode != 4 )) && [[ -f "$PMB_LOG" ]]; then
            base=$(wc -l < "$PMB_LOG")
        fi
        if "${pmb[@]}" build "$pkg" --arch aarch64 --force --lax; then
            return 0
        fi
        if (( mode == 4 )); then
            say "QUEUE-FAIL $pkg attempt=1 $(date +%H:%M:%S) — see $PMB_LOG"
            return 1
        fi
        delta=$(tail -n +"$((base + 1))" "$PMB_LOG" 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g')
        if (( mode == 3 )); then
            delta=$(sed '/check_version_constraints/d' <<< "$delta")
        fi
        reason=deterministic
        if grep -Eqi "$TRANSIENT" <<< "$delta"; then
            if (( attempt < 3 )); then
                first=$(grep -Eim1 "$TRANSIENT" <<< "$delta" | tail -c 160)
                say "=== [$pkg] transient failure (attempt $attempt): $first — retry in 20s"
                sleep 20
                continue
            fi
            reason=transient-exhausted
        fi
        first=$(grep -Eim1 'error|failed' <<< "$delta" | tail -c 160)
        say "QUEUE-FAIL $pkg attempt=$attempt $reason: ${first:-unclassified} $(date +%H:%M:%S)"
        return 1
    done
}

[[ -f "$archive" && -x "$PMB" && -d "$OUT" && -d "$REPO" ]] || {
    echo "Check MARATHON_ARCHIVE, PMOS_DIR and MARATHON_BUILD_DIR before queueing builds" >&2
    exit 1
}
sudo -n install -m644 "$archive" "$DIST/Marathon-Shell-main.tar.gz"
network_errors='spurious network error|Temporary failure in name resolution|timed out|out of memory|No space left|unable to select packages|IO error|fetch.*(failed|error)'
case $mode in
    2) TRANSIENT="$network_errors|SSL" ;;
    3) TRANSIENT="$network_errors|TLS|SSL[ _](error|connect|read|handshake|failure)|could not connect" ;;
    4)
        stage_fork_as_stock modemmanager-meizu20 temp/modemmanager modemmanager 6
        stage_fork_as_stock iio-sensor-proxy-meizu20 temp/iio-sensor-proxy iio-sensor-proxy 9
        seed_aliases
        ;;
esac

if (( $# == 0 || mode == 2 )); then
    set -- mesa marathon-shell pacific deckard marathon-shipwright-apps \
        device-meizu-meizu20-marathon postmarketos-ui-marathon
fi
pmb=("$PMB" -c "$QUEUE_CFG" -p "$WT")
failed=()
for pkg in "$@"; do
    start=$(date +%s)
    if ! "${pmb[@]}" checksum "$pkg" >/dev/null 2>&1; then
        say "QUEUE-FAIL $pkg checksum $(date +%H:%M:%S)"
        failed+=("$pkg")
        continue
    fi
    say "=== [$pkg] build start $(date +%H:%M:%S)"
    if ! build_package "$pkg"; then
        failed+=("$pkg")
        continue
    fi
    count=0
    while IFS= read -r -d '' file; do
        cp -f "$file" "$OUT/"
        if (( EUID == 0 )); then chown "$owner:" "$OUT/${file##*/}"; fi
        count=$((count + 1))
    done < <(find "$REPO" -name '*.apk' -newermt "@$start" -print0)
    say "=== [$pkg] OK, copied $count apk(s) $(date +%H:%M:%S)"
done
say "QUEUE DONE $(date +%H:%M:%S). FAILED: ${failed[*]:-none}"
(( ${#failed[@]} == 0 ))
