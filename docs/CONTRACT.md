# The contract

What this repository promises to those who read its data, and what binds those who change it. Where another text differs, this one is right.
Why things are as they are: [history/DESIGN.md](history/DESIGN.md), which binds nobody. How to contribute: [CONTRIBUTING.md](CONTRIBUTING.md).

## A short example
Which station is it, and what is its logo? Everything is in one file: `bearer` has the codes and frequencies, `station` the name, `logo` the picture.

```python
import sqlite3


def station(pack, country, khz, pi):
    """(id, name, logo) of the station with this RDS code on this frequency, or None when it isn't sure. logo: a WebP picture, or None."""
    con = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
    rows = con.execute("""
        SELECT DISTINCT s.id, s.name, l.webp, b.key_class, b.freq_khz
        FROM bearer b JOIN station s ON s.id = b.station LEFT JOIN logo l ON l.hash = s.logo
        WHERE b.system = 'fm' AND b.code = :pi AND b.until IS NULL AND s.status = 'active'
          AND (b.country = :country OR b.country IN (SELECT other FROM neighbour WHERE country = :country))""", {"country": country, "pi": pi}).fetchall()
    con.close()
    here = [r for r in rows if r[4] and abs(r[4] - khz) <= 50]
    if here or country in ("US", "CA", "MX"):  # there a code says nothing without its frequency
        rows = here
    if len({r[0] for r in rows}) != 1 or any(r[3] == "ambiguous" for r in rows):
        return None  # several stations: no answer is better than a wrong name
    return rows[0][:3]


if __name__ == "__main__":
    print(station("fmbassy-world.sqlite", "GB", 89100, "C202")[:2])  # ('gb-sxgq8', 'BBC Radio 2')
```

This is enough for a receiver that gets an RDS code which is listed. Without a code many stations share a frequency, and then the place decides. For that, for the regional codes of a network,
and for codes that are worked out from call signs (United States, Canada), take the full rules below ("Lookup") or `tools/lookup.py`, one file without dependencies:

```python
from lookup import Pack
Pack("fmbassy-world.sqlite").fm(khz=89100, pi="C202", country="GB")  # {'id': 'gb-sxgq8', 'name': 'BBC Radio 2', 'certainty': 'exact', ...}
```

