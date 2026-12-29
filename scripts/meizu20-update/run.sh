#!/bin/sh
# Test the patched view alongside its packaged JS dependency.
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd)
pkg=${MEIZU20_TOOLS_PKG:-$here/../../temp/r65-build/pkg}
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp "$here/tst_update.qml" "$pkg/usr/share/ringlight/marathon/SelfCheckView.qml" \
    "$pkg/usr/share/ringlight/marathon/SelfCheckText.js" "$stage/"
QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
    "${QMLTESTRUNNER:-$(qtpaths6 --query QT_INSTALL_BINS)/qmltestrunner}" -input "$stage" "$@"
