"""Host-only test harness, fixed local artifacts and disposable QEMU disks."""
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import threading
import sqlite3

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
TEMP = REPO / "temp"
LAB = TEMP / "nura-rehearsal"
DEPS = LAB / "deps"
sys.path.insert(0, str(HERE.parent))
from compare import BOOT, digest, image, run

def paths(suffix):
    name = "meizu20-duranium-20261228-" + suffix
    return tuple(TEMP / name / (name + "." + ext) for ext in ("root.ext4", "esp.img", "mu.img"))

OLD, NEW = paths("9b49c07"), paths("67926d7")


def prepare():
    a, ha = image(*OLD[:2])
    b, hb = image(*NEW[:2])
    if len(a) != 831 or len(b) != 831 or OLD[2].read_bytes() != NEW[2].read_bytes():
        raise ValueError("unexpected package counts or Mu")
    if set(k for k in ha if ha[k] != hb[k]) != {"nura/initramfs.img"}:
        raise ValueError("unexpected boot change")
    for root, version in [(OLD[0], "26122801"), (NEW[0], "26122802")]:
        if f'IMAGE_VERSION="{version}"'.encode() not in run("debugfs", "-R", "cat /usr/lib/os-release", root):
            raise ValueError("unexpected build")
    print("831 packages per root, identical Mu", digest(OLD[2].read_bytes()), flush=True)
    with tempfile.TemporaryDirectory(dir=LAB) as tmp:
        d = Path(tmp)
        for src, dst in zip([*BOOT.values(), "boot/config"],
                            ["vmlinuz-efi", "initramfs.img", "sm8550-meizu-20.dtb", "kernel-config"]):
            (d / dst).write_bytes(run("debugfs", "-R", "cat /" + src, NEW[0]))
        uuid = run("blkid", "-p", "-s", "UUID", "-o", "value", OLD[0]).strip()
        run("bash", REPO / "scripts/assemble-meizu20-esp.sh", d, uuid)
        os.replace(d / "meizu20.esp.img", LAB / "paired.img")
    print("paired ESP for", uuid.decode(), flush=True)


def initrd():
    with tempfile.TemporaryDirectory(dir=LAB) as tmp:
        root = Path(tmp)
        for name in ("bin", "proc", "sys", "dev", "run", "etc", "tmp", "old", "new", "disk"):
            (root / name).mkdir()
        shutil.copy("/usr/bin/busybox", root / "bin/busybox")
        (root / "bin/sh").symlink_to("busybox")
        for tool in ("/usr/bin/rsync", "/usr/bin/sha256sum"):
            shutil.copy(tool, root / "bin")
            for lib in re.findall(r"(/[^ ]+) \(0x", run("ldd", tool).decode()):
                path = root / lib.lstrip("/")
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(lib, path)
        run("gcc", "-static", "-Os", HERE / "exchange.c", "-o", root / "bin/exchange")
        (root / "lab-only").touch()
        with sqlite3.connect(root / "messages.db") as conn:
            conn.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY, body TEXT)")
            conn.execute("INSERT INTO messages VALUES(1, 'pre-upgrade')")
        shutil.copy(HERE / "guest.sh", root / "init")
        (root / "init").chmod(0o755)
        with (LAB / "initrd").open("wb") as f:
            sp.run(["bash", "-o", "pipefail", "-c", "find . -print0 | cpio -o -0 -H newc --owner=0:0 --quiet"],
                   cwd=root, stdout=f, check=True)


def clone(src, dst):
    if dst.exists() or dst.is_symlink():
        raise FileExistsError(dst)
    sp.run(["cp", "--reflink=auto", "--sparse=always", src, dst], check=True)


def boot(work, action, cut="none"):
    kernel, = (DEPS / "boot").glob("vmlinuz-*")
    args = [DEPS / "usr/bin/qemu-system-x86_64", "-L", DEPS / "usr/share/qemu",
            "-bios", DEPS / "usr/share/seabios/bios-256k.bin", "-nodefaults", "-no-reboot",
            "-display", "none", "-serial", "stdio", "-machine", "pc,accel=kvm:tcg", "-m", "1536",
            "-kernel", kernel, "-initrd", LAB / "initrd", "-append",
            f"console=ttyS0 quiet panic=-1 rdinit=/init lab=meizu-image-only action={action} cut={cut}"]
    for i, p in enumerate([work/"root.img", NEW[0], OLD[0], work/"esp.img", LAB/"paired.img", OLD[1]]):
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(TEMP.resolve()):
            raise ValueError(p)
        if i in (0, 3) and (p.stat().st_nlink != 1 or not p.resolve().is_relative_to(LAB.resolve())):
            raise ValueError("only disposable copies are writable")
        args += ["-drive", f"file={p},format=raw,if=none,id=d{i},readonly={'off' if i in (0,3) else 'on'}",
                 "-device", f"virtio-blk-pci,drive=d{i},serial=lab{i}"]
    env = dict(os.environ, LD_LIBRARY_PATH=str(DEPS / "usr/lib/x86_64-linux-gnu"))
    log = work / f"{action}-{cut}.log"
    hit = done = False
    with sp.Popen(args, stdout=sp.PIPE, stderr=sp.STDOUT, env=env) as proc, log.open("wb") as out:
        timeout = threading.Timer(300, proc.kill)
        timeout.start()
        try:
            for line in proc.stdout:
                out.write(line)
                if line.startswith(b"LAB "):
                    print(line.decode().strip(), flush=True)
                if line.strip() == b"LAB DONE":
                    done = True
                if cut != "none" and line.strip() == f"LAB CUT {cut}".encode():
                    proc.kill()
                    hit = True
            rc = proc.wait()
        finally:
            timeout.cancel()
    if not (hit and rc == -9 if cut != "none" else done and rc == 0):
        raise RuntimeError(log.read_text(errors="replace")[-1200:])
