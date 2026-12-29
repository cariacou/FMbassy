#!/usr/bin/env python3
"""Where FM transmitters stand that a list names only by their town or mountain -> lat, lon and site_kind in data/<cc>/fm.csv.

    python tools/importers/fm_places.py fr kr     (after the country's own importers; a second run changes nothing)

fr: the town by GeoNames; ANFR's open register of radio sites (<cache>/anfr/data.zip, no frequencies) says which of several towns of one name has FM transmitters, and
    where: when all of them near the town stand together, that is the transmitter's place (tx), else the centre of the town (town).
kr: the mountain or town by GeoNames, the one nearest to the districts where the spectrum agency (apac/kr/radio.csv) lists that frequency.
A name that several places have, and nothing decides between them, stays without a position."""
import collections
import csv
import io
import json
import math
import os
import re
import sys
import unicodedata
import zipfile

from common import CACHE, db

NAMES = os.path.join(CACHE, "gn", "raw")  # the country files of download.geonames.org
GEONAMES = "geonames"


def km(a, b):
    la1, lo1, la2, lo2 = (math.radians(x) for x in (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(h)))


def middle(points):
    return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)


def spread(points):
    c = middle(points)
    return max(km(c, p) for p in points)


def geonames(cc, classes, skip=("PPLH", "PPLQ", "PPLW", "PPLX")):
    """plain name -> {(lat, lon, population, admin4, name, class, admin1)}, by the main name and all others."""
    out = collections.defaultdict(set)
    with zipfile.ZipFile(os.path.join(NAMES, cc + ".zip")) as z:
        for line in io.TextIOWrapper(z.open(cc + ".txt"), encoding="utf-8"):
            x = line.rstrip("\n").split("\t")
            if len(x) > 14 and x[6] in classes and x[7] not in skip:
                for n in {x[1]} | set(x[3].split(",")):
                    if n:
                        out[db.plain_name(n)].add((float(x[4]), float(x[5]), int(x[14] or 0), x[13], x[1], x[6], x[10]))
    return out


# ---- France ----

def anfr():
    """[(lat, lon, INSEE code)] of every site with an FM transmitter, each once."""
    kept = os.path.join(CACHE, "anfr", "sites.json")
    if not os.path.exists(kept):
        with zipfile.ZipFile(os.path.join(CACHE, "anfr", "data.zip")) as z:
            def rows(name):
                return csv.DictReader(io.TextIOWrapper(z.open(name), encoding="latin1", newline=""), delimiter=";")
            fm = {r["STA_NM_ANFR"] for r in rows("SUP_EMETTEUR.txt") if r["EMR_LB_SYSTEME"] == "FM"}

            def degrees(r, what, minus):
                v = [float((r[f"COR_NB_{k}_{what}"] or "0").replace(",", ".")) for k in ("DG", "MN", "SC")]
                return round((v[0] + v[1] / 60 + v[2] / 3600) * (-1 if r["COR_CD_NS_LAT" if what == "LAT" else "COR_CD_EW_LON"] == minus else 1), 4)
            sites = sorted({(degrees(r, "LAT", "S"), degrees(r, "LON", "W"), r["COM_CD_INSEE"]) for r in rows("SUP_SUPPORT.txt") if r["STA_NM_ANFR"] in fm})
        with open(kept, "w", encoding="utf-8") as f:
            json.dump(sites, f)
    with open(kept, encoding="utf-8") as f:
        return [tuple(s) for s in json.load(f)]


