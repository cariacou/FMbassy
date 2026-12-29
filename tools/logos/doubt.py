#!/usr/bin/env python3
"""Pictures that belong to the station's page but are no logo: buttons, badges, strips of several logos, scraps too small, blown up or cut out,
pictures that are only white, only one flat shape.

  python -I doubt.py [--of published|cache] [--only button,strip]     looks at every logo shown; sheets of the hits, one folder per kind, for the eye

`refused()` is what no run takes until a person approved it.
"""
import argparse
import csv
import json
import os
import re
import sys
import urllib.parse
from concurrent import futures

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quiet  # noqa: E402, first: it sets the priority
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

# What a file is called that is a control or a badge of the page. "play" alone is no reason: stations are called so.
BUTTON = re.compile(r"(?i)(listen|play|tune)[ _-]*(live|now|in|here|online|button|btn|icon)(?![a-z])|(?<![a-z])(btn|button|boton|bouton|knapp)(?![a-z])|"
                    r"lytt[ _-]?til|[eé]coute[rz]?[ _-]?(en|le|nous|direct|live)|escuch[ae][ _-]?(en|nos|aqui|online)|ouça|ascolta[ _-]|(jetzt|live)[ _-]?h[oö]ren|"
                    r"app[ _-]?store|google[ _-]?play|play[ _-]?store|available[ _-]?on|download[ _-]?on|disponible[ _-]?(en|sur)|qr[ _-]?code|on[ _-]?air[ _-]?(now|button|icon)")
SMALL, LOW = 100, 36  # the side of a square of the same area, and the shorter side, a logo needs at least


def button(url, names=()):
    """The file's name says that it is a control of the page, and no name of the station does."""
    m = BUTTON.search(urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]))
    flat = lambda x: re.sub(r"[\W_]+", "", x).lower()
    return bool(m) and not any(flat(m[0]) in flat(n) for n in names)


def drawn(im):
    im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda v: 255 * (v > 40)).getbbox()
    return im.crop(box) if box else im


def _ink(a):
    """What of the picture is drawn: not transparent, and not the even colour of its border."""
    ink = a[..., 3] > 100
    if ink.mean() > 0.9:
        rgb = a[..., :3].astype(int)
        border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        mid = np.median(border, 0)
        if (np.abs(border - mid).max(1) < 30).mean() > 0.85:
            ink = np.abs(rgb - mid).max(2) > 40
    return ink


