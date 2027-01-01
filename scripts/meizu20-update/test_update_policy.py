"""Read-only policy, archive and publication tests. No devices or root required."""
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile
import zipimport

PKG = Path(__file__).resolve().parents[2]/'packaging/packages/meizu20-tools'
sys.path.insert(0, str(PKG))
import planner as p
import bootmenu
import boottrial as b


class Policy(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_stripped_feeds_require_two_empty_directories(self):
        directory = self.root/p.FEED_DIR
        directory.mkdir(parents=True)
        feeds = {p.FEED_DIR + '/' + name for name in (
            '10-usr-verity.transfer', 'future.transfer', 'waydroid.feature')}
        records = {name: ['postmarketos-duranium', 'Z:Q1BJO5eqrC18ZFstvGDmpW7m5uAeo=']
                   for name in feeds}
        other = p.FEED_DIR + '/marathon-10-system.transfer'
        ordinary = {'usr/bin/missing', p.FEED_DIR + '/unrelated.conf',
                    p.FEED_DIR + '/sub/file.transfer'}
        def check():
            return p.stripped_feeds(self.root, 'image', records, records, feeds | {other} | ordinary)
        with patch.object(p.subprocess, 'run') as run:
            empty = b'/12/040755/0/0/.//\n/2/040755/0/0/..//\n\n'
            run.return_value.stdout = empty
            self.assertEqual(check(), feeds)
            with patch.object(p, 'NURA', True):
                self.assertEqual(check(), set())
            for bad in (b'', empty + b'/3/100644/0/0/test.transfer/1/\n'):
                run.return_value.stdout = bad
                with self.assertRaises(ValueError):
                    check()
            run.return_value.stdout = empty
            link = self.root/other
            link.symlink_to('missing')
            with self.assertRaises(ValueError):
                check()
            link.unlink()
            records[next(iter(feeds))][0] = 'other'
            with self.assertRaises(ValueError):
                check()

    def test_apk_checksum_flag_is_per_package(self):
        db = (b'P:meizu20-tools\n\nP:linux-meizu-meizu20\n\n'
              b'P:device-meizu-meizu20-marathon\nf:S\nF:usr/bin\nR:one\nR:two\n\n'
              b'P:legacy\nF:usr/bin\nR:three')
        files = p.inventory(db)[1]
        for name in ('one', 'two'):
            self.assertIn('f:S', files['usr/bin/' + name])
        self.assertNotIn('f:S', files['usr/bin/three'])

    def test_unrelated_missing_file_is_an_error(self):
        with self.assertRaisesRegex(ValueError, '文件缺失'):
            p.verify_file(self.root/'missing', ['pkg', 'Z:Q1BJO5eqrC18ZFstvGDmpW7m5uAeo='])

    def test_profile_loader_and_desktops(self):
        archive = self.root/'metadata.zip'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('distribution', 'nura')
            z.writestr('resume-protocol', '1')
        env = {'__loader__': zipimport.zipimporter(str(archive))}
        exec((PKG/'planner.py').read_text(),env)
        self.assertEqual(env['RELEASE'],'usr/lib/nura-release')
        with zipfile.ZipFile(archive) as z:
            env['verify_updater'](z)
            with self.assertRaises(ValueError):
                p.verify_updater(z)
        base = 'meizu20-nura-20270101-0123456'
        for ui in p.DESKTOPS:
            (self.root/f'{base}.{ui}.root.ext4.zst.zip').touch()
        for ui in p.DESKTOPS:
            env['desktop'] = lambda: ui
            release = f'NURA_M2381=00000207\nDESKTOP={ui}\n'
            self.assertEqual(env['version'](release),'00000207')
            names = env['archive_members'](self.root)
            self.assertEqual(names,(base+'.mu.img',base+'.esp.img',f'{base}.{ui}.root.ext4.zst'))
            other = next(x for x in p.DESKTOPS if x!=ui)
            for bad in (release.replace(ui,other),release+'DESKTOP=phosh',release.replace('2381','2382')):
                with self.assertRaises(ValueError):
                    env['version'](bad)
            with self.assertRaises(ValueError):
                p.version(release)
            packages = ['device-meizu-meizu20','linux-meizu-meizu20',p.TOOL,ui,'postmarketos-ui-'+ui]
            db = '\n\n'.join('P:'+x for x in packages).encode()
            env['inventory'](db)
            for extra in (other,'device-meizu-meizu20-marathon','postmarketos-ui-'+other):
                with self.assertRaises(ValueError):
                    env['inventory'](db+b'\n\nP:'+extra.encode())
        with self.assertRaises(ValueError):
            p.archive_members(self.root)

    def test_mu_prefix_and_zip_length(self):
        raw = b'ANDROID!fixture'
        with patch.object(p,'MU_SIZE',len(raw)), patch.object(p,'MU_SHA256',hashlib.sha256(raw).hexdigest()), \
                patch.object(p,'CACHE',self.root/'cache'):
            p.verify_mu(io.BytesIO(raw+b'partition padding'))
            for bad in (raw[:-1],raw[:-1]+b'x',raw+b'x'):
                name = 'test.mu.img'
                path = self.root/(name+'.zip')
                with zipfile.ZipFile(path,'w') as z:
                    z.writestr(name,bad)
                with self.assertRaises(ValueError):
                    p.unpack(self.root,{name:hashlib.sha256(path.read_bytes()).hexdigest()},self.root)

    def test_legacy_mu_is_installed_marathon_only(self):
        mu = self.root/'boot_b'
        mu.write_bytes(b'other')
        legacy = '68346448c68dfc0af0e35d09c53813a8da51a3964747c0dc0037409d7e14ea44'
        with patch.object(b,'file_hash',return_value=legacy):
            b.check_installed_mu(mu)
            with patch.object(b,'NURA',True), self.assertRaises(ValueError):
                b.check_installed_mu(mu)
            with self.assertRaises(ValueError):
                p.verify_mu(io.BytesIO(mu.read_bytes()))
        with self.assertRaises(ValueError):
            b.check_installed_mu(mu)

    def test_cold_systemd_transition(self):
        old,new = {'systemd':'V:263-r1'}, {'systemd':'V:263-r2'}
        pkg = 'systemd-263'
        a = [(pkg,'post-upgrade',bytes.fromhex('f3bcd3b0497afb75a74c02600e65535b68d7d66424dc7814c7b1c046e7f1095e')),
             (pkg,'trigger',bytes.fromhex('f2ac1c2d26b4879af3b4264f35e8287a000bcce2d7236c74e8ea9b9b1eae03ef'))]
        c = [(pkg,'trigger',bytes.fromhex('d4dd23eceee98034098cf8b34d28cb239368983bb8fa50d94a441bc57ddce3b6'))]
        self.assertEqual(b.slot_hooks(a,c+[('other',)],old,new),([], [('other',)]))
        with patch.object(b,'NURA',True):
            self.assertEqual(b.slot_hooks(a,c,old,new),(a,c))
        for hooks,version in (([(pkg,'trigger',b'bad')],new),(c,{'systemd':'V:263-r3'})):
            with self.assertRaises(ValueError):
                b.slot_hooks(a,hooks,old,version)

    def test_slot_worker_consent(self):
        import toolbox
        from types import SimpleNamespace
        api = runpy.run_path(str(PKG/'__main__.py'))
        dispatch = api['dispatch_worker']
        cache = self.root/'cache'
        cache.mkdir()
        hashes = {'image':'digest'}
        args = SimpleNamespace(action='check',checked=toolbox.token(hashes),folder=self.root)
        db = self.root/p.DB
        db.parent.mkdir(parents=True)
        db.write_bytes(b'local')
        info = dict(hashes=hashes,files={})
        for name in ('root.ext4','esp.img'):
            (cache/name).write_bytes(b'image')
            info['files'][name] = p.signature(cache/name)
        (cache/'info').write_text(json.dumps(info))
        with patch.object(p,'CACHE',cache), patch.object(toolbox,'installed',return_value=True), \
                patch.object(b,'running',return_value=True), patch.object(b,'status',return_value=('trial-active','')), \
                patch.object(b,'interrupted',return_value=None), patch.object(b.os,'execv') as launch, \
                patch.dict(dispatch.__globals__,archives=lambda *_: hashes), \
                patch.object(p,'inspect_pair'), patch.object(toolbox,'slot_worker',return_value=(b'worker',[])), \
                patch.object(p,'metadata',return_value=(0o644,None)),patch.object(p,'verify_file'):
            dispatch(args,self.root)
            launch.assert_not_called()
            api['approve_worker'](self.root,self.root,hashes)
            launch.assert_not_called()
            dispatch(args,self.root)
            launch.assert_called_once()
            self.assertTrue(launch.call_args.args[1][2].startswith('/proc/self/fd/'))
            args.action='kernel-upgrade'
            with self.assertRaises(ValueError):
                dispatch(args,self.root)
            args.action='check'
            with patch.object(p,'NURA',True):
                dispatch(args,self.root)
            with patch.object(args,'checked','wrong'), self.assertRaises(ValueError):
                dispatch(args,self.root)
            (cache/'worker.pyz').write_bytes(b'tampered')
            with self.assertRaises(ValueError):
                dispatch(args,self.root)
            launch.assert_called_once()
            self.assertEqual(db.read_bytes(),b'local')

    def test_worker_resume_and_install_are_separate(self):
        from types import SimpleNamespace
        import toolbox
        import shutil
        api = runpy.run_path(str(PKG/'__main__.py'))
        dispatch = api['dispatch_worker']
        root = self.root
        db = root/p.DB
        db.parent.mkdir(parents=True)
        db.write_bytes(b'local')
        for ext in ('mu.img','esp.img','root.ext4.zst'):
            (root/('meizu20-duranium-20261230-abcdef0.'+ext+'.zip')).write_bytes(b'fixture')
        cache = root/'cache'
        with patch.object(p,'CACHE',cache), patch.object(p.subprocess,'run'), \
                patch.object(b,'running',return_value=True), patch.object(b,'status',return_value=('trial-active','')), \
                patch.object(b,'interrupted',return_value=None), patch.object(b,'check_candidate') as check, \
                patch.object(p,'inspect_pair',return_value=('1','2',({}, {},set()),({}, {},set()),b'',())), \
                patch.object(shutil,'disk_usage',return_value=SimpleNamespace(free=15*p.GIB)), \
                patch.dict(dispatch.__globals__,STATE=root,MARK=root/'none'), \
                patch.object(sys,'argv',['/'+toolbox.UPDATER]),patch.object(b.os,'execv') as launch:
            hashes = p.archives(root)
            args = SimpleNamespace(action='check',checked=toolbox.token(hashes),folder=root)
            for name in ('root.ext4','esp.img'):
                (root/name).write_bytes(b'fixture')
            p.cache_checked(root,hashes,root)
            info=json.loads((cache/'info').read_text())
            (cache/'worker.pyz').write_bytes(b'worker')
            info['worker']=[api['identity'](db),hashlib.sha256(b'worker').hexdigest(),'check']
            (cache/'info').write_text(json.dumps(info))
            with (cache/'worker.pyz').open('rb') as fd, patch.object(sys,'argv',[f'/proc/self/fd/{fd.fileno()}']):
                dispatch(args,root)
                launch.assert_not_called()
                api['inspect_or_prepare'](root,root,False,args.checked)
                check.assert_called_once()
                self.assertEqual((cache/'worker.pyz').read_bytes(),b'worker')
                with self.assertRaises(ValueError):
                    dispatch(args,root)
            args.action='kernel-upgrade'
            dispatch(args,root)
            launch.assert_called_once()
            with (cache/'worker.pyz').open('rb') as fd, patch.object(sys,'argv',[f'/proc/self/fd/{fd.fileno()}']):
                p.clear_cache()
                with self.assertRaises(ValueError):
                    dispatch(args,root)

    def test_menu(self):
        entry = ('title=main\nkernel=\\EFI\\BOOT\\BOOTAA64.EFI\ninitrd=\\nura\\initramfs.img\n'
                 'cmdline=root=UUID=x init=/usr/lib/systemd/systemd marathon.boot=1 '
                 'marathon.entry=0 dtb=\\nura\\sm8550-meizu-20.dtb')
        bootmenu.arguments(entry,'x',False)
        for bad in (' root=UUID=other',' nura.boot=1',' marathon.entry=2','\ncmdline=',' init=/bin/sh'):
            with self.assertRaises(ValueError):
                bootmenu.arguments(entry+bad,'x',False)

    def test_shared_and_hooks(self):
        root = self.root
        units = root/'etc/systemd/system/multi-user.target.wants'
        units.mkdir(parents=True)
        (root/'shared').write_text(b.shared_digest(root))
        b.check_shared(root,root)
        (units/'devshell.service').symlink_to('/missing')
        with self.assertRaises(ValueError):
            b.check_shared(root)
        (units/'devshell.service').unlink()
        (units/'other.service').symlink_to('/missing')
        with self.assertRaises(ValueError):
            b.check_shared(root,root)
        with patch.object(b,'NURA',True), patch.object(b,'validate_marathon_r48_to_r64') as special:
            with self.assertRaises(ValueError):
                b.validate_slot_hooks(root,None,[],[('new',)],'','')
            special.assert_not_called()

    def test_interrupted_publish(self):
        with patch.object(b,'LEGACY',self.root/'trial'),patch.object(b,'SLOT',self.root/'trial'), \
                patch.object(b,'POINTER',self.root/'current-system'),patch.object(b.os,'sync'):
            work = self.root/'kernel-stage-12345678'
            work.mkdir()
            (work/'destination').write_text('system-sysa')
            with patch.object(b,'point_to',side_effect=OSError('interrupted')), self.assertRaises(OSError):
                b.publish_record(work)
            b.select_slot()
            self.assertEqual(b.SLOT.name,'system-sysa')
            self.assertFalse((b.SLOT/'publishing').exists())
            b.select_slot()
            self.assertEqual(b.POINTER.read_text(),b.SLOT.name)
            (b.SLOT/'distribution').write_text('nura')
            with self.assertRaises(ValueError):
                b.select_slot()

    def test_interrupted_toolbox(self):
        guard = runpy.run_path(str(PKG/'__main__.py'))['toolbox_guard']
        backup = self.root/'toolbox-12345678'
        slot = backup/'files'
        slot.mkdir(parents=True)
        (backup/'previous-system').mkdir()
        marker = self.root/'toolbox-pending'
        marker.write_text(backup.name)
        (slot/'state').write_text('applying-new')
        tx = self.root/'transaction'
        with patch.dict(guard.__globals__,STATE=self.root),patch.object(b.os,'sync'):
            self.assertIn('中断',guard(self.root,tx,'status'))
            with self.assertRaises(ValueError):
                guard(self.root,tx,'check')
            self.assertTrue(marker.exists())
            (slot/'state').write_text('prepared')
            (slot/'plan').write_text(json.dumps({'paths':[]}))
            (slot/'original').write_text('{}')
            guard(self.root,tx,'check')
            self.assertTrue(tx.is_dir())
            self.assertFalse(marker.exists())


if __name__=='__main__':
    unittest.main()