def france():
    """site name -> (lat, lon, kind, source)"""
    towns, sites = geonames("FR", "P"), anfr()
    cells = collections.defaultdict(list)
    for s in sites:
        cells[int(s[0] * 5), int(s[1] * 5)].append(s)

    def near(p, reach):
        y, x = int(p[0] * 5), int(p[1] * 5)
        return [s for i in (-1, 0, 1) for j in (-2, -1, 0, 1, 2) for s in cells.get((y + i, x + j), ()) if km(p, s) <= reach]

    def town(name, others=(), beside=None):
        """The one place this name can mean. [beside]: only near this point."""
        found = [t for t in towns.get(db.plain_name(name), ()) if beside is None or km(t, beside) < 40]
        found = [t for t in found if db.plain_name(t[4]) == db.plain_name(name)] or found  # its name, before a former or another spelling
        some = []
        for t in sorted(found, key=lambda t: -t[2]):  # GeoNames may have a town twice
            if all(km(k, t) >= 3 for k in some):
                some.append(t)
        best = [t for t in some if near(t, 12)] or some[:1] * bool(some and (len(some) == 1 or some[0][2] >= 5000))
        if len(best) > 1 and best[0][2] < 8 * max(best[1][2], 1):
            close = [t for t in best if others and min(km(t, o) for o in others) < 60]  # the station's other transmitters
            best = close if len(close) == 1 else []
        return best[0] if best else None

    def stands(t):
        around = [s for s in sites if s[2] == t[3]] or near(t, 12)
        if around and spread(around) <= 1.5 and spread(near(t, 12) or around) <= 3:
            return (*middle(around), "tx", "fr-anfr-sites")
        return t[0], t[1], "town", GEONAMES

    def find(site, others=()):
        name = re.sub(r'^"|"$|\s+\d$', "", site.strip())
        whole = town(name, others)
        if whole:
            return stands(whole)
        if towns.get(db.plain_name(name)):
            return None  # several of this name: a part of it would be a guess
        for part in re.split(r"\s+-\s+|\s*/\s*|,\s*", name):
            if part != name and (t := town(part, others)):
                return stands(t)
        # "Orléans-Traînou": a city and the village where its mast is; "Florac-Trois-Rivières": a commune with a new, longer name.
        words = re.split(r"[-\s]+", name)
        for n in range(len(words) - 1, 0, -1):
            if len(" ".join(words[:n])) < 4:
                break
            first = town(" ".join(words[:n]), others) or town("-".join(words[:n]), others)
            if first:
                last = town("-".join(words[n:]), (), first)
                return stands(last if last and near(last, 5) and km(first, last) > 3 else first)
        return None
    return find


# ---- Korea ----

PROVINCES = dict(zip("01 03 05 06 10 11 12 13 14 15 16 17 18 19 20 21 22".split(), "49 45 43 42 26 11 28 41 47 27 46 44 29 30 48 31 50".split()))  # GeoNames' number: ISO's


def korea():
    on_site = collections.defaultdict(set)
    for r in db.read("kr", "fm"):
        if r["site"] and not r["until"]:
            on_site[r["site"], tuple(r["region"].split())].add(int(r["freq_khz"]))
    places = geonames("KR", "TP")
    cities = collections.defaultdict(set)  # cities, counties and districts by their Korean names, without -si, -gun, -gu
    for n, found in geonames("KR", "A").items():
        for t in found:
            if re.search(r"-(si|gun|gu)$", t[4]):
                cities[re.sub(r"(?<=..)[시군구]$", "", unicodedata.normalize("NFC", n))].add(t)
    with open(os.path.join(os.path.dirname(CACHE), "apac", "kr", "radio.csv"), encoding="cp949", newline="") as f:
        heard = collections.defaultdict(list)
        for r in csv.DictReader(f):
            if r["서비스"] == "FM":
                heard[round(int(r["방송주파수"]) / 1000)].append((float(r["위도"]), float(r["경도"])))

    def there(t, regions):
        return not regions or "KR-" + PROVINCES.get(t[6], "") in regions

    def one(found, others):
        """The only one, or the one the station's other transmitters are near to."""
        if (len(found) == 1 or found and spread(found) < 5) and (not others or min(km(found[0], o) for o in others) <= 80):
            return found[0]
        if len(found) > 1 and others:
            found = sorted(found, key=lambda t: min(km(t, o) for o in others))
            a, b = (min(km(t, o) for o in others) for t in found[:2])
            if a <= 60 and b > 2 * max(a, 20):
                return found[0]
        return None

    def find(site, khz, regions, inside, others, name):
        """[inside](point, regions): does the point lie in one of them? [others]: the station's other transmitters, None before they are
        known; [name]: the station's, which tells the town where the
        list has no site (community stations: 성남FM)."""
        if not site and others is not None:
            start = next((cities[name[:n]] for n in range(5, 1, -1) if name[:n] in cities), ())
            t = one([t for t in start if there(t, regions)], others)
            return (t[0], t[1], "town", GEONAMES) if t else None
        found = [t for t in places.get(db.plain_name(site), ()) if there(t, regions)]
        city = [t for t in cities.get(site, ()) if there(t, regions)]
        if len(city) == 1 and not any(t[5] == "T" for t in found):  # a town's own name, before what the agency's districts suggest
            return city[0][0], city[0][1], "town", GEONAMES
        at = nearest(site, khz, regions, inside)
        if at or others is None or not site:
            return at
        t = one(city, others) or one(found, others)
        return (t[0], t[1], "tx" if t[5] == "T" else "town", GEONAMES) if t else None

    def nearest(site, khz, regions, inside):
        districts = [p for p in heard.get(khz, ()) if inside(p, regions)]
        found = [t for t in places.get(db.plain_name(site), ()) if there(t, regions)]
        if found and districts:
            found = sorted(found, key=lambda t: min(km(t, d) for d in districts))
            if min(km(found[0], d) for d in districts) <= 40 and (len(found) == 1 or min(km(found[1], d) for d in districts) > 2 * min(km(found[0], d) for d in districts) or km(found[0], found[1]) < 5):
                return found[0][0], found[0][1], "tx" if found[0][5] == "T" else "town", GEONAMES
        elif len(found) == 1 or found and spread(found) < 5:
            return found[0][0], found[0][1], "tx" if found[0][5] == "T" else "town", GEONAMES
        # A mountain GeoNames lacks, with several stations on it: where most of their frequencies are listed.
        if len(together := on_site.get((site, tuple(regions)), ())) >= 3:
            count = collections.Counter(p for f in together for p in {p for p in heard.get(f, ()) if inside(p, regions)})
            most = [p for p, n in count.items() if n >= 0.6 * len(together) and n >= 3]
            if most and spread(most) <= 25:
                return (*middle(most), "town", "kr-kca")
        return None
    return find


