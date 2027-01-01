# Maintaining

For those who fetch, import, check and release. What binds everybody is [CONTRACT.md](CONTRACT.md); the files and their columns are in [CONTRIBUTING.md](CONTRIBUTING.md); every program is
listed in [tools/README.md](../tools/README.md).

## Fetching
- `tools/polite.py` is the one check for every program that fetches. In robots.txt the rules for our own name and for `*` count, and we always ask under our own name. A robots.txt
  that answers 4xx does not exist (RFC 9309); a server error or no answer is a no. At most one request a second per site, no logins.
- A host that refuses our requests gets no more of them: it goes into `data/_tables/no_program.csv`. What we have from it stays; the next edition is saved by a person. No other name, no mirror.
- A data file that its publisher offers for download under open terms may be fetched as that one file, once per release, even when robots.txt keeps crawlers off the host. Never query pages, never
  a disallowed path.
- Wikipedia: `/wiki/<article>` pages only, one request a second over all languages together, or the files of dumps.wikimedia.org. Radio-Browser: the daily file of backups.radio-browser.info, once per release.
- Downloads go into a folder beside the repository, never into git, and no path of anyone's computer into a file.

## Importers
Every importer writes through `stationdb.save` (tools/stationdb.py); `common.Table.save`, `euwest_lib.Build.write` and
`apac_common.Country.save` call it. What it does:
1. A station keeps its id: found by the regulator's number, then by a name only one station has, then by its transmitters.
2. A row whose `src` is not one of the importer's sources stays as it is, and wins over the importer's row for the same transmitter. So a
   row a person corrected gets another `src`. An importer whose sources vary from run to run names them all (`own=`).
3. What is no longer listed is closed (`until`), never dropped. Only for a transmitter the importer listed by mistake: `forget=True`.
4. A station that became part of another one: `until` and `replaced_by`.
5. An owner that is a private person is left empty (`stationdb.is_person`, a guess by given names: look at new owners yourself).
6. A source we may not or cannot use goes into `data/_tables/blocked.csv` with the exact sentence of its terms, then run `python tools/blocked.py`
   (it writes `docs/BLOCKED.md`). Importers refuse such a source, the next import drops its rows, and the check fails on it. Look there
   first when you find a new source. Never add rows copied from a blocked source, not even marked as such.

**Names, closures and doubles a person looked up** are in `data/_tables/name_decisions.csv`, one line each with the page that proves it: `name`, `noname`, `close`, `merge`, `move`, `network`. After every import
`python tools/importers/station_names.py [cc ...]` lays them over the country again (the `run` column of `refresh.csv` does it). A name goes into `names.csv` as the brand, source `station-names`; the
regulator's stays in `stations.csv`. A test fails when an import has undone a line. A wrong name you find: add a line, never edit `names.csv` by hand.

`data/<cc>/ids.txt` holds the retired ids, one `<id> retired` a line: the station was taken out on purpose (its source may not be used), and the id is never used again.
`python tools/check.py --base origin/main` refuses a change that loses an id. After an import look at what `tools/refresh.py` reports with LOOK: an id whose name and transmitters are all others
may have been given to a different station.

A row may have `origin={field: [(src, conf, seen, url)]}` (`euwest_lib.Build` does it by itself), and `stationdb.write` keeps `origins.csv`: a line moves when its row's key changes and goes when
the row or the value goes. A station may have `aka="One | Two"`: `stationdb.save` files the names, and the old name of a renamed station as `former`.

What is due, and how each source is read again: [REFRESH.md](REFRESH.md). Once a month: `python tools/check_links.py --state <file outside git>`.
Every quarter: `python -I tools/lost_websites.py --fetch`. A domain a station gives up is soon a gambling page; the tool lists them, and `data/_tables/lost_hosts.csv` keeps them out.

## Taking something out on request
Add the source to `data/_tables/blocked.csv` with the status `removed`, run `python tools/blocked.py`, delete `data/_sources/<id>.yaml`, and take its
rows out with `python tools/remove_source.py <id>`. A logo goes into `logos/blocked.csv`.

## A release
**Always in the exported, public copy, never in a working tree with more in it.** Such a tree has logos that were not cleared for the public, and a pack built from it picks them up. `tools/build.py` says so there,
and `tools/release.py` refuses: it stops in a tree with `logos/held.csv`, and when a pack has a logo that its own tree lacks.

```sh
sh tools/prepush.sh                                                  # all checks and tests
python tools/build.py --previous <last index.json> --earlier-pictures <folder of the releases before>
python tools/readme.py && python tools/frontpage.py --png            # README, COVERAGE.md, numbers.json, UPDATES.md, credits: commit them
python tools/release.py build <folder of originals> --previous <last index.json>
python tools/release_notes.py build --previous <last index.json> --news <what is new, a text file>
```
The folder of the releases before has `logos-<version>.sqlite`, `fmbassy-world-nologo.sqlite` and `fmbassy-open-nologo.sqlite` of each, in a folder per release because the names of the packs are always the same:
`gh release download v<version> -p 'logos-*.sqlite' -p 'fmbassy-*-nologo.sqlite' -D <folder>/v<version>`. The packs say which logos a device has deleted meanwhile, so that one that comes back is sent again. The last release's packs are a must; with all of them a picture
that an earlier release forgot is sent too (2026.12.7 needs all: devices that followed every release lack `8e2c098c17cc5b56`, `a3c09a22cee53e40` and `cb71ec83feb863fc`, those with the open pack `0a4925d069407a9c`).

The last program prints the command that makes the release with the tag `v<version>`, every file with its label. GitHub lists the files by name; the label stands there in place of the name and says which
file is for whom. The release is a draft at first, which nobody sees:
1. Run the printed command, which uploads the files and the notes.
2. Push the commit with the new README and data.
3. At once: `gh release edit v<version> --draft=false --latest --target <that commit>`. Only now is the tag made, so it is on the commit the files were built from, and the map is made with that commit's program.

Not the release first and the push later: the tag would be on the old commit, whose data and map program are not the release's. The newest release is the one devices find ([UPDATES.md](UPDATES.md)), so a trial is never
published as a normal release.

**Next step, not done yet: the originals in a release of their own.** `fmbassy-logo-originals-<version>.zip` is more than half of every release, and hardly anybody needs it. It takes:
- a release such as `originals-<version>`, published **before** the data release and with `--latest=false`, or devices would look for `index.json` in it;
- a `url` in its entry of `index.json`, as the earlier pictures files have; [UPDATES.md](UPDATES.md) says now that only those have one;
- `tools/release.py`, which adds the entry, and `tools/release_notes.py`, which links and labels the file.

The map at https://cariacou.github.io/FMbassy/ is made anew from it by itself (`.github/workflows/map.yml`; `tools/webmap.py <pack> <folder>` makes it on a computer).
After a change to the page itself between releases, start that workflow by hand.
After a take-down build without `--earlier-pictures`.
