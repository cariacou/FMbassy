#!/usr/bin/env python3
"""Do two pictures show the same logo? Tolerant of size, borders, the ground, a light or dark version and a line more or less.

  python -I alike.py measure         pairs of one station (two sources) against pairs of two stations, random and with a word of the name in common
  python -I alike.py pairs [FOLDER]  every station with two sources: <cache>/work/alike.csv, and those that do not match as sheets, side by side

Points of one picture (SIFT) are found again in the other one; they must lie alike, only moved and scaled. Then the second picture is laid over
the first and the ink of both is compared piece by piece, so that "Kiss 98.5" is not "Kiss 102.7". What is not clearly the same is for the eye.
"""
import collections
import csv
import functools
import itertools
import os
import random
import sys
import warnings
from concurrent import futures

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import store  # noqa: E402

SIDE, WORKERS = 224, 3
SAME = 0.90  # share of the pieces of ink that agree; measured, see README
KIN = 0.985  # when another station of the country shares a word of the name: sisters of one brand differ in a line or a colour only


def grey(h):
    """The logo on a ground it stands out from, trimmed, its longer side SIDE."""
    im = Image.open(store.path("pack", h[:2], h + ".webp")).convert("RGBA")
    im = im.crop(im.getchannel("A").point(lambda v: 255 * (v > 40)).getbbox() or (0, 0, *im.size))
    im = im.resize([max(16, round(x * SIDE / max(im.size))) for x in im.size], Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    there = a[..., 3:] / 255
    light = (a[..., :3] * [0.3, 0.59, 0.11]).sum(2)
    ground = 0 if there.mean() < 0.97 and light[a[..., 3] > 128].mean() > 128 else 255
    return np.pad((light * there[..., 0] + ground * (1 - there[..., 0])) / 255, 12, constant_values=ground / 255 if there.mean() < 0.97 else float(np.median(light[0])) / 255)


@functools.lru_cache(4000)
def points(h, turned=False):
    from skimage.feature import SIFT
    g = grey(h)
    s = SIFT(upsampling=1, n_octaves=5, c_dog=0.01)
    try:
        s.detect_and_extract(1 - g if turned else g)
    except (RuntimeError, ValueError):
        return None
    d = s.descriptors.astype(np.float32)
    d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-6
    k = np.argsort(-s.scales)[:300]
    return s.keypoints[k].astype(np.float32), d[k]


def fit(p, q):
    """The scale and the shift that lay the points q over p, and which points agree. Nothing is ever turned."""
    best = None
    n = len(p)
    for i, j in itertools.islice(((i, j) for i in range(n) for j in range(i + 1, n)), 4000) if n < 90 else (random.sample(range(n), 2) for _ in range(3000)):
        a, b = p[j] - p[i], q[j] - q[i]
        lb = float(np.hypot(*b))
        if lb < 15:
            continue
        s = float(a @ b) / lb / lb
        if not 0.33 < s < 3 or np.hypot(*(a - s * b)) > 3 + 0.03 * np.hypot(*a):
            continue
        t = p[i] - s * q[i]
        ok = np.hypot(*(p - s * q - t).T) < 4
        if best is None or ok.sum() > best[2].sum():
            best = (s, t, ok)
    return best


def agree(a, b, s, t, box):
    """The share of the pieces with ink in either picture, inside the box, that look alike once b lies over a."""
    laid = ndimage.affine_transform(b, [1 / s, 1 / s], -t / s, output_shape=a.shape, order=1, mode="nearest")
    a, laid = ndimage.gaussian_filter(a, 1.2), ndimage.gaussian_filter(laid, 1.2)
    w = 17

    def mean(x):
        return ndimage.uniform_filter(x, w)
    ma, mb = mean(a), mean(laid)
    va, vb = mean(a * a) - ma * ma, mean(laid * laid) - mb * mb
    c = (mean(a * laid) - ma * mb) / np.sqrt(np.maximum(va * vb, 1e-7))
    ink = (np.maximum(va, vb) > 0.006)
    y0, x0, y1, x1 = (int(max(0, v)) for v in box)
    part = ink[y0:y1, x0:x1]
    if part.sum() < 200:
        return 0, 0
    # How much of the ink lies inside the box: a common word in two logos is not enough.
    return float((np.abs(c[y0:y1, x0:x1])[part] > 0.55).mean()), float(part.sum() / ink.sum())


def score(a, b):
    """0 to 1, how alike the logos of the hashes [a] and [b] are; 0 when no reading fits."""
    if a == b:
        return 1.0
    best = 0.0
    p = points(a)
    for turned in (False, True):
        q = points(b, turned)
        if p is None or q is None or len(p[0]) < 8 or len(q[0]) < 8:
            continue
        near = p[1] @ q[1].T
        two = np.argsort(-near, axis=1)[:, :2]
        r = np.arange(len(near))
        first, second = near[r, two[:, 0]], near[r, two[:, 1]]
        good = (first > 0.8) & (np.arccos(np.clip(first, -1, 1)) < 0.85 * np.arccos(np.clip(second, -1, 1))) & (near.argmax(0)[two[:, 0]] == r)
        if good.sum() < 7:
            continue
        pp, qq = p[0][good], q[0][two[good, 0]]
        random.seed(1)
        f = fit(pp, qq)
        if f is None or f[2].sum() < 7:
            continue
        s, t, ok = f
        lo, hi = pp[ok].min(0) - 10, pp[ok].max(0) + 10
        ga, gb = grey(a), grey(b)
        gb = 1 - gb if turned else gb
        share, much = agree(ga, gb, s, t, (*lo, *hi))
        back, much2 = agree(gb, ga, 1 / s, -t / s, (*((lo - t) / s), *((hi - t) / s)))
        if min(much, much2) >= 0.6:
            best = max(best, min(share, back))
    return best


def colours(h):
    """Where the strong colours of the logo lie on the wheel, 24 parts; None when it has hardly any."""
    im = Image.open(store.path("pack", h[:2], h + ".webp")).convert("RGBA")
    im.thumbnail((96, 96))
    a = np.asarray(im)
    hsv = np.asarray(im.convert("RGB").convert("HSV")).astype(np.float32)
    strong = (a[..., 3] > 128) & (hsv[..., 1] > 90) & (hsv[..., 2] > 60)
    if strong.sum() < 0.04 * max(1, (a[..., 3] > 128).sum()):
        return None
    n = np.histogram(hsv[..., 0][strong], bins=24, range=(0, 256))[0].astype(np.float32)
    n = n + np.roll(n, 1) / 2 + np.roll(n, -1) / 2
    return n / n.sum()


def same(a, b, kin):
    """Clearly the same logo? [kin] = another station of the country shares a word of the name. False = a person looks."""
    s = one((a, b))
    if s < (KIN if kin else SAME):
        return False
    ca, cb = colours(a), colours(b)
    return ca is None or cb is None or float(np.minimum(ca, cb).sum()) > 0.25


def words(name):
    return {w for w in name.lower().replace("-", " ").split() if len(w) > 2 and w not in ("radio", "the", "rádio", "fm")}


def kindred(lists):
    """The stations with a word of the name in common with another one of the country."""
    count = collections.Counter((s["country"], w) for v in lists.values() for s in v for w in words(s["name"]))
    return {s["id"] for v in lists.values() for s in v if s["network"] or any(count[s["country"], w] > 1 for w in words(s["name"]))}


def one(ab):
    warnings.simplefilter("ignore")
    try:
        return round(score(*ab), 3)
    except Exception as e:
        return -1.0 if isinstance(e, OSError) else 0.0


def pairs():
    with open(store.path("logos.csv"), encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if not r["variant"]]
    first = {r["station"]: r for r in rows if r["rank"] == "1"}
    return [(first[r["station"]], r) for r in rows if r["rank"] != "1" and r["station"] in first and r["hash"] != first[r["station"]]["hash"]], first


def scores(todo):
    todo = list(todo)
    with futures.ProcessPoolExecutor(WORKERS) as pool:
        return list(pool.map(one, todo, chunksize=25))


def measure():
    import stations
    two, first = pairs()
    random.seed(11)
    names = {s["id"]: s for v in stations.load().values() for s in v}
    some = random.sample(two, 300)
    ids = [i for i in first if i in names]
    apart = [tuple(random.sample(ids, 2)) for _ in range(4000)]
    words = collections.defaultdict(list)
    for i in ids:
        for w in set(names[i]["name"].lower().split()):
            if len(w) > 2 and w not in ("radio", "the", "fm"):
                words[i[:2], w].append(i)
    kin = set()
    for v in words.values():
        if 1 < len(v) <= 60:
            for _ in range(min(12, len(v))):
                kin.add(tuple(sorted(random.sample(v, 2))))
    kin = random.sample(sorted(kin), min(4000, len(kin)))
    todo = [(a["hash"], b["hash"]) for a, b in some]
    sets = [("one station, two sources", todo, [(a["station"], a["hash"], b["hash"]) for a, b in some])]
    for label, v in (("two stations", apart), ("two stations with a common word", kin)):
        v = [(a, b) for a, b in v if first[a]["hash"] != first[b]["hash"]]
        sets.append((label, [(first[a]["hash"], first[b]["hash"]) for a, b in v], v))
    with open(store.path("work", "measure.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        for label, todo, what in sets:
            got = scores(todo)
            print("%-32s %5d pairs: %s" % (label, len(got), ", ".join("%d from %.2f" % (sum(g >= x for g in got), x) for x in (0.5, 0.7, 0.8, 0.85, 0.9, 0.95))), flush=True)
            w.writerows((label, g, *p, *x) for g, p, x in sorted(zip(got, todo, what), reverse=True))


def both(x):
    warnings.simplefilter("ignore")
    return one(x[:2]), same(*x)


def compare(out="sheets/pairs"):
    """Every station with two sources. work/alike.csv: station, both hashes, score, same or look; the ones to look at as sheets of 48."""
    import stations
    two, _ = pairs()
    kin = kindred(stations.load())
    with futures.ProcessPoolExecutor(WORKERS) as pool:
        got = list(pool.map(both, [(a["hash"], b["hash"], a["station"] in kin) for a, b in two], chunksize=20))
    rows = [dict(station=a["station"], first=a["hash"], other=b["hash"], score=g[0], verdict="same" if g[1] else "look", first_from=a["basis"], other_from=b["basis"]) for (a, b), g in zip(two, got)]
    rows.sort(key=lambda r: (r["verdict"], r["station"]))
    with open(store.path("work", "alike.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    names = {s["id"]: s["name"] for v in stations.load().values() for s in v}
    look = [r for r in rows if r["verdict"] == "look"]
    for n in range(0, len(look), 48):
        beside(look[n:n + 48], names, n + 1, store.path(*out.split("/"), "sheet-%02d.png" % (n // 48 + 1)))
    print("%d pairs, %d clearly the same, %d to look at: %s" % (len(rows), len(rows) - len(look), len(look), store.path(*out.split("/"))))


def beside(rows, names, start, file):
    from PIL import ImageDraw, ImageFont
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 13)
    side, wide = 128, 6
    im = Image.new("RGB", (wide * (2 * side + 16), -(-len(rows) // wide) * (side + 38)), (150, 150, 150))
    d = ImageDraw.Draw(im)
    for n, r in enumerate(rows):
        x, y = n % wide * (2 * side + 16), n // wide * (side + 38)
        for k, h in enumerate((r["first"], r["other"])):
            p = Image.open(store.path("pack", h[:2], h + ".webp")).convert("RGBA")
            p.thumbnail((side - 6, side - 6))
            im.paste(p, (x + k * side + 3, y + 3), p)
        d.text((x + 4, y + side), "%d %s %s" % (start + n, r["station"][:2], names.get(r["station"], "")[:28]), fill="black", font=font)
        d.text((x + 4, y + side + 16), "%s | %s" % (r["first_from"], r["other_from"]), fill=(40, 40, 40), font=font)
    im.save(file)


def main():
    if sys.argv[1] == "measure":
        return measure()
    compare(*sys.argv[2:3])


if __name__ == "__main__":
    main()