def main(countries):
    for cc in countries:
        rows, count = db.read(cc, "fm"), collections.Counter()
        lines = collections.defaultdict(lambda: collections.defaultdict(list))
        for o in db.read(cc, "origins"):
            if o["table"] == "fm":
                lines[o["station"], o["key"]][o["field"]].append((o["src"], o["conf"], o["seen"], o["url"]))
        day = max(s["fetched"] for i, s in db.sources().items() if i in (GEONAMES, "fr-anfr-sites", "kr-kca"))
        names = {s["id"]: s["name"] for s in db.read(cc, "stations")}
        find = {"fr": france, "kr": korea}[cc]()
        sure = collections.defaultdict(list)
        for again in (False, True):
            for r in rows:
                if r["lat"] or r["until"] or not (r["site"] or cc == "kr"):
                    continue
                if cc == "kr":
                    at = find(r["site"], int(r["freq_khz"]), r["region"].split(), lambda p, regions: any(not db.outside(x, p[0], p[1]) for x in regions) or not regions, sure[r["station"]] if again else None, names[r["station"]])
                else:
                    at = find(r["site"], sure[r["station"]] if again else ())
                if not at:
                    count["no place, or several"] += again
                    continue
                key = (r["station"], db.origin_key("fm", r))
                r.update(lat=f"{at[0]:.2f}", lon=f"{at[1]:.2f}", site_kind=at[2])
                r["origin"] = {**lines.get(key, {}), "lat": [(at[3], "3" if at[2] == "tx" and at[3] != GEONAMES else "2", day, "")]}
                sure[r["station"]].append(at)
                count[f"{at[2]}, {at[3]}"] += 1
        if cc == "kr":  # one name in one province is one place: where the rows disagree, none is believed
            groups = collections.defaultdict(list)
            for r in rows:
                if r["lat"] and r["site"] and not r["until"]:
                    groups[r["site"], r["region"].split(" ")[0]].append(r)
            for same in groups.values():
                if spread([(float(r["lat"]), float(r["lon"])) for r in same]) > 8:
                    count["taken back"] += len(same)
                    for r in same:
                        r.update(lat="", lon="", site_kind="", origin={k: v for k, v in lines.get((r["station"], db.origin_key("fm", r)), {}).items() if k != "lat"})
        db.write(cc, "fm", rows)
        print(cc, dict(count))


if __name__ == "__main__":
    main(sys.argv[1:])
