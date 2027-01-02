"""Check device-specific pre-launch labeling without touching the host's sysfs."""
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

DEVICE = Path(__file__).resolve().parents[2] / "packaging/packages/device-meizu-meizu20-marathon"
LAUNCH = DEVICE / "meizu20-deckard-lxc-start"
DPU = "/sys/devices/platform/soc@0/ae00000.display-subsystem/ae01000.display-controller/uevent"


class DeckardLaunch(unittest.TestCase):
    def test_start(self):
        for enabled, path, context, change in [
            (True, DPU, "sysfs", True),
            (True, DPU, "sysfs_gpu", False),
            (True, DPU, "sysfs_graphics", False),
            (True, "/sys/devices/other/uevent", "sysfs", False),
            (False, DPU, "sysfs", False),
        ]:
            with self.subTest(enabled=enabled, path=path, context=context):
                ops = MagicMock()
                ops.path.exists.return_value = enabled
                ops.path.realpath.return_value = path
                ops.getxattr.return_value = f"u:object_r:{context}:s0\0".encode()
                args = ["-P", "/var/lib/deckard/lxc", "-n", "deckard", "--", "/init"]
                node = MagicMock()
                node.return_value.__enter__.return_value.fileno.return_value = 7
                with patch.dict("sys.modules", os=ops), patch("sys.argv", [str(LAUNCH), *args]):
                    exec(compile(LAUNCH.read_bytes(), str(LAUNCH), "exec"),
                         {"__name__": "__main__", "open": node})
                if change:
                    node.assert_called_once_with(DPU, "rb")
                    ops.setxattr.assert_called_once_with(7, "security.selinux", b"u:object_r:sysfs_gpu:s0\0")
                else:
                    ops.setxattr.assert_not_called()
                ops.execv.assert_called_once_with("/usr/bin/lxc-start", ["lxc-start", *args])


if __name__ == "__main__":
    unittest.main()
