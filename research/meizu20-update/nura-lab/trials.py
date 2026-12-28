"""Interrupt isolated VMs. No phone, host disks or host mounts are accepted."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import sys
import tempfile

from vm import boot, clone, image, initrd, LAB, NEW, OLD, run

CASES = ("partial-esp", "exchange", "trying", "restore-usr", "restore-esp",
         "pending", "usr", "boot", "esp", "staging", "committed", "none")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def inspect(w, case):
    root, esp = w / "root.img", w / "esp.img"
    current = case in ("none", "committed")
    expected = NEW if current else OLD
    run("e2fsck", "-fn", root)
    db, hashes = image(root, esp)
    require((db, hashes) == image(*expected[:2]), "wrong packages or boot files")
    require(esp.read_bytes() == (LAB / "paired.img" if current else OLD[1]).read_bytes(), "wrong ESP")
    def read(path):
        return run("debugfs", "-R", "cat /" + path, root)
    require(read("etc/fstab") == run("debugfs", "-R", "cat /etc/fstab", OLD[0]), "fstab")
    if case in ("trying", "committed", "none"):
        require(read("home/lab/after") == b"retained\n", "new user data lost")
    for path in ("home/lab/messages.db", "var/lib/deckard/lab.db"):
        local = w / "check.db"
        local.write_bytes(read(path))
        with sqlite3.connect(f"file:{local}?mode=ro", uri=True) as conn:
            require(conn.execute("pragma integrity_check").fetchone() == ("ok",), "integrity")
            require(conn.execute("select * from messages").fetchall() == [(1, "pre-upgrade")], path)
        conn.close()
    return dict(case=case, packages=len(db), version="26122802" if current else "26122801",
                state=read(".nura-lab/state").decode().strip())


def trial(stage, case, results):
    with tempfile.TemporaryDirectory(dir=LAB, prefix=case + "-") as name:
        w = Path(name)
        clone(OLD[0] if case == "staging" else stage / "root.img", w / "root.img")
        clone(OLD[1], w / "esp.img")
        try:
            if case == "staging":
                boot(w, "stage", case)
            elif case.startswith("restore-"):
                boot(w, "apply", "partial-esp")
                boot(w, "recover", case)
            else:
                boot(w, "apply", case)
            if case == "partial-esp":
                require((w/"esp.img").read_bytes() not in [OLD[1].read_bytes(), (LAB/"paired.img").read_bytes()],
                        "no actual partial write")
            boot(w, "recover")
            if case in ("restore-esp", "trying", "committed"):
                (w / "recover-none.log").rename(w / "first-recovery.log")
                boot(w, "recover")
            result = inspect(w, case)
            (results / (case + ".json")).write_text(json.dumps(result))
            print("PASS", result, flush=True)
        finally:
            for log in w.glob("*.log"):
                (results / (case + "-" + log.name)).write_bytes(log.read_bytes())


if __name__ == "__main__":
    stage = (LAB / sys.argv[1]).resolve()
    require(stage.parent == LAB and stage.name.startswith("stage-"), "unexpected fixture")
    require(run("debugfs", "-R", "cat /.nura-lab/state", stage/"root.img") == b"ready\n", "stage incomplete")
    initrd()
    results = Path(tempfile.mkdtemp(dir=LAB, prefix="results-"))
    print(results, flush=True)
    cases = sys.argv[2:] or CASES
    require(set(cases) <= set(CASES), "unknown test")
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(trial, stage, c, results) for c in cases]
        for job in jobs:
            job.result()
