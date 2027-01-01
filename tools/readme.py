#!/usr/bin/env python3
"""Writes what a build counted: docs/COVERAGE.md (the table of all countries), docs/numbers.json, the numbers in README.md, and the credits (licences/ATTRIBUTION*.txt);
then frontpage.py draws the pictures of the front page and its country table from them.
The numbers are counted in the full pack beside the index.  python tools/readme.py [build/index.json]
The FM percentages come from data/ itself; `--fm-percent` writes only them (docs/numbers.json, README.md), without a build.

In README.md: the lines between the two `coverage` and the two `frontpage` marks (frontpage.py), and any <!--n:stations-->51,032<!--/n--> with a key of docs/numbers.json."""
import json
import os
import re
import shutil
import sqlite3
import sys

import blocked
import frontpage
import stationdb as db



def numbers(pack):
    """What the full pack holds: totals, and per country its stations, those with a logo and those with a website; systems -> stations."""
    con = sqlite3.connect(f"file:{pack}?mode=ro", uri=True)
    on = "status='active'"
    per = {c: row for c, *row in con.execute(f"SELECT country, COUNT(*), COUNT(COALESCE(logo, logo_dark)), COUNT(website) FROM station WHERE {on} GROUP BY 1")}
    air = {(c, s): n for c, s, n in con.execute(f"SELECT b.country, b.system, COUNT(DISTINCT b.station) FROM bearer b WHERE b.until IS NULL GROUP BY 1, 2")}
    total = {s: n for s, n in con.execute("SELECT system, COUNT(*) FROM bearer WHERE until IS NULL GROUP BY 1")}
    pictures = con.execute("SELECT COUNT(*) FROM logo").fetchone()[0]
    con.close()
    return per, air, total, pictures


def known(path):
    """docs/numbers.json: what texts may quote. Numbers, and names that lists need; `open` is the same for the open pack."""
    with open(path, encoding="utf-8") as f:
        index = json.load(f)
    folder, out = os.path.dirname(os.path.abspath(path)), {}
    for pack in ("open", "world"):
        per, _, total, pictures = numbers(os.path.join(folder, f"fmbassy-{pack}-nologo.sqlite"))
        one = {"stations": sum(x[0] for x in per.values()), "countries": len(per), "logos": sum(x[1] for x in per.values()), "websites": sum(x[2] for x in per.values()),
               **{s: total.get(s, 0) for s in ("fm", "am", "dab", "hd")}}
        if pack == "open":  # its reach, said honestly: the countries it has for good, those with a station or two only, and the names of the largest
            names = [index["countries"][cc]["name"] for cc in sorted(per, key=lambda cc: -per[cc][0]) if cc in index["countries"]]
            one |= {"countries_main": sum(x[0] > 2 for x in per.values()), "countries_few": sum(x[0] <= 2 for x in per.values()), "largest": names[:8]}
        out = one | {"open": out} if out else one
    # For docs/UPDATES.md: sizes as "127.5MB", how many different pictures there are, and the middle size of one in KB.
    size = {f["kind"]: f"{f['bytes'] / 1e6:.1f}MB" for f in index["files"]}
    con = sqlite3.connect(f"file:{os.path.join(folder, 'logos-' + index['version'] + '.sqlite')}?mode=ro", uri=True)
    each = sorted(n for n, in con.execute("SELECT LENGTH(webp) FROM picture"))
    con.close()
    files = [f["bytes"] for f in index["files"] if f["kind"] == "pictures"]
    data = next(f["bytes"] for f in index["files"] if f["kind"] == "world-data")
    mb = lambda n: f"{n / 1e6:.1f}MB"  # noqa: E731
    updates = {"pictures_all": mb(sum(files)), "pictures_least": mb(min(files)), "pictures_most": mb(max(files)), "first": mb(data + sum(files)), "next": mb(data + files[-1]),
               "pack": size["world"], "data": size["world-nologo"], "data_gz": size["world-data"], "pictures": len(each), "pictures_file": size["pictures"], "picture": f"{round(each[len(each) // 2] / 1000)}KB"}
    out["open"] |= {"size": size["open"], "size_128": size["open-128px"], "size_data": size["open-data"]}
    levels = {w: sum(1 for cc in per if index["countries"][cc]["fm"]["level"] == w) for w in ("complete", "most", "major", "national", "some")}
    return {"version": index["version"], "date": index["date"], **out, "size": size["world"], "size_128": size["world-128px"], "size_data": size["world-data"], "levels": levels, "updates": updates, "fm_percent": fm_percent(),
            "only_in_csv": sorted(c["name"] for cc, c in index["countries"].items() if cc not in per)}, index


