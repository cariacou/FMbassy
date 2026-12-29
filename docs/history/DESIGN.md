# Why it is built this way

Notes of the design, December 2026. **Binding is only [CONTRACT.md](../CONTRACT.md)**; this keeps the reasons, and what was considered and rejected.

## Goal
A receiver hears codes, not names. The data turns the codes a tuner delivers into a station's name and logo, offline, in any country: for car units, SDR tools, radios, apps.
A wrong name is worse than none, so every key says what it is unique for, and a lookup that is not sure returns nothing. The whole data is downloaded once and looked up on the
device: nobody has to send what he receives or where he is. Not in it: internet streams (Radio-Browser has them), programme schedules, what is playing, coverage maps.

## Entities
Two record types and a picture table. A station is what the codes identify, because code to name is the task: a rename keeps the record, and a brand that moves to
another licence is two edits.
- Rejected: a separate brand entity above the station. The `network` column does it with one table less.
- Rejected as id: a slug of the name (a rename breaks it); PI or call sign (change and are used again); a Wikidata QID (covers few stations; kept as a link); a UUID (unreadable in a diff).

## Keys and lookup
- Uniqueness is computed when a pack is built, not assumed: local PIs are used again within a country, and US border stations send codes made from other letters.
- Why the level of completeness matters: "the only one on this frequency in this region" proves something only if the region's other stations are listed.
- Provinces are coarse, and a large one uses a frequency in several cities. Lookups by region often return nothing there until sites are filled in. That is the intended failure.
- Rejected: a probability per row (nobody can fill it in honestly); returning the best guess; the RadioDNS bearer string as the only key (it needs ECC and frequency, which
  receivers often lack; the JSON has it as an extra).

## Source files
CSV by country, because people edit it in a browser or a spreadsheet, and a change is one line in a diff.
- Rejected: a YAML file per station (tens of thousands of files, no spreadsheet); a JSON per country (one change reflows lines); one worldwide CSV (every change conflicts); a source column
  per field (three times the width; `origins.csv` holds the exceptions); ODbL (its share-alike burdens the apps this is for).
- An importer changes only rows whose `src` is its own source, so a person's correction stays without a second layer on top.

## Packs
SQLite, because every phone and desktop reads it, blobs included, straight from the file; a new column does not break an old reader; anyone can look inside. A radio on a
microcontroller makes its own table from the JSON.
- Rejected: a ZIP of JSON and pictures (a lookup needs an index of megabytes in memory); a file format of our own (a parser per language, for ever); delta files; GPG (key handling nobody wants
  in an app); TUF (the right idea, too much machinery for a start); a signature per file (index.json already holds each file's hash).

## Reports from a car
An idea, not built: for an unknown station an app shows a QR code with a link to the filled-in issue form: system, code, ECC, frequency, PS or label, country. The driver sees every field on the
phone and sends it or not. No position, no device id, no time. A local station's code already places the report within its coverage, and the form should say so.

## Risks
- Several large countries publish nothing that may be used. They grow slowly; the level says so.
- Without codes, frequency and region are weak evidence. `region` must stay distinguishable from `exact` in every consumer.
- Whether a logo may be shown to identify a station differs by country. Hence `basis`, `--logos free-only` and quick removal.
- Stations change every month. The three-year rule, new imports and the comparison with the text on the air limit the damage; they do not remove it.
