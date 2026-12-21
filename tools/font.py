"""Measures English the way the game lays it out, so we can wrap at word boundaries.

The text font is rodata.rom font/2: a PACK holding a swizzled 1024x1024 GXT atlas followed by a
'BFNT' table (32-byte header, then 10-byte glyphs: x, y u16, w, h u8, x/y offset s8, advance u8,
flag u8). Glyph i is ASCII 0x20 + i. The game draws spaces (and !) much wider
than their advance, so the row model below was fitted to real wraps seen in Vita3K; we keep
every fit that reproduced them and require a row to fit under all of them, with 1% to spare."""
import struct, sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import dcfs

# (space, tracking, row width) fits from qa/fitwidth.py: every one reproduces all the wraps seen
# so far (21 rows that fit, 5 that broke). Width = the widest row that's been seen to fit.
FITS = [(19, 0, 680), (18, 0, 671), (17, 0, 662), (20, 0, 689), (21, 0, 698), (19, 1, 733), (16, 0, 653), (20, 1, 742), (18, 1, 724)]
WIDE = {'!': 25}  # the game draws ! full width
FULL = 25  # anything outside ASCII is a full-width glyph
ROWS = 3
DATA = Path(__file__).resolve().parents[3] / 'Work' / 'Aokana' / 'vita'  # rodata.map/.rom copied from the game


@lru_cache(None)
def advances(folder=DATA):
    rom = open(Path(folder) / 'rodata.rom', 'rb')
    blk = next(b for d, k, h, b, info in dcfs.index(Path(folder) / 'rodata.map') if d == 'font' and k == 2)
    pack = dcfs.read(rom, blk)[0]
    gxt = pack[0x800:]
    table = gxt[0x40 + struct.unpack_from('<I', gxt, 0x10)[0]:]
    table = table[table.index(b'BFNT'):]
    assert struct.unpack_from('<I', table, 4)[0] > 95
    return {chr(0x20 + i): table[0x26 + 10 * i + 8] for i in range(95)}


def width(s):
    """Worst-case share of a row that `s` takes (1.0 = full)."""
    adv = advances()
    return max(sum((sp if c == ' ' else WIDE.get(c) or adv.get(c, FULL)) + t for c in s) / w for sp, t, w in FITS)


def wrap(s, indent=0.0):
    """Greedy word wrap. Dialogue passes the opening mark's width as indent: the game hangs
    wrapped rows under it, so every row loses the same amount."""
    rows, row = [], ''
    for word in s.split(' '):
        cand = f'{row} {word}' if row else word
        if not row or indent + width(cand) <= 0.99: row = cand
        else: rows.append(row); row = word
    return rows + [row]


if __name__ == '__main__':
    assert advances()['A'] == 17 and advances()['i'] == 7 and advances()['0'] == 15, 'unexpected font'
    r = wrap('Plain narration test: the bus sat in the overgrown lot, ivy crawling over its windows.')
    assert all(width(x) <= 0.99 for x in r), r
    assert width('All I had to do was reach my hand out toward the') > 1 and width('I could see a world of infinite possibilities spread') <= 1
    print('ok:', r)
