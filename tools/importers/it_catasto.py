"""Italy: the regions' registers of transmitting sites that hand on AGCOM's national register of frequencies, with station, frequency and position.

    python tools/importers/it_catasto.py [--dry]        after it_build.py

Calabria (ARPACAL, cercal.arpacal.it): <cache>/gaps/it/cal.json, [[state, kind, sources, holder, "STATION - place", town, province, technology, MHz, W, lat, lon, height, origin]].
AGCOM's own site refuses programs (docs/leads/it.md): a page a person saves from there goes through the same function, place().

A frequency we have for the station in the province without a place gets the place, and keeps its id, PI and PS; the others are added. Nothing is closed:
the register has old names and transmitters that may be off."""
import collections
import json
import os
import re
import sys
import unicodedata

from apac_common import distance_km
from euwest_lib import plain, source

import stationdb as db

SEEN = "2026-12-29"
CACHE = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps", "it")
RAI = {"MF01": "Rai Radio 1", "MF02": "Rai Radio 2", "MF03": "Rai Radio 3", "MFPM": "Rai GR Parlamento", "MFSA": "Rai Isoradio"}
# The register's name -> ours
SAME = {"RTL 102.500 HIT RADIO": "RTL 102.5", "RADIO LATTE E MIELE": "LatteMiele", "RDS": "RDS 100% Grandi Successi", "RADIO R101": "R101", "RADIO STUDIO 105": "Radio 105", "RADIO 105 STEREO": "Radio 105",
        "RADIO ITALIA SOLO MUSICA ITALIANA": "Radio Italia", "RADIO RADICALE ORGANO LISTA MARCO PANNELLA": "Radio Radicale", "RADIO 24 IL SOLE 24 ORE": "Radio 24", "RADIO CRT NETWORK": "Radio CRT",
        "RADIO MATER SUD": "Radio Mater", "RADIO MATER ISOLE": "Radio Mater", "RADIO ZETA L'ITALIANA 1": "Radio Zeta", "COMETA RADIO SRL": "Cometa Radio", "BALLA BALLA": "Radio Balla Balla",
        "RADIO MARE CALABRIA EX RADIO VIBO VALENTIA": "Radio Mare Calabria", "TELERADIO BRUZIA (GIÀ STUDIO DELTA RADIO LUNA)": "Teleradio Bruzia", "TELERADIO COSENZA (GIÀ RADIO LUNA G.S.)": "Teleradio Cosenza",
        "RIPETITORE MAGIC MUSIC RADIO": "Magic Music Radio", "NEW GENERATION-SPORTIVA": "New Generation Sportiva", "NEW GENERATION -SPORTIVA": "New Generation Sportiva", "RADIO MAGHERITA": "Radio Margherita",
        "RADIO SPERANZA SG SAN GIUSEPPE": "Radio Speranza San Giuseppe", "RADIO EVANGELO ISOLA": "Radio Evangelo", "RADIO EVANGELO MELITO": "Radio Evangelo", "RADIO EVANGELO PALMI": "Radio Evangelo"}
NATIONAL = {*RAI.values(), "RTL 102.5"}
SMALL = {"di", "e", "del", "della", "dello", "la", "il", "lo", "in", "ed", "da", "dei", "delle"}


def title(t):
    words = re.sub(r"\s+", " ", t).strip().split(" ")
    return " ".join(w if re.search(r"\d", w) or w != w.upper() else w.lower() if i and w.lower() in SMALL else w if len(w) <= 3 and not re.search("[AEIOU]", w) else re.sub(r"(^|['’-])(\w)", lambda m: m[1] + m[2].upper(), w.lower()) for i, w in enumerate(words))


def bare(name):
    n = unicodedata.normalize("NFKD", name.lower())
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\bin ?blu\b", "", n))


def firm(holder):
    """The licence holder, unless it names a person: "RADIO ONE DI ROSSI MARIO E C." loses its second half."""
    h = title(re.sub(r"\s+(DI|di)\s+[A-ZÀ-Ý' ]+(&|E|e)\s*C\b.*$", "", holder).strip(" -"))
    return "" if db.is_person(h) else h[:120]


def calabria():
    """[(holder, station, site, town, province, kHz, lat, lon)]"""
    out = []
    with open(os.path.join(CACHE, "cal.json"), encoding="utf-8") as f:
        for state, _, _, holder, text, town, pv, tech, mhz, _, lat, lon, *_ in json.load(f):
            if state != "Attivo" or not tech.startswith("Radio FM"):
                continue
            name, dash, site = text.partition(" - ")
            out.append((holder, RAI.get(name.strip(), name.strip()) if dash else "", site or text, town, pv, round(float(mhz.replace(",", ".")) * 1000), float(lat.replace(",", ".")), float(lon.replace(",", "."))))
    return out


