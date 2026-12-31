"""A confirmation consumes an unchanged checked image exactly once."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'packaging/packages/meizu20-tools'))
import planner as p
import toolbox

with TemporaryDirectory() as td, patch.object(p.subprocess,'run'):
    folder = Path(td)
    p.CACHE = folder/'checked-image'
    source = folder/'meizu20-duranium-20261230-abcdef0.root.ext4.zst.zip'
    for ext in ('mu.img','esp.img','root.ext4.zst'):
        (folder/f'meizu20-duranium-20261230-abcdef0.{ext}.zip').write_bytes(b'test')
    hashes = p.archives(folder)
    token = toolbox.token(hashes)
    def store(sources=None):
        for name in ('esp.img','root.ext4'):
            (folder/name).write_text(name)
        p.cache_checked(folder,hashes,folder,sources)
    store()
    with patch.object(p.hashlib,'file_digest',side_effect=AssertionError('hashed twice')):
        assert p.archives(folder,token)==hashes
        assert p.unpack(folder,hashes,folder)==b'esp.img'
        assert (folder/'root.ext4').read_bytes()==b'root.ext4' and not p.CACHE.exists()
    store()
    (p.CACHE/'root.ext4').write_bytes(b'wrong')
    try:
        p.reuse(folder,hashes)
        raise AssertionError('mutation')
    except ValueError:
        assert not p.CACHE.exists()
    store()
    source.write_bytes(b'changed')
    try:
        p.archives(folder,token)
        raise AssertionError('changed source')
    except ValueError:
        assert not p.CACHE.exists()
    store()
    sources = p.source_signatures(folder)
    source.write_bytes(b'replaced while checking')
    try:
        store(sources)
        raise AssertionError('source changed before publishing cache')
    except ValueError:
        assert not p.CACHE.exists()
    store()
    with patch.object(p.time,'clock_gettime',return_value=10**12):
        p.expire_cache()
        assert not p.CACHE.exists()
print('PASS: reuse, changed ZIP, changed cache, expiry')
