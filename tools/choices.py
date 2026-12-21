"""Finds the choice menus in the Vita scripts and pairs them with the Switch 'select's.

An option is a string push followed by '32 n 32 04 32 F 0b' (option n, 4 args, the choice
function F); the menu's prompt is the text pushed just before the shared '選択肢' string."""
import collections, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bs5, dcvm

OPTION = re.compile(rb'\x32(.)\x32\x04\x32.\x0b', re.S)


def menus(vm):
    """[(prompt index or None, [option string index, ...])] in code order."""
    out, cur, last_text = [], None, None
    for at, i in vm.pushes():
        end = at + (2 if vm.code[at - 1] == 0x31 else 1) + 1
        if vm.text[i] == '選択肢':
            cur = (last_text, []); out.append(cur); continue
        if cur is not None and OPTION.match(bytes(vm.code[end:end + 7])) and dcvm.is_text(vm.text[i]):
            cur[1].append(i); continue
        if cur is not None and cur[1]: cur = None
        if dcvm.is_text(vm.text[i]): last_text = i
    return [m for m in out if m[1]]


def switch_selects(en_dir):
    out = collections.defaultdict(list)
    for f in sorted(Path(en_dir).glob('*.bs5')):
        for it in bs5.parse(f):
            if it[0] == 'select' and not any('話→' in c for c in it[1]): out[f.stem].append(it[1])  # skip the debug branch menu
    return out
