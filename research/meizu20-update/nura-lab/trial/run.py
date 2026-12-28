"""Isolated r198 -> r206 boot layout and PID 1 mount rehearsal. No device I/O."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from vm import DEPS, LAB, NEW, TEMP, run
from audit import newc

OLD = TEMP/'layer-audit/root'
ESP = TEMP/'mu-dtb-probe/original.img'
BOARD = 'sm8550-meizu-20.dtb'
PATHS = {'EFI/BOOT/BOOTAA64.EFI':'boot/vmlinuz-efi', 'nura/initramfs.img':'boot/initramfs',
         'nura/'+BOARD:'boot/dtbs/qcom/'+BOARD}


def fat(disk,name):
    return run('mcopy','-i',disk,'::/'+name,'-')


def patch_init(payload, hook):
    # Keep every other cpio record intact, including owners and symlinks.
    raw = run('zstd','-dc',input_data=payload)
    original = newc(raw)
    pos = 0
    while pos < len(raw):
        n = int(raw[pos+94:pos+102],16)
        size = int(raw[pos+54:pos+62],16)
        start = (pos+110+n+3)&~3
        end = (start+size+3)&~3
        if raw[pos+110:pos+109+n] == b'init_2nd.sh':
            old = raw[start:start+size]
            anchor = b'\nmount_root_partition\n'
            assert old.count(anchor) == 1
            body = old.replace(anchor,anchor+hook+b'\n')
            run('busybox','sh','-n',input_data=body)
            modified = (raw[:pos+54]+f'{len(body):08x}'.encode()+raw[pos+62:start]
                        +body+b'\0'*(-len(body)%4)+raw[end:])
            after = newc(modified)
            assert after.keys() == original.keys()
            assert [k for k in original if original[k]!=after[k]] == ['init_2nd.sh']
            return run('zstd','-q','-c',input_data=modified)
        pos = end
    raise ValueError('missing init_2nd.sh')


def fixture(work):
    disk = work/'esp.img'
    shutil.copyfile(ESP,disk)
    original = fat(disk,'nura/boot.conf')
    uuid, = re.findall(rb'root=UUID=([0-9a-f-]+)',original)
    assert uuid in (TEMP/'layer-audit/pre-carrier-fstab').read_bytes()
    raw = work/'root'
    slot = raw/'.marathon-trial'
    files = {}
    for i,root in enumerate([raw,slot]):
        for name in ('bin','proc','sys','dev','etc','home','usr/lib'):
            (root/name).mkdir(parents=True,exist_ok=True)
        shutil.copy('/usr/bin/busybox',root/'bin')
        shutil.copy(HERE/'lab-init',root/'lab-init')
        (root/'lab-init').chmod(0o755)
        (root/'etc/machine-id').write_text('lab-identity\n')
        shutil.copy(TEMP/'layer-audit/pre-carrier-fstab',root/'etc/fstab')
        source = TEMP/'ota-study/qt-slots/target' if i else OLD
        shutil.copytree(source/'usr/lib/modules',root/'usr/lib/modules',symlinks=True)
        for path,name in PATHS.items():
            data = run('debugfs','-R','cat /'+name,NEW[0]) if i else (OLD/name).read_bytes()
            if i:
                assert data == fat(NEW[1],path) and data != (raw/name).read_bytes()
            elif path != 'nura/'+BOARD:
                assert data == fat(disk,path)
            (root/name).parent.mkdir(parents=True,exist_ok=True)
            (root/name).write_bytes(data)
        archive = newc(run('zstd','-dc',input_data=(root/'boot/initramfs').read_bytes()))
        modules = {n:m for n,m in archive.items() if n.endswith('.ko.zst')}
        assert modules
        for name,entry in modules.items():
            assert entry['sha256']==hashlib.sha256((root/name).read_bytes()).hexdigest()
        paths = sorted(p for p in root.rglob('*') if p.is_file() and not p.is_symlink())
        files[i] = {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        (root/'.trial-checks').write_text(''.join(f'{v}  {k}\n' for k,v in files[i].items()))
        print('early modules', len(modules), 'all modules',sum(k.endswith('.ko.zst') for k in files[i]),flush=True)
    changed = [k for k in files[0].keys() & files[1].keys() if k.endswith('.ko.zst') and files[0][k]!=files[1][k]]
    print('same-name modules with changed bytes',len(changed))
    assert changed
    (raw/'home/photo').write_text('KEEP\n')
    (slot/'armed').touch()
    run('truncate','-s','512M',work/'root.img')
    run('mkfs.ext4','-q','-U',uuid,'-d',raw,work/'root.img')
    init = patch_init((slot/'boot/initramfs').read_bytes(),(HERE/'select.sh').read_bytes())
    run('mmd','-i',disk,'::/nura/trial')
    trial = {'k.efi':(slot/'boot/vmlinuz-efi').read_bytes(),'init.img':init,
             'board.dtb':(slot/'boot/dtbs/qcom'/BOARD).read_bytes()}
    for key,data in trial.items():
        (work/key).write_bytes(data)
        run('mcopy','-i',disk,work/key,'::/nura/trial/'+key)
        assert fat(disk,'nura/trial/'+key) == data
    assert fat(disk,'nura/boot.conf') == original
    conf = fat(NEW[1],'nura/boot.conf')
    line, = [s for s in conf.splitlines() if s.startswith(b'cmdline=') and b'marathon.entry=0' in s]
    line = re.sub(rb'root=UUID=\S+',b'root=UUID='+uuid,line)
    line = line.replace(b'marathon.entry=0',b'marathon.entry=2').replace(
        b'dtb=\\nura\\sm8550-meizu-20.dtb',b'dtb=\\nura\\trial\\board.dtb')
    # No initramfs must never launch the old userspace under the new kernel.
    line = line.replace(b'init=/usr/lib/systemd/systemd',b'init=/no-init-without-trial-ramdisk')
    assert b'init=/no-init-' in line and b'dtb=\\nura\\trial\\board.dtb' in line
    menu = original+b'\n[2]\ntitle=Lab trial\nkernel=\\nura\\trial\\k.efi\ninitrd=\\nura\\trial\\init.img\n'+line+b'\n'
    (work/'menu').write_bytes(menu)
    run('mcopy','-o','-i',disk,work/'menu','::/nura/boot.conf')
    assert fat(disk,'nura/boot.conf') == menu and b'default=0' in original
    assert len(line) < 1024 and re.findall(rb'^\[([0-9]+)\]$',menu,re.M) == [b'0',b'1',b'2']
    for key,data in trial.items():
        assert fat(disk,'nura/trial/'+key) == data
    for key in list(PATHS)[:2]:
        assert fat(disk,key) == fat(ESP,key)
    run('fsck.fat','-n',disk)
    print('old menu prefix and both boot sets verified',run('mdir','-i',disk,'::/nura/trial').decode().splitlines()[-2])
    rd = work/'rd'
    for name in ('bin','proc','sys','dev','sysroot'):
        (rd/name).mkdir(parents=True)
    shutil.copy('/usr/bin/busybox',rd/'bin')
    for n in ('init','select.sh'):
        shutil.copy(HERE/n,rd/n)
    (rd/'init').chmod(0o755)
    with (work/'rd.cpio').open('wb') as out:
        sp.run(['bash','-o','pipefail','-c','find . -print0 | cpio -o -0 -H newc --owner=0:0 --quiet'],
               cwd=rd,stdout=out,check=True)


def boot(work,drive,options,want):
    kernel, = (DEPS/'boot').glob('vmlinuz-*')
    cmd = [DEPS/'usr/bin/qemu-system-x86_64','-L',DEPS/'usr/share/qemu',
           '-bios',DEPS/'usr/share/seabios/bios-256k.bin','-nodefaults','-no-reboot',
           '-display','none','-serial','stdio','-machine','pc,accel=kvm','-m','512',
           '-kernel',kernel,'-initrd',work/'rd.cpio','-append',
           'console=ttyS0 quiet panic=1 rdinit=/init trial-lab '+options,
           '-drive',f'file={drive},format=raw,if=none,id=root',
           '-device','virtio-blk-pci,drive=root,serial=labtrial']
    log = []
    with sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.STDOUT,
                  env=dict(os.environ,LD_LIBRARY_PATH=str(DEPS/'usr/lib/x86_64-linux-gnu'))) as proc:
        timer = threading.Timer(20,proc.kill)
        timer.start()
        try:
            for line in proc.stdout:
                log.append(line.strip())
                if want=='CUT' and line.strip()==b'CUT':
                    proc.kill()
            rc = proc.wait()
        finally:
            timer.cancel()
    hits = [x for x in log if x in (b'OLD ROOT OK', b'NEW ROOT OK', b'TRIAL BLOCKED', b'CUT')]
    expected = [b'NEW ROOT OK', b'CUT'] if want == 'CUT' else [want.encode()]
    if hits != expected or rc != (-9 if want=='CUT' else 0):
        raise RuntimeError(log[-20:])
    print(options,want,flush=True)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=LAB) as folder:
        work = Path(folder)
        fixture(work)
        for case in ('normal','damage','module','cut'):
            drive = work/(case+'.img')
            run('cp','--reflink=auto','--sparse=always',work/'root.img',drive)
            boot(work,drive,'marathon.entry=2 '+case+'=1',
                 {'normal':'NEW ROOT OK','damage':'TRIAL BLOCKED','module':'TRIAL BLOCKED','cut':'CUT'}[case])
            boot(work,drive,'marathon.entry=0','OLD ROOT OK')
            boot(work,drive,'marathon.entry=2','TRIAL BLOCKED')
            run('e2fsck','-fn',drive)
        print('PASS')
