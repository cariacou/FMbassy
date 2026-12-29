"""Spain: the ministry's lists of private local and municipal FM licences (town, frequency, position, power; no station names).
place(): positions for rows we already have. local(): stations named by their own site, tied to the licence of their town."""
import collections
import csv
import os
import re

import es_pages
from euwest_lib import cached, cached_date, plain, source

LIST = os.path.join(os.path.dirname(cached()), "byhand", "es", "es_fm.csv")
CREDIT = "Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública"
REG = {"andalucia": "AN", "aragon": "AR", "asturiasprincipadode": "AS", "asturias": "AS", "balears": "IB", "balearsilles": "IB", "illesbalears": "IB", "ceutaciudadautonomade": "CE", "melillaciudadautonomade": "ML", "canarias": "CN", "cantabria": "CB", "castillalamancha": "CM", "castillayleon": "CL",
       "cataluna": "CT", "ceuta": "CE", "melilla": "ML", "extremadura": "EX", "galicia": "GA", "larioja": "RI", "riojala": "RI", "madrid": "MD", "madridcomunidadde": "MD", "murciaregionde": "MC", "murcia": "MC",
       "navarracomunidadforalde": "NC", "navarra": "NC", "paisvasco": "PV", "comunitatvalenciana": "VC"}


def src():
    return source("es-mtdfp-fm-licencias", "Estaciones de FM con licencia de ámbito local y de servicio público municipal", "Ministerio para la Transformación Digital y de la Función Pública",
                  "https://digital.gob.es/telecomunicaciones-infraestructuras-digitales/areas-interes/espectro-radioelectrico/servicio-radiodifusion-sonora-tv/estaciones-radiodifusion-fm", "regulator", "2026-12-28",
                  licence="LicenseRef-ES-MTDFP-reuse", obtained="hand", attribution=CREDIT, terms="Reuse allowed, also commercial, with the credit line and the date of the last update; no distortion, no suggested endorsement (nota legal of digital.gob.es)")


def angle(s):
    """005W3805 as degrees."""
    m = re.fullmatch(r"(\d+)([NSEW])(\d\d)(\d\d)", s.strip().upper())
    return (int(m[1]) + int(m[3]) / 60 + int(m[4]) / 3600) * (-1 if m[2] in "SW" else 1) if m else None


def kw(r):
    v = [float(m[1].replace(",", ".")) for k in ("erp_horizontal", "erp_vertical") if (m := re.match(r"([\d.,]+) *kW", r[k]))]
    return f"{max(v):.5f}".rstrip("0").rstrip(".") if v and max(v) > 0 else ""


def licences():
    """{kHz: [dict]} of all of them."""
    out = collections.defaultdict(list)
    for r in csv.DictReader(open(LIST, encoding="utf-8-sig")):
        if REG.get(plain(r["region"])):
            lat, lon = angle(r["latitude"]), angle(r["longitude"])
            here = {"site_kind": "tx", "lat": f"{lat:.2f}", "lon": f"{lon:.2f}"} if lat and lon is not None else {}
            f = round(float(r["frequency_mhz"].replace(",", ".")) * 1000)
            out[f].append({"town": r["municipality_or_town"] or r["station_name_as_listed"], "region": "ES-" + REG[plain(r["region"])], "service": r["service"], "khz": f, "place": {**here, "erp_kw": kw(r)}})
    return out


def words(t):
    """The words of a town that tell it apart; the list leaves out articles and shortens Sant and Santa."""
    return [plain(w) for w in re.split(r"[^\w]+", t) if len(w) > 3]


def place(b, lic):
    """Positions for rows that have a region: the licence there on that frequency, when its town is the row's."""
    n = 0
    for k, row in b._fm.items():
        if not row["region"] or not k[3] or row.get("lat"):
            continue
        here = [x for x in lic.get(k[2], []) if x["region"] == row["region"]]
        fit = [x for x in here if words(x["town"]) and all(w in plain(k[3]) for w in words(x["town"]))]
        if len(fit) == 1:
            row.update({a: v for a, v in fit[0]["place"].items() if v and not row.get(a)})
            n += bool(row.get("lat"))
    print("es positions for", n, "rows")


def local(b, lic):
    """es_sites.txt: stations read on their own site, each frequency with the licence of its town."""
    n = 0
    for line in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "es_sites.txt"), encoding="utf-8"):
        if line[0] == "#":
            continue
        name, url, rows = line.rstrip("\n").split("\t")
        key = b.station(name, es_sites(), 3, SEEN, website=url, lang=LANG.get(next(iter(rows.split()[1:])), "es"))
        for r in rows.split("|"):
            f, region, town = r.split(" ", 2)
            x = next(x for x in lic[int(f)] if x["town"] == town and x["region"] == region and x["service"] in ("local", "municipal"))
            b.fm(key, "", int(f), es_sites(), 3, SEEN, site=es_pages.nice(town), region=region, **x["place"])
            n += 1
    print("es stations from their own sites:", n, "rows")


SEEN = "2026-12-28"
LANG = {"ES-CT": "ca"}


def es_sites():
    return source("es-station-sites", "The stations' own web sites, ES (one address per station, in its website field)", "the stations", "https://digital.gob.es/", "broadcaster", "2026-12-28",
                  terms="The station's name and frequency read as facts from its own site; each frequency is also in the ministry's licence list for its town")
