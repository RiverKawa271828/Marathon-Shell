"""Build a non-default path probe from a verified local ESP backup. No device I/O."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import sys
from run import BOARD, PATHS, fat, newc, patch_init, run

ESP = '34238c7ed8b59f939c00483427ddfe76234b39b00f051d821e0eed75d55dfe2d'
BOOT = '68346448c68dfc0af0e35d09c53813a8da51a3964747c0dc0037409d7e14ea44'
MU = 'bb74ea24c636eadce1629f2ed7a3402892481595895be130719b975e7957b8fb'
UUID = b'43cf0f82-ba48-43c5-846a-43bdb95d64c9'
TAG = 'm2381-r206-path-01'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def prepare(base):
    src = base/'rescue/recovery_a.img'
    boot = base/'rescue/boot_b.img'
    for path, size, expected in [(src,104857600,ESP),(boot,100663296,BOOT)]:
        check(path.is_file() and not path.is_symlink() and path.stat().st_size == size
              and digest(path) == expected, 'wrong device backup')
    with boot.open('rb') as f:
        check(hashlib.sha256(f.read(1110016)).hexdigest()==MU,'unverified Mu')
    run('fsck.fat','-n',src)
    original = fat(src,'nura/boot.conf')
    check(re.findall(rb'^\[([0-9]+)\]$',original,re.M)==[b'0',b'1'] and b'default=0\n' in original,'menu')
    cmd, = [s for s in original.splitlines() if s.startswith(b'cmdline=') and b'marathon.entry=0' in s]
    check(b'root=UUID='+UUID+b' ' in cmd,'root UUID')
    target = base/'probe'
    target.mkdir(mode=0o700)
    disk = target/'path-test.esp.img'
    shutil.copyfile(src,disk)
    old = {name:fat(src,name) for name in PATHS}
    kernel, init, board = old.values()
    (target/'k.efi').write_bytes(kernel)
    dtb = target/'board.dtb'
    dtb.write_bytes(board)
    original_tree = run('dtc','-q','-s','-I','dtb','-O','dts',dtb)
    run('fdtput','-t','s',dtb,'/','marathon,probe-id',TAG)
    check(run('fdtget',dtb,'/','marathon,probe-id').decode().strip()==TAG,'DTB marker')
    tree = run('dtc','-q','-s','-I','dtb','-O','dts',dtb)
    check(re.sub(rb'^\s*marathon,probe-id = "[^"]+";\n',b'',tree,flags=re.M)==original_tree,
          'unexpected DTB difference')
    hook = f'echo "<5>marathon-probe: initramfs {TAG}" > /dev/kmsg || :\n'.encode()
    patched = patch_init(init,hook)
    before,after = [newc(run('zstd','-dc',input_data=data)) for data in (init,patched)]
    check(before.keys()==after.keys() and [k for k in before if before[k]!=after[k]]==['init_2nd.sh'],'ramdisk')
    (target/'init.img').write_bytes(patched)
    cmd = cmd.replace(b'marathon.entry=0',b'marathon.entry=2').replace(
        b'dtb=\\nura\\'+BOARD.encode(),b'dtb=\\nura\\probe\\board.dtb')
    check(len(cmd)<1024 and b'dtb=\\nura\\probe\\board.dtb' in cmd,'candidate cmdline')
    menu = original+b'\n[2]\ntitle=Marathon r206 path test\nkernel=\\nura\\probe\\k.efi\ninitrd=\\nura\\probe\\init.img\n'+cmd+b'\n'
    (target/'boot.conf').write_bytes(menu)
    run('mmd','-i',disk,'::/nura/probe')
    for name in ('k.efi','init.img','board.dtb'):
        run('mcopy','-i',disk,target/name,'::/nura/probe/'+name)
    check(fat(disk,'nura/boot.conf')==original,'premature menu change')
    # This exact backup has a single-cluster /nura directory (cluster 5).
    # Reserve a second menu first. Keep both cluster chains allocated.
    run('mcopy','-i',disk,target/'boot.conf','::/nura/other.cfg')
    check(fat(disk,'nura/boot.conf')==original and fat(disk,'nura/other.cfg')==menu,'stage')
    check(b'<5>' in run('mshowfat','-i',disk,'::/nura'),'unexpected layout')
    run('fsck.fat','-n',disk)
    staged = target/'stage.img'
    shutil.copyfile(disk,staged)
    offset = 1626*512
    with disk.open('r+b') as stream:
        stream.seek(offset)
        directory = bytearray(stream.read(512))
        def entry(name):
            pos, = [i for i in range(0,512,32) if directory[i:i+11]==name]
            return pos
        a,b = entry(b'BOOT~1  CON'),entry(b'OTHER   CFG')
        for index,length in [(20,2),(26,6)]:
            left,right = slice(a+index,a+index+length),slice(b+index,b+index+length)
            directory[left],directory[right] = directory[right],directory[left]
        stream.seek(offset)
        stream.write(directory)
    check(fat(disk,'nura/other.cfg')==original,'old menu must remain available')
    stage_bytes = staged.read_bytes()
    final_bytes = disk.read_bytes()
    changes = [i for i in range(0,len(stage_bytes),512) if stage_bytes[i:i+512]!=final_bytes[i:i+512]]
    check(changes==[offset],'menu swap spans sectors')
    check(stage_bytes[:offset]+final_bytes[offset:offset+512]+stage_bytes[offset+512:]==final_bytes,'swap')
    print('stage to probe changes only sector',offset//512)
    for name,data in old.items():
        check(fat(disk,name)==data,'old payload changed')
    for name in ('k.efi','init.img','board.dtb'):
        check(fat(disk,'nura/probe/'+name)==(target/name).read_bytes(),'probe mismatch')
    check(fat(disk,'nura/boot.conf')==menu and digest(src)==ESP and digest(boot)==BOOT,'final readback')
    print(run('fsck.fat','-n',disk).decode())
    print(run('mdir','-i',disk,'::/nura/probe').decode())
    (target/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(target.iterdir())))
    print(digest(disk),disk)


if __name__ == '__main__':
    os.umask(0o077)
    prepare(Path(sys.argv[1]).resolve(strict=True))