## Compatibility
Two numbers: the **pack schema** (`PRAGMA user_version`, `schema` in index.json), now 1, and the **CSV format** of `data/` with `_sources/` and `_tables/`
(`tools/schema/version.txt`, `csv_format` in the pack's `meta`), now 1.

Within a number only additions come. So a reader
1. reads columns by their name, never by their place, and ignores tables and columns it does not know: new optional ones may appear;
2. takes every list of values as open: a `system` it does not know is skipped, a station of an unknown `kind` is a plain station, an unknown
   `status`, `key_class`, `basis`, `use` or link `kind` means nothing to it;
3. never stores `bearer.id`: it is a row number and another one in the next pack. What may be stored is a station's id;
4. follows `replaced_by` when a stored id has one. One step is enough: a replaced station never points to another replaced one (checked);
5. compares versions as three numbers: 2026.12.10 is newer than 2026.12.9;
6. keeps its old pack when it meets a schema it does not know.

`index.json` and the plain file names below belong to schema 1 for ever. A later schema gets file names and an index of its own, so that a reader
of schema 1 never downloads something it cannot read. Removing or renaming a column, or giving one another meaning, needs a new number.

Shortwave schedules (a frequency at certain hours in a certain language) are out of scope: neither the CSV files nor the pack have a place for them.

## Folders
| Folder | What is in it |
|---|---|
| `data/<cc>/` | the CSV files of a country |
| `data/_sources/`, `data/_tables/` | a file for each source; lists that are not about one country (codes, regions, blocked sources) |
| `logos/` | the pictures and where they are from |
| `docs/` | this file, [the coverage of every country](COVERAGE.md), `numbers.json` with the totals, how to help |
| `licences/` | the terms of the data and the credits. `LICENSE` at the top is for the programs only |
| `tools/` | the programs, with `importers/`, `schema/` (the columns) and `tests/` |

## Ids
A station's id is `<cc>-<5 characters>` (Crockford base 32, lower case), random, without meaning. The country is where the row was first filed.
- An id stays with its station for ever: renamed, moved to another frequency, closed (`until`). It is never used for another station.
- No id disappears. `tools/check.py --base <commit>` refuses a change that loses one. A station taken out on purpose (its source may not be used, or its
  owner objects) leaves the line `<id> retired` in `data/<cc>/ids.txt`. That file holds retired ids and nothing else.
- **Two rows were one station**: the row that loses gets `until` and `replaced_by`; the other keeps its id.
- **One station becomes two**: the part that keeps the code (PI, service id, call sign, licence number) keeps the id, the other gets a new one. When both
  keep a code, or neither has one, the part with the name keeps it.
- A code that is used again later by somebody else is a new station with a new id.

## Entities
**station**: one programme as its codes identify it, with a name, a logo, an id. **bearer**: one way it is on the air: a system, its codes, a frequency or an
ensemble, perhaps a site. A **relay** (`kind=relay`) is a licensed transmitter that repeats another station, which its source does not name. **logo**: a picture, stored once however many stations show it. A **parent** is what others name in `network`: a **network** (`kind=network`, no programme itself), or a
normal station, a brand with local stations.

- A regional programme with a name of its own is a station with `network=<parent>`. Its own name always counts. Only a logo or website it lacks comes from the parent: the packs fill in the logo
  (`station.logo_inherited` = 1), a reader takes the website itself.
- One level only: a parent has no `network`, is no relay, and nobody is their own parent. So the family of a row is `network`, or its own id where that is empty. `regional` = 1 belongs on a `kind=network` alone.
- North America: a station per licence. A translator is a further transmitter of its parent station.
- A relay has an id and rows of its own. Its name may be only a call sign, a licence number or a frequency: not one to show as a brand. Once the station it repeats is known, its rows go there
  and it gets `until` and `replaced_by`. A reader may leave relays out of lists of stations; a lookup uses them like any other.
- A different programme is a different station: HD Radio's subchannels 2 to 8, secondary DAB services.
- `bearer.country` is the folder the row lies in, so the country of its station, not of the hill the mast stands on.
- A station in two countries that are not neighbours is two stations, one per country, joined by `network`.
- One frequency and site is one row, never a list in a cell. A national network with one PI may leave `freq_khz` empty: any frequency.

## CSV files
One folder per country; one JSON Schema per file in `tools/schema/` is the only definition of its columns and their order. UTF-8, comma, LF, sorted by
`x-sort`. Every file has all columns of its schema, in that order,
also those that are empty in the whole country. A kind that `split` in `country.yaml` names lies in one file per region (`fm-ca.csv`); no other does. A single file stays under 1MB.

- **`conf`**: 3 = the regulator or the broadcaster itself says so; 2 = two independent sources agree; 1 = one other source. Packs hold 2 and 3. A
  wrong answer is worse than none.
- **`src`** names `data/_sources/<id>.yaml`: address, licence, attribution, the date it was last read (`fetched`). A fact from another source than its row's has
  a line in `origins.csv`.
- **`seen`** is when the row last changed, not when it was last looked at: that says `fetched` of its source. A row counts one level less
  when the later of the two is three years ago.
- `until` closes a row, a row is never deleted. A station with `until` and `replaced_by` is a tombstone.
- `links.csv` holds only what lasts. When a link was last asked, and how often it failed, is the state of `tools/check_links.py` and lies outside git;
  only `dead`, after three failures in a row, is written here.
- Two active stations with the same key in one place are an error; `shared=1` on both says that they really share it, and a lookup answers nothing.
- When sources differ: on the air wins for codes and PS; the regulator for frequency, site, licence and call sign; the broadcaster for name and logo.
- Unlicensed lists may point at a code to look for. The row is written from what the broadcaster, the regulator or an openly licensed source says, and
  names that source. No copy of somebody's list.
- No private person in any file: a licence holder who is one is left out. Coordinates have two decimals.

**Names.** `name` is what to show, in the station's own script, with `lang`; `name_latin` the same in Latin letters. All others are in `names.csv`: official (in the
language of `lang`), brand (as listeners know it; takes the place of a call sign), former, callsign, short (16 characters at most), other. A device
shows the name whose language is the user's, else `name` if it can draw the script, else `name_latin`. PS and DAB label stay as they are sent: for matching, not for show.

