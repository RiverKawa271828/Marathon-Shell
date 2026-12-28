"""Force bad media / missing recovery inputs in disposable VM images."""
import sys
import subprocess
import tempfile
from pathlib import Path
from vm import LAB, OLD, boot, clone, run, initrd
from trials import inspect, require


def reject(w, reason):
    try:
        boot(w, "recover")
    except RuntimeError as err:
        require("LAB FAILED" in str(err) and reason in str(err), str(err))
    else:
        raise ValueError("invalid recovery allowed")


def exercise(stage):
    with tempfile.TemporaryDirectory(dir=LAB) as tmp:
        w = Path(tmp)
        clone(stage / "root.img", w / "root.img")
        clone(OLD[1], w / "esp.img")
        boot(w, "apply", "partial-esp")
        with (w / "esp.img").open("r+b") as f:
            f.write(bytes(1024 * 1024))
        boot(w, "recover")
        print("destroyed ESP header:", inspect(w, "destroyed-esp"), flush=True)
    for path, reason in [("esp.saved", "bad recovery material"), ("state", "unknown journal")]:
        with tempfile.TemporaryDirectory(dir=LAB) as tmp:
            w = Path(tmp)
            clone(stage / "root.img", w / "root.img")
            clone(OLD[1], w / "esp.img")
            boot(w, "apply", "partial-esp")
            # Replay the ext4 journal before offline debugfs injection.
            rc = subprocess.run(["e2fsck", "-p", w / "root.img"]).returncode
            require(rc in (0, 1), "journal replay failed")
            run("e2fsck", "-fn", w / "root.img")
            bad = w / "bad"
            bad.write_bytes(b"invalid\n")
            dest = "/.nura-lab/" + path
            run("debugfs", "-w", "-R", "rm " + dest, w / "root.img")
            run("debugfs", "-w", "-R", f"write {bad} {dest}", w / "root.img")
            require(run("debugfs", "-R", "cat " + dest, w / "root.img") == bad.read_bytes(), "injection failed")
            before = (w / "esp.img").read_bytes()
            reject(w, reason)
            require((w / "esp.img").read_bytes() == before, "ESP changed on failed precheck")
            print("blocked damaged", path, flush=True)


if __name__ == "__main__":
    stage = (LAB / sys.argv[1]).resolve()
    require(stage.parent == LAB and stage.name.startswith("stage-"), "unexpected fixture")
    initrd()
    exercise(stage)