def fm_percent():
    """How much of each country's FM total is here, by country code; a country without a credible total is not in it."""
    return {cc.upper(): share for cc in db.countries() for share in [db.fm_share(cc)] if share}


def table(index, pack):
    lack = blocked.country_lines(db.table("blocked"))
    per, air, _, _ = numbers(pack)
    out = ["| Country | Stations and relays | FM | AM | DAB | HD Radio | Logo | Website | Known, not usable |", "|---|--:|---|---|---|--:|--:|--:|---|"]
    for cc, c in sorted(index["countries"].items(), key=lambda x: x[1]["name"]):
        if cc not in per:
            continue
        n, logo, site = per[cc]
        cells = [f"{c[s]['stations']}{', ' + c[s]['level']}" if c[s]["stations"] else "" for s in ("fm", "am", "dab")]
        gaps = sum(1 for _ in lack.get(cc, ()))
        out.append(f"| {c['name']} | {n} | {' | '.join(cells)} | {air.get((cc, 'hd'), '')} | {logo or ''} | {site or ''} | {f'[{gaps} source{'s' * (gaps > 1)}](BLOCKED.md#by-country)' if gaps else ''} |")
    return out


def summary(n):
    return [f"Version {n['version']} of {n['date']}, the full pack: **{n['stations']:,} stations in {n['countries']} countries and territories**, {n['logos']:,} of them with a logo and {n['websites']:,} with a website.",
            f"Transmitters and services: {n['fm']:,} FM, {n['am']:,} AM, {n['dab']:,} DAB, {n['hd']:,} HD Radio."]


def coverage(n, rows):
    rest = [f"Only in the CSV files so far, because one source alone names each row: {', '.join(n['only_in_csv'])}. A pack takes a row from two sources or an official one.", ""]
    return "\n".join(["# Coverage", "", "Written by `python tools/readme.py` from a build; not edited by hand.", "", *summary(n), "",
                      "`complete`: an official table, or 95% of the published total; `most`: at least eight in ten; `major`: the networks and the big cities; `national`: the national networks; `some`: nobody knows how many are missing. "
                      "[CONTRACT.md](CONTRACT.md) has the exact words.", "", *(rest if n["only_in_csv"] else []), *rows]) + "\n"


def marked(text, n):
    """<!--n:key-->...<!--/n--> with the numbers of [n]; a dot goes into a group: open.stations. A list is written with commas."""
    def one(m):
        v = n
        for k in m[1].split("."):
            v = v[k]
        v = f"{v:,}" if isinstance(v, int) else ", ".join(v) if isinstance(v, list) else v
        return f"<!--n:{m[1]}-->{v}<!--/n-->"
    return re.sub(r"<!--n:([\w.-]+)-->.*?<!--/n-->", one, text)


def filled(text, n):
    """README.md with the numbers of [n], and the pictures and the country table of frontpage.py."""
    return marked(frontpage.filled(text, n), n)


def save(path, text):
    with open(os.path.join(db.REPO, *path.split("/")), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main(path):
    n, index = known(path)
    folder = os.path.dirname(os.path.abspath(path))
    with open(os.path.join(db.REPO, "README.md"), encoding="utf-8") as f:
        save("README.md", filled(f.read(), n))
    with open(os.path.join(db.REPO, "docs", "UPDATES.md"), encoding="utf-8") as f:
        save("docs/UPDATES.md", marked(f.read(), n))
    save("docs/COVERAGE.md", coverage(n, table(index, os.path.join(folder, "fmbassy-world-nologo.sqlite"))))
    save("docs/numbers.json", json.dumps(n, ensure_ascii=False, indent=1) + "\n")
    for name in ("ATTRIBUTION.txt", "ATTRIBUTION-open.txt"):
        shutil.copyfile(os.path.join(folder, name), os.path.join(db.REPO, "licences", name))
    print(f"{n['stations']} stations, {n['countries']} countries")


def percent_only():
    """After a change of a total: the percentages alone, without a build."""
    with open(os.path.join(db.REPO, "docs", "numbers.json"), encoding="utf-8") as f:
        n = json.load(f)
    n["fm_percent"] = fm_percent()
    save("docs/numbers.json", json.dumps(n, ensure_ascii=False, indent=1) + "\n")
    with open(os.path.join(db.REPO, "README.md"), encoding="utf-8") as f:
        text = f.read()
    save("README.md", filled(text, n))


if __name__ == "__main__":
    percent_only() if sys.argv[1:] == ["--fm-percent"] else main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(db.REPO, "build", "index.json"))
