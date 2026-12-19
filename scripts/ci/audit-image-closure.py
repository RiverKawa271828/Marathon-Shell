#!/usr/bin/env python3
"""Audit a device's image closure against its distro repos before a bake.

  audit-image-closure.py DEVICE [--apks DIR] [--against PKG...] [--arch ARCH]

Born from two CI bake failures (2026-12-09 runs 48182882619/48190553922):
apk aborted the image's base install because a fork aport shipped a file
the distro's co-installed package also owns (a typelib), and a same-name
fork lost the version race to a newer distro package (mesa). Both classes
are checkable before dispatching CI:

  1. version race   every aport this device builds (subpackages included)
                    whose NAME also exists in Alpine edge / postmarketOS
                    master must out-version the distro build, or apk
                    installs the distro's.
  2. provider wins  a fork that provides a generic name (modemmanager=…)
                    must out-version the distro package of that name.
  3. file overlap   within the built apks (and against --against PKG, the
                    distro packages that stay installed beside the fork —
                    the libmm-glib case), no two packages may own the same
                    non-directory path.

Checks 1-2 read APKBUILDs via bash (the tree is the truth); check 3 needs
built apks: pass --apks pointing at a flat directory of them (a local
mkosi.packages, or group tars unpacked from the ci-packages store).
"""
import argparse
import io
import re
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts" / "ci"))
import packages  # noqa: E402  (the same grouping CI builds from)

INDEXES = {
    "alpine-main": "https://dl-cdn.alpinelinux.org/alpine/edge/main/{arch}/APKINDEX.tar.gz",
    "alpine-community": "https://dl-cdn.alpinelinux.org/alpine/edge/community/{arch}/APKINDEX.tar.gz",
    "alpine-testing": "https://dl-cdn.alpinelinux.org/alpine/edge/testing/{arch}/APKINDEX.tar.gz",
    "pmos-systemd": "https://mirror.postmarketos.org/postmarketos/extra-repos/systemd/master/{arch}/APKINDEX.tar.gz",
    "pmos-master": "https://mirror.postmarketos.org/postmarketos/master/{arch}/APKINDEX.tar.gz",
}

failures = []


def fail(msg):
    failures.append(msg)
    print(f"FAIL {msg}")


def ok(msg):
    print(f"ok   {msg}")


def apkbuild(aport, field):
    """Read one variable out of an APKBUILD by sourcing it (subpackages and
    pkgver can be built from other variables)."""
    out = subprocess.run(
        ["bash", "-c", f'cd "{aport}" && set +u; . ./APKBUILD; printf "%s\\n" "${{{field}}}"; echo "subpkgs:$subpackages"'],
        capture_output=True, text=True, check=True).stdout.splitlines()
    values = [l for l in out if not l.startswith("subpkgs:")]
    sub = ""
    for l in out:
        if l.startswith("subpkgs:"):
            sub = l[len("subpkgs:"):]
    return values, sub


def subpackage_names(sub):
    """`name:func name2` → [name, name2] (skip split functions like $pkgname-doc)."""
    names = []
    for s in sub.split():
        names.append(s.split(":")[0])
    return names


def apk_version(v):
    """Orderable apk version key: [epoch:]upstream[-rN]."""
    m = re.match(r"(?:(\d+):)?(.+?)(?:-r(\d+))?$", v)
    epoch = int(m.group(1) or 0)
    rel = int(m.group(3) or 0)
    parts = []
    for chunk in re.split(r"([0-9]+|[a-zA-Z]+)", m.group(2)):
        if not chunk:
            continue
        parts.append((1, int(chunk), "") if chunk[0].isdigit() else (0, 0, chunk.lower()))
    return (epoch, parts, rel)


def load_indexes(arch):
    idx = {}
    for repo, url in INDEXES.items():
        try:
            data = urllib.request.urlopen(url.format(arch=arch), timeout=60).read()
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
                text = tf.extractfile("APKINDEX").read().decode("utf-8", "replace")
        except Exception as e:
            print(f"note index {repo} unavailable ({e})")
            continue
        for block in text.split("\n\n"):
            d = {}
            for line in block.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    if k in ("P", "V", "p"):
                        d.setdefault(k, []).append(v)
            if "P" in d:
                idx.setdefault(repo, {})[d["P"][0]] = {"V": d["V"][0], "p": d.get("p", [])}
    return idx


