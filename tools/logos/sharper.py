#!/usr/bin/env python3
"""Looks for a sharper picture of the logos shown below 512px: the same logo with more real detail, never an enlarged one.

  python -I sharper.py measure               how well `detail` tells the true size of an enlarged picture
  python -I sharper.py [--below 512] [N]     the N most heard stations first, those below 256px before the others; then: collect.py collect

Where it looks: the station's other sources we hold, the address without a site builder's resizing, the page the logo came from and the station's own
home page (icons, manifest, the shared picture, drawings). What counts: alike.py says it is the same logo, and `detail` says there is more in it.
What it finds goes to the table `larger`, a sheet (old and new side by side) to <cache>/sheets/sharper: a wrong one goes to blocked.csv.
"""
import argparse
import csv
import io
import json
import os
import random
import sys
from concurrent import futures

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alike  # noqa: E402
import collect  # noqa: E402
import larger  # noqa: E402
import net  # noqa: E402
import repack  # noqa: E402
import sheet  # noqa: E402
import stations  # noqa: E402
import store  # noqa: E402
import webfind  # noqa: E402

STEPS = (24, 32, 48, 64, 96, 128, 192, 256, 384, 512)
SHARPER = 1.3  # the new one must hold this much more detail


def drawn(h):
    im = Image.open(store.path("pack", h[:2], h + ".webp")).convert("RGBA")
    return im.crop(im.getchannel("A").point(lambda v: 255 * (v > 40)).getbbox() or (0, 0, *im.size))


def detail(im):
    """The size (longer side of the drawn part) at which the picture still holds all it shows: about 100 for a 100px logo blown up to 400.

    What is lost by shrinking to k and back falls with the root of k while there are true edges, and at once when there is nothing finer left."""
    a = np.asarray(im).astype(np.float32)
    there = a[..., 3:] / 255
    light = (a[..., :3] * [0.3, 0.59, 0.11]).sum(2)
    ground = 0 if there.mean() < 0.97 and light[a[..., 3] > 128].mean() > 128 else 255
    g = (light * there[..., 0] + ground * (1 - there[..., 0])).astype(np.float32)
    f, n, lost = Image.fromarray(g), max(g.shape), []
    for k in STEPS:
        if k >= n:
            break
        small = f.resize([max(1, round(x * k / n)) for x in f.size], Image.LANCZOS).resize(f.size, Image.BICUBIC)
        lost.append(float(np.sqrt(((np.asarray(small) - g) ** 2).mean())) * k ** 0.5)
    if len(lost) < 2:
        return n
    for i, e in enumerate(lost):
        if e < 0.45 * max(lost[:2]) or e < 1.2 * STEPS[i] ** 0.5:
            return min(n, STEPS[i])
    return n


def better(old, new, kin):
    """(the detail of the old, of the new one) when [new] is the same logo and sharper."""
    a, b = detail(drawn(old)), detail(drawn(new))
    return (a, b) if b >= SHARPER * a and alike.same(old, new, kin) else None


def judge(x):
    old, new, kin, ext = x
    try:
        repack.again((new, ext, False))  # the cache may hold it as an earlier PACK made it
        return better(old, new, kin)
    except (OSError, ValueError):
        return None


def look(s, row, more):
    """The addresses of pictures that may show the logo of [row] larger, all asked for."""
    out = [u for u in larger.addresses(row["origin_url"])] + more
    if not any(net.refused(u) or store.held(u) for u in (row["page_url"], s["website"]) if u):
        for page in dict.fromkeys(filter(None, (row["page_url"] if row["basis"] not in ("pack", "radio-browser", "radiodns") else "", s["website"]))):
            if not webfind.FILE.search(page) and not page.endswith(".xml") and not net.no_contact(net.host_of(page)):
                out += [u for u, _, _ in webfind.look(s, page)[0]]
    for u in dict.fromkeys(out):
        for a in larger.addresses(u):
            out.append(a)
    out = [u for u in dict.fromkeys(out) if u != row["origin_url"]]
    for u in out:
        if collect.verdict(u) is None:
            collect.fetch((u, None))
    return out


