"""Exercise production publication code only on a disposable regular file."""
from pathlib import Path
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO/'packaging/packages/meizu20-tools'))
import boottrial as b

if len(sys.argv) == 3:
    original, image = map(Path, sys.argv[1:])
else:
    original, = (REPO/'temp').glob('*9b49c07/*.esp.img')
    image, = (REPO/'temp').glob('*67926d7/*.root.ext4')
kernel, board, init = [b.image_read(image,p) for p in b.BOOT]
patched = b.ramdisk(init, 'f'*64)
images = b.layouts(original.read_bytes(),kernel,board,patched,b.version(b.image_read(image,b.RELEASE).decode()))
assert b.changed_blocks(images['staged'],images['enabled'])==[b.PUBLISH]
assert b.changed_blocks(images['enabled'],images['confirmed'])==[b.PUBLISH]


def read(path):
    return subprocess.check_output(['mcopy','-i',disk,'::/'+path,'-'])


with tempfile.TemporaryDirectory() as tmp:
    disk = Path(tmp)/'test.img'
    for state,data in images.items():
        disk.write_bytes(data)
        subprocess.run(['fsck.fat','-n',disk],check=True)
        menu = read('nura/boot.conf')
        if state=='base':
            initial = menu
            old = {name:read(name) for name in ('EFI/BOOT/BOOTAA64.EFI','nura/initramfs.img','nura/sm8550-meizu-20.dtb')}
        else:
            assert all(read(k)==v for k,v in old.items())
            assert read('nura/trial.efi')==kernel and read('nura/trial.img')==patched and read('nura/trial.dtb')==board
            if state=='confirmed':
                assert menu.startswith(b'default=2\n[2]') and initial[initial.index(b'[0]'):] in menu
            elif state=='enabled':
                assert menu.startswith(initial) and b'marathon.entry=2' in menu
            else:
                assert menu==initial
    disk.write_bytes(images['base'])
    with disk.open('r+b',buffering=0) as stream:
        for op,state in [('trial-enable','enabled'),('trial-confirm','confirmed'),('trial-revert','base')]:
            b.transition(stream,images,op)
            assert disk.read_bytes()==images[state]
        for start in ('base','staged'):
            stream.seek(0)
            stream.write(images[start])
            b.transition(stream,images,'kernel-resume')
            assert disk.read_bytes()==images['confirmed']
            assert read('nura/boot.conf').startswith(b'default=2\n[2]')
            b.transition(stream,images,'trial-revert')
            assert disk.read_bytes()==images['base']
        offsets = b.changed_blocks(images['base'],images['staged'])
        for i in (offsets[0], offsets[len(offsets)//2], b.PUBLISH):
            stream.seek(i)
            stream.write(images['staged'][i:i+b.BLOCK])
            b.transition(stream,images,'trial-revert')
            assert disk.read_bytes()==images['base']
        stream.seek(0)
        stream.write(b'bad')
        for op in ('trial-enable','trial-confirm','trial-revert','kernel-resume'):
            try:
                b.transition(stream,images,op)
            except ValueError:
                continue
            raise AssertionError('foreign data accepted')
        assert disk.read_bytes()[:3]==b'bad'
print('PASS: layout, menu, original payloads, interrupt recovery, foreign-data guard')
