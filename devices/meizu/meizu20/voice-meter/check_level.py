"""Read aggregate levels from a TX3 development kernel on an idle phone."""
import argparse
from pathlib import Path
import os
import pwd
import runpy
import time


def measure(mode):
    if os.geteuid() or os.uname().release != "7.4.0-tx3":
        raise RuntimeError("Requires root on the TX3 diagnostic build")
    audio = runpy.run_path("/usr/lib/meizu20/meizu-call-audio")
    account = pwd.getpwnam("user")
    route, = Path("/sys/bus/aprbus/devices").glob("*/voice_route")
    mute = route.with_name("voice_mute")
    level = route.with_name("voice_tx_level")

    def check_idle():
        if audio["call_active"]() is not False:
            raise RuntimeError("Modem call active or state unavailable")

    check_idle()
    if route.read_text().strip() != "off" or not level.exists():
        raise RuntimeError("Diagnostic route unavailable or busy")
    saved = {}
    try:
        audio["suspend_media"](account, True)
        time.sleep(1)
        check_idle()
        audio["prepare_mic"](saved, mode)
        route.write_text(f"probe-{mode}\n")
        try:
            time.sleep(0.4)
            for value in (1, 0, 1, 0, 1):
                check_idle()
                mute.write_text(f"{value}\n")
                time.sleep(0.32)
                for _ in range(2):
                    check_idle()
                    row = dict(item.split("=") for item in level.read_text().split())
                    words = int(row["words"])
                    peak = int(row["peak16"]) if words else None
                    print(mode, "mute", value, "words", words, "peak16", peak,
                          "updates", int(row["updates"]), flush=True)
        finally:
            route.write_text("off\n")
    finally:
        try:
            audio["restore_mic"](saved)
        finally:
            audio["suspend_media"](account, False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("earpiece", "speaker"))
    measure(parser.parse_args().mode)
