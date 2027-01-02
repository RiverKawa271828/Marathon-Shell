"""Local Meizu 20 userspace updates from original image archives."""
import argparse
import errno
import re
from contextlib import contextmanager
import time
import zipfile
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

import boottrial
import planner
import toolbox
from planner import unpack as toolbox_unpack, DB, SCRIPTS, TRIGGERS, GIB, archives, plan, require, version

FILES = []
STATE = Path('/var/lib/meizu20-local-update')
MARK = Path('/system-update')
UNIT = Path('/etc/systemd/system/meizu20-local-update.service')
WANT = UNIT.parent / 'system-update.target.wants' / UNIT.name
APP = STATE / 'update.pyz'
SERVICE = f"""[Unit]
Description=Meizu 20 offline system update
DefaultDependencies=no
Requires=sysinit.target
After=sysinit.target system-update-pre.target
Before=system-update.target
ConditionPathIsSymbolicLink=/system-update
ConditionPathExists={STATE}/transaction/next
SuccessAction=reboot
FailureAction=reboot

[Service]
Type=oneshot
ExecCondition=/bin/sh -c 'test "$(readlink /system-update)" = "{STATE}"'
ExecStart=/usr/bin/python3 -IB {APP} offline
TimeoutStartSec=30min
"""
SELF = Path(__file__).resolve().parent

def sha(stream):
    return hashlib.file_digest(stream, 'sha256').hexdigest()


def identity(p):
    if p.is_symlink():
        return 'link:' + os.readlink(p)
    if not p.exists():
        return None
    require(p.is_file(), f'路径类型异常 {p}')
    with p.open('rb') as f:
        return sha(f)


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def split_db(path):
    records = path.read_bytes().split(b'\n\n')
    tool, = [r for r in records if b'\nP:meizu20-tools\n' in r]
    return tool


def preserve_toolbox(root, new):
    # Keep the running toolbox, including its database record, scripts and triggers.
    local = split_db(root/DB)
    shipped = split_db(new/DB)
    (new/DB).write_bytes((new/DB).read_bytes().replace(shipped, local, 1))
    with tarfile.open(root/SCRIPTS) as old, tarfile.open(new/SCRIPTS) as target, \
            tarfile.open(new/'merged.tar.gz', 'w:gz') as merged:
        for archive in (target, old):
            for member in archive:
                if member.name.startswith('meizu20-tools-') == (archive is old):
                    require(member.isfile() and '/' not in member.name, 'APK 脚本索引异常')
                    merged.addfile(member, archive.extractfile(member))
    os.replace(new/'merged.tar.gz', new/SCRIPTS)
    (new/SCRIPTS).chmod(0o644)
    def key(record):
        return next(line[2:]+b' ' for line in record.splitlines() if line.startswith(b'C:'))
    keep = [line for line in (root/TRIGGERS).read_bytes().splitlines(True) if line.startswith(key(local))]
    other = [line for line in (new/TRIGGERS).read_bytes().splitlines(True) if not line.startswith(key(shipped))]
    (new/TRIGGERS).write_bytes(b''.join(other + keep))