def place(entries, src, dry=False):
    count, fm, stations, names = collections.Counter(), db.read("it", "fm"), db.read("it", "stations"), db.read("it", "names")
    box = {r["code"] for r in db.read("it", "regions")}
    active = {r["id"]: r for r in stations if not r["until"]}
    rows, known = collections.defaultdict(list), collections.defaultdict(set)
    for r in fm:
        if not r["until"] and r["station"] in active:
            rows[r["station"]].append(r)
    for i, r in active.items():
        known[bare(r["name"])].add(i)
    for r in names:
        if r["station"] in active:
            known[bare(r["name"])].add(r["station"])
    taken = {r["id"] for r in stations} | set(db.read_ids("it"))
    fresh, used, unnamed = {}, set(), collections.Counter()

    beside = {r["code"]: {r["code"], *r["neighbours"].split()} for r in db.read("it", "regions")}

    def reach(i, lat, lon, code):
        """A network, or a station of this province, one that touches it, or with a transmitter within 150km: the register's namesake elsewhere is another station."""
        return active[i]["name"] in NATIONAL or len(rows[i]) >= 20 or any(
            distance_km(lat, lon, float(r["lat"]), float(r["lon"])) < 150 if r["lat"] else beside[code] & set(r["region"].split()) for r in rows[i])

    for holder, name, site, town, pv, khz, lat, lon in entries:
        code = "IT-" + pv
        if not name or code not in box or not 87500 <= khz <= 108000:
            count["no station's name" if not name else "province or frequency"] += 1
            unnamed[site if not name else (pv, khz)] += 1
            continue
        if khz % 50 or db.outside(code, lat, lon) > 0.3:
            count["off the raster or the province"] += 1
            continue
        name = SAME.get(name.upper(), name)
        mine = [i for i in known.get(bare(name), ()) if reach(i, lat, lon, code)] or [i for i in fresh.get(bare(name), ())]
        if mine:
            i = max(mine, key=lambda i: len(rows[i]))
        else:
            i = db.new_id("it", taken)
            taken.add(i)
            fresh.setdefault(bare(name), []).append(i)
            active[i] = {**{k: "" for k in db.schema("stations")["x-columns"]}, **dict(id=i, kind="station", name=title(name)[:80], lang="it", languages="it", owner=firm(holder), conf="3", src=src, seen=SEEN)}
            stations.append(active[i])
            count["new stations"] += 1
        la, lo = f"{lat:.2f}", f"{lon:.2f}"
        same = [r for r in rows[i] if r["freq_khz"] == str(khz)]
        if any(r["lat"] and distance_km(lat, lon, float(r["lat"]), float(r["lon"])) < 3 for r in same):
            count["there with its place"] += 1
            continue
        cells = dict(region=code, site=title(town)[:80], site_kind="tx", lat=la, lon=lo)
        old = next((r for r in same if id(r) not in used and code in r["region"].split() and (not r["lat"] or r["site_kind"] == "town" and distance_km(lat, lon, float(r["lat"]), float(r["lon"])) < 40)), None)
        if old:
            origin = {f: [(old["src"], old["conf"], old["seen"], "")] for f in ("pi", "ps") if old[f]}
            old.update(cells, conf="3", src=src, seen=SEEN)
            if origin:
                old["origin"] = origin
            used.add(id(old))
            count["given its place"] += 1
            continue
        r = {**{k: "" for k in db.schema("fm")["x-columns"]}, **cells, "station": i, "freq_khz": str(khz), "conf": "3", "src": src, "seen": SEEN}
        used.add(id(r))
        rows[i].append(r)
        fm.append(r)
        count["added"] += 1
    print(dict(count), "\n  without a station's name:", dict(unnamed.most_common(12)))
    print("  new:", sorted(active[i]["name"] for x in fresh.values() for i in x))
    if not dry:
        db.write("it", "stations", stations)
        db.write("it", "fm", fm)


def main(dry=False):
    source("it-arpacal-cercal", "Portale Catasto Elettromagnetico Regione Calabria: impianti di radiodiffusione", "ARPA Calabria", "https://cercal.arpacal.it/pub/radio.php", "regulator", SEEN,
           terms="Public register, open without a login; each entry names AGCOM as its origin. Station, holder that is a body, town, frequency and position taken as facts. The site's notes: \"rilasciati sotto licenza Creative Commons (Attribuzione - Non commerciale - Condividi allo stesso modo)\", citing Arpacal and http://www.arpacal.it/", licence="non-commercial", attribution="Fonte: Arpacal, http://www.arpacal.it/, CC BY-NC-SA; dati AGCOM")
    place(calabria(), "it-arpacal-cercal", dry)


if __name__ == "__main__":
    main("--dry" in sys.argv)
