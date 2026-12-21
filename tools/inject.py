"""Writes the Switch English into the Vita's script.rom.

    python -X utf8 inject.py <switch scripts/en> <vita map> <vita rom> <out dir>

Lines the aligner trusts get English; the rest stay Japanese and are listed in <out>/todo.tsv.
Text is word-wrapped here because the game wraps mid-word: rows are measured with the game's
own glyph advances (font.py) and must fit three rows, longer ones go to the same todo list."""
import collections, re, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import align, choices, dcfs, dcvm, font



def ascii_text(s):
    s = re.sub(r'<[^>]*>', '', s)  # Switch markup: <i>, <T n> pauses, <color=...>
    for a, b in {'“': '"', '”': '"', '‘': "'", '’': "'", '…': '...', '—': '--', '–': '-', 'é': 'e', 'ō': 'o', 'ū': 'u'}.items():
        s = s.replace(a, b)
    return s


def encode(s):
    return s.encode('cp932', 'replace')


def build_line(en, jp):
    """English for the message box, wrapped, in the same kind of tag the Japanese line used. The game
    hangs wrapped rows under the opening mark; an ASCII \" breaks the tag, so speech gets “ ”."""
    mark = jp[4] if jp.startswith('<a>(') else None
    en = ascii_text(en)
    if en.startswith('='): en, mark = en[1:], None  # hand line that must not get the marks
    opening, closing = ('（', '）') if mark == '（' else ('“', '”')  # a thought, or speech
    if mark and len(en) > 1 and en[0] + en[-1] in ('""', '()'): en = en[1:-1]  # the tag adds them
    parts, ind = en.split('\\n'), font.width(opening) if mark else 0  # \n: a forced break
    rows = []
    for n, part in enumerate(parts):  # the closing mark rides on the last word: wrap with it, then drop it
        rows += font.wrap(part.strip() + (closing if mark and n == len(parts) - 1 else ''), indent=ind)
    if mark: rows[-1] = rows[-1][:-1]
    text = font.gap_text('\n'.join(rows))
    return (f'<a>({opening}){text}{closing}' if mark else text), len(rows)


STRINGS = Path(__file__).resolve().parents[1] / 'translation' / 'strings.tsv'
LINES = Path(__file__).resolve().parents[1] / 'translation' / 'lines.tsv'


def overrides():
    """'file:index' of a Vita line -> hand-written English: Vita-only lines the Switch script
    doesn't have, and Switch lines condensed to fit three rows."""
    rows = (r.split('\t') for r in LINES.read_text(encoding='utf-8').splitlines() if '\t' in r and r[0] != '#')
    return {row[0]: row[1] for row in rows if row[0] != 'key'}


def hand_strings():
    """strings.tsv: exact Japanese string -> English for names, captions, titles and prompts."""
    rows = (r.split('\t') for r in STRINGS.read_text(encoding='utf-8').splitlines() if '\t' in r and r[0] != '#')
    return {row[0]: row[1] for row in rows if row[0] != 'japanese'}


def string_table(learned):
    """The hand table plus the speaker names learned from voiced lines."""
    return {**{jp: next(iter(en)) for jp, en in learned.items() if len(en) == 1}, **hand_strings()}


def name_for(s, table):
    if s in table: return table[s]
    parts = s.split('・')
    if len(parts) > 1 and all(p in table for p in parts): return ' & '.join(table[p] for p in parts)