def clone_file(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        dst.symlink_to(os.readlink(src))
    else:
        shutil.copy2(src, dst)
        st = src.stat()
        os.chown(dst, st.st_uid, st.st_gid)
        dst.chmod(stat.S_IMODE(st.st_mode))


def inspect_or_prepare(root, folder, stage, expected=None):
    tx = STATE/'transaction'
    require(not os.path.lexists(MARK) and not os.path.lexists('/etc/system-update'), '已有离线任务')
    if tx.exists():
        require((tx/'state').read_text() in ('installed','restored'), '已有未完成事务，请查询升级状态')
    require(shutil.disk_usage(root).free >= 6 * GIB, '根分区需要至少 6 GiB 空闲空间')
    boottrial.progress("check")
    sources = planner.source_signatures(folder)
    hashes = archives(folder,expected)
    token = hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    require(expected is None or token == expected, '预检后升级文件已变化，请重新检查')
    with tempfile.TemporaryDirectory(dir=STATE) as td:
        work = Path(td)
        new = work/'new'
        new.mkdir()
        initial_db = identity(root/DB)
        delegated = not stage and expected and worker_entry()
        report = plan(root,folder,work,new,hashes,stage)
        if not stage:
            require(initial_db == identity(root/DB), '分析时软件包数据库已变化')
            planner.cache_checked(work,hashes,folder,sources)
            if delegated:
                data = Path(sys.argv[0]).read_bytes()
                cache = planner.CACHE
                save(cache/'worker.pyz',data)
                info = json.loads((cache/'info').read_text())
                info['worker'] = [initial_db,hashlib.sha256(data).hexdigest(),'kernel-upgrade']
                save(cache/'info',json.dumps(info).encode())
        if report is None:
            return
        require(initial_db == identity(root/DB), '分析时软件包数据库已变化')
        if not stage:
            print('CHECKED=' + token)
            return
        FILES[:] = report['paths']
        preserve_toolbox(root,new)
        original = {name:identity(root/name) for name in FILES}
        updated = {name:identity(new/name) for name in FILES}
        save(work/'plan',json.dumps(report).encode())
        save(work/'updated',json.dumps(updated).encode())
        boottrial.progress("backup")
        for name, val in original.items():
            if val is not None:
                clone_file(root/name, work/'old'/name)
                require(identity(work/'old'/name) == val, '备份失败 ' + name)
        verify(root,original)
        save(work/'original',json.dumps(original).encode())
        save(work/'state',b'prepared')
        os.sync()
        if tx.exists():
            archive = Path(tempfile.mkdtemp(prefix='history-', dir=STATE))
            tx.rename(archive/'transaction')
        work.rename(tx)
        os.sync()


def desired(tx, side):
    return json.loads((tx/('original' if side == 'old' else 'updated')).read_text())


def verify(root, expected):
    require(expected.keys() == set(FILES), '清单不完整')
    for name, value in expected.items():
        p = root/name
        require(p.parent.resolve() == p.parent and identity(p) == value, '文件校验失败 ' + name)


def replace(root, tx, side, name, value):
    dst = root/name
    if value is None:
        dst.unlink(missing_ok=True)
    else:
        with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
            copy = Path(tmp)/'item'
            clone_file(tx/side/name, copy)
            os.replace(copy, dst)


def remove_empty(paths):
    for path in reversed(paths):
        try:
            path.rmdir()
        except OSError as exc:
            if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOENT):
                raise


def apply(root, tx, side):
    require(side in ('old', 'new'), '非法方向')
    prior = 'old' if side == 'new' else 'new'
    src, dst = desired(tx, prior), desired(tx, side)
    verify(root, src)
    verify(tx/prior, src)
    verify(tx/side, dst)
    # Install new library targets before changing links. Drop obsolete files last.
    order = sorted(FILES, key=lambda p: (4 if p == DB else 3 if dst[p] is None else
                                        2 if dst[p].startswith('link:') else 1, p))
    dirs = json.loads((tx/'plan').read_text()).get('directories', [])
    if dirs:
        old, new = (src, dst) if side == 'new' else (dst, src)
        parents = {str(p) for f in FILES if old[f] is None and new[f] is not None
                   for p in Path(f).parents}
        require(dirs == sorted(set(dirs)) and all(
            d.startswith('usr/share/') and d in parents and '..' not in Path(d).parts
            and (root/d).resolve() == root/d for d in dirs), '升级目录清单异常')
    if side == 'old' and dirs:
        owned = json.loads((tx/'created').read_text())
        require(set(owned) <= set(dirs), '升级目录记录异常')
    previous_state = (tx/'state').read_bytes()
    boottrial.progress("apply")
    save(tx/'state', ('applying-' + side).encode())
    changed = []
    created = []
    try:
        if side == 'new':
            for name in dirs:
                path = root/name
                if path.is_dir() and path.resolve() == path:
                    continue
                path.mkdir()
                created.append(path)
                path.chmod(0o755)  # The updater runs with umask 077.
            if dirs:
                save(tx/'created', json.dumps([str(p.relative_to(root)) for p in created]).encode())
        for name in order:
            if src[name] != dst[name]:
                changed.append(name)
                replace(root, tx, side, name, dst[name])
        verify(root, dst)
        os.sync()
    except Exception:
        for name in reversed(changed):
            replace(root, tx, prior, name, src[name])
        remove_empty(created)
        verify(root, src)
        os.sync()
        save(tx/'state', previous_state)
        raise
    if side == 'old' and dirs:
        remove_empty([root/d for d in dirs if d in owned])
    save(tx/'state', b'installed' if side == 'new' else b'restored')


