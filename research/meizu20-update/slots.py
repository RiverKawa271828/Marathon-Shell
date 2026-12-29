"""Host lab only. Single supervisor, two private trees, shared data outside both."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def fingerprint(root, flush=False):
    """Check all files, including apk database, world, modes and link targets."""
    if not root.is_dir() or root.is_symlink():
        raise ValueError("invalid slot")
    total = hashlib.sha256()
    for p in sorted(root.rglob("*"), reverse=True):
        s = p.lstat()
        if stat.S_ISREG(s.st_mode):
            with p.open("rb") as f:
                payload = hashlib.file_digest(f, "sha256").hexdigest()
        elif stat.S_ISDIR(s.st_mode):
            payload = None
        elif stat.S_ISLNK(s.st_mode):
            payload = os.readlink(p)
        else:
            raise ValueError(p)
        total.update(json.dumps([str(p.relative_to(root)), s.st_mode, s.st_uid,
                                 s.st_gid, payload]).encode() + b"\n")
    if flush:
        # One syncfs for the isolated tree, before publishing its state.
        subprocess.run(["sync", "-f", root], check=True)
    return total.hexdigest()


class Slots:
    def __init__(self, base):
        self.base = base.resolve(strict=True)
        self.state = self.base / "state.json"

    def __enter__(self):
        self.lock = (self.base / "lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.state.exists():
                self.recover()
        except BaseException:
            self.lock.close()
            raise
        return self

    def __exit__(self, *args):
        self.lock.close()

    def save(self, state):
        with tempfile.NamedTemporaryFile(dir=self.base, delete=False) as f:
            f.write(json.dumps(state, sort_keys=True).encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, self.state)
        sync_dir(self.base)

    def init(self):
        if self.state.exists():
            raise ValueError("already initialized")
        self.save(dict(good="A", digest=fingerprint(self.base / "A", True), phase="stable"))

    def read(self):
        s = json.loads(self.state.read_bytes())
        if s["good"] not in ("A", "B") or s["phase"] not in ("stable", "building", "ready", "trying"):
            raise ValueError("invalid slot state")
        return s

    def paths(self, s):
        return self.base / s["good"], self.base / ("B" if s["good"] == "A" else "A")

    def recover(self):
        s = self.read()
        good, candidate = self.paths(s)
        if fingerprint(good) != s["digest"]:
            raise ValueError("known-good tree changed, manual review required")
        if s["phase"] == "ready":
            try:
                if fingerprint(candidate) == s["trial"]:
                    return
            except (ValueError, OSError):
                pass
        if s["phase"] != "stable":
            # Keep the failed tree for inspection. Never execute anything from it.
            self.save(dict(good=s["good"], digest=s["digest"], phase="stable"))

    def prepare(self, install, validate):
        s = self.read()
        if s["phase"] != "stable":
            raise ValueError("trial pending")
        good, candidate = self.paths(s)
        self.save(dict(s, phase="building"))
        if candidate.exists():
            shutil.rmtree(candidate)
        subprocess.run(["cp", "-a", "--reflink=auto", good, candidate], check=True)
        install(candidate)
        validate(candidate)
        if fingerprint(good) != s["digest"]:
            raise ValueError("source changed")
        self.save(dict(s, phase="ready", trial=fingerprint(candidate, True)))

    def select(self):
        self.recover()
        s = self.read()
        good, candidate = self.paths(s)
        if s["phase"] == "ready":
            # Consume the single attempt durably BEFORE handing over control.
            self.save(dict(s, phase="trying"))
            return candidate
        return good

    def confirm(self, active, health):
        s = self.read()
        _, candidate = self.paths(s)
        if (s["phase"] != "trying" or active != candidate or not health(active)
                or fingerprint(active) != s["trial"]):
            raise ValueError("trial not healthy")
        self.save(dict(good=active.name, digest=s["trial"], phase="stable"))
