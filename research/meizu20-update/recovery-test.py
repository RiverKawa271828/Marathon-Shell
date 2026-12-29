"""Real toolbox APK in inactive tree, with process exits around publication."""
import argparse
import os
from pathlib import Path
from unittest.mock import patch
import shutil
import tempfile

from rehearse import LAB, SAMPLE, UP, NAME
from compare import run, inventory
from audit import records
from slots import Slots, fingerprint


def exercise(base, image, apk):
    initial = base / "A"
    shutil.copytree(LAB / "mock", initial, symlinks=True, ignore=shutil.ignore_patterns("repo"))
    shutil.copytree(LAB.parent / "r61-build/pkg", initial, dirs_exist_ok=True)
    db = "usr/lib/apk/db/installed"
    shutil.copyfile(LAB / "live.db", initial / db)
    world = (LAB / "live.world").read_bytes()
    data = run("debugfs", "-R", "cat /" + db, image)
    files = {p: run("debugfs", "-R", "cat /" + p, image) for p in records(data)[NAME]}
    expected = {**UP["inventory"](initial / db), NAME: inventory(data)[NAME]}
    shared = base / "shared"
    shared.mkdir()
    photo = shared / "photo"
    photo.write_bytes(b"before")
    with Slots(base) as slots:
        slots.init()
        original = fingerprint(initial)

    def validate(root):
        assert UP["inventory"](root / db) == expected
        assert (root / "etc/apk/world").read_bytes() == world
        assert all((root / p).read_bytes() == data for p, data in files.items())
        return True

    def child(point):
        def install(root):
            if point == "partial":
                (root / db).write_bytes(b"partial")
                os._exit(73)
            stage = base / ("stage-" + point)
            stage.mkdir()
            with SAMPLE.open("rb") as stream:
                m, _ = UP["verify"](stream, stage)
            shutil.copyfile(apk, stage / "apk")
            if point == "world":
                def stop(path, content):
                    if path == root / "etc/apk/world":
                        os._exit(73)
                    UP["atomic"](path, content)
                UP["transact"].__globals__["atomic"] = stop
            UP["transact"](stage, m, "before", root)
            if point == "installed":
                os._exit(73)

        with Slots(base) as slots:
            slots.prepare(install, validate)
            if point == "corrupt":
                (base / "B" / next(iter(files))).write_bytes(b"damaged")
            elif point != "ready":
                active = slots.select()
                assert active.name == "B"
                if point == "health":
                    try:
                        slots.confirm(active, lambda _: False)
                    except ValueError:
                        os._exit(73)
                    raise AssertionError("bad health accepted")
                if point == "confirmed":
                    slots.confirm(active, validate)
            os._exit(73)

    with Slots(base):
        try:
            with Slots(base):
                raise AssertionError("concurrent writer accepted")
        except BlockingIOError:
            print("concurrent writer blocked", flush=True)

    for point in ("partial", "world", "installed", "corrupt", "trying", "health", "ready", "confirmed"):
        pid = os.fork()
        if pid == 0:
            child(point)
        assert os.waitpid(pid, 0)[1] == 73 << 8, point
        photo.write_text(point)
        for attempt in range(2):
            with Slots(base) as slots:
                active = slots.select()
                trial = point == "confirmed" or (point == "ready" and attempt == 0)
                assert active.name == ("B" if trial else "A")
                if trial:
                    validate(active)
                assert fingerprint(initial) == original and photo.read_text() == point
        print(point, "OK", flush=True)

    # Simulate failure of metadata publication. Old, confirmed B must survive.
    with Slots(base) as slots:
        previous = slots.state.read_bytes()
        with patch("slots.os.replace", side_effect=OSError("injected rename error")):
            try:
                slots.prepare(lambda _: None, validate)
            except OSError as exc:
                assert str(exc) == "injected rename error"
            else:
                raise AssertionError("failed publication accepted")
        assert slots.state.read_bytes() == previous
    with Slots(base) as slots:
        assert slots.select().name == "B"
        validate(base / "B")
        print("failed metadata publication retained B", flush=True)

    # Reverse the real APK transaction, now staging to A.
    def reverse(root):
        stage = base / "reverse"
        stage.mkdir()
        with SAMPLE.open("rb") as stream:
            m, _ = UP["verify"](stream, stage)
        shutil.copyfile(apk, stage / "apk")
        UP["transact"](stage, m, "after", root)

    def local_ok(root):
        assert UP["inventory"](root / db) == UP["inventory"](LAB / "live.db")
        assert (root / "etc/apk/world").read_bytes() == world
        for p in files:
            assert (root / p).read_bytes() == (LAB.parent / "r61-build/pkg" / p).read_bytes()
        return True

    with Slots(base) as slots:
        slots.prepare(reverse, local_ok)
        active = slots.select()
        assert active.name == "A"
        slots.confirm(active, local_ok)
    with Slots(base) as slots:
        assert slots.select().name == "A"
        validate(base / "B")
        print("reverse B -> A OK", flush=True)

    (initial / db).write_bytes(b"corrupt known-good")
    try:
        with Slots(base):
            raise AssertionError("corrupt confirmed tree accepted")
    except ValueError as exc:
        assert "known-good" in str(exc)
        print("damaged confirmed slot blocked", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("apk", type=Path)
    args = parser.parse_args()
    if not __debug__ or os.getuid() != 0 or Path("/proc/self/uid_map").read_text().split()[1] == "0":
        parser.error("use unshare -Ur as a normal user with assertions enabled")
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp), args.image, args.apk)
