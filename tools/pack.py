"""Aokana's PACK archives and the GXT textures in them (menu graphics, title cards).

PACK: size, data chunk offset, then DATA / OFSB / SIZE / COMP / NAME chunks. COMP is the plain
size << 4, with the low nibble 0 for a plain file, 1 for runs (see unrun), else zlib. Offsets count from DATA.

.gp: a bare GXT, an atlas that .dcss cuts up. .pic: a PACK of a GXT and a DCPI record that lays
its tiles out: u16 width, height; per axis u8 step, u8 border << 4; u16 columns, rows; then
u16 texture << 2 per cell."""
import struct, sys, zlib
import numpy as np


def unrun(data):
    """The clock's name lists: n < 0x80 copies the next n + 1 bytes, above that the next byte repeats n - 125 times."""
    out, i = bytearray(), 0
    while i < len(data):
        n = data[i]
        if n < 0x80: out += data[i + 1:i + n + 2]; i += n + 2
        else: out += data[i + 1:i + 2] * (n - 125); i += 2
    return bytes(out)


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
        if c & 15: data = (unrun if c & 15 == 1 else zlib.decompress)(data)
        assert len(data) == c >> 4, name
        out.append((name.decode('cp932'), data))
    return out


def write(pack, changed):
    """The PACK with {file index: new plain bytes} swapped in; other files keep their stored bytes."""
    base = struct.unpack_from('<I', pack, 8)[0]; t = base + struct.unpack_from('<I', pack, base + 4)[0]
    s1, n = struct.unpack_from('<II', pack, t + 4); s2 = struct.unpack_from('<I', pack, t + s1 + 4)[0]
    tabs = (0, s1, s1 + s2); tail = bytearray(pack[t:]); body = bytearray(); at = base
    assert [tail[k:k + 4] for k in tabs] == [b'OFSB', b'SIZE', b'COMP']
    for i in range(n):
        o, s, c = (struct.unpack_from('<I', pack, t + k + 12 + 4 * i)[0] for k in tabs)
        data = pack[base + o:base + o + s]
        if i in changed:
            plain = changed[i]; c = len(plain) << 4 | (c & 15 if c & 15 != 1 else 0); data = plain
            if c & 15: data = zlib.compress(plain, 9)
        for k, v in zip(tabs, (at, len(data), c)): struct.pack_into('<I', tail, k + 12 + 4 * i, v)
        body += data + b'\0' * (-len(data) % base); at = base + len(body)  # files sit on header-size boundaries
    struct.pack_into('<I', tail, 12 + 4 * n, at)
    head = bytearray(pack[:2 * base]); struct.pack_into('<I', head, base + 4, base + len(body))
    out = head + body + tail
    struct.pack_into('<I', out, 4, len(out) - (len(pack) - struct.unpack_from('<I', pack, 4)[0]))
    return bytes(out)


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


def quantize(px):
    """(256 x 4 palette, indices) for an RGBA array; exact when it has 256 colours or fewer."""
    flat = px.reshape(-1, 4).copy(); flat[flat[:, 3] == 0] = 0
    cols, inv, count = np.unique(flat, axis=0, return_inverse=True, return_counts=True); inv = inv.reshape(-1)
    pal = np.zeros((256, 4), np.uint8)
    if len(cols) <= 256: pal[:len(cols)] = cols; return pal, inv.astype(np.uint8)
    w = np.concatenate([cols[:, 3:] / 255 * cols[:, :3], cols[:, 3:]], 1).astype(np.float32)  # weigh colour by alpha
    box = [np.arange(len(w))]  # median cut on the widest box, then a few k-means rounds
    spread = lambda b: np.ptp(w[b], axis=0).max() * count[b].sum() ** .3 if len(b) > 1 else -1
    cost = [spread(box[0])]
    while len(box) < 256:
        k = int(np.argmax(cost)); b = box[k]; b = b[np.argsort(w[b, np.argmax(np.ptp(w[b], axis=0))], kind='stable')]
        cut = min(max(int(np.searchsorted(np.cumsum(count[b]), count[b].sum() / 2)), 1), len(b) - 1)
        box[k], cost[k] = b[:cut], spread(b[:cut]); box.append(b[cut:]); cost.append(spread(b[cut:]))
    cen = np.array([np.average(w[b], axis=0, weights=count[b]) for b in box], np.float32)
    for _ in range(6):
        near = np.argmin((w ** 2).sum(1)[:, None] - 2 * w @ cen.T + (cen ** 2).sum(1), axis=1)
        for k in range(256):
            m = near == k
            if m.any(): cen[k] = np.average(w[m], axis=0, weights=count[m])
    near = np.argmin((w ** 2).sum(1)[:, None] - 2 * w @ cen.T + (cen ** 2).sum(1), axis=1)
    a = np.maximum(cen[:, 3:], 1e-3); pal[:] = np.concatenate([cen[:, :3] * 255 / a, cen[:, 3:]], 1).round().clip(0, 255)
    return pal, near[inv].astype(np.uint8)


