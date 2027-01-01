# Terms of the data

The data is a collection from many sources, and each row keeps the terms of its source: `src` in the CSV files and `source` in the
packs name a file in `data/_sources/`, whose `licence` is one of these.

**In short:** `fmbassy-world.sqlite` and the CSV files are free for personal and other non-commercial use. For commercial use take `fmbassy-open.sqlite` and show its credits. About three in four stations come from open sources,
about one in five from sources that state no licence, most others from Wikipedia, and very few from the last two groups below. The logos are in no licence.

| `licence` | What it means | What you may do |
|---|---|---|
| an open licence (`CC-BY-4.0`, `OGL-UK-3.0`, `CC0-1.0`, `LicenseRef-...`) | The publisher allows reuse | Use it, also commercially, with the credit line |
| `CC-BY-SA-4.0` | From Wikipedia | The same, and pass it on under CC BY-SA 4.0 |
| `none-stated` | We found no terms of reuse, or only a general copyright notice such as "all rights reserved", and no sentence against reuse | We use the facts published there. We can't give you a licence to them: decide for yourself |
| `non-commercial` | The publisher allows reuse for non-commercial purposes only, on the conditions quoted in the source's file | Not for commercial use |
| `terms-forbid` | The general terms of the website forbid copying its contents, and a list of frequencies is no exception there | We took single facts (a name, a frequency, a town), no text and no list as a whole. We can't give you a licence to them: decide for yourself. They go on request |

- **Full pack** (`fmbassy-world.sqlite`) and the CSV files: all five groups. There is no one licence for the whole.
- **Open pack** (`fmbassy-open.sqlite`): only the first group, CC BY 4.0 as a whole (https://creativecommons.org/licenses/by/4.0/).
- **Commercial use**: take the open pack. To use more than that, build the full one without the last two groups:
  `python tools/build.py --without-licence non-commercial,terms-forbid`. What states no licence is then still in it. Any group
  can be left out this way, several with commas between them.

These terms are for everything in `data/`, for the lists that some programs in `tools/importers/` read (`.txt`, `.csv`), and for the packs. `tools/tests/fixture/` holds
made-up stations and is CC0. The programs are MIT (`LICENSE` at the top).

Whichever you use, name the sources: `ATTRIBUTION.txt` in this folder and beside the packs has the text, the open sources in a part of their own (`ATTRIBUTION-open.txt` has only what the open pack needs), and the pack holds it too
(`meta`, key `attribution`). What people add by hand is CC0. Logos are trademarks of their owners; no licence to them is given. Some
are from Wikimedia Commons under CC BY or CC BY-SA, which covers the picture and not the trademark: `logo.credit` in the packs, `licence` and `author` in `logos/logos.csv`, and the credits name author and licence.

Sources that refused, that forbid the use of their data or that close themselves to programs are not in here: [docs/BLOCKED.md](../docs/BLOCKED.md). To have something removed: [docs/REMOVAL.md](../docs/REMOVAL.md).
