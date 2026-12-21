"""Reads the Switch English .bs5 scripts into story lines.

A line is either '【Name】：text' (speaker), plain narration, or a command. Commands start with a
lowercase word, '.', '@' or '#', or are labels ('ep01_start:'). The voice for a line is the last
'voice0 NAME_nnnnn' since the previous line. 'select 0:"..." 1:"..."' holds the choices."""
import re, sys
from pathlib import Path

COMMAND = re.compile(r"[.@#]|[a-z_][A-Za-z_0-9]*(?:[\s\[(=:]|$)|[A-Za-z][A-Za-z0-9_]*:\s*(?://.*)?$")  # commands and labels (EP01_SEL1: //comment)
SPEAKER = re.compile(r'【(.*?)】：(.*)')
CHOICE = re.compile(r'(\d+):"((?:[^"\\]|\\.)*)"')


def parse(path):
    """Yields ('line', voice, name, text) and ('select', [choices]) in script order."""
    voice = None
    for raw in Path(path).read_text(encoding='utf-8').splitlines():
        s = raw.strip()
        if not s or s.startswith('//') or s.startswith(';;'):
            continue
        if s.startswith('voice0'):
            voice = s.split()[1].split('//')[0]
            continue
        if s.startswith('select'):
            yield 'select', [t for _, t in CHOICE.findall(s)]
            continue
        m = SPEAKER.match(s)
        if m:
            yield 'line', voice, m.group(1), m.group(2)
            voice = None
        elif not COMMAND.match(s):
            yield 'line', voice, None, s
            voice = None


if __name__ == '__main__':
    for item in parse(sys.argv[1]):
        print(item)