def ours():
    return MARK.is_symlink() and MARK.readlink() == STATE


def queue(tx, side):
    require(not os.path.lexists(MARK) and not os.path.lexists('/etc/system-update'), '已有其他离线更新')
    require(SELF.is_file(), '请用发布的 pyz 工具排队')
    allowed = ('prepared', 'restored') if side == 'new' else ('installed',)
    require((tx/'state').read_text() in allowed, '事务状态不匹配')
    verify(Path('/'), desired(tx, 'old' if side == 'new' else 'new'))
    for name in ('old','new'):
        verify(tx/name, desired(tx,name))
    require(not os.path.lexists(UNIT) or (not UNIT.is_symlink() and UNIT.read_text() == SERVICE),
            '存在其他版本的更新服务')
    require(not os.path.lexists(WANT) or (WANT.is_symlink() and WANT.readlink() == UNIT), '服务链接冲突')
    save(APP, SELF.read_bytes())
    save(UNIT, SERVICE.encode())
    UNIT.chmod(0o644)
    WANT.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    if not WANT.parent.stat().st_mode & 0o005:
        WANT.parent.chmod(0o755)
    if not WANT.is_symlink():
        WANT.symlink_to(UNIT)
    boottrial.progress("schedule")
    (STATE/'error').unlink(missing_ok=True)
    save(tx/'next', side.encode())
    os.sync()
    MARK.symlink_to(STATE)
    os.sync()
    print('已安排下次启动时' + ('升级' if side == 'new' else '回退') + '。尚未重启，可用 cancel 取消。')


def toolbox_guard(root, tx, action):
    """Do not start another transaction over an interrupted live APK merge."""
    marker = STATE/'toolbox-pending'
    if not os.path.lexists(marker):
        return
    require(not marker.is_symlink(), '工具箱事务指针异常')
    name = marker.read_text()
    require(re.fullmatch(r'toolbox-[a-z0-9_]{8}', name), '工具箱备份目录异常')
    backup = STATE/name
    files = backup/'files'
    require(files.is_dir() and files.resolve()==files, '请保留工具箱备份并检查事务目录')
    phase = (files/'state').read_text()
    if phase == 'applying-new':
        detail = f'工具箱更新中断，请保留 {backup}，核验备份后恢复，勿重复安装。'
        if action == 'status':
            return detail
        raise ValueError(detail)
    require(phase in ('prepared','installed'), '工具箱事务状态异常')
    FILES[:] = json.loads((files/'plan').read_text())['paths']
    verify(root, desired(files, 'old' if phase=='prepared' else 'new'))
    if phase=='prepared' and (backup/'previous-system').exists():
        require(not os.path.lexists(tx), '已有其他系统事务，保留备份')
        os.replace(backup/'previous-system',tx)
        os.sync()
    marker.unlink()
    os.sync()


def approve_worker(root, folder, hashes):
    # This branch runs only after the separate trust prompt. Never replace
    # files covered by the running slot's boot-time integrity check.
    cache = planner.CACHE
    require(cache.is_dir(), '预检已过期，请重新检查')
    info = json.loads((cache/'info').read_text())
    require(info['hashes']==hashes and all(planner.signature(cache/n)==info['files'][n]
            for n in ('root.ext4','esp.img')), '预检缓存已变化')
    image = cache/'root.ext4'
    pair = planner.inspect_pair(root,image,(cache/'esp.img').read_bytes())
    worker = toolbox.slot_worker(image,pair)
    require(worker, '没有兼容的新版更新程序')
    data, record = worker
    path = cache/'worker.pyz'
    save(path,data)
    path.chmod(planner.metadata(record)[0])
    planner.verify_file(path,record)
    require(archives(folder,toolbox.token(hashes))==hashes and cache.is_dir(), '预检已过期')
    info['worker'] = [identity(root/DB),hashlib.sha256(data).hexdigest(),'check']
    save(cache/'info',json.dumps(info).encode())
    print('已授权新版更新程序，请继续检查原三件套。当前系统未修改。')


def worker_entry():
    return not planner.NURA and re.fullmatch(r'/proc/self/fd/[0-9]+',sys.argv[0])


