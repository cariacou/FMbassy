#!/usr/bin/env python3
"""Writes RELEASE_NOTES.md into a release folder, after tools/release.py, with the numbers of its files, and prints the command that makes the release a draft.
    python tools/release_notes.py <release folder> --first
    python tools/release_notes.py <release folder> --previous <index.json of the last release> --news <text file: what is new, written by a person>

GitHub lists the files of a release by name. LABELS is what stands there in place of the name, so that the file most people want can be seen at once."""
import argparse
import json
import os
import shlex
import sqlite3

import build
import frontpage

HOME = build.RELEASES.removesuffix("/releases")
NEWEST = build.RELEASES + "/latest/download/"
WORLD_USE = "Free for personal and other non-commercial use."  # the same words in README.md, CONTRACT.md, UPDATES.md and LICENSE-DATA.md: a test compares them
OPEN_LOGOS = "The logos belong to the stations, and no licence covers them."

LABELS = [  # name, V being the version -> what follows it in GitHub's list
    ("fmbassy-world.sqlite", "START HERE: all stations, with logos"),
    ("fmbassy-open.sqlite", "for commercial use, with credits"),
    ("fmbassy-world-128px.sqlite", "all stations, small logos"),
    ("fmbassy-open-128px.sqlite", "for commercial use, small logos"),
    ("fmbassy-world-nologo.sqlite", "all stations, no logos"),
    ("fmbassy-open-nologo.sqlite", "for commercial use, no logos"),
    ("fmbassy-world-nologo.sqlite.gz", "for apps: updates"),
    ("fmbassy-open-nologo.sqlite.gz", "for apps: updates, commercial use"),
    ("logos-V.sqlite", "for apps: new logos only"),
    ("index.json", "for apps: version and checksums"),
    ("fmbassy-json-V.zip", "one JSON file per country"),
    ("fmbassy-logo-originals-V.zip", "only to make the logos again"),
    ("ATTRIBUTION.txt", "the credits"),
    ("ATTRIBUTION-open.txt", "the credits of fmbassy-open alone"),
    ("SHA256SUMS", "checksums"),
]


def labels(version, there):
    """[(name, label)] of the files that are [there]; one without a label is an error."""
    out = [(n, f"{n} ({text})") for name, text in LABELS for n in [name.replace("V", version) if "-V." in name else name] if n in there]
    if unknown := set(there) - {n for n, _ in out}:
        raise SystemExit(f"no label in tools/release_notes.py for {', '.join(sorted(unknown))}")
    return out


def draft(folder, version):
    """The command that makes the release, still hidden, with every file and its label."""
    files = labels(version, [n for n in os.listdir(folder) if n != "RELEASE_NOTES.md"])
    at = lambda n: os.path.join(folder, n).replace(os.sep, "/")  # noqa: E731
    return " \\\n  ".join([f"gh release create v{version} --repo {HOME.removeprefix('https://github.com/')} --draft --title {shlex.quote('FMbassy ' + version)}",
                           f"--notes-file {shlex.quote(at('RELEASE_NOTES.md'))}", *(shlex.quote(f"{at(n)}#{label}") for n, label in files)])