**Completeness** (`country.yaml`, a level for each of FM, AM and DAB, with date and basis):

| Level | Meaning |
|---|---|
| `none` | no row |
| `some` | rows, and nobody knows how many are missing |
| `national` | the national networks |
| `major` | also the regional networks and the big cities' stations |
| `most` | at least eight in ten |
| `complete` | an official table as of that date |
| `n/a` | the system is not used |

A pack states the level of what it holds: up to 20% of a country's transmitters missing (confidence 1, or a source left out) makes `complete` `most`, more
makes it `major`, all of them `none`; `some` stays `some` while a row is left.

**How much of a country's FM is here** (`country.yaml`, `fm_total` and its five companions, all optional): a published count, or the entries of an official list with those we left out. Never an extrapolation.

| Key | Meaning |
|---|---|
| `fm_total` | the number |
| `fm_total_unit` | what it counts: `transmitters` (a frequency at a place) or `stations` (programmes or licences) |
| `fm_total_year` | the year it speaks of |
| `fm_total_kind` | `official`: the regulator's, the ministry's or the operator's count, or the entries of its list; `estimate`: anybody else's, or a rounded number |
| `fm_total_source` | the address |
| `fm_total_note` | what was added up or left out |

`docs/numbers.json` has the percentage made of it: `fm_percent`, by country code, with `percent`, `have`, `total`, `unit`, `year`, `kind`, `source`. `have` is counted in the unit of the
total: active rows of confidence 2 and 3, as the packs take them; only those with a frequency as transmitters. It is rounded down to a tenth. More here than the total is an error of the check. A country without a
credible count has no entry and gets no percentage. 
With a total the word follows from the percentage: `complete` from 95% (only against an official total of transmitters: one of stations says nothing of missing relays, an estimate mostly counts what is here), `most` from 80%, `major` from 50%; below that `national` where the national networks are in, else `some`. The check refuses another word.
Without a total the word is a judgement. A total that counts AM stations too is not one of FM and stays out.

## Keys

| System | Key | Unique |
|---|---|---|
| FM with RDS | country + PI | national and regional codes by design; local ones (second digit 0) are used again elsewhere, so the frequency counts too |
| FM in US, CA, MX | call sign + frequency | the PI is no key: border stations, translators and small stations send wrong ones |
| FM, AM without a code | country + frequency + place | never by itself |
| DAB | ECC + service id | meant to be, worldwide; the ensemble id only narrows it |
| HD Radio | country + facility id + subchannel | for the life of the licence |

`key_class` says what the build found for the row's own key among all active rows: `unique`; `by-frequency` (the others are on other frequencies); `by-site` (only a place
decides); `by-ensemble`; `ambiguous`; `closed`. A call sign's `unique` says nothing about its frequency.

## Lookup
`tools/lookup.py` is the reference, `tools/tests/vectors.json` its cases for other languages (on a pack built from `tools/tests/fixture`). Only active rows count. The answer is
a station and its certainty (`exact`, `network`, `region`), or nothing.

