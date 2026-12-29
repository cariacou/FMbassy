#!/usr/bin/env python3
"""Makes logos/<cc>/ again from logos/originals/ alone: no network, no cache. After PACK or QUALITY in pictures.py changed.

  python -I rebuild.py [--check] [--from FOLDER]     --check: writes nothing, says which pictures would look different
                                                     --from: the unpacked archive of originals (public.py offer) instead of logos/originals/;
                                                     it holds those of the public logos, so only these are made, logos/public/ among them
"""
import argparse
import csv
import io
import os
import sys
from concurrent import futures

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import quiet  # noqa: E402, first: it sets the priority
import pictures  # noqa: E402
import stationdb as db  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "logos")

SAME = 3.0  # what is lost in WebP moves a little when the colour under transparent pixels is another


def seen(a, b):
    """How much two pictures differ to the eye: the mean of all pixels on white and on black, 0 to 255; the colour under transparent pixels does not count."""
    from PIL import Image, ImageChops, ImageStat
    a, b = (Image.open(io.BytesIO(x)).convert("RGBA") for x in (a, b))
    if a.size != b.size:
        return 255
    on = [[Image.alpha_composite(Image.new("RGBA", x.size, g), x).convert("RGB") for x in (a, b)] for g in ("white", "black")]
    return max(sum(ImageStat.Stat(ImageChops.difference(*x)).mean) / 3 for x in on)


def again(job):
    file, original, check = job
    try:
        with open(original, "rb") as a:
            _, _, im, _ = pictures.master(a.read())
        new = pictures.webp(pictures.square(im))
    except (OSError, pictures.Refused) as e:
        return "failed %s %s: %s" % (file, original, e)
    f = os.path.join(OUT, *file.split("/"))
    if os.path.exists(f):
        with open(f, "rb") as a:
            old = a.read()
        if old == new or seen(old, new) <= SAME:
            return ""  # a published file stays as it is while it looks the same
    if not check:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "wb") as a:
            a.write(new)
    return "differs " + file


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--check", action="store_true")
    a.add_argument("--from", dest="folder")
    a.add_argument("files", nargs="*", help="only these, as public.csv or logos.csv name them")
    a = a.parse_args()

    def read(folder, name):
        with open(os.path.join(folder, name), encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    of = {r["hash"]: r["original"] for r in read(a.folder or OUT, "originals.csv")}
    rows = [(r["hash"], r["file"]) for r in read(OUT, "public.csv") if r["file"]] if a.folder else [(r["hash"], db.logo_file(r["station"])) for r in read(OUT, "logos.csv")]
    jobs = [(file, os.path.join(a.folder or os.path.join(OUT, "originals"), *of[h].split("/")), a.check) for h, file in rows if h in of and (not a.files or file in a.files)]
    with futures.ProcessPoolExecutor(quiet.WORKERS) as pool:
        said = list(pool.map(again, jobs, chunksize=20))
    print("\n".join(x for x in said if x))
    print("%d pictures, %d %s, %d failed, %d without an original" % (len(jobs), sum(x.startswith("differs") for x in said),
          "would differ" if a.check else "written", sum(x.startswith("failed") for x in said), sum(h not in of for h, _ in rows)))


if __name__ == "__main__":
    main()
