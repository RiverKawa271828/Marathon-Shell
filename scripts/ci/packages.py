#!/usr/bin/env python3
"""The release devices' packages as CI build groups, and each group's input key.

  packages.py matrix 1|2 DEVICE  DEVICE's groups of one wave, as a GitHub matrix
  packages.py groups DEVICE      the names of DEVICE's groups
  packages.py key GROUP     GROUP's key: a hash of the git trees it builds
                            from, its build scripts and its deps' keys

A group is one runner's work: the build-image.sh stage-3 labels it builds
(MARATHON_ONLY_PACKAGES), in its order. Wave 2 builds against wave 1's
apks. The package store keeps each group's apks under its key, so a group
whose inputs did not change is not built again. A group of ONLY goes into
that device's image alone and builds as it; the rest go into every image
and build as the Jolla's.
"""
import hashlib
import json
import subprocess
import sys

LIB = "scripts/qemu/lib/"
AP = [LIB + "build-aport-apk.sh"]
PILOT_SRC = [LIB + "build-pilot-apk.sh", "crates", "apps/pilot", "apps/reef", "tools/keel-launcher"]

# name: (labels, source paths beside their aports, deps, heavy)
GROUPS = {
    "wpewebkit": (["wpewebkit"], AP, [], True),
    "linux-mt6858": (["linux-mt6858"], AP, [], True),
    "qt6-qtbase": (["qt6-qtbase"], AP, [], True),
    "qt6-qtdeclarative": (["qt6-qtdeclarative"], AP, [], True),
    "keel-silica": (["keel-silica"], [LIB + "build-keel-silica-apk.sh", LIB + "require-clean.sh",
                                      "keel-silica"], [], False),
    "libcamera": (["libcamera"], AP, [], False),
    "libjxl": (["libjxl0.11"], AP, [], False),
    "libfprint": (["libfprint"], AP, [], False),
    "tensorflow-lite": (["tensorflow-lite"], AP, [], False),
    "deckard": (["deckard"], [LIB + "build-deckard-apk.sh", LIB + "require-clean.sh"], [], False),
    "deckard-images": (["deckard-images"], AP, [], False),
    "llm-runtime": (["marathon-llm-runtime"], AP, [], False),
    "modemmanager": (["modemmanager-mtk-ccci"], AP, [], False),
    "shoal-pilotd": (["shoal-pilotd"], PILOT_SRC, [], False),
    "keel-mcp": (["keel-mcp"], PILOT_SRC, [], False),
    "marathon-gnssd": (["marathon-gnssd"], PILOT_SRC, [], False),
    "small": ([
        "marathon-base-config", "marathon-plymouth-theme", "marathon-keyboard-words",
        "marathon-llm", "marathon-shipwright-apps", "device-jolla-jp2601", "marathon-carrier",
        "mt6858-platform", "jp2601-connsys-firmware", "jp2601-modem", "umtp-responder",
        "postmarketos-ui-marathon", "device-jolla-jp2601-marathon",
    ], AP + [LIB + f"build-{b}-apk.sh" for b in (
        "marathon-base-config", "marathon-plymouth-theme", "postmarketos-ui-marathon",
        "device-marathon")] + ["tools/devices", "devices",
                               "packaging/packages/q25-modem/q25-modem-init"], [], False),
    "marathon-shell": (["marathon-shell"], None, ["keel-silica", "libcamera", "qt6-qtbase"], False),
    "shipwright-reef": (["shipwright-reef"], PILOT_SRC, ["keel-silica"], False),
    "pacific": (["pacific"], [LIB + "build-pacific-apk.sh", "crates", "apps/pacific",
                              "apps/keel-actions.service.in", "tools/keel-launcher"],
                ["wpewebkit", "libjxl", "keel-silica"], False),
    "linux-zinwa-q25": (["linux-zinwa-q25"], AP, [], True),
    "mesa": (["mesa"], AP, [], True),
    "q25": ([
        "device-zinwa-q25", "q25-connsys-firmware", "q25-gnss-firmware", "q25-gpu-render",
        "q25-modem", "upower-q25", "mt6789-platform", "device-zinwa-q25-marathon",
    ], AP + [LIB + "build-device-marathon-apk.sh", "tools/devices", "devices"], [], False),
    "linux-meizu-meizu20": (["linux-meizu-meizu20"], AP, [], True),
    # The Meizu 20's forks (mesa is Alpine's stock on this freedreno
    # device; the fork's panfrost patch is Q25-only).
    "meizu-forks": ([
        "modemmanager-meizu20", "iio-sensor-proxy-meizu20", "hexagonrpcd-meizu20",
        "tqftpserv-meizu20", "firmware-meizu-meizu20",
    ], AP, [], True),
    "meizu-small": ([
        "marathon-base-config", "marathon-plymouth-theme", "marathon-keyboard-words",
        "marathon-llm", "marathon-shipwright-apps", "marathon-mobile-config",
        "umtp-responder", "geoclue", "device-meizu-meizu20",
        "postmarketos-ui-marathon", "device-meizu-meizu20-marathon",
    ], AP + [LIB + f"build-{b}-apk.sh" for b in (
        "marathon-base-config", "marathon-plymouth-theme", "postmarketos-ui-marathon",
        "device-marathon")] + ["tools/devices", "devices"], [], False),
}
JOLLA, Q25, MEIZU = "jolla-jp2601", "zinwa-q25", "meizu-meizu20"
ONLY = {"linux-mt6858": JOLLA, "libfprint": JOLLA, "tensorflow-lite": JOLLA, "small": JOLLA,
        "linux-zinwa-q25": Q25, "mesa": Q25, "q25": Q25,
        "linux-meizu-meizu20": MEIZU, "meizu-forks": MEIZU, "meizu-small": MEIZU}
