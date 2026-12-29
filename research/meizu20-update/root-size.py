"""Measure clean-image block reuse, with no device access or output image."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def measure(source, target, size):
    zero = bytes(size)
    known = set()
    with source.open("rb") as old:
        while chunk := old.read(size):
            if chunk != zero:
                known.add(hashlib.sha256(chunk).digest())
    counts = dict(zero=0, reuse=0, new=0)
    with tempfile.TemporaryFile() as compressed, target.open("rb") as new:
        with subprocess.Popen(["zstd", "-q", "-3", "-c"], stdin=subprocess.PIPE,
                              stdout=compressed) as proc:
            while chunk := new.read(size):
                if chunk == zero:
                    counts["zero"] += size
                elif hashlib.sha256(chunk).digest() in known:
                    counts["reuse"] += len(chunk)
                else:
                    counts["new"] += len(chunk)
                    proc.stdin.write(chunk)
        if proc.returncode or sum(counts.values()) != target.stat().st_size:
            raise ValueError("incomplete measurement")
        counts["new_zstd3"] = compressed.tell()
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path, nargs=2)
    args = parser.parse_args()
    for p in args.images:
        if not p.is_file():
            parser.error("regular image files only")
        print(p, p.stat().st_size, p.stat().st_blocks * 512, flush=True)
    for size in (65536, 4096):
        print(size, json.dumps(measure(*args.images, size)), flush=True)