def main(en_dir, mapf, romf, out):
    out = Path(out); out.mkdir(exist_ok=True)
    rmap, rrom = Path(mapf).with_name('rodata.map'), Path(romf).with_name('rodata.rom')
    font.DATA = rmap.parent  # measure with the fonts we're about to patch
    sw = align.switch_lines(en_dir)
    files = dict(align.vita_files(mapf, romf))
    where = align.voice_index(sw); names = align.speakers(sw, files, where)
    pairs = {k: align.align(sw, vm, where, names) for k, vm in files.items()}
    table, selects, used = string_table(names), choices.switch_selects(en_dir), collections.Counter()
    hand = overrides()
    todo, stats, changed = [], collections.Counter(), {}
    for k, vm in files.items():
        want, menu = {}, choices.menus(vm)  # string indices that get English; choice menus (before any edit)
        site = []
        for ((at, i, voice, name), pos, why), verdict in zip(pairs[k], align.check(sw, vm, pairs[k], names)):
            en = hand.get(f'{k}:{i}') or (sw[pos[0]][pos[1]][2] if verdict == 'ok' else None)
            if en is None:
                stats[verdict] += 1; todo.append((k, i, verdict, vm.text[i], '')); continue
            text, n = build_line(en, vm.text[i])
            if n > font.ROWS:
                stats['long'] += 1; todo.append((k, i, 'long', vm.text[i], en)); continue
            stats['hand'] += f'{k}:{i}' in hand
            want[i] = True; site.append((at, i, text)); stats['ok'] += 1
        # One Japanese string can be pushed by several lines with different English. The string
        # takes the most common English; other lines get a new string, unless their push is the
        # one-byte form and the new index would pass 255: those share the common English (they
        # are almost all interjections like "......" or "Yes!").
        common = {i: collections.Counter(t for _, j, t in site if j == i).most_common(1)[0][0] for i in want}
        for i, text in common.items(): vm.raw[i] = encode(text)
        for at, i, text in site:
            if text == common[i]: continue
            j = len(vm.raw)
            if vm.code[at - 1] == 0x31: vm.code[at:at + 2] = struct.pack('<H', j)
            elif j < 256: vm.code[at] = j
            else: stats['shared'] += 1; continue
            vm.raw.append(encode(text)); stats['split'] += 1
        sfile = collections.Counter(pos[0] for _, pos, _ in pairs[k] if pos).most_common(1)
        for prompt, opts in menu:  # menus pair up with the Switch selects in order
            f = sfile[0][0] if sfile else None
            sel = selects[f][used[f]] if f and used[f] < len(selects[f]) else None; used[f] += 1
            if sel and len(sel) == len(opts):
                for i, en in zip(opts, sel): vm.raw[i] = encode(font.gap_text(ascii_text(en))); want[i] = True; stats['choice'] += 1
            else: todo.append((k, opts[0], 'choice', vm.text[opts[0]], ''))
        for i, t in enumerate(vm.text):  # speaker names, captions, prompts
            en = None if i in want else name_for(t, table)
            if en: vm.raw[i] = encode(font.gap_text(ascii_text(en))); stats['string'] += 1
        changed[k] = vm.build()
    ui = hand_strings()  # menus and prompts: only the hand table, since the clock extra keys files by character name
    for k, vm in align.vita_files(mapf, romf, ('init', 'script')):
        hits = [i for i, t in enumerate(vm.text) if t in ui]
        for i in hits: vm.raw[i] = encode(font.gap_text(ascii_text(ui[vm.text[i]]))); stats['ui'] += 1
        if hits: changed[k] = vm.build()
    m, r = dcfs.repack(mapf, romf, changed)
    (out / 'script.map').write_bytes(m); (out / 'script.rom').write_bytes(r)
    with open(rrom, 'rb') as f:
        fonts = {k: font.patch(dcfs.read(f, b)[0]) for d, k, h, b, _ in dcfs.index(rmap) if d == 'font'}
    m, r = dcfs.repack(rmap, rrom, fonts)
    (out / 'rodata.map').write_bytes(m); (out / 'rodata.rom').write_bytes(r)
    with open(out / 'todo.tsv', 'w', encoding='utf-8') as f:
        f.write('file\tindex\twhy\tjapanese\tenglish\n')
        for row in todo: f.write('\t'.join(str(x).replace('\n', '\\n') for x in row) + '\n')
    print(dict(stats))


if __name__ == '__main__':
    main(*sys.argv[1:5])