def dispatch_worker(args, root):
    cache = planner.CACHE
    delegated = worker_entry()
    if planner.NURA or not (delegated or toolbox.installed()):
        return
    eligible = args.checked and args.action in ('check','kernel-upgrade') and cache.is_dir()
    if not eligible:
        require(not delegated, '更新授权已过期，请重新检查')
        return
    info = json.loads((cache/'info').read_text())
    if 'worker' not in info:
        require(not delegated, '更新授权已变化，请重新检查')
        return
    require(boottrial.running() and boottrial.status()[0]=='trial-active'
            and not boottrial.interrupted(), '独立槽状态已变化')
    require(args.checked==toolbox.token(info['hashes']) and
            archives(args.folder or Path.cwd(),args.checked)==info['hashes'], '请重新检查原三件套')
    # execv releases the previous lock. Check the inherited file and
    # authorization again after the new process has acquired the lock.
    path = Path(sys.argv[0]) if delegated else cache/'worker.pyz'
    require(cache.is_dir() and all(planner.signature(cache/n)==info['files'][n]
            for n in ('root.ext4','esp.img')), '预检缓存已变化')
    with path.open('rb') as stream:
        require(info['worker']==[identity(root/DB),hashlib.file_digest(stream,'sha256').hexdigest(),args.action],
                '更新程序、系统或授权步骤已变化，请重新检查')
        if delegated:
            return
        # Keep the ZIP readable after reuse() consumes the cache.
        stream.seek(0)
        os.set_inheritable(stream.fileno(),True)
        os.execv(sys.executable,[sys.executable,'-IB',f'/proc/self/fd/{stream.fileno()}',*sys.argv[1:]])


def update_toolbox(root, folder, checked):
    tx = STATE/'transaction'
    require(not os.path.lexists(MARK) and not os.path.lexists('/etc/system-update'), '已有离线任务')
    require(not tx.exists() or ((tx/'state').read_text() in ('installed','restored')
            and not (tx/'next').exists()), '请先完成当前升级事务')
    require(shutil.disk_usage(root).free >= 6*GIB, '根分区需要至少 6 GiB 空闲空间')
    hashes = archives(folder,checked)
    require(checked and checked == toolbox.token(hashes), '三件套已变化，请重新检查')
    if boottrial.running():
        require(not planner.NURA and boottrial.status()[0]=='trial-active'
                and not boottrial.interrupted(), '请先处理独立槽任务')
        return approve_worker(root,folder,hashes)
    with tempfile.TemporaryDirectory(dir=STATE) as tmp:
        work = Path(tmp)
        esp = toolbox_unpack(folder, hashes, work)
        image = work/'root.ext4'
        initial = {n:identity(root/n) for n in (DB,SCRIPTS,TRIGGERS)}
        info = toolbox.candidate(root,image,esp)
        require(info is not None, '无需更新工具箱，请重新检查')
        FILES[:] = toolbox.extract(root,image,work,info,preserve_toolbox)
        image.unlink()
        shutil.rmtree(work/'source')
        old, new = {}, {}
        for name in FILES:
            if name not in initial:
                toolbox.verify_file(root/name,info[1].get(name))
            old[name] = identity(root/name)
            new[name] = identity(work/'new'/name)
            if old[name] is not None:
                clone_file(root/name,work/'old'/name)
        require(all(old[n] == v for n,v in initial.items()), '软件包数据库已变化')
        for name, data in [('original',old),('updated',new),('plan',dict(paths=FILES,archives=hashes))]:
            save(work/name,json.dumps(data).encode())
        save(work/'state',b'prepared')
        backup = Path(tempfile.mkdtemp(prefix='toolbox-',dir=STATE))
        slot = backup/'files'
        os.replace(work,slot)
        os.sync()
        marker = STATE/'toolbox-pending'
        save(marker,backup.name.encode())
        # The system transaction includes APK metadata. Never offer a stale rollback.
        if tx.exists():
            os.replace(tx,backup/'previous-system')
        try:
            apply(root,slot,'new')
        except Exception:
            if (slot/'state').read_text() == 'prepared' and (backup/'previous-system').exists():
                os.replace(backup/'previous-system',tx)
            raise
        marker.unlink()
        os.sync()
        if (root/'run/systemd/system').is_dir():
            for args in (['daemon-reload'],['try-restart','ringlight-sensor.service']):
                subprocess.run(['/usr/bin/systemctl',*args],check=False,timeout=30)
        print('工具箱已更新至 ' + info[3] + '，尚未安排系统升级。')


