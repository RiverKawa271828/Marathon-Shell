"""Cancel after reusing a boot slot, then retry with the original FAT."""
from pathlib import Path
import json
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'packaging/packages/meizu20-tools'))
import boottrial as b


class Volume:
    def __init__(self, data):
        self.buf = data
        self.files = {b'SYSA    EFI': 1}

    def read(self, pos):
        return self.buf


def stage(state, original):
    with tempfile.TemporaryDirectory(dir=state) as tmp:
        work = Path(tmp)
        (work/'payload').write_bytes(b'boot')
        next(b.rolling(original, work, 'f'*64))
        (work/'base.img').write_bytes(original)
        (work/'hashes').write_text(json.dumps({'base':b.digest(original)}))
        b.publish_record(work)


def refuse(state, original):
    try:
        stage(state, original)
    except ValueError:
        return
    raise AssertionError('unverified spare accepted')


with tempfile.TemporaryDirectory() as tmp, patch.object(b.os,'sync'), \
        patch.object(b.bootmenu,'Volume',Volume), patch.object(b.bootmenu,'spare',return_value='sysa'), \
        patch.object(b.bootmenu,'render',return_value=b'menu'), patch.object(b,'label',return_value='label'), \
        patch.object(b,'root_uuid',return_value='uuid'), patch.object(b,'running',return_value=True), \
        patch.object(b,'rescue_label',return_value='rescue'), patch.object(b,'ramdisk',return_value=b'init'), \
        patch.object(b,'BOOT',['payload']*3), patch.object(b,'status',return_value=('trial-base','')):
    state = Path(tmp)
    b.LEGACY = state/'trial'
    b.POINTER = state/'current-system'
    active = b.SLOT = state/'system-trial'
    active.mkdir()
    b.point_to(active.name)
    original = b'known spare'
    hashes = json.dumps({'confirmed':b.digest(original)})
    (active/'hashes').write_text(hashes)
    (active/'confirmed.img').write_bytes(original)
    (active/'slot').mkdir()
    (active/'slot/checks').write_text(b.digest(original)+'  sample\n')
    (active/'slot/sample').write_bytes(original)
    (active/'stamp').write_text(b.file_hash(active/'slot/checks'))
    spare = state/'system-sysa'
    refuse(state, original)
    spare.mkdir()
    (spare/'destination').write_text(spare.name)
    (spare/'confirmed.img').write_bytes(original)
    (spare/'hashes').write_text(hashes)
    refuse(state, b'foreign')
    for attempt in range(3):
        stage(state, original)
        assert b.SLOT == spare
        if attempt==0:
            with patch.object(b.tempfile,'mkdtemp',side_effect=OSError('interrupted')):
                try:
                    b.manage('trial-discard',None,None,None)
                except OSError:
                    pass
                else:
                    raise AssertionError('discard should be interrupted')
            b.select_slot()
            assert b.SLOT==spare
            (active/'confirmed.img').write_bytes(b'new generation')
            try:
                b.manage('trial-discard',None,None,None)
            except ValueError:
                pass
            else:
                raise AssertionError('stale previous record')
            (active/'confirmed.img').write_bytes(original)
        b.manage('trial-discard',None,None,None)
        b.select_slot()
        assert b.SLOT == active and not spare.exists()
        refuse(state, b'foreign')
    proof = active/'verified-spare'
    proof.write_text(b.spare_proof('system-sysb',b.digest(original)))
    refuse(state, original)
    proof.unlink()
    refuse(state, original)
    print('PASS: cancel, discard and retry; reject unknown and changed spare files')
