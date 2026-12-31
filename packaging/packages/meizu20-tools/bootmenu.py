"""Stage a new Mu menu on a copy of a checked FAT32 volume.

The original EFI, initramfs and device tree are never recycled. Rotate
three short names, keeping both entries in the live menu intact until
the new menu can be published with one directory block write.
"""
import re
import struct
from planner import PROFILE, TITLE, require

BLOCK = 4096
NAMES = ('sysa', 'sysb', 'trial')
MENU = b'BOOT~1  CON'


class Volume:
    def __init__(self, data):
        require(len(data)>=512, '启动分区数据不完整')
        self.buf = bytearray(data)
        sector, sectors, reserved, count = struct.unpack_from('<HBHB', data, 11)
        total, length = struct.unpack_from('<II', data, 32)
        require(sector == 512 and sectors in (1,2,4,8) and count == 2 and
                total*sector == len(data) and data[510:512] == b'\x55\xaa' and
                data[82:90] == b'FAT32   ', '启动区不是支持的 FAT32 文件系统')
        self.size = sector*sectors
        self.tables = (reserved*sector, (reserved+length)*sector)
        self.start = (reserved+2*length)*sector
        self.limit = 2+(len(data)-self.start)//self.size
        self.info = struct.unpack_from('<H',data,48)[0]*sector
        a,b = self.tables
        require(0 < self.info < a and data[self.info:self.info+4]==b'RRaA' and
                65525 <= self.limit <= length*sector//4 and data[a:b]==data[b:self.start],
                '启动区分配表或空间信息异常')
        root = self.directory(self.u32(44))
        nura = root[b'NURA       ']
        require(self.buf[nura+11] & 16, '缺少启动目录')
        self.directory_cluster = self.cluster(nura)
        self.files = self.directory(self.directory_cluster)
        self.menu = self.files[MENU]
        lfn = data[self.menu-32:self.menu]
        require(lfn[11]==15 and (lfn[1:11]+lfn[14:26]+lfn[28:32]).decode('utf-16le').split('\0')[0].lower()=='boot.conf',
                '无法识别启动菜单文件')
        self.publish = self.menu//BLOCK*BLOCK

    def u32(self, pos):
        return struct.unpack_from('<I', self.buf, pos)[0]

    def cluster(self, pos):
        return struct.unpack_from('<H',self.buf,pos+20)[0]*65536 + struct.unpack_from('<H',self.buf,pos+26)[0]

    def offset(self, c):
        return self.start+(c-2)*self.size

    def chain(self, first):
        seen = set()
        while first < 0xffffff8:
            require(2 <= first < self.limit and first not in seen, '启动区文件链异常')
            seen.add(first)
            yield first
            first = self.u32(self.tables[0]+first*4) & 0xfffffff

    def directory(self, first):
        result = {}
        for c in self.chain(first):
            for p in range(self.offset(c),self.offset(c)+self.size,32):
                if not self.buf[p]:
                    return result
                if self.buf[p]!=229 and self.buf[p+11]!=15:
                    key = bytes(self.buf[p:p+11])
                    require(key not in result, '启动目录重名')
                    result[key] = p
        return result

    def read(self, pos):
        size = self.u32(pos+28)
        chunks = [self.buf[self.offset(c):self.offset(c)+self.size] for c in self.chain(self.cluster(pos))]
        require(0 < size <= len(chunks)*self.size, '启动文件长度错误')
        return b''.join(chunks)[:size]

    def link(self, c, value):
        for t in self.tables:
            struct.pack_into('<I',self.buf,t+c*4,value)

    def put(self, name, data):
        if name in self.files:
            pos = self.files[name]
            require(self.buf[pos+11]==32 and self.buf[pos-21]!=15, '无法复用非升级文件')
            for c in list(self.chain(self.cluster(pos))):
                self.link(c,0)
        else:
            start = self.offset(self.directory_cluster)
            pos = next((p for p in range(start,start+self.size,32) if self.buf[p]==0),None)
            require(pos is not None, '启动目录没有足够的空项')
            self.files[name] = pos
        require(pos//BLOCK*BLOCK == self.publish, '菜单与暂存目录项不在同一写入块')
        needed = (len(data)+self.size-1)//self.size
        clusters = []
        for c in range(2,self.limit):
            if self.u32(self.tables[0]+4*c)==0:
                clusters.append(c)
                if len(clusters)==needed:
                    break
        require(needed and len(clusters)==needed, '启动分区可用空间不足')
        first = clusters[0]
        for i,c in enumerate(clusters):
            self.link(c,clusters[i+1] if i+1<needed else 0xfffffff)
            off = self.offset(c)
            chunk = data[i*self.size:(i+1)*self.size]
            self.buf[off:off+len(chunk)] = chunk
        self.buf[pos:pos+32] = self.buf[self.menu:self.menu+32]
        self.buf[pos:pos+11] = name
        struct.pack_into('<H',self.buf,pos+20,first>>16)
        struct.pack_into('<HI',self.buf,pos+26,first&65535,len(data))
        require(self.read(pos)==data, '暂存启动文件校验失败')
        return pos

    def layouts(self, name, payloads, menu):
        def key(ext):
            return (name.upper().ljust(8)+ext).encode()
        for ext,data in zip(('EFI','DTB','IMG'),payloads,strict=True):
            self.put(key(ext),data)
        other = self.put(key('CFG'),menu)
        free = [c for c in range(2,self.limit) if not self.u32(self.tables[0]+4*c)]
        require(free, '启动区空间不足')
        struct.pack_into('<II', self.buf,self.info+488,len(free),free[0])
        yield 'staged', bytes(self.buf)
        for off,n in ((20,2),(26,6)):
            a,b = (slice(p+off,p+off+n) for p in (self.menu,other))
            self.buf[a],self.buf[b] = self.buf[b],self.buf[a]
        require(self.read(self.menu)==menu, '启动菜单校验失败')
        yield 'confirmed', bytes(self.buf)


def parse(vol):
    raw = vol.read(vol.menu).decode()
    require(len(raw)<16384 and '\0' not in raw, '启动菜单异常')
    parts = re.split(r'(?m)^\[([0-9]+)\]\s*$',raw)
    default, = re.findall(r'(?m)^default=([0-9]+)$',parts[0])
    sections = dict(zip(parts[1::2],parts[2::2]))
    require(all(not line or line.startswith('#') or line=='default='+default
                for line in parts[0].splitlines()), '菜单头包含未知指令')
    require(len(sections)*2+1==len(parts) and set(sections) in ({'0','1'}, {'0','1','2'})
            and default in ('0','2') and default in sections, '无法识别当前 Mu 菜单')
    return raw,sections[default].strip(),sections['1'].strip()


def spare(vol):
    raw,_,_ = parse(vol)
    for name in NAMES:
        if ('\\nura\\'+name+'.') not in raw.lower():
            return name
    raise ValueError('没有可用的升级槽')


def fields(section):
    lines = section.splitlines()
    result = dict(line.split('=', 1) for line in lines)
    require(len(result)==len(lines) and set(result) in
            ({'title','kernel','cmdline'}, {'title','kernel','initrd','cmdline'}),
            '启动项有重复或未知字段')
    return result


def arguments(section, root_id, active):
    entry = fields(section)
    args = entry['cmdline'].split()
    expected = ['root=UUID='+root_id, PROFILE+'.boot=1', PROFILE+'.entry='+('2' if active else '0'),
                'init='+('/no-init-without-trial-ramdisk' if active else '/usr/lib/systemd/systemd')]
    for item in expected:
        prefix = item.split('=')[0]+'='
        require([a for a in args if a.startswith(prefix)]==[item], '启动参数异常 '+prefix)
    other = 'marathon' if PROFILE=='nura' else 'nura'
    require(not any(a.startswith((other+'.', 'rdinit=')) for a in args), '混用发行版或启动参数')
    slots = [a for a in args if a.startswith(PROFILE+'.slot=')]
    if active:
        name, = [n for n in NAMES if entry['kernel']=='\\nura\\'+n+'.efi']
        require(slots==[PROFILE+'.slot='+name] or
                (PROFILE=='marathon' and name=='trial' and not slots), '启动槽标识不匹配')
        require(entry.get('initrd')=='\\nura\\'+name+'.img', '启动归档不匹配')
        dtb = name
    else:
        require(not slots and entry['kernel']==r'\EFI\BOOT\BOOTAA64.EFI' and
                entry.get('initrd')==r'\nura\initramfs.img', '主启动项异常')
        dtb = 'sm8550-meizu-20'
    require([a for a in args if a.startswith('dtb=')]==['dtb=\\nura\\'+dtb+'.dtb'], '设备树路径异常')
    return args


def check_rescue(section):
    entry = fields(section)
    require(entry['kernel']==r'\EFI\BOOT\BOOTAA64.EFI' and 'initrd' not in entry
            and not entry['cmdline'], '救援入口异常')


def check_payloads(vol, root_id, payloads):
    raw, main, rescue = parse(vol)
    require('[2]' not in raw, '升级包包含非原始菜单')
    arguments(main, root_id, False)
    check_rescue(rescue)
    root = vol.directory(vol.u32(44))
    efi = vol.directory(vol.cluster(root[b'EFI        ']))
    boot = vol.directory(vol.cluster(efi[b'BOOT       ']))
    entries = (boot[b'BOOTAA64EFI'], vol.files[b'SM8550~1DTB'], vol.files[b'INITRA~1IMG'])
    for pos, payload in zip(entries, payloads, strict=True):
        require(payload and vol.read(pos)==payload, 'ESP 与根镜像启动文件不配套')


def render(vol, name, current, target, rescue, root_id, active):
    raw,old,recovery = parse(vol)
    require(name==spare(vol), '备用槽与菜单不一致')
    check_rescue(recovery)
    args = arguments(old,root_id,active)
    prefix = '\\nura\\'+name
    args = [a for a in args if not a.startswith(('console=ttyMSM','qcom_geni_serial.con_enabled=',
            PROFILE+'.entry=', PROFILE+'.slot=', 'dtb=', 'init=')) and a!='no_console_suspend']
    require('console=tty1' in args, '缺少显示控制台')
    args += ['init=/no-init-without-trial-ramdisk',PROFILE+'.entry=2',PROFILE+'.slot='+name,'dtb='+prefix+'.dtb']
    old = re.sub(r'(?m)^title=.*$', 'title='+TITLE+' '+current,old)
    recovery = re.sub(r'(?m)^title=.*$', 'title='+TITLE+' rescue '+rescue,recovery)
    return (f'default=2\n[2]\ntitle={TITLE} {target}\nkernel={prefix}.efi\ninitrd={prefix}.img\n'
            f'cmdline={" ".join(args)}\n\n[0]\n{old}\n\n[1]\n{recovery}\n').encode()