# What every group builds through, beside its own builder.
COMMON = ["scripts/build-image.sh", LIB + "setup-trees.sh", LIB + "check-host.sh",
          LIB + "check-build-storage.sh"]
# The Shell release builder stores the runtime APKs. abuild puts README.md
# and docs/ in the -doc subpackage, which that builder does not copy out.
# Tests are disabled, and device profiles are built by the device groups.
SHELL_NON_INPUTS = {".github", "packaging", "scripts", "README.md", "docs",
                    "tests", "devices", "socs"}


def groups_for(device):
    # These are shared by the two MediaTek devices. Meizu has its own modem aport.
    mediatek = {"modemmanager", "marathon-gnssd"}
    return [name for name in GROUPS if ONLY.get(name, device) == device
            and (device != MEIZU or name not in mediatek)]


def git_tree(path):
    return subprocess.run(["git", "rev-parse", f"HEAD:{path}"], capture_output=True,
                          text=True, check=True).stdout.strip()


def source_paths(name):
    labels, paths, _, _ = GROUPS[name]
    if paths is None:
        # The Shell stages the checkout, but only these scripts and COMMON
        # build its APKs. Image validation, flashing and test scripts do not
        # affect the packaged binaries.
        top = subprocess.run(["git", "ls-tree", "--name-only", "HEAD"], capture_output=True,
                             text=True, check=True).stdout.split()
        paths = [LIB + "build-marathon-shell-apk.sh", "scripts/ci/in-fedora.sh"]
        paths += [p for p in top if p not in SHELL_NON_INPUTS]
    return COMMON + [f"packaging/packages/{label}" for label in labels] + paths


def key(name):
    h = hashlib.sha256(name.encode())
    for path in source_paths(name):
        h.update(f"{path} {git_tree(path)}\n".encode())
    for dep in GROUPS[name][2]:
        h.update(f"dep {dep} {key(dep)}\n".encode())
    return h.hexdigest()[:16]


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "matrix":
        wave, device = sys.argv[2:4]
        groups = groups_for(device)
        include = [{"group": n, "labels": " ".join(g[0]), "deps": " ".join(g[2]), "heavy": g[3],
                    "device": ONLY.get(n, JOLLA)}
                   for n, g in GROUPS.items() if n in groups and (wave == "2") == bool(g[2])]
        print(json.dumps({"include": include}))
    elif cmd == "groups":
        print(" ".join(groups_for(sys.argv[2])))
    elif cmd == "key":
        print(key(sys.argv[2]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
