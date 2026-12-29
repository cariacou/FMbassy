#!/usr/bin/env python3
"""The pictures of logos.csv exactly as their servers give them, for logos/originals/ (publish.py puts them there).

  python -I originals.py        asks every address of logos.csv once; goes on where it stopped

A picture taken in earlier is asked for again. The same picture, or nearly: the bytes are kept as they come. Gone, changed
into another one, or carrying a place in its EXIF: our own master stands in for it (`exact` 0 in originals.csv).
Untrusted files: only pictures.py opens them, with its limits; an original SVG may hold scripts and is never drawn as it is.
"""
import collections
import csv
import hashlib
import io
import os
import re
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect  # noqa: E402
import net  # noqa: E402
import pictures  # noqa: E402
import refresh  # noqa: E402
import store  # noqa: E402


def kind(data):
    """The file's ending, by its content."""
    if pictures.looks_svg(data):
        return "svg"
    with Image.open(io.BytesIO(data), formats=pictures.FORMATS) as im:
        return {"JPEG": "jpg"}.get(im.format, im.format.lower())


def has_place(data):
    """A photograph's GPS position in its EXIF."""
    if pictures.looks_svg(data):
        return False
    with Image.open(io.BytesIO(data), formats=pictures.FORMATS) as im:
        return bool(im.getexif().get_ifd(0x8825))


def keep(data):
    name = hashlib.sha256(data).hexdigest()[:16] + "." + kind(data)
    f = store.path("originals", name[:2], name)
    if not os.path.exists(f):
        os.makedirs(os.path.dirname(f), exist_ok=True)
        collect.write(f, data)
    return name


def own(url, h, why):
    """Our master instead of the original."""
    ext, = store.one("SELECT ext FROM master WHERE hash=?", h)
    with open(store.path("masters", h[:2], h + "." + ext), "rb") as a:
        store.put("original", url, h, keep(a.read()), 0, why, store.today())


def take(job):
    url, h = job
    a = net.get(url, limit=pictures.MAX_BYTES, timeout=20)
    if a.status != 200:
        if a.status in collect.UNSURE and a.why not in ("needs a contact", "no such host"):
            print("  later", a.status, a.why, url[:120], flush=True)
        return own(url, h, "%s %s" % (a.status, a.why))
    try:
        raw, _, im, _ = pictures.master(a.data)
        new = pictures.name_of(raw)
        if new != h:
            if pictures.faults(im) or not refresh.near(*refresh.compare(refresh.picture_of(h), pictures.square(im))):
                return own(url, h, "another picture now")
            collect.keep(a.data, url, a.headers.get("etag", "")[:200], a.headers.get("last-modified", ""))
        if has_place(a.data):
            return own(url, new, "place in its EXIF")
        store.put("original", url, new, keep(a.data), 1, "", store.today())
    except pictures.Refused as e:
        own(url, h, str(e))


def main():
    with open(store.path("logos.csv"), encoding="utf-8", newline="") as f:
        jobs = dict.fromkeys((r["origin_url"], r["hash"]) for r in csv.DictReader(f))
    # A server's bad moment is asked again in the next run.
    done = {(u, h) for u, h, e, w in store.rows("SELECT url, hash, exact, why FROM original")
            if e or not re.match("(0|429|50[0234]) ", w) or "needs a contact" in w or "no such host" in w}
    collect.by_site([j for j in jobs if j not in done], take, "originals")
    count = collections.Counter("as downloaded" if e else w for e, w in store.rows("SELECT exact, why FROM original"))
    print("%d pictures: %s" % (len(jobs), dict(count.most_common(12))))


if __name__ == "__main__":
    main()
