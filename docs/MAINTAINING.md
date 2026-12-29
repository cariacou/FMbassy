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

`data/<cc>/ids.txt` holds the retired ids, one `<id> retired` a line: the station was taken out on purpose (its source may not be used), and the id is never used again.
`python tools/check.py --base origin/main` refuses a change that loses an id. After an import look at what `tools/refresh.py` reports with LOOK: an id whose name and transmitters are all others
may have been given to a different station.

A row may have `origin={field: [(src, conf, seen, url)]}` (`euwest_lib.Build` does it by itself), and `stationdb.write` keeps `origins.csv`: a line moves when its row's key changes and goes when
the row or the value goes. A station may have `aka="One | Two"`: `stationdb.save` files the names, and the old name of a renamed station as `former`.

What is due, and how each source is read again: [REFRESH.md](REFRESH.md). Once a month: `python tools/check_links.py --state <file outside git>`.

## Taking something out on request
Add the source to `data/_tables/blocked.csv` with the status `removed`, run `python tools/blocked.py`, delete `data/_sources/<id>.yaml`, and take its
rows out with `python tools/remove_source.py <id>`. A logo goes into `logos/blocked.csv`.

## A release
```sh
sh tools/prepush.sh                                                  # all checks and tests
python tools/build.py --previous <last index.json> --earlier-pictures <folder with the logos-*.sqlite of the releases before>
python tools/readme.py && python tools/frontpage.py --png            # README, COVERAGE.md, numbers.json, UPDATES.md, credits: commit them
python tools/release.py build <folder of originals> --previous <last index.json>
python tools/release_notes.py build
```
The files of `build/` then go into a release with the tag `v<version>`. The newest release is the one devices find ([UPDATES.md](UPDATES.md)), so a trial is never published as a normal release.
After a take-down build without `--earlier-pictures`.
