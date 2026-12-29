#!/usr/bin/env python3
"""The monthly refresh of <cache>/logos.csv (then: publish.py for the countries it names).

  python -I refresh.py check   [--countries GB,FR] [--limit N]   asks each origin again (If-None-Match / If-Modified-Since)
  python -I refresh.py upgrade [--countries GB,FR]               looks for the station's own or Wikimedia's picture where a lower one is shown
  python -I refresh.py accept  ID [ID ..] | all                  takes the pictures of pending.csv a person approved
  python -I refresh.py refuse  ID [ID ..]                        keeps the old ones; the new hash is not offered to them again

A new picture close to the old one is taken at once; a clearly different one waits in pending.csv with a before / after
sheet. An origin that is gone keeps its last picture and is marked in `note`. Pinned pictures are never replaced.
"""
import argparse
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net  # noqa: E402
import pictures  # noqa: E402
import store  # noqa: E402

NEAR_SHAPE, NEAR_COLOUR = 14, 30  # of 128 bits; of 255
GONE = re.compile(r";? ?origin gone since \d{4}-\d\d-\d\d")
PENDING = "station country name old_hash new_hash origin_url page_url basis licence etag distance colour why date".split()
LOWER = ("pack", "radio-browser", "web")


def load(name):
    f = store.path(name)
    if not os.path.exists(f):
        return []
    with open(f, encoding="utf-8", newline="") as a:
        return list(csv.DictReader(a))


