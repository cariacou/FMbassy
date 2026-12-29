#!/usr/bin/env python3
"""Contact sheets: each logo on light and on dark ground with its station's name, for a person to check.

  python -I sheet.py [--from chosen-sample.json] [--countries ..] [--group pack] [--n 300] [--seed 1] [--ids id,id] --out DIR
"""
import argparse
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import net  # noqa: E402
import store  # noqa: E402
import text  # noqa: E402

COLS, ROWS, W, H = 8, 6, 195, 172
FONTS = ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/malgun.ttf",
         "C:/Windows/Fonts/LeelawUI.ttf", "C:/Windows/Fonts/Nirmala.ttc")


def font_for(s, size):
    f = FONTS[0]
    if any(ord(c) > 0x2E80 for c in s):
        f = FONTS[3] if any(0xAC00 <= ord(c) <= 0xD7A3 for c in s) else FONTS[1] if any(0x3040 <= ord(c) <= 0x30FF for c in s) else FONTS[2]
    elif any(0x0E00 <= ord(c) <= 0x0E7F for c in s):
        f = FONTS[4]
    elif any(0x0900 <= ord(c) <= 0x0DFF for c in s):
        f = FONTS[5]
    try:
        return ImageFont.truetype(f, size)
    except OSError:
        return ImageFont.load_default(size)


def packed(h):
    return Image.open(store.path("pack", h[:2], h + ".webp")).convert("RGBA")


def cell(sheet, x, y, number, lines, h, bg=""):
    d = ImageDraw.Draw(sheet)
    im = packed(h).resize((88, 88), Image.LANCZOS)
    for i, ground in enumerate(((255, 255, 255, 255), (28, 28, 30, 255))):
        box = Image.new("RGBA", (92, 92), ground)
        box.alpha_composite(im, (2, 2))
        sheet.paste(box.convert("RGB"), (x + 3 + i * 95, y + 3))
        if bg in ("light", "dark") and bg == ("light", "dark")[i]:
            d.rectangle((x + 3 + i * 95, y + 95, x + 94 + i * 95, y + 97), fill=(40, 140, 255))
    for i, line in enumerate(lines[:4]):
        line = ("%d. " % number if i == 0 else "") + line
        f = font_for(line, 13 if i == 0 else 11)
        while d.textlength(line, f) > W - 8 and len(line) > 4:
            line = line[:-2]
        d.text((x + 4, y + 99 + i * 17), line, fill=(0, 0, 0) if i == 0 else (70, 70, 70), font=f)


def sheets(items, out, name="sheet"):
    """items: (lines, hash, bg). Writes <out>/<name>-01.png …; returns the paths."""
    os.makedirs(out, exist_ok=True)
    done = []
    for p in range(0, len(items), COLS * ROWS):
        part = items[p:p + COLS * ROWS]
        im = Image.new("RGB", (COLS * W, H * ((len(part) + COLS - 1) // COLS)), (226, 226, 230))
        for i, (lines, h, bg) in enumerate(part):
            cell(im, i % COLS * W, i // COLS * H, p + i + 1, lines, h, bg)
        f = os.path.join(out, "%s-%02d.png" % (name, p // (COLS * ROWS) + 1))
        im.save(f)
        done.append(f)
    return done


def lines(s, c):
    khz = [k for _, _, k in s["fm"] if k]
    where = " ".join(filter(None, [s["country"], text.mhz(khz[0]) if khz else str(s["am"][0]) + "kHz" if s["am"] else
                                   (s["fm"][0][0] if s["fm"] else s["dab"][0][0] if s["dab"] else ""), s["city"]]))
    known = next((n for n in s.get("also", []) if text.same(n) != text.same(s["name"])), "")
    return [s["name"], where, known, "%s %s" % (c["basis"], net.host_of(c["url"]) if c["basis"] != "pack" else "")]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--from", dest="source", default="chosen.json")
    a.add_argument("--countries", default="")
    a.add_argument("--group", default="")
    a.add_argument("--ids", default="")
    a.add_argument("--n", type=int, default=300)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--even", action="store_true", help="every country about as often")
    a.add_argument("--rank", type=int, default=1)
    a.add_argument("--out", required=True)
    a = a.parse_args()
    with open(store.path("work", a.source), encoding="utf-8") as f:
        v = json.load(f)
    lands, ids = set(filter(None, a.countries.upper().split(","))), set(filter(None, a.ids.split(",")))
    pick = []
    for i, got in v["chosen"].items():
        s = v["stations"][i]
        if len(got) >= a.rank and (not lands or s["country"] in lands) and (not ids or i in ids) and (not a.group or got[a.rank - 1]["basis"] == a.group):
            pick.append((s, got[a.rank - 1]))
    rnd = random.Random(a.seed)
    if a.even:
        by = {}
        for x in pick:
            by.setdefault(x[0]["country"], []).append(x)
        for x in by.values():
            rnd.shuffle(x)
        out = []
        while len(out) < min(a.n, len(pick)):
            for x in by.values():
                if x and len(out) < a.n:
                    out.append(x.pop())
        pick = out
    elif len(pick) > a.n:
        pick = rnd.sample(pick, a.n)
    pick.sort(key=lambda x: (x[0]["country"], x[0]["name"]))
    bg = {}
    for s, c in pick:
        bg[c["hash"]] = store.one("SELECT bg FROM master WHERE hash=?", c["hash"])[0]
    for f in sheets([(lines(s, c), c["hash"], bg[c["hash"]]) for s, c in pick], a.out):
        print(f)
    with open(os.path.join(a.out, "list.txt"), "w", encoding="utf-8") as f:
        for n, (s, c) in enumerate(pick, 1):
            f.write("%d\t%s\t%s\t%s\t%s\t%s\t%s\n" % (n, s["id"], s["country"], s["name"], c["basis"], c["how"], c["url"]))


if __name__ == "__main__":
    main()
