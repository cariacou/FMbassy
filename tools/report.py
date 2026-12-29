#!/usr/bin/env python3
"""Counts per country: stations and rows per system, confidence, places, codes, conflicts.

    python tools/report.py [cc ...] [--conflicts] [--csv]"""
import argparse
import collections
import csv
import os
import sys

import build
import stationdb as db

HEAD = ("cc", "system", "level", "as_of", "stations", "rows", "with_code", "with_site", "town_only", "with_power", "conf3", "conf2", "conf1",
        "ambiguous", "closed")
SYSTEMS = ("fm", "am", "dab", "hd", "drm")


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("country", nargs="*")
    a.add_argument("--conflicts", action="store_true", help="list the rows whose key is ambiguous")
    a.add_argument("--csv", action="store_true")
    args = a.parse_args()
    table, notes = [], []
    for cc in [c.lower() for c in args.country] or db.countries():
        if not os.path.exists(os.path.join(db.ROOT, "data", cc, "country.yaml")):
            notes.append(f"{cc}: no country.yaml yet")
            continue
        d = build.load([cc], SYSTEMS, 1, "0000-00-00")
        c = d["country"][0]
        every = db.read(cc, "stations")
        by = collections.defaultdict(list)
        for b in d["bearer"]:
            by[b["system"]].append(b)
        for s in SYSTEMS:
            rows = [b for b in by[s] if b["until"] is None]
            if not rows and c.get(s + "_level", "none") in ("none", "n/a"):
                continue
            conf = collections.Counter(b["conf"] for b in rows)
            table.append((cc, s, c.get(s + "_level", ""), c.get(s + "_as_of", ""), len({b["station"] for b in rows}), len(rows),
                          sum(bool(b["code"]) for b in rows), sum(b["lat"] is not None for b in rows), sum(b["site_kind"] == "town" for b in rows),
                          sum(b["kw"] is not None for b in rows), conf[3], conf[2], conf[1], sum(b["key_class"] == "ambiguous" for b in rows),
                          len(by[s]) - len(rows)))
            if args.conflicts:
                names = {r["id"]: r["name"] for r in every}
                notes += [f"{cc} {s} {b['code'] or ''} {b['freq_khz'] or ''} {names[b['station']]} ({b['station']})" for b in rows
                          if b["key_class"] == "ambiguous"]
        active = [r for r in every if not r["until"]]
        notes.append(f"{cc}: {len(active)} stations, {sum(r['kind'] == 'network' for r in active)} networks, {sum(r['kind'] == 'relay' for r in active)} relays, "
                     f"{sum(bool(r['website']) for r in active)} websites, {len(d['name'])} further names, {len(d['link'])} links, {len(d['region'])} regions")
    if args.csv:
        csv.writer(sys.stdout, lineterminator="\n").writerows([HEAD] + table)
        return
    width = [max(len(str(r[i])) for r in [HEAD] + table) for i in range(len(HEAD))]
    for r in [HEAD] + table:
        print("  ".join(str(v).ljust(w) if i < 4 else str(v).rjust(w) for i, (v, w) in enumerate(zip(r, width))))
    print()
    print("\n".join(notes))


if __name__ == "__main__":
    main()
