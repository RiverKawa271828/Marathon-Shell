"""Prepare the shared checkpoint in a new, private directory."""
from pathlib import Path
import tempfile

from vm import LAB, OLD, boot, clone, initrd, prepare


if __name__ == "__main__":
    prepare()
    initrd()
    work = Path(tempfile.mkdtemp(prefix="stage-", dir=LAB))
    print(work, flush=True)
    clone(OLD[0], work / "root.img")
    clone(OLD[1], work / "esp.img")
    boot(work, "stage")
