"""Preflight and extract only the toolbox owned by a matching Marathon image."""
import hashlib
import json
import re
import subprocess
import uuid
import zipfile

from planner import (BOOT, DB, RELEASE, TOOL, SCRIPTS, TRIGGERS, inventory, version,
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


def candidate(root, image, esp):
    target = version(image_read(image, RELEASE).decode())
    current = version((root/RELEASE).read_text())
    require(target > current, '请选择比当前系统更新的镜像')
    old, local_files, _ = inventory((root/DB).read_bytes())
    db = image_read(image, DB)
    new, system_files, _ = inventory(db)
    a, local = revision(old[TOOL])
    b, shipped = revision(new[TOOL])
    print(f'系统 {current} → {target} · 工具箱 {local} → 镜像内 {shipped}', flush=True)
    if b <= a:
        return None
    with image.open('rb') as stream:
        stream.seek(1128)
        ident = str(uuid.UUID(bytes=stream.read(16))).encode()
    require(b'root=UUID='+ident+b' ' in esp and b'UUID='+ident+b' / ext4' in image_read(image,'etc/fstab'),
            'ESP 与根镜像不配套')
    for name in BOOT:
        require(image_read(image,name) in esp, 'ESP 与根镜像不配套 ' + name)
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


def offer(root, image, esp, hashes, stage):
    if not candidate(root, image, esp):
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
        require(app.read('resume-protocol') == b'1' and app.testzip() is None,
                '新版工具箱不支持继续预检')
    return sorted(before.keys() | after.keys() | {DB, SCRIPTS, TRIGGERS})
