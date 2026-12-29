#!/bin/sh
set -eu
here=$(CDPATH= cd "$(dirname "$0")" && pwd)
exec sh "$here/../../../tests/run-app-qml.sh" -import "$here/stubs" -input "$here"
