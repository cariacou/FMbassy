"""Spain: positions, the town councils' stations, and private stations that say their own frequency; all against the ministry's licence lists (<cache>/byhand/es/es_fm.csv).

    python tools/importers/es_fm.py [--dry]        after euwest_codes.py es

1. A row with a town gets the middle of it (site_kind=town): the ministry's licences give the position of 1,500 municipalities, GeoNames that of the larger ones.
2. A row without a town whose frequency only one private licence in its region (or, without a region, in Spain) has: that licence's town, position and power.
3. A licence of a town council is a station of its own. The list has no names: it is called "Emisora municipal de" and the town, until somebody knows better.
4. A name in Radio-Browser that holds its frequency, where one private licence in reach has that frequency: 2 (a visitor names it, the ministry licenses it)."""
import collections
import re
import sys

import es_pages
from apac_common import distance_km
from es_licences import licences, src
from euwest_lib import plain, source
from world2_lib import freqs, rb_all, town, towns

import stationdb as db

SEEN = "2026-12-29"
MINE = "es-mtdfp-fm-licencias"
SKIP = re.compile(r"\b(cadena ser|los ?40|cadena 100|cope|rac ?105|rac1|top 100|\d0s)\b", re.I)

TIDY = {"Todo el deporte en Radio MARCA Elche": "Radio Marca Elche", "Radio Moscatel Axarquía - España": "Radio Moscatel", "INOLVIDABLE FM": "Inolvidable FM", "Beautiful FM Marbella / Malaga-Migas": "Beautiful FM",
        "Radio Balear Palma de Mallorca": "Radio Balear", "Ushuaia Radio Madrid": "Ushuaia Radio"}


def key(t):
    """"L'Alcúdia (Valencia)" and "ALCUDIA" alike: the words of a town without articles."""
    t = re.sub(r"\(.*?\)|/.*", " ", t)
    return "".join(plain(w) for w in re.split(r"[^\w]+", t) if plain(w) and plain(w) not in ("de", "del", "la", "las", "los", "el", "l", "les", "els", "y", "i", "d", "s", "san", "santa", "sant", "o", "a", "os", "as"))


def spelled(name, region, at):
    """The town as GeoNames writes it, when it lies there; else the list's capitals made small."""
    t = next((x for x in towns("es") if key(x[0]) == key(name) and at and distance_km(*at, x[2], x[3]) < 15), None)
    return t[0] if t else es_pages.nice(name)


