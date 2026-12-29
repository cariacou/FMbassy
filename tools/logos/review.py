#!/usr/bin/env python3
"""Every first-choice picture of some countries on dense sheets, for a person to look through before they are published.

  python -I review.py --countries US --out <folder>
A picture stands once, on the ground it is made for, with the stations that carry it. list.txt: number, hash, stations, address.
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw  # noqa: E402
import sheet  # noqa: E402
import store  # noqa: E402
import text  # noqa: E402

COLUMNS, ROWS, WIDE, TALL, SIDE = 14, 9, 111, 113, 76


def label(s):
    where = text.mhz(s["fm"][0][2]) if s["fm"] and s["fm"][0][2] else str(s["am"][0]) if s["am"] else ""
    return s["name"], ("%s %s" % (where, s["city"])).strip()


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--countries", default="")
    a.add_argument("--seen", default="", help="a list.txt or several: pictures already looked at for the same stations are left out")
    a.add_argument("--rest", action="store_true", help="the runners-up instead")
    a.add_argument("--out", required=True)
    a = a.parse_args()
    seen = set()
    for f in filter(None, a.seen.split(",")):
        with open(f, encoding="utf-8") as x:
            seen |= {(h, s) for r in csv.reader(x, delimiter="\t") for h, ss in [(r[1], r[2])] for s in ss.split()}
    with open(store.path("work", "chosen.json"), encoding="utf-8") as f:
        d = json.load(f)
    lands = [c for c in a.countries.upper().split(",") if c]
    by = {}
    for i, c in d["chosen"].items():
        s = d["stations"][i]
        for x in (c[1:] if a.rest else c[:1]):
            if (not lands or s["country"] in lands) and (x["hash"], i) not in seen:
                by.setdefault((s["country"], x["hash"]), []).append((s, x))
    todo = sorted(by.items(), key=lambda x: (x[0][0], text.same(x[1][0][0]["name"])))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "list.txt"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        for n, ((_, h), users) in enumerate(todo, 1):
            w.writerow([n, h, " ".join(s["id"] for s, _ in users), users[0][0]["name"], users[0][1]["url"]])
    each = COLUMNS * ROWS
    for p in range(0, len(todo), each):
        im = Image.new("RGB", (COLUMNS * WIDE, ROWS * TALL), (225, 225, 230))
        draw = ImageDraw.Draw(im)
        for k, ((cc, h), users) in enumerate(todo[p:p + each]):
            x, y = k % COLUMNS * WIDE, k // COLUMNS * TALL
            bg = store.one("SELECT bg FROM master WHERE hash=?", h)[0]
            tile = Image.new("RGBA", (SIDE, SIDE), (28, 28, 30, 255) if bg == "dark" else (255, 255, 255, 255))
            with Image.open(store.path("pack", h[:2], h + ".webp")) as logo:
                tile.alpha_composite(logo.convert("RGBA").resize((SIDE, SIDE), Image.LANCZOS))
            im.paste(tile.convert("RGB"), (x + 2, y + 2))
            draw.text((x + SIDE + 4, y + 2), str(p + k + 1), fill=(0, 0, 160), font=sheet.font_for(users[0][0]["name"], 10))
            draw.text((x + SIDE + 4, y + 16), cc + ("\n+%d" % (len(users) - 1) if len(users) > 1 else ""), fill=(90, 90, 90), font=sheet.font_for("a", 10))
            name, where = label(users[0][0])
            if len(users) > 1:
                where = users[1][0]["name"] + " " + label(users[1][0])[1]
            draw.text((x + 2, y + SIDE + 4), name[:20], fill=(0, 0, 0), font=sheet.font_for(name, 11))
            draw.text((x + 2, y + SIDE + 18), where[:22], fill=(70, 70, 70), font=sheet.font_for(where, 10))
        im.save(os.path.join(a.out, "sheet-%02d.png" % (p // each + 1)))
    print(len(todo), "pictures,", (len(todo) + each - 1) // each, "sheets")


if __name__ == "__main__":
    main()
