"""Stream the six archives to check the fixtures are the exact supplied bytes."""
import hashlib
import subprocess as sp
import zipfile
from vm import OLD, NEW

for package in (OLD, NEW):
    for path in package:
        member = path.name + (".zst" if path.suffix == ".ext4" else "")
        archive = path.parent.parent / (member + ".zip")
        with zipfile.ZipFile(archive) as z:
            if z.namelist() != [member]:
                raise ValueError(archive)
        with sp.Popen(["unzip", "-p", archive, member], stdout=sp.PIPE) as reader:
            if member.endswith(".zst"):
                with sp.Popen(["zstd", "-dc"], stdin=reader.stdout, stdout=sp.PIPE) as unpack:
                    digest = hashlib.file_digest(unpack.stdout, "sha256").hexdigest()
                if unpack.returncode:
                    raise ValueError(member)
            else:
                digest = hashlib.file_digest(reader.stdout, "sha256").hexdigest()
        with path.open("rb") as source:
            if reader.returncode or hashlib.file_digest(source, "sha256").hexdigest() != digest:
                raise ValueError(member)
        print(path.name, digest, flush=True)
