"""Read a Switch NSP (PFS0) with the user's own keys: list it, decrypt NCAs, dump a RomFS.
Format notes follow switchbrew.org (NCA, PFS0, RomFS pages); hactool by SciresM is the reference implementation."""
import struct, sys
from pathlib import Path
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

def keys(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        if '=' in line:
            k, v = (s.strip() for s in line.split('=', 1))
            out[k.lower()] = bytes.fromhex(v)
    return out

def pfs0(f, base=0):
    f.seek(base); magic, n, strsz, _ = struct.unpack('<4sIII', f.read(16)); assert magic == b'PFS0', magic
    ents = [struct.unpack('<QQII', f.read(24)) for _ in range(n)]; names = f.read(strsz)
    data = base + 16 + 24 * n + strsz
    return {names[no:names.index(b'\0', no)].decode(): (data + off, size) for off, size, no, _ in ents}

def ecb(key, data):
    d = Cipher(algorithms.AES(key), modes.ECB()).decryptor(); return d.update(data) + d.finalize()

def xts_header(key, raw):
    # Nintendo's XTS uses a big-endian sector number as the tweak, which is why hactool doesn't just call a stock XTS
    out = b''
    for s in range(len(raw) // 0x200):
        d = Cipher(algorithms.AES(key), modes.XTS(s.to_bytes(16, 'big'))).decryptor()
        out += d.update(raw[s * 0x200:(s + 1) * 0x200]) + d.finalize()
    return out

class NCA:
    def __init__(self, f, off, ks, tks):
        self.f, self.off = f, off
        f.seek(off); h = xts_header(ks['header_key'], f.read(0xC00)); self.h = h
        assert h[0x200:0x204] in (b'NCA3', b'NCA2'), h[0x200:0x204]
        self.ctype = h[0x205]; self.tid = struct.unpack('<Q', h[0x210:0x218])[0]
        gen = max(h[0x206], h[0x220]); gen = gen - 1 if gen else 0
        rights = h[0x230:0x240]
        if any(rights):
            etk = tks[rights.hex()]; self.key = ecb(ks[f'titlekek_{gen:02x}'], etk)
        else:
            kak = ks[f'key_area_key_application_{gen:02x}']; self.key = ecb(kak, h[0x300:0x340])[0x20:0x30]
        self.sections = []
        for i in range(4):
            start, end = struct.unpack('<II', h[0x240 + i * 16:0x248 + i * 16])
            if end: self.sections.append((i, start * 0x200, (end - start) * 0x200, h[0x400 + i * 0x200:0x600 + i * 0x200]))

    def read(self, sec, pos, size):
        i, sstart, ssize, fs = self.sections[sec]
        ctr_hi = fs[0x140:0x148][::-1]  # section CTR (generation + secure value), stored little-endian
        a = (pos // 16) * 16; skip = pos - a; n = ((skip + size + 15) // 16) * 16
        self.f.seek(self.off + sstart + a); raw = self.f.read(n)
        ctr = ctr_hi + ((sstart + a) >> 4).to_bytes(8, 'big')
        d = Cipher(algorithms.AES(self.key), modes.CTR(ctr)).decryptor()
        return (d.update(raw) + d.finalize())[skip:skip + size]

def romfs(nca, sec):
    fs = nca.sections[sec][3]
    assert fs[3] == 3, 'not a RomFS section'  # fs_type 0 = RomFS, hash type 3 = IVFC
    lvl6 = struct.unpack('<Q', fs[0x8 + 0x10 + 5 * 0x18:0x8 + 0x10 + 5 * 0x18 + 8])[0]  # IVFC level 6 (data) offset
    hdr = nca.read(sec, lvl6, 0x50); v = struct.unpack('<10Q', hdr)
    dirs = nca.read(sec, lvl6 + v[3], v[4]); files = nca.read(sec, lvl6 + v[7], v[8]); data = lvl6 + v[9]
    def dname(o):
        parent, _, _, _, _, nl = struct.unpack('<IIIIII', dirs[o:o + 24]); name = dirs[o + 24:o + 24 + nl].decode()
        return name if o == 0 else (dname(parent) + '/' + name).lstrip('/')
    o = 0
    while o < len(files):
        parent, _, foff, fsize, _, nl = struct.unpack('<IIQQII', files[o:o + 32])
        yield (dname(parent) + '/' + files[o + 32:o + 32 + nl].decode()).lstrip('/'), data + foff, fsize
        o += (32 + nl + 3) & ~3

if __name__ == '__main__':
    cmd, nsp, kdir = sys.argv[1:4]
    ks, tks = keys(Path(kdir) / 'prod.keys'), keys(Path(kdir) / 'title.keys')
    f = open(nsp, 'rb'); top = pfs0(f)
    for name, (o, sz) in top.items():  # the NSP's own ticket: title key sits at 0x180 of a common ticket
        if name.endswith('.tik'):
            f.seek(o); t = f.read(sz); tks.setdefault(name[:32].lower(), t[0x180:0x190])
    if cmd == 'ls':
        for name, (o, s) in top.items():
            line = f'{s:>12} {name}'
            if name.endswith('.nca'):
                n = NCA(f, o, ks, tks); line += f'  type={n.ctype} tid={n.tid:016x} sections={[(i, s) for i, _, s, _ in n.sections]}'
            print(line)
    elif cmd == 'romfs':  # romfs <nsp> <keys> <nca name> <out dir> [prefix filter]
        name, out = sys.argv[4], Path(sys.argv[5]); flt = sys.argv[6] if len(sys.argv) > 6 else ''
        n = NCA(f, top[name][0], ks, tks)
        sec = next(i for i, (_, _, _, fs) in enumerate(n.sections) if fs[3] == 3)
        for path, off, size in romfs(n, sec):
            if not path.startswith(flt): continue
            print(size, path)
            if out.name != '-':
                p = out / path; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(n.read(sec, off, size))
