"""Exercise RTC ownership and cpuidle rollback without suspending the host."""
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROBE = Path(__file__).resolve().parents[2] / "packaging/packages/device-meizu-meizu20-marathon/meizu-sleep-probe"


class SleepProbe(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.main = runpy.run_path(str(PROBE))["main"]
        self.cpu = self.root / "sys/devices/system/cpu/cpu0/cpuidle"
        self.rtc = self.root / "sys/class/rtc/rtc0/wakealarm"
        self.deep = self.cpu / "state1/disable"
        for path, data in [(self.cpu / "state0/name", "WFI"), (self.cpu / "state1/name", "C2"),
                           (self.cpu / "state2/name", "C3"), (self.deep, "0"),
                           (self.cpu / "state2/disable", "1"), (self.rtc, ""),
                           (self.rtc.with_name("since_epoch"), "1000"),
                           (self.root / "sys/power/mem_sleep", "[s2idle]")]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data)

    def probe(self, callback, *options):
        with patch.dict(self.main.__globals__, {
                "CPU": self.cpu.parents[1], "RTC": self.rtc,
                "Path": lambda p: self.root / p.lstrip("/"),
                "open": lambda p, mode: (self.root / "lock").open(mode),
                "snapshot": lambda: {}}), patch.object(sys, "argv", ["probe", "30", *options]), \
                patch("os.geteuid", return_value=0), patch("os.sync"), patch("signal.signal"), \
                patch("tempfile.mkdtemp", return_value="/"), \
                patch("subprocess.run", side_effect=callback):
            self.main()

    def test_restore_after_failure(self):
        def fail(cmd, check):
            self.assertEqual(cmd, ["systemctl", "start", "suspend.target"])
            self.assertTrue(check)
            self.assertEqual(self.rtc.read_text(), "1030")
            self.assertEqual(self.deep.read_text(), "1")
            raise subprocess.CalledProcessError(1, cmd)
        with self.assertRaises(subprocess.CalledProcessError):
            self.probe(fail, "--wfi-only")
        self.assertEqual(self.deep.read_text(), "0")
        self.assertEqual((self.cpu / "state2/disable").read_text(), "1")
        self.assertEqual(self.rtc.read_text(), "0")

    def test_foreign_alarm_untouched(self):
        self.rtc.write_text("1050")
        with self.assertRaises(SystemExit):
            self.probe(self.fail, "--wfi-only")
        self.assertEqual(self.rtc.read_text(), "1050")
        self.assertEqual(self.deep.read_text(), "0")

    def test_default_policy_and_replaced_alarm(self):
        def wake(cmd, check):
            self.assertEqual(self.deep.read_text(), "0")
            self.rtc.write_text("1080")
        self.probe(wake)
        self.assertEqual(self.rtc.read_text(), "1080")
        self.assertTrue((self.root / "after.json").exists())


if __name__ == "__main__":
    unittest.main()
