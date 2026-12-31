"""Offline Meizu 20 updates, including rollback for legacy trial menus."""
import bootmenu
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
ACTIONS = ('discard-incomplete','kernel-upgrade','kernel-resume','trial-check','trial-stage','trial-enable','trial-confirm','trial-revert','trial-discard')


LEGACY = SLOT
POINTER = SLOT.parent/'current-system'


def select_slot():
    global SLOT
    SLOT = LEGACY
    if POINTER.exists():
        name = POINTER.read_text()
        require(re.fullmatch('system-(sysa|sysb|trial)',name), '升级记录异常')
        SLOT = POINTER.parent/name
        require(SLOT.is_dir() and SLOT.resolve()==SLOT, '找不到升级记录')


def mounted(folder):
    return all((folder/'slot'/item).is_dir() and os.path.samefile('/'+item,folder/'slot'/item)
               for item in ('usr','boot'))


def label(root):
    db = (root/DB).read_bytes()
    kernel, = re.findall(rb'^P:linux-meizu-meizu20\nV:([0-9.]+-r[0-9]+)$', db, re.M)
    return version((root/RELEASE).read_text())+' '+kernel.decode()


def root_uuid():
    return str(uuid.UUID(subprocess.check_output(['findmnt','-no','UUID','/']).decode().strip()))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def device(write=False):
    require(Path('/proc/device-tree/model').read_bytes().rstrip(b'\0') == b'Meizu 20 (m2381)', '机型不符')
    require(('root=UUID='+root_uuid()) in Path('/proc/cmdline').read_text().split(), '根分区与启动参数不符')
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


def ramdisk(payload, stamp, folder='trial'):
    require(re.fullmatch('trial|system-(sysa|sysb|trial)', folder), '系统目录异常')
    # A missing or mismatched slot must never run the old /usr with new modules.
    hook = b"""
trial_mount() {
    slot=/sysroot/var/lib/meizu20-local-update/@FOLDER@/slot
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
""".replace(b'@STAMP@',stamp.encode()).replace(b'@FOLDER@',folder.encode())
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


