"""FM frequencies that a station prints on its own page and that nothing else here has, written down in own_frequencies.txt.

    python tools/importers/own_frequencies.py [cc ...]        after the country's other importers; any number of times

The station's own word: confidence 3. The town is the one the page names; a position comes later from geo_places.py. When another source gets the
station's frequency, that row stays and this one gives way (stationdb.save)."""
import collections
import os
import sys

from euwest_lib import db, source

HERE = os.path.dirname(os.path.abspath(__file__))


def rows(path=os.path.join(HERE, "own_frequencies.txt")):
    """-> country -> [row of fm.csv]"""
    out = collections.defaultdict(list)
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line[0] == "#" or not line.strip():
                continue
            station, page, seen, *where = line.rstrip("\n").split("|")
            cc = station[:2]
            for x in where:
                mhz, town = x.split(" ", 1)
                town, _, region = town.partition("@")
                src = cc + "-own-frequencies"
                out[cc].append(dict(station=station, freq_khz=str(round(float(mhz) * 1000)), site=town, region=f"{cc.upper()}-{region}" if region else "", conf="3", src=src, seen=seen,
                                    origin={"freq_khz": [(src, "3", seen, page)]}))
    return out


def main(cc, new):
    src = source(cc + "-own-frequencies", f"Frequencies on the stations' own pages, {cc.upper()}", "the stations", "https://github.com/cariacou/FMbassy", "broadcaster", max(r["seen"] for r in new),
                 terms="Station, frequency and town read as facts, one page at a time; the page of each is in origins.csv. No text or picture taken")
    live = {s["id"] for s in db.read(cc, "stations") if not s["until"] and not s["replaced_by"]}
    print(cc, db.save(cc, {"fm": [r for r in new if r["station"] in live]}, {src}, max(r["seen"] for r in new)))


if __name__ == "__main__":
    for cc, new in rows().items():
        if not sys.argv[1:] or cc in sys.argv[1:]:
            main(cc, new)
