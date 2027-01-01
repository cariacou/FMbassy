# Contributing

The [issue forms](../../../issues/new/choose) ask for the few things we need. They need a free GitHub account; without one, write to appsupportapp@gmail.com. If you can edit a file in the browser, these recipes do it.
Edit in the browser or in a text editor, not in Excel: it turns the code `1E04` into a number.
What you add yourself is CC0 (public domain). Give facts, never a copy of somebody's list; look into [BLOCKED.md](BLOCKED.md) for the lists we may not use.

## A wrong or missing frequency
1. Open `data/<country>/fm.csv` (or `am.csv`, `dab.csv`; large countries are split by region) and find the row by station id or frequency. The id is in `stations.csv` (United States and Brazil: one file per state, `stations-ca.csv`).
2. Correct the cell, or add a row anywhere: the order is put right later. No longer on the air: don't delete the row, put the date into `until`.
3. In a row you changed, set `src` to `contribution`, `seen` to today and `conf` to `3`, and give the page that proves it in the pull request: the station's own, or the regulator's.
   You only heard it yourself: `conf` is `1`; when a second source agrees it becomes 2 and goes into the packs.

## A wrong name
1. In `data/<country>/stations.csv` correct `name`, and set `src`, `seen` and `conf` as above. Never change or reuse an `id`: a renamed station keeps its own.
2. Put the old name into `names.csv` with the kind `former`, so that it can still be found.
3. North America: the station is listed under its call sign. The name people know goes into `names.csv` with the kind `brand`.

## A wrong website
`data/<country>/facts.csv` has the addresses, one row per station and `conf`. Correct `website` there, or in `stations.csv` when it stands there, and set `src`, `seen` and `conf` as above. The station has
no website any more: empty the cell. A page of a radio directory or a social network is no website of a station: that goes into `links.csv`.

## A missing station
1. `python tools/newid.py fr` prints a fresh id. In the browser make one up: the country, a hyphen and five of the characters `0-9 a-z` without `i l o u`; the check says if it is taken.
2. Add a row to `data/<country>/stations.csv`: `id`, `kind` (`station`), `name`, `lang`, `conf`, `src` (`contribution`) and `seen`; the other cells stay empty, but every comma stays.
3. Add its frequencies to `fm.csv` or `am.csv`, its DAB services to `dab.csv`, with that id in `station`.
4. Without Python the pull request's check tells you what is wrong; with it: `python tools/check.py fr`, and `python tools/check.py --sort fr` puts the order right.

## A logo
Use the logo form with the address of the picture on the station's own website, and the station's id or frequency and town. We load, check and convert it; pictures in a pull request can't be taken.
To have a logo removed: [REMOVAL.md](REMOVAL.md).

A correction with `src=contribution` stays: the programs that read the regulators' tables only change rows of their own source.
How the data is fetched, imported and released: [MAINTAINING.md](MAINTAINING.md).

# The files in detail

`tools/schema/*.schema.json` defines every column (`x-columns` = order, `required`, `x-sort` = sort order). Check your work with
`python tools/check.py fr`; `python tools/check.py --sort fr` puts the rows in order first and gives a new column its empty cells. Errors block, warnings need a look. In a pull request a wrong order is only a warning. What binds everybody:
[CONTRACT.md](CONTRACT.md).

## Files of one country
```
data/fr/
  country.yaml     required
  stations.csv     required
  fm.csv am.csv dab.csv ensembles.csv names.csv links.csv regions.csv     where there is something to say
```
UTF-8 without BOM, LF, comma, header row. Every file has all columns of its schema, in that order, empty ones too. A file stays under 1MB: when one would pass it, name
its kind in `split` of `country.yaml` and run `python tools/check.py --sort fr`; it then lies in one file per region: `fm-<region>.csv`.
Give frequencies in kHz, codes in upper-case hex, coordinates with at most 2 decimals, dates as `YYYY-MM-DD`.

`country.yaml` holds flat `key: value` lines (no lists, no nesting):
```yaml
code: FR
name: France
rds: yes
fm_low_khz: 87500
fm_high_khz: 108000
fm_step_khz: 100
am_step_khz: 9
fm_level: national
fm_as_of: 2026-12-28
fm_basis: The public networks' and the national private networks' own pages
am_level: none
dab_level: none
notes: What a user of the data should know
```
A published count of the country's FM stations or transmitters goes into `fm_total` with `fm_total_unit`, `fm_total_year`, `fm_total_kind`, `fm_total_source` and `fm_total_note` (meaning:
[CONTRACT.md](CONTRACT.md), "Completeness"). Choose the unit that our rows can be counted in too. No credible count: leave them out, never an extrapolation. Then `python tools/readme.py --fm-percent`.

Levels: `none` (no row), `some` (nobody knows how many are missing), `national`, `major`, `most`, `complete`, or `n/a` where the system is not used. From `national` on
a level needs its `_as_of` and `_basis`. `rds`: do receivers get a PI (`yes`, `no`, `partial`).