def dry_run(folder, action):
    sizes = {}
    for member in planner.archive_members(folder, dry=True):
        archive = folder / (member + ".zip")
        require(archive.is_file() and not archive.is_symlink(), "缺少 " + archive.name)
        with zipfile.ZipFile(archive) as z:
            require(z.namelist() == [member], "ZIP 内容与文件名不匹配")
            size = z.getinfo(member).file_size
            require(size > 0, "空镜像")
            if member.endswith(".esp.img"):
                require(size == 100 * 1024**2, "ESP 大小异常")
            if member.endswith(".mu.img"):
                require(size == planner.MU_SIZE, "Mu 大小异常")
            sizes[member] = size
    steps = ["verify hashes", "unpack", "check compatibility and space"]
    if action == "kernel-upgrade":
        steps += ["stage system and modules", "verify boot layouts", "select trial boot"]
    elif action == "upgrade":
        steps += ["back up changed files", "stage changes", "schedule offline install"]
    elif action == "trial-check":
        steps += ["validate trial boot layouts"]
    print(json.dumps(dict(mode="archive-metadata-only", action=action, sizes=sizes,
                          free_bytes=shutil.disk_usage("/").free, steps=steps)))


@contextmanager
def action_report(action):
    if action in ("status", "expire-cache", "restart"):
        yield
        return
    report = dict(action=action, boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                  started=time.time(), events=[])

    def record(stage):
        report["events"].append(dict(stage=stage, time=time.time()))
        try:
            save(STATE / "last-action.json", json.dumps(report).encode())
        except OSError as error:
            print("无法记录升级进度", error.errno, file=sys.stderr)

    boottrial.progress = record
    record("start")
    try:
        yield
    except BaseException:
        record("failed")
        raise
    else:
        record("complete")
    finally:
        boottrial.progress = lambda stage: None


