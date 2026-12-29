"""Stations read one by one: <cc>_sites.txt has the station, the page read, S (its own site) or W (its Wikipedia article: confidence 1,
one source that others may have copied) and its frequencies as `kHz region place`, region or place left out with a dash."""
import os

from euwest_lib import source

SEEN = "2026-12-28"
LANG = {"Raidió na Life": "ga"}


def build(b):
    cc, own, wiki, n = b.cc, None, None, 0
    for line in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), cc + "_sites.txt"), encoding="utf-8"):
        if line[0] == "#":
            continue
        name, url, kind, rows = line.rstrip("\n").split("\t")
        if kind == "S":
            src, conf = own or source(f"{cc}-station-sites", f"The stations' own web sites, {cc.upper()} (one address per station, in its website field)", "the stations", url, "broadcaster", SEEN,
                                      terms="The station's name and frequencies read as facts from its own site"), 3
            own = src
        else:
            src, conf = wiki or source(f"{cc}-wikipedia-stations", "Articles on single radio stations", "English Wikipedia contributors", url, "open-data", SEEN, licence="CC-BY-SA-4.0",
                                       terms="CC BY-SA 4.0; frequencies read as facts from the article's summary box"), 1
            wiki = src
        key = b.station(name, src, conf, SEEN, website=url if kind == "S" else "", lang=LANG.get(name, b.lang))
        for r in rows.split("|"):
            f, region, place = (r.split(" ", 2) + ["-", "-"])[:3]
            b.fm(key, "", int(f), src, conf, SEEN, site="" if place == "-" else place, region="" if region == "-" else f"{cc.upper()}-{region}")
            n += 1
    print(cc, "from station pages:", n, "rows")
