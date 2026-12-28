"""Opt-in Mu menu trial on the backed-up m2381 FAT layout only."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import uuid

from planner import (BOOT, DB, RELEASE, TOOL, UNITS, GIB, archives, hooks, image_read,
                     init_contents, inventory, require, unpack, version, toolbox_compatibility,
                     SCRIPTS, TRIGGERS)

# This fingerprint pins the *source ESP layout* used for the directory offsets
# below. Destination release numbers and file hashes are discovered at runtime.
BASE = '34238c7ed8b59f939c00483427ddfe76234b39b00f051d821e0eed75d55dfe2d'
MU = '68346448c68dfc0af0e35d09c53813a8da51a3964747c0dc0037409d7e14ea44'
DEVICE = Path('/dev/disk/by-partlabel/recovery_a')
SLOT = Path('/var/lib/meizu20-local-update/trial')
SIZE = 100 * 1024**2
BLOCK = 4096
DIRECTORY = 1626 * 512
PUBLISH = DIRECTORY // BLOCK * BLOCK
ROOT_ID = '43cf0f82-ba48-43c5-846a-43bdb95d64c9'
ACTIONS = ('trial-check','trial-stage','trial-enable','trial-confirm','trial-revert','trial-discard')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def device(write=False):
    require(Path('/proc/device-tree/model').read_bytes().rstrip(b'\0') == b'Meizu 20 (m2381)', '机型不符')
    require(subprocess.check_output(['findmnt','-no','UUID','/']).decode().strip() == ROOT_ID,
            '根分区与本机救援备份不匹配')
    require(file_hash(Path('/dev/disk/by-partlabel/boot_b')) == MU, 'Mu 固件与备份不符')
    path = DEVICE.resolve(strict=True)
    info = Path('/sys/class/block')/path.name
    require('PARTNAME=recovery_a' in (info/'uevent').read_text().splitlines()
            and int((info/'size').read_text())*512 == SIZE and stat.S_ISBLK(path.stat().st_mode),
            '启动分区身份或容量不符')
    if write:
        battery = Path('/sys/class/power_supply/qcom-battmgr-bat')
        require(int((battery/'capacity').read_text()) >= 60 and
                (battery/'status').read_text().strip() in ('Charging','Full'), '请接通电源并充至 60% 以上')
    fd = os.open(path, (os.O_RDWR if write else os.O_RDONLY) | os.O_EXCL | os.O_NOFOLLOW)
    return os.fdopen(fd, 'r+b' if write else 'rb', buffering=0)


def data_offset(cluster):
    return 1620*512 + (cluster-2)*1024


def layouts(original, kernel, dtb, initrd, target):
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
    result = {'base':original,'staged':bytes(buf)}
    # Swap the menu's cluster and length with an already verified file.
    for label,index in [('enabled',3),('confirmed',4)]:
        a,b = DIRECTORY+96,DIRECTORY+288+32*index
        for off,n in ((20,2),(26,6)):
            x,y = slice(a+off,a+off+n),slice(b+off,b+off+n)
            buf[x],buf[y] = buf[y],buf[x]
        result[label] = bytes(buf)
    return result


def ramdisk(payload, stamp):
    # A missing or mismatched slot must never run the old /usr with new modules.
    hook = b"""