**FM with a PI**
1. Outside the Americas: the rows with exactly this PI in the countries it can mean. With an ECC that is the country of first digit and ECC (`rds_country`); without one, the
   receiver's own country and its neighbours (`neighbour`), those of them that have this first digit.
2. If any of these rows has the tuned frequency (within 50kHz), only it. Rows without a frequency count when none has it.
3. One station, and no row `ambiguous`: `exact`, under its own name. Several, all of one family (a parent and its stations, or some of these): the parent, `network`.
4. Else a steady PS that is that of one of them; else, by place (below), the rows that are not `ambiguous`; else their parent, if they all have the same.
5. No row at all, and the second digit is 4 to F: the network (`kind=network`, `regional=1`) that has a row of its own, or stations with regional codes, with the same first and the
   same last two digits. Exactly one: `network`.
6. A receiver in US, CA or MX: a PI counts only together with the frequency. The rows with both; if there are none, the station with a row on this very frequency whose call sign gives the PI:
   - United States: NRSC-4-B annex D, exceptions in `rbds_special`. A first digit 1 also stands for the call sign's own (D.7.4, for traffic data): WMIA is 7528 or 1528.
   - Canada: the calls CFA, CFAA to CFZZ, then CH, CI, CJ and CK in the same way, are counted from C101 on, codes ending in 00 left out (CJXY = CBCB, CKZZ = CEC3); VOAR is CEC4, VOCM CEC5. A rebroadcaster
     (CJXY-FM-1) has its station's code. The two countries' codes never meet.
   - Mexico has no such rule.

   Several such stations: the one within reach by place (below), else nothing. A booster (KPCC-FM2) counts as its station.
7. A PI the pack doesn't know here (no active row of the countries it can mean has it, step 5 finds no network, and in the US, CA and MX it stands for no call sign and no row on this
   frequency has it): as without a code, below, with three differences. Only rows without a code count, because another code is another station. Only those of the countries the PI's first
   digit (and ECC) can mean. And the answer is `region`, also where the place found it. So a known PI that steps 1 to 6 leave open stays without an answer.

