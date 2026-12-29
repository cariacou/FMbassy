#!/usr/bin/env python3
"""Makes every picture in use again from its master, after PACK or QUALITY in pictures.py changed. No network.

  python -I repack.py            the pictures of the cache's logos.csv; then: publish.py ALL
  python -I repack.py --count    only how many would change, and the size before and after
  python -I repack.py HASH ...   only these
"""
import csv
import os
import sys
from concurrent import futures

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quiet  # noqa: E402, first: it sets the priority
import collect  # noqa: E402
import pictures  # noqa: E402
import store  # noqa: E402


def again(job):
    h, ext, count = job
    try:
        with open(store.path("masters", h[:2], h + "." + ext), "rb") as a:
            data = a.read()
        new = pictures.webp(pictures.square(pictures.draw_svg(data) if ext == "svg" else pictures.decode(data)))
    except (OSError, pictures.Refused) as e:
        return h, 0, 0, "%s.%s: %s" % (h, ext, e)
    f = store.path("pack", h[:2], h + ".webp")
    old = open(f, "rb").read() if os.path.exists(f) else b""
    if new != old and not count:
        collect.write(f, new)
    return h, len(old), len(new), new != old


def main():
    count = "--count" in sys.argv
    jobs = [(h, ext, count) for h, ext in store.rows("SELECT hash, ext FROM master WHERE fault='' ORDER BY hash")]
    some = {a for a in sys.argv[1:] if not a.startswith("-")}
    if not some:
        with open(store.path("logos.csv"), encoding="utf-8", newline="") as f:
            some = {r["hash"] for r in csv.DictReader(f)}
    jobs = sorted((j for j in jobs if j[0] in some), key=lambda j: j[1] != "svg")
    before = after = changed = 0
    with futures.ProcessPoolExecutor(quiet.WORKERS) as pool:
        for n, (h, old, new, other) in enumerate(pool.map(again, jobs, chunksize=4), 1):
            if isinstance(other, str):
                print("  failed", other, flush=True)
                continue
            before, after, changed = before + old, after + new, changed + other
            if other and not count:
                store.put_packed(h, new)
            if n % 2000 == 0:
                print("  %d of %d" % (n, len(jobs)), flush=True)
    print("%dpx, quality %d: %d of %d pictures %s, %.1fMB -> %.1fMB" % (
        pictures.PACK, pictures.QUALITY, changed, len(jobs), "would change" if count else "changed", before / 1e6, after / 1e6))


if __name__ == "__main__":
    main()
