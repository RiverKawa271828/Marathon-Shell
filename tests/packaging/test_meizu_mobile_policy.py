import runpy
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

PKG = Path(__file__).resolve().parents[2] / "packaging/packages/device-meizu-meizu20-marathon"


class MobilePolicy(unittest.TestCase):
    def test_missing_sessions(self):
        shell = """
timeout() { shift; "$@"; }
sleep() { :; }
qmicli() {
    case "$3" in
        --uim-get-card-status) printf '%s\\n' "$STATUS" ;;
        *) echo "$3" >>actions ;;
    esac
}
"""
        for primary, secondary, present, target in [
                (1, 2, True, None), (2, 1, True, None), (1, 0, False, None),
                (0, 0, False, 1), (0, 0, "slot2", 2), (0, 0, "empty", None), (0, 0, True, 1), (1, 0, True, 2), (2, 0, True, 1)]:
            def gw(slot):
                return f"slot '{slot}', application '1'" if slot else "session doesn't exist"
            status = f"Primary GW:   {gw(primary)}\nSecondary GW: {gw(secondary)}\n"
            for n in (1, 2):
                slots = {True: (1, 2), False: (1,), "slot2": (2,), "empty": ()}[present]
                state = "present" if n in slots else "absent"
                status += (f"Slot [{n}]:\n Card state: '{state}'\n Application type: 'usim (2)'\n"
                           f" Application ID:\n  A0:00:00:00:0{n}\n")
            with TemporaryDirectory() as root:
                subprocess.run(["sh", "-c", shell + (PKG/"cell-keeper.sh").read_text()],
                               env={"STATUS": status}, cwd=root, check=True, timeout=3)
                actions = Path(root)/"actions"
                if target:
                    role = "secondary" if primary else "primary"
                    self.assertEqual(actions.read_text().strip(),
                                     f"--uim-change-provisioning-session=session-type={role}-gw-provisioning,"
                                     f"activate=yes,slot={target},aid=A00000000{target}")
                else:
                    self.assertFalse(actions.exists())

    def test_hotplug_only_rescues_stale_missing_sim(self):
        ns = runpy.run_path(str(PKG/"meizu-sim-watch"))["recover"].__globals__
        ready = ("Primary GW:   slot '1', application '1'\nSlot [1]:\n"
                 " Card state: 'present'\n Application [1]:\n Application state: 'ready'")
        missing = "modem.generic.state-failed-reason   : sim-missing"
        for card, state, expected in [
                (ready, missing, True), (ready, "registered", False),
                (ready.replace("ready", "pin1-required"), missing, False),
                (ready.replace("slot '1'", "slot '2'"), missing, False),
                ("Card state: 'absent'", missing, False), ("", missing, False)]:
            def read(*args):
                return {"qmicli": card, "mmcli": state, "systemctl": "inactive"}[args[0]]
            runner = Mock()
            with patch.dict(ns, read=read, enabled=lambda: True, subprocess=runner, time=Mock()):
                ns["recover"]()
            restarts = [c.args[0] for c in runner.run.call_args_list if "try-restart" in c.args[0]]
            self.assertEqual(restarts, [["systemctl", "--no-block", "try-restart",
                                         "ModemManager.service", "81voltd.service"]] if expected else [])

    def test_wifi_and_bearer(self):
        ns = runpy.run_path(str(PKG/"meizu-net-standby"))["update"].__globals__
        with TemporaryDirectory() as root, patch.dict(ns, CONFIG=Path(root)/"conf",
                OWNER=Path(root)/"dns", bus=Mock(), set_dns=Mock(), socket=Mock(),
                link=Mock(), device=Mock()):
            ns["socket"].if_nametoindex.return_value = 19
            ns["socket"].if_nameindex.return_value = [(19, "qmapmux0.1")]
            ns["device"].return_value = [100, 4]
            ns["bus"].side_effect = [["802-11-wireless", True], [True, ["dns"]],
                                     [[["/dev"]]], ["qrtr0", 100, 8, "qmapmux0.1"], [], [True]]
            ns["update"]()
            self.assertIn("qmapmux0.1", ns["CONFIG"].read_text())
            ns["set_dns"].assert_called_once_with(19, False)
            ns["device"].return_value = [100, 2]
            ns["bus"].side_effect = [["802-11-wireless", True], []]
            ns["update"]()
            ns["set_dns"].assert_called_with(19, True)
            self.assertFalse(ns["CONFIG"].exists())
            ns["OWNER"].write_text("19 qmapmux0.0")
            ns["set_dns"].reset_mock()
            ns["restore"]()
            ns["set_dns"].assert_not_called()


if __name__ == "__main__":
    unittest.main()
