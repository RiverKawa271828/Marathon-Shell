"""Replay a locally generated, pinned sample into a throwaway copy, never the phone."""
import argparse
import json
from pathlib import Path
import runpy
import stat
import subprocess
import tempfile
import zipfile

from audit import records
from compare import inventory

HERE = Path(__file__).resolve().parent
delta = runpy.run_path(str(HERE / "file-delta.py"))
qt = runpy.run_path(str(HERE / "qt-trial.py"))
sha = delta["sha"]


def replay(lab, sample, expected):
    old, new = lab / "A", lab / "target"
    dbs = [(r / qt["DB"]).read_bytes() for r in (old, new)]
    tables = list(map(records, dbs))
    ids = list(map(inventory, dbs))
    paths = {path for name in delta["PACKAGES"] for path in tables[0][name]
             if tables[0][name][path] != tables[1][name][path]}
    with tempfile.TemporaryDirectory(dir=lab) as tmp, sample.open("rb") as stream:
        if sha(stream.read()) != expected:
            raise ValueError("sample digest mismatch")
        dest = Path(tmp) / "candidate"
        subprocess.run(["cp", "-a", "--reflink=auto", old, dest], check=True)
        with zipfile.ZipFile(stream) as z:
            m = json.loads(z.read("lab.json"))
            if set(m["files"]) != paths or m["packages"] != {
                    n: [db[n] for db in ids] for n in delta["PACKAGES"]}:
                raise ValueError("wrong package pair or file list")
            for i, direction in enumerate(("forward", "reverse")):
                reference = (new, old)[i]
                for path in sorted(paths):
                    row = m["files"][path]
                    current = delta["payload"](dest, path)
                    if sha(current) != row["sha256"][i]:
                        raise ValueError("local drift: " + path)
                    data = z.read(direction + "/" + path)
                    if sha(data) != row[direction]["sha256"]:
                        raise ValueError("invalid patch")
                    args = ["--patch-from=" + str(dest / path)] if row[direction]["delta"] else []
                    result = delta["zstd"]("-d", *args, data=data)
                    if result != delta["payload"](reference, path):
                        raise ValueError(path)
                    replacement = Path(tmp) / "replacement"
                    replacement.write_bytes(result)
                    replacement.chmod(stat.S_IMODE((reference / path).stat().st_mode))
                    replacement.replace(dest / path)
                for package in delta["PACKAGES"]:
                    for path in tables[0][package]:
                        if path.startswith("usr/") and qt["content"](dest / path) != qt["content"](reference / path):
                            raise ValueError(path)
                if (dest / qt["DB"]).read_bytes() != dbs[0]:
                    raise ValueError("apk database changed")
                qt["smoke"](dest, lab / ("delta-" + direction + ".log"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("sample", type=Path)
    parser.add_argument("digest")
    args = parser.parse_args()
    replay(args.fixtures.resolve(), args.sample, args.digest)
