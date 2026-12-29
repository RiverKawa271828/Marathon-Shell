"""Build and round-trip a host-only sample. No installation or external archive input."""
import argparse
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import zipfile

from audit import records
from compare import inventory

PACKAGES = ("qt6-qtdeclarative", "marathon-shell")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def zstd(*args, data=None):
    return subprocess.run(["zstd", "-q", "-c", *args], input=data,
                          check=True, capture_output=True).stdout


def payload(root, path):
    p = root / path
    if not p.resolve().is_relative_to(root) or not stat.S_ISREG(p.lstat().st_mode):
        raise ValueError(path)
    return p.read_bytes()


def experiment(old, new, output):
    roots = (old.resolve(), new.resolve())
    dbs = [(root / "usr/lib/apk/db/installed").read_bytes() for root in roots]
    tables = [records(db) for db in dbs]
    ids = [inventory(db) for db in dbs]
    manifest = dict(kind="lab-only-unsigned", packages={}, files={})
    directions = ("forward", "reverse")
    totals = [0, 0]
    full = 0
    with zipfile.ZipFile(output, "x") as archive:
        for package in PACKAGES:
            a, b = [t[package] for t in tables]
            if a.keys() != b.keys():
                raise ValueError("unexpected path addition/removal")
            manifest["packages"][package] = [db[package] for db in ids]
            for path in sorted(a):
                if a[path] == b[path]:
                    continue
                if not path.startswith("usr/") or ".." in Path(path).parts or path in manifest["files"]:
                    raise ValueError(path)
                values = [payload(root, path) for root in roots]
                modes = [stat.S_IMODE((root / path).stat().st_mode) for root in roots]
                if modes[0] != modes[1]:
                    raise ValueError("unexpected mode change")
                item = dict(sha256=list(map(sha, values)), mode=modes[0])
                for i, direction in enumerate(directions):
                    before, after = roots[i] / path, roots[1-i] / path
                    patch = zstd("-6", "--patch-from=" + str(before), after)
                    whole = zstd("-6", after)
                    if i == 0:
                        full += len(whole)
                    use_patch = len(patch) < len(whole)
                    data = patch if use_patch else whole
                    totals[i] += len(data)
                    item[direction] = dict(delta=use_patch, sha256=sha(data))
                    archive.writestr(direction + "/" + path, data)
                manifest["files"][path] = item
        archive.writestr("lab.json", json.dumps(manifest, sort_keys=True, separators=(",", ":")),
                         compress_type=zipfile.ZIP_DEFLATED)
    if not manifest["files"]:
        raise ValueError("empty sample")
    with zipfile.ZipFile(output) as archive, tempfile.TemporaryDirectory() as tmp:
        if json.loads(archive.read("lab.json")) != manifest:
            raise ValueError("manifest changed")
        for path, item in manifest["files"].items():
            active = old / path
            for i, direction in enumerate(directions):
                entry = item[direction]
                data = archive.read(direction + "/" + path)
                if sha(active.read_bytes()) != item["sha256"][i] or sha(data) != entry["sha256"]:
                    raise ValueError("source or payload mismatch")
                args = ["--patch-from=" + str(active)] if entry["delta"] else []
                actual = zstd("-d", *args, data=data)
                if actual != payload(roots[1-i], path):
                    raise ValueError(path)
                active = Path(tmp) / direction
                active.write_bytes(actual)
        print("matched both ways", len(manifest["files"]), "full zstd", full,
              "forward", totals[0], "reverse", totals[1], "archive", output.stat().st_size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fixtures", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    experiment(args.fixtures / "A", args.fixtures / "target", args.output)