def _colours(a, ink):
    q = (a[..., :3][ink] // 64).astype(int)
    n = np.bincount(q[:, 0] * 16 + q[:, 1] * 4 + q[:, 2], minlength=64).astype(float)
    return n / max(1, n.sum())


def small(im):
    w, h = drawn(im).size
    return (w * h) ** 0.5 < SMALL or min(w, h) < LOW


def white(im):
    """Nothing but white (or nearly) on transparent."""
    a = np.asarray(drawn(im)).astype(float)
    ink = a[..., 3] > 128
    return bool(ink.any() and ink.mean() < 0.97 and (a[..., :3][ink].min(1) > 215).mean() > 0.97)


def strip(im):
    """A wide picture that falls into three or more parts with wide gaps, or into two that share no colour: several logos in a row."""
    im = drawn(im)
    if im.width < 2.6 * im.height:
        return False
    h = 40
    im = im.resize((max(1, round(im.width * h / im.height)), h), Image.BOX)
    a = np.asarray(im)
    ink = _ink(a)
    empty, parts, start, at = ~ink.any(0), [], 0, 0
    while at < len(empty):
        end = at
        while end < len(empty) and empty[end] == empty[at]:
            end += 1
        if empty[at] and end - at >= 0.4 * h:
            parts.append((start, at))
            start = end
        at = end
    parts = [p for p in parts + [(start, len(empty))] if ink[:, p[0]:p[1]].sum() > 30]
    if len(parts) == 2 and min(e - s for s, e in parts) > 0.8 * h:
        return float(np.minimum(*[_colours(a[:, s:e], ink[:, s:e]) for s, e in parts]).sum()) < 0.15
    return len(parts) >= 3


def shape(im):
    """One colour and hardly an outline: a disc, a bar, a play sign, a single letter."""
    im = drawn(im)
    k = 96 / max(im.size)
    a = np.pad(np.asarray(im.resize([max(1, round(v * k)) for v in im.size], Image.BOX)), ((1, 1), (1, 1), (0, 0)))
    ink = _ink(a) & (a[..., 3] > 100)
    if not ink.any():
        return True
    if _colours(a, ink).max() < 0.85:
        return False
    line = (ink[1:] != ink[:-1]).sum() + (ink[:, 1:] != ink[:, :-1]).sum()
    return bool(line / ink.sum() ** 0.5 < 9)


def cut(im):
    """A square icon whose drawing runs out at two opposite sides: the middle of a wider logo."""
    im = im.convert("RGBA")
    w, h = im.size
    if abs(w - h) > 2 or w < 40:
        return False
    a = np.asarray(im).astype(int)
    seen = a[..., 3:4] / 255
    x = a[..., :3] * seen + 255 * (1 - seen)
    corner = np.array([x[2, 2], x[2, -3], x[-3, 2], x[-3, -3]])
    if np.ptp(corner, axis=0).max() > 30:
        return False
    ground = corner.mean(0)

    def runs_out(line):
        off = (np.abs(line - ground).sum(1) > 120).mean()
        return 0.04 < off < 0.8 and (np.abs(np.diff(line, axis=0)).sum(1) > 150).sum() >= 3
    return bool(runs_out(x[:, 1]) and runs_out(x[:, -2]) or runs_out(x[1]) and runs_out(x[-2]))


KINDS = dict(small=small, white=white, strip=strip, shape=shape, cut=cut)
_seen = None


def kinds(h):
    """What speaks against the picture as it is packed, kept in the cache."""
    import store
    r = store.one("SELECT kinds FROM doubt WHERE hash=?", h)
    if r is None:
        try:
            im = Image.open(store.path("pack", h[:2], h + ".webp")).convert("RGBA")
        except OSError:
            return []
        r = [",".join(k for k, f in KINDS.items() if f(im))]
        store.put("doubt", h, r[0])
    return [k for k in r[0].split(",") if k]


def refused(h):
    """The kinds for which no run takes the picture, unless a person looked at it and said yes (<cache>/approved.csv: hash, date).
    Of the hits of 2026-12-29 nearly all of `strip` were wrong, but only few of `cut`, `shape` and `small`: those are for the eye, not refused."""
    global _seen
    import store
    if _seen is None:
        f = store.path("approved.csv")
        _seen = {x.split(",")[0] for x in open(f, encoding="utf-8")} if os.path.exists(f) else set()
    return [] if h in _seen else [k for k in kinds(h) if k == "strip"]


def look(job):
    h, url, names = job
    import sharper
    import store
    try:
        im = Image.open(store.path("pack", h[:2], h + ".webp")).convert("RGBA")
    except OSError:
        return []
    out = kinds(h) + ["button"] * button(url, names)
    d = drawn(im)
    if max(d.size) >= 200 and sharper.detail(d) <= min(96, max(d.size) * 0.3):
        out.append("blown")
    return out


def main():
    import sheet
    import stations
    import store
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--of", default="cache")
    a.add_argument("--only", default="")
    a = a.parse_args()
    every = {s["id"]: s for v in stations.load().values() for s in v}
    rows = {}
    with open(store.path("logos.csv") if a.of == "cache" else os.path.join(stations.ROOT, "logos", "logos.csv"), encoding="utf-8", newline="") as x:
        for r in csv.DictReader(x):
            if (r.get("rank") or "1") == "1" and r["station"] in every and not store.held(r["origin_url"], r["page_url"]):
                rows.setdefault(r["hash"], []).append(r)
    jobs = [(h, v[0]["origin_url"], [n for r in v for n in stations.spoken(every[r["station"]])]) for h, v in rows.items()]
    hits = {}
    with futures.ProcessPoolExecutor(quiet.WORKERS) as pool:
        for n, (j, kinds) in enumerate(zip(jobs, pool.map(look, jobs, chunksize=20)), 1):
            for k in kinds:
                if not a.only or k in a.only.split(","):
                    hits.setdefault(k, []).append(j[0])
            if n % 1000 == 0:
                print("  %d of %d" % (n, len(jobs)), flush=True)
    for k, hs in sorted(hits.items()):
        out, items = store.path("sheets", "doubt-%s-%s" % (a.of, k)), []
        for n, h in enumerate(hs, 1):
            r, s = rows[h][0], every[rows[h][0]["station"]]
            name = urllib.parse.unquote(urllib.parse.urlsplit(r["origin_url"]).path.rsplit("/", 1)[-1])
            items.append((["%d. %s" % (n, s["name"][:22]), (s["country"] + " " + s["city"])[:26] + (" +%d" % (len(rows[h]) - 1) if len(rows[h]) > 1 else ""), name[:28], r["basis"]], h, ""))
        with open(out + ".json", "w", encoding="utf-8") as x:
            json.dump([dict(hash=h, stations=[r["station"] for r in rows[h]]) for h in hs], x)
        sheet.sheets(items, out)
        print(k, len(hs), "of", len(jobs), flush=True)
    print("done")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
