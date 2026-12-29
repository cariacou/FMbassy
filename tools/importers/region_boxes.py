#!/usr/bin/env python3
"""data/_tables/region_boxes.csv: south, west, north, east of each region, for the check that a transmitter lies in its region. From the shapes of
Natural Earth (public domain, see areas.py); needs shapely. A region the file lacks gets the box of its country.  python tools/importers/region_boxes.py"""
import csv
import os

import areas  # noqa: E402
import stationdb as db

# Islands and cities the shapes file under another code or leave out: (south, west, north, east) also covered.
MORE = {"KR-28": (36.9, 124.6, 37.99, 126.8), "JP-46": (27.0, 128.3, 32.4, 131.3), "PH-ZAS": (6.8, 121.8, 8.9, 123.7), "BR-PE": (-9.5, -41.4, -3.8, -32.3)}
OLD_CODES = {"MA"}  # the file has the regions of before 2015
OWN_CODE = {"US-GU": "GU", "US-VI": "VI", "US-AS": "AS", "US-MP": "MP"}  # territories the file has as countries

# Norway's counties of today, of those the file has: Buskerud, Innlandet, Agder, Vestland, Trøndelag.
JOINED = {"NO-33": "NO-06", "NO-34": "NO-04 NO-05", "NO-42": "NO-09 NO-10", "NO-46": "NO-12 NO-14", "NO-50": "NO-16 NO-17 NO-23"}
SPAIN = {"PM": "IB", "LO": "RI", "MU": "MC", "NA": "NC"}  # the file's letters for a community where ISO has others


def joined():
    """Boxes of regions that the file has only in parts: code -> [west, south, east, north]"""
    into, out = {}, {}
    for code, parts in JOINED.items():
        into.update(dict.fromkeys(parts.split(), code))
    for a, shape in areas._records():
        code = into.get(a["iso_3166_2"])
        if a["iso_a2"] == "ES" and a["region_cod"][:3] == "ES.":
            code = "ES-" + SPAIN.get(a["region_cod"][3:], a["region_cod"][3:])
        if code:
            b, c = shape.bounds, out.get(code, shape.bounds)
            out[code] = (min(b[0], c[0]), min(b[1], c[1]), max(b[2], c[2]), max(b[3], c[3]))
    return out


def main():
    shapes, parts, rows, whole, lacking = areas.shapes(), joined(), [], {}, []
    for a, shape in areas._records():
        b = shape.bounds
        c = whole.get(a["iso_a2"], b)
        whole[a["iso_a2"]] = (min(b[0], c[0]), min(b[1], c[1]), max(b[2], c[2]), max(b[3], c[3]))
    for cc in db.countries():
        if cc.upper() in whole:  # for a code the table does not have
            w, s, e, n = whole[cc.upper()]
            rows.append([cc.upper()] + [f"{x:.2f}" for x in (s, w, n, e)])
        used = {x for kind in ("fm", "am") for r in db.read(cc, kind) for x in r["region"].split()}  # not every country has a regions.csv
        for code in sorted({r["code"] for r in db.read(cc, "regions")} | used):
            known = code in shapes and cc.upper() not in OLD_CODES
            if not known and code not in parts:
                lacking.append(code)
            bounds = shapes[code][1].bounds if known else parts.get(code) or whole.get(OWN_CODE.get(code, cc.upper()))
            if bounds:
                w, s, e, n = bounds
                m = MORE.get(code, (s, w, n, e))
                rows.append([code] + [f"{x:.2f}" for x in (min(s, m[0]), min(w, m[1]), max(n, m[2]), max(e, m[3]))])
    with open(os.path.join(db.REPO, "data", "_tables", "region_boxes.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["region", "south", "west", "north", "east"])
        w.writerows(sorted(rows))
    print(len(rows), "regions;", len(lacking), "with their country's box:", " ".join(sorted(lacking)))


if __name__ == "__main__":
    main()
