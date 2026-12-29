"""Rows of confidence 1 that somebody hears: a receiver's PI names the station, its frequency and the alternative frequencies the station sends itself name the transmitters.

    python tools/importers/heard_fm.py it de es nl [--dry]        any number of times, the lists grow

Reads <cache>/gaps/heard/<cc>.csv (freq_khz, pi, alternative_freqs, a rounded place; made by the importer of the open receivers). A row of the station on one of these frequencies within
250km of the reception goes from 1 to 2: a list and the air agree. No row is added, and nothing about the receiver is written down."""
import collections
import csv
import os
import sys

from apac_common import distance_km

import stationdb as db

HEARD = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps", "heard")


def main(cc, dry=False):
    path, count = os.path.join(HEARD, cc + ".csv"), collections.Counter()
    if not os.path.exists(path):
        return
    fm = db.read(cc, "fm")
    names = {r["id"]: r["name"] for r in db.read(cc, "stations") if not r["until"]}
    rows = [r for r in fm if not r["until"] and r["station"] in names and r["freq_khz"]]
    by_pi, by = collections.defaultdict(set), collections.defaultdict(list)
    for r in rows:
        by[r["station"], r["freq_khz"]].append(r)
        if r["pi"] and r["conf"] != "1":
            by_pi[r["pi"]].add(r["station"])
    anchors = {r["code"]: [tuple(map(float, a.split(","))) for a in r["anchors"].split()] for r in db.read(cc, "regions")}
    with open(path, encoding="utf-8", newline="") as f:
        for h in csv.DictReader(f):
            who = by_pi.get(h["pi"], ())
            if len(who) != 1 or not h["lat"]:
                count["code of no station or of several"] += 1
                continue
            here = float(h["lat"]), float(h["lon"])
            for k in {h["freq_khz"], *h["alternative_freqs"].split()}:
                for r in by[next(iter(who)), k]:
                    at = [(float(r["lat"]), float(r["lon"]))] if r["lat"] else [a for c in r["region"].split() for a in anchors.get(c, ())]
                    if r["conf"] == "1" and any(distance_km(*here, *a) < 250 for a in at):
                        r["conf"] = "2"
                        count["confirmed: " + names[r["station"]]] += 1
    print(cc, dict(count))
    if not dry:
        db.write(cc, "fm", fm)


if __name__ == "__main__":
    for cc in [a for a in sys.argv[1:] if len(a) == 2]:
        main(cc, "--dry" in sys.argv)
