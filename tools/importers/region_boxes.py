#!/usr/bin/env python3
"""data/_tables/region_boxes.csv: south, west, north, east of each region, for the check that a transmitter lies in its region. From the shapes of
Natural Earth (public domain, see areas.py); needs shapely. A region the file lacks gets the box of its country.  python tools/importers/region_boxes.py"""
import csv
import os

import areas  # noqa: E402
import stationdb as db

# Islands and cities the shapes file under another code or leave out: (south, west, north, east) also covered.
MORE = {"JP-46": (27.0, 128.3, 32.4, 131.3), "PH-ZAS": (6.8, 121.8, 8.9, 123.7), "BR-PE": (-9.5, -41.4, -3.8, -32.3)}
OLD_CODES = {"MA"}  # the file has the regions of before 2015
OWN_CODE = {"US-GU": "GU", "US-VI": "VI", "US-AS": "AS", "US-MP": "MP"}  # territories the file has as countries


def main():
    shapes, rows, whole, lacking = areas.shapes(), [], {}, []
    for a, shape in areas._records():
        b = shape.bounds
        c = whole.get(a["iso_a2"], b)
        whole[a["iso_a2"]] = (min(b[0], c[0]), min(b[1], c[1]), max(b[2], c[2]), max(b[3], c[3]))
    for cc in db.countries():
        if cc.upper() in whole:  # for a code the table does not have
            w, s, e, n = whole[cc.upper()]
            rows.append([cc.upper()] + [f"{x:.2f}" for x in (s, w, n, e)])
        for r in db.read(cc, "regions"):
            known = r["code"] in shapes and cc.upper() not in OLD_CODES
            if not known:
                lacking.append(r["code"])
            bounds = shapes[r["code"]][1].bounds if known else whole.get(OWN_CODE.get(r["code"], cc.upper()))
            if bounds:
                w, s, e, n = bounds
                m = MORE.get(r["code"], (s, w, n, e))
                rows.append([r["code"]] + [f"{x:.2f}" for x in (min(s, m[0]), min(w, m[1]), max(n, m[2]), max(e, m[3]))])
    with open(os.path.join(db.REPO, "data", "_tables", "region_boxes.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["region", "south", "west", "north", "east"])
        w.writerows(sorted(rows))
    print(len(rows), "regions;", len(lacking), "with their country's box:", " ".join(sorted(lacking)))


if __name__ == "__main__":
    main()
