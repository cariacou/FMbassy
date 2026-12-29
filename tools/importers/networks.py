#!/usr/bin/env python3
"""The parent (`network`) of local stations whose own regulator does not name it.

    python tools/importers/networks.py gb ca        after the importer of the country, which clears the cells

Reads networks.txt beside this file, one line per station: station | parent | the station's name when it was read | source | page. A line
"network | id | name | language | source" makes a parent that is no programme of its own (kind=network). A station that has gone, was closed or has another name now
is reported and gets no parent: a wrong parent gives a wrong answer for a shared code. Only `network` changes in rows of stations.csv that exist.
A station of a kind=network parent carries the parent's programme, so its listeners know it by that name: a row `brand` in names.csv, unless another
source of confidence 3 has one. Run twice: the same files."""
import os
import sys

from common import db


def rules(cc):
    parents, members = [], []
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "networks.txt"), encoding="utf-8") as f:
        for line in f:
            cells = [c.strip() for c in line.split("|")]
            if line.startswith("network ") and cells[1].startswith(cc + "-"):
                parents.append(dict(zip(("id", "name", "lang", "src"), cells[1:])))
            elif line.startswith(cc + "-"):
                members.append(dict(zip(("id", "network", "name", "src", "url"), cells)))
    out = db.blocked()  # a source taken out by tools/remove_source.py does not come back by this way
    return [p for p in parents if p["src"] not in out], [m for m in members if m["src"] not in out]


def brands(cc, told, own):
    """The broadcaster itself says it: confidence 3. [own]: the sources whose rows of `brand` are written here and nowhere else."""
    if not own:
        return
    names, second = [], {}
    for n in db.read(cc, "names"):
        if n["kind"] == "brand" and n["src"] in own:
            second[n["station"]] = n["src2"]  # written here before
        else:
            names.append(n)
    has = {n["station"] for n in names if n["kind"] == "brand" and n["conf"] == "3"}
    for i, (parent, src, day) in told.items():
        if i in has or src not in own:
            continue
        for n in [n for n in names if (n["station"], n["kind"], n["lang"], n["name"]) == (i, "brand", parent["lang"], parent["name"])]:
            second[i] = n["src"]  # a weaker source says the same: it becomes the second one
            names.remove(n)
        names.append(dict(station=i, kind="brand", lang=parent["lang"], name=parent["name"], conf="3", src=src, src2=second.get(i, ""), seen=day))
    db.write(cc, "names", names)


def main(cc):
    parents, members = rules(cc)
    rows = db.read(cc, "stations")
    by_id = {r["id"]: r for r in rows}
    seen = {s["id"]: s["fetched"] for s in db.sources().values()}
    for p in parents:
        if p["id"] not in by_id:
            by_id[p["id"]] = dict(p, kind="network", conf="3", seen=seen[p["src"]])
            rows.append(by_id[p["id"]])
    told, wrong = {}, 0
    for m in members:
        r, parent = by_id.get(m["id"]), by_id.get(m["network"])
        if not r or not parent or r.get("until") or parent.get("until") or parent.get("network") or r["name"] != m["name"]:
            print(cc, "left out:", m["id"], m["name"], "->", m["network"])
            wrong += 1
            continue
        r["network"] = m["network"]
        told[m["id"]] = m
    db.write(cc, "stations", rows)
    old = [o for o in db.read(cc, "origins") if not (o["table"] == "stations" and o["field"] == "network")]
    db.write(cc, "origins", old + [dict(table="stations", station=i, key="", field="network", src=m["src"], url=m["url"], conf="2", seen=seen[m["src"]]) for i, m in told.items()],
             lambda o: o["table"])
    brands(cc, {i: (by_id[m["network"]], m["src"], seen[m["src"]]) for i, m in told.items() if by_id[m["network"]]["kind"] == "network"}, {p["src"] for p in parents})
    print(cc, "with a parent:", len(told), "left out:", wrong)


if __name__ == "__main__":
    for country in sys.argv[1:]:
        main(country)