def save(name, columns, rows):
    f = store.path(name)
    with open(f + ".part", "w", encoding="utf-8", newline="") as a:
        w = csv.DictWriter(a, columns, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(f + ".part", f)


def compare(old, new):
    """(bits of shape apart, colour apart) of two pictures."""
    return pictures.distance(pictures.phash(old), pictures.phash(new)), round(pictures.colour_distance(old, new), 1)


def near(shape, colour):
    return shape <= NEAR_SHAPE and colour <= NEAR_COLOUR


def answer(row, a, known, day):
    """What one origin's answer means for its row: ("same" | "gone" | "unsure" | "refused" | "new", picture's bytes).
    [known]: the origin was already marked as gone. Changes `checked` and the mark in [row]."""
    if a.status == 304:
        row["checked"], row["note"] = day, GONE.sub("", row["note"])
        return "same", None
    if a.status in (404, 410) or (a.status == 0 and a.why == "no such host"):
        if not known:
            row["note"] = (row["note"] + "; " if row["note"] else "") + "origin gone since " + day
        row["checked"] = day
        return "gone", None
    if a.status != 200:
        return "unsure", None  # a server's bad day says nothing; asked again next month
    row["checked"] = day
    return "new", a.data


def take(row, data, day, etag, picture_of, blocked):
    """The new bytes against the row's picture: (what to do, new hash, (shape, colour))."""
    try:
        raw, _, im, side = pictures.master(data)
    except pictures.Refused as e:
        return "refused: %s" % e, None, None
    h = pictures.name_of(raw)
    if h == row["hash"]:
        row["etag"], row["note"] = etag, GONE.sub("", row["note"])
        return "same", h, None
    if pictures.faults(im) or side < pictures.SMALL:
        return "refused: " + (pictures.faults(im) or "too small"), h, None
    if h in blocked or (row["station"], h) in blocked:
        return "refused: blocked", h, None
    apart = compare(picture_of(row["hash"]), pictures.square(im))
    if row.get("pin"):
        return "pinned", h, apart
    if near(*apart):
        row.update(hash=h, etag=etag, fetched=day, note=GONE.sub("", row["note"]))
        return "taken", h, apart
    return "ask", h, apart


def picture_of(h):
    from PIL import Image
    return Image.open(store.path("pack", h[:2], h + ".webp")).convert("RGBA")


def before_after(pending, name):
    import sheet
    from PIL import Image, ImageDraw
    W, H, COLS = 400, 172, 4
    files = []
    for p in range(0, len(pending), 24):
        part = pending[p:p + 24]
        im = Image.new("RGB", (COLS * W, H * ((len(part) + COLS - 1) // COLS)), (226, 226, 230))
        for i, r in enumerate(part):
            x, y = i % COLS * W, i // COLS * H
            sheet.cell(im, x, y, p + i + 1, [r["name"], r["station"], "before"], r["old_hash"])
            sheet.cell(im, x + 198, y, p + i + 1, ["after", r["basis"] + " " + net.host_of(r["origin_url"]), r["why"]], r["new_hash"])
            ImageDraw.Draw(im).rectangle((x + 1, y + 1, x + W - 2, y + H - 2), outline=(120, 120, 130))
        f = store.path("sheets", "%s-%02d.png" % (name, p // 24 + 1))
        im.save(f)
        files.append(f)
    return files


def names():
    import stations
    return {s["id"]: s for v in stations.load().values() for s in v}


def queue(found):
    """Adds to pending.csv, one line per station and new picture; draws the sheet."""
    pending = {(r["station"], r["new_hash"]): r for r in load("pending.csv")}
    refused = {(r["station"], r["hash"]) for r in load("blocked.csv")}
    for r in found:
        if (r["station"], r["new_hash"]) not in refused:
            pending[r["station"], r["new_hash"]] = r
    rows = sorted(pending.values(), key=lambda r: r["station"])
    save("pending.csv", PENDING, rows)
    for f in before_after(rows, "before-after"):
        print(f)


def check(lands, limit):
    import collect
    rows, day = load("logos.csv"), store.today()
    who, blocked = names(), collect.banned()
    by_url = {}
    for r in rows:
        if r["origin_url"].startswith("http") and r["checked"] < day and not store.held(r["origin_url"], r["page_url"]) and (not lands or r["station"][:2].upper() in lands):
            by_url.setdefault(r["origin_url"], []).append(r)
    urls = list(by_url)[:limit or None]
    ask, tally = [], {}

    def one(url):
        mine = by_url[url]
        kept = store.one("SELECT etag, modified, hash FROM picture WHERE url=?", url) or ("", "", None)
        # A conditional question only when the answer "unchanged" would mean the very picture we hold.
        same = kept[2] == mine[0]["hash"]
        a = net.get(url, limit=pictures.MAX_BYTES, etag=mine[0]["etag"] or None if same else None, modified=kept[1] or None if same else None)
        for r in mine:
            what, data = answer(r, a, "origin gone" in r["note"], day)
            if what == "new":
                etag = a.headers.get("etag", "")[:200]
                old = r["hash"]
                what, h, apart = take(r, data, day, etag, picture_of, blocked)
                if what in ("taken", "ask"):
                    collect.keep(data, url, etag, a.headers.get("last-modified", ""))
                if what == "taken":
                    r["bg"], r["plate"] = store.one("SELECT bg, plate FROM master WHERE hash=?", h)
                if what == "ask":
                    s = who.get(r["station"], {})
                    ask.append(dict(station=r["station"], country=r["station"][:2].upper(), name=s.get("name", ""), old_hash=old, new_hash=h,
                                    origin_url=url, basis=r["basis"], licence=r["licence"], etag=etag, distance=apart[0], colour=apart[1],
                                    why="changed at its origin", date=day))
            tally[what] = tally.get(what, 0) + 1
    collect.by_site(urls, one, "origins")
    save("logos.csv", collect.COLUMNS, rows)
    print(tally)
    if ask:
        queue(ask)


def upgrade(lands):
    """Stations shown with a collection's or a directory's picture: is there now one of their own, or Wikimedia's?"""
    import collect
    import stations
    day = store.today()
    rows = load("logos.csv")
    low = {r["station"]: r for r in rows if r["rank"] == "1" and r["basis"] in LOWER and not r.get("pin")}
    every = {cc: [s for s in v if s["id"] in low] for cc, v in stations.load(lands).items()}
    every = {cc: v for cc, v in every.items() if v}
    with store._lock:  # what gave nothing last month is asked again
        store.db().execute("DELETE FROM page WHERE fetched < date('now', '-20 days')")
        store.db().execute("DELETE FROM picture WHERE hash IS NULL AND checked < date('now', '-20 days')")
        store.db().commit()
    got, found = collect.prepare(every)
    collect.collect(every, got)
    chosen = collect.settle(every, got, found)
    ask, taken = [], 0
    for i, r in low.items():
        best = (chosen.get(i) or [None])[0]
        if not best or best["basis"] in LOWER or best["hash"] == r["hash"]:
            continue
        apart = compare(picture_of(r["hash"]), picture_of(best["hash"]))
        if near(*apart):
            meta = store.one("SELECT etag FROM picture WHERE url=?", best["url"])
            r.update(hash=best["hash"], origin_url=best["url"], page_url=best.get("page") or "", basis=best["basis"], licence=best.get("licence") or "", etag=meta[0], fetched=day,
                     checked=day, note=best["how"])
            taken += 1
        else:
            s = next(s for v in every.values() for s in v if s["id"] == i)
            ask.append(dict(station=i, country=i[:2].upper(), name=s["name"], old_hash=r["hash"], new_hash=best["hash"], origin_url=best["url"], page_url=best.get("page") or "", basis=best["basis"],
                            licence=best.get("licence") or "", etag="", distance=apart[0], colour=apart[1], why="better source", date=day))
    save("logos.csv", collect.COLUMNS, rows)
    print("%d looked for, %d replaced by the same logo from a better source, %d to look at" % (len(low), taken, len(ask)))
    if ask:
        queue(ask)


def decide(rows, pending, ids, accept, day):
    """A person's word on [ids]: (rows, what still waits, refused pairs)."""
    rest, refused = [], []
    for p in pending:
        if ids != ["all"] and p["station"] not in ids:
            rest.append(p)
        elif not accept:
            refused.append(dict(hash=p["new_hash"], station=p["station"], why="refused at refresh", date=day))
        else:
            for r in rows:
                if r["station"] == p["station"] and r["hash"] == p["old_hash"] and r["rank"] == "1" and not r.get("pin"):
                    r.update(hash=p["new_hash"], origin_url=p["origin_url"], page_url=p.get("page_url") or r.get("page_url", ""), basis=p["basis"], licence=p["licence"], etag=p["etag"], fetched=day,
                             checked=day, note="approved at refresh")
                    b = store.one("SELECT bg, plate FROM master WHERE hash=?", p["new_hash"])
                    if b:
                        r.update(bg=b[0], plate=b[1])
    return rows, rest, refused


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("step", choices=("check", "upgrade", "accept", "refuse"))
    a.add_argument("ids", nargs="*")
    a.add_argument("--countries", default="")
    a.add_argument("--limit", type=int, default=0)
    a = a.parse_args()
    lands = [c for c in a.countries.upper().split(",") if c]
    if a.step == "check":
        check(lands, a.limit)
    elif a.step == "upgrade":
        upgrade(lands)
    else:
        import collect
        rows, rest, refused = decide(load("logos.csv"), load("pending.csv"), a.ids, a.step == "accept", store.today())
        save("logos.csv", collect.COLUMNS, rows)
        save("pending.csv", PENDING, rest)
        collect.banned()
        save("blocked.csv", ["hash", "station", "why", "date"], load("blocked.csv") + refused)
        print("%d wait" % len(rest))


if __name__ == "__main__":
    main()
