#!/usr/bin/env python3
"""A device's packages as CI build groups, and each group's input key.

  packages.py matrix 1|2 [DEVICE]   the groups of one wave, as a GitHub matrix
  packages.py groups [DEVICE]       every group's name
  packages.py key GROUP [DEVICE]    GROUP's key: a hash of the git trees it
                                    builds from, its build scripts and its
                                    deps' keys

A group is one runner's work: the build-image.sh stage-3 labels it builds
(MARATHON_ONLY_PACKAGES), in its order. Wave 2 builds against wave 1's
apks. The package store keeps each group's apks under its key, so a group
whose inputs did not change is not built again. DEVICE defaults to
jolla-jp2601 (the store is per device: image.yml passes its device input).
"""
import hashlib
import json
import subprocess
import sys

LIB = "scripts/qemu/lib/"
AP = [LIB + "build-aport-apk.sh"]
PILOT_SRC = [LIB + "build-pilot-apk.sh", "crates", "apps/pilot", "apps/reef", "tools/keel-launcher"]
# What every group builds through, beside its own builder.
COMMON = ["scripts/build-image.sh", LIB + "setup-trees.sh", LIB + "check-host.sh"]

# Device-agnostic groups: every device's image needs these.
GROUPS = {
    "wpewebkit": (["wpewebkit"], AP, [], True),
    "qt6-qtbase": (["qt6-qtbase"], AP, [], True),
    "qt6-qtdeclarative": (["qt6-qtdeclarative"], AP, [], True),
    "keel-silica": (["keel-silica"], [LIB + "build-keel-silica-apk.sh", LIB + "require-clean.sh",
                                      "keel-silica"], [], False),
    "libcamera": (["libcamera"], AP, [], False),
    "libjxl": (["libjxl0.11"], AP, [], False),
    "deckard": (["deckard"], [LIB + "build-deckard-apk.sh", LIB + "require-clean.sh"], [], False),
    "deckard-images": (["deckard-images"], AP, [], False),
    "llm-runtime": (["marathon-llm-runtime"], AP, [], False),
    "shoal-pilotd": (["shoal-pilotd"], PILOT_SRC, [], False),
    "keel-mcp": (["keel-mcp"], PILOT_SRC, [], False),
    "marathon-shell": (["marathon-shell"], None, ["keel-silica", "libcamera", "qt6-qtbase"], False),
    "shipwright-reef": (["shipwright-reef"], PILOT_SRC, ["keel-silica"], False),
    "pacific": (["pacific"], [LIB + "build-pacific-apk.sh", "crates", "apps/pacific",
                              "apps/keel-actions.service.in", "tools/keel-launcher"],
                ["wpewebkit", "libjxl", "keel-silica"], False),
}

# Per-device groups: the SoC kernel, the device packages and the device's
# patched forks. One runner each, same shape as the jolla "small" group.
DEVICE_GROUPS = {
    "jolla-jp2601": {
        "linux-mt6858": (["linux-mt6858"], AP, [], True),
        "libfprint": (["libfprint"], AP, [], False),
        "tensorflow-lite": (["tensorflow-lite"], AP, [], False),
        "modemmanager": (["modemmanager-mtk-ccci"], AP, [], False),
        "marathon-gnssd": (["marathon-gnssd"], PILOT_SRC, [], False),
        "small": ([
            "marathon-base-config", "marathon-plymouth-theme", "marathon-keyboard-words",
            "marathon-llm", "marathon-shipwright-apps", "device-jolla-jp2601", "marathon-carrier",
            "mt6858-platform", "jp2601-connsys-firmware", "jp2601-modem", "umtp-responder",
            "postmarketos-ui-marathon", "device-jolla-jp2601-marathon",
        ], AP + [LIB + f"build-{b}-apk.sh" for b in (
            "marathon-base-config", "marathon-plymouth-theme", "postmarketos-ui-marathon",
            "device-marathon")] + ["tools/devices", "devices"], [], False),
    },
    "meizu-meizu20": {
        "linux-meizu-meizu20": (["linux-meizu-meizu20"], AP, [], True),
        # The Meizu 20's forks and its GPU stack (Marathon's mesa, not
        # the distro's - mixing is the black-EGL failure mode).
        "meizu-forks": ([
            "modemmanager-meizu20", "iio-sensor-proxy-meizu20", "hexagonrpcd-meizu20",
            "tqftpserv-meizu20", "firmware-meizu-meizu20", "mesa",
        ], AP, [], True),
        "meizu-small": ([
            "marathon-base-config", "marathon-plymouth-theme", "marathon-keyboard-words",
            "marathon-llm", "marathon-shipwright-apps", "marathon-mobile-config",
            "umtp-responder", "geoclue", "device-meizu-meizu20",
            "postmarketos-ui-marathon", "device-meizu-meizu20-marathon",
        ], AP + [LIB + f"build-{b}-apk.sh" for b in (
            "marathon-base-config", "marathon-plymouth-theme", "postmarketos-ui-marathon",
            "device-marathon")] + ["tools/devices", "devices"], [], False),
    },
}


def device_groups(device):
    try:
        return {**GROUPS, **DEVICE_GROUPS[device or "jolla-jp2601"]}
    except KeyError:
        known = ", ".join(sorted(DEVICE_GROUPS))
        sys.exit(f"packages.py: no CI groups for {device!r} (known: {known})")


def git_tree(path):
    return subprocess.run(["git", "rev-parse", f"HEAD:{path}"], capture_output=True,
                          text=True, check=True).stdout.strip()


def source_paths(name, groups):
    labels, paths, _, _ = groups[name]
    if paths is None:
        # The shell builds from the whole checkout but packaging/ (its
        # builder among it).
        top = subprocess.run(["git", "ls-tree", "--name-only", "HEAD"], capture_output=True,
                             text=True, check=True).stdout.split()
        paths = [p for p in top if p not in (".github", "packaging")]
    return COMMON + [f"packaging/packages/{label}" for label in labels] + paths


def key(name, groups):
    h = hashlib.sha256(name.encode())
    for path in source_paths(name, groups):
        h.update(f"{path} {git_tree(path)}\n".encode())
    for dep in groups[name][2]:
        h.update(f"dep {dep} {key(dep, groups)}\n".encode())
    return h.hexdigest()[:16]


def main():
    argv = sys.argv[1:]
    cmd = argv[0] if argv else ""
    if cmd == "groups":
        groups = device_groups(argv[1] if len(argv) > 1 else "jolla-jp2601")
        print(" ".join(groups))
    elif cmd == "matrix":
        device = argv[2] if len(argv) > 2 else "jolla-jp2601"
        groups = device_groups(device)
        wave = argv[1]
        include = [{"group": n, "labels": " ".join(g[0]), "deps": " ".join(g[2]), "heavy": g[3]}
                   for n, g in groups.items() if (wave == "2") == bool(g[2])]
        print(json.dumps({"include": include}))
    elif cmd == "key":
        device = argv[2] if len(argv) > 2 else "jolla-jp2601"
        print(key(argv[1], device_groups(device)))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
