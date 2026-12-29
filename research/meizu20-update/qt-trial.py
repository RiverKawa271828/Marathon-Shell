"""Image payload experiment. Never install packages or edit the live APK database."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import hashlib
import subprocess
import tempfile
import time

from audit import records
from slots import Slots

NAMES = ("qt6-qtdeclarative", "marathon-shell")
DB = "usr/lib/apk/db/installed"
QML = """import QtQuick
import QtQuick.Controls
Item {
    Button { text: "ok" }
    Timer { interval: 50; running: true; onTriggered: { console.log("QT_OK"); Qt.quit() } }
}
"""


@contextmanager
def session_bus(runtime):
    # Private bus without service activation or access to the desktop session.
    config = runtime / "session.conf"
    config.write_text(f"""<busconfig>
      <type>session</type><listen>unix:path={runtime}/bus</listen><auth>EXTERNAL</auth>
      <policy context="default">
        <allow user="*"/><allow own="*"/><allow send_destination="*"/><allow receive_sender="*"/>
      </policy>
    </busconfig>""")
    with subprocess.Popen(["dbus-daemon", "--nofork", "--config-file=" + str(config)]) as bus:
        try:
            for _ in range(200):
                if (runtime / "bus").is_socket():
                    yield
                    return
                time.sleep(.01)
            raise RuntimeError("private session bus failed")
        finally:
            bus.terminate()


def smoke(root, log):
    with tempfile.TemporaryDirectory() as tmp, session_bus(Path(tmp)):
        runtime = Path(tmp)
        (runtime / "Check.qml").write_text(QML)
        cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--ro-bind", root / "usr", "/usr",
               "--symlink", "usr/lib", "/lib",
               "--ro-bind", log.parent / "qemu11", "/qemu", "--dev", "/dev", "--proc", "/proc",
               "--tmpfs", "/tmp", "--clearenv", "--setenv", "HOME", "/tmp",
               "--setenv", "MARATHON_STARTUP_TIMING", "1",
               "--setenv", "QT_QPA_PLATFORM", "offscreen", "--setenv", "QT_QUICK_BACKEND", "software",
               "--bind", runtime, "/run/user/1000", "--setenv", "XDG_RUNTIME_DIR", "/run/user/1000",
               "/qemu", "-L", "/"]
        result = subprocess.run(cmd + ["/usr/lib/qt6/bin/qmlscene", "/run/user/1000/Check.qml"],
                                capture_output=True, timeout=40, check=True)
        if b"qml: QT_OK" not in result.stderr + result.stdout:
            raise ValueError(result.stderr)
        ready = runtime / "marathon-shell-ready"
        if ready.exists():
            raise ValueError("stale ready marker")
        with log.open("wb") as out, subprocess.Popen(cmd + ["/usr/bin/marathon-shell-bin"],
                                                     stdout=out, stderr=out) as proc:
            try:
                deadline = time.monotonic() + 60
                while proc.poll() is None and time.monotonic() < deadline:
                    if ready.is_file():
                        time.sleep(2)
                        if proc.poll() is None:
                            print(log.stem, "Qt Quick Controls + shell first frame OK", flush=True)
                            return True
                        break
                    time.sleep(.2)
                raise ValueError(f"shell failed ({proc.poll()}), see {log}")
            finally:
                if proc.poll() is None:
                    proc.kill()


def content(path):
    if path.is_symlink():
        return ("link", os.readlink(path))
    return (path.stat().st_mode, path.read_bytes())


def exercise(work, source, target, logs):
    old, new = [records((p / DB).read_bytes()) for p in (source, target)]
    paths = set()
    delta = []
    for name in NAMES:
        if old[name].keys() != new[name].keys():
            raise ValueError("added or removed files require review")
        changed = []
        for path in old[name]:
            if path == "etc/fonts/conf.d/60-marathon-sail-sans.conf" and old[name][path] == new[name][path]:
                continue
            if not path.startswith("usr/") or ".." in Path(path).parts:
                raise ValueError(path)
            paths.add(path)
            if content(source / path) != content(target / path):
                changed.append(path)
        print(name, len(changed), "changed", flush=True)
        delta.extend(changed)
    print(len(paths), "paths,", sum((target / p).lstat().st_size for p in delta), "bytes", flush=True)

    def install(root):
        for name in delta:
            dst = root / name
            if not dst.parent.resolve().is_relative_to(root) or dst.is_symlink():
                raise ValueError(name)
            shutil.copy2(target / name, dst, follow_symlinks=False)

    def validate(root):
        for name in paths:
            if content(root / name) != content(target / name):
                raise ValueError(name)
        if (root / DB).read_bytes() != (source / DB).read_bytes():
            raise ValueError("payload-only experiment changed apk database")

    subprocess.run(["cp", "-a", "--reflink=auto", source, work / "A"], check=True)
    with Slots(work) as slots:
        slots.init()
        smoke(work / "A", logs / "baseline.log")
        slots.prepare(install, validate)
        active = slots.select()
        if active.name != "B":
            raise ValueError("candidate not selected")
        try:
            smoke(active, logs / "trial.log")
        except Exception:
            if slots.select().name != "A":
                raise RuntimeError("failed candidate did not roll back")
            smoke(work / "A", logs / "failure-rollback.log")
            raise
        # Simulate a restart with no durable approval despite reaching the first frame.
    with Slots(work) as slots:
        active = slots.select()
        if active.name != "A":
            raise ValueError("rollback failed")
        smoke(active, logs / "rollback.log")
        slots.prepare(install, validate)
        active = slots.select()
        slots.confirm(active, lambda p: smoke(p, logs / "confirmed.log"))
    with Slots(work) as slots:
        if slots.select().name != "B":
            raise ValueError("commit lost")
        print("unconfirmed -> A, confirmed -> B", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--probe", choices=["A", "target", "mixed"],
                        help="only smoke-test an existing extracted tree with a private session bus")
    args = parser.parse_args()
    lab = args.fixtures.resolve()
    if hashlib.sha256((lab / "qemu11").read_bytes()).hexdigest() != "28408e50938944c0696effd46f9057820cc1b75ee449ccc7b7350280a2cded4f":
        parser.error("expected the verified static QEMU 11.1.4 fixture")
    if args.probe:
        smoke(lab / args.probe, lab / (args.probe + "-bus.log"))
        raise SystemExit(0)
    with tempfile.TemporaryDirectory(dir=lab) as tmp:
        exercise(Path(tmp), lab / "A", lab / "target", lab)
