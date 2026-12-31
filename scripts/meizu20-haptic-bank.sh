#!/usr/bin/env bash
# Install the m2381 bank into an offline build image before the EROFS split.
set -euo pipefail
image=${1:?expected an offline ext4 image}
bank=${2:?expected Flyme aw_170hz.bin}
[[ -f "$image" && -f "$bank" ]] || exit 1
expected=63017f8303ef5872299931dea40df46700a00416af9f7e6c94abf4ba19142e37
target=/usr/lib/firmware/awinic/meizu20-aw8697.bin
work=$(realpath "$(mktemp -d)")
trap 'rm -rf "$work"' EXIT
install -m644 -- "$bank" "$work/bank"
image=$(realpath -- "$image")
cd "$work"
echo "$expected  bank" | sha256sum -c -
# debugfs refuses to overwrite an existing file. Accept an identical bank
# on a repeated build, and fail the readback for any other content.
printf 'mkdir %s\nwrite bank %s\nset_inode_field %s uid 0\nset_inode_field %s gid 0\n' \
    "${target%/*}" "$target" "$target" "$target" > commands
debugfs -w -f commands "$image" >/dev/null 2>&1
debugfs -R "cat $target" "$image" 2>/dev/null | cmp bank -
