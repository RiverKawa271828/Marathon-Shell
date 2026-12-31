"""Offline Meizu 20 updates, including rollback for legacy trial menus."""
import bootmenu
import planner
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import uuid

from planner import (BOOT, DB, RELEASE, TOOL, UNITS, GIB, archives, hooks, image_read,
                     init_contents, require, unpack, version, toolbox_compatibility,
                     SCRIPTS, TRIGGERS, PROFILE, NURA, DEVICE_PACKAGE, triggers)

# This fingerprint pins the *source ESP layout* used for the directory offsets
# below. Destination release numbers and file hashes are discovered at runtime.
BASE = '34238c7ed8b59f939c00483427ddfe76234b39b00f051d821e0eed75d55dfe2d'
DEVICE = Path('/dev/disk/by-partlabel/recovery_a')
SLOT = Path('/var/lib/meizu20-local-update/trial')
SIZE = 100 * 1024**2
BLOCK = 4096
DIRECTORY = 1626 * 512
PUBLISH = DIRECTORY // BLOCK * BLOCK
ACTIONS = ('discard-incomplete','kernel-upgrade','kernel-resume','trial-check','trial-stage','trial-enable','trial-confirm','trial-revert','trial-discard')


LEGACY = SLOT
POINTER = SLOT.parent/'current-system'


def select_slot():
    global SLOT
    SLOT = LEGACY
    require(not POINTER.is_symlink(), '升级指针异常')
    if POINTER.exists():
        name = POINTER.read_text()
        require(re.fullmatch('system-(sysa|sysb|trial)',name), '升级记录异常')
        SLOT = POINTER.parent/name
        require(SLOT.is_dir() and SLOT.resolve()==SLOT, '找不到升级记录')
    else:
        require(not SLOT.is_symlink() and not (NURA and SLOT.exists()), '旧试启动记录不适用于当前系统')

    # The directory rename and pointer replacement cannot be one operation.
    # Only finish a rename marked by publish_record, never adopt a loose slot.
    pending = [POINTER.parent/('system-'+n) for n in bootmenu.NAMES
               if os.path.lexists(POINTER.parent/('system-'+n)/'publishing')]
    require(len(pending)<=1, '存在多个未完成的发布记录')
    if pending:
        dest, = pending
        marker = dest/'publishing'
        require(dest.resolve()==dest and not marker.is_symlink() and
                marker.read_text()==PROFILE and (dest/'destination').read_text()==dest.name,
                '未完成的发布记录异常')
        if dest!=SLOT:
            require((dest/'previous').read_text()==(SLOT.name if SLOT.exists() else ''),
                    '发布期间升级指针已变化')
            point_to(dest.name)
            SLOT = dest
        marker.unlink()
        os.sync()
    if SLOT!=LEGACY:
        policy = SLOT/'distribution'
        require(not policy.is_symlink() and
                (policy.read_text() if policy.exists() else 'marathon')==PROFILE,
                '升级记录与当前发行版不匹配')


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


def check_installed_mu(mu):
    # Older Marathon deployments pinned an entire, distinct boot_b image.
    # Never accept that partition digest for a ZIP member or on Nura.
    with mu.open('rb') as stream:
        try:
            planner.verify_mu(stream)
        except ValueError:
            if NURA or file_hash(mu) != '68346448c68dfc0af0e35d09c53813a8da51a3964747c0dc0037409d7e14ea44':
                raise


def device(write=False):
    require(Path('/proc/device-tree/model').read_bytes().rstrip(b'\0') == b'Meizu 20 (m2381)', '机型不符')
    cmd = Path('/proc/cmdline').read_text().split()
    require([a for a in cmd if a.startswith('root=')]==['root=UUID='+root_uuid()]
            and [a for a in cmd if a.startswith(('marathon.boot=','nura.boot='))]==[PROFILE+'.boot=1'],
            '发行版或根分区与启动参数不符')
    mu = Path('/dev/disk/by-partlabel/boot_b').resolve(strict=True)
    block = Path('/sys/class/block')/mu.name
    require(stat.S_ISBLK(mu.stat().st_mode) and 'PARTNAME=boot_b' in (block/'uevent').read_text().splitlines()
            and int((block/'size').read_text())*512 >= planner.MU_SIZE, 'Mu 分区身份或容量不符')
    check_installed_mu(mu)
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


