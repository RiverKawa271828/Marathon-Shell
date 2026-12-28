"""Compare APK file records and newc initramfs entries without extracting paths."""
import argparse
import io
import json
import re
import tarfile
from pathlib import Path

from compare import changes, digest, inventory, run


def records(data):
    result = {}
    for block in data.decode().strip().split("\n\n"):
        files = {}
        for line in block.splitlines():
            key, value = line.split(":", 1)
            if key == "P":
                package = value
            elif key == "F":
                directory = value
            elif key == "R":
                path = directory + "/" + value
                if path in files:
                    raise ValueError(path)
                files[path] = []
            elif key in ("a", "Z"):
                files[path].append(line)
        result[package] = files
    return result


def newc(data):
    entries = {}
    pos = 0
    while True:
        if data[pos:pos+6] != b"070701":
            raise ValueError("expected newc header")
        fields = [int(data[i:i+8], 16) for i in range(pos+6, pos+110, 8)]
        pos += 110
        end = pos + fields[11]
        if end > len(data) or not fields[11] or data[end-1] != 0:
            raise ValueError("invalid name")
        name = data[pos:end-1].decode()
        pos = (end + 3) & ~3
        end = pos + fields[6]
        if end > len(data) or name in entries:
            raise ValueError(name)
        if name == "TRAILER!!!":
            if fields[6] or any(data[end:]):
                raise ValueError("unexpected extra archive")
            return entries
        entries[name] = dict(header=fields, sha256=digest(data[pos:end]))
        pos = (end + 3) & ~3


def hooks(root):
    raw = run("debugfs", "-R", "cat /usr/lib/apk/db/scripts.tar.gz", root)
    result = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for item in archive:
            if not item.isfile():
                continue
            name = re.sub(r"\.X1[0-9a-f]{40}\.", ".", item.name)
            if name in result:
                raise ValueError(name)
            result[name] = digest(archive.extractfile(item).read())
    return result


def audit(old, new):
    a, b = [run("debugfs", "-R", "cat /usr/lib/apk/db/installed", p) for p in (old, new)]
    before, after = records(a), records(b)
    delta = changes(inventory(a), inventory(b))
    for name in before.keys() | after.keys():
        diff = changes(before.get(name, {}), after.get(name, {}))
        if diff or name in delta:
            delta.setdefault(name, {})["file_records"] = diff
    init = [run("zstd", "-dc", input_data=run("debugfs", "-R", "cat /boot/initramfs", p))
            for p in (old, new)]
    left, right = map(newc, init)
    scripts = [hooks(p) for p in (old, new)]
    worlds = [run("debugfs", "-R", "cat /etc/apk/world", p) for p in (old, new)]
    if not all(worlds):
        raise ValueError("missing world")
    return dict(world_equal=worlds[0] == worlds[1], script_changes=changes(*scripts),
                script_counts=list(map(len, scripts)), packages=delta, init_entries=[len(left), len(right)],
                init_order_equal=list(left) == list(right), init_changes=changes(left, right))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs=2)
    args = parser.parse_args()
    if not all(p.is_file() for p in args.roots):
        parser.error("expected two regular image files")
    print(json.dumps(audit(*args.roots), indent=2, sort_keys=True))
