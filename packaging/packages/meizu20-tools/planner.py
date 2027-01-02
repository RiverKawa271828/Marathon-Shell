"""Inspect a matched Meizu 20 image set and plan a local update."""
import base64
import hashlib
import io
import json
import time
import os
from pathlib import Path
import re
import resource
import shutil
import stat
import subprocess
import tarfile
import uuid
import zipfile
import zipimport

DB = 'usr/lib/apk/db/installed'
SCRIPTS = 'usr/lib/apk/db/scripts.tar.gz'
TRIGGERS = 'usr/lib/apk/db/triggers'
# Only build.py selects a distribution. Never infer it from untrusted ZIPs.
PROFILE = (__loader__.get_data('distribution').decode('ascii')
           if isinstance(__loader__, zipimport.zipimporter) else 'marathon')
if PROFILE not in ('marathon', 'nura'):
    raise ValueError('未知发行配置')
NURA = PROFILE == 'nura'
TITLE = 'Nura' if NURA else 'Marathon'
DEVICE_PACKAGE = 'device-meizu-meizu20' if NURA else 'device-meizu-meizu20-marathon'
RELEASE = 'usr/lib/nura-release' if NURA else 'usr/lib/os-release'
DESKTOPS = ('plasma-mobile', 'phosh')
MU_SIZE = 1105920
MU_SHA256 = '1ad82a74643fb1264f11c3078a4f69f2046eb870821d3134a138c8cdf10fa3fb'
EXTENSION = 'usr/lib/confexts/duranium-base-config/etc/extension-release.d/extension-release.duranium-base-config'
UNITS = 'var/lib/systemd-apk/installed.units'
TOOL = 'meizu20-tools'
BOOT = ('boot/vmlinuz-efi', 'boot/dtbs/qcom/sm8550-meizu-20.dtb', 'boot/initramfs')
GIB = 1024**3


def require(ok, message):
    if not ok:
        raise ValueError(message)


def nura_release(data):
    match = re.fullmatch(r'NURA_M2381=([0-9]{8})\nDESKTOP=(plasma-mobile|phosh)\n?', data)
    require(match, 'Nura 机型、版本或桌面标识异常')
    return match.groups()


def desktop():
    return nura_release(Path('/'+RELEASE).read_text())[1]


def version(data):
    if NURA:
        number, ui = nura_release(data)
        require(ui == desktop(), '不支持切换 Nura 桌面')
        return number
    lines = data.splitlines()
    for key, value in (('IMAGE_ID', 'meizu-meizu20'), ('VARIANT_ID', 'marathon')):
        require([x for x in lines if x.startswith(key+'=')] == [key+'='+value], '镜像不是魅族 20 Marathon')
    line, = [x for x in lines if x.startswith('IMAGE_VERSION=')]
    match = re.fullmatch(r'IMAGE_VERSION=("?)([0-9]{8})\1', line)
    require(match, '系统版本异常')
    return match[2]


def archive_members(folder, dry=False):
    prefix = 'meizu20-nura-' if NURA else 'meizu20-duranium-'
    suffix = 'root.ext4.zst'
    if NURA:
        if dry and not Path('/'+RELEASE).exists():
            choices = [ui for ui in DESKTOPS if any(folder.glob(prefix+'*.'+ui+'.'+suffix+'.zip'))]
            require(len(choices)==1, '离线演练请只放一个桌面的根镜像')
            ui = choices[0]
        else:
            ui = desktop()
        suffix = ui+'.'+suffix
    roots = list(folder.glob(prefix+'*.'+suffix+'.zip'))
    require(len(roots)==1, '请选择只含一套本机原版 ZIP 的目录')
    base = roots[0].name.removesuffix('.'+suffix+'.zip')
    require(re.fullmatch(prefix+r'[0-9]{8}-[0-9a-f]{7,40}', base), '镜像文件名不符合规范')
    return tuple(base+'.'+part for part in ('mu.img','esp.img',suffix))


def verify_mu(stream):
    data = stream.read(MU_SIZE)
    require(len(data)==MU_SIZE and hashlib.sha256(data).hexdigest()==MU_SHA256,
            'Mu 原件长度或摘要不符')


