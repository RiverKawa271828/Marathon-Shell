"""Run the actual CLI inside a synthetic root, bind fixtures read-only, never reboot."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
TEMP = HERE.parents[1] / 'temp'
LAB = TEMP/'ota-study/qt-slots'
from release import release
PLAN = release()
FILES = PLAN['files']
DB = 'usr/lib/apk/db/installed'
UNIT = 'var/lib/systemd-apk/installed.units'
OLD, = TEMP.glob('*9b49c07/*.root.ext4')
NEW, = TEMP.glob('*67926d7/*.root.ext4')


def read(img, path):
    return subprocess.check_output(['debugfs','-R','cat /'+path,img],stderr=subprocess.PIPE)


def exercise(base, version, follow=False, self_update=False):
    root = base/version
    for directory in ('etc/systemd/system','etc/apk','var/lib','home','tmp','usr/bin','usr/lib','usr/sbin','input'):
        (root/directory).mkdir(parents=True, exist_ok=True)
    for name in FILES:
        src = LAB/'A'/name
        dst = root/name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if name == UNIT:
            dst.write_bytes(read(OLD,name))
        elif os.path.lexists(src):
            shutil.copy2(src, dst, follow_symlinks=False)
    for name in PLAN['boot']:
        (root/name).parent.mkdir(parents=True, exist_ok=True)
        (root/name).write_bytes(read(OLD,name))
    shutil.copyfile(TEMP/'ota-study/live.world', root/'etc/apk/world')
    hooks = 'usr/lib/apk/db/scripts.tar.gz'
    triggers = 'usr/lib/apk/db/triggers'
    shutil.copyfile(LAB/'A'/triggers, root/triggers)
    if version != 'r60':
        apk, = (TEMP/(version+'-build')/'dist').glob('*.apk')
        (root/'lib').symlink_to('usr/lib')
        subprocess.run(['unshare', '-Ur', TEMP.parents[1]/'pmos_linux/pmos/.pmbootstrap/apk.static',
                        '--root',root,'--arch','aarch64','--no-network','--allow-untrusted',
                        '--no-scripts','add','--no-chown',apk],check=True)
        (root/'lib').unlink()
    before = (root/DB).read_bytes()
    tool = next(r for r in before.split(b'\n\n') if b'\nP:meizu20-tools\n' in r)
    target = read(NEW, DB)
    shipped = next(r for r in target.split(b'\n\n') if b'\nP:meizu20-tools\n' in r)
    kept = {p:p.read_bytes() for p in [root/'usr/bin/ringlight-gui',
            root/'usr/libexec/meizu20-update.pyz'] if p.exists()}
    def toolbox_hooks():
        with tarfile.open(root/hooks) as archive:
            return {m.name:archive.extractfile(m).read() for m in archive if m.name.startswith('meizu20-tools-')}
    original_hooks = toolbox_hooks()
    assert original_hooks
    (root/'home/photo').write_bytes(os.urandom(1024))
    original = (root/'home/photo').read_bytes()
    app = base/'update.pyz'
    binds = [('/usr/lib/x86_64-linux-gnu','/usr/lib/x86_64-linux-gnu'),
             ('/usr/lib/python3.12','/usr/lib/python3.12'),('/usr/bin/python3.12','/usr/bin/python3.12'),
             ('/usr/bin/zstd','/usr/bin/zstd'),('/usr/sbin/debugfs','/usr/sbin/debugfs'),
             ('/usr/bin/busybox','/busybox'),(app,'/update.pyz')]
    for f in TEMP.glob('*67926d7.*.zip'):
        binds.append((f,'/input/'+f.name))
    if self_update:
        from update_fixtures import toolbox_build
        directory = toolbox_build(base,NEW,read,TEMP)
        binds.extend((f,'/bundle/'+f.name) for f in directory.glob('*.zip'))
    if follow:
        from update_fixtures import next_build
        directory,app_path,later = next_build(base,NEW,read)
        binds.extend((f,'/next/'+f.name) for f in directory.glob('*.zip'))
    cmd = ['bwrap','--unshare-all','--as-pid-1','--uid','0','--gid','0','--die-with-parent',
           '--bind', root,'/','--dev','/dev','--proc','/proc','--clearenv','--setenv','PATH','/usr/bin:/usr/sbin',
           '--setenv','INVOCATION_ID','test','--symlink','usr/lib','/lib','--symlink','usr/lib/x86_64-linux-gnu','/lib64']
    for src,dst in binds:
        cmd.extend(['--ro-bind', src, dst])
    def invoke(action, error=False, folder="/input", flags=""):
        path = '/var/lib/meizu20-local-update/update.pyz' if action == 'offline' else '/update.pyz'
        if self_update and action == 'check' and b'V:0.2.0-r65\n' in next(r for r in (root/DB).read_bytes().split(b'\n\n') if b'P:meizu20-tools\n' in r):
            path = '/usr/libexec/meizu20-update.pyz'
        arg = folder if action in ('check','prepare','upgrade','toolbox-update') else ''
        script = f'/usr/bin/python3.12 -IB {path} {flags} {action} {arg}; rc=$?; exit "$rc"'
        proc = subprocess.run(cmd+['/busybox','sh','-c',script],capture_output=True,text=True)
        print(action, proc.returncode, proc.stdout.strip(),proc.stderr[-400:],flush=True)
        if bool(proc.returncode) != error:
            raise RuntimeError(action)
        return proc.stdout
    if self_update:
        result = invoke('check',folder='/bundle')
        assert 'CHECKED=' not in result and 'TOOLBOX=' in result
        token = result.split('TOOLBOX=')[-1].strip()
        assert len(token)==64
        invoke('toolbox-update',True,'/bundle','--gui --checked incorrect')
        invoke('upgrade',True,'/bundle','--gui --checked '+token)
        assert (root/DB).read_bytes()==before and not os.path.lexists(root/'system-update')
        invoke('toolbox-update',False,'/bundle','--gui --checked '+token)
        assert all((root/p.relative_to(TEMP/'r65-build/pkg')).read_bytes()==p.read_bytes()
                   for p in (TEMP/'r65-build/pkg/usr').rglob('*') if p.is_file())
        assert not os.path.lexists(root/'system-update')
        assert (root/'home/photo').read_bytes()==original
        assert b'26122801' in (root/'usr/lib/os-release').read_bytes()
        assert 'CHECKED='+token in invoke('check',folder='/bundle',flags='--gui --checked '+token)
        invoke('toolbox-update',True,'/bundle','--gui --checked '+token)
        print("PASS toolbox extraction, restart preflight, no system scheduling")
        return
    if version == 'r60':
        # This historical target (r61) lacks the resumable update helper.
        invoke('check', error=True)
        assert (root/DB).read_bytes() == before and not os.path.lexists(root/'system-update')
        print('legacy non-resumable toolbox blocked PASS', flush=True)
        return
    probe = root / 'usr/bin/marathon-shell-bin'
    original_shell = probe.read_bytes()
    probe.write_bytes(b'local edit')
    invoke('check', error=True)
    assert probe.read_bytes() == b'local edit'
    probe.write_bytes(original_shell)
    (root/DB).write_bytes(before.replace(b'P:linux-meizu-meizu20\n', b'P:changed-kernel\n'))
    invoke('check', error=True)
    (root/DB).write_bytes(before)
    invoke('check')
    invoke('prepare')
    candidate = root/'var/lib/meizu20-local-update/transaction/new/usr/bin/marathon-shell-bin'
    source = candidate.read_bytes()
    candidate.write_bytes(b'corrupt')
    invoke('install', error=True)
    assert not os.path.lexists(root/'system-update')
    candidate.write_bytes(source)
    invoke('install')
    invoke('cancel')
    assert not os.path.lexists(root/'system-update')
    invoke('install')
    invoke('offline')
    invoke('status')
    assert (root/DB).read_bytes() == target.replace(shipped,tool)
    assert toolbox_hooks() == original_hooks and all(p.read_bytes() == v for p,v in kept.items())
    assert probe.read_bytes() == source
    assert (root/'usr/lib/libarchive.so.13').readlink().name == 'libarchive.so.13.8.12'
    assert not (root/'usr/lib/libarchive.so.13.8.11').exists()
    assert (root/UNIT).read_bytes() == read(NEW,UNIT)
    assert (root/'home/photo').read_bytes() == original
    if follow:
        report = invoke('check',folder='/next')
        token = report.split('CHECKED=')[-1].strip()
        assert len(token) == 64
        invoke('upgrade',True,'/next','--gui --checked incorrect')
        assert not os.path.lexists(root/'system-update')
        invoke('upgrade',False,'/next','--gui --checked '+token)
        invoke('offline')
        assert (root/app_path).read_bytes() == later
        assert '26122905' in (root/'usr/lib/os-release').read_text()
        invoke('rollback')
        invoke('offline')
        assert (root/app_path).read_bytes() == read(NEW,app_path)
        assert '26122802' in (root/'usr/lib/os-release').read_text()
        assert (root/'home/photo').read_bytes() == original
        assert all(p.read_bytes() == v for p,v in kept.items())
        print('multi-version PASS',flush=True)
        return
    invoke('rollback')
    invoke('offline')
    invoke('status')
    assert (root/DB).read_bytes() == before
    assert toolbox_hooks() == original_hooks and all(p.read_bytes() == v for p,v in kept.items())
    assert (root/'home/photo').read_bytes() == original
    assert probe.read_bytes() == original_shell
    assert (root/'usr/lib/libarchive.so.13').readlink().name == 'libarchive.so.13.8.11'
    assert not (root/'usr/lib/libarchive.so.13.8.12').exists()
    print(root.name, 'PASS',flush=True)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=TEMP) as folder:
        base = Path(folder)
        subprocess.run(['python3',HERE/'build.py',base/'update.pyz'],check=True)
        import sys
        if '--toolbox' in sys.argv:
            exercise(base,'r64',self_update=True)
        elif '--next' in sys.argv:
            exercise(base,'r63',True)
        else:
            for version in ('r60','r63','r61'):
                exercise(base,version)
