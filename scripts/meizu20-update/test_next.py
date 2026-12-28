"""Generate a disposable later build for repeat-update testing only."""
import base64
import hashlib
from pathlib import Path
import subprocess
import zipfile


def next_build(base, image, read):
    work = base/'synthetic'
    work.mkdir()
    root = work/'root.ext4'
    subprocess.run(['cp','--reflink=auto',image,root],check=True)
    db = 'usr/lib/apk/db/installed'
    app = 'usr/share/marathon-apps/gallery/manifest.json'
    old = read(image,app)
    new = old+b'\n'
    def tag(data):
        return b'Z:Q1'+base64.b64encode(hashlib.sha1(data).digest())
    updates = {app:new, db:read(image,db).replace(tag(old),tag(new))}
    for name in ('usr/lib/os-release',
                 'usr/lib/confexts/duranium-base-config/etc/extension-release.d/extension-release.duranium-base-config'):
        updates[name] = read(image,name).replace(b'26122802', b'26122905')
    for name,data in updates.items():
        (work/'item').write_bytes(data)
        subprocess.run(['debugfs','-w','-f','-',root],cwd=work,check=True,
                       input=f'rm /{name}\nwrite item /{name}\n',text=True,capture_output=True)
        assert read(root,name)==data
    subprocess.run(['zstd','-T3','-1','-q',root],check=True)
    for suffix in ('root.ext4.zst','mu.img','esp.img'):
        name = 'meizu20-duranium-20261229-abcdef0.'+suffix
        src = work/suffix if suffix.startswith('root') else next(image.parent.glob('*.'+suffix))
        with zipfile.ZipFile(work/(name+'.zip'),'w') as archive:
            archive.write(src,name)
    return work,app,new
