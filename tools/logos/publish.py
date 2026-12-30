#!/usr/bin/env python3
"""Puts the checked logos of some countries into the repository.

  python -I publish.py GB,FR        (ALL: every country)

logos/<cc>/<c>/<station id>.webp   (<c>: the first character of the id) the picture shown (rank 1), at most pictures.PACK px; a small SVG master beside it
logos/logos.csv                one row per such picture
logos/others.csv               runners-up of other groups (`rank` 2 and up), no pictures: a build without a group starts here
logos/held.csv                 logos whose site's terms forbid the use of its logo: kept here, in no pack
logos/refused.csv              pictures found wrong for a station, so that no run offers them again
logos/originals/<2 hex>/<hash>.<ext>  what the server gave, byte for byte (originals.py), of every row of the two lists
logos/originals.csv            hash (of logos.csv and others.csv) -> that file, its address; `exact` 0: our master instead
logos/blocked.csv              pictures taken down on request; refused for every station

A network's picture lies once, under the network; a station without a row shows its network's.
Run it for a country only after its contact sheets were looked at. A file that did not change is not written again.
"""
import collections
import csv
import json
import os
import re
import shutil
import sys
import urllib.parse
from concurrent import futures

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import quiet  # noqa: E402, first: it sets the priority
import pictures  # noqa: E402
import polite  # noqa: E402
import public  # noqa: E402
import repack  # noqa: E402
import stationdb as db  # noqa: E402
import stations  # noqa: E402
import store  # noqa: E402
import wikimedia  # noqa: E402

OUT = os.path.join(stations.ROOT, "logos")
COLUMNS = "hash station variant bg plate width height origin_url page_url etag fetched checked basis licence holder author pin note weak".split()  # tools/schema/logos.schema.json
OTHERS = "hash station rank origin_url page_url fetched basis licence author".split()
SVG_LIMIT = 20_000


def read(f):
    if not os.path.exists(f):
        return []
    with open(f, encoding="utf-8", newline="") as a:
        return list(csv.DictReader(a))