def source_signatures(folder):
    return {key:signature(folder/(key+'.zip')) for key in archive_members(folder)}


def archives(folder, expected=None):
    members = archive_members(folder)
    expire_cache()
    if expected and CACHE.exists():
        info = json.loads((CACHE/'info').read_text())
        import toolbox
        hashes = info['hashes']
        if (expected==toolbox.token(hashes) and set(hashes)==set(members) and
                info['sources']=={key:signature(folder/(key+'.zip')) for key in hashes}):
            return hashes
        clear_cache()
        raise ValueError('预检后升级包已变化，请重新检查')
    if not expected:
        clear_cache()
    result = {}
    for member in members:
        path = folder/(member+'.zip')
        require(path.is_file() and not path.is_symlink(), '缺少 ' + path.name)
        with path.open('rb') as stream:
            result[member] = hashlib.file_digest(stream, 'sha256').hexdigest()
        print('SHA-256', path.name, result[member], flush=True)
    return result


# The parent is mode 0700 and all access is under the updater lock.
CACHE = Path('/var/lib/meizu20-local-update/checked-image')
TTL = 1800


def signature(path):
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode), '预检文件类型异常')
    return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns]


def clear_cache():
    if CACHE.is_dir() and not CACHE.is_symlink():
        shutil.rmtree(CACHE)


def expire_cache():
    if not os.path.lexists(CACHE):
        return
    try:
        info = json.loads((CACHE/'info').read_text())
        if (info.get('policy')==[PROFILE,MU_SHA256] and info['boot']==Path('/proc/sys/kernel/random/boot_id').read_text()
                and 0 <= time.clock_gettime(time.CLOCK_BOOTTIME)-info['start'] < TTL):
            return
    except (ValueError,KeyError,TypeError,OSError):
        pass
    clear_cache()


def cache_checked(work,hashes,folder,sources=None):
    clear_cache()
    CACHE.mkdir(mode=0o700)
    try:
        for name in ('root.ext4','esp.img'):
            (work/name).rename(CACHE/name)
        current = source_signatures(folder)
        require(current.keys()==hashes.keys() and (sources is None or sources==current),
                '检查期间 ZIP 已变化，请重新检查')
        info = dict(policy=[PROFILE,MU_SHA256], hashes=hashes,sources=current,
                    start=time.clock_gettime(time.CLOCK_BOOTTIME),
                    boot=Path('/proc/sys/kernel/random/boot_id').read_text(),
                    files={n:signature(CACHE/n) for n in ('root.ext4','esp.img')})
        (CACHE/'info').write_text(json.dumps(info))
        # No process polls the phone while the user reads the preflight.
        if Path('/run/systemd/system').is_dir():
            subprocess.run(['systemd-run','--quiet','--collect','--on-active=30min',
                            '/usr/bin/python3','-IB','/usr/libexec/meizu20-update.pyz','expire-cache'],
                           check=True,timeout=10)
    except BaseException:
        clear_cache()
        raise


def reuse(work,hashes):
    if not CACHE.exists():
        return None
    info = json.loads((CACHE/'info').read_text())
    try:
        if info.get('policy')!=[PROFILE,MU_SHA256] or info['hashes']!=hashes:
            return None
        for name in ('root.ext4','esp.img'):
            require(signature(CACHE/name)==info['files'][name],'预检缓存已变化，请重新检查')
        (CACHE/'root.ext4').rename(work/'root.ext4')
        print('正在使用已验证的镜像，无需再次解压。',flush=True)
        return (CACHE/'esp.img').read_bytes()
    finally:
        clear_cache()