def measure():
    random.seed(3)
    hs = random.sample([h for h, in store.rows("SELECT hash FROM master WHERE ext='svg' AND fault=''")], 60)
    out = {}
    for h in hs:
        im = drawn(h)
        if max(im.size) < 480:
            continue
        for s in (64, 96, 128, 192, 256, 384, max(im.size)):
            x = im.resize([max(8, round(v * s / max(im.size))) for v in im.size], Image.LANCZOS).resize(im.size, Image.BICUBIC)
            b = io.BytesIO()
            x.save(b, "WEBP", quality=80)
            out.setdefault(min(s, 512), []).append(detail(Image.open(b).convert("RGBA")))
    for s, v in sorted(out.items()):
        print("%4d drawn at 512: detail %s (5, 25, 50, 75, 95%%)" % (s, [int(np.percentile(v, p)) for p in (5, 25, 50, 75, 95)]))


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("n", nargs="?", default="100000")
    a.add_argument("--below", type=int, default=512)
    a = a.parse_args()
    if a.n == "measure":
        return measure()
    lists = stations.load()
    every, kin = {s["id"]: s for v in lists.values() for s in v}, alike.kindred(lists)
    size = {h: (max(w, t), e) for h, w, t, e in store.rows("SELECT hash, width, height, ext FROM master")}
    order = {}
    for n in range(1, 10):  # the order the search used: most heard first
        f = store.path("web", "L%d.txt" % n)
        if os.path.exists(f):
            with open(f, encoding="utf-8") as x:
                order.update((line.split()[0], len(order)) for line in x if line.strip())
    shown, others = [], {}
    with open(store.path("logos.csv"), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["rank"] != "1":
                others.setdefault(r["station"], []).append(r["origin_url"])
            elif r["station"] in every and not r["variant"] and not r.get("pin") and size[r["hash"]][1] != "svg" and size[r["hash"]][0] < a.below \
                    and not store.held(r["origin_url"], r["page_url"]):
                shown.append(r)
    s_of = every.__getitem__
    shown.sort(key=lambda r: (size[r["hash"]][0] >= 256, not s_of(r["station"])["national"], order.get(r["station"], 10 ** 6), -len(s_of(r["station"])["fm"]), r["station"]))
    shown = shown[:int(a.n)]
    print("%d logos below %dpx" % (len(shown), a.below), flush=True)
    refused = collect.banned()

    def one(r):
        try:
            return look(every[r["station"]], r, others.get(r["station"], []))
        except Exception as e:
            print("  failed", r["station"], type(e).__name__, str(e)[:80], flush=True)
            return []
    with futures.ThreadPoolExecutor(48) as pool:
        found = []
        for n, x in enumerate(pool.map(one, shown), 1):
            found.append(x)
            if n % 250 == 0:
                print("  %d of %d" % (n, len(shown)), flush=True)
    todo = []
    for r, urls in zip(shown, found):
        for u in urls:
            h, side, fault = collect.verdict(u) or (None, 0, "")
            if h and not fault and h != r["hash"] and side > 1.2 * size[r["hash"]][0] and not {h, (r["station"], h)} & refused and not store.held(u):
                todo.append((r, u, h, side))
    print("%d larger pictures to compare" % len(todo), flush=True)
    form = dict(store.rows("SELECT hash, ext FROM master"))
    with futures.ProcessPoolExecutor(alike.WORKERS) as pool:
        jobs = [(r["hash"], h, r["station"] in kin, form[h]) for r, u, h, side in todo]
        f, known = store.path("work", "sharper-said.jsonl"), {}  # what was compared before, by a run that did not end
        if os.path.exists(f):
            with open(f, encoding="utf-8") as x:
                known = {tuple(k): d for k, d in map(json.loads, x)}
        new = list(dict.fromkeys(j for j in jobs if j[:3] not in known))
        with open(f, "a", encoding="utf-8") as x:
            for n, (j, d) in enumerate(zip(new, pool.map(judge, new, chunksize=10)), 1):
                known[j[:3]] = d
                x.write(json.dumps([j[:3], d and [int(v) for v in d]]) + "\n")
                if n % 250 == 0:
                    x.flush()
                    print("  %d of %d compared" % (n, len(new)), flush=True)
        said = [known[j[:3]] for j in jobs]
    best = {}
    for (r, u, h, side), d in zip(todo, said):
        k = d and (d[1], size[h][1] == "svg" if h in size else False, side)
        if d and (r["station"] not in best or k > best[r["station"]][0]):
            best[r["station"]] = (k, r, u, h, side, d)
    items, rows = [], []
    for k, r, u, h, side, d in best.values():
        s = every[r["station"]]
        rows.append(dict(station=r["station"], name=s["name"], old=r["hash"], new=h, origin_url=r["origin_url"], larger_url=u, detail=d, side=side))
        items += [([s["name"], s["country"] + " before", "detail %d" % d[0]], r["hash"], ""), ([s["name"], "%s now, %dpx" % (s["country"], side), "detail %d" % d[1]], h, "")]
        store.put("larger", r["origin_url"], u)
    out = store.path("sheets", "sharper")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "found.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=0)
    sheet.sheets(items, out)
    print("%d of %d get a sharper picture, %d of them 512px: %s" % (len(best), len(shown), sum(b[4] >= 512 for b in best.values()), out))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
