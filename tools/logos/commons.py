#!/usr/bin/env python3
"""Logos of Wikimedia Commons for stations whose own site gives none that may be public: one file after the other, never the English Wikipedia.

  python -I commons.py [FILE]      the stations of the list (ids, or: id, tab, name of a file), or every station whose only logo is held; then: collect.py collect

First all file pages: only a stated free licence or public domain counts; page, author and licence are recorded. Then the pictures at a standard width.
Wikimedia's rules: robots.txt, a name with a contact (the project's own address, <cache>/contact.txt, for these hosts only), standard widths, one
request at a time, two seconds apart. The first 429 is waited out as told; the second, or any 403, ends the run.
"""
import csv
import os
import sys
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect  # noqa: E402
import net  # noqa: E402
import stations  # noqa: E402
import store  # noqa: E402
import wikimedia  # noqa: E402


def wanted(only):
    """station -> the Commons files of its items and those a person found (searched.csv, `page` = the file's page)."""
    out, wiki = {}, collect.Wiki()
    for v in stations.load().values():
        for s in v:
            if s["id"] in only:
                found = [u for it, _ in wiki.of(s) for u, where, _ in wikimedia.candidates(it, s["country"]) if where == "commons"]
                found += [wikimedia.address(name, "commons", 960 if name.lower().endswith(".svg") else 500)
                          for r in collect.searched().get(s["id"], []) for name in [collect.on_commons(r["page"])] if name]
                if found:
                    out[s["id"]] = list({u.split("/")[-2]: u for u in reversed(found)}.values())
    return out


def held():
    shown, other = {}, set()
    with open(store.path("logos.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if store.held(r["origin_url"], r["page_url"]):
                shown[r["station"]] = r
            else:
                other.add(r["station"])
    with open(store.path("searched.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["image"] and store.held(r["image"], r["page"]):
                shown[r["station"]] = r
    return set(shown) - other


def stop(what):
    if net.refused("https://commons.wikimedia.org/"):
        sys.exit("Wikimedia refuses (%s): stopped at %s" % (net.refused("https://commons.wikimedia.org/"), what))


def main():
    with open(store.path("contact.txt"), encoding="utf-8") as f:
        net.CONTACT = f.read().strip()
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as f:
            lines = [x.rstrip("\n").split("\t") for x in f if x.strip()]
        ids = {x[0].split()[0] for x in lines}
    else:
        ids = held()
    todo, free, rows = {}, [], []
    if len(sys.argv) > 1 and len(lines[0]) > 1:  # a list of station, tab, name of the file
        for s, name in lines:
            todo.setdefault(s, []).append(wikimedia.address(name, "commons", 960 if name.lower().endswith(".svg") else 500))
    else:
        todo = wanted(ids)
    print("%d stations, %d with a file on Commons" % (len(ids), len(todo)), flush=True)
    for s, urls in sorted(todo.items()):
        for u in urls:
            name = unquote(u.split("/")[-2]).replace("_", " ")
            page = wikimedia.page_of("commons", name)
            basis, licence = wikimedia.licence("commons", name)
            stop(s)
            got = store.one("SELECT status FROM page WHERE url=?", page)
            r = dict(station=s, file_page=page, picture=u, page_status=got[0] if got else "", licence=licence, author=wikimedia.author("commons", name), hash="")
            rows.append(r)
            if basis in ("pd-text", "free"):
                free.append(r)
            save(rows)
    print("%d files, %d with a free licence" % (len(rows), len(free)), flush=True)
    for r in free:
        if collect.verdict(r["picture"]) is None:
            collect.fetch((r["picture"], None))
        stop(r["station"])
        v = collect.verdict(r["picture"])
        r["hash"] = v[0] if v and v[0] and not v[2] else ""
        save(rows)
    print("%d pictures" % sum(bool(r["hash"]) for r in rows))


def save(rows):
    with open(store.path("work", "commons-candidates.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, "station file_page picture page_status licence author hash".split(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