def unpack(folder, hashes, work):
    cached = reuse(work,hashes)
    if cached is not None:
        return cached
    # Bound sparse expansion even for an invalid zstd frame.
    def limit():
        resource.setrlimit(resource.RLIMIT_FSIZE, (32*GIB, 32*GIB))

    for name, digest in hashes.items():
        with (folder/(name+'.zip')).open('rb') as source, zipfile.ZipFile(source) as archive:
            require(archive.namelist() == [name], 'ZIP 内容与文件名不匹配')
            info = archive.getinfo(name)
            with archive.open(info) as stream:
                if name.endswith('.mu.img'):
                    require(info.file_size == MU_SIZE, 'Mu 大小异常')
                    verify_mu(stream)
                elif name.endswith('.esp.img'):
                    require(info.file_size == 100*1024**2, 'ESP 大小异常')
                    esp = stream.read()
                else:
                    print('正在解压并分析根镜像…', flush=True)
                    with subprocess.Popen(['zstd','-d','-q','--sparse','-o',work/'root.ext4'],
                                          stdin=subprocess.PIPE, preexec_fn=limit) as proc:
                        with proc.stdin:
                            shutil.copyfileobj(stream, proc.stdin, 1024**2)
                    require(proc.returncode == 0, '根镜像解压失败')
            source.seek(0)
            require(hashlib.file_digest(source, 'sha256').hexdigest() == digest, '检查期间 ZIP 已变化')
    return esp


def image_read(image, name):
    data = subprocess.check_output(['debugfs','-R','cat /'+name,image], stderr=subprocess.PIPE)
    require(data, '镜像缺少 ' + name)
    return data


def init_contents(data):
    # Generated newc archives may differ in inode numbers and build timestamps.
    raw = subprocess.check_output(['zstd','-dc'], input=data)
    entries = {}
    pos = 0
    while raw[pos:pos+6] == b'070701':
        fields = [int(raw[i:i+8],16) for i in range(pos+6,pos+110,8)]
        pos += 110
        end = pos + fields[11]
        name = raw[pos:end-1]
        require(end <= len(raw) and raw[end-1] == 0 and name not in entries, '启动归档异常')
        pos = (end + 3) & ~3
        end = pos + fields[6]
        require(end <= len(raw), '启动归档截断')
        if name == b'TRAILER!!!':
            require(not any(raw[end:]), '不支持多段启动归档')
            return entries
        content = raw[pos:end]
        if name == b'usr/lib/os-release':
            content = re.sub(rb'(?m)^(IMAGE_VERSION|CONFEXT_LEVEL|SYSEXT_LEVEL)="?[0-9]+"?$', rb'\1', content)
        entries[name] = (fields[1:5], fields[7:11], hashlib.sha256(content).digest())
        pos = (end + 3) & ~3
    raise ValueError('无法识别启动归档')


def check_world(root, image):
    local = (root/'etc/apk/world').read_bytes().splitlines()
    shipped = image_read(image,'etc/apk/world').splitlines()
    # A manually installed toolbox can be the sole extra world entry.
    require(local==shipped or [x for x in local if x!=b'meizu20-tools']==shipped,
            '系统安装清单不同，需要迁移')


def verify_updater(app):
    names = app.namelist()
    require(len(names)==len(set(names)) and app.read('resume-protocol')==b'1' and
            (app.read('distribution') if 'distribution' in names else b'marathon')==PROFILE.encode()
            and app.testzip() is None, '目标工具箱发行版或继续预检协议不匹配')


def inspect_pair(root, image, esp):
    import bootmenu
    current = version((root/RELEASE).read_text())
    target = version(image_read(image, RELEASE).decode())
    require(target > current, f'当前 {current}，目标 {target}，请选择更新的系统')
    old = inventory((root/DB).read_bytes())
    db = image_read(image, DB)
    new = inventory(db)
    with image.open('rb') as stream:
        stream.seek(1128)
        ident = uuid.UUID(bytes=stream.read(16))
    fstab = [line.split() for line in image_read(image,'etc/fstab').splitlines()
             if line.strip() and not line.lstrip().startswith(b'#')]
    require(ident.int and [row[:3] for row in fstab if row[1:2]==[b'/']]==
            [[b'UUID='+str(ident).encode(), b'/', b'ext4']], '根镜像 UUID 与 fstab 不匹配')
    payloads = tuple(image_read(image, path) for path in BOOT)
    bootmenu.check_payloads(bootmenu.Volume(esp), str(ident), payloads)
    # The running policy must survive a slot switch, including a newer bundled toolbox.
    with zipfile.ZipFile(io.BytesIO(image_read(image,'usr/libexec/meizu20-update.pyz'))) as app:
        verify_updater(app)
    return current, target, old, new, db, payloads


