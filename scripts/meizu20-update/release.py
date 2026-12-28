"""Historical fixture oracle for test_local.py only. Not part of the updater."""
from pathlib import Path
import hashlib
import json
import os
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TEMP = HERE.parents[1] / 'temp'
sys.path.insert(0, str(HERE.parents[1] / 'research/meizu20-update'))
from audit import records
from compare import BOOT, image, run, digest

def describe(path):
    if not os.path.lexists(path):
        return None
    if path.is_symlink():
        return 'link:' + os.readlink(path)
    return digest(path.read_bytes())

def release():
    roots = [TEMP / ('meizu20-duranium-20261228-' + v) for v in ('9b49c07','67926d7')]
    fixtures = [TEMP / 'ota-study/qt-slots' / v for v in ('A','target')]
    boot = {}
    for d, root in zip(roots, fixtures):
        img, = d.glob('*.root.ext4')
        esp, = d.glob('*.esp.img')
        _, bh = image(img, esp)
        if (root / 'usr/lib/apk/db/installed').read_bytes() != run('debugfs','-R','cat /usr/lib/apk/db/installed',img):
            raise ValueError('stale extracted tree')
        if not boot:
            boot = {p:bh[name] for name,p in BOOT.items()}
        elif any(boot[p] != bh[name] for name,p in BOOT.items() if p != 'boot/initramfs'):
            raise ValueError('kernel or DTB mismatch')
    tool = records((fixtures[0]/'usr/lib/apk/db/installed').read_bytes())['meizu20-tools']
    paths = {k for pkg in json.loads((roots[1]/'audit.json').read_text())['packages'].values()
             for k in pkg['file_records']}
    paths.update(('usr/lib/os-release','usr/lib/confexts/duranium-base-config/etc/extension-release.d/extension-release.duranium-base-config',
                  'usr/lib/apk/db/installed','usr/lib/apk/db/scripts.tar.gz'))
    paths.difference_update(tool)
    changes = {}
    for name in sorted(paths):
        before, after = [r / name for r in fixtures]
        one, two = map(describe, (before,after))
        if one == two:
            continue
        mode = stat.S_IMODE(after.lstat().st_mode) if two else None
        changes[name] = [one,two,mode]
    units = 'var/lib/systemd-apk/installed.units'
    a,b = [digest(run('debugfs','-R','cat /'+units,next(d.glob('*.root.ext4')))) for d in roots]
    changes[units] = [a,b,0o644]
    db = (fixtures[0]/'usr/lib/apk/db/installed').read_bytes()
    system = b'\n\n'.join(r for r in db.split(b'\n\n') if b'\nP:meizu20-tools\n' not in r)
    return dict(system=digest(system), boot=boot, files=changes, world=describe(TEMP/'ota-study/live.world'))

if __name__ == '__main__':
    print(json.dumps(release(), sort_keys=True, indent=1))
