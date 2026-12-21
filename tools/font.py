"""Measures English the way the game lays it out, and patches the font so it reads well.

The message font is rodata.rom font/4; every font in that folder gets the same patch. Each is a
PACK holding a swizzled 1024x1024 GXT atlas followed by a 'BFNT' table (32-byte header, then
10-byte glyphs: x, y u16, w, h u8, x/y offset s8, advance u8, flag u8). Glyph i is ASCII 0x20 + i.

The engine ignores the advance of ' ' and '!' and draws both about full width, so English came
out with huge gaps ("Yeah !  Goodbye !"). The patch turns the unused ` into a blank glyph one unit
wider than the font's own space, and | into a copy of !, and gap_text() writes them in place of
the real ones. The row model below was fitted to wraps seen in Vita3K (qa/fitwidth.py): every
(tracking, row width) pair reproduced all of them, and a row has to fit under all of them."""
import struct, sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import dcfs

FONT = 4
GAP, BANG = '`', '|'
FITS = [(1, 943), (1, 934), (2, 996), (1, 926), (2, 987), (0, 884)]  # (tracking, widest row seen to fit)
FULL = 25  # anything outside ASCII is a full-width glyph
ROWS = 3
DATA = Path(__file__).resolve().parents[3] / 'Work' / 'Aokana' / 'vita'  # rodata.map/.rom from the game; inject.py points this at its input


def bfnt(pack):
    """Offset of glyph 0x20's record in a font PACK."""
    t = pack.index(b'BFNT', 0x840 + struct.unpack_from('<I', pack, 0x810)[0])  # past the GXT texture
    assert struct.unpack_from('<I', pack, t + 4)[0] > 95
    return t + 0x26


def patch(pack):
    """The font with ` as a narrow blank and | as a normal-width !."""
    pack, t = bytearray(pack), bfnt(pack)
    rec = lambda c: t + 10 * (ord(c) - 0x20)
    pack[rec(GAP):rec(GAP) + 10] = pack[rec(' '):rec(' ') + 10]; pack[rec(GAP) + 8] += 1
    pack[rec(BANG):rec(BANG) + 10] = pack[rec('!'):rec('!') + 10]
    return bytes(pack)


def gap_text(s):
    return s.replace(' ', GAP).replace('!', BANG)


def advances():
    return _advances(Path(DATA))


@lru_cache(None)
def _advances(folder):
    blk = next(b for d, k, h, b, info in dcfs.index(folder / 'rodata.map') if d == 'font' and k == FONT)
    with open(folder / 'rodata.rom', 'rb') as rom: pack = patch(dcfs.read(rom, blk)[0])
    t = bfnt(pack)
    return {chr(0x20 + i): pack[t + 10 * i + 8] for i in range(95)}


def width(s):
    """Worst-case share of a row that `s` takes once gap_text() has run (1.0 = full)."""
    adv = advances(); s = gap_text(s)
    return max(sum(adv.get(c, FULL) + t for c in s) / w for t, w in FITS)


def wrap(s, indent=0.0):
    """Greedy word wrap. Dialogue passes the opening mark's width as indent: the game hangs
    wrapped rows under it, so every row loses the same amount."""
    rows, row = [], ''
    for word in s.split(' '):
        cand = f'{row} {word}' if row else word
        if not row or indent + width(cand) <= 1: row = cand
        else: rows.append(row); row = word
    return rows + [row]


if __name__ == '__main__':
    a = advances()
    assert a['a'] == 17 and a['m'] == 25 and a[GAP] == a[' '] + 1 and a[BANG] == a['!'], 'unexpected font'
    r = wrap('Plain narration test: the bus sat in the overgrown lot, ivy crawling over its windows.')
    assert all(width(x) <= 1 for x in r) and len(r) == 2, r
    print('ok:', r)