trial_mount() {
    slot=/sysroot/var/lib/meizu20-local-update/trial/slot
    grep -qw 'marathon.entry=2' /proc/cmdline || return 1
    cd "$slot" || return 1
    echo '@STAMP@  checks' | sha256sum -c - >/dev/null || return 1
    sha256sum -c checks >/dev/null || return 1
    cd / || return 1
    mount --bind "$slot/usr" /sysroot/usr || return 1
    mount --bind "$slot/boot" /sysroot/boot || return 1
    mount --bind "$slot/units" /sysroot/var/lib/systemd-apk/installed.units || return 1
}
trial_mount || {
    echo '<3>Marathon trial verification failed' >/dev/kmsg
    sync
    reboot -f
    while :; do sleep 1; done
}
""".replace(b'@STAMP@',stamp.encode())
    raw = subprocess.check_output(['zstd','-dc'], input=payload)
    pos = 0
    while raw[pos:pos+6] == b'070701':
        n = int(raw[pos+94:pos+102],16)
        size = int(raw[pos+54:pos+62],16)
        start = (pos+110+n+3)&~3
        end = (start+size+3)&~3
        if raw[pos+110:pos+109+n] == b'init_2nd.sh':
            body = raw[start:start+size]
            anchor = b'\nresize_filesystem_after_mount /sysroot\n'
            require(body.count(anchor)==1 and b'exec switch_root /sysroot' in body, '不支持此启动脚本')
            body = body.replace(anchor,anchor+hook)
            raw = (raw[:pos+54]+f'{len(body):08x}'.encode()+raw[pos+62:start]+body
                   +b'\0'*(-len(body)%4)+raw[end:])
            result = subprocess.check_output(['zstd','-q','-c'],input=raw)
            before, after = init_contents(payload), init_contents(result)
            require(before.keys()==after.keys() and [k for k in before if before[k]!=after[k]]==[b'init_2nd.sh'],
                    '启动归档重打包失败')
            return result
        pos = end
    raise ValueError('未找到第二阶段启动脚本')


def changed_blocks(a,b):
    require(len(a)==len(b)==SIZE, '启动镜像长度错误')
    return [i for i in range(0,SIZE,BLOCK) if a[i:i+BLOCK]!=b[i:i+BLOCK]]


def write_layout(stream, before, after):
    stream.seek(0)
    require(stream.read(SIZE)==before, '启动分区已变化，停止写入')
    changes = changed_blocks(before,after)
    require(all(i==PUBLISH or i < 1620*512 or i >= data_offset(23608)//BLOCK*BLOCK for i in changes),
            '写入涉及原启动文件')
    # Allocate data first, then the FAT copies, finally publish directory entries.
    # Reverse this order on removal. Both phases preserve old boot payloads.
    def order(i):
        return 2 if i==PUBLISH else 1 if i<1620*512 else 0
    changes.sort(key=order,reverse=digest(after)==BASE)
    last = None
    for offset in changes:
        if order(offset)!=last:
            os.fsync(stream.fileno())
            last = order(offset)
        chunk = after[offset:offset+BLOCK]
        require(os.pwrite(stream.fileno(),chunk,offset)==BLOCK,'启动区短写')
    os.fsync(stream.fileno())
    stream.seek(0)
    require(stream.read(SIZE)==after, '启动分区回读失败，勿重启')


def read_layouts():
    hashes = json.loads((SLOT/'hashes').read_text())
    images = {key:(SLOT/(key+'.img')).read_bytes() for key in ('base','staged','enabled','confirmed')}
    require(hashes['base']==BASE and all(digest(data)==hashes[k] for k,data in images.items()),
            '启动备份或候选文件已损坏')
    return images


def running():
    return 'marathon.entry=2' in Path('/proc/cmdline').read_text().split()


def recoverable(actual, images):
    # Only undo interrupted writes whose complete 4 KiB blocks are known.
    # Never overwrite unrelated firmware changes or guess at torn sectors.
    return len(actual)==SIZE and all(
        any(actual[i:i+BLOCK]==data[i:i+BLOCK] for data in images.values())
        for i in range(0,SIZE,BLOCK))


def status():
    with device() as stream:
        actual = stream.read(SIZE)
        current = digest(actual)
    hashes = json.loads((SLOT/'hashes').read_text())
    state = next((k for k,v in hashes.items() if current==v),'unknown')
    target = (SLOT/'target').read_text()
    if state=='unknown' and recoverable(actual,read_layouts()):
        return 'trial-partial','上次菜单写入中断。请先恢复原启动菜单，暂勿重启。'
    if state=='base' and running():
        return 'trial-return', '旧启动项已恢复。请重启回原系统后再清理。'
    if state=='enabled' and running():
        return 'trial-running', f'正在试用 {target}。请先验证解锁、网络和自检，再设为默认。'
    labels = {'base':'准备完成，尚未启用试启动菜单。', 'staged':'文件已写入，尚未启用菜单。',
              'enabled':'重启时按住音量上，选择 Marathon trial。普通启动仍进原系统。',
              'confirmed':'新版已设为默认，原系统仍保留。',
              'unknown':'启动分区与已知布局不一致，请勿重启或重复操作，保留备份。'}
    return 'trial-'+state, target+' · '+labels[state]


def validate_image(root, image, esp, work):
    with image.open('rb') as f:
        f.seek(1128)
        ident = str(uuid.UUID(bytes=f.read(16))).encode()
    require(b'root=UUID='+ident+b' ' in esp and b'UUID='+ident+b' / ext4' in image_read(image,'etc/fstab'),
            'ESP 与根镜像不配套')
    for name in (DB, RELEASE, SCRIPTS, TRIGGERS, UNITS, *BOOT):
        p = work/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(image_read(image,name))
    current,target = [version((p/RELEASE).read_text()) for p in (root,work)]
    require(target>current,'请选择比当前系统更新的镜像')
    old,_,keep = inventory((root/DB).read_bytes())
    new,files,shipped = inventory((work/DB).read_bytes())
    toolbox_compatibility(old[TOOL],new)
    require(old.keys()<=new.keys() and not keep.intersection(files),'目标缺少本机软件包或文件归属冲突')
    world = [x for x in (root/'etc/apk/world').read_bytes().splitlines()
             if not re.fullmatch(rb'meizu20-tools(?:[<>=~].*)?',x)]
    require(world==image_read(image,'etc/apk/world').splitlines(),'系统安装清单有变化，需要迁移')
    require(hooks(root/SCRIPTS)==hooks(work/SCRIPTS),'存在需要单独迁移的维护脚本')
    kernel,dtb,init = [(work/p).read_bytes() for p in BOOT]
    require(all(data in esp for data in (kernel,dtb,init)) and b'meizu,meizu-20\0' in dtb,
            '目标启动文件不配套')
    config = image_read(image,'boot/config').splitlines()
    require(all(x in config for x in (b'CONFIG_EFI_ARMSTUB_DTB_LOADER=y',b'CONFIG_EXT4_FS=y',
                                      b'CONFIG_RD_ZSTD=y',b'# CONFIG_CMDLINE_FORCE is not set')),
            '候选内核缺少启动支持')
    require(b'init=/usr/lib/systemd/systemd' in esp and b'marathon.boot=1' in esp, '不支持此启动配置')
    early = {k.decode():v[-1] for k,v in init_contents(init).items() if k.endswith(b'.ko.zst')}
    require(early and len(early)<256, '启动模块清单异常')
    for name,expected in early.items():
        require(re.fullmatch(r'usr/lib/modules/[a-zA-Z0-9._+/-]+',name) and '..' not in name.split('/')
                and hashlib.sha256(image_read(image,name)).digest()==expected, '启动模块与磁盘不匹配')
    print(f'{current} → {target} · 新版内核、设备树、启动归档和 {len(early)} 个早期模块配套。',flush=True)
    return target,keep,shipped


def populate(root, source, slot, keep, shipped, preserve):
    slot.mkdir()
    for name in ('usr','boot'):
        require((source/name).is_dir() and not (source/name).is_symlink(), '目标系统目录异常')
        subprocess.run(['cp','-a','--one-file-system',source/name,slot/name],check=True)
    require((slot/'usr/lib/apk/db').resolve()==slot/'usr/lib/apk/db', '数据库路径异常')
    for name in keep | shipped:
        dst = slot/name
        require(name.startswith('usr/') and dst.parent.resolve()==dst.parent and
                dst.is_relative_to(slot/'usr') and '..' not in name.split('/'),'工具箱路径异常')
        dst.unlink(missing_ok=True)
        if name in keep:
            src = root/name
            require(src.is_file() and not src.is_symlink(),'工具箱缺少 '+name)
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(src,dst)
    preserve(root,slot)
    shutil.copy2(source/UNITS,slot/'units')
    critical = [slot/p for p in (*BOOT,RELEASE,DB,'usr/lib/systemd/systemd','usr/libexec/meizu20-update.pyz')]
    modules = list((slot/'usr/lib/modules').rglob('*.ko.zst'))
    require(modules,'目标系统缺少内核模块')
    with (slot/'checks').open('w') as checks:
        for p in critical + sorted(modules):
            name = str(p.relative_to(slot))
            require(p.resolve()==p and re.fullmatch(r'[a-zA-Z0-9._+/-]+',name),'候选校验路径异常')
            checks.write(file_hash(p)+'  '+name+'\n')
    return file_hash(slot/'checks')


def preview(folder, expected, preserve, stage):
    require(not running() and not SLOT.exists(),'请先查询并处理上一次试启动')
    require(shutil.disk_usage(SLOT.parent).free>=12*GIB,'试启动需要至少 12 GiB 可用空间')
    with device() as stream:
        original = stream.read(SIZE)
    require(digest(original)==BASE,'当前启动分区与已备份的测试布局不一致')
    require(all((Path('/')/name).read_bytes() in original for name in BOOT),
            '本机启动文件与救援镜像不匹配')
    hashes = archives(folder)
    token = digest(json.dumps(hashes,sort_keys=True).encode())
    require((not stage and expected is None) or token==expected,'三件套已变化，请重新检查')
    with tempfile.TemporaryDirectory(dir=SLOT.parent) as tmp:
        work = Path(tmp)
        esp = unpack(folder,hashes,work)
        image = work/'root.ext4'
        import toolbox
        if toolbox.offer(Path("/"), image, esp, hashes, stage):
            return
        target,keep,shipped = validate_image(Path('/'),image,esp,work)
        del esp
        kernel,dtb,init = [(work/p).read_bytes() for p in BOOT]
        if not stage:
            # Exercise the same archive parser and capacity limits without publishing.
            layouts(original,kernel,dtb,ramdisk(init,'0'*64),target)
            print('仅预检，未写启动区。准备后还需单独启用菜单。')
            print('CHECKED='+token)
            return
        print('正在准备独立的系统文件和模块…',flush=True)
        src = work/'source'
        src.mkdir()
        before = file_hash(Path('/')/DB)
        subprocess.run(['mount','-t','ext4','-o','loop,ro,noload,nosuid,nodev,noexec',image,src],check=True)
        try:
            stamp = populate(Path('/'),src,work/'slot',keep,shipped,preserve)
        finally:
            subprocess.run(['umount',src],check=True)
        image.unlink()
        require(file_hash(Path('/')/DB)==before,'准备期间本机软件有变化')
        for p in BOOT:
            require((work/'slot'/p).read_bytes()==(work/p).read_bytes(),'启动文件复制失败')
        images = layouts(original,kernel,dtb,ramdisk(init,stamp),target)
        for key,data in images.items():
            path = work/(key+'.img')
            path.write_bytes(data)
            subprocess.run(['fsck.fat','-n',path],check=True,stdout=subprocess.DEVNULL)
        (work/'hashes').write_text(json.dumps({k:digest(v) for k,v in images.items()}))
        (work/'target').write_text(target)
        (work/'source-db').write_text(before)
        (work/'stamp').write_text(stamp)
        os.sync()
        work.rename(SLOT)
        os.sync()


def transition(stream, images, action):
    stream.seek(0)
    actual = stream.read(SIZE)
    phase = next((k for k,v in images.items() if v==actual),None)
    if phase is None and action=='trial-revert' and recoverable(actual,images):
        write_layout(stream,actual,images['base'])
        return
    require(phase,'启动区已变化，请勿重启，请保留备份并检查')
    if action=='trial-enable':
        require(phase in ('base','staged'),'当前无法启用试启动')
        route = ['staged','enabled'] if phase=='base' else ['enabled']
    elif action=='trial-confirm':
        require(phase=='enabled','当前没有待确认的试启动')
        route = ['confirmed']
    else:
        require(action=='trial-revert' and phase!='base','没有可撤回的试启动')
        route = ['staged','base'] if phase!='staged' else ['base']
    for key in route:
        write_layout(stream,actual,images[key])
        actual = images[key]


def manage(action,folder,expected,preserve):
    if action in ('trial-stage','trial-check'):
        preview(folder,expected,preserve,action=='trial-stage')
        return
    require(SLOT.is_dir() and SLOT.resolve()==SLOT,'尚未准备试启动')
    phase,_ = status()
    if action=='trial-discard':
        require(phase=='trial-base' and not running(),'请先恢复旧菜单并重启回原系统')
        shutil.rmtree(SLOT)
        return
    if action=='trial-confirm':
        require(phase=='trial-running' and version(Path('/usr/lib/os-release').read_text())==(SLOT/'target').read_text()
                and all(os.path.samefile(Path('/')/p,SLOT/'slot'/p) for p in ('usr','boot')),
                '只能在已启动的候选系统中确认')
    if action=='trial-enable':
        require(not running() and file_hash(Path('/')/DB)==(SLOT/'source-db').read_text(),'本机软件已变化，请重新准备')
    if action in ('trial-enable','trial-confirm'):
        require(file_hash(SLOT/'slot/checks')==(SLOT/'stamp').read_text(),'候选清单已变化')
        subprocess.run(['sha256sum','-c','checks'],cwd=SLOT/'slot',check=True,stdout=subprocess.DEVNULL)
    images = read_layouts()
    with device(write=True) as stream:
        transition(stream,images,action)