def boot_changed(root, payloads):
    for path, new in zip(BOOT, payloads, strict=True):
        old = (root/path).read_bytes()
        if old != new and (path != 'boot/initramfs' or init_contents(old) != init_contents(new)):
            return True
    return False


def inventory(data):
    packages, files, protected = {}, {}, set()
    for record in data.decode().strip().split('\n\n'):
        lines = record.splitlines()
        name, = [line[2:] for line in lines if line.startswith('P:')]
        require(name not in packages, 'APK 记录重复')
        packages[name] = record
        flags = ['f:S'] if 'f:S' in lines else []
        for line in lines:
            value = line[2:]
            if line.startswith('F:'):
                directory = value
            elif line.startswith('R:'):
                path = directory + '/' + value
                if name == TOOL:
                    protected.add(path)
                    continue
                require(path not in files, 'APK 文件归属重复 ' + path)
                files[path] = [name, *flags]
            elif name != TOOL and line.startswith(('a:', 'Z:')):
                files[path].append(line)
    require({TOOL,'linux-meizu-meizu20',DEVICE_PACKAGE} <= packages.keys(), '机型包不匹配')
    if NURA:
        ui = desktop()
        require('device-meizu-meizu20-marathon' not in packages and
                set(DESKTOPS).intersection(packages)=={ui} and 'postmarketos-ui-'+ui in packages
                and not any('postmarketos-ui-'+x in packages for x in DESKTOPS if x!=ui),
                'Nura 桌面包不匹配')
    else:
        require(not any('postmarketos-ui-'+ui in packages for ui in DESKTOPS), 'Marathon 混入其他桌面包')
    return packages, files, protected


def toolbox_compatibility(local, packages, announce=True):
    def fields(record, key):
        return [v for line in record.splitlines() if line.startswith(key + ':')
                for v in line[2:].split()]

    available = set(packages)
    for name, record in packages.items():
        if name != TOOL:
            available.update(item.split('=')[0] for item in fields(record, 'p'))
    missing = set(fields(local,'D')) - available
    require(not missing, '当前工具箱与目标环境不兼容，请先更新工具箱。缺少：' + ', '.join(sorted(missing)))
    require(not any(re.match(r'meizu20-tools[=~<>]',dep) for record in packages.values()
                    for dep in fields(record,'D')), '目标系统限定了工具箱版本，请先检查兼容性')
    if not announce:
        return
    print('本机工具箱', fields(local,'V')[0], '· 镜像自带', fields(packages[TOOL],'V')[0],
          '· 依赖兼容', flush=True)


def hooks(path):
    with tarfile.open(path) as archive:
        return sorted((m.name.rsplit('.X1',1)[0].rsplit('-',1)[0], m.name.split('.')[-1],
                       hashlib.sha256(archive.extractfile(m).read()).digest())
                      for m in archive if m.isfile() and not m.name.startswith(TOOL+'-'))


def triggers(root, record):
    key, = [line[2:] for line in record.splitlines() if line.startswith('C:')]
    return sorted(line.split(' ',1)[1] for line in (root/TRIGGERS).read_text().splitlines()
                  if not line.startswith(key+' '))


def metadata(record):
    mode = next((x for x in record if x.startswith('a:')), 'a:0:0:644')
    require(mode in ('a:0:0:644','a:0:0:755','a:0:0:777'), '文件需要特殊权限')
    checksum, = [x[4:] for x in record if x.startswith('Z:Q1')]
    return int(mode.split(':')[-1],8), base64.b64decode(checksum, validate=True)


