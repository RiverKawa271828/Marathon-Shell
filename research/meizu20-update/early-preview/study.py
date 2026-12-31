#!/usr/bin/env python3
"""Offline Meizu update feasibility probe. Never installs on the running system."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

DEVICE = "meizu-meizu20"
ALLOWED = {"meizu20-tools", "marathon-shell", "marathon-icon-theme", "shoal-pilot"}
LIMIT = 512 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inventory(path):
    result = {}
    for block in path.read_text().strip().split("\n\n"):
        fields = dict(line.split(":", 1) for line in block.splitlines()
                      if line.startswith(("P:", "V:", "C:")))
        name = fields["P"]
        require(name not in result, "重复软件包")
        result[name] = [fields["V"], fields["C"]]
    require("linux-meizu-meizu20" in result and "device-meizu-meizu20-marathon" in result,
            "不是魅族 20 Marathon 软件包清单")
    return result


def identity(apk, path):
    # mkndx normalizes legacy v2 and local v3 identities to the installed DB format.
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "Packages.adb"
        subprocess.run([apk, "mkndx", "--allow-untrusted", "-o", index, path.resolve()],
                       check=True, stdout=subprocess.DEVNULL)
        text = subprocess.check_output([apk, "adbdump", index], text=True)
    match = re.search(r"^  - name: (\S+)\n    version: (\S+)\n    hashes: ([0-9a-f]{40,64})$", text, re.M)
    require(match and re.search(r"^    arch: (aarch64|noarch)$", text, re.M), "无法识别 aarch64 APK")
    name, version, digest = match.groups()
    require(name in ALLOWED, "预研仅支持工具箱和桌面软件包")
    return name, [version, "Q1" + base64.b64encode(bytes.fromhex(digest)[:20]).decode()]


def pack(args):
    old, new = identity(args.apk, args.old), identity(args.apk, args.new)
    require(old[0] == new[0] and old != new, "必须是同一软件的两个不同构建")
    manifest = dict(schema=1, device=DEVICE, base=args.base, package=old[0],
                    before=old[1], after=new[1], files={})
    with zipfile.ZipFile(args.output, "x", compression=zipfile.ZIP_STORED) as z:
        for key, path in (("rollback.apk", args.old), ("target.apk", args.new)):
            data = path.read_bytes()
            require(0 < len(data) <= LIMIT, "文件过大或为空")
            manifest["files"][key] = hashlib.sha256(data).hexdigest()
            z.writestr(key, data)
        z.writestr("manifest.json", json.dumps(manifest, sort_keys=True))


def inspect_bundle(bundle, db, release):
    info = dict(row.split("=", 1) for row in release.read_text().splitlines() if "=" in row)
    require(info["IMAGE_ID"].strip('"') == DEVICE and info["VARIANT_ID"].strip('"') == "marathon",
            "设备或系统不匹配")
    current = inventory(db)
    with zipfile.ZipFile(bundle) as z:
        require(sorted(z.namelist()) == ["manifest.json", "rollback.apk", "target.apk"],
                "升级包缺件、重复或包含额外文件")
        require(all(i.compress_type == zipfile.ZIP_STORED and 0 < i.file_size <= LIMIT
                    for i in z.infolist()) and z.getinfo("manifest.json").file_size <= 8192,
                "升级包大小或压缩方式不支持")
        m = json.loads(z.read("manifest.json"))
        require(m["schema"] == 1 and m["device"] == DEVICE and m["package"] in ALLOWED,
                "不支持的机型或包类型")
        require(m["base"] == info["IMAGE_VERSION"].strip('"'), "基础镜像版本不匹配")
        for key in ("rollback.apk", "target.apk"):
            with z.open(key) as f:
                require(hashlib.file_digest(f, "sha256").hexdigest() == m["files"][key],
                        "文件校验失败")
        name = m["package"]
        require(current.get(name) == m["before"], "本机软件构建与回退包不一致")
        require(all(isinstance(v, list) and len(v) == 2 and all(isinstance(x, str) for x in v)
                    for v in (m["before"], m["after"])), "无效版本信息")
        return dict(package=name, base=m["base"], before=m["before"][0], after=m["after"][0],
                    size=bundle.stat().st_size, sameVersion=m["before"][0] == m["after"][0])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    make = sub.add_parser("pack")
    make.add_argument("--apk", required=True)
    make.add_argument("--base", required=True)
    for arg in ("old", "new", "output"):
        make.add_argument(arg, type=Path)
    probe = sub.add_parser("inspect")
    probe.add_argument("bundle", type=Path)
    probe.add_argument("--db", type=Path, default=Path("/usr/lib/apk/db/installed"))
    probe.add_argument("--release", type=Path, default=Path("/usr/lib/os-release"))
    a = cli.parse_args()
    if a.action == "pack":
        pack(a)
        return
    try:
        print(json.dumps(inspect_bundle(a.bundle, a.db, a.release)))
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, zipfile.BadZipFile) as e:
        print(json.dumps({"error": str(e)}))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
