"""Exercise interrupted upgrade cleanup against isolated directories only."""
import io
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'packaging/packages/meizu20-tools'))
import boottrial as b


def refuse(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError('unsafe removal accepted')


with tempfile.TemporaryDirectory() as td:
    state = Path(td).resolve()
    b.SLOT = state/'trial'
    b.BASE = b.digest(b'original')
    backups = [state/'transaction', state/'toolbox-12345678', state/'history-r64-12345678',
               state/'tmp12345678', state/'kernel-stage-abcdefgh']
    for backup in backups:
        backup.mkdir()
        (backup/'backup').write_text('keep')
    (state/'kernel-stage-43211234').symlink_to(backups[0])
    assert b.interrupted() is None
    work = state/'tmpqhwkkcvk'
    work.mkdir(mode=0o700)
    for sub in ('slot/boot','slot/usr','source','boot','usr','var'):
        (work/sub).mkdir(parents=True)
    (work/'base.img').touch()
    (work/'slot/checks').touch()
    (work/'slot/usr/app').symlink_to(backups[0])
    assert b.interrupted() == work
    assert 'GiB' in b.incomplete_message(work)
    discard = lambda: b.manage('discard-incomplete', None, None, None)
    with patch.object(b,'running',return_value=True):
        refuse(discard)
    with patch.object(b,'running',return_value=False):
        b.SLOT.mkdir()
        refuse(discard)
        b.SLOT.rmdir()
        with patch.object(b,'device',return_value=io.BytesIO(b'bad')):
            refuse(discard)
        assert work.exists()
        with patch.object(b,'device',side_effect=lambda: io.BytesIO(b'original')):
            with patch.object(Path,'read_text',return_value='1 2 3 / '+str(work/'source')+' rw'):
                refuse(discard)
            assert work.exists()
            discard()
            assert not work.exists()
            work = state/'kernel-stage-98765432'
            work.mkdir(mode=0o700)
            (work/'root.ext4').touch()
            assert b.interrupted() == work
            discard()
            assert not work.exists()
            refuse(discard)
    assert all((p/'backup').read_text() == 'keep' for p in backups)
print('PASS: r67 and r68 interrupted staging, active slot, mount, boot and backup guards')
