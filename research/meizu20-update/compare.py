"""Read-only comparison of a saved installed database and paired Image artifacts."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

BOOT = {
    "EFI/BOOT/BOOTAA64.EFI": "boot/vmlinuz-efi",
    "nura/initramfs.img": "boot/initramfs",
    "nura/sm8550-meizu-20.dtb": "boot/dtbs/qcom/sm8550-meizu-20.dtb",
}
KERNEL = "linux-meizu-meizu20"


def run(*args, input_data=None):
    return subprocess.check_output(args, input=input_data, stderr=subprocess.PIPE)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory(data):
    packages = {}
    for block in data.decode().strip().split("\n\n"):
        item = dict(line.split(":", 1) for line in block.splitlines()
                    if line.startswith(("P:", "V:", "C:")))
        if item["P"] in packages:
            raise ValueError("duplicate package")
        packages[item["P"]] = [item["V"], item["C"]]
    if KERNEL not in packages or "device-meizu-meizu20-marathon" not in packages:
        raise ValueError("unexpected device")
    return packages


def image(root, esp):
    if not root.is_file() or not esp.is_file() or esp.stat().st_size != 104857600:
        raise ValueError("expected regular ext4 and 100 MiB ESP files")

    def read(path):
        data = run("debugfs", "-R", "cat /" + path, root)
        if not data:
            raise ValueError(path)
        return data

    def fat(path):
        return run("mcopy", "-i", esp, "::/" + path, "-")

    run("fsck.fat", "-n", esp)
    uuid = run("blkid", "-p", "-s", "UUID", "-o", "value", root).decode().strip()
    conf = fat("nura/boot.conf").decode("utf-8")
    if not uuid or not re.search(rf"^UUID={re.escape(uuid)}\s+/\s+ext4\s", read("etc/fstab").decode(), re.M):
        raise ValueError("fstab mismatch")
    if re.findall(r"(?:^|\s)root=(\S+)", conf) != ["UUID=" + uuid]:
        raise ValueError("ESP root mismatch")
    hashes = {}
    for name, path in BOOT.items():
        payload = read(path)
        if payload != fat(name) or ("\\" + name.replace("/", "\\")) not in conf:
            raise ValueError("ESP mismatch: " + name)
        hashes[name] = digest(payload)
    hashes["menu_without_uuid"] = digest(conf.replace(uuid, "<ROOT>").encode())
    hashes["config"] = digest(read("boot/config"))
    db = inventory(read("usr/lib/apk/db/installed"))
    return db, hashes


def changes(a, b):
    return {name: {"before": a.get(name), "after": b.get(name)}
            for name in sorted(a.keys() | b.keys()) if a.get(name) != b.get(name)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("live", type=Path)
    parser.add_argument("base", nargs=2, type=Path)
    parser.add_argument("--target", nargs=2, type=Path)
    args = parser.parse_args()
    live = inventory(args.live.read_bytes())
    base, old = image(*args.base)
    report = dict(saved_packages=len(live), kernel=live[KERNEL], base_to_saved=changes(base, live))
    if args.target:
        target, new = image(*args.target)
        diff = changes(live, target)
        report.update(saved_to_target=diff, boot_changes=changes(old, new),
                      review_boot=KERNEL in diff or old != new or live[KERNEL] != base[KERNEL],
                      same_version_rebuilds=[p for p in diff if p in live and p in target
                                             and live[p][0] == target[p][0]])
    print(json.dumps(report, indent=2))
