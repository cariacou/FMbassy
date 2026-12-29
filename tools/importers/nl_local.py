"""Netherlands: regional, local and smaller private stations (nl_sites.txt) with the positions and power of the antenna register,
and the transmitters of the public DAB ensemble."""
import collections
import csv
import json
import os
import re

from euwest_lib import cached, plain, source

SEEN = "2026-12-28"
HERE = os.path.dirname(os.path.abspath(__file__))
PLACES = {"Hoogezand": "GR", "'s-Hertogenbosch": "NB", "'s-Gravenhage": "ZH", "Den Haag": "ZH", "Aa en Hunze": "DR", "Bergen (L)": "LI", "Bergen (NH)": "NH", "Borger-Odoorn": "DR", "Capelle aan den IJssel": "ZH",
          "De Fryske Marren": "FR", "Dijk en Waard": "NH", "Hengelo (O)": "OV", "Nuenen, Gerwen en Nederwetten": "NB", "Oude IJsselstreek": "GE", "Stadskanaal": "GR", "Veendam": "GR", "West Betuwe": "GE",
          "Deventer": "OV", "Amersfoort": "UT", "Apeldoorn": "GE", "Breda": "NB", "Cuijk": "NB", "Ede": "GE", "Etten-Leur": "NB", "Vught": "NB", "Oss": "NB", "Weert": "LI", "Roermond": "LI",
          "Winschoten": "GR", "Ter Apel": "GR", "Zuidwolde (Drenthe)": "DR", "Ruurlo": "GE", "Tjerkgaast": "FR", "Hoogersmilde": "DR", "Appingedam": "GR"}


def byhand(name):
    return csv.DictReader(open(os.path.join(os.path.dirname(cached()), "byhand", "nl", name), encoding="utf-8-sig"))


def wgs(x, y):
    """The Dutch grid (RD) as latitude and longitude; good to some metres."""
    p, q = (x - 155000) / 1e5, (y - 463000) / 1e5
    lat = 52.15517440 + (3235.65389 * q - 32.58297 * p**2 - 0.2475 * q**2 - 0.84978 * p**2 * q - 0.0655 * q**3) / 3600
    lon = 5.38720621 + (5260.52916 * p + 105.94684 * p * q + 2.45656 * p * q**2 - 0.81885 * p**3 + 0.05594 * p * q**3 - 0.05607 * p**3 * q) / 3600
    return f"{lat:.2f}", f"{lon:.2f}"


def degrees(s):
    m = re.fullmatch(r"(\d+)([NE])(\d+) ([\d.]+)", s.strip())
    return f"{int(m[1]) + int(m[3]) / 60 + float(m[4]) / 3600:.2f}"


def antennas():
    out = collections.defaultdict(list)
    for r in byhand("nl_fm.csv"):
        lat, lon = wgs(float(r["rd_x"]), float(r["rd_y"]))
        kw = 10 ** (float(r["power_dbw"].replace(",", ".")) / 10) / 1000 if r["power_dbw"] else 0
        out[round(float(r["frequency_mhz"].replace(",", ".")) * 1000)].append((r["municipality"], kw, {"site_kind": "tx", "lat": lat, "lon": lon, "erp_kw": f"{kw:.4f}".rstrip("0").rstrip(".") if kw >= 0.0001 else ""}))
    return out


def local(b):
    """Stations of nl_sites.txt. An antenna's place is taken where the register has the frequency in the same municipality, or only once in the country."""
    reg, ant = json.load(open(cached("dl", "nl_reg.json"), encoding="utf-8"))["prov"], antennas()
    sites = source("nl-station-sites", "The stations' own web sites, NL (one address per station, in its website field)", "the stations", "https://www.cvdm.nl/registers/", "broadcaster", SEEN,
                   terms="The station's name and frequency read as facts from its own site; each local frequency is also in the antenna register for that municipality")
    wiki = source("nl-wikipedia-nl", "Articles on Dutch local and regional broadcasters", "Dutch Wikipedia contributors", "https://nl.wikipedia.org/wiki/Lijst_van_lokale_omroepen_in_Nederland", "open-data", SEEN,
                  licence="CC-BY-SA-4.0", terms="CC BY-SA 4.0; frequencies read as facts, each compared with the antenna register")
    source("nl-rdi-antennes", "Antenneregister, FM antennas", "Rijksinspectie Digitale Infrastructuur", "https://antenneregister.nl/", "regulator", SEEN, obtained="hand",
           terms="The register's map service states no fees and no access constraints; positions and power only, no station names in it")
    n = placed = 0
    for line in open(os.path.join(HERE, "nl_sites.txt"), encoding="utf-8"):
        if line[0] == "#":
            continue
        name, url, kind, rows, prov = (line.rstrip("\n").split("\t") + [""])[:5]
        src, conf = (sites, 3) if kind == "S" else (wiki, 2)
        key = b.station(name, src, conf, SEEN, website=url if kind == "S" else "")
        for r in rows.split("|"):
            f, place = r.split(" ", 1)
            here = [a for a in ant.get(int(f), []) if plain(a[0]) == plain({"Den Haag": "'s-Gravenhage"}.get(place, place))]
            if not here and len({a[0] for a in ant.get(int(f), [])}) == 1:
                here = ant[int(f)]
            best = max(here, key=lambda a: a[1])[2] if here else {}
            p = prov or PLACES.get(place) or reg.get(place) or ""
            b.fm(key, "", int(f), src, conf, SEEN, site=place, region="NL-" + p if p else "", **best)
            n += 1
            placed += bool(best)
            if not p:
                print("nl: no province for", place)
    print("nl local", n, "rows", placed, "with a position")
    for name, url, khz, place, kw in AM:
        b.am(b.station(name, sites, 3, SEEN, website=url), khz, sites, 3, SEEN, site=place, kw_day=kw)


# Low power medium wave: the frequency on the station's own site, the place in the regulator's list of low power licences.
AM = [("Radio de Vliegende Hollander", "https://www.radiodevliegendehollander.nl/", 1467, "Meppel", "0.05"), ("ZUIDKAMP radio", "https://zuidkamp.com/", 1134, "Onna", "0.05"),
      ("Golden Oldies Radio", "https://goldenoldies.radio", 1566, "", ""), ("Vahon FM", "https://vahonfm.nl/", 1566, "", ""), ("Radio 1224", "https://www.radio1224.nl/", 1224, "", "")]


def dabtx():
    """Block 12C is the public ensemble 8001 all over the country."""
    src = source("nl-rdi-dab", "Overzicht DAB+ en DVB-T2 zenders", "Rijksinspectie Digitale Infrastructuur", "https://www.rdi.nl/documenten/2024/08/13/overzicht-dab-en-dvb-t2-zenders", "regulator", SEEN,
                 licence="CC0-1.0", obtained="hand", terms="rdi.nl is under CC0 except texts marked otherwise")
    return [dict(ecc="E3", eid="8001", block="12C", site=r["site"].strip().title(), site_kind="tx", lat=degrees(r["latitude"]), lon=degrees(r["longitude"]), erp_kw=r["erp_kw"].replace(",", ".").rstrip("0").rstrip("."), conf="3", src=src, seen=SEEN)
            for r in byhand("nl_dab.csv") if r["dab_channel"] == "12C"]
