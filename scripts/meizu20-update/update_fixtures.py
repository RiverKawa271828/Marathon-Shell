"""Build disposable update bundles for test_local.py."""

import base64
import hashlib
import subprocess
import zipfile


def _bundle(work, image, revision):
    root = work / "root.ext4"
    subprocess.run(["zstd", "-T3", "-1", "-q", root], check=True)
    for suffix in ("root.ext4.zst", "mu.img", "esp.img"):
        name = f"meizu20-duranium-20261229-{revision}.{suffix}"
        src = work / suffix if suffix == "root.ext4.zst" else next(image.parent.glob("*." + suffix))
        with zipfile.ZipFile(work / (name + ".zip"), "w") as archive:
            archive.write(src, name)


def next_build(base, image, read):
    work = base / "synthetic"
    work.mkdir()
    root = work / "root.ext4"
    subprocess.run(["cp", "--reflink=auto", image, root], check=True)
    db = "usr/lib/apk/db/installed"
    app = "usr/share/marathon-apps/gallery/manifest.json"
    old = read(image, app)
    new = old + b"\n"

    def tag(data):
        return b"Z:Q1" + base64.b64encode(hashlib.sha1(data).digest())

    updates = {app: new, db: read(image, db).replace(tag(old), tag(new))}
    for name in (
        "usr/lib/os-release",
        "usr/lib/confexts/duranium-base-config/etc/extension-release.d/extension-release.duranium-base-config",
    ):
        updates[name] = read(image, name).replace(b"26122802", b"26122905")
    for name, data in updates.items():
        (work / "item").write_bytes(data)
        subprocess.run(
            ["debugfs", "-w", "-f", "-", root],
            cwd=work,
            check=True,
            input=f"rm /{name}\nwrite item /{name}\n",
            text=True,
            capture_output=True,
        )
        assert read(root, name) == data
    _bundle(work, image, "abcdef0")
    return work, app, new


def toolbox_build(base, image, read, temp, release="r65"):
    work = base / "toolbox-fixture"
    work.mkdir()
    root = work / "root.ext4"
    subprocess.run(["cp", "--reflink=auto", image, root], check=True)
    tree = work / "tree"
    (tree / "usr/lib/apk/db").mkdir(parents=True)
    (tree / "lib").symlink_to("usr/lib")
    (tree / "etc/apk").mkdir(parents=True)
    names = ["usr/lib/apk/db/" + n for n in ("installed", "scripts.tar.gz", "triggers")]
    for name in names + ["etc/apk/world"]:
        (tree / name).write_bytes(read(image, name))
    (apk,) = (temp / (release + "-build") / "dist").glob("*.apk")
    subprocess.run(
        [
            "unshare",
            "-Ur",
            temp.parents[1] / "pmos_linux/pmos/.pmbootstrap/apk.static",
            "--root",
            tree,
            "--arch",
            "aarch64",
            "--no-network",
            "--allow-untrusted",
            "--no-scripts",
            "add",
            "--no-chown",
            apk,
        ],
        check=True,
    )
    for f in (temp / (release + "-build") / "pkg/usr").rglob("*"):
        if f.is_file():
            names.append(str(f.relative_to(temp / (release + "-build") / "pkg")))
    commands = ["mkdir /usr/libexec"]
    for name in names:
        commands += ["rm /" + name, f"write {name} /{name}"]
    subprocess.run(
        ["debugfs", "-w", "-f", "-", root],
        cwd=tree,
        check=True,
        input="\n".join(commands) + "\n",
        text=True,
        capture_output=True,
    )
    for name in names:
        assert read(root, name) == (tree / name).read_bytes(), name
    _bundle(work, image, "abcde65")
    return work