def notes(folder, previous="", news=""):
    with open(os.path.join(folder, "index.json"), encoding="utf-8") as f:
        v = json.load(f)["version"]

    def ask(pack, sql):
        con = sqlite3.connect(f"file:{os.path.join(folder, pack)}?mode=ro", uri=True)
        try:
            return con.execute(sql).fetchone()
        finally:
            con.close()

    def entries(system):
        return ask("fmbassy-world.sqlite", f"SELECT COUNT(*) FROM bearer WHERE until IS NULL AND system='{system}'")[0]

    def size(name):
        n = os.path.getsize(os.path.join(folder, name))
        return f"{n / 1e6:.1f}MB" if n >= 1e6 else f"{max(n, 1000) / 1000:.0f}KB"

    def line(names, text):
        """A row of the table; a file that this release lacks (logos-V.sqlite, when no logo is new) has none."""
        names = [n for n in names if os.path.exists(os.path.join(folder, n))]
        return [f"| {'<br>'.join(f'[{n}]({build.RELEASES}/download/v{v}/{n})' for n in names)} | {'<br>'.join(map(size, names))} | {text} |"] if names else []

    def doc(path, words):
        return f"[{words}]({HOME}/blob/main/{path})"
    w, o = (ask(p, "SELECT COUNT(*), COUNT(DISTINCT country), COUNT(COALESCE(logo, logo_dark)), COUNT(website) FROM station WHERE status='active'")
            for p in ("fmbassy-world.sqlite", "fmbassy-open.sqlite"))
    since = f"since {previous}" if previous else "of this release"
    table = sum((line([n.replace("V", v) if "-V." in n else n for n in names], text) for names, text in [
        (["fmbassy-world.sqlite"], "**Everything**, with logos up to 512px"),
        (["fmbassy-open.sqlite"], "**For commercial use**, with logos up to 512px"),
        (["fmbassy-world-128px.sqlite", "fmbassy-open-128px.sqlite"], "Exactly the same stations and the same logos as the two files above, only the pictures are smaller: at most 128px"),
        (["fmbassy-world-nologo.sqlite", "fmbassy-open-nologo.sqlite"], "The same stations, without the pictures"),
        (["fmbassy-json-V.zip"], "The stations as one JSON file per country, without the pictures"),
        (["ATTRIBUTION.txt"], "The credits: every source with its terms, the open ones first"),
        (["fmbassy-world-nologo.sqlite.gz", "fmbassy-open-nologo.sqlite.gz"], "**For apps that update themselves:** the files without pictures, compressed"),
        (["logos-V.sqlite"], f"**For apps that update themselves:** only the logos that are new {since}"),
        (["index.json"], "**For apps that update themselves:** the version, and the size and checksum of each file"),
        (["fmbassy-logo-originals-V.zip"], "The logos as they came from the stations. Only to make the pictures again"),
        (["SHA256SUMS"], "Checksums. To check a download: `sha256sum -c SHA256SUMS --ignore-missing`"),
    ]), [])
    lines = ["## Download",
             f"**[fmbassy-world.sqlite]({NEWEST}fmbassy-world.sqlite)** ({size('fmbassy-world.sqlite')}): one file with everything, {w[0]:,} stations and relays in {w[1]} countries and territories, "
             f"with logos. Most people need nothing else. {WORLD_USE}", "",
             f"**For commercial use: [fmbassy-open.sqlite]({NEWEST}fmbassy-open.sqlite)** ({size('fmbassy-open.sqlite')}). It has fewer stations, {o[0]:,} in {o[1]} countries, and those in the United States, "
             f"Canada and Mexico by call sign only. Show its credits, which are in [ATTRIBUTION.txt]({NEWEST}ATTRIBUTION.txt). {OPEN_LOGOS}", "",
             "**To open it:** it is an SQLite database. [DB Browser for SQLite](https://sqlitebrowser.org/) is a free program that shows it as tables: open the file, choose \"Browse Data\" and the table `fm`. "
             f"To look up a station without any download: [the map]({frontpage.SITE}).", ""]
    if news.strip():
        lines += ["## What is new", news.strip(), ""]
    lines += ["## All files", "| File | Size | What it is |", "|---|--:|---|", *table, "",
              "## Good to know",
              f"- In numbers: {w[2]:,} stations have a logo and {w[3]:,} a website. There are {entries('fm'):,} FM, {entries('am'):,} AM, {entries('dab'):,} DAB and {entries('hd'):,} HD Radio entries.",
              f"- Some countries are complete, others have only a few stations: {doc('docs/COVERAGE.md', 'how complete each one is')}.",
              "- A relay has an entry of its own when nobody says which station it repeats.",
              f"- A station that only one unofficial source names is not in these files, only in the {HOME.join(['[CSV files](', '/tree/main/data)'])}.",
              f"- For your own app: {doc('docs/CONTRACT.md', 'the tables')} and {doc('docs/UPDATES.md', 'how to stay up to date')}.",
              f"- Something wrong or missing: [tell us]({HOME}/issues/new/choose) (this needs a free GitHub account) or write to appsupportapp@gmail.com. Something you want removed: {doc('docs/REMOVAL.md', 'an e-mail is enough')}."]
    return "\n".join(lines) + "\n"


def main():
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
    text = notes(a.folder, **before)
    with open(os.path.join(a.folder, "RELEASE_NOTES.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(draft(a.folder, build.version_of(os.path.join(a.folder, "index.json"))))


if __name__ == "__main__":
    main()
