# Aokana: Four Rhythms Across the Blue — PS Vita English Patch (work in progress)

A fan translation of the Japanese PS Vita release of **Ao no Kanata no Four Rhythm**
(PCSG00700). The plan is to carry the official English script from the Switch release
onto the Vita, including the Vita-only scenarios, which the Switch English already has.

**Status:** the whole script is in English and plays in Vita3K. Every one of the Vita's
45,000 lines has English that fits its three-row text box, choices and speaker names
included. Episode title cards and other text baked into images are still Japanese, and
the patch hasn't been tried on hardware yet.

## How it works

- `inject.py` pairs every Vita line with its Switch line (voice files first, then order and
  content between them), wraps the English to the game's text box, and rebuilds
  `script.rom`. Lines the Switch doesn't have, and Switch lines too long for three rows, come
  from `translation/lines.tsv`; names, titles and prompts from `translation/strings.tsv`.
- The game checks three sums on every script and silently skips one that fails (the
  prologue jumps straight to episode 2). `dcvm.py` writes all three: a signed byte sum of the
  strings, a rolling sum of the bytecode, and their total in the header.
- The engine draws spaces and `!` about full width, whatever the font says. The patched
  fonts in `rodata.rom` turn the unused `` ` `` and `|` into a normal space and `!`, and the
  English uses those.

## Tools

| Tool | Does |
|---|---|
| `tools/nsp.py` | Lists a Switch NSP and dumps files from its RomFS, using your own console keys. |
| `tools/dat.py` | Lists and extracts Sprite's `.dat` archives (`system.dat` holds the scripts). |
| `tools/bs5.py` | Reads the Switch `.bs5` scripts into speaker, voice and text. |
| `tools/dcfs.py` | Lists and rebuilds the Vita's DCFS archives (`*.map` + `*.rom`). |
| `tools/dcvm.py` | Reads and rebuilds the Vita's DCVM scripts, checksums included. |
| `tools/align.py` | Pairs Vita lines with Switch lines and writes `align.json` for review. |
| `tools/choices.py` | Finds the choice menus and pairs them with the Switch selects. |
| `tools/font.py` | Measures English the way the game lays it out, and patches the fonts. |
| `tools/pack.py` | Reads the PACK archives and decodes the menu pictures and title cards (needs numpy). |
| `tools/inject.py` | Builds the English `script` and `rodata` archives. |

```sh
python -I tools/nsp.py ls    <game.nsp> <keys dir>
python -I tools/nsp.py romfs <game.nsp> <keys dir> <program.nca> <out dir> [path prefix]
python -I tools/dat.py x     system.dat <out dir> scripts/
python tests/test_dat.py system.dat

# Vita: script.map/rom and rodata.map/rom copied from the game's map/ and rom/ folders
python -I tools/inject.py <switch scripts/en> vita/script.map vita/script.rom <out dir>
python -I tests/test_dcvm.py vita
```

`inject.py` writes `script.*` and `rodata.*` (copy them over the game's `map/` and `rom/`
files) and `todo.tsv`, which lists any line still left in Japanese.

## Credits

- **DarkKowalski:** [aokana](https://github.com/DarkKowalski/aokana), the PC `.dat` cipher
  that `dat.py` adapts for the Switch build
- **Sprite and the Switch localization team:** the English script this patch carries over
- **switchbrew.org** and **SciresM's [hactool](https://github.com/SciresM/hactool):** the NCA,
  PFS0 and RomFS formats `nsp.py` follows

*Aokana* is © sprite. This is an unofficial fan project; please support the official releases.

This repo holds tools and notes only, never game data.
