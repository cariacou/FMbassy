"""Switzerland: private stations BAKOM's FM map does not have, from their own pages, and the programmes of Romandie Médias' multiplex.

    python tools/importers/europe.py ch && python tools/importers/ch_srg.py <ukw.html> && python tools/importers/ch_private.py

No page names a service id, so a station that is only on DAB+ stands in stations.csv with its area. The lists of SwissMediaCast,
digris and dabplus.ch ask for consent before any reuse and are not read (data/_tables/blocked.csv)."""
import os

import euwest_lib
import stationdb as db
from euwest_lib import Build, source

SEEN = "2026-12-28"
ZURICH = {"site": "Zürich", "region": "CH-ZH", "site_kind": "town", "lat": "47.37", "lon": "8.55"}
LANG = {"Global Sport": "fr", "Back2Noize Radio": "fr", "Ta Radio": "fr", "Magic Radio": "fr", "World Radio Switzerland": "en", "RadioSouvenir.com": "fr", "Radio Réveil": "fr", "Vertical Radio": "fr",
        "Radio Maria Suisse Romande": "fr", "Radio Bus": "fr", "RadioFr. Fresh": "fr"}
# On https://romandiemedias.ch/, without those that BAKOM's map has (RFJ, RJB, RTN, GRRIF, LFM, One FM, Chablais, Fribourg, Rhône, Rouge, Lac).
ROMANDIE = {"Radio Réveil": "", "Vertical Radio": "https://verticalradio.ch/", "Radio Maria Suisse Romande": "", "Radio Bus": "", "RadioFr. Fresh": ""}


def main():
    euwest_lib.ECC.setdefault("ch", "E1")
    b = Build("ch", "de")
    own = source("ch-station-sites", "The stations' own web sites, CH (one address per station, in its website field)", "the stations", "https://audio.20min.ch/", "broadcaster", SEEN,
                 terms="The station's name, frequencies and DAB+ area read as facts from its own site")
    rom = source("ch-romandie-medias", "Les radios (DAB+ multiplex F02, block 10B)", "Romandie Médias SA", "https://romandiemedias.ch/", "broadcaster", SEEN, terms="No terms of reuse found (looked 2026-12-28)")
    for line in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ch_private.txt"), encoding="utf-8"):
        if line[0] == "#":
            continue
        name, url, area, fm = line.rstrip("\n").split("\t")
        key = b.station(name, own, 3, SEEN, website=url, lang=LANG.get(name, "de"), area="" if area == "-" else area)
        for f in fm.split("|") if fm else []:
            b.fm(key, "", round(float(f.split()[0]) * 1000), own, 3, SEEN, **ZURICH)
    for name, url in ROMANDIE.items():
        b.station(name, rom, 3, SEEN, website=url, lang="fr", area="DAB+: Suisse romande, 10B (F02)")
    c = db.country("ch") if hasattr(db, "country") else read_country()
    c["notes"] = NOTES
    b.write(c)


NOTES = ("PI and power are from BAKOM's FM coordination file of December 2022, taken only where programme, frequency and place agree. Private DAB stations are here by name and area when their own site or "
         "Romandie Médias says so; no open list of their service ids. The lists of SwissMediaCast, digris and dabplus.ch ask for consent.")


def read_country():
    path = os.path.join(db.ROOT, "data", "ch", "country.yaml")
    return dict(line.rstrip("\n").split(": ", 1) for line in open(path, encoding="utf-8") if ": " in line)


if __name__ == "__main__":
    main()