def write(f, columns, rows):
    rows = [dict(r, **{k: address(r[k]) for k in ("origin_url", "page_url") if r.get(k)}) for r in rows]
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f + ".part", "w", encoding="utf-8", newline="") as a:
        w = csv.DictWriter(a, columns, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(f + ".part", f)


def twins(rows, network):
    """Near-equal pictures of one network become one: hash -> the hash that stands for it (the largest original)."""
    info = {r[0]: r[1:] for r in store.rows("SELECT hash, phash, bg, width, height, ext FROM master WHERE fault=''")}
    groups = collections.defaultdict(set)
    for r in rows:
        if r["rank"] == "1" and network.get(r["station"]):
            groups[network[r["station"]]].add(r["hash"])
    out = {}
    for hashes in groups.values():
        chosen = []
        for h in sorted(hashes, key=lambda h: (info[h][4] != "svg", -max(info[h][2:4]), h)):
            t = next((c for c in chosen if pictures.distance(info[c][0], info[h][0]) <= 3 and info[c][1] == info[h][1] and
                      pictures.colour_distance(picture(c), picture(h)) < 12), None)
            if t:
                out[h] = t
            else:
                chosen.append(h)
    return out


def picture(h):
    from PIL import Image
    return Image.open(store.path("pack", h[:2], h + ".webp")).convert("RGBA")


def once(first, network, known):
    """Rows of rank 1 -> the rows to publish. A network's row stands for the members that show the same picture; a network
    without a row gets one when all its members that have a logo (two or more) show the same."""
    of = {r["station"]: r for r in first}
    members = collections.defaultdict(list)
    for r in first:
        n = network.get(r["station"])
        if n and n != r["station"]:
            members[n].append(r)
    for n, rows in members.items():
        if n not in of and n in known and len(rows) > 1 and len({r["hash"] for r in rows}) == 1:
            of[n] = dict(rows[0], station=n)
    return [r for i, r in sorted(of.items()) if not (network.get(i) not in (None, i) and network[i] in of and of[network[i]]["hash"] == r["hash"])]


def closed(row):
    """From a host in data/_tables/no_program.csv: no picture of it is kept, however it was found."""
    return any(polite.closed(row[k]) for k in ("origin_url", "page_url") if row.get(k))


def author(row):
    """Whom the file page of a Commons picture names as its author: a free licence wants the name."""
    where, name = re.fullmatch(r"https://(\w+)\.wiki[pm]edia\.org/wiki/File:(.+)", row["page_url"]).groups()
    return wikimedia.author(where, urllib.parse.unquote(name))


def main():
    lists = stations.load(None if sys.argv[1] == "ALL" else {c.upper() for c in sys.argv[1].split(",")})
    lands = {c.lower() for c in lists}
    known = {s["id"]: s["network"] for v in lists.values() for s in v}
    here = [r for r in read(store.path("logos.csv")) if r["station"] in known and not r["variant"] and not closed(r)]
    fresh(here)
    first, rest = [r for r in here if r["rank"] == "1"], [r for r in here if r["rank"] != "1"]
    same = twins(first, known)
    origin = {r["hash"]: (r["origin_url"], r["page_url"]) for r in first}
    for r in first:
        if r["hash"] in same:
            r["hash"] = same[r["hash"]]
            (r["origin_url"], r["page_url"]), r["etag"] = origin[r["hash"]], ""
    first = once(first, known, known)
    weak = {(r["hash"], r["station"]): r["why"] for r in read(store.path("weak.csv"))}  # noted by a person who looked at it
    for r in first:
        r["holder"] = db.without_person(r["holder"])
        r["weak"] = weak.get((r["hash"], r["station"]), "")
        if r["basis"] == "free" and not r.get("author"):
            r["author"] = author(r)
        r.update({k: v for k, v in looks(r["hash"]).items() if k in ("width", "height")})
        put(r["hash"], os.path.join(OUT, *db.logo_file(r["station"]).split("/")))
    for r in rest:  # one of them may stand for the station in a public tree
        if r["basis"] == "free" and not r.get("author"):
            r["author"] = author(r)
    shown, gone = {r["station"] for r in first}, 0
    for cc in lands:
        for folder, _, files in os.walk(os.path.join(OUT, cc)):
            for f in files:
                station, end = os.path.splitext(f)
                if station not in shown or os.path.join(folder, f) != os.path.join(OUT, *db.logo_file(station, end=end).split("/")):
                    os.remove(os.path.join(folder, f))
                    gone += 1
    for name, columns, rows in (("logos.csv", COLUMNS, first), ("others.csv", OTHERS, rest),
                                ("held.csv", ["hash", "station", "why", "site"], [dict(r, why="terms", site=store.held(r["origin_url"], r["page_url"])) for r in first + rest if store.held(r["origin_url"], r["page_url"])]),
                                ("refused.csv", ["hash", "station", "why", "date"], [r for r in read(store.path("blocked.csv")) if r["station"][:2] in lands])):
        f = os.path.join(OUT, name)
        rows = [r for r in read(f) if r["station"][:2] not in lands] + rows
        write(f, columns, sorted(rows, key=lambda r: (r["station"], r.get("rank", ""), r["hash"])))
    lost = originals()
    ready = stand_ins()
    if not os.path.exists(os.path.join(OUT, "blocked.csv")):
        write(os.path.join(OUT, "blocked.csv"), ["hash", "station", "date"], [])
    total = sum(os.path.getsize(os.path.join(p, f)) for p, _, fs in os.walk(OUT) for f in fs)
    print("%d pictures, %d runners-up for %d countries, %d files removed; %d without their original; %d stand-ins for a public tree; logos/ is %.1fMB" % (len(first), len(rest), len(lands), gone, lost, ready, total / 1e6))


SIGNED = re.compile(r"(?i)[?&](x-amz-signature|x-goog-signature|signature|key-pair-id|sig|hdnts|hmac|auth)=")


def address(url):
    """The address as published: one that carries a signature or a key, without its query."""
    return url.split("?")[0] if SIGNED.search(url or "") else url


def fresh(rows):
    """Makes the pictures of the masters that come in now again: the cache may hold them as an earlier PACK or QUALITY made them."""
    had = {r["hash"] for r in read(os.path.join(OUT, "originals.csv"))}
    coming = {r["hash"] for r in rows} - had
    new = [(h, ext, False) for h, ext in store.rows("SELECT hash, ext FROM master WHERE fault=''") if h in coming]
    with futures.ProcessPoolExecutor(quiet.WORKERS) as pool:
        for h, _, size, other in pool.map(repack.again, new, chunksize=4):
            if other is True:
                store.put_packed(h, size)


def looks(h):
    """bg, plate, width and height of the published picture of a master."""
    w, t, bg, plate = store.one("SELECT width, height, bg, plate FROM master WHERE hash=?", h)
    scale = min(1, pictures.PACK / max(w, t))
    return dict(bg=bg, plate=plate, width=max(1, round(w * scale)), height=max(1, round(t * scale)))


def stand_ins():
    """logos/public.csv, and logos/public/ with the pictures for stations whose shown logo may not be public (public.py)."""
    every, want = public.rows(), set()
    for p, r in every:
        if p["file"]:
            p.update({k: r[k] for k in ("bg", "plate", "width", "height")} if "rank" not in r else looks(p["hash"]))
        if p["file"].startswith("public/"):
            put(p["hash"], os.path.join(OUT, *p["file"].split("/")))
            want.add(p["file"][:-5])
    for folder, _, files in os.walk(os.path.join(OUT, "public")):
        for name in files:
            if os.path.relpath(os.path.join(folder, name), OUT).replace(os.sep, "/").rsplit(".", 1)[0] not in want:
                os.remove(os.path.join(folder, name))
    write(os.path.join(OUT, "public.csv"), public.COLUMNS, [p for p, _ in every])
    return len(want)


def originals():
    """Copies the originals of both lists that are not there yet; a file there is never rewritten. Returns how many are missing."""
    rows = {r["hash"]: r for name in ("others.csv", "logos.csv") for r in read(os.path.join(OUT, name))}
    of = {h: (u, f, e, d) for u, h, f, e, d in store.rows("SELECT url, hash, file, exact, fetched FROM original ORDER BY exact, url")}
    by = {v[0]: v for v in of.values()}
    here, out = {r["hash"]: r for r in read(os.path.join(OUT, "originals.csv"))}, []
    for h, r in sorted(rows.items()):
        if h in here:
            out.append(here[h])
        elif h in of or r["origin_url"] in by:  # by its address: the server gives a nearly equal picture by now
            url, name, exact, day = of.get(h) or by[r["origin_url"]]
            f = os.path.join(OUT, "originals", name[:2], name)
            if not os.path.exists(f):
                os.makedirs(os.path.dirname(f), exist_ok=True)
                shutil.copyfile(store.path("originals", name[:2], name), f)
            out.append(dict(hash=h, original=name[:2] + "/" + name, origin_url=url, fetched=day, exact=exact))
    write(os.path.join(OUT, "originals.csv"), ["hash", "original", "origin_url", "fetched", "exact"], out)
    used = {r["original"] for r in out}
    for folder, _, files in os.walk(os.path.join(OUT, "originals")):
        for name in files:
            if os.path.basename(folder) + "/" + name not in used:
                os.remove(os.path.join(folder, name))
    return len(rows) - len(out)


def put(h, f):
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(store.path("pack", h[:2], h + ".webp"), "rb") as a:
        data = a.read()
    if not os.path.exists(f) or open(f, "rb").read() != data:
        with open(f, "wb") as a:
            a.write(data)
    svg, beside = store.path("masters", h[:2], h + ".svg"), f[:-5] + ".svg"
    if os.path.exists(svg) and os.path.getsize(svg) <= SVG_LIMIT:
        shutil.copyfile(svg, beside)
    elif os.path.exists(beside):
        os.remove(beside)


if __name__ == "__main__":
    main()
