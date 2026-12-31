"""Preflight and extract only the toolbox owned by a matching Marathon image."""
import hashlib
import json
import io
import sys
from pathlib import Path
import re
import subprocess
import zipfile

from planner import (DB, TOOL, SCRIPTS, TRIGGERS, inspect_pair, verify_updater,
                     require, image_read, metadata, verify_file, toolbox_compatibility)


def revision(record):
    value, = re.findall(r'^V:(.+)$', record, re.M)
    match = re.fullmatch(r'(\d+(?:\.\d+)*)-r(\d+)', value)
    require(match, '无法安全比较工具箱版本 ' + value)
    parts = list(map(int, match[1].split('.')))
    while len(parts) > 1 and not parts[-1]:
        parts.pop()
    return (parts, int(match[2])), value


def manifest(record):
    require('A:aarch64' in record.splitlines(), '工具箱架构不匹配')
    files = {}
    for line in record.splitlines():
        if line.startswith('F:'):
            directory = line[2:]
        elif line.startswith('R:'):
            path = directory + '/' + line[2:]
            require(re.fullmatch(r'usr/[\w./@+-]+', path, re.ASCII)
                    and not {'', '.', '..'}.intersection(path.split('/'))
                    and path not in files, '工具箱路径异常 ' + path)
            files[path] = ['f:S'] if 'f:S' in record.splitlines() else []
        elif line.startswith(('a:', 'Z:')):
            files[path].append(line)
    for rec in files.values():
        require(metadata(rec)[0] in (0o644, 0o755), '工具箱文件类型不支持')
    return files


def candidate(root, image, esp, pair=None):
    current,target,(old,local_files,_),(new,system_files,_),db,_ = pair or inspect_pair(root,image,esp)
    a, local = revision(old[TOOL])
    b, shipped = revision(new[TOOL])
    print(f'系统 {current} → {target} · 工具箱 {local} → 镜像内 {shipped}', flush=True)
    if b <= a:
        return None
    toolbox_compatibility(new[TOOL], old, announce=False)
    toolbox_compatibility(new[TOOL], new, announce=False)
    before, after = manifest(old[TOOL]), manifest(new[TOOL])
    names = before.keys() | after.keys()
    require(not names.intersection(local_files) and not names.intersection(system_files),
            '工具箱与系统文件归属冲突')
    require({'usr/bin/ringlight-gui','usr/libexec/meizu20-update.pyz',
             'usr/share/ringlight/marathon/SelfCheckView.qml'} <= after.keys(), '目标工具箱缺少升级组件')
    for name in names:
        path = root/name
        require(name in before or name.startswith(('usr/share/ringlight/','usr/lib/ringlight/')),
                '新工具箱需要额外安装路径 ' + name)
        require(path.parent.resolve() == path.parent and path.parent.is_dir(), '目录不兼容 ' + name)
        verify_file(path, before.get(name))
    return db, before, after, shipped


def token(hashes):
    return hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()


UPDATER = 'usr/libexec/meizu20-update.pyz'


def slot_worker(image, pair):
    old, new = pair[2][0], pair[3][0]
    if revision(new[TOOL])[0] <= revision(old[TOOL])[0]:
        return None
    data = image_read(image, UPDATER)
    with zipfile.ZipFile(io.BytesIO(data)) as app:
        verify_updater(app)
        if 'slot-protocol' not in app.namelist():
            return None
        require(app.read('slot-protocol') == b'1' and app.read('distribution') == b'marathon',
                '独立槽更新协议不匹配')
    for packages in (old,new):
        toolbox_compatibility(new[TOOL],packages,announce=False)
    record = manifest(new[TOOL]).get(UPDATER)
    require(record and UPDATER not in pair[3][1], '升级程序归属异常')
    return data, record


def installed():
    return Path(sys.argv[0]) == Path('/')/UPDATER


def offer(root, image, esp, hashes, stage, pair):
    if not candidate(root, image, esp, pair):
        return False
    require(not stage, '镜像包含新版工具箱，请先检查并更新工具箱')
    print('发现新版工具箱。仅在确认三件套来源可信后更新，更新后重新打开并继续检查。')
    print('TOOLBOX=' + token(hashes))
    return True


def extract(root, image, work, info, preserve):
    db, before, after, shipped = info
    source, new = work/'source', work/'new'
    for name in (DB, SCRIPTS, TRIGGERS):
        for directory in (source, new):
            (directory/name).parent.mkdir(parents=True, exist_ok=True)
        (source/name).write_bytes(db if name == DB else image_read(image,name))
        (new/name).write_bytes((root/name).read_bytes())
        (new/name).chmod(0o644)
    # Merge in the opposite direction from a system upgrade.
    preserve(source, new)
    commands = []
    for name in sorted(after):
        (new/name).parent.mkdir(parents=True, exist_ok=True)
        commands.append(f'dump /{name} {name}\n')
    subprocess.run(['debugfs','-f','-',image], cwd=new, input=''.join(commands),
                   text=True, capture_output=True, check=True)
    for name, record in after.items():
        path = new/name
        require(path.is_file() and not path.is_symlink(), '提取工具箱失败 ' + name)
        path.chmod(metadata(record)[0])
        verify_file(path,record)
    with zipfile.ZipFile(new/'usr/libexec/meizu20-update.pyz') as app:
        verify_updater(app)
    return sorted(before.keys() | after.keys() | {DB, SCRIPTS, TRIGGERS})
