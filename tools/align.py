"""Pairs every Vita line with its Switch English line.

Both versions share the voice files, so a voiced line is matched by its voice id. Between two voiced
lines we step through both scripts together. A pair is trusted only if both sides agree on whether
the line is dialogue or narration and, when it has a speaker, the speaker's name maps the same way
it does on voiced lines. Everything else is reported, not guessed."""
import collections, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bs5, dcfs, dcvm


def switch_lines(en_dir):
    out = {}
    for f in sorted(Path(en_dir).glob('*.bs5')):
        out[f.stem] = [it[1:] for it in bs5.parse(f) if it[0] == 'line']  # (voice, name, text)
    return out


def vita_files(mapf, romf, dirs=('scenario',)):
    rom = open(romf, 'rb')
    for d, k, h, blk, info in dcfs.index(mapf):
        if d not in dirs: continue
        data, z = dcfs.read(rom, blk)
        if data: yield k, dcvm.DCVM(data)


def align(sw, vm):
    """Returns [(vita line, (file, index) or None, why)] for one Vita file."""
    where = {}
    for f, L in sw.items():
        for j, (v, n, t) in enumerate(L):
            if v: where.setdefault(v.upper(), []).append((f, j))
    out, cur, run = [], None, []
    for at, i, voice, name in dcvm.lines(vm):
        hit = where.get(voice.upper()) if voice else None
        if hit and len(hit) == 1:
            if run and not (cur and cur[0] == hit[0][0] and cur[1] + 1 == hit[0][1]):
                for r in run: out[r] = (out[r][0], out[r][1], 'drift')  # steps didn't land on the next voiced line
            run = []
            cur = hit[0]; out.append(((at, i, voice, name), cur, 'voice'))
            continue
        elif cur and cur[1] + 1 < len(sw[cur[0]]):
            cur = (cur[0], cur[1] + 1); run.append(len(out)); out.append(((at, i, voice, name), cur, 'step'))
        else:
            out.append(((at, i, voice, name), None, 'lost'))
    return out


def learn_names(sw, al):
    """Vita speaker name -> the English names it carries on voiced lines (noise dropped)."""
    names = collections.defaultdict(collections.Counter)
    for pairs in al.values():
        for (at, i, voice, name), pos, why in pairs:
            if why == 'voice' and name and sw[pos[0]][pos[1]][1]: names[name][sw[pos[0]][pos[1]][1]] += 1
    return {jp: {en for en, c in cnt.items() if c >= 2 or len(cnt) == 1} for jp, cnt in names.items()}


def check(sw, vm, pairs, names):
    """Marks steps whose dialogue/narration kind or speaker disagrees."""
    for (at, i, voice, name), pos, why in pairs:
        if pos is None or why == 'drift':
            yield why; continue
        v, n, t = sw[pos[0]][pos[1]]
        vita_talk = '<a>(' in vm.text[i]
        if vita_talk != (n is not None): yield 'kind'
        elif why == 'step' and name and n and names.get(name) and n not in names[name]: yield 'name'
        else: yield 'ok'


if __name__ == '__main__':
    en, mapf, romf, out = sys.argv[1:5]
    sw = switch_lines(en)
    files = dict(vita_files(mapf, romf))
    al = {k: align(sw, vm) for k, vm in files.items()}
    names = learn_names(sw, al)
    tot, result = collections.Counter(), {}
    for k, pairs in al.items():
        vm = files[k]
        for ((at, i, voice, name), pos, why), verdict in zip(pairs, check(sw, vm, pairs, names)):
            tot[why + ':' + verdict] += 1
            result.setdefault(str(k), []).append([at, i, voice, name, vm.text[i], pos and list(pos), why, verdict,
                                                  pos and sw[pos[0]][pos[1]][2]])
    Path(out).write_text(json.dumps({'names': {k: sorted(v) for k, v in names.items()}, 'files': result},
                                    ensure_ascii=False, indent=0), encoding='utf-8')
    print(dict(tot))
