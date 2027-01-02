"""Check device-specific pre-launch labeling without touching the host's sysfs."""
import os
import runpy
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

DEVICE = Path(__file__).resolve().parents[2] / "packaging/packages/device-meizu-meizu20-marathon"
LAUNCH = DEVICE / "meizu20-deckard-lxc-start"
DPU = "/sys/devices/platform/soc@0/ae00000.display-subsystem/ae01000.display-controller/uevent"


class DeckardLaunch(unittest.TestCase):
    def test_socket_labels(self):
        launch = runpy.run_path(str(LAUNCH))
        with tempfile.TemporaryDirectory() as directory, socket.socket(socket.AF_UNIX) as bridge, \
                socket.socket(socket.AF_UNIX) as system:
            root = Path(directory)
            bridge.bind(str(root / "bridge.sock"))
            system.bind(str(root / "system.sock"))
            (root / "ime.sock").symlink_to("bridge.sock")
            (root / "camera.sock").touch()
            eligible = (root / "bridge.sock").stat().st_ino
            updates = []

            def context(path, attr):
                if isinstance(path, int):
                    return launch["DATA"]
                if os.stat(path).st_ino == eligible:
                    return b"u:object_r:unlabeled:s0"
                return b"u:object_r:other:s0"

            def update(path, attr, value):
                updates.append((os.stat(path).st_ino, attr, value))

            with patch("os.getxattr", side_effect=context), patch("os.setxattr", side_effect=update):
                launch["label_sockets"](directory)
            self.assertEqual(updates, [(eligible, "security.selinux", launch["DATA"] + b"\0")])
            with patch("os.getxattr", return_value=b"other"), patch("os.setxattr") as write:
                launch["label_sockets"](directory)
                write.assert_not_called()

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