`stations.csv` (ids: `python tools/newid.py fr 20` prints 20 fresh ones; an id is never reused or changed):
```csv
id,kind,name,lang,name_latin,network,regional,website,wikidata,since,until,replaced_by,genre,languages,owner,area,conf,src,seen
fr-0a1b2,network,Example Radio,fr,,,1,https://example.org/,,,,,,,,,3,fr-example,2026-12-28
fr-3c4d5,station,Example Radio Nord,fr,,fr-0a1b2,,https://example.org/nord,,,,,,,,,3,fr-example,2026-12-28
```
`fm.csv`: a national network with one PI is one row with an empty `freq_khz`:
```csv
station,pi,ecc,ps,freq_khz,callsign,facility,region,site,site_kind,lat,lon,erp_kw,shared,since,until,conf,src,seen
fr-0a1b2,F201,E1,,,,,,,,,,,,,,3,fr-example,2026-12-28
fr-3c4d5,F401,E1,,98100,,,FR-HDF,Lille,town,50.63,3.06,,,,,3,fr-example,2026-12-28
```
- `network` names the parent: a network, or a normal station that has none itself (a brand and its local stations). `kind=network` is only for a parent that is no programme itself. If the network itself is on the air, its own bearer rows
  point at it. A single national station is `kind=station`.
- `region` and `neighbours` list ISO 3166-2 codes separated by one space, `languages` too.
- Two different stations with the same PI on the same frequency within reach of each other, or the same DAB service, are an
  error; stations of one `network` may share a code. If both are really on the air: `shared=1` on both FM rows.
- A station that closed gets `until`; rows are never deleted.
- `kind=relay`: a transmitter that repeats a station its source does not name. You know which one it is? Move its row in `fm.csv` to that station's id, and give the relay `until` (today) and
  `replaced_by` (that id) in `stations.csv`.

`regions.csv` lies in the country's folder: `code,name,name_latin,neighbours,anchors`, anchors as `lat,lon lat,lon` (quoted). The check refuses a
transmitter more than a degree outside its region's box (`data/_tables/region_boxes.csv`, made by `tools/importers/region_boxes.py`: run it after adding regions).

`links.csv`: `station,kind,url,format,note,src`. `dead` is written by `tools/check_links.py` only.

`dabtx.csv`, where a table has it: the transmitters of each ensemble (`ecc,eid,mux,block,region,site,site_kind,lat,lon,erp_kw,tii,...`).
In `ensembles.csv` and `dabtx.csv` `mux` is the regulator's own key of the multiplex (a licence number). `eid` or `mux` must be there.

`names.csv` (`station,kind,lang,name,until,conf,src,src2,seen`): every name but the one in `stations.csv`. `kind`: official (in the language
of `lang`), brand (as listeners know it: 102.7 KIIS FM), former, callsign, short (at most 16 characters), other.
Call signs in `fm.csv` and `am.csv` keep their suffix: WINS-FM and WINS are two stations.

`facts.csv`: what other sources say about a station of `stations.csv` (`station,website,wikidata,genre,languages,owner,
conf,src,src2,seen`), so that the regulator's rows stay as they are. `src2` is a source that confirms the row; conf 2 needs one.

`origins.csv` (`table,station,key,field,src,url,conf,seen`): where a single field comes from when that is not the row's own `src`: a PI from
one place in a row of the regulator, a name matched from another list. The lines of a field name all its sources; no line means the row's
`src`. `url` is the exact page, empty the address in `data/_sources/<id>.yaml`. `lat` speaks for `lon` and `site_kind` too, `pi` for `ecc`. Logos have
their own addresses in `logos.csv`. When a source can't be used for one kind of data, look for the same fact in an independent one and record it here.
A pack without a source leaves only that field empty.

Logos: [CONTRACT.md](CONTRACT.md), "Logos". `logos/blocked.csv` (`hash,station,date`) lists pictures that must not come back.

## Tools
```
python tools/check.py [cc ...]        python tools/report.py [cc ...] [--conflicts]
python tools/build.py                 python tools/lookup.py build/fmbassy-world.sqlite fm --pi C202 --country GB
python -m unittest discover tools/tests
```

## Sources
Each source is one file `data/_sources/<id>.yaml`, id starting with the country (`fr-example`), so nobody edits a shared file:
```yaml
id: fr-example
title: Frequency list of Example Radio
publisher: Example Radio
url: https://example.org/frequences
kind: broadcaster
licence: none-stated
attribution: Example Radio
terms: Single facts read from the broadcaster's own page. No terms against reuse found (3 pages read, 2026-12-28)
redistribute: yes
fetched: 2026-12-28
obtained: program
```
`obtained`: program (our own user agent), hand (a person saved it in a browser) or copy (somebody else's copy; `terms` says whose).
`kind`: regulator, broadcaster, open-data, observation, contribution. `licence`, after reading the site's terms:
- the SPDX id of an open licence, or `LicenseRef-<name>` for a permission in other words; `CC-BY-SA-4.0` for everything read from Wikipedia;
- `none-stated`: no terms of reuse found, or only a general notice ("all rights reserved");
- `terms-forbid`: the site's general terms forbid copying its contents. Such a source is only taken by decision of the maintainers, for single facts; `terms` quotes the sentence. It is in the full pack, never in the open one.
- `non-commercial`: reuse allowed for that only. `terms` quotes the sentence, `attribution` is the credit it asks for.
- Terms against the use of the data itself, or a list that asks for consent: the source stays out and goes into `data/_tables/blocked.csv`.

`terms` says in one line what the site says and where, with the date. `redistribute: no` holds a source back for a while: its rows stay in
the CSVs but go into no pack.
