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
