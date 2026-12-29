#!/usr/bin/env python3
"""Takes every row of a blocked source out of data/ and retires the ids of stations only it had.  python tools/remove_source.py <id>"""
import os
import sys

import stationdb as db


def remove(source):
    if source not in db.blocked():
        raise SystemExit(f"{source} is not in data/_tables/blocked.csv: add it there first, with the reason")
    for cc in db.countries():
        stations, gone, count = db.read(cc, "stations"), set(), 0
        for r in db.read(cc, "origins"):
            count += r["src"] == source
        lone = {}  # fields only this source gave: they go, the rows stay
        for r in db.read(cc, "origins"):
            lone.setdefault((r["table"], r["station"], r["key"], r["field"]), set()).add(r["src"])
        lone = {k for k, told in lone.items() if told == {source}}

        def without(kind, r):
            i, key = r["id"] if kind == "stations" else r["station"], db.origin_key(kind, r)
            return {k: "" if (kind, i, key, k) in lone else v for k, v in r.items()}
        stations = [without("stations", s) for s in stations]
        rest = {k: db.read(cc, k) for k in db.BEARERS + ("ensembles", "dabtx", "links", "names", "facts")}
        kept = {}
        for kind, rows in rest.items():
            rows = [without(kind, r) if kind in db.ORIGIN_TABLES else r for r in rows]
            kept[kind] = [dict(r, src2="", conf="1" if r.get("conf") == "2" else r.get("conf")) if r.get("src2") == source else r for r in rows if r.get("src") != source]
            count += sum(source in (r.get("src"), r.get("src2")) for r in rows)
        held = {r["station"]: r["src"] for k in db.BEARERS for r in kept[k]}
        for s in stations:
            if s["src"] == source and s["id"] in held:  # another source has it on the air: the station stays, under that one
                s["src"], s["conf"] = held[s["id"]], "1"
                count += 1
            elif s["src"] == source:
                gone.add(s["id"])
        if not count and not gone:
            continue
        db.write_ids(cc, (), gone)
        db.write(cc, "stations", [dict(s, network="" if s.get("network") in gone else s.get("network")) for s in stations if s["id"] not in gone])
        for kind, rows in kept.items():
            db.write(cc, kind, [r for r in rows if r.get("station") not in gone])
        db.write(cc, "origins", [r for r in db.read(cc, "origins") if r["src"] != source])
        print(f"{cc}: {count} rows of {source} gone or handed over, {len(gone)} stations retired")
    print("Now: python tools/check.py --quiet")


if __name__ == "__main__":
    remove(sys.argv[1])
