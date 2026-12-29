#!/usr/bin/env python3
"""Assemble one signed, reversible userspace delta from two sets of APKs."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
up = runpy.run_path(str(ROOT / "packaging/packages/meizu20-tools/meizu20-update"))
legacy = runpy.run_path(str(ROOT.parents[2] / "scripts/ci/apk-identity"))


def identity(path, apk=None):
    with path.open("rb") as f:
        if f.read(2) == b"\x1f\x8b":
            return legacy["identity"](path)
    if not apk:
        raise ValueError("APK v3 requires --apk")
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "Packages.adb"
        subprocess.run([apk, "mkndx", "--allow-untrusted", "-o", index, path.resolve()], check=True)
        text = subprocess.check_output([apk, "adbdump", index], text=True)
    match = re.search(r"^  - name: (\S+)\n    version: (\S+)\n    hashes: ([0-9a-f]{64})$", text, re.M)
    if not match:
        raise ValueError("unrecognized package index")
    name, version, digest = match.groups()
    return name, version, "Q1" + base64.b64encode(bytes.fromhex(digest)[:20]).decode()


def build(args):
    m = dict(schema=1, kind="userspace", device=up["DEVICE"], source=args.source,
             target=args.target, kernel=args.kernel, files={})
    files = {name: args.runtime / name for name in up["RUNTIME"]}
    for side in ("before", "after"):
        m[side] = {}
        for path in getattr(args, side):
            name, version, ident = identity(path, args.apk)
            if name not in up["ALLOWED"] or name in m[side]:
                raise ValueError(f"unexpected package {name}")
            m[side][name] = [version, ident]
            files[f"{side}/{name}-{version}.apk"] = path
    for key, path in files.items():
        with path.open("rb") as f:
            m["files"][key] = hashlib.file_digest(f, "sha256").hexdigest()
    up["check_manifest"](m)
    with tempfile.TemporaryDirectory() as tmp:
        manifest = Path(tmp) / "manifest"
        manifest.write_text(json.dumps(m, sort_keys=True, separators=(",", ":")))
        subprocess.run(["ssh-keygen", "-Y", "sign", "-f", args.key, "-n", up["NAMESPACE"], manifest],
                       check=True)
        with zipfile.ZipFile(args.output, "x", compression=zipfile.ZIP_STORED) as z:
            z.write(manifest, "manifest.json")
            z.write(manifest.with_suffix(".sig"), "manifest.sig")
            for key, path in files.items():
                z.write(path, key)
    with args.output.open("rb") as f:
        up["verify"](f)
    print(args.output, args.output.stat().st_size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("before", "after"):
        p.add_argument("--" + flag, type=Path, nargs="+", required=True)
    for flag in ("source", "target", "key"):
        p.add_argument("--" + flag, required=True)
    p.add_argument("--kernel", nargs=2, required=True)
    p.add_argument("--runtime", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--apk")
    build(p.parse_args())