**FM or AM without a code**: the rows on the frequency (FM within 50kHz, AM within 1kHz) in the receiver's country, and in its neighbours only when the own country is `most` or `complete` for the
system.
- *By place*, when the receiver knows its own: distance divided by `reach_km`. `exact` if the nearest station is within its reach and the next is at least twice as far in these
  units (three times when the nearest one's `site_kind` is `town`). A neighbour's station is no answer while an own one on the frequency has no known place. Two or more within reach: nothing.
- *By region*, if there was nobody within reach: the rows of the receiver's region and of those touching it (`bearer_region`, `region_neighbour`); a row without a region counts as here. One
  station: `region`. Only where every country these regions lie in is `complete` for the system: where stations are missing, the only one listed may not be the only one there. The region of a position is that of the nearest `region_anchor` of
  the own country; neither ever leaves the device.

**DAB**: the rows with ECC and service id; without an ECC the countries as in step 1. Rows with the tuned ensemble id win over those without. An `ambiguous` one: nothing.

**HD Radio**: facility id and subchannel; without one the main programme. A subchannel that is not listed gives nothing.

**The logo** of an answer is the station's own, else its parent's; then the answer says whose (`logo_from`).

**The text on the air** is compared with `ps` or `label` (letters and digits only). When it is none of the listed ones the answer carries `text_mismatch`: the code
may be old or reused, and the caller decides.

## The packs
SQLite 3, `application_id` 0x464D4259 ("FMBY"), readable by SQLite 3.19 (Android 8), in place, without unpacking.

| File | What it is |
|---|---|
| `fmbassy-world.sqlite` | **Full pack.** Everything, with the pictures. Free for personal and other non-commercial use: some of its sources state no licence, a few allow nothing else, and of a few the site's terms forbid copying. `source.use` says it for each. |
| `fmbassy-open.sqlite` | **Open pack**, for commercial use. Only sources under open licences. Every row may be used commercially, with the attribution. The logos are in no licence, here either. |
| `fmbassy-world-128px.sqlite`, `fmbassy-open-128px.sqlite` | The same two with pictures of at most 128px instead of 512px. `logo.hash` is the large picture's, so a logo has one name in every pack |
| `fmbassy-world-nologo.sqlite`, `fmbassy-open-nologo.sqlite` | The same two with the pictures' hashes only (`logo.webp` is NULL) |
| the same `.gz` | What devices download for an update ([UPDATES.md](UPDATES.md)) |
| `logos-<version>.sqlite` | `picture(hash, webp)`: the pictures this release names and the one before did not, whether new or back again. Never changes afterwards |
| `json/<CC>.json`, `json/<CC>-open.json` | One country as JSON (`schema`, `version`, `date`, `country`, `licence`, `attribution`, `stations`), each station with its transmitters. A release has them only inside `fmbassy-json-<version>.zip` |
| `fmbassy-logo-originals-<version>.zip` | What the stations' servers gave, PNG and ICO as lossless WebP: the published logos can be made from it again (`tools/logos/rebuild.py`) |
| `ATTRIBUTION.txt`, `ATTRIBUTION-open.txt` | The credits; also in `meta.attribution`, to be shown to users. The first has every source, the open ones in a part of their own; the second only what the open pack needs |
| `index.json` | Version, and for each file above its `kind` (`world`, `world-128px`, `world-nologo`, `world-data` for the `.gz`; the same with `open`; `pictures`, `json-archive`, `originals`), licence, size, SHA-256 and `logos`, how many different pictures it shows or holds; the countries with their levels and numbers |
| `SHA256SUMS` | The checksum of every file of the release, for `sha256sum -c` |

`tools/build.py` makes the packs, `tools/release.py` then the two archives and `SHA256SUMS`. `--country-packs` also writes `fmbassy-<CC>.sqlite`. They are for whoever needs one, and in no release.
The releases are not signed ([UPDATES.md](UPDATES.md)).
Version: `YYYY.MM.N`, without leading zeros; every release has a higher one than the last, and its tag is `v<version>`. The same input gives the same bytes with the same SQLite version.

**Tables** (bold: primary key)

<!-- tables: python tools/contract.py -->
| Table | Columns | |
|---|---|---|
| `meta` | **key**, value | schema, version, date, licence, attribution, logo_notice, logos (how many), csv_format |
| `country` | **code**, name, fm_level, am_level, dab_level, as_of, fm_as_of, am_as_of, dab_as_of, rds, fm_low_khz, fm_high_khz, fm_step_khz, am_step_khz, notes | the levels of completeness and the date of each, whether receivers get RDS codes, the FM band; as_of: the newest of the three dates |
| `station` | **id**, kind, country, name, lang, name_latin, short, aka, callsign, network, regional, website, wikidata, genre, languages, owner, logo, logo_dark, logo_inherited, status, since, until, replaced_by, conf, source | status: active, closed or replaced; aka: the other names in one text, for a search; genre and languages: words separated by a space; logo, logo_dark: logo.hash |
| `name` | station, kind, lang, name, until, conf, source | every other name; kind: official, brand, former, callsign, short, other |
| `link` | **station**, **kind**, **url**, format | addresses the broadcaster publishes |
| `bearer` | **id**, station, system, country, ecc, code, scope, freq_khz, callsign, facility, text, text_short, site, lat, lon, site_kind, kw, kw_night, reach_km, key_class, conf, since, until, source | a transmitter, or a service in a DAB ensemble, or a whole network's code. code: PI or service id; scope: ensemble id, or HD subchannel; text: PS or label |
| `bearer_region` | **bearer**, **region** | its own region first of all, and each region with an anchor point within reach_km |
| `region` | **code**, country, name, name_latin | ISO 3166-2 |
| `region_neighbour` | **region**, **other** | regions that touch |
| `region_anchor` | **region**, **lat**, **lon** | a few points per region, to find the region of a position |
| `ensemble` | ecc, eid, label, block, area, country, mux | eid or mux (the regulator's own key) is there |
| `ensemble_site` | ecc, eid, block, site, lat, lon, kw, tii, country, mux | the transmitters of a DAB ensemble |
| `logo` | **hash**, width, height, bg, plate, basis, holder, licence, credit, webp | hash: the first 16 hex digits of the WebP's SHA-256; webp is NULL in a pack without pictures; licence, credit: of a picture from Wikimedia Commons |
| `rds_country` | **nibble**, **ecc**, country | which country a PI's first digit and ECC mean |
| `neighbour` | **country**, **other** | countries whose stations are heard |
| `rbds_special` | **pi**, callsign | US and Canadian PIs the formula does not give |
| `origin` | kind, station, key, field, source, url, conf, bearer | single fields that come from another source than their row. kind: the CSV file; bearer: the transmitter's row, empty for a field of the station; key: how the CSV names the row, for people |
| `source` | **id**, title, url, licence, attribution, use | use: open, share-alike, none-stated, non-commercial or terms-forbid |
| `fm` | name, station, country, pi, ecc, ps, freq_khz, callsign, facility, site, site_kind, lat, lon, erp_kw, since, until, conf, src, licence, use | view with the names of the CSV columns, the station's name and the row's licence |
| `am` | name, station, country, freq_khz, callsign, facility, site, site_kind, lat, lon, kw_day, kw_night, since, until, conf, src, licence, use | the same for AM |
| `dab` | name, station, country, sid, ecc, eid, label, short_label, since, until, conf, src, licence, use | the same for DAB |
| `hd` | name, station, country, facility, subchannel, freq_khz, callsign, since, until, conf, src, licence, use | the same for HD Radio; subchannel 1 is the station itself |
<!-- /tables -->

**From a CSV column to the pack.** What has another name there; every other column keeps its name.

| CSV | Pack | |
|---|---|---|
| `fm.pi`, `dab.sid`, `drm.sid` | `bearer.code` | `pi` and `sid` in the views |
| `dab.eid`, `hd.subchannel` | `bearer.scope` | |
| `fm.ps`, `dab.label` | `bearer.text` | |
| `dab.short_label` | `bearer.text_short` | |
| `fm.erp_kw`, `am.kw_day` | `bearer.kw` | `dabtx.erp_kw`: `ensemble_site.kw` |
| the file's name | `bearer.system` | |
| `region` of a transmitter | `bearer_region` | with the regions it can be heard in |
| `src` | `source` | `src` in the views |
| `fm.shared` | | `bearer.key_class` = `ambiguous` |
| `facts.csv`, a brand in `names.csv` | `station` | laid over `stations.csv`, the surest first |
| `regions.neighbours`, `regions.anchors` | `region_neighbour`, `region_anchor` | |
| `origins.table` | `origin.kind` | |
| `seen`, `src2`, `station.area`, `links.dead`, `links.note` | | not in the pack |

- Frequencies are integers in kHz, `system` is lower case (`fm`, `am`, `dab`, `hd`, `drm`), codes are upper-case hex.
- `station.callsign` equal to `name`: no name on air is known, it is a call sign or what the licence says (Brazil: its kind and number; Spain: "Emisora municipal de" a town).
  Don't show it as the station's name; `bearer.site` has the town. `tools/lookup.py` marks such an answer `nameless`.
- `hd`: `facility` and `scope`, the subchannel. 1 is the station itself.
- An ensemble whose id is not published has `eid` NULL and `mux`; such a row never answers a lookup by ensemble id.
- `reach_km` is how far a transmitter is usually heard, from its power. It is shorter where a source that is not in the pack (one weak list, or a licence this edition may not carry)
  has another station on the frequency nearby: then nobody but the clearly nearer station is answered.
- `bearer_region` has the transmitter's own region and every one with an anchor point within its reach: "the only one here" must know all that can be heard.
- A field whose own source (`origin`) is left out of a pack is empty in it.
- `country` has every country of the repository, also one without a station in the pack: its only rows come from one source (confidence 1), or all its sources are left out of the open pack.
  Its levels are then `none`, and a lookup there answers nothing. `index.json` has `stations` 0 for it.
- `station.wikidata` is filled for stations in the US, where the regulator's number leads to the item; elsewhere it is mostly empty.
- `logo.holder` is whose logo it is, as far as the pack's own sources say; empty is common in the open pack. `logo.licence` and `logo.credit` are filled for pictures of Wikimedia Commons:
  one under CC BY or CC BY-SA must be shown with its `credit`, which `meta.attribution` has too. That licence is the picture's, not the data's.

## Logos
- `logos/<cc>/<first character of the id>/<station id>.webp`, `-dark` for the variant on dark ground; `logos/logos.csv` is the index. WebP, square canvas, the logo whole with its own margins, never
  cropped, stretched or enlarged, at most 512px.
- `weak` in logos.csv: why a better picture should replace this one first; not in the packs.
- **Frozen**: a picture's key in the packs is the first 16 hex digits of the SHA-256 of the published WebP (`hash` in logos.csv is another one, the master file's). `PACK` = 512 (the
  longer side at most) and `QUALITY` = 80 in `tools/logos/pictures.py` stay as they are, and a published WebP is encoded once: only a changed logo is encoded again, because another encoder
  gives other bytes and every device would load every picture anew.
- Every logo that surely belongs to the station is in, with `basis`, `origin_url` and `page_url`; `--logos free-only` leaves out all but the free ones. In doubt: none. The marks
  belong to the stations (`meta.logo_notice`, to be shown with the credits); no data licence covers them.
- What wins: one a person chose (`pin=1`); the station's own current one; Wikimedia Commons; collections made for radios; Radio-Browser. Under 128px only when there is
  nothing else, under 64px never.
- Taken down on request ([REMOVAL.md](REMOVAL.md)): the hash goes into `logos/blocked.csv` for good, an extra release follows, and devices delete what the data no longer names.
  Pictures whose site forbids the use are in no pack.

## Licences
Every source is in one of these groups, by its own words; `use` in the pack's `source` table and in the views says which.

| `source.use` | Meaning | Full pack | Open pack |
|---|---|---|---|
| `open` | an open licence or a stated permission; attribution | yes | yes |
| `share-alike` | CC BY-SA: Wikipedia | yes | no |
| `none-stated` | no terms found, or only a general copyright notice; we can give no licence | yes | no |
| `non-commercial` | reuse for that only, on the terms quoted in the credits | yes | no |
| `terms-forbid` | the site's general terms forbid copying its contents; single facts only, removable on request; we can give no licence | yes | no |

- `tools/build.py --without-licence terms-forbid` leaves such a group out of a pack (any groups, comma separated).
- A refusal, or terms against the use of the data itself, keeps a source out: `data/_tables/blocked.csv`, readable in [BLOCKED.md](BLOCKED.md). Above all FMLIST / FMSCAN and the NAB / NRSC code table, of which nothing is
  stored anywhere. Importers refuse a blocked source and the check fails on it. `data/_tables/closed_hosts.csv`: hosts whose service information closes itself to programs; never a source.
- `redistribute: no` in a source keeps its rows out of every pack.
- What is read from Wikipedia is `CC-BY-SA-4.0`, single cells of a table too.
- Every pack is checked when it is built (`tools/check.py --pack`): no unknown licence, nothing blocked, only open sources in an open pack.
- Contributions by people: CC0. Code: MIT. For readers: [LICENSE-DATA.md](../licences/LICENSE-DATA.md).
