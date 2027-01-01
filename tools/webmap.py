#!/usr/bin/env python3
"""The map to zoom into, a web page of its own: docs/map.html with its data files.

    python tools/webmap.py <pack.sqlite> <folder>       writes index.html, countries.json, transmitters.json and websites.json; any web server shows them
    python tools/webmap.py --outlines <geojson>         makes docs/map-outlines.json again from Natural Earth's 1:50m countries (public domain)

The pack is a fmbassy-world*.sqlite of a release. The positions are projected here (Equal Earth, as on the front page), so the page only draws."""
import json
import os
import shutil
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import frontpage as front  # noqa: E402
import stationdb as db  # noqa: E402

UNIT = 100  # steps in one pixel of the 960 wide map
OUTLINES = os.path.join(db.ROOT, "docs", "map-outlines.json")


def at(lon, lat):
    x, y = front.spot(lon, lat)
    return round(x * UNIT), round(y * UNIT)


def steps(points):
    """A ring as differences: shorter to send."""
    out, last = [], (0, 0)
    for p in points:
        out += [p[0] - last[0], p[1] - last[1]]
        last = p
    return out


def outlines(geojson):
    with open(geojson, encoding="utf-8") as f:
        features = json.load(f)["features"]
    lands, own = {}, 0
    for f in features:
        code = f["properties"]["ISO_A2_EH"]
        if code == "AQ" or not f["geometry"]:
            continue
        if len(code) != 2 or not code.isalpha():
            own += 1
            code = str(-own)
        many = f["geometry"]["coordinates"] if f["geometry"]["type"] == "MultiPolygon" else [f["geometry"]["coordinates"]]
        for ring in (r for polygon in many for r in polygon):
            points = []
            for lon, lat, *_ in ring:
                p = at(lon, lat)
                if not points or abs(p[0] - points[-1][0]) + abs(p[1] - points[-1][1]) >= 12:
                    points.append(p)
            if len(points) >= 4:
                lands.setdefault(code, []).append(steps(points))
    with open(OUTLINES, "w", encoding="utf-8", newline="\n") as f:
        json.dump(dict(sorted(lands.items())), f, separators=(",", ":"))
        f.write("\n")
    print(f"{len(lands)} lands, {os.path.getsize(OUTLINES):,} bytes")


def countries(con):
    """What the page says of each country, from the same numbers as the front page."""
    systems = {}
    for cc, system, n in con.execute("SELECT country, system, COUNT(*) FROM bearer WHERE until IS NULL GROUP BY country, system"):
        systems.setdefault(cc, {})[system] = n
    out = {}
    for r in front.rows():
        had = systems.get(r["code"], {})
        out[r["code"]] = {"name": r["name"], "stations": r["stations"], "logo": r["logo_pct"], "web": r["website_pct"], "fm": front.place(r), "exact": r.get("fm_kind") in ("official", "estimate"),
                          "level": r["level"], "n": [had.get(s, 0) for s in ("fm", "am", "dab", "hd")], "folder": r["folder"], "at": at(*r["middle"]) if r["middle"] else None}
    return out


def transmitters(con):
    """What the page reads of the transmitters, and the websites of their stations in the same order. Places, and what is on the air at each: x and y as differences, how many, then station and frequency of each. "has" is a digit a station: 1 a logo, 2 a website, 3 both."""
    names, lands, has, webs, number, places = [], [], [], [], {}, {}
    for sid, name, cc, logo, web in con.execute("SELECT id, COALESCE(name_latin, name), country, COALESCE(logo, '') != '', COALESCE(website, '') FROM station"):
        number[sid] = len(names)
        names.append(name)
        lands.append(cc)
        has.append(str(logo + 2 * (web != "")))
        webs.append(web)
    for sid, khz, lat, lon, kind in con.execute("SELECT station, freq_khz, lat, lon, site_kind FROM bearer WHERE until IS NULL AND lat IS NOT NULL AND freq_khz IS NOT NULL ORDER BY freq_khz, station"):
        places.setdefault((*at(lon, lat), kind == "town"), []).append((number[sid], khz))
    order = sorted(places)
    used = sorted({i for v in places.values() for i, _ in v})
    new = {i: k for k, i in enumerate(used)}
    data = {"names": [names[i] for i in used], "cc": "".join(lands[i] for i in used), "has": "".join(has[i] for i in used), "xy": steps([p[:2] for p in order]), "town": [k for k, p in enumerate(order) if p[2]], "n": [len(places[p]) for p in order],
            "station": [new[i] for p in order for i, _ in places[p]], "khz": [k for p in order for _, k in places[p]]}
    return data, [webs[i] for i in used if webs[i]]  # a file of its own: only who opens a station needs it


def site(pack, folder):
    con = sqlite3.connect(f"file:{os.path.abspath(pack)}?mode=ro", uri=True)
    version = con.execute("SELECT value FROM meta WHERE key='version'").fetchone()
    os.makedirs(folder, exist_ok=True)
    with open(OUTLINES, encoding="utf-8") as f:
        lands = json.load(f)
    first = {"version": version[0] if version else "", "unit": UNIT, "size": [front.MAP_W, front.MAP_H], "ramp": [front.shade(p) for p in range(0, 101, 5)], "countries": countries(con), "lands": lands}
    masts, webs = transmitters(con)
    for name, data in (("countries.json", first), ("transmitters.json", masts), ("websites.json", webs)):
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        print(f"{name}: {os.path.getsize(os.path.join(folder, name)) / 1e6:.1f}MB")
    shutil.copyfile(os.path.join(db.ROOT, "docs", "map.html"), os.path.join(folder, "index.html"))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    outlines(sys.argv[2]) if sys.argv[1] == "--outlines" else site(sys.argv[1], sys.argv[2])