def main():
    parser = argparse.ArgumentParser(description='魅族 20 本地保数据升级',
        epilog='check 只检查，upgrade 准备并安排下次启动升级，status 查看结果，cancel 取消，rollback 安排回退。')
    parser.add_argument('action', choices=['expire-cache','clear-cache','toolbox-update','check','upgrade','prepare','install','rollback','cancel','status','offline','restart',*boottrial.ACTIONS])
    parser.add_argument('--dry-run', action='store_true', help='只读核对三件套目录和 ZIP 元数据，列出后续步骤')
    parser.add_argument('--checked')
    parser.add_argument('--gui', action='store_true')
    parser.add_argument('folder', type=Path, nargs='?')
    args = parser.parse_args()
    if planner.NURA:
        require(args.action in ('check','status','restart','expire-cache','clear-cache',
                                'kernel-upgrade','kernel-resume','trial-check','trial-revert',
                                'trial-discard','discard-incomplete'), 'Nura 只支持独立系统槽')
    if args.dry_run:
        require(args.action in ("check", "trial-check", "upgrade", "kernel-upgrade")
                and not args.gui and not args.checked, "只支持独立检查或升级演练")
        dry_run(args.folder or Path.cwd(), args.action)
        return
    os.umask(0o077)
    os.environ['PATH'] = '/usr/bin:/usr/sbin:/bin:/sbin'
    root = Path('/')
    tx = STATE/'transaction'
    require(os.geteuid() == 0, '需要管理员权限')
    version((root/planner.RELEASE).read_text())
    if args.gui and args.action == 'upgrade':
        require(args.checked, '请先检查三件套')
    STATE.mkdir(mode=0o700, exist_ok=True)
    require(STATE.resolve() == STATE and STATE.stat().st_uid == 0 and not STATE.stat().st_mode & 0o077,
            '状态目录权限异常')
    with (STATE/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with action_report(args.action):
            execute(args, root, tx)


def execute(args, root, tx):
    planner.expire_cache()
    if args.action=='expire-cache':
        return
    if args.action in ('clear-cache','cancel'):
        planner.clear_cache()
        if args.action=='clear-cache':
            return
    pending_toolbox = toolbox_guard(root, tx, args.action)
    if pending_toolbox:
        print(json.dumps(dict(state='toolbox-interrupted',error=pending_toolbox)) if args.gui else pending_toolbox)
        return
    boottrial.select_slot()
    dispatch_worker(args,root)
    if args.action not in (*boottrial.ACTIONS, 'status','restart','check') and not (
            args.action=='toolbox-update' and boottrial.running()):
        require(not os.path.lexists(boottrial.SLOT) and not boottrial.running(),
                '已有独立启动系统，请先查询升级状态')
    if (args.action in ('status','check') and not os.path.lexists(MARK)
            and not os.path.lexists('/etc/system-update')
            and (not tx.exists() or (tx/'state').read_text() in ('installed','restored'))):
        pending = boottrial.interrupted()
        if pending and (not boottrial.SLOT.exists() or boottrial.status()[0]=='trial-active'):
            detail = boottrial.incomplete_message(pending)
            if args.action == 'check':
                print(detail)
                print('INTERRUPTED')
            else:
                print(json.dumps(dict(state='trial-incomplete',error=detail)) if args.gui else detail)
            return
    if args.action == 'check':
        if boottrial.SLOT.exists() or boottrial.running():
            require(boottrial.status()[0]=='trial-active','请先处理当前升级任务或从默认系统启动')
        inspect_or_prepare(root,args.folder or Path.cwd(),False,args.checked)
        return
    if args.action=='toolbox-update':
        with (root/DB).with_name('lock').open('a') as db_lock:
            fcntl.flock(db_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            update_toolbox(root,args.folder or Path.cwd(),args.checked)
        return
    if args.action=='restart':
        if boottrial.SLOT.exists():
            require(boottrial.status()[0] in ('trial-enabled','trial-return','trial-confirmed'), '当前不应重启')
        else:
            require(ours() and (tx/'next').is_file(),'没有等待重启的升级任务')
        subprocess.run(['/usr/bin/systemctl','reboot'],check=True)
        return
    if args.action in boottrial.ACTIONS:
        require(not os.path.lexists(MARK) and not os.path.lexists('/etc/system-update'), '已有离线任务')
        require(not tx.exists() or (tx/'state').read_text() in ('installed','restored'), '请先处理常规升级事务')
        boottrial.manage(args.action,args.folder,args.checked,preserve_toolbox)
        if args.action=='trial-check':
            return
        if boottrial.SLOT.exists():
            state,detail = boottrial.status()
        else:
            state,detail = 'idle','升级临时文件已清理，请重新选择升级包。'
        print(json.dumps(dict(state=state,error=detail)))
        return
    if args.action=='status' and boottrial.SLOT.exists():
        state,detail = boottrial.status()
        print(json.dumps(dict(state=state,error=detail)) if args.gui else detail)
        return
    if tx.exists() and args.action not in ('prepare','upgrade'):
        FILES[:] = json.loads((tx/'plan').read_text())['paths']
    if args.action == 'status':
        if args.gui:
            print(json.dumps(dict(state=(tx/'state').read_text() if tx.exists() else 'idle',
                                  pending=(tx/'next').read_text() if ours() else '',
                                  error=(STATE/'error').read_text() if (STATE/'error').exists() else '')))
            return
        print((tx/'state').read_text() if tx.exists() else '尚未准备')
        if ours():
            print('等待重启', (tx/'next').read_text())
        if (STATE/'error').exists():
            print((STATE/'error').read_text())
    elif args.action in ('prepare','upgrade'):
        inspect_or_prepare(root,args.folder or Path.cwd(),True,args.checked)
        if args.action == 'upgrade':
            queue(tx, 'new')
        else:
            print('准备完成。执行 install 安排升级。')
    elif args.action in ('install','rollback'):
        queue(tx, 'new' if args.action == 'install' else 'old')
    elif args.action == 'cancel':
        require(ours(), '没有本工具安排的更新')
        MARK.unlink()
        (tx/'next').unlink(missing_ok=True)
        os.sync()
        print('已取消下次启动任务，保留暂存及备份')
    elif args.action == 'offline':
        if not ours():
            return
        require(os.getppid() == 1 and os.environ.get('INVOCATION_ID') and SELF == APP,
                '只能由离线更新服务执行')
        MARK.unlink()
        os.sync()
        try:
            side = (tx/'next').read_text()
            require(side in ('old', 'new'), '非法方向')
            (tx/'next').unlink()
            allowed = ('prepared','restored') if side == 'new' else ('installed',)
            require((tx/'state').read_text() in allowed, '事务已变化')
            apply(root, tx, side)
            (STATE/'error').unlink(missing_ok=True)
        except Exception as exc:
            save(STATE/'error', str(exc).encode())
            raise


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        sys.exit('升级工具：' + str(exc))
