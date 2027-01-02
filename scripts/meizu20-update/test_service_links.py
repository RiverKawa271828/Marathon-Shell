"""Check the legacy toolbox preflight and offline service link install/rollback."""
import hashlib
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

packages = Path(__file__).resolve().parents[2] / 'packaging/packages'
sys.path.insert(0, str(packages / 'meizu20-tools'))
import planner
import boottrial

units = 'usr/lib/systemd/system/'
service = 'systemd-growfs-root.service'
name = units + 'multi-user.target.wants/' + service
target = '../' + service


def parse(dest, path=name, files=(units + service,)):
    info = f'Inode: 123   Type: symlink\nFast link dest: "{dest}"\n'.encode()
    return planner.link_target(path, info, files)


class ServiceLinks(unittest.TestCase):
    def test_legacy_toolbox_offer(self):
        device = 'device-meizu-meizu20-marathon'
        apk = (packages / device / 'APKBUILD').read_text()
        deps = apk.split('\ndepends="', 1)[1].split('"', 1)[0].split()
        self.assertIn('meizu20-tools', deps)
        tool = 'P:meizu20-tools\nV:0.2.0-r73'
        records = {planner.TOOL: tool, device: 'D:' + ' '.join(deps)}
        planner.toolbox_compatibility(tool, records, announce=False)
        records[device] = 'D:meizu20-tools>=0.2.0-r72'
        with self.assertRaisesRegex(ValueError, '限定了工具箱版本'):
            planner.toolbox_compatibility(tool, records, announce=False)

    def test_pre_migrated_slot(self):
        device = 'device-meizu-meizu20-marathon'
        actions = ('post-install', 'post-upgrade')
        old = [(device+'-1.0.0', a, bytes.fromhex(
            '923925df14ee23c1663adfe2327dc6db8fda74ef441fe7ee033ab8cf4dd35c25')) for a in actions]
        new = [(device+'-1.0.0', a, hashlib.sha256(
            (packages/device/(device+'.'+a)).read_bytes()).digest()) for a in actions]
        vendor = b'''# List of modules that require firmware, and should not be loaded
# in the initramfs

blacklist ath11k
blacklist btintel
blacklist btqca
blacklist btusb
blacklist ipa
blacklist qcom_q6v5_pas
blacklist venus_core
'''
        with tempfile.TemporaryDirectory() as td, patch.object(boottrial, 'image_read',
                side_effect=lambda _, path: vendor if path.endswith('.conf') else b'unit'):
            root = Path(td)
            policy = root/'etc/modprobe.d/no-firmware.conf'
            policy.parent.mkdir(parents=True)
            policy.write_bytes(b'''# device-meizu-meizu20-marathon: shadow of mkinitfs's no-firmware.conf
# with the qcom_q6v5_pas and ipa entries dropped.
# Everything else stays exactly as mkinitfs shipped it.
blacklist ath11k
blacklist btintel
blacklist btqca
blacklist btusb
blacklist venus_core
''')
            wants = root/'etc/systemd/system/multi-user.target.wants'
            wants.mkdir(parents=True)
            marker = wants/'qbootctl.service'
            marker.symlink_to('/usr/lib/systemd/system/qbootctl.service')

            def check(candidate=new, version="V:1.0.0-r64"):
                boottrial.validate_slot_hooks(root, None, old, candidate, 'V:1.0.0-r48', version)

            check()
            check(old)
            with self.assertRaises(ValueError):
                check(version="V:1.0.0-r65")
            for bad in (new[:1], new + new, new + [('other', 'trigger', b'changed')]):
                with self.assertRaises(ValueError):
                    check(bad)
            for path in (wants/'meizu-grow-rootfs.service', wants/'cell-mm-rescue.service',
                         root/'etc/systemd/system-generators/nm-initrd-generator.sh'):
                path.parent.mkdir(exist_ok=True)
                path.symlink_to('/missing')
                with self.assertRaises(ValueError):
                    check()
                self.assertTrue(path.is_symlink())
                path.unlink()
            marker.unlink()
            with self.assertRaises(ValueError):
                check()
            marker.symlink_to('/usr/lib/systemd/system/qbootctl.service')
            with patch.object(boottrial, 'image_read', return_value=vendor + b'blacklist extra'):
                with self.assertRaises(ValueError):
                    check()
            policy.write_bytes(policy.read_bytes() + b'# local edit')
            with self.assertRaises(ValueError):
                check()
            self.assertTrue(policy.read_bytes().endswith(b'# local edit'))

    def test_scope(self):
        self.assertEqual(parse('libm.so.1', 'usr/lib/libm.so'), 'libm.so.1')
        for dest in ('.', '..', '/etc/passwd', '../../' + service, '../other.service',
                     '../' + service + '/extra', './' + service):
            with self.subTest(dest=dest), self.assertRaises(ValueError):
                parse(dest)
        with self.assertRaises(ValueError):
            parse(target, files=())
        with self.assertRaises(ValueError):
            parse(target, path='usr/bin/' + service)
        with self.assertRaises(ValueError):
            planner.link_target(name, b'not a fast link', ())

    def test_package_directories(self):
        update = runpy.run_path(str(packages / 'meizu20-tools/__main__.py'))
        item = 'usr/share/vulkan/icd.d/freedreno_icd.aarch64.json'
        dirs = ['usr/share/vulkan', 'usr/share/vulkan/icd.d']
        record = 'F:' + dirs[0] + '\nF:' + dirs[1] + '\nM:0:0:755'
        update['FILES'].append(item)
        with tempfile.TemporaryDirectory() as td, patch.object(boottrial, 'progress'), \
                patch.object(update['os'], 'sync'):
            root = Path(td).resolve() / 'root'
            tx = root.parent / 'transaction'
            (root/'usr/share').mkdir(parents=True)
            def inspect(data=record):
                return planner.missing_dirs(root, item, {}, {item: ['pkg', 'Z:Q1']}, {'pkg': data})

            for invalid in ('', 'F:' + dirs[1], record.replace('755', '700')):
                with self.assertRaises(ValueError):
                    inspect(invalid)
            self.assertEqual(sorted(inspect()), dirs)
            self.assertFalse((root/dirs[0]).exists())
            (root/dirs[0]).symlink_to(root)
            with self.assertRaises(ValueError):
                inspect()
            (root/dirs[0]).unlink()
            (tx/'old').mkdir(parents=True)
            staged = tx/'new'/item
            staged.parent.mkdir(parents=True)
            staged.write_text('{}')
            (tx/'plan').write_text(json.dumps(dict(paths=[item], directories=dirs)))
            (tx/'state').write_text('prepared')
            (tx/'original').write_text(json.dumps({item: None}))
            (tx/'updated').write_text(json.dumps({item: update['identity'](staged)}))
            with patch.dict(update['apply'].__globals__, clone_file=unittest.mock.Mock(side_effect=OSError)), \
                    self.assertRaises(OSError):
                update['apply'](root, tx, 'new')
            self.assertFalse((root/dirs[0]).exists())
            self.assertEqual((tx/'state').read_text(), 'prepared')
            update['apply'](root, tx, 'new')
            self.assertEqual((root/item).read_text(), '{}')
            self.assertEqual((root/dirs[1]).stat().st_mode & 0o777, 0o755)
            update['apply'](root, tx, 'old')
            self.assertFalse((root/dirs[0]).exists())
            (root/dirs[0]).mkdir()
            update['apply'](root, tx, 'new')
            other = root/dirs[1]/'other.json'
            other.write_text('keep')
            update['apply'](root, tx, 'old')
            self.assertEqual(other.read_text(), 'keep')
            self.assertFalse((root/item).exists())
            other.unlink()
            update['apply'](root, tx, 'new')
            update['apply'](root, tx, 'old')
            self.assertTrue((root/dirs[1]).is_dir())

    def test_install_then_restore(self):
        update = runpy.run_path(str(packages / 'meizu20-tools/__main__.py'))
        update['FILES'].append(name)
        with tempfile.TemporaryDirectory() as td, patch.object(boottrial, 'progress'), \
                patch.object(update['os'], 'sync'):
            root = Path(td).resolve() / 'root'
            tx = root.parent / 'transaction'
            for base in (root, tx / 'old', tx / 'new'):
                (base / name).parent.mkdir(parents=True)
            (root / units / service).write_text('native unit')
            (tx / 'new' / name).symlink_to(parse(target))
            (tx / 'plan').write_text(json.dumps({'paths': [name]}))
            (tx / 'state').write_text('prepared')
            (tx / 'original').write_text(json.dumps({name: None}))
            (tx / 'updated').write_text(json.dumps({name: 'link:' + target}))
            update['apply'](root, tx, 'new')
            self.assertEqual((root / name).readlink(), Path(target))
            self.assertEqual((root / name).read_text(), 'native unit')
            update['apply'](root, tx, 'old')
            self.assertFalse((root / name).is_symlink())
            self.assertEqual((root / units / service).read_text(), 'native unit')

            self.assertEqual((tx / 'state').read_text(), 'restored')
            with self.assertRaisesRegex(ValueError, '非法方向'):
                update['apply'](root, tx, 'unknown')
            # Fail after publishing a link on a second install. Undo both the
            # file and the transaction state, keeping the retry path intact.
            def fail_after_replace(root, tx, side, name, value):
                update['replace'](root, tx, side, name, value)
                if side == 'new':
                    raise OSError('interrupted')
            with patch.dict(update['apply'].__globals__, replace=fail_after_replace), \
                    self.assertRaisesRegex(OSError, 'interrupted'):
                update['apply'](root, tx, 'new')
            self.assertFalse((root / name).is_symlink())
            self.assertEqual((tx / 'state').read_text(), 'restored')


if __name__ == '__main__':
    unittest.main()
