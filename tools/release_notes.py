#!/usr/bin/env python3
"""Writes RELEASE_NOTES.md into a release folder, after tools/release.py, with the numbers of its files.
    python tools/release_notes.py <release folder> --first
    python tools/release_notes.py <release folder> --previous <index.json of the last release> --news <text file: what is new, written by a person>"""
import argparse
import json
import os
import sqlite3
import sys


def notes(folder, first, previous="", news=""):
    with open(os.path.join(folder, "index.json"), encoding="utf-8") as f:
        index = json.load(f)
    v, earlier = index["version"], any(f["kind"] == "pictures" and f.get("url") for f in index["files"])

    def ask(pack, sql):
        con = sqlite3.connect(f"file:{os.path.join(folder, pack)}?mode=ro", uri=True)
        try:
            return con.execute(sql).fetchone()
        finally:
            con.close()

    def entries(system):
        return ask("fmbassy-world.sqlite", f"SELECT COUNT(*) FROM bearer WHERE until IS NULL AND system='{system}'")[0]

    def mb(name):
        return f"{os.path.getsize(os.path.join(folder, name)) / 1e6:.1f}MB"
    w, o = (ask(p, "SELECT COUNT(*), COUNT(DISTINCT country), COUNT(COALESCE(logo, logo_dark)), COUNT(website) FROM station WHERE status='active'")
            for p in ("fmbassy-world.sqlite", "fmbassy-open.sqlite"))
    return f"""# FMbassy {v}

{'The first release of ' if first else ''}FMbassy, an open database of the world's radio stations: names, frequencies, RDS and DAB codes, logos. FM, AM, DAB and HD Radio.

**{w[0]:,} stations and relays in {w[1]} countries and territories**, {w[2]:,} with a logo and {w[3]:,} with a website; {entries('fm'):,} FM, {entries('am'):,} AM, {entries('dab'):,} DAB and {entries('hd'):,} HD Radio entries.
How complete each country is: docs/COVERAGE.md.

{news.strip() and '## What is new' + chr(10) + news.strip() + chr(10) + chr(10)}## Which file?
| File | Size | For |
|---|--:|---|
| `fmbassy-open.sqlite` | {mb('fmbassy-open.sqlite')} | **Commercial use, with the credits.** Only sources under open licences: {o[0]:,} stations and relays, {o[2]:,} with a logo |
| `fmbassy-world.sqlite` | {mb('fmbassy-world.sqlite')} | Everything. Not for commercial use as it is: `source.use` says what each source allows |
| `fmbassy-open-128px.sqlite`, `fmbassy-world-128px.sqlite` | {mb('fmbassy-open-128px.sqlite')}, {mb('fmbassy-world-128px.sqlite')} | The same with small logos, at most 128px instead of 512px |
| `fmbassy-open-nologo.sqlite`, `fmbassy-world-nologo.sqlite` | {mb('fmbassy-open-nologo.sqlite')}, {mb('fmbassy-world-nologo.sqlite')} | The same without the pictures; as `.gz` {mb('fmbassy-open-nologo.sqlite.gz')} and {mb('fmbassy-world-nologo.sqlite.gz')} |
| `logos-{v}.sqlite` | {mb(f'logos-{v}.sqlite')} | {f'The pictures new since {previous}, by their hash; the others are in the files of the releases before (`index.json` has their addresses)' if earlier else 'The pictures alone, by their hash'} |
| `fmbassy-json-{v}.zip` | {mb(f'fmbassy-json-{v}.zip')} | One JSON file per country, full and open |
| `fmbassy-logo-originals-{v}.zip` | {mb(f'fmbassy-logo-originals-{v}.zip')} | The logos as the stations' servers gave them, to make the pictures again |
| `ATTRIBUTION.txt`, `ATTRIBUTION-open.txt` | | The credits to show |
| `index.json`, `SHA256SUMS` | | Version, sizes, checksums |

Check a download: `sha256sum -c SHA256SUMS --ignore-missing`. This release is not signed: there is no `index.json.sig`.

## Good to know
- A lookup answers only when it is sure. `region` and `ambiguous` answers must be told apart from `exact` ones.
- A relay whose main station its source doesn't name has an entry of its own.
- Stations that only one unofficial source names are in the CSV files, not in the packs.
- Logos belong to their stations. They are included only to identify them, and no licence to them is given.
- Something wrong, or something you want removed: docs/REMOVAL.md and the issue forms of the repository.
"""


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("folder")
    p.add_argument("--first", action="store_true", help="there was no release before")
    p.add_argument("--previous", metavar="INDEX", help="index.json of the last release")
    p.add_argument("--news", metavar="FILE", help="what is new, as Markdown lines")
    a = p.parse_args()
    if a.first == bool(a.previous and a.news):
        p.error("either --first, or --previous and --news")
    before = {}
    for name in ("previous", "news") if not a.first else ():
        with open(getattr(a, name), encoding="utf-8") as f:
            before[name] = json.load(f)["version"] if name == "previous" else f.read()
    text = notes(a.folder, a.first, **before)
    with open(os.path.join(a.folder, "RELEASE_NOTES.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
