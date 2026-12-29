"""Host-only failure injection. Trial bytes are intentionally NOT bootable."""
import argparse
import shutil
import tempfile
from pathlib import Path

from compare import BOOT, digest, image, run


def check(condition, message):
    if not condition:
        raise ValueError(message)


def exercise(root, esp, work):
    _, hashes = image(root, esp)
    original = esp.read_bytes()
    menu = run("mcopy", "-i", esp, "::/nura/boot.conf", "-")
    old = work / "old"
    old.mkdir()
    run("debugfs", "-R", f"rdump /usr/lib/modules/7.4.0 {old}", root)
    modules = sorted(old.rglob("*.ko.zst"))
    check(len(modules) == 380, "expected r206 module tree")
    relative = modules[0].relative_to(old)
    baseline = {p.relative_to(old): digest(p.read_bytes()) for p in modules}
    trial = work / "trial"
    disk = work / "scratch.img"
    user = work / "user-data"
    user.write_bytes(b"preserve this file")
    marker = b"LAB-ONLY-NOT-BOOTABLE"
    names = ["k.efi", "init.img", "board.dtb"]
    paths = list(BOOT)
    options = next(line for line in menu.splitlines() if line.startswith(b"cmdline=early"))
    options = options.split(b" marathon.entry=")[0] + b" marathon.entry=2 dtb=\\nura\\trial\\board.dtb"
    new_menu = menu + (b"\n[2]\ntitle=LAB ONLY\nkernel=\\nura\\trial\\k.efi\n"
                       b"initrd=\\nura\\trial\\init.img\n" + options + b"\n")

    def read(name):
        return run("mcopy", "-i", disk, "::/" + name, "-")

    def write(name, data):
        payload = work / "payload"
        payload.write_bytes(data)
        run("mcopy", "-o", "-i", disk, payload, "::/" + name)
        check(read(name) == data, name)

    def intact():
        check(all(digest(read(p)) == hashes[p] for p in paths), "old ESP changed")
        check(all(digest((old / p).read_bytes()) == h for p, h in baseline.items()), "old modules changed")
        check(user.read_bytes() == b"preserve this file", "user data changed")

    for stop in ("modules", "partial", "staged", "menu", "damaged", "rollback"):
        disk.write_bytes(original)
        shutil.copytree(old, trial, symlinks=True)
        (trial / relative).write_bytes(marker + modules[0].read_bytes())
        check(digest((trial / relative).read_bytes()) != baseline[relative], "missing collision")
        if stop != "modules":
            run("mmd", "-i", disk, "::/nura/trial")
            for name, path in zip(names, paths):
                write("nura/trial/" + name, marker + read(path))
                if stop == "partial":
                    break
        if stop in ("menu", "damaged", "rollback"):
            write("nura/boot.conf", new_menu)
        if stop == "damaged":
            with disk.open("r+b") as f:
                f.write(bytes(512))
            check(disk.read_bytes()[:512] != original[:512], "damage injection failed")
        else:
            intact()
            check(read("nura/boot.conf") == (new_menu if stop in ("menu", "rollback") else menu), "menu")
        if stop == "rollback":
            write("nura/boot.conf", menu)
            intact()
        # Model an external raw restore after a broken FAT, not automatic boot recovery.
        disk.write_bytes(original)
        shutil.rmtree(trial)
        check(disk.read_bytes() == original, "restore mismatch")
        run("fsck.fat", "-n", disk)
        intact()
        print(stop, "restored")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("esp", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        exercise(args.root.resolve(), args.esp.resolve(), Path(tmp))
