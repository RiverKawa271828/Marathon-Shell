"""Exercise the phone CLI with the ARM64 runtime inside a disposable KVM guest."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from vm import DEPS, LAB, NEW, OLD, REPO, TEMP, clone, run


def test(work, trial=False):
    root = work / "root.ext4"
    inputs = work / "inputs.ext4"
    zips = work / "zips"
    zips.mkdir()
    for f in TEMP.glob(NEW[0].parent.name + ".*.zip"):
        clone(f, zips/f.name)
    run("truncate", "-s", "2304M", inputs)
    run("mkfs.ext4", "-q", "-d", zips, inputs)
    clone(OLD[0], root)
    run("truncate", "-s", "25G" if trial else "14G", root)
    run("e2fsck", "-fn", root)
    run("resize2fs", root)
    rd = work / "rd"
    for name in ("bin", "proc", "sys", "dev", "disk"):
        (rd / name).mkdir(parents=True)
    shutil.copy("/usr/bin/busybox", rd/"bin")
    (rd/"bin/sh").symlink_to("busybox")
    if trial:
        shutil.copy(Path(__file__).parent/"trial/guest_test.py",rd/"guest_test.py")
        shutil.copy(OLD[1],rd/"esp")
    shutil.copy(Path(__file__).with_name("cli-guest.sh"), rd/"init")
    (rd/"init").chmod(0o755)
    shutil.copy(TEMP/"ota-study/qt-slots/qemu11", rd/"qemu")
    apk, = (TEMP/"r64-build/dist").glob("*.apk")
    shutil.copy(apk, rd/"tools.apk")
    shutil.copy(REPO.parent/"pmos_linux/pmos/.pmbootstrap/apk.static", rd/"apk")
    module, = DEPS.glob("lib/modules/*/kernel/fs/binfmt_misc.ko.zst")
    (rd/"fmt.ko").write_bytes(run("zstdcat", module))
    with (work/"initrd").open("wb") as out:
        subprocess.run(["bash", "-o", "pipefail", "-c",
                        "find . -print0 | cpio -o -0 -H newc --owner=0:0 --quiet"],
                       cwd=rd, stdout=out, check=True)
    kernel, = (DEPS/"boot").glob("vmlinuz-*")
    cmd = [DEPS/"usr/bin/qemu-system-x86_64", "-L", DEPS/"usr/share/qemu",
           "-bios", DEPS/"usr/share/seabios/bios-256k.bin", "-nodefaults", "-no-reboot",
           "-display", "none", "-serial", "stdio", "-machine", "pc,accel=kvm", "-m", "2048",
           "-smp", "3", "-kernel", kernel, "-initrd", work/"initrd", "-append",
           "console=ttyS0 quiet panic=-1 rdinit=/init",
           "-drive", f"file={root},format=raw,if=virtio",
           "-drive", f"file={inputs},format=raw,readonly=on,if=virtio"]
    if trial:
        cmd[cmd.index("-append")+1] += " marathon.entry=2"
    log = subprocess.check_output(cmd, timeout=1200,
        env=dict(os.environ, LD_LIBRARY_PATH=str(DEPS/"usr/lib/x86_64-linux-gnu")))
    print(log.decode(errors="replace"))
    if b"SUCCESS" not in log.splitlines():
        raise RuntimeError("ARM64 CLI rehearsal failed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=LAB) as tmp:
        import sys
        test(Path(tmp), "--trial" in sys.argv)
