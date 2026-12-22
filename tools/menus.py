"""Puts English into everything outside the scripts: paints the labels in translation/menus.tsv over
the menu pictures and title cards, swaps the message tables, and patches the fonts.

    menus.py <map folder> <rom folder> <out dir> [png dir]     # png dir: also save what was painted

menus.tsv, one label a row: picture, box, align, size, weight, colour, text.
picture: dir/file[/name...], with * wildcards. A sprite is <sheet>.gp/<sprite name>, or .gp#1/ for the
         sheet's second texture, and its box counts from the sprite's own frame.
box:     x0,y0,x1,y1. It gets wiped, then the text goes in, centred vertically on its capitals. A wipe
         carries the pixels at the box's left and right edge across it. After the box, @<file> copies
         that part from another picture of the dir instead, and ~<colour> only removes pixels near
         that colour, for text on top of artwork, and ! clears to transparent.
         In an archive's own pictures, !@<name.pic> starts from that neighbour when the text needs more room.
weight:  100-900; s600 is the serif, hand the handwriting. colour: RRGGBB, or RRGGBB/RRGGBB to outline."""
import struct, sys; from concurrent.futures import ProcessPoolExecutor; from fnmatch import fnmatchcase; from functools import lru_cache; from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import dcfs, font, pack

TL = Path(__file__).parents[1] / 'translation'
FONTS = 'C:/Windows/Fonts/'  # Noto Sans / Serif JP (OFL) and Segoe Print, as Windows installs them
ARCHIVES = {'other': ('ui', 'config', 'cg_mode', 'replay_mode', 'clock'), 'rodata': ('rodata', 'font'), 'ecg': ('ecg',), 'kcg': ('kcg',)}

FILE_NAMES = range(9, 17)  # strings.msg: the clock opens its name pictures by these, and dies if they change


def table(name):
    rows = [r.split('\t') for r in (TL / name).read_text(encoding='utf-8').splitlines() if r and r[0] != '#']
    return [tuple(r) for r in rows[1:]]


@lru_cache(None)
def face(size, weight):
    if weight == 'hand': return ImageFont.truetype(FONTS + 'segoepr.ttf', size)
    f = ImageFont.truetype(FONTS + f"Noto{'Serif' if weight[0] == 's' else 'Sans'}JP-VF.ttf", size)
    f.set_variation_by_axes([int(weight.lstrip('s'))]); return f


def rgb(c): return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)])


def unmask(part, colour):
    """Fill the pixels close to colour, plus a 2 px rim, from the picture around them."""
    m = np.abs(part[..., :3] - rgb(colour)).max(-1) < 70; m &= part[..., 3] > 0
    for _ in range(2): p = np.pad(m, 1); m = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    known = (~m).astype(float); out = part * known[..., None]
    while not known.all():  # grow inwards, averaging the known neighbours
        s = np.pad(out, ((1, 1), (1, 1), (0, 0))); k = np.pad(known, 1); a = n = 0
        for dy in (0, 1, 2):
            for dx in (0, 1, 2):
                a = a + s[dy:dy + m.shape[0], dx:dx + m.shape[1]]; n = n + k[dy:dy + m.shape[0], dx:dx + m.shape[1]]
        new = (known == 0) & (n > 0); assert new.any(), 'nothing to fill from'
        out[new] = a[new] / n[new][:, None]; known[new] = 1
    return out


def draw(im, row, plates, dx=0, dy=0):
    """One label onto an RGBA array, in place. Returns a complaint if it doesn't fit."""
    where, box, align, size, weight, colour, text = row
    box, _, plate = box.partition('@'); box, _, only = box.partition('~')
    clear = box.endswith('!'); x0, y0, x1, y1 = (int(v) - d for v, d in zip(box.rstrip('!').split(','), (dx, dy, dx, dy)))
    if not (0 <= x0 < x1 <= im.shape[1] and 0 <= y0 < y1 <= im.shape[0]): return f'{where}: box {x0},{y0},{x1},{y1} outside {im.shape[1]}x{im.shape[0]}'
    part = im[y0:y1, x0:x1].astype(float)
    if clear: im[y0:y1, x0:x1] = 0
    elif plate: im[y0:y1, x0:x1] = plates[plate][y0:y1, x0:x1]
    elif only: im[y0:y1, x0:x1] = unmask(part, only).round()
    else:
        t = np.linspace(0, 1, x1 - x0)[None, :, None]
        im[y0:y1, x0:x1] = (part[:, :1] * (1 - t) + part[:, -1:] * t).round()
    f = face(int(size), weight); ink, _, edge = colour.partition('/'); rim = 4 if edge else 0; wide = f.getlength(text) + 2 * rim
    if wide > x1 - x0: return f'{where}: "{text}" is {wide:.0f} px wide, the box {x1 - x0}'
    x = {'l': x0, 'c': (x0 + x1 - wide) / 2, 'r': x1 - wide}[align]
    layer = Image.new('RGBA', (im.shape[1], im.shape[0]), f'#{edge or ink}00')
    ImageDraw.Draw(layer).text((x + rim, round((y0 + y1 - f.getbbox('H', anchor='ls')[1]) / 2)), text, font=f, fill=f'#{ink}', anchor='ls',
                               stroke_width=rim, stroke_fill=f'#{edge or ink}')
    im[:] = np.asarray(Image.alpha_composite(Image.fromarray(im), layer))


