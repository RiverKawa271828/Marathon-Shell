#!/bin/sh
# Run a foreground build once. No status polling or full-log streaming.
set -eu
if [ "$#" -eq 0 ]; then
    echo "Usage: $0 command [args ...]" >&2
    exit 2
fi
work=$(mktemp -d "${TMPDIR:-/tmp}/marathon-build.XXXXXXXX")
trap 'rm -f "$work/log"; rmdir "$work"' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
if "$@" >"$work/log" 2>&1; then
    printf 'Build passed (%s)\n' "$1"
else
    rc=$?
    printf 'Build failed (%s, exit %s)\n' "$1" "$rc" >&2
    grep -iE -m 8 'error:|error\[|FAILED:|undefined reference|panicked at' "$work/log" | cut -c1-400 >&2
    tail -n 12 "$work/log" | cut -c1-400 >&2
    exit "$rc"
fi
