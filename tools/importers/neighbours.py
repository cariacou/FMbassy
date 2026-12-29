"""Writes data/_tables/neighbours.csv: the countries a car radio may hear, both ways.

Natural Earth 1:10m countries (public domain; <cache>/ne/): shores or borders at most KM apart. Checked against GeoNames'
countryInfo (CC BY 4.0; its land borders must all be there). Needs shapely."""
import csv
import math
import os

import areas
import shapely
from common import CACHE, db

KM = 160  # FM over water, and strong AM by day
# Parts with a country code of their own, drawn with their mother country: code, box (west, south, east, north)
PARTS = {"FR": (("GF", (-55, 2, -51, 6)), ("GP", (-62, 15.7, -60.9, 16.6)), ("MQ", (-61.4, 14.2, -60.7, 15)), ("RE", (55, -22, 56, -20)),
                ("YT", (44.9, -13.1, 45.4, -12.5))),
         "NL": (("BQ", (-69, 11.9, -62, 18)),)}
UNCODED = {"Somaliland": "SO", "Northern Cyprus": "CY"}
NAME = "ne_10m_admin_0_countries"


def main():
    areas.ZIP, areas.NAME = os.path.join(CACHE, "ne", NAME + ".zip"), NAME
    shapes = {}
    for a, s in areas._records():
        code = a.get("ISO_A2_EH") or a["ISO_A2"]
        code = UNCODED.get(a["ADMIN"], code)
        if code == "NO":  # Svalbard has a code of its own
            apart = [g for g in getattr(s, "geoms", [s]) if g.bounds[1] > 72]
            shapes["SJ"], s = shapely.union_all(apart), shapely.union_all([g for g in s.geoms if g.bounds[1] <= 72])
        for part, box in PARTS.get(code, ()):
            if s.intersects(shapely.box(*box)):
                shapes[part] = s.intersection(shapely.box(*box))
            s = s.difference(shapely.box(*box))
        if len(code) == 2 and code.isalpha() and code != "UM":
            shapes[code] = shapes[code].union(s) if code in shapes else s
    infos = [l.rstrip("\n").split("\t") for l in open(os.path.join(CACHE, "gn_country.txt"), encoding="utf-8") if not l.startswith("#")]
    land = {(i[0], o) for i in infos if len(i) > 17 for o in i[17].split(",") if o}
    codes = sorted(shapes)
    tree = shapely.STRtree([shapes[c] for c in codes])
    found = {}
    for a in codes:
        middle = shapes[a]
        lat = max(abs(middle.bounds[1]), abs(middle.bounds[3]))
        reach = KM / 111 / max(0.15, math.cos(math.radians(min(lat, 80))))
        for i in tree.query(middle, "dwithin", reach):
            b = codes[i]
            if b <= a:
                continue
            p, q = shapely.shortest_line(middle, shapes[b]).coords
            # The nearest pair by degrees, not by km: close enough for a yes or no.
            km = math.hypot(p[1] - q[1], (p[0] - q[0]) * math.cos(math.radians((p[1] + q[1]) / 2))) * 111
            if km <= KM:
                found[a, b] = found[b, a] = km
    missing = sorted(p for p in land if p[0] < p[1] and p not in found and p[0] in shapes and p[1] in shapes)
    old = {(r["country"], r["other"]) for r in db.table("neighbours")}
    print("land borders of GeoNames not found:", missing)
    print("new:", sorted(p for p in found if p[0] < p[1] and p not in old))
    print("gone:", sorted((p, p in land) for p in old if p[0] < p[1] and p not in found))
    for p in missing:
        found[p] = found[p[1], p[0]] = 0
    with open(os.path.join(db.REPO, "data", "_tables", "neighbours.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(("country", "other"))
        w.writerows(sorted(found))
    print(len(found), "rows")


if __name__ == "__main__":
    main()