def verify_file(path, record):
    if record is None:
        require(not os.path.lexists(path), '路径存在本地文件 ' + str(path))
        return
    mode, expected = metadata(record)
    require(os.path.lexists(path), '软件包清单中的文件缺失 ' + str(path))
    st = path.lstat()
    require(st.st_uid == st.st_gid == 0 and stat.S_IMODE(st.st_mode) == mode, '文件权限变化 ' + str(path))
    if path.is_symlink():
        actual = hashlib.sha1(os.readlink(path).encode()).digest()
    else:
        require(path.is_file() and st.st_nlink == 1, '不支持特殊文件 ' + str(path))
        with path.open('rb') as stream:
            # APK v3 records mark Q1 file hashes as truncated SHA-256.
            algo = 'sha256' if 'f:S' in record else 'sha1'
            actual = hashlib.file_digest(stream, algo).digest()[:20]
    require(actual == expected, '文件与 APK 记录不符 ' + str(path))


def link_target(name, info, files):
    """Accept local aliases and same-name systemd wants links only."""
    links = re.findall(rb'^\s*Fast link dest: "([^"]+)"\s*$', info, re.M)
    require(len(links) == 1, '无法读取短链接 ' + name)
    target = links[0].decode('ascii')
    if re.fullmatch(r'[a-zA-Z0-9._+-]+', target) and target not in ('.', '..'):
        return target
    unit = re.fullmatch(r'usr/lib/systemd/system/[a-zA-Z0-9_.@+-]+\.target\.wants/'
                        r'([a-zA-Z0-9_.@+-]+\.service)', name)
    require(unit and target == '../' + unit[1] and
            'usr/lib/systemd/system/' + unit[1] in files, '不支持的系统链接 ' + name)
    return target


# Match mkosi.finalize (pipeline patch 0036). APK records survive removal
# of the pmOS feeds. Never use this exception for other missing files.
FEED_DIR = 'usr/lib/sysupdate.d'


def stripped_feeds(root, image, before, after, changes):
    if NURA:
        return set()
    candidates = {name for name in changes if re.fullmatch(
        r'usr/lib/sysupdate[.]d/(?!marathon-)[a-zA-Z0-9_+.-]+[.](transfer|feature)', name)}
    if not candidates:
        return set()
    for name in candidates:
        for files in (before, after):
            if name in files:
                require(files[name][0] == 'postmarketos-duranium' and metadata(files[name])[0] == 0o644,
                        '更新源归属或权限异常 ' + name)
    directory = root/FEED_DIR
    require(directory.resolve() == directory and directory.is_dir() and not any(directory.iterdir()),
            '本机更新源目录非空或路径异常 ' + str(directory))
    listing = subprocess.run(['debugfs', '-R', 'ls -p /' + FEED_DIR, image],
                             capture_output=True, check=True)
    # debugfs may exit successfully for a missing path. Only accept an
    # empty directory with both dot entries, never a failed lookup.
    require(re.fullmatch(rb'/[1-9][0-9]*/040755/0/0/\.//\n/[1-9][0-9]*/040755/0/0/\.\.//\n+',
                         listing.stdout), '目标更新源目录非空或无法核实 /' + FEED_DIR)
    return candidates


def missing_dirs(root, name, before, after, packages):
    parent = (root/name).parent
    require(parent.resolve() == parent, '系统目录路径异常 ' + name)
    if parent.is_dir():
        return set()
    # Only create ordinary package data directories. Never synthesize a
    # missing system prefix or repair a damaged existing installation.
    share = root/'usr/share'
    require(name.startswith('usr/share/') and share.is_dir() and name not in before
            and name in after and metadata(after[name])[0] == 0o644, '系统目录不兼容 ' + name)
    record = packages[after[name][0]]
    missing = set()
    while not parent.is_dir():
        directory = parent.relative_to(root).as_posix()
        require(not os.path.lexists(parent) and directory not in before and directory not in after,
                '系统目录冲突 ' + directory)
        entry = re.search(r'^F:' + re.escape(directory) + r'$(?:\nM:([^\n]*))?', record, re.M)
        require(entry and entry[1] in (None, '0:0:755'), '软件包目录缺失或权限异常 ' + directory)
        missing.add(directory)
        parent = parent.parent
    return missing