def write_layout(stream, before, after, geometry=None, reverse=False):
    stream.seek(0)
    require(stream.read(SIZE)==before, '启动分区已变化，停止写入')
    changes = changed_blocks(before,after)
    if geometry:
        publish,start = geometry
    else:
        publish,start = PUBLISH,1620*512
        require(all(i==publish or i < start or i >= data_offset(23608)//BLOCK*BLOCK for i in changes),
                '写入涉及原启动文件')
    def order(i):
        return 2 if i==publish else 1 if i<start else 0
    changes.sort(key=order,reverse=reverse or digest(after)==BASE)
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
    keys = ('base','staged','confirmed') if SLOT!=LEGACY else ('base','staged','enabled','confirmed')
    images = {key:(SLOT/(key+'.img')).read_bytes() for key in keys}
    require((SLOT!=LEGACY or hashes['base']==BASE) and all(digest(data)==hashes[k] for k,data in images.items()),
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


def interrupted():
    # Called under the updater lock. Never treat a rollback archive or a
    # userspace transaction as scratch space. r67 used unnamed tmp dirs.
    for path in sorted(SLOT.parent.iterdir()):
        if not path.is_dir() or path.is_symlink():
            continue
        if re.fullmatch(r'(kernel-stage-|tmp)[a-z0-9_]{8}', path.name):
            names = {p.name for p in path.iterdir()}
            if names - {'slot','source','boot','usr','var','root.ext4','base.img',
                        'staged.img','enabled.img','confirmed.img','target','source-db','stamp','hashes',
                        'rescue','destination','previous','underlying'}:
                continue
            if path.name.startswith('kernel-stage-'):
                return path
            if ({'slot','source','boot','usr','var'} <= names and
                    (path/'slot/usr').is_dir() and (path/'slot/boot').is_dir()):
                return path
    return None


def incomplete_message(path):
    kib = int(subprocess.check_output(['du','-skx',path]).split()[0])
    return (f'上次升级准备中断，临时文件占用 {kib / 1024**2:.2f} GiB。'
            '删除后可重新检查升级包。原始 ZIP、回退备份和个人数据会保留。')


def discard_interrupted(path):
    require(path == interrupted() and (not running() and not os.path.lexists(SLOT) or
            SLOT.is_dir() and mounted(SLOT) and status()[0]=='trial-active'),
            '升级状态已改变，请重新查询')
    require(path.resolve() == path and path.stat().st_uid == 0 and
            not path.stat().st_mode & 0o077, '临时目录权限异常')
    with device() as stream:
        actual = stream.read(SIZE)
        if SLOT.exists():
            require(digest(actual)==json.loads((SLOT/'hashes').read_text())['confirmed'],'启动分区已变化')
        elif digest(actual)!=BASE:
            bootmenu.parse(bootmenu.Volume(actual))
            require(all((Path('/')/n).read_bytes() in actual for n in BOOT),'启动分区已变化，保留现场，请勿重启')
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        require(not Path(line.split()[4]).is_relative_to(path), '准备目录仍被挂载，请稍后重试')
    # Give a legacy scratch tree a stable, recognizable name before
    # deleting it so an interrupted deletion can be retried.
    if path.name.startswith('tmp'):
        renamed = path.with_name('kernel-stage-' + path.name[3:])
        require(not os.path.lexists(renamed), '清理目录冲突')
        path = path.rename(renamed)
    shutil.rmtree(path)


def status():
    with device() as stream:
        actual = stream.read(SIZE)
        current = digest(actual)
    hashes = json.loads((SLOT/'hashes').read_text())
    state = next((k for k,v in hashes.items() if current==v),'unknown')
    target = (SLOT/'target').read_text()
    if state=='unknown' and recoverable(actual,read_layouts()):
        return 'trial-partial','上次菜单写入中断。请先恢复原启动菜单，暂勿重启。'
    if SLOT!=LEGACY:
        if state=='base' and mounted(SLOT):
            return 'trial-return','已恢复上一版启动菜单，请重启。'
        if state=='confirmed' and mounted(SLOT):
            return 'trial-active','当前系统 '+target+'，可继续升级或回退。'
        if state=='confirmed':
            return 'trial-confirmed','默认启动项已更新为 '+target+'。重启后生效。'
    if state=='confirmed' and running():
        return 'trial-active', '已启动新版系统 ' + target + '，旧系统仍可回退。'
    if state=='base' and running() and SLOT==LEGACY:
        return 'trial-return', '旧启动项已恢复。请重启回原系统后再清理。'
    if state=='enabled' and running():
        return 'trial-running', f'正在试用 {target}。请先验证解锁、网络和自检，再设为默认。'
    labels = {'base':'准备完成，请继续安装或清理暂存文件。', 'staged':'启动文件已写入，请继续安装或恢复原启动菜单。',
              'enabled':'重启时按住音量上，选择 Marathon trial。普通启动仍进原系统。',
              'confirmed':'新版已设为默认，重启进入新系统。原系统仍保留。',
              'unknown':'启动分区与已知布局不一致，请勿重启或重复操作，保留备份。'}
    return 'trial-'+state, target+' · '+labels[state]


def validate_slot_hooks(root, image, previous, candidate, installed, proposed):
    if previous == candidate:
        return
    # r48 -> r64 only. The APN migration is unchanged. Never run APK scripts
    # against shared /etc: the previous slot also needs it on manual fallback.
    def device_hooks(checksum):
        return [('device-meizu-meizu20-marathon-1.0.0', action, bytes.fromhex(checksum))
                for action in ('post-install', 'post-upgrade')]

    require('V:1.0.0-r48' in installed.splitlines() and 'V:1.0.0-r64' in proposed.splitlines(),
            '设备包版本需要单独迁移')
    old = device_hooks('923925df14ee23c1663adfe2327dc6db8fda74ef441fe7ee033ab8cf4dd35c25')
    new = device_hooks('0c77319988e0762b168f697ae80917fa1b9ca5fedfe302efec429a2656f53502')
    require([h for h in previous if h[0] == old[0][0]] == old and
            [h for h in candidate if h[0] == new[0][0]] == new and
            [h for h in previous if h not in old] == [h for h in candidate if h not in new],
            '存在需要单独迁移的维护脚本')
    # The r48 shadow already excludes IPA and PAS for this exact vendor file.
    policy = root/'etc/modprobe.d/no-firmware.conf'
    require(not policy.is_symlink() and policy.is_file() and
            file_hash(policy) == '47196c07a3fa4dabcf6c8affac82b6546a537cc4e90096db46a28beab00dd45d' and
            digest(image_read(image, 'usr/lib/modprobe.d/no-firmware.conf')) ==
            '90023402a4f9657a988abcbfb1e558e65606dc964b815cef5a7f584a986ae22d',
            '共享模块策略需要单独迁移')
    stub = root/'etc/systemd/system-generators/nm-initrd-generator.sh'
    require(not os.path.lexists(stub), '共享网络生成器需要单独迁移')
    units = root/'etc/systemd/system'
    marker = units/'multi-user.target.wants/qbootctl.service'
    require(marker.is_symlink() and os.readlink(marker) == '/usr/lib/systemd/system/qbootctl.service'
            and image_read(image, 'usr/lib/systemd/system/qbootctl.service'),
            '共享启动槽标记需要单独迁移')
    retired = ('devshell qbootctl-meizu meizu-touch meizu-amps meizu-retimer meizu-bind-nfc-haptics '
               'meizu-sndcard-bind meizu-noswr meizu-sensors-ready meizu-sensors-barrier meizu-memsleep '
               'meizu-wowlan meizu-power-config meizu-quiet meizu-grow-rootfs meizu-audio-route '
               'cell-mm-rescue').split()
    for target in ('multi-user', 'sysinit', 'graphical'):
        for unit in retired:
            link = units/(target+'.target.wants')/(unit+'.service')
            require(not os.path.lexists(link), '共享服务需要单独迁移 ' + str(link))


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
    device = 'device-meizu-meizu20-marathon'
    validate_slot_hooks(root, image, hooks(root/SCRIPTS), hooks(work/SCRIPTS), old[device], new[device])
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


def populate(root, source, slot, keep, shipped, preserve, bundled=False):
    slot.mkdir()
    for name in ('usr','boot'):
        require((source/name).is_dir() and not (source/name).is_symlink(), '目标系统目录异常')
        subprocess.run(['cp','-a','--one-file-system',source/name,slot/name],check=True)
    require((slot/'usr/lib/apk/db').resolve()==slot/'usr/lib/apk/db', '数据库路径异常')
    for name in (() if bundled else keep | shipped):
        dst = slot/name
        require(name.startswith('usr/') and dst.parent.resolve()==dst.parent and
                dst.is_relative_to(slot/'usr') and '..' not in name.split('/'),'工具箱路径异常')
        dst.unlink(missing_ok=True)
        if name in keep:
            src = root/name
            require(src.is_file() and not src.is_symlink(),'工具箱缺少 '+name)
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(src,dst)
    if not bundled:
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


def original_boot():
    require(interrupted() is None, '上次准备中断，请先清理未完成的文件')
    require(shutil.disk_usage(SLOT.parent).free>=12*GIB,'内核升级需要至少 12 GiB 可用空间')
    with device() as stream:
        original = stream.read(SIZE)
    vol = bootmenu.Volume(original)
    _,current,_ = bootmenu.parse(vol)
    if running():
        require(mounted(SLOT) and digest(original)==json.loads((SLOT/'hashes').read_text())['confirmed'],
                '当前并非默认系统，请查询升级状态或从默认项启动')
        name = 'trial' if SLOT==LEGACY else SLOT.name.removeprefix('system-')
        require('kernel=\\nura\\'+name+'.efi' in current and 'initrd=\\nura\\'+name+'.img' in current
                and 'dtb=\\nura\\'+name+'.dtb' in current, '当前启动文件与运行系统不匹配')
        verify_slot(SLOT)
    else:
        require(not os.path.lexists(SLOT) and 'kernel=\\EFI\\BOOT\\BOOTAA64.EFI' in current
                and all((Path('/')/item).read_bytes() in original for item in BOOT),
                '本机启动文件与运行系统不匹配，请查询升级状态')
    return original


def verify_slot(folder):
    require(file_hash(folder/'slot/checks')==(folder/'stamp').read_text(),'系统清单已变化')
    subprocess.run(['sha256sum','-c','checks'],cwd=folder/'slot',check=True,stdout=subprocess.DEVNULL)


def rescue_label(work):
    # A nonrecursive bind exposes the underlying system without the active slot.
    if not running():
        return label(Path('/'))
    if (SLOT/'rescue').is_file():
        return (SLOT/'rescue').read_text()
    base = work/'underlying'
    base.mkdir()
    subprocess.run(['mount','--bind','/',base],check=True)
    try:
        return label(base)
    finally:
        subprocess.run(['umount',base],check=True)
        base.rmdir()


def spare_proof(folder, checksum):
    return folder + ' ' + checksum + '\n'


def rolling(original,work,stamp):
    vol = bootmenu.Volume(original)
    name = bootmenu.spare(vol)
    folder = 'system-'+name
    target = label(work)
    rescue = rescue_label(work)
    menu = bootmenu.render(vol,name,label(Path('/')),target,rescue,root_uuid(),running())
    payload = [(work/item).read_bytes() for item in BOOT]
    payload[2] = ramdisk(payload[2],stamp,folder)
    # Only recycle our own unreferenced files. An unrelated directory
    # entry with a matching short name must never be overwritten.
    owner = SLOT.parent/folder
    existing = {k for k in vol.files if k[:8]==name.upper().ljust(8).encode()}
    # Discard removes the new transaction, but the restored ESP still
    # contains the previous generation's unreferenced boot files.
    proof = SLOT/'verified-spare'
    if existing and not os.path.lexists(owner) and proof.is_file():
        require(not proof.is_symlink() and proof.read_text()==spare_proof(folder,digest(original)),
                '备用启动文件已变化')
    elif existing:
        if name=='trial' and not os.path.lexists(owner):
            owner = LEGACY
        require(owner.is_dir() and not mounted(owner) and owner.resolve()==owner,'备用启动文件来源不明')
        known = bootmenu.Volume((owner/'confirmed.img').read_bytes())
        require(digest(known.buf)==json.loads((owner/'hashes').read_text())['confirmed'],
                '备用启动记录校验失败')
        for key in existing:
            if key[8:] in (b'EFI',b'DTB',b'IMG',b'CFG'):
                require(vol.read(vol.files[key])==known.read(known.files[key]),'备用启动文件已变化')
        del known
    (work/'rescue').write_text(rescue)
    (work/'destination').write_text(folder)
    yield 'base',original
    yield from vol.layouts(name,payload,menu)


def check_candidate(root, image, esp, work):
    original = original_boot()
    validate_image(root,image,esp,work)
    for key,data in rolling(original,work,'0'*64):
        check_fat(work/'check.img',data)
        del data
    (work/'check.img').unlink()


def check_fat(path,data):
    with path.open('wb') as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    subprocess.run(['fsck.fat','-n',path],check=True,stdout=subprocess.DEVNULL)


def publish_record(work):
    global SLOT
    dest = SLOT.parent/(work/'destination').read_text()
    require(dest!=SLOT and not mounted(dest),'目标系统仍在使用')
    if os.path.lexists(dest):
        require(dest.is_dir() and dest.resolve()==dest and (dest/'destination').read_text()==dest.name
                and not (dest/'slot').is_mount(), '旧系统目录异常')
        for line in Path('/proc/self/mountinfo').read_text().splitlines():
            require(not Path(line.split()[4]).is_relative_to(dest),'旧系统目录仍在挂载')
        # rolling() checked the old owner's files against this exact ESP.
        # Persist that proof with the *current* system, outside both the
        # recycled directory and the candidate removed on cancellation.
        base = json.loads((work/'hashes').read_text())['base']
        require(base==json.loads((SLOT/'hashes').read_text())['confirmed'],
                '当前系统启动记录已变化')
        proof = SLOT/'verified-spare'
        with tempfile.TemporaryDirectory(dir=SLOT) as tmp:
            pending = Path(tmp)/proof.name
            pending.write_text(spare_proof(dest.name,base))
            pending.replace(proof)
            os.sync()
        shutil.rmtree(dest)
    (work/'previous').write_text(SLOT.name if SLOT.exists() else '')
    work.rename(dest)
    os.sync()
    point_to(dest.name)
    SLOT = dest


def point_to(name):
    if name in ('','trial'):
        POINTER.unlink(missing_ok=True)
    else:
        require(re.fullmatch('system-(sysa|sysb|trial)',name),'升级记录异常')
        tmp = POINTER.with_suffix('.new')
        tmp.write_text(name)
        os.sync()
        tmp.replace(POINTER)
    os.sync()


def progress(stage):
    """The command entry point supplies the persistent action recorder."""


def preview(folder, expected, preserve, stage):
    progress("check")
    original = original_boot()
    hashes = archives(folder,expected)
    token = digest(json.dumps(hashes,sort_keys=True).encode())
    require((not stage and expected is None) or token==expected,'三件套已变化，请重新检查')
    with tempfile.TemporaryDirectory(dir=SLOT.parent, prefix='kernel-stage-' if stage else 'check-') as tmp:
        work = Path(tmp)
        progress("unpack")
        esp = unpack(folder,hashes,work)
        image = work/'root.ext4'
        import toolbox
        bundled = toolbox.revision(inventory(image_read(image,DB))[0][TOOL])[0] >= toolbox.revision(
            inventory((Path('/')/DB).read_bytes())[0][TOOL])[0]
        target,keep,shipped = validate_image(Path('/'),image,esp,work)
        del esp
        if not stage:
            # Exercise the same archive parser and capacity limits without publishing.
            for _,data in rolling(original,work,'0'*64):
                check_fat(work/'check.img',data)
            print('仅预检，未写启动区。准备后还需单独启用菜单。')
            print('CHECKED='+token)
            return
        print('正在准备独立的系统文件和模块…',flush=True)
        progress("stage")
        src = work/'source'
        src.mkdir()
        before = file_hash(Path('/')/DB)
        subprocess.run(['mount','-t','ext4','-o','loop,ro,noload,nosuid,nodev,noexec',image,src],check=True)
        try:
            stamp = populate(Path('/'),src,work/'slot',keep,shipped,preserve,bundled)
        finally:
            subprocess.run(['umount',src],check=True)
        image.unlink()
        require(file_hash(Path('/')/DB)==before,'准备期间本机软件有变化')
        for p in BOOT:
            require((work/'slot'/p).read_bytes()==(work/p).read_bytes(),'启动文件复制失败')
        # Flush the copied system before allocating the boot images. Emit
        # one layout at a time instead of keeping four 100 MiB copies.
        print('正在保存系统文件，请勿关机…', flush=True)
        os.sync()
        sums = {}
        for key,data in rolling(original,work,stamp):
            path = work/(key+'.img')
            with path.open('xb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            sums[key] = digest(data)
            del data
            require(file_hash(path) == sums[key], '启动文件暂存校验失败')
            subprocess.run(['fsck.fat','-n',path],check=True,stdout=subprocess.DEVNULL)
        (work/'hashes').write_text(json.dumps(sums))
        (work/'target').write_text(target)
        (work/'source-db').write_text(before)
        (work/'stamp').write_text(stamp)
        os.sync()
        publish_record(work)


def transition(stream, images, action):
    stream.seek(0)
    actual = stream.read(SIZE)
    phase = next((k for k,v in images.items() if v==actual),None)
    geometry = None
    if 'enabled' not in images:
        vol = bootmenu.Volume(images['base'])
        geometry = vol.publish,vol.start
        require(changed_blocks(images['staged'],images['confirmed'])==[vol.publish],
                '菜单发布范围异常')
        del vol
    if phase is None and action=='trial-revert' and recoverable(actual,images):
        write_layout(stream,actual,images['base'],geometry,True)
        return
    require(phase,'启动区已变化，请勿重启，请保留备份并检查')
    if action=='kernel-resume':
        require(phase in ('base','staged'), '启动区已变更，请重新检查')
        route = ['staged','confirmed'] if phase=='base' else ['confirmed']
    elif action=='trial-enable':
        require(phase in ('base','staged'),'当前无法启用试启动')
        route = ['staged','enabled'] if phase=='base' else ['enabled']
    elif action=='trial-confirm':
        require(phase=='enabled','当前没有待确认的试启动')
        route = ['confirmed']
    else:
        require(action=='trial-revert' and phase!='base','没有可撤回的试启动')
        route = ['staged','base'] if phase!='staged' else ['base']
    for key in route:
        write_layout(stream,actual,images[key],geometry,key=='base')
        actual = images[key]


def manage(action,folder,expected,preserve):
    if action in ('trial-stage','trial-check'):
        preview(folder,expected,preserve,action=='trial-stage')
        return
    if action=='kernel-upgrade':
        require(expected, '请先检查升级包')
        preview(folder,expected,preserve,True)
        print('正在校验并设置新版启动项，请勿断电…', flush=True)
        action='kernel-resume'
    if action=='discard-incomplete':
        pending = interrupted()
        require(pending is not None, '没有可清理的升级文件')
        discard_interrupted(pending)
        return
    require(SLOT.is_dir() and SLOT.resolve()==SLOT,'尚未准备系统升级')
    phase,_ = status()
    require(SLOT==LEGACY or action not in ('trial-enable','trial-confirm'),'当前菜单已自动管理')
    if action=='trial-discard':
        require(phase=='trial-base' and not mounted(SLOT) and (SLOT!=LEGACY or not running()),'请先恢复旧菜单并重启回原系统')
        old = SLOT
        if old!=LEGACY:
            point_to((old/'previous').read_text())
            select_slot()
        shutil.rmtree(old)
        return
    if action=='trial-confirm':
        require(phase=='trial-running' and version(Path('/usr/lib/os-release').read_text())==(SLOT/'target').read_text()
                and all(os.path.samefile(Path('/')/p,SLOT/'slot'/p) for p in ('usr','boot')),
                '只能在已启动的候选系统中确认')
    if action in ('trial-enable','kernel-resume'):
        require((SLOT!=LEGACY or not running()) and not mounted(SLOT) and file_hash(Path('/')/DB)==(SLOT/'source-db').read_text(),'本机软件已变化，请重新准备')
    if action in ('trial-enable','trial-confirm','kernel-resume'):
        require(file_hash(SLOT/'slot/checks')==(SLOT/'stamp').read_text(),'候选清单已变化')
        subprocess.run(['sha256sum','-c','checks'],cwd=SLOT/'slot',check=True,stdout=subprocess.DEVNULL)
    images = read_layouts()
    with device(write=True) as stream:
        progress("boot-menu")
        transition(stream,images,action)
