# Aokana: Four Rhythms Across the Blue, PS Vita English patch

An unofficial English patch for the Japanese PS Vita release of **Ao no Kanata no Four Rhythm**
(PCSG00700). It brings the official English script from the Switch release to the Vita.

**[Download v1.0](https://github.com/Shrxmy/aokana-vita-en/releases/tag/v1.0)**. Every route runs to its ending. If you spot anything
odd, please report it with the screen you were on.

<table>
  <tr>
    <td width="50%"><img src="docs/main-menu.png" alt="The Extra menu in English: CG, Replay, Movie, Voice, Clock"></td>
    <td width="50%"><img src="docs/team.png" alt="Asuka, Misaki and Mashiro before a match, in English"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/misaki.png" alt="Misaki flying: Misaki, do you wanna win?"></td>
    <td width="50%"><img src="docs/choice.png" alt="The first choice menu: Call out to her, Talk to her, Worry about her"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/mashiro.png" alt="Mashiro at the tournament: How romantic!"></td>
    <td width="50%"><img src="docs/rika.png" alt="Rika smiling in the club bus"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/title-card.png" alt="Title card: Episode 1, Teach Me How to Fly"></td>
    <td width="50%"><img src="docs/replay.png" alt="The Replay page with English match names"></td>
  </tr>
</table>

*Screenshots from the patched game running in Vita3K.*

## Status

| Part | State |
|---|---|
| Story, choices and speaker names | In English. Every route skipped through to its ending in Vita3K, and played on a real Vita, but not to every ending there |
| Menus, prompts and title cards | In English. Shortcuts and Alarm Settings checked on a real Vita, the rest in Vita3K |
| CG, Replay, Movie and Voice pages | In English, all opened in Vita3K |
| Title logo, clock date, signs and handwriting in the artwork | Still Japanese |
| Videos and trophies | Still Japanese: credits, the episode titles at the end of the previews, trophy names |
| Phone screens | Still Japanese, but the dialogue covers what they say |

## Installing

| File | Size | For |
|---|---|---|
| `aokana-vita-en-v1.0.zip` | 187 MB | **Most people.** Copy it to the Vita and play. |
| `xdelta-patcher-aokana-v1.0.zip` | 9 MB | Builds the same files on a Windows PC from your own decrypted game. Run `apply.bat`. |

You only need one of them.

1. You need the Japanese game (PCSG00700) and the [rePatch](https://github.com/dots-tb/rePatch-reDux0) plugin.
2. Copy the `rePatch` folder (from the full zip, or the one `apply.bat` made) to `ux0:`. It needs about 190 MB.
3. Close the game completely if it was running, then start it.

To remove the patch, delete `ux0:rePatch/PCSG00700`.

## Playing

The game keeps its Japanese button layout: **○ confirms and ✕ goes back.** Yes/No prompts start on No.

| Input | Opens |
|---|---|
| □ | System menu |
| △ | Backlog |
| Hold L | Shortcuts: save, load, skip, auto |
| Swipe right on the right half of the screen | Controls |

## Building

Only needed if you want to change the patch. You need Python 3 with numpy and Pillow, and Windows for its Noto JP and Segoe Print fonts.

1. Put the `.map` and `.rom` files of `script`, `rodata`, `other`, `ecg` and `kcg` from the Vita
   game's `map/` and `rom/` folders into one folder, `vita/`.
2. Get `system.dat` out of the Switch game with your own console keys, then extract its scripts:

   ```sh
   python -I tools/nsp.py ls    <game.nsp> <keys dir>
   python -I tools/nsp.py romfs <game.nsp> <keys dir> <program.nca> <out dir> [path prefix]
   python -I tools/dat.py x     system.dat <switch dir> scripts/
   ```
3. Build the script, then the menus:

   ```sh
   python -X utf8 tools/inject.py <switch dir>/scripts/en vita/script.map vita/script.rom build
   python -X utf8 tools/menus.py vita vita build
   ```
4. With rePatch installed, copy the new
   `.map` files to `ux0:rePatch/PCSG00700/map/` and the `.rom` files to `ux0:rePatch/PCSG00700/rom/`.

`inject.py` also writes `todo.tsv`, which lists any line still in Japanese.

To run the tests:

```sh
python tests/test_dat.py system.dat
python tests/test_dcvm.py vita
python tests/test_pack.py vita vita
```

## What was translated

This is not a bulk machine translation: the story is the published English script, matched to the Vita line by line.

Of 45,104 story lines, 44,270 are the Switch script. The rest were translated from the Japanese,
shortened to fit the text box, or fixed. Every one is listed in **[docs/translations.md](docs/translations.md)** (spoilers).

## Fixing a translation

The text lives in `translation/`. Rebuild after editing.

| File | Holds |
|---|---|
| `lines.tsv` | Lines the Switch version doesn't have, and rewrites of ones that didn't fit or read badly |
| `strings.tsv` | Names, titles and prompts |
| `menus.tsv` | Labels painted onto menu pictures and title cards |
| `messages.tsv` | Help lines and system prompts |

## How it works

- **Matching lines:** both versions share voice files, so voiced lines pair up by voice ID. The
  lines between them pair by order and content.
- **Checksums:** the game checks three sums on every script and silently skips any that fail.
  `dcvm.py` writes all three.
- **Spacing:** the engine draws spaces and `!` about full width, whatever the font says. The patched
  fonts turn the unused `` ` `` and `|` into a normal space and `!`, and the English uses those.
- **Menus:** the labels are pictures. `menus.py` wipes the Japanese, paints the English, and refuses
  to build if a label doesn't fit.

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
| `tools/pack.py` | Reads and rebuilds the PACK archives and the pictures in them (needs numpy). |
| `tools/inject.py` | Builds the English `script` archive. |
| `tools/menus.py` | Builds the English `other`, `rodata`, `ecg` and `kcg` archives (needs numpy and Pillow, and Windows' Noto JP and Segoe Print fonts). |

## Credits

- **DarkKowalski:** [aokana](https://github.com/DarkKowalski/aokana), the PC `.dat` cipher
  that `dat.py` adapts for the Switch build
- **Sprite and the Switch localization team:** the English script this patch carries over
- **switchbrew.org** and **SciresM's [hactool](https://github.com/SciresM/hactool):** the NCA,
  PFS0 and RomFS formats `nsp.py` follows
- **Joshua MacDonald:** [xdelta](https://github.com/jmacd/xdelta), used by the small patcher

*Aokana* is © sprite. This is an unofficial fan project; please support the official releases.
The source here is only tools, translation text and a few screenshots; the full release zip
holds the patched game files.
