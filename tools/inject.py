"""Writes the Switch English into the Vita's script.rom.

    python -X utf8 inject.py <switch scripts/en> <vita map> <vita rom> <out dir>

Lines the aligner trusts get English; the rest stay Japanese and are listed in <out>/todo.tsv.
Text is word-wrapped here because the game wraps mid-word: rows are measured with the game's
own glyph advances (font.py) and must fit three rows, longer ones go to the same todo list."""
import collections, re, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import align, dcfs, dcvm, font

QUOTE = '<a>(“)'  # dialogue tag: the game hangs wrapped rows under the mark (an ASCII " breaks it)


def ascii_text(s):
    s = re.sub(r'</?i>', '', s)
    for a, b in {'“': '"', '”': '"', '‘': "'", '’': "'", '…': '...', '—': '--', '–': '-', 'é': 'e', 'ō': 'o', 'ū': 'u'}.items():
        s = s.replace(a, b)
    return s


def encode(s):
    return s.encode('cp932', 'replace')


def build_line(en, talk):
    rows = font.wrap(ascii_text(en), indent=font.width('“') if talk else 0)
    text = '\n'.join(rows)
    return (QUOTE + text + '”' if talk else text), len(rows)


def main(en_dir, mapf, romf, out):
    out = Path(out); out.mkdir(exist_ok=True)
    sw = align.switch_lines(en_dir)
    files = dict(align.vita_files(mapf, romf))
    pairs = {k: align.align(sw, vm) for k, vm in files.items()}
    names = align.learn_names(sw, pairs)
    todo, stats, changed = [], collections.Counter(), {}
    for k, vm in files.items():
        want = collections.defaultdict(set)  # string index -> English wanted by its push sites
        site = []
        for ((at, i, voice, name), pos, why), verdict in zip(pairs[k], align.check(sw, vm, pairs[k], names)):
            if verdict != 'ok':
                stats[verdict] += 1; todo.append((k, i, verdict, vm.text[i], '')); continue
            text, n = build_line(sw[pos[0]][pos[1]][2], vm.text[i].startswith('<a>('))
            if n > 3:
                stats['long'] += 1; todo.append((k, i, 'long', vm.text[i], sw[pos[0]][pos[1]][2])); continue
            want[i].add(text); site.append((at, i, text)); stats['ok'] += 1
        kept = set()
        # One Japanese string, several English lines: each push gets its own string, except one
        # site keeps the original index, preferably a one-byte push, which can't point past 255.
        for at, i, text in sorted(site, key=lambda s: vm.code[s[0] - 1] == 0x31):
            if len(want[i]) == 1 or i not in kept:
                vm.raw[i] = encode(text); kept.add(i); continue
            j = len(vm.raw)
            if vm.code[at - 1] == 0x31: vm.code[at:at + 2] = struct.pack('<H', j)
            elif j < 256: vm.code[at] = j
            else: stats['split-u8'] += 1; todo.append((k, i, 'shared', vm.text[i], text)); continue
            vm.raw.append(encode(text)); stats['split'] += 1
        for i, s in enumerate(vm.text):  # speaker names
            if s in names and len(names[s]) == 1:
                vm.raw[i] = encode(next(iter(names[s])))
        changed[k] = vm.build()
    m, r = dcfs.repack(mapf, romf, changed)
    (out / 'script.map').write_bytes(m); (out / 'script.rom').write_bytes(r)
    with open(out / 'todo.tsv', 'w', encoding='utf-8') as f:
        f.write('file\tindex\twhy\tjapanese\tenglish\n')
        for row in todo: f.write('\t'.join(str(x).replace('\n', '\\n') for x in row) + '\n')
    print(dict(stats))


if __name__ == '__main__':
    main(*sys.argv[1:5])
