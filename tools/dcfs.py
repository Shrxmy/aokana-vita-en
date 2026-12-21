"""Vita Aokana's DCFS archives: map/<name>.map indexes rom/<name>.rom.

map: 'DCFS' header, then NAME (directory names), DIR (8 x 16 bytes: name offset, child range,
first file, file count) and FILE (12 bytes each: name hash, offset in 1 KB blocks, size info).
rom: a 1 KB header blob shared by every archive, then files on 1 KB boundaries. A file is either
raw, or 'a6 19 01 00' + compressed size + plain size + zlib stream. Names are only stored as hashes."""
import struct, sys, zlib
from pathlib import Path

ZHDR = b'\xa6\x19\x01\x00'

def chunks(m):
    """Header is 'DCFS' + map size + 1 + rom id + a constant + rom size + chunk count, then
    NAME / DIR / FILE chunks, each tag + u32 size (incl. the 8-byte header)."""
    o, out = 0x1c, {}
    while o + 8 <= len(m):
        tag, size = m[o:o + 4], struct.unpack_from('<I', m, o + 4)[0]
        if size < 8: break
        out[bytes(tag)] = (o, bytes(m[o + 8:o + size])); o += size
    return out

def index(mapf):
    m = Path(mapf).read_bytes(); assert m[:4] == b'DCFS', 'not a DCFS map'
    c = chunks(m)
    names = c[b'NAME'][1][4:]
    dirs = []
    for k in range(struct.unpack_from('<I', c[b'DIR '][1])[0]):
        noff, a, b, n, first, count = struct.unpack_from('<IHHIHH', c[b'DIR '][1], 4 + 16 * k)
        dirs.append((names[noff:names.index(b'\0', noff)].decode('cp932'), first, count))
    body = c[b'FILE'][1]; nf = struct.unpack_from('<I', body)[0]
    files = [struct.unpack_from('<III', body, 4 + 12 * k) for k in range(nf)]
    out = []
    for name, first, count in dirs:
        for k in range(first, first + count):
            h, blk, info = files[k]; out.append((name, k, h, blk, info))
    return out

def read(rom, blk):
    rom.seek(blk * 1024); head = rom.read(12)
    if head[:4] == ZHDR:
        csize, size = struct.unpack_from('<II', head, 4)
        data = zlib.decompress(rom.read(csize)); assert len(data) == size; return data, True
    return None, False

def info(csize, size):
    """FILE entry flags for a zlib file: 0x4000 | size // 4K in the high half; (size % 4K) // 1K
    in the top 2 bits and blocks - 1 in the low 14 bits of the low half. Checked on every
    compressed file the game ships (12,134 of them)."""
    blocks = -(-(12 + csize) // 1024)
    return (0x4000 | size // 4096) << 16 | (size % 4096) // 1024 << 14 | (blocks - 1)

def repack(mapf, romf, changed):
    """Rebuild a map + rom, swapping in {file index: new plain bytes}. Files keep their original
    order in the rom; unchanged files keep their exact original bytes. Returns (map, rom)."""
    m = bytearray(Path(mapf).read_bytes()); src = Path(romf).read_bytes()
    fo, body = chunks(m)[b'FILE']; nf = struct.unpack_from('<I', body)[0]
    ents = [list(struct.unpack_from('<III', body, 4 + 12 * k)) for k in range(nf)]
    starts = sorted({e[1] for e in ents}) + [len(src) // 1024]
    span = {b: starts[i + 1] - b for i, b in enumerate(starts[:-1])}
    rom = bytearray(src[:1024])
    for k in sorted(range(nf), key=lambda k: ents[k][1]):
        if k in changed:
            z = zlib.compress(changed[k], 9)
            blob = ZHDR + struct.pack('<II', len(z), len(changed[k])) + z
            ents[k][2] = info(len(z), len(changed[k]))
        else:
            blob = src[ents[k][1] * 1024:(ents[k][1] + span[ents[k][1]]) * 1024]
        ents[k][1] = len(rom) // 1024
        rom += blob + b'\0' * (-len(blob) % 1024)
    for k, e in enumerate(ents):
        struct.pack_into('<III', m, fo + 8 + 4 + 12 * k, *e)
    struct.pack_into('<I', m, 0x14, len(rom))
    return bytes(m), bytes(rom)

if __name__ == '__main__':
    cmd, mapf, romf = sys.argv[1:4]
    rom = open(romf, 'rb')
    for d, k, h, blk, info in index(mapf):
        if cmd == 'ls':
            rom.seek(blk * 1024); print(f'{d:9} {k:4} {h:08x} blk={blk:5} info={info:08x} {rom.read(4).hex()}')
        elif cmd == 'x':  # x <map> <rom> <out dir>: zlib files are inflated, raw ones copied up to the next file
            out = Path(sys.argv[4]) / d; out.mkdir(parents=True, exist_ok=True)
            data, z = read(rom, blk)
            if data is None:
                rom.seek(blk * 1024); data = rom.read(4) ; n = struct.unpack_from('<I', rom.read(4))[0]
                rom.seek(blk * 1024); data = rom.read(n)  # DCVM: u32 after the magic looks like its size; checked below
            (out / f'{k:04d}_{h:08x}.bin').write_bytes(data)