def ramdisk(payload, stamp, folder='trial'):
    require(re.fullmatch('trial|system-(sysa|sysb|trial)', folder), '系统目录异常')
    # A missing or mismatched slot must never run the old /usr with new modules.
    hook = b"""
trial_mount() {
    slot=/sysroot/var/lib/meizu20-local-update/@FOLDER@/slot
    case " $(cat /proc/cmdline) " in
        *" @PROFILE@.entry=2 "*) ;;
        *) return 1 ;;
    esac
    cd "$slot" || return 1
    echo '@STAMP@  checks' | sha256sum -c - >/dev/null || return 1
    sha256sum -c checks >/dev/null || return 1
    cd / || return 1
    mount --bind "$slot/usr" /sysroot/usr || return 1
    mount --bind "$slot/boot" /sysroot/boot || return 1
    mount --bind "$slot/units" /sysroot/var/lib/systemd-apk/installed.units || return 1
}
trial_mount || {
    echo '<3>@PROFILE@ trial verification failed' >/dev/kmsg
    sync
    reboot -f
    while :; do sleep 1; done
}
""".replace(b'@PROFILE@',PROFILE.encode()).replace(b'@STAMP@',stamp.encode()).replace(b'@FOLDER@',folder.encode())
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
        require(all(i==publish or i < start or i >= (1620*512 + (23608-2)*1024)//BLOCK*BLOCK for i in changes),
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
    require(set(hashes)==set(keys) and (SLOT!=LEGACY or hashes['base']==BASE) and
            all(len(data)==SIZE and digest(data)==hashes[k] for k,data in images.items()),
            '启动备份或候选文件已损坏')
    return images


def running():
    return PROFILE+'.entry=2' in Path('/proc/cmdline').read_text().split()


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
                        'rescue','destination','previous','underlying','shared','verified-spare','publishing','distribution'}:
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
        elif NURA or digest(actual)!=BASE:
            vol = bootmenu.Volume(actual)
            bootmenu.check_payloads(vol,root_uuid(),[(Path('/')/n).read_bytes() for n in BOOT])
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
            return 'trial-active','当前系统 '+target+'。回退只恢复系统槽，/etc、/var 和 /home 仍共享。'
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


def slot_hooks(previous, candidate, old, new):
    """Only a cold slot switch can omit these live systemd reload operations."""
    if NURA:
        return previous, candidate
    package = 'systemd-263'
    before = [h for h in previous if h[0]==package]
    after = [h for h in candidate if h[0]==package]
    if before == after:
        return previous, candidate
    require('V:263-r1' in old['systemd'].splitlines() and 'V:263-r2' in new['systemd'].splitlines()
            and before == [
                (package,'post-upgrade',bytes.fromhex('f3bcd3b0497afb75a74c02600e65535b68d7d66424dc7814c7b1c046e7f1095e')),
                (package,'trigger',bytes.fromhex('f2ac1c2d26b4879af3b4264f35e8287a000bcce2d7236c74e8ea9b9b1eae03ef'))]
            and after == [(package,'trigger',bytes.fromhex('d4dd23eceee98034098cf8b34d28cb239368983bb8fa50d94a441bc57ddce3b6'))],
            'systemd 维护脚本需要单独迁移')
    return [h for h in previous if h[0]!=package], [h for h in candidate if h[0]!=package]


def keep_geni_blacklist(root, image, old, new, before, files, config):
    # r223 still needs this blacklist on rollback. In r226 the driver is
    # built in, so retaining the exact original file cannot suppress probing.
    path = 'etc/modprobe.d/50-meizu20-blacklist.conf'
    owner = 'device-meizu-meizu20'
    kernel = 'linux-meizu-meizu20'
    policy = root/path
    require(not NURA and 'V:1-r1' in old[owner].splitlines() and 'V:1-r2' in new[owner].splitlines()
            and 'V:7.4-r223' in old[kernel].splitlines() and 'V:7.4-r226' in new[kernel].splitlines()
            and b'CONFIG_I2C_QCOM_GENI=y' in config
            and before.get(path)==[owner,'Z:Q1d2jdUOyFDKLnI8+Y1Z/WgGLigjw=']
            and files.get(path)==[owner,'Z:Q1TuBave9LP1nSYDahfWTAqo60nik=']
            and policy.resolve()==policy and policy.is_file()
            and file_hash(policy)=='153115357cf9dbca08e10db4b66daf371b7351243d8685358dff347409e3bc3b'
            and digest(image_read(image,path))=='a77c4dd15da108d4e79ebfb69c33d7266db22c215bf7218ac0f5e13f294f03e1',
            '共享 I²C 黑名单需要单独迁移')
    planner.verify_file(policy,before[path])


def validate_slot_hooks(root, image, previous, candidate, installed, proposed):
    if previous == candidate:
        return
    require(not NURA, 'Nura 维护脚本有变化，需要独立迁移')
    validate_marathon_r48_to_r64(root, image, previous, candidate, installed, proposed)


def validate_marathon_r48_to_r64(root, image, previous, candidate, installed, proposed):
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


def shared_digest(root):
    """Pin shared policy across staging and resume, never store its contents."""
    records = []
    for name in ('etc/apk/world', 'etc/modprobe.d', 'etc/systemd/system',
                 'etc/systemd/system-generators', 'etc/NetworkManager/conf.d',
                 'etc/NetworkManager/system-connections', 'etc/polkit-1/rules.d', 'etc/sudoers.d'):
        base = root/name
        paths = [base]
        if not base.is_symlink() and base.is_dir():
            paths.extend(sorted(base.rglob('*')))
        for path in paths:
            if not os.path.lexists(path):
                continue
            st = path.lstat()
            value = os.readlink(path) if path.is_symlink() else file_hash(path) if path.is_file() else ''
            records.append((str(path.relative_to(root)),st.st_mode,st.st_uid,st.st_gid,value))
    return digest(json.dumps(records).encode())


def check_shared(root, record=None):
    for path in (root/'etc/systemd/system').rglob('*'):
        if path.name=='devshell.service' or (path.is_symlink() and
                Path(os.readlink(path)).name=='devshell.service'):
            require(path.is_symlink() and os.readlink(path)=='/dev/null', '请先清除旧 devshell 服务')
    if not NURA:
        for path in (root/'etc/NetworkManager/system-connections').glob('*.nmconnection'):
            require(not path.is_symlink() and path.is_file(), '共享网络配置路径异常')
            lines = path.read_bytes().splitlines()
            if b'uuid=30e37ba8-54b4-4df5-953d-9570be1d05c8' in lines and b'apn=cbnet' in lines:
                require([x for x in lines if x.startswith(b'sim-operator-id=')]==[b'sim-operator-id=46015']
                        and [x for x in lines if x.startswith(b'autoconnect=')]==[b'autoconnect=false'],
                        '共享广电 APN 需要单独迁移')
    if record is not None:
        guard = record/'shared'
        require(not guard.is_symlink() and guard.is_file() and guard.read_text()==shared_digest(root),
                '共享配置已变化或缺少记录，请撤回后重新准备')


def validate_image(root, image, esp, work, pair=None):
    current,target,(old,before,keep),(new,files,shipped),db,payloads = pair or planner.inspect_pair(root,image,esp)
    staged = dict(zip(BOOT,payloads,strict=True))
    staged[DB] = db
    for name in (DB, RELEASE, SCRIPTS, TRIGGERS, UNITS, *BOOT):
        p = work/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(staged[name] if name in staged else image_read(image,name))
    toolbox_compatibility(old[TOOL],new)
    require(old.keys()<=new.keys() and not keep.intersection(files),'目标缺少本机软件包或文件归属冲突')
    require(triggers(root,old[TOOL]) == triggers(work,new[TOOL]), '非工具箱触发器变化，需要迁移')
    check_shared(root)
    planner.check_world(root,image)
    device = DEVICE_PACKAGE
    previous,candidate = slot_hooks(hooks(root/SCRIPTS),hooks(work/SCRIPTS),old,new)
    validate_slot_hooks(root,image,previous,candidate,old[device],new[device])
    config = image_read(image,'boot/config').splitlines()
    for path in before.keys() | files.keys():
        if not path.startswith(('etc/', 'var/')) or before.get(path)==files.get(path):
            continue
        if path=='etc/modprobe.d/50-meizu20-blacklist.conf':
            keep_geni_blacklist(root,image,old,new,before,files,config)
            continue
        # Only the audited r48 migration may drop the already absent generator.
        if (not NURA and path=='etc/systemd/system-generators/nm-initrd-generator.sh'
                and path not in files and not os.path.lexists(root/path)
                and 'V:1.0.0-r48' in old[device].splitlines() and 'V:1.0.0-r64' in new[device].splitlines()):
            continue
        raise ValueError('共享文件归属、权限或内容需单独迁移 '+path)
    _,dtb,init = payloads
    require(b'meizu,meizu-20\0' in dtb, '目标设备树不匹配')
    require(all(x in config for x in (b'CONFIG_EFI_ARMSTUB_DTB_LOADER=y',b'CONFIG_EXT4_FS=y',
                                      b'CONFIG_RD_ZSTD=y',b'# CONFIG_CMDLINE_FORCE is not set')),
            '候选内核缺少启动支持')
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
    critical = [slot/p for p in (*BOOT,RELEASE,DB,SCRIPTS,TRIGGERS,'units','usr/lib/systemd/systemd','usr/libexec/meizu20-update.pyz')]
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
        require(not os.path.lexists(SLOT),'本机启动文件与运行系统不匹配，请查询升级状态')
        bootmenu.check_payloads(vol,root_uuid(),[(Path('/')/item).read_bytes() for item in BOOT])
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
    require(all(k[8:] in (b'EFI',b'DTB',b'IMG',b'CFG') for k in existing), '备用槽存在未知文件')
    require(existing or not os.path.lexists(owner), '目录槽没有对应的备用启动文件')
    if existing and not os.path.lexists(owner) and proof.is_file():
        require(not proof.is_symlink() and proof.read_text()==spare_proof(folder,digest(original)),
                '备用启动文件已变化')
    elif existing:
        if not NURA and name=='trial' and not os.path.lexists(owner):
            owner = LEGACY
        require(owner.is_dir() and not mounted(owner) and owner.resolve()==owner,'备用启动文件来源不明')
        known = bootmenu.Volume((owner/'confirmed.img').read_bytes())
        require(digest(known.buf)==json.loads((owner/'hashes').read_text())['confirmed'],
                '备用启动记录校验失败')
        require(existing=={k for k in known.files if k[:8]==name.upper().ljust(8).encode()},
                '备用槽文件清单不匹配')
        for key in existing:
            require(vol.read(vol.files[key])==known.read(known.files[key]),'备用启动文件已变化')
        del known
    (work/'rescue').write_text(rescue)
    (work/'destination').write_text(folder)
    yield 'base',original
    yield from vol.layouts(name,payload,menu)


def check_candidate(root, image, esp, work, pair=None):
    original = original_boot()
    validate_image(root,image,esp,work,pair)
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
    name = (work/'destination').read_text()
    require(re.fullmatch('system-(sysa|sysb|trial)',name), '目标系统目录异常')
    dest = SLOT.parent/name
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
        # A power loss during recursive removal leaves only recognised scratch.
        retired = Path(tempfile.mkdtemp(prefix='kernel-stage-',dir=SLOT.parent))
        dest.replace(retired)
        os.sync()
        shutil.rmtree(retired)
    (work/'previous').write_text(SLOT.name if SLOT.exists() else '')
    (work/'distribution').write_text(PROFILE)
    (work/'publishing').write_text(PROFILE)
    os.sync()
    work.rename(dest)
    os.sync()
    point_to(dest.name)
    SLOT = dest
    (dest/'publishing').unlink()
    os.sync()


def point_to(name):
    if name in ('','trial'):
        POINTER.unlink(missing_ok=True)
    else:
        require(re.fullmatch('system-(sysa|sysb|trial)',name),'升级记录异常')
        tmp = POINTER.with_suffix('.new')
        require(not tmp.is_symlink(), '升级指针异常')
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
        before = file_hash(Path('/')/DB)
        pair = planner.inspect_pair(Path('/'),image,esp)
        old, new = pair[2][0], pair[3][0]
        if not NURA and running() and toolbox.installed():
            require(not toolbox.slot_worker(image,pair), '新版更新程序尚未接管或授权已过期，请重新检查')
        bundled = toolbox.revision(new[TOOL])[0] >= toolbox.revision(old[TOOL])[0]
        guard = shared_digest(Path('/'))
        target,keep,shipped = validate_image(Path('/'),image,esp,work,pair)
        del pair, old, new
        (work/'shared').write_text(guard)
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


def verify_previous(record, base_hash):
    """A previous directory name can refer to a later generation after rotation."""
    name = (record/'previous').read_text()
    if not name:
        vol = bootmenu.Volume((record/'base.img').read_bytes())
        _,entry,rescue = bootmenu.parse(vol)
        bootmenu.arguments(entry,root_uuid(),False)
        bootmenu.check_rescue(rescue)
        return
    require(re.fullmatch(r'system-(sysa|sysb|trial)',name) or (not NURA and name=='trial'),
            '上一系统目录异常')
    prior = record.parent/name
    require(prior!=record and prior.is_dir() and prior.resolve()==prior and
            json.loads((prior/'hashes').read_text())['confirmed']==base_hash and
            file_hash(prior/'confirmed.img')==base_hash, '上一系统已被轮换或启动记录损坏')
    verify_slot(prior)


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
            base_hash = json.loads((old/'hashes').read_text())['base']
            require(file_hash(old/'base.img')==base_hash, '原启动备份损坏')
            verify_previous(old, base_hash)
            # Until the directory rename commits, reselect this base-state
            # transaction on restart so a cancelled discard can be retried.
            (old/'publishing').write_text(PROFILE)
            os.sync()
            point_to((old/'previous').read_text())
        retired = Path(tempfile.mkdtemp(prefix='kernel-stage-',dir=old.parent))
        old.replace(retired)
        os.sync()
        select_slot()
        shutil.rmtree(retired)
        return
    if action=='trial-confirm':
        require(phase=='trial-running' and version((Path('/')/RELEASE).read_text())==(SLOT/'target').read_text()
                and all(os.path.samefile(Path('/')/p,SLOT/'slot'/p) for p in ('usr','boot')),
                '只能在已启动的候选系统中确认')
    if action in ('trial-enable','kernel-resume'):
        require((SLOT!=LEGACY or not running()) and not mounted(SLOT) and file_hash(Path('/')/DB)==(SLOT/'source-db').read_text(),'本机软件已变化，请重新准备')
    if action in ('trial-enable','trial-confirm','kernel-resume'):
        verify_slot(SLOT)
        if SLOT != LEGACY:
            check_shared(Path('/'), SLOT)
    images = read_layouts()
    if SLOT!=LEGACY and action in ('trial-revert','kernel-resume'):
        verify_previous(SLOT, digest(images['base']))
    with device(write=True) as stream:
        progress("boot-menu")
        transition(stream,images,action)
