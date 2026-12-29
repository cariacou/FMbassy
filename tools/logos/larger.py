#!/usr/bin/env python3
"""Looks for a larger original of the small logos shown: the same picture on the same server, at the address without the
site builder's resizing. Only the same picture counts (perceptual hash and colours). One request a second per site.

  python -I larger.py [--below 256] [--countries US,GB]     then: collect.py collect; publish.py ALL
"""
import argparse
import csv
import os
import re
import sys
import urllib.parse as up

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect  # noqa: E402
import pictures  # noqa: E402
import refresh  # noqa: E402
import store  # noqa: E402

FIRST = "us gb de fr it es ca au br mx nl be pl at ch se no dk fi ie pt gr".split()  # then the others
RESIZING = {"w", "h", "width", "height", "resize", "fit", "crop", "size", "s", "quality", "q", "strip", "ops", "format", "fm"}


def addresses(url):
    """Where a larger original of [url] may lie, best first."""
    out = []
    p = up.urlsplit(url)
    path, query = p.path, p.query
    if p.hostname and p.hostname.endswith("wixstatic.com"):
        m = re.match(r"(/media/[^/]+)/v1/", path)
        return [up.urlunsplit((p.scheme, p.netloc, m.group(1), "", ""))] if m else []
    keep = [x for x in query.split("&") if x and x.split("=")[0].lower() not in RESIZING]
    signed = any(x.split("=")[0].lower() in ("s", "sig", "signature", "token", "hash") for x in query.split("&"))
    if query and len(keep) < len(query.split("&")) and not signed:
        out.append((path, "&".join(keep)))
    m = re.match(r"(.*[^/])-\d{2,4}x\d{2,4}(\.\w{3,4})$", path)  # WordPress: name-192x192.png is cut from name.png
    if m and "/wp-content/" in path:
        out.append((m.group(1) + m.group(2), "&".join(keep)))
    m = re.search(r"(?:android-(?:chrome|icon)|web-app-manifest|icon|favicon)-(192x192|192)(?=\.png$)", path)
    if m and "/wp-content/" not in path:  # the usual pair of a web app's manifest
        out.append((path[:m.start(1)] + m.group(1).replace("192", "512") + path[m.end(1):], query))
    return list(dict.fromkeys(a for a in (up.urlunsplit((p.scheme, p.netloc, x, q, "")) for x, q in out) if a != url))


def look(row):
    """One small logo: asks its larger addresses and remembers the first that is the same picture, larger."""
    url, h, side = row
    for a in addresses(url):
        if collect.verdict(a) is None:
            collect.fetch((a, None))
        v = collect.verdict(a)
        if v and v[0] and not v[2] and v[1] > side * 1.2:
            old, new = (refresh.picture_of(x) for x in (h, v[0]))
            if refresh.near(*refresh.compare(old, new)):
                store.put("larger", url, a)
                return


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--below", type=int, default=256)
    p.add_argument("--countries", default="")
    a = p.parse_args()
    lands = set(a.countries.lower().split(",")) - {""}
    side = {h: (max(w, t), e) for h, w, t, e in store.rows("SELECT hash, width, height, ext FROM master")}
    with open(store.path("logos.csv"), encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["rank"] == "1" and side[r["hash"]][1] != "svg" and side[r["hash"]][0] < a.below
                and (not lands or r["station"][:2] in lands)]
    rows.sort(key=lambda r: FIRST.index(r["station"][:2]) if r["station"][:2] in FIRST else 99)
    jobs = list(dict.fromkeys((r["origin_url"], r["hash"], side[r["hash"]][0]) for r in rows if addresses(r["origin_url"])))
    print("%d logos below %dpx, %d with an address to try" % (len(rows), a.below, len(jobs)), flush=True)
    collect.by_site(jobs, look, "larger originals")
    found = {u for u, in store.rows("SELECT url FROM larger")}
    print("larger found for %d of %d logos" % (sum(r["origin_url"] in found for r in rows), len(rows)))


if __name__ == "__main__":
    main()
