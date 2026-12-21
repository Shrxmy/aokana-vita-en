# Aokana: Four Rhythms Across the Blue — PS Vita English Patch (work in progress)

A fan translation of the Japanese PS Vita release of **Ao no Kanata no Four Rhythm**
(PCSG00700). The plan is to carry the official English script from the Switch release
onto the Vita, including the Vita-only scenarios, which the Switch English already has.

**Status:** research. The Switch English script can be read; the Vita side is next.

## Tools

| Tool | Does |
|---|---|
| `tools/nsp.py` | Lists a Switch NSP and dumps files from its RomFS, using your own console keys. |
| `tools/dat.py` | Lists and extracts Sprite's `.dat` archives (`system.dat` holds the scripts). |

```sh
python -I tools/nsp.py ls    <game.nsp> <keys dir>
python -I tools/nsp.py romfs <game.nsp> <keys dir> <program.nca> <out dir> [path prefix]
python -I tools/dat.py x     system.dat <out dir> scripts/
python tests/test_dat.py system.dat
```

## Credits

- **DarkKowalski:** [aokana](https://github.com/DarkKowalski/aokana), the PC `.dat` cipher
  that `dat.py` adapts for the Switch build
- **switchbrew.org** and **SciresM's [hactool](https://github.com/SciresM/hactool):** the NCA,
  PFS0 and RomFS formats `nsp.py` follows

*Aokana* is © sprite. This is an unofficial fan project; please support the official releases.

This repo holds tools and notes only, never game data.
