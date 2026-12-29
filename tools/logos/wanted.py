#!/usr/bin/env python3
"""The stations without a logo, or with a small one, those with the largest likely audience first: <cache>/work/wanted.csv.

  python -I wanted.py [--small 128]

National networks first, by the people their transmitters reach. Then stations: every town's people are shared out among the
stations heard there, so a small town's only station can stand before the fortieth of a large city.
"""
import argparse
import collections
import csv
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stations  # noqa: E402
import store  # noqa: E402
import text  # noqa: E402

TOWNS = os.path.join(os.path.dirname(store.path()), "apac", "geo", "cities5000.txt")  # GeoNames, CC BY 4.0


def towns():
    at, named = collections.defaultdict(list), {}
    with open(TOWNS, encoding="utf-8") as f:
        for line in f:
            c = line.rstrip("\n").split("\t")
            t = (int(c[0]), float(c[4]), float(c[5]), int(c[14] or 0), c[8])
            at[int(t[1]), int(t[2])].append(t)
            for n in {c[1], c[2]}:
                k = c[8], text.same(n)
                if k not in named or named[k][3] < t[3]:
                    named[k] = t
    return at, named


def number(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def reach(kw):
    return 60 if kw >= 10 else 40 if kw >= 1 else 20 if kw >= 0.1 else 10


def heard():
    """station -> its towns {id: people}"""
    at, named = towns()
    out = collections.defaultdict(dict)
    for cc in stations.load():
        folder = os.path.join(stations.ROOT, "data", cc.lower())
        for kind in ("fm", "am"):
            for r in stations.rows(folder, kind):
                if r.get("until"):
                    continue
                la, lo, kw = number(r.get("lat")), number(r.get("lon")), number(r.get("erp_kw") or r.get("kw"))
                if la is None or lo is None:
                    t = named.get((cc, text.same(r.get("site", "").split(" - ")[0].split("/")[0])))
                    if not t:
                        continue
                    la, lo = t[1], t[2]
                far = reach(1 if kw is None else kw)
                for y in range(int(la) - 1, int(la) + 2):
                    for x in range(int(lo) - 1, int(lo) + 2):
                        for i, tla, tlo, people, land in at.get((y, x), ()):
                            if land == cc and people and math.hypot((tla - la) * 111, (tlo - lo) * 111 * math.cos(math.radians(la))) <= far:
                                out[r["station"]][i] = people
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--small", type=int, default=128)
    a = a.parse_args()
    lists, towns_of = stations.load(), heard()
    side = {h: 9999 if e == "svg" else max(w, t) for h, w, t, e in store.rows("SELECT hash, width, height, ext FROM master")}
    with open(store.path("logos.csv"), encoding="utf-8", newline="") as f:
        have = {r["station"]: side[r["hash"]] for r in csv.DictReader(f) if r["rank"] == "1"}
    with open(store.path("blocked.csv"), encoding="utf-8", newline="") as f:
        blocked = {r["station"] for r in csv.DictReader(f)}
    members = collections.defaultdict(list)
    for v in lists.values():
        for s in v:
            if s["network"]:
                members[s["network"]].append(s["id"])
    count = collections.Counter(t for v in towns_of.values() for t in v)
    rows = []
    for cc, v in lists.items():
        for s in v:
            i = s["id"]
            best = max([have.get(i, 0), have.get(s["network"], 0)] + [have.get(m, 0) for m in members[i]])
            if best >= a.small:
                continue
            all_ = dict(towns_of.get(i, {}))
            for m in members[i]:
                all_.update(towns_of.get(m, {}))
            net = s["kind"] == "network" or len(members[i]) > 2 or len(s["fm"]) > 15 or bool(s["national"] and s["fm"])
            people = sum(all_.values())
            share = people if net else sum(p / count[t] for t, p in all_.items())
            f = next((text.mhz(k) for _, _, k in s["fm"] if k), str(s["am"][0]) + "kHz" if s["am"] else "")
            rows.append((0 if net else 1, -share, i, s["name"], "|".join(s["names"][:3]), cc, f, s["city"], s["owner"], s["website"] or "",
                         "small %d" % best if best else "blocked" if i in blocked else "none", int(people)))
    rows.sort()
    with open(store.path("work", "wanted.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("station name names country freq city owner website why people network".split())
        w.writerows(r[2:] + (1 - r[0],) for r in rows)
    print("%d stations, %d of them networks" % (len(rows), sum(r[0] == 0 for r in rows)))


if __name__ == "__main__":
    main()
