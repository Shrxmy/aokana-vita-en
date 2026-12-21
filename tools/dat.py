"""Sprite's Aokana .dat archives (system.dat, voice.dat ...). Cipher ported from DarkKowalski/aokana (src/Extractor.cs)."""
import struct, sys
from pathlib import Path

def table(k):
    k &= 0xFFFFFFFF; n1 = (k * 7391 + 42828) & 0xFFFFFFFF; n2 = (n1 << 7 ^ n1) & 0xFFFFFFFF; t = bytearray(256)
    for i in range(256):
        n3 = (n1 - k + n2) & 0xFFFFFFFF; n2 = (n3 + 56) & 0xFFFFFFFF; n4 = (n3 * (n2 & 239)) & 0xFFFFFFFF
        t[i] = n4 & 0xFF; n1 = n4 >> 1
    return t


def crypt(b, k):
    t = table(k)
    return bytes((((c ^ t[i % 253]) + t[i % 59]) & 0xFF) ^ 153 for i, c in enumerate(b))  # PC adds 3 and uses i % 89; the Switch build drops the +3 and uses 59

def entries(path):
    f = open(path, 'rb'); head = f.read(1024)
    n = sum(struct.unpack_from('<I', head, i * 4)[0] for i in range(4, 255)) & 0xFFFFFFFF
    toc = crypt(f.read(16 * n), struct.unpack_from('<I', head, 212)[0])
    plen = struct.unpack_from('<I', toc, 12)[0] - (1024 + 16 * n)
    paths = crypt(f.read(plen), struct.unpack_from('<I', head, 92)[0])
    start = 0
    for i in range(n):
        size, noff, key, pos = struct.unpack_from('<IIII', toc, 16 * i)
        end = paths.index(b'\0', noff)
        yield paths[start:end].decode('ascii', 'replace'), pos, size, key
        start = end + 1

if __name__ == '__main__':
    cmd, path = sys.argv[1:3]
    if cmd == 'ls':
        for name, pos, size, key in entries(path): print(size, name)
    elif cmd == 'x':  # x <dat> <out dir> [name prefix]
        out, flt = Path(sys.argv[3]), (sys.argv[4] if len(sys.argv) > 4 else '')
        f = open(path, 'rb')
        for name, pos, size, key in entries(path):
            if not name.lower().startswith(flt.lower()): continue
            f.seek(pos); p = out / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(crypt(f.read(size), key))
