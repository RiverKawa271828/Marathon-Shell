"""Run against the packaged self-check without probing host hardware."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile


def exercise(script):
    check = runpy.run_path(str(script))['check']
    result = subprocess.run([sys.executable, script, '--iio'], capture_output=True)
    assert result.returncode == 2 and b'--iio' in result.stderr
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        proxy = root/'usr/libexec/iio-sensor-proxy'
        exe = root/'proc/42/exe'
        for path in (root/'usr/share/ringlight/self-check-marathon', proxy, exe):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()

        phy = root/'sys/class/ieee80211/phy2'
        device = root/'sys/devices/platform/soc@0/1c00000.pcie/ieee80211/phy2'
        phy.parent.mkdir(parents=True)
        device.mkdir(parents=True)
        phy.symlink_to(device)

        def run(*args):
            if args[0] == 'iw':
                assert args == ('iw', 'phy', 'phy2', 'wowlan', 'show')
                return wowlan
            return '42' if 'MainPID' in args else ''

        for expected in ('fail', 'pass', 'unknown'):
            wowlan = {'fail': 'WoWLAN is disabled.', 'pass': ' * wake up on magic packet', 'unknown': None}[expected]
            rows = check(root, run)['rows']
            assert [r['status'] for r in rows if r['id'] == 'service.meizu-wowlan'] == [expected]
            assert len(rows) == 58
            assert any(r['id'] == 'service.iio-sensor-proxy' for r in rows)
            assert [r['status'] for r in rows if r['id'] == 'exe'] == [expected]
            exe.unlink(missing_ok=True)
            if expected == 'fail':
                exe.hardlink_to(proxy)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        exercise(Path(sys.argv[1]))
    else:
        exercise(Path(os.environ["MEIZU20_TOOLS_PKG"]) / "usr/bin/meizu20-self-check")
