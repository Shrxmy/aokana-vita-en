"""Aokana's PACK archives and the GXT textures in them (menu graphics, title cards).

PACK: size, data chunk offset, then DATA / OFSB / SIZE / COMP / NAME chunks. COMP is the plain
size << 4, with the low nibble non-zero when the file is a zlib stream. Offsets count from DATA.

.gp: a bare GXT, an atlas that .dcss cuts up. .pic: a PACK of a GXT and a DCPI record that lays
its tiles out: u16 width, height; per axis u8 step, u8 border << 4; u16 columns, rows; then
u16 texture << 2 per cell."""
import struct, sys, zlib
import numpy as np


def read(pack):
    """[(name, plain bytes)] of a PACK. The simple ones hold a single file and no tables."""
    assert pack[:4] == b'PACK', pack[:4]
    base = struct.unpack_from('<I', pack, 8)[0]; assert pack[base:base + 4] == b'DATA'
    t, tab = base + struct.unpack_from('<I', pack, base + 4)[0], {}
    while t + 8 <= len(pack):
        tag, size = pack[t:t + 4], struct.unpack_from('<I', pack, t + 4)[0]
        if size < 8: break
        tab[tag] = pack[t + 8:t + size]; t += size
    if b'OFSB' not in tab: return [(pack[12:base].split(b'\0')[0].decode(), pack[base + 0x80:])]
    n = struct.unpack_from('<I', tab[b'OFSB'])[0]
    ofs, size, comp = (struct.unpack_from(f'<{n}I', tab[c], 4) for c in (b'OFSB', b'SIZE', b'COMP'))
    names = tab[b'NAME'].split(b'\0') if b'NAME' in tab else [b''] * n
    out = []
    for name, o, s, c in zip(names, ofs, size, comp):
        data = pack[base + o:base + o + s]
        if c & 15: data = zlib.decompress(data)
        assert len(data) == c >> 4, name
        out.append((name.decode('cp932'), data))
    return out


def swizzle(w, h):
    """Position in the swizzled data of each pixel of a w x h texture (y takes the lowest bit)."""
    y, x = np.mgrid[:h, :w]; at = np.zeros((h, w), np.int64); n = 0
    for bit in range(16):
        if 1 << bit < h: at |= (y >> bit & 1) << n; n += 1
        if 1 << bit < w: at |= (x >> bit & 1) << n; n += 1
    return at


def textures(gxt):
    """RGBA arrays of a GXT's textures (8-bit palette or 32-bit ARGB, swizzled or linear)."""
    assert gxt[:4] == b'GXT\0', gxt[:4]
    n, data, size, p4, p8 = struct.unpack_from('<5I', gxt, 8); pals = data + size - 1024 * p8
    for k in range(n):
        off, _, pal, _, kind, fmt, w, h = struct.unpack_from('<IIiIIIHH', gxt, 32 + 32 * k)
        assert kind in (0, 0x60000000) and fmt in (0x95001000, 0x0C001000), (hex(kind), hex(fmt))
        argb = lambda o, c: np.frombuffer(gxt, np.uint8, 4 * c, o).reshape(-1, 4)[:, [2, 1, 0, 3]]
        stride = (w + 7) & ~7  # linear rows are padded to 8 pixels
        at = swizzle(w, h) if kind == 0 else np.arange(stride * h).reshape(h, stride)[:, :w]
        if fmt == 0x95001000: px = argb(pals + 1024 * pal, 256)[np.frombuffer(gxt, np.uint8, at.max() + 1, off)]
        else: px = argb(off, at.max() + 1)
        yield px[at]


def picture(pic):
    """RGBA array of a .pic."""
    parts = [d for _, d in read(pic)]; tex = list(textures(parts[0])); d = parts[1]
    assert d[:4] == b'DCPI', d[:4]
    w, h, sx, bx, sy, by, cols, rows = struct.unpack_from('<HHBBBBHH', d, 4); bx >>= 4; by >>= 4
    cells = struct.unpack_from(f'<{cols * rows}H', d, 16); out = np.zeros((h, w, 4), np.uint8)
    for c, t in enumerate(cells):
        y, x = c // cols * sy, c % cols * sx; dst = out[y:y + sy, x:x + sx]
        src = tex[t >> 2][by:by + dst.shape[0], bx:bx + dst.shape[1]]; dst[:src.shape[0], :src.shape[1]] = src
    return out


if __name__ == '__main__':
    for name, data in read(open(sys.argv[1], 'rb').read()): print(len(data), data[:4], name)
