"""Local fixture test only. Run in a disposable user namespace with host apk.static."""
import argparse
import base64
import os
from pathlib import Path
import runpy
import shutil
import tempfile
import warnings
import zipfile

from audit import records
from compare import inventory, run

HERE = Path(__file__).resolve().parent
UP = runpy.run_path(str(HERE / "wip/packaging/packages/meizu20-tools/meizu20-update"))
LAB = HERE.parents[1] / "temp/ota-study"
SAMPLE = LAB / "test.m20"
NAME = "meizu20-tools"


def negative_tests(work):
    with zipfile.ZipFile(SAMPLE) as z:
        files = {key: z.read(key) for key in z.namelist()}
    sig = files["manifest.sig"]
    lines = sig.splitlines()
    binary = bytearray(base64.b64decode(b"".join(lines[1:-1])))
    binary[-1] ^= 1
    body = base64.b64encode(binary)
    changed = b"\n".join([lines[0], *[body[i:i+70] for i in range(0, len(body), 70)], lines[-1], b""])
    key = work / "untrusted"
    run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key)
    wrong = run("ssh-keygen", "-Y", "sign", "-f", key, "-n", UP["NAMESPACE"],
                input_data=files["manifest.json"])
    for case, value in {"truncated": sig[:-10], "suffix": sig+b"x", "modified": changed,
                        "wrong-key": wrong, "manifest": None, "duplicate": None,
                        "extra": None, "payload": None}.items():
        entries = dict(files)
        if value:
            entries["manifest.sig"] = value
        elif case == "manifest":
            entries["manifest.json"] += b" "
        elif case == "extra":
            entries["extra"] = b"x"
        elif case == "payload":
            entries[next(k for k in files if k.startswith("after/"))] += b"x"
        bad = work / "bad.m20"
        with zipfile.ZipFile(bad, "w") as z:
            for name, data in entries.items():
                z.writestr(name, data)
            if case == "duplicate":
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    z.writestr("manifest.json", files["manifest.json"])
        with bad.open("rb") as stream:
            try:
                UP["verify"](stream)
            except ValueError as exc:
                print(case, exc)
            else:
                raise AssertionError(case)


def exercise(work, target, apk):
    data = run("debugfs", "-R", "cat /usr/lib/apk/db/installed", target)
    target_db = inventory(data)
    paths = records(data)[NAME]
    root = work / "root"
    shutil.copytree(LAB / "mock", root, symlinks=True, ignore=shutil.ignore_patterns("repo"))
    local = LAB.parent / "r61-build/pkg"
    shutil.copytree(local, root, dirs_exist_ok=True, symlinks=True)
    db = root / "usr/lib/apk/db/installed"
    shutil.copyfile(LAB / "live.db", db)
    initial = UP["inventory"](db)
    world = (LAB / "live.world").read_bytes()
    probes = ["home/demo/photo", "etc/demo.conf", "var/lib/demo/state"]
    for name in probes:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(os.urandom(128))
        path.chmod(0o640)

    def snapshot():
        return [(p.read_bytes(), p.stat().st_mode, p.stat().st_uid, p.stat().st_gid)
                for p in (root / name for name in probes)]

    saved = snapshot()
    for side in ("before", "after"):
        stage = work / side
        stage.mkdir()
        with SAMPLE.open("rb") as stream:
            m, _ = UP["verify"](stream, stage)
        assert m["after"] == {NAME: target_db[NAME]} and m["kernel"] == target_db["linux-meizu-meizu20"]
        assert m["before"] == {NAME: initial[NAME]}
        shutil.copyfile(apk, stage / "apk")
        UP["transact"](stage, m, side, root)
        assert snapshot() == saved and (root / "etc/apk/world").read_bytes() == world
        assert not (stage / "pending").exists()
        if side == "before":
            for name in paths:
                assert (root / name).read_bytes() == run("debugfs", "-R", "cat /"+name, target), name
            print("matched target files", len(paths))
        else:
            assert UP["inventory"](db) == initial
            for p in local.rglob("*"):
                if p.is_file():
                    assert p.read_bytes() == (root / p.relative_to(local)).read_bytes(), p
            print("restored", len(initial), "package identities, local files, world and probes")

    # Kill only the isolated child, after apk returns but before world is restored.
    stage = work / "interrupted"
    stage.mkdir()
    with SAMPLE.open("rb") as stream:
        m, _ = UP["verify"](stream, stage)
    shutil.copyfile(apk, stage / "apk")
    pid = os.fork()
    if pid == 0:
        def stop_at_world(path, content):
            if path == root / "etc/apk/world":
                os._exit(73)
            UP["atomic"](path, content)

        UP["transact"].__globals__["atomic"] = stop_at_world
        try:
            UP["transact"](stage, m, "before", root)
        finally:
            os._exit(1)
    assert os.waitpid(pid, 0)[1] == 73 << 8
    assert (stage / "pending").read_bytes() == b"before"
    assert (stage / "world.saved").read_bytes() == world
    assert UP["inventory"](db) == {**initial, **m["after"]}
    assert snapshot() == saved
    try:
        UP["check_pending"](stage)
    except ValueError as exc:
        print("blocked retry after interruption:", exc)
    else:
        raise AssertionError("pending transaction ignored")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("apk", type=Path)
    args = parser.parse_args()
    if not __debug__ or os.getuid() != 0 or Path("/proc/self/uid_map").read_text().split()[1] == "0":
        parser.error("use unshare -Ur as a normal user with assertions enabled")
    with tempfile.TemporaryDirectory() as tmp:
        negative_tests(Path(tmp))
        exercise(Path(tmp), args.target, args.apk)
