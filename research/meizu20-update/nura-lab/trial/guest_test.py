"""Only in disposable KVM guest. Replace hardware discovery with a regular ESP file."""
import os
import sys
from pathlib import Path
import hashlib
import json
import runpy
import zipfile
import subprocess

assert Path('/lab-esp').is_file() and not Path('/lab-esp').is_symlink()
app = '/usr/libexec/meizu20-update.pyz'
sys.path.insert(0,app)
import boottrial as b
import planner
b.device = lambda write=False: open('/lab-esp','r+b' if write else 'rb',buffering=0)
b.running = lambda: Path('/lab-running').exists()
def invoke(*args):
    sys.argv = [app,'--gui',*args]
    runpy.run_path(app,run_name='__main__')
if sys.argv[1]=='stage':
    hashes = planner.archives(Path('/input'))
    token = hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    invoke('--checked',token,'trial-stage','/input')
    assert b.status()[0]=='trial-base'
    invoke('trial-enable')
    assert b.status()[0]=='trial-enabled'
    data = subprocess.check_output(['zstd','-dc'],input=b.ramdisk((b.SLOT/'slot/boot/initramfs').read_bytes(),(b.SLOT/'stamp').read_text()))
    a = data.index(b'trial_mount() {')
    Path('/hook').write_bytes(data[a:data.index(b'# Mount boot partition',a)])
elif sys.argv[1]=='confirm':
    assert b.status()[0]=='trial-running'
    invoke('trial-confirm')
    assert b.status()[0]=='trial-confirmed'
    invoke('trial-revert')
    assert b.status()[0]=='trial-return'
    assert b.file_hash(Path('/lab-esp'))==b.BASE
else:
    assert b.status()[0]=='trial-base'
    invoke('trial-discard')
    assert not b.SLOT.exists()