def build_gxt(tex):
    """A GXT of swizzled 8-bit textures, one palette each."""
    data = -(-(32 + 32 * len(tex)) // 64) * 64; head, px, pals = bytearray(), bytearray(), bytearray()
    for k, t in enumerate(tex):
        h, w = t.shape[:2]; pal, idx = quantize(t); raw = np.empty(w * h, np.uint8); raw[swizzle(w, h).ravel()] = idx
        head += struct.pack('<IIiIIIHHHH', data + len(px), w * h, k, 0, 0, 0x95001000, w, h, 1, 0)
        px += raw.tobytes(); pals += pal[:, [2, 1, 0, 3]].tobytes()
    out = struct.pack('<4sIIIIIII', b'GXT\0', 0x10000003, len(tex), data, len(px) + len(pals), 0, len(tex), 0) + head
    return out.ljust(data, b'\0') + px + pals


def layout(dcss):
    """{sprite: (x, y, w, h of its frame, then x, y, w, h in the sheet)} of a .dcss."""
    n = struct.unpack_from('<I', dcss, 4)[0]; names = dcss[64 + 16 * n:].split(b'\0')
    return {names[k].decode(): struct.unpack_from('<8h', dcss, 64 + 16 * k) for k in range(n)}


def repaint(gxt, k, new):
    """The GXT with texture k's pixels replaced, in the same format and place."""
    n, data, size, p4, p8 = struct.unpack_from('<5I', gxt, 8); out = bytearray(gxt)
    off, length, pal, _, kind, fmt, w, h = struct.unpack_from('<IIiIIIHH', gxt, 32 + 32 * k); assert new.shape == (h, w, 4)
    stride = (w + 7) & ~7; at = swizzle(w, h) if kind == 0 else np.arange(stride * h).reshape(h, stride)[:, :w]
    if fmt == 0x95001000:
        assert sum(struct.unpack_from('<i', gxt, 40 + 32 * i)[0] == pal for i in range(n)) == 1, 'shared palette'
        px, idx = quantize(new); raw = np.zeros(at.max() + 1, np.uint8); raw[at.ravel()] = idx
        o = data + size - 1024 * p8 + 1024 * pal; out[o:o + 1024] = px[:, [2, 1, 0, 3]].tobytes()
    else: raw = np.zeros((at.max() + 1, 4), np.uint8); raw[at.ravel()] = new.reshape(-1, 4)[:, [2, 1, 0, 3]]
    raw = raw.tobytes(); assert len(raw) <= length; out[off:off + len(raw)] = raw; return bytes(out)


def paint(pic, new):
    """The .pic with its picture replaced by the RGBA array new. Tiles that didn't change keep their pixels."""
    parts = [d for _, d in read(pic)]; tex = list(textures(parts[0])); d = bytearray(parts[1]); old = picture(pic)
    assert new.shape == old.shape, (new.shape, old.shape)
    assert struct.unpack_from('<I', parts[0], 32 + 20)[0] == 0x95001000, 'only 8-bit pictures: that is what build_gxt makes'
    w, h, sx, bx, sy, by, cols, rows = struct.unpack_from('<HHBBBBHH', d, 4); bx >>= 4; by >>= 4
    pad = lambda im: np.pad(im, ((by, by), (bx, bx), (0, 0)), 'edge')
    a, b, out = pad(old), pad(new), []
    for c in range(cols * rows):
        t = tex[struct.unpack_from('<H', d, 16 + 2 * c)[0] >> 2].copy(); y, x = c // cols * sy, c % cols * sx
        part = b[y:y + t.shape[0], x:x + t.shape[1]]
        if (part != a[y:y + t.shape[0], x:x + t.shape[1]]).any(): t[:part.shape[0], :part.shape[1]] = part
        same = next((k for k, o in enumerate(out) if o.shape == t.shape and (o == t).all()), len(out))
        if same == len(out): out.append(t)
        struct.pack_into('<H', d, 16 + 2 * c, same << 2)
    return write(pic, {0: build_gxt(out), 1: bytes(d)})


if __name__ == '__main__':
    for name, data in read(open(sys.argv[1], 'rb').read()): print(len(data), data[:4], name)