def apk_files(apk):
    out = subprocess.run(["tar", "-tzf", apk], capture_output=True, text=True)
    if out.returncode != 0:
        fail(f"{apk}: unreadable ({out.stderr.strip()[:80]})")
        return set()
    # archive-root dot-entries (.PKGINFO, .SIGN.*, .post-install, …) are apk
    # container metadata, not filesystem paths
    return {l for l in out.stdout.splitlines()
            if l and not l.endswith("/") and not l.startswith(".")}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("device")
    ap.add_argument("--apks", help="flat dir of built apks for the file-overlap check")
    ap.add_argument("--arch", default="aarch64")
    ap.add_argument("--against", nargs="*", default=[],
                    help="distro package names to fetch and file-intersect the forks against")
    args = ap.parse_args()

    groups = packages.device_groups(args.device)
    labels = sorted({label for entry in groups.values() for label in entry[0]})

    idx = load_indexes(args.arch)

    print(f"=== 1) version race: {len(labels)} aports vs {sum(len(v) for v in idx.values())} distro names ===")
    aport_meta = {}
    for label in labels:
        aport = REPO / "packaging" / "packages" / label
        if not (aport / "APKBUILD").exists():
            # tree-sourced pilots (shoal-pilotd, keel-mcp, …) build from this
            # checkout, not an aport dir
            continue
        values, sub = apkbuild(aport, "pkgver")
        ver = values[0]
        relvalues, _ = apkbuild(aport, "pkgrel")
        rel = relvalues[0]
        names = [label] + subpackage_names(sub)
        aport_meta[label] = {"names": names, "version": f"{ver}-r{rel}", "provides": []}
        for name in names:
            for repo, pkgs in idx.items():
                if name in pkgs:
                    theirs = pkgs[name]["V"]
                    if apk_version(f"{ver}-r{rel}") >= apk_version(theirs):
                        ok(f"{name} {ver}-r{rel} beats {repo} {theirs}")
                    else:
                        fail(f"{name} {ver}-r{rel} LOSES to {repo} {theirs}")

    print("=== 2) provider check ===")
    for label, meta in aport_meta.items():
        values, _ = apkbuild(REPO / "packaging" / "packages" / label, "provides")
        meta["provides"] = [v for v in values]
        for prov in meta["provides"]:
            pname = prov.split("=")[0]
            pver = prov.split("=")[1] if "=" in prov else meta["version"]
            for repo, pkgs in idx.items():
                if pname in pkgs and pname != label:
                    theirs = pkgs[pname]["V"]
                    if apk_version(pver) >= apk_version(theirs):
                        ok(f"{label} provides {prov} beats {repo} {pname} {theirs}")
                    else:
                        fail(f"{label} provides {prov} LOSES to {repo} {pname} {theirs}")

    if args.apks:
        print("=== 3) file overlap among the built apks ===")
        owners = {}
        for apk in sorted(Path(args.apks).glob("*.apk")):
            for f in apk_files(apk):
                owners.setdefault(f, []).append(apk.name)
        conflicts = {f: os_ for f, os_ in owners.items() if len(os_) > 1}
        for f, os_ in sorted(conflicts.items()):
            fail(f"{' and '.join(sorted(os_))} both own {f}")
        if not conflicts:
            ok(f"no file owned by two of the {len(list(Path(args.apks).glob('*.apk')))} apks")

        if args.against:
            print(f"=== 3b) forks vs co-installed distro packages {args.against} ===")
            ours = {apk.name: apk_files(apk) for apk in Path(args.apks).glob("*.apk")}
            for pkg in args.against:
                hits = [(repo, pkgs[pkg]["V"]) for repo, pkgs in idx.items() if pkg in pkgs]
                if not hits:
                    print(f"note {pkg}: not in any index, skipping")
                    continue
                repo, ver = hits[0]
                url = {"alpine-main": "https://dl-cdn.alpinelinux.org/alpine/edge/main",
                       "alpine-community": "https://dl-cdn.alpinelinux.org/alpine/edge/community",
                       "alpine-testing": "https://dl-cdn.alpinelinux.org/alpine/edge/testing",
                       "pmos-systemd": "https://mirror.postmarketos.org/postmarketos/extra-repos/systemd/master",
                       "pmos-master": "https://mirror.postmarketos.org/postmarketos/master"}[repo]
                apk_url = f"{url}/{args.arch}/{pkg}-{ver}.apk"
                data = urllib.request.urlopen(apk_url, timeout=120).read()
                with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
                    files = {m.name for m in tf.getmembers() if not m.isdir()}
                for name, files_ours in ours.items():
                    both = sorted(files & files_ours)
                    for f in both:
                        fail(f"{name} and distro {pkg} {ver} both own {f}")
                if not any(True for n, f_ in ours.items() for f in (files & f_)):
                    ok(f"no overlap between the apks and distro {pkg} {ver}")

    print()
    if failures:
        print(f"RESULT: FAIL ({len(failures)} finding(s))")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
