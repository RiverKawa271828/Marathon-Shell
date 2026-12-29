#!/bin/sh
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd)
QML_XHR_ALLOW_FILE_READ=1 exec sh "$here/../../../tests/run-app-qml.sh" -import "$here/stubs" -input "$here" "$@"