def plan(root, folder, work, new, hashes, stage=False):
    esp = unpack(folder, hashes, work)
    image = work/'root.ext4'
    import toolbox
    import boottrial
    independent = boottrial.running()
    if not stage:
        (work/'esp.img').write_bytes(esp)
    pair = inspect_pair(root,image,esp)
    current,target,(old,before,keep),(packages,after,shipped),db,payloads = pair
    if not NURA and independent and toolbox.installed() and toolbox.slot_worker(image,pair):
        require(not stage, '请先确认工具箱更新')
        print('新工具箱将以管理员权限接管本次检查和升级。请核实发布来源。当前槽和回退备份保持不变。')
        print('TOOLBOX=' + toolbox.token(hashes))
        return None
    if not NURA and not independent and toolbox.offer(root,image,esp,hashes,stage,pair):
        return None
    print(f'{current} → {target}，正在核对启动环境和软件包…', flush=True)
    if NURA or independent or boot_changed(root,payloads):
        require(not stage, '请重新检查并确认独立系统槽升级')
        boottrial.check_candidate(root,image,esp,work,pair)
        print('将写入 recovery_a，保留旧启动项。/etc、/var 和 /home 共享，回退不还原共享数据。')
        print('KERNEL=' + toolbox.token(hashes))
        return None
    for name in (DB, SCRIPTS, TRIGGERS, RELEASE, EXTENSION, UNITS):
        path = new/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(db if name==DB else image_read(image, name))
        path.chmod(0o644)
    toolbox_compatibility(old[TOOL],packages)
    require(old.keys() <= packages.keys(), '目标缺少已装包，暂不自动移除：' + ', '.join(sorted(old.keys()-packages.keys())[:6]))
    check_world(root,image)
    require(hooks(root/SCRIPTS) == hooks(new/SCRIPTS), '维护脚本有变化，需要独立迁移')
    require(triggers(root,old[TOOL]) == triggers(new,packages[TOOL]), '软件包触发器有变化，需要迁移')
    changes = {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)}
    changes -= {RELEASE,EXTENSION}
    require(not changes.intersection({DB, SCRIPTS, TRIGGERS}), '不支持覆盖包管理器元数据')
    require(not changes.intersection(keep | shipped), '路径与本机工具箱冲突')
    changes -= stripped_feeds(root, image, before, after, changes)
    directories = set()
    commands = []
    for name in sorted(changes):
        require(name.startswith('usr/') and not name.startswith(('usr/lib/modules/','usr/lib/firmware/','usr/lib/apk/'))
                and re.fullmatch('[a-zA-Z0-9._+/@-]+',name) and not {'','.','..'}.intersection(name.split('/')),
                '需要特殊迁移的文件 ' + name)
        path = root/name
        directories.update(missing_dirs(root, name, before, after, packages))
        verify_file(path,before.get(name))
        if name in before and name in after:
            require(metadata(before[name])[0] == metadata(after[name])[0], '文件权限迁移未支持 ' + name)
        if name not in after:
            continue
        dest = new/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        mode, _ = metadata(after[name])
        if mode == 0o777:
            info = subprocess.check_output(['debugfs','-R','stat /'+name,image],stderr=subprocess.PIPE)
            dest.symlink_to(link_target(name, info, after))
        else:
            commands.append(f'dump /{name} {name}\n')
    subprocess.run(['debugfs','-f','-',image], cwd=new, input=''.join(commands), text=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True)
    for name in changes:
        if name in after and not (new/name).is_symlink():
            require((new/name).is_file(), '未能从目标镜像提取 ' + name)
            (new/name).chmod(metadata(after[name])[0])
        verify_file(new/name,after.get(name))
    if stage:
        image.unlink()
    paths = sorted(changes | {DB,SCRIPTS,TRIGGERS,RELEASE,EXTENSION,UNITS})
    print(f'{current} → {target} · {len(paths)} 个系统文件，保留本机工具箱和用户数据',flush=True)
    return dict(source=current,target=target,paths=paths,archives=hashes,directories=sorted(directories))
