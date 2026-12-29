#!/usr/bin/env python3
"""Mexico: the CRT's (ex IFT) station table (datos.gob.mx, CC BY 4.0) placed at the town centres of GeoNames (CC BY 4.0).

    python tools/importers/mx_crt.py [stations.csv MX.txt admin1CodesASCII.txt]

The table has call sign, band, frequency, town, state and holder; no site and no power. The town is GeoNames' most populous
place of that name in that state; a station whose town is not found keeps its state (region) without coordinates."""
import collections
import csv
import io
import os
import re
import sys

import regions
from common import CACHE, Table, clean, coord, khz, km, number, plain, text_of, write_country, write_regions


def gazetteer(mx, admin1):
    code = {}
    wanted = {plain(n[0]): c for c, n in regions.names("MX").items()}
    for line in open(admin1, encoding="utf-8"):
        a, name, _ = line.split("\t")[:3]
        if a.startswith("MX."):
            code[a[3:]] = "MX-CMX" if a == "MX.09" else wanted[plain(name)]
    places = {}
    for line in open(mx, encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        if (f[6] != "P" and f[7] not in ("ADM2", "ADM3")) or f[10] not in code:
            continue
        population = int(f[14] or 0) + (f[6] == "P")
        for name in {f[1], f[2]} | set(f[3].split(",")):
            key = (code[f[10]], plain(name))
            if key[1] and (key not in places or population > places[key][0]):
                places[key] = (population, float(f[4]), float(f[5]))
    return places


def state(name):
    n = plain(name)
    if n in ("distritofederal", "mexicocity"):
        return "MX-CMX"
    names = {plain(v[0]): c for c, v in regions.names("MX").items()}
    return names.get(n) or next((c for x, c in names.items() if len(x) >= 6 and n.startswith(x)), None)


def main(stations, mx, admin1):
    places = gazetteer(mx, admin1)
    t = Table("mx", "mx-crt", "zxx")
    lost, rows = 0, []
    for r in csv.DictReader(io.StringIO(text_of(stations))):
        band = r["banda"].strip().upper()
        call = re.sub(r"-(FM|AM)$", "", clean(r["distintivo_adic"]).upper())
        f = khz(r["frecuencia"], 100) if band == "FM" else round(number(r["frecuencia"]) or 0)
        region = state(r["estado"])
        if not re.fullmatch(r"X[A-ZÑ0-9]{2,8}", call) or not f or not region or not (87500 <= f <= 108000 if band == "FM" else 530 <= f <= 1710):
            t.drop("no readable call sign, frequency or state")
            continue
        towns = [re.sub(r"\(.*?\)", "", r["poblacion"]).split(",")[0].strip()]
        while re.search(r"\s+de\s+(?!.*\s+de\s+)", towns[-1]):
            towns.append(re.split(r"\s+de\s+(?!.*\s+de\s+)", towns[-1])[0])
        at = next((places[(region, plain(x))] for x in towns if (region, plain(x)) in places), None)
        lost += at is None
        r["whole"] = clean(r["distintivo_adic"]).upper()
        rows.append((r, band, call, f, region, at, clean(r["folio_electronico"]).split("-")[0]))
    # A call sign can belong to two stations: two FM licences in different states, or more than 100km apart in one.
    licences = collections.defaultdict(dict)
    for r, band, call, f, region, at, folio in rows:
        if band == "FM":
            licences[call].setdefault(folio, []).append((region, at))

    def apart(a, b):
        if a[1] and b[1]:
            return km({"lat": a[1][1], "lon": a[1][2]}, {"lat": b[1][1], "lon": b[1][2]}) > 100
        return a[0] != b[0]
    twice = {c for c, x in licences.items() if any(all(apart(p, q) for p in x[a] for q in x[b]) for a in x for b in x if a < b)}
    for r, band, call, f, region, at, folio in rows:
        key = call
        if call in twice:  # its AM transmitter goes with the FM one of its state
            key = call, folio if folio in licences[call] else next((k for k, x in licences[call].items() if x[0][0] == region), folio)
        # The holder is left out where it is a private person (no company form in the name).
        holder = clean(r["concesionario"])
        company = re.search(r"\b(S\.? ?A\.?|A\. ?C\.?|S\. ?de|S\.? ?C\.?|Gobierno|Universidad|Instituto|Radio|Sistema|Comunidad|H\. Ayuntamiento|Municipio)", holder)
        t.station(key, call, owner=holder[:120] if company else "")
        t.bearer("fm" if band == "FM" else "am", key, freq_khz=f, callsign=r["whole"], facility=clean(r["folio_electronico"]).replace(" ", ""),
                 region=region, site=clean(r["poblacion"])[:80].strip(), **(dict(site_kind="town", lat=coord(at[1]), lon=coord(at[2])) if at else {}))
    t.save()
    print(f"  town not found: {lost}; call signs of two stations: {len(twice)}")
    write_regions("mx", regions.names("MX"), regions.borders("MX"))
    basis = "Every station of the CRT's table; places are town centres, no power"
    write_country("mx", code="MX", name="Mexico", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="100", am_step_khz="10",
                  fm_level="complete", fm_as_of=t.seen, fm_basis=basis, am_level="complete", am_as_of=t.seen, am_basis=basis, dab_level="n/a",
                  notes="Names are call signs. Coordinates are GeoNames town centres.")


if __name__ == "__main__":
    main(*(sys.argv[1:4] or [os.path.join(os.path.dirname(CACHE), "byhand", "mx", "01_infraestructura_estaciones_AM_FM_marzo.csv"), os.path.join(CACHE, "gn", "MX.txt"), os.path.join(CACHE, "gn_admin1.txt")]))