def messages(msg, english, keep=()):
    """A DCST string table (u32 count at 8, text base at 12, offsets, cp932 strings) in English, bar the ones to keep."""
    n, base = struct.unpack_from('<II', msg, 8); assert msg[:4] == b'DCST' and base == 16 + 4 * n
    texts = [msg[base + o:msg.index(b'\0', base + o)] for o in struct.unpack_from(f'<{n}I', msg, 16)]
    texts = [i not in keep and english.get(t.decode('cp932'), '').encode('cp932') or t for i, t in enumerate(texts)]
    ofs, at = [], 0
    for t in texts: ofs.append(at); at += len(t) + 1
    return msg[:16] + struct.pack(f'<{n}I', *ofs) + b'\0'.join(texts) + b'\0'


class Painter:
    def __init__(self, pngs):
        self.rows, self.pngs, self.used, self.bad = table('menus.tsv'), pngs, set(), []
        self.english = {}
        for jp, en, *system in table('messages.tsv'):  # the console draws the save dialogs, so those keep plain spaces
            en = en if any(system) else font.gap_text(en); self.english[jp.replace('\\n', '\n')] = en.replace('\\n', '\n')

    def save(self, im, name):
        if self.pngs: p = Path(self.pngs, name.replace('#', '_') + '.png'); p.parent.mkdir(parents=True, exist_ok=True); Image.fromarray(im).save(p)

    def match(self, name):
        got = [r for r in self.rows if fnmatchcase(name, r[0])]; self.used.update(got); return got

    def picture(self, pic, name, plates):
        rows = self.match(name)
        if not rows: return None
        im = pack.picture(pic); self.bad += filter(None, [draw(im, r, plates) for r in rows]); self.save(im, name)
        return pack.paint(pic, im)

    def sheet(self, gxt, name, sprites):
        """A sprite sheet; sprites: {name: (frame x, y, w, h, sheet x, y, w, h)}."""
        for n, im in enumerate(list(pack.textures(gxt))):
            im = im.copy(); hit = False
            for s, (fx, fy, _, _, x, y, w, h) in sprites.items():
                for r in self.match(f'{name}{f"#{n}" if n else ""}/{s}'):
                    cell = im[y:y + h, x:x + w].copy(); self.bad += filter(None, [draw(cell, r, {}, fx, fy)]); im[y:y + h, x:x + w] = cell; hit = True
            if hit: self.save(im, f'{name}#{n}'); gxt = pack.repaint(gxt, n, im)
        return gxt

    def pack(self, data, name):
        if not any(r[0].startswith(name.split('/')[0]) and fnmatchcase(name, '/'.join(r[0].split('/')[:name.count('/') + 1])) for r in self.rows): return None
        files = pack.read(data); sprites = {}; changed = {}
        for n, x in files:
            if n.endswith('.dcss'): sprites.setdefault(n.rsplit('/', 1)[0] if '/' in n else '', []).append((n, pack.layout(x)))
        for i, (n, x) in enumerate(files):
            path, new = f'{name}/{n}', None
            if n.endswith('.pic'):
                wider = [r[1].partition('@')[2] for r in self.match(path) if '@' in r[1]]
                new = self.picture(dict(files)[wider[0]] if wider else x, path, {})
            elif n.endswith('.gp'):
                css = sprites.get(n.rsplit('/', 1)[0] if '/' in n else '', []); own = [c for m, c in css if m == n[:-3] + '.dcss'] or [c for _, c in css]
                new = self.sheet(x, path, {k: v for c in own for k, v in c.items()})
            elif x[:4] == b'PACK' and n.endswith('.dat'): new = self.pack(x, path)
            if new and new != x: changed[i] = new
        return pack.write(data, changed) if changed else None


def build(arc, maps, roms, out, pngs):
    """Rebuild one archive. Returns the labels it used and the complaints."""
    p = Painter(pngs); mapf, romf = Path(maps) / f'{arc}.map', Path(roms) / f'{arc}.rom'; changed = {}
    with open(romf, 'rb') as rom:
        files = {k: (d, dcfs.read(rom, b)[0]) for d, k, h, b, _ in dcfs.index(mapf) if d in ARCHIVES[arc]}
    plates = {r[1].partition('@')[2] for r in p.rows} if arc == 'other' else ()
    plates = {k: pack.picture(files[int(k)][1]) for k in plates if k.isdigit()}
    for k, (d, data) in files.items():
        if not data or data[:4] != b'PACK': continue
        if d == 'font': new = font.patch(data)
        elif data[12:19] == b'picture': new = p.picture(data, f'{d}/{k}', plates)
        elif pack.read(data)[0][0] == 'save.msg':
            new = pack.write(data, {i: messages(x, p.english, FILE_NAMES if n == 'strings.msg' else ()) for i, (n, x) in enumerate(pack.read(data)) if n in ('save.msg', 'strings.msg')})
        else: new = p.pack(data, f'{d}/{k}')
        if new: changed[k] = new
    if p.bad: return p.used, p.bad, f'{arc}: not written'
    m, r = dcfs.repack(mapf, romf, changed)
    (Path(out) / f'{arc}.map').write_bytes(m); (Path(out) / f'{arc}.rom').write_bytes(r)
    return p.used, p.bad, f'{arc}: {len(changed)} files'


def main(maps, roms, out, pngs=None):
    Path(out).mkdir(exist_ok=True)
    with ProcessPoolExecutor() as pool: jobs = list(pool.map(build, ARCHIVES, *([x] * len(ARCHIVES) for x in (maps, roms, out, pngs))))
    used = set().union(*(u for u, _, _ in jobs)); bad = [b for _, bs, _ in jobs for b in bs]
    bad += [f'no such picture: {r[0]} "{r[-1]}"' for r in table('menus.tsv') if r not in used]
    print(', '.join(j[2] for j in jobs))
    if bad: sys.exit('\n'.join(bad))


if __name__ == '__main__': main(*sys.argv[1:])
