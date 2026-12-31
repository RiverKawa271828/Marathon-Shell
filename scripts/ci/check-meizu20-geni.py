#!/usr/bin/env python3
"""Check the actual ESP DTB, before enabling automatic GENI probe."""
import subprocess
import sys


def check(dtb):
    def get(path, key, *options):
        return subprocess.check_output(["fdtget", *options, dtb, path, key], text=True).strip()

    def children(path):
        return subprocess.check_output(["fdtget", "-l", dtb, path], text=True).split()

    def require(ok, message):
        if not ok:
            raise SystemExit("Meizu 20 DTB: " + message)

    require("meizu,meizu-20" in get("/", "compatible").split(), "wrong machine")
    buses = {
        "888000": ["cs35l45@30", "cs35l45@31"],
        "988000": ["pmic@8", "typec-retimer@1c"],
        "98c000": ["pmic@8"],
        "990000": ["pressure@72"],
        "994000": ["haptics@5a"],
        "a80000": ["nfc@28"],
        "a90000": ["touchscreen@5d"],
    }
    soc = "/soc@0"
    for node in ("geniqup@8c0000/i2c@880000", "geniqup@8c0000/spi@880000", "soundwire@6d30000"):
        require(get(soc + "/" + node, "status") == "disabled", node + " must stay disabled")
    seen = set()
    for parent in children(soc):
        if not parent.startswith("geniqup@"):
            continue
        wrapper = soc + "/" + parent
        for node in children(wrapper):
            if not node.startswith("i2c@"):
                continue
            path = wrapper + "/" + node
            if get(path, "status", "-d", "okay") not in ("okay", "ok"):
                continue
            addr = node.split("@")[1]
            require(addr in buses and addr not in seen, "unexpected engine " + path)
            require(get(wrapper, "status", "-d", "okay") in ("okay", "ok"), wrapper)
            require(get(path, "reg", "-t", "x").split()[:2] == ["0", addr], "bad reg " + path)
            for child in buses[addr]:
                client = path + "/" + child
                require(child in children(path) and get(client, "status", "-d", "okay") in ("okay", "ok"), client)
            seen.add(addr)
    require(seen == buses.keys(), "missing " + str(sorted(buses.keys() - seen)))
    print("Meizu 20 DTB: seven GENI I2C engines, I2C8 and SWR2 disabled")


if __name__ == "__main__":
    check(sys.argv[1])
