"""Pairs every Vita line with its Switch English line.

Both versions share the voice files, so a voiced line is matched by its voice id. Between two voiced
lines we pair the rest in order (see align()). A pair is trusted only if both sides agree on
whether the line is dialogue or narration and, when it has a speaker, the speaker's name maps the
same way it does on voiced lines. Everything else is reported, not guessed."""
import collections, json, math, re, sys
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


def voice_index(sw):
    where = collections.defaultdict(list)
    for f, L in sw.items():
        for j, (v, n, t) in enumerate(L):
            if v: where[v.upper()].append((f, j))
    return where


def speakers(sw, files, where):
    """Vita speaker name -> English names seen on voice-matched lines (noise dropped)."""
    seen = collections.defaultdict(collections.Counter)
    for vm in files.values():
        for at, i, voice, name in dcvm.lines(vm):
            hit = where.get(voice.upper()) if voice else None
            if name and hit and len(hit) == 1 and sw[hit[0][0]][hit[0][1]][1]: seen[name][sw[hit[0][0]][hit[0][1]][1]] += 1
    return {jp: {en for en, c in cnt.items() if c >= 2 or len(cnt) == 1} for jp, cnt in seen.items()}


EITHER = ('<a>(『)', '<a>(（)')  # phone voices, memories and thoughts: the Switch shows them either way


def score(vm, line, s, names):
    """How well a Vita line and a Switch line fit each other (higher is better)."""
    at, i, voice, name = line
    v, n, t = s
    jp = len(re.sub(r'<[^>]*>(\(.\))?', '', vm.text[i]))
    quoted = vm.text[i].startswith(EITHER)
    sc = 2 if ('<a>(' in vm.text[i]) == (n is not None) else 0 if quoted else -3
    if name and n and names.get(name): sc += 2 if n in names[name] else -3
    return sc + cues(vm.text[i], t, n, names) - 1.5 * abs(math.log((len(t) + 5) / (2.3 * jp + 5)))


def cues(jp, en, n, names):
    """Content both scripts share, so a dropped line doesn't shift its neighbour onto the wrong
    Vita line: who's mentioned, a quoted narration line, the closing ! or ?."""
    sc = sum(1.5 for j, e in names.items() if len(j) > 1 and len(e) == 1 and j in jp and next(iter(e)).split()[0] in en)
    if n is None and jp.startswith(EITHER) and en[:1] in '"(': sc += 1.5
    end = jp.rstrip('」』'); en = en.rstrip('"')
    return sc + sum(0.5 for c in '!?' if end.endswith((c, chr(ord(c) + 0xFEE0))) and en.endswith(c))


def dp(vm, lines, S, names, free=None):
    """Best monotone pairing of Vita lines with Switch lines; unpaired Vita lines get None.
    free = 'start' or 'end': the open side of a gap with no anchor there, where skipping
    Switch lines costs nothing."""
    n, m, skip_v, skip_s = len(lines), len(S), -1.5, -1.0
    best = [[0.0] * (m + 1) for _ in range(n + 1)]; back = [[None] * (m + 1) for _ in range(n + 1)]
    for a in range(n + 1):
        for b in range(m + 1):
            if a == b == 0: continue
            opts = []
            if a and b: opts.append((best[a - 1][b - 1] + score(vm, lines[a - 1], S[b - 1][1], names), 'pair'))
            if a: opts.append((best[a - 1][b] + skip_v, 'v'))
            if b: opts.append((best[a][b - 1] + (0 if (free, a) in (('start', 0), ('end', n)) else skip_s), 's'))
            best[a][b], back[a][b] = max(opts)
    out, a, b = [None] * n, n, m
    while a or b:
        k = back[a][b]
        if k == 'pair': out[a - 1] = S[b - 1][0] if score(vm, lines[a - 1], S[b - 1][1], names) > 0 else None; a -= 1; b -= 1
        elif k == 'v': a -= 1
        else: b -= 1
    return out


def align(sw, vm, where, names):
    """Returns [(vita line, (file, index) or None, why)] for one Vita file. Voiced lines anchor
    on their voice id; the lines between two anchors pair 1:1 when both sides have the same
    count, otherwise through dp(). Lines before the first or after the last anchor use dp()
    against the rest of that Switch file; between anchors in two Switch files, against the end
    of one and the start of the other."""
    lines = list(dcvm.lines(vm))
    anchors = []
    for k, (at, i, voice, name) in enumerate(lines):
        hit = where.get(voice.upper()) if voice else None
        if hit and len(hit) == 1: anchors.append((k, hit[0]))
    out = [(ln, None, 'lost') for ln in lines]
    for k, pos in anchors: out[k] = (lines[k], pos, 'voice')
    bounds = [(-1, None)] + anchors + [(len(lines), None)]
    for (a, pa), (b, pb) in zip(bounds, bounds[1:]):
        gap = list(range(a + 1, b))
        if not gap: continue
        after = [(pa[0], j) for j in range(pa[1] + 1, len(sw[pa[0]]))] if pa else []
        before = [(pb[0], j) for j in range(pb[1])] if pb else []
        if pa and pb and pa[0] == pb[0] and pb[1] > pa[1]:
            S, free = [(pa[0], j) for j in range(pa[1] + 1, pb[1])], None
        elif pa and pb and pa[0] != pb[0]:  # the Vita file runs on into the next Switch file
            S, free = after + before, None
        elif pa or pb:
            S, free = (after, 'end') if pa else (before, 'start')
        else:
            continue
        if len(S) == len(gap) and not free:
            for k, pos in zip(gap, S): out[k] = (lines[k], pos, 'step')
            continue
        S = [(pos, sw[pos[0]][pos[1]]) for pos in S]
        for k, pos in zip(gap, dp(vm, [lines[k] for k in gap], S, names, free)):
            out[k] = (lines[k], pos, 'dp' if pos else 'extra')
    return out


def check(sw, vm, pairs, names):
    """Marks steps whose dialogue/narration kind or speaker disagrees."""
    for (at, i, voice, name), pos, why in pairs:
        if pos is None:
            yield why; continue
        v, n, t = sw[pos[0]][pos[1]]
        vita_talk = '<a>(' in vm.text[i]
        if re.search('[ぁ-んァ-ヶ一-龯]', t): yield 'japanese'  # a developer note left in the Switch script
        elif vita_talk != (n is not None) and not vm.text[i].startswith(EITHER): yield 'kind'
        elif why != 'voice' and name and n and names.get(name) and n not in names[name]: yield 'name'
        else: yield 'ok'


if __name__ == '__main__':
    en, mapf, romf, out = sys.argv[1:5]
    sw = switch_lines(en)
    files = dict(vita_files(mapf, romf))
    where = voice_index(sw); names = speakers(sw, files, where)
    al = {k: align(sw, vm, where, names) for k, vm in files.items()}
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
