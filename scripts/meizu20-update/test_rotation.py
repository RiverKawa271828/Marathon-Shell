"""Exercise menu rotation against FAT copies, never block devices."""
from pathlib import Path
import sys, subprocess, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'packaging/packages/meizu20-tools'))
import bootmenu as bm
import boottrial as b

def read(img,name):
    return subprocess.check_output(['mcopy','-i',img,'::/'+name,'-'])

def test(src,clean):
    assert src.is_file() and clean.is_file()
    original = src.read_bytes()
    if len(sys.argv)==4:
        assert sys.argv[3]=='nura'
        bm.PROFILE=b.PROFILE='nura'
        bm.TITLE='Nura'
    kernel,dtb,init = [read(clean,p) for p in ('EFI/BOOT/BOOTAA64.EFI','nura/sm8550-meizu-20.dtb','nura/initramfs.img')]
    original_efi = read(src,'EFI/BOOT/BOOTAA64.EFI')
    import re
    root_id = re.search(r'root=UUID=(\S+)',bm.parse(bm.Volume(original))[1])[1]
    clean_vol = bm.Volume(clean.read_bytes())
    clean_id = re.search(r'root=UUID=(\S+)',bm.parse(clean_vol)[1])[1]
    bm.check_payloads(clean_vol,clean_id,(kernel,dtb,init))
    del clean_vol
    with tempfile.TemporaryDirectory() as td:
        disk = Path(td)/'copy'
        for n in range(5):
            v=bm.Volume(original)
            raw,old,_=bm.parse(v)
            name=bm.spare(v)
            active=b.PROFILE+'.entry=2' in old
            current=f'2612290{n} 7.4-r{210+n}'
            target=f'2612290{n+1} 7.4-r{211+n}'
            menu=bm.render(v,name,current,target,'26122802 7.4-r206',root_id,active)
            payload=b.ramdisk(init,'f'*64,'system-'+name)
            assert (b.PROFILE+'.entry=2').encode() in menu
            assert (b.PROFILE+'.slot='+name).encode() in menu
            images={'base':original,**dict(v.layouts(name,[kernel,dtb,payload],menu))}
            assert b.changed_blocks(images['staged'],images['confirmed'])==[v.publish]
            for phase in ('staged','confirmed'):
                b.check_fat(disk,images[phase])
                assert read(disk,'nura/boot.conf')==(menu if phase=='confirmed' else raw.encode())
                assert read(disk,'EFI/BOOT/BOOTAA64.EFI')==original_efi
                assert read(disk,'nura/'+name+'.img')==payload
            current_cmd=menu.split(b'[0]')[0]
            assert b'ttyMSM' not in current_cmd and b'no_console_suspend' not in current_cmd
            assert current.encode() in menu and target.encode() in menu
            if n in (0,3):
                disk.write_bytes(original)
                with disk.open('r+b',buffering=0) as stream:
                    b.transition(stream,images,'kernel-resume')
                    assert disk.read_bytes()==images['confirmed']
                    b.transition(stream,images,'trial-revert')
                    assert disk.read_bytes()==original
                    # Simulate interruption after a data block but before publishing.
                    off = b.changed_blocks(original,images['staged'])[-1]
                    stream.seek(off)
                    stream.write(images['staged'][off:off+b.BLOCK])
                    b.transition(stream,images,'trial-revert')
                    assert disk.read_bytes()==original
            print('PASS',src.name,n,name,flush=True)
            original=images['confirmed']
            del images,v

test(Path(sys.argv[1]),Path(sys.argv[2]))
