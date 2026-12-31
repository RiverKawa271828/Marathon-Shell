"""Exercise production publication code only on a disposable regular file."""
from pathlib import Path
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO/'packaging/packages/meizu20-tools'))
import boottrial as b
import re
import struct
from boottrial import BASE, digest, require

# Reproduce the retired, pinned r67 layout for recovery tests only.
DIRECTORY = 1626 * 512
ROOT_ID = '43cf0f82-ba48-43c5-846a-43bdb95d64c9'

def data_offset(cluster):
    return 1620*512 + (cluster-2)*1024


def iter_layouts(original, kernel, dtb, initrd, target):
    require(digest(original)==BASE and re.fullmatch('[0-9]{8}',target), '仅支持已备份的原始启动布局')
    buf = bytearray(original)
    offset = data_offset(8815)
    old = original[offset:offset+610]
    cmd, = [x for x in old.splitlines() if x.startswith(b'cmdline=') and b'marathon.entry=0' in x]
    cmd = cmd.replace(b'marathon.entry=0', b'marathon.entry=2').replace(
        b'dtb=\\nura\\sm8550-meizu-20.dtb',b'dtb=\\nura\\trial.dtb').replace(
        b'init=/usr/lib/systemd/systemd',b'init=/no-init-without-trial-ramdisk')
    require(b'init=/no-init-' in cmd and b'root=UUID='+ROOT_ID.encode() in cmd, '启动参数异常')
    section = (b'[2]\ntitle=Marathon trial '+target.encode()+b'\nkernel=\\nura\\trial.efi\n'
               b'initrd=\\nura\\trial.img\n'+cmd+b'\n')
    trial = old+b'\n'+section
    confirmed = b'default=2\n'+section+b'\n'+old[old.index(b'[0]'):]
    # All original files end at cluster 23604. Do not share a physical
    # write block with the tail of the old DTB.
    first = 23608
    for index,(name,data) in enumerate(((b'TRIAL   EFI',kernel),(b'TRIAL   DTB',dtb),
                                        (b'TRIAL   IMG',initrd),(b'NEXT    CFG',trial),
                                        (b'KEEP    CFG',confirmed))):
        count = (len(data)+1023)//1024
        require(count and first+count <= 101592, '启动分区空间不足')
        start = data_offset(first)
        buf[start:start+len(data)] = data
        for cluster in range(first,first+count):
            link = cluster+1 if cluster+1 < first+count else 0x0fffffff
            for table in (32,826):
                struct.pack_into('<I',buf,table*512+4*cluster,link)
        pos = DIRECTORY+288+32*index
        buf[pos:pos+32] = original[DIRECTORY+96:DIRECTORY+128]
        buf[pos:pos+11] = name
        struct.pack_into('<H',buf,pos+20,first>>16)
        struct.pack_into('<HI',buf,pos+26,first&65535,len(data))
        first += count
    struct.pack_into('<II',buf,512+488,77987-(first-23608),first-1)
    yield 'base', original
    yield 'staged', bytes(buf)
    # Swap the menu's cluster and length with an already verified file.
    for label,index in [('enabled',3),('confirmed',4)]:
        a,b = DIRECTORY+96,DIRECTORY+288+32*index
        for off,n in ((20,2),(26,6)):
            x,y = slice(a+off,a+off+n),slice(b+off,b+off+n)
            buf[x],buf[y] = buf[y],buf[x]
        yield label, bytes(buf)


def layouts(*args):
    return dict(iter_layouts(*args))

if len(sys.argv) == 3:
    original, image = map(Path, sys.argv[1:])
else:
    original, = (REPO/'temp').glob('*9b49c07/*.esp.img')
    image, = (REPO/'temp').glob('*67926d7/*.root.ext4')
if image.suffix == '.img':
    kernel, board, init = [subprocess.check_output(['mcopy','-i',image,'::/'+name,'-'])
                           for name in ('EFI/BOOT/BOOTAA64.EFI','nura/sm8550-meizu-20.dtb','nura/initramfs.img')]
    target = '26123101'
else:
    kernel, board, init = [b.image_read(image,p) for p in b.BOOT]
    target = b.version(b.image_read(image,b.RELEASE).decode())
patched = b.ramdisk(init, 'f'*64)
images = layouts(original.read_bytes(),kernel,board,patched,target)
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