def main(dry=False):
    count, lic = collections.Counter(), licences()
    stations, fm = db.read("es", "stations"), db.read("es", "fm")
    active = {r["id"]: r for r in stations if not r["until"]}
    rows = [r for r in fm if not r["until"] and r["station"] in active]
    where = {}
    for x in (x for v in lic.values() for x in v):
        if x["place"].get("lat"):
            where.setdefault((x["region"], key(x["town"])), (float(x["place"]["lat"]), float(x["place"]["lon"])))
    big = collections.defaultdict(list)
    for t in towns("es"):
        for n in {t[0], *t[1]}:
            big[key(n)].append((t[2], t[3], t[4]))

    def middle(site, region):
        for code in region.split() or [""]:
            at = where.get((code, key(site)))
            if at:
                return at
            for la, lo, _ in sorted(big.get(key(site), ()), key=lambda t: -t[2]):
                if code and db.outside(code, la, lo) < 0.05:
                    return la, lo
        return None

    taken_lic = set()
    private = {k: [x for x in v if x["service"] == "local"] for k, v in lic.items()}
    for r in rows:
        if not r["freq_khz"]:
            continue
        k = int(r["freq_khz"])
        if not r["site"]:
            here = [x for x in private.get(k, ()) if not r["region"] or x["region"] in r["region"].split()]
            if len(here) == 1 and here[0]["place"].get("lat"):
                x = here[0]
                at = (float(x["place"]["lat"]), float(x["place"]["lon"]))
                r.update({a: v for a, v in x["place"].items() if v and not r[a]}, site=spelled(x["town"], x["region"], at), region=x["region"])
                r["origin"] = {c: [(MINE, "2", SEEN, "")] for c in ("site", "region", "lat", "erp_kw") if r[c]}
                count["placed by the only licence"] += 1
        elif not r["lat"]:
            at = middle(r["site"], r["region"])
            if at:
                r.update(site_kind="town", lat=f"{at[0]:.2f}", lon=f"{at[1]:.2f}")
                count["given the town's position"] += 1
        for x in lic.get(k, ()):
            if r["site"] and x["region"] in r["region"].split() and (key(x["town"]) == key(r["site"]) or r["lat"] and x["place"].get("lat") and distance_km(float(r["lat"]), float(r["lon"]), float(x["place"]["lat"]), float(x["place"]["lon"])) < 8):
                taken_lic.add(id(x))
    known = {}
    for r in rows:
        if r["src"] == MINE or active[r["station"]]["src"] in (MINE, "es-radio-browser"):
            known[active[r["station"]]["name"], r["freq_khz"]] = r["station"]
    taken = {r["id"] for r in stations} | set(db.read_ids("es"))
    have = {(r["station"], r["freq_khz"], r["site"]) for r in rows}

    def add(name, x, at, conf, source_, web=""):
        i = known.get((name, str(x["khz"])))
        if not i:
            i = db.new_id("es", taken)
            taken.add(i)
            known[name, str(x["khz"])] = i
            ca = x["region"] in ("ES-CT", "ES-IB")
            stations.append({**{c: "" for c in db.schema("stations")["x-columns"]}, **dict(id=i, kind="station", name=name[:80], lang="ca" if ca and conf == "3" else "es", languages="es", website=web, conf=conf, src=source_, seen=SEEN)})
        site = spelled(x["town"], x["region"], at)
        if (i, str(x["khz"]), site) in have:
            return False
        have.add((i, str(x["khz"]), site))
        fm.append({**{c: "" for c in db.schema("fm")["x-columns"]}, **dict(station=i, freq_khz=str(x["khz"]), region=x["region"], site=site, conf=conf, src=MINE, seen=SEEN), **{a: v for a, v in x["place"].items() if v}})
        return True

    # Names that say their frequency
    for s in rb_all()["es"]:
        if SKIP.search(s["name"]) or s.get("lat") in (None, "") and len(s["name"]) < 4:
            continue
        for band, k in freqs(s["name"], "fm")[:3]:
            here = [x for v in (lic.get(k, ()),) for x in v if x["service"] in ("local", "municipal") and id(x) not in taken_lic and x["place"].get("lat")]
            at = (float(s["lat"]), float(s["lon"])) if s.get("lat") else None
            fit = [x for x in here if at and distance_km(*at, float(x["place"]["lat"]), float(x["place"]["lon"])) < 40 or len(key(x["town"])) > 3 and key(x["town"]) in key(s["name"])]
            if len(fit) != 1:
                count["Radio-Browser, no single licence"] += 1
                continue
            x = fit[0]
            name = re.sub(r"\s*[-–|(]?\s*\b\d{2,3}[.,]?\d{0,2}\s*(FM|MHz)?\b\)?", " ", s["name"], flags=re.I)
            name = re.sub(r"\s+", " ", re.sub(r"\bFM\s*$", "FM", name)).strip(" -–|()/")
            if len(re.sub(r"\W|radio|fm", "", name, flags=re.I)) < 2:
                name = s["name"].strip()
            name = TIDY.get(name, name)
            taken_lic.add(id(x))
            count["named by Radio-Browser"] += add(name, x, (float(x["place"]["lat"]), float(x["place"]["lon"])), "2", "es-radio-browser", "")
    # The councils' stations
    for v in lic.values():
        for x in v:
            if x["service"] != "municipal" or id(x) in taken_lic or not x["place"].get("lat") or not 87500 <= x["khz"] <= 108000 or x["khz"] % 100:
                continue
            at = (float(x["place"]["lat"]), float(x["place"]["lon"]))
            name = spelled(x["town"], x["region"], at)
            count["council's station"] += add(("Emissora municipal de " if x["region"] in ("ES-CT", "ES-IB") else "Emisora municipal de ") + name, x, at, "3", MINE)
    print(dict(count))
    print("rows that count:", sum(1 for r in fm if not r["until"] and r["conf"] != "1" and r["freq_khz"]), "without a position:", sum(1 for r in fm if not r["until"] and not r["lat"]))
    if not dry:
        src()
        source("es-radio-browser", "Station names that hold their frequency", "Radio-Browser", "https://backups.radio-browser.info/", "open-data", SEEN, licence="LicenseRef-public-domain",
               terms="The database is in the public domain; only a name whose frequency the ministry licenses there", attribution="radio-browser.info")
        db.write("es", "stations", stations)
        db.write("es", "fm", fm)


if __name__ == "__main__":
    main("--dry" in sys.argv)
