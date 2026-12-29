# Logos

Finds one logo per station, from the sources and in the order of `docs/CONTRACT.md` (Logos), and keeps them current.
Python 3.11+ with Pillow, numpy and requests; `rsvg-convert` (librsvg) draws the SVGs, on Windows inside WSL. Run with `python -I`.

| Step | |
|---|---|
| `collect.py lists` | reads the lists once: lead pictures from the dumps, the collections |
| `collect.py collect --sample 700` | a sample over every country, with the numbers a whole run would give |
| `collect.py collect [--countries GB,FR]` | everything; writes `<cache>/logos.csv`; goes on where it stopped (every answer is kept) |
| `sheet.py --countries GB --out DIR` | contact sheets, to be looked at before publishing |
| `review.py --out DIR [--rest] [--seen list.txt,...]` | every first-choice picture once, 126 on a sheet; `--rest`: the runners-up; `--seen` leaves out what was looked at |
| `publish.py GB` (or `ALL`) | the checked countries into `logos/` (see `logos/README.md`) |
| `repack.py [--count]` | after `PACK` or `QUALITY` in `pictures.py` changed: every picture again from its master, no network; then `publish.py ALL` |
| `larger.py [--below 256]` | larger originals of small logos, on the same server; then `collect` again |
| `sharper.py [N]` | the same logo with more real detail, from any source, for those shown below 512px; `measure` shows how well detail is told |
| `public.py [offer FOLDER]` | which logos may stand in a public tree, and why the others may not; `offer`: their originals without personal metadata, PNG and ICO as lossless WebP where smaller, with an `originals.csv` of their own |
| `wanted.py` | stations without a logo or with a small one, the most heard first: `work/wanted.csv` |
| `guess.py FILE` | the own site of stations that list none: likely addresses, kept when the page proves itself |
| `webfind.py look FILE` | what pages found by hand or by a search offer, on a sheet; `take FILE N,N` writes `searched.csv`, which `collect` reads. Pages whose terms forbid the use of their pictures give none |
| `alike.py pairs`, `measure` | compares the two pictures of every station with two sources; those not clearly the same go side by side onto sheets |
| `originals.py` | the pictures in use as their servers give them |
| `rebuild.py [--check] [--from FOLDER]` | `logos/<cc>/` again from the originals alone, without cache or network; `--from`: from the unpacked archive of originals of a release |
| `refresh.py check`, `upgrade`, `accept`, `refuse` | the monthly run: see its head |
| `tests/test_logos.py` | the tests |

`rank` 1 is the picture shown. Higher ranks are the best pictures of other groups (`basis`), so that a build can leave a
group out: `radiodns` (service information), `identification` (the station's own site), `pd-text` / `free` / `commons` (Wikimedia;
`commons` = its licence is not a free one), `pack` (collections by code), `radio-browser`.

A picture counts for a station only by a code (RadioDNS, collections), an item that is surely the station (id, licence number, call
sign with frequency, a name only one station of the country has) or a home page that names it. A picture several unrelated
stations carry belongs to a site builder or a directory and is refused. In doubt: none.
`<cache>/blocked.csv` (hash, station or empty for all, why, date) is never offered again.
`<cache>/held_sites.csv` (site, its words, date) names the sites whose terms forbid the use of their own logo, read by a person. Such a logo
is in no pack and in no public tree; nothing new is taken there. The same goes for logos of a portal of many stations and for the hosts
in `data/_tables/` that refuse programs, and for copies elsewhere when the station's own site refuses.

`holder` is the station's owner or the station, never the person who uploaded a file. `author` is
whom the file's page names, for the pictures under a free licence that wants it.

Two pictures are clearly the same when `alike.py` gives 0.90 or more, and 0.985 with the same colours when another station of the country shares
a word of the name. Measured 2026-12-28: 0 of 4,000 random pairs of two stations pass 0.50; of 956 pairs of stations with a common word 43 pass
0.90, about half of them sisters that differ in a line or a colour, hence the second limit; of 300 stations with two sources 104 pass.
What passes is noted in `logos.csv` ("matches the logo of ..."); the rest is for the eye, never dropped by the program.

A full run also writes `<cache>/work/wanted-wikimedia.csv`: Wikimedia pictures that would be used but were not fetched.

The logos belong to their stations; no licence of this project covers them (`logos/README.md`).

## Where the lists come from

`net.py` asks robots.txt before every address and has no way around it. The first 401, 403 or 429 closes a site for every later run
(`<cache>/refused_hosts.csv`); Wikimedia's hosts are asked only with a contact address of the project (`<cache>/contact.txt`, told to them alone).

| List | Source |
|---|---|
| Radio-Browser | its published daily dump, `backups.radio-browser.info`, one file (shared: `fmbassy-cache/core/rb/`) |
| Articles' lead pictures | Wikimedia's dumps, `<lang>wiki-latest-page_props.sql.gz`, one file per wiki and release, read and deleted |
| Pictures | `upload.wikimedia.org` (its robots.txt closes only `/wikipedia/commons/archive/`); licences from the file pages under `/wiki/` |
| Service information | the broadcasters' RadioDNS files, found by DNS |

**To be made again:** `work/wikidata.json.gz` (31,210 station items: names, countries, call signs, licence numbers, websites, logo
file names; Wikidata, CC0) was read on 2026-12-28 through `query.wikidata.org/sparql`, which that host's robots.txt closes to
programs. It is the only thing still in use that came that way; no picture did. Articles, infoboxes and Radio-Browser answers read over
`/w/api.php` and `de1.api.radio-browser.info` the same morning were deleted. The next list has to come from a Wikidata dump
(or from the `wikidata` column of `stations.csv`).
