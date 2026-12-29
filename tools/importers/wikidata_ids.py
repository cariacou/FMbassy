#!/usr/bin/env python3
"""The Wikidata item of a US station: the one whose FCC facility id (P1400) is the number of the station's own licence. The copy of Wikidata's station items is the
one of tools/website_leads.py. Two items for one number, or one item for two stations: none. Confidence 3: Wikidata itself says
which item has the regulator's number.  python tools/importers/wikidata_ids.py"""
import collections
import gzip
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logos"))
import stationdb as db  # noqa: E402
import website_leads  # noqa: E402

SRC = "wikidata-ids"


def items():
    """facility id -> its item, where there is only one."""
    of = collections.defaultdict(set)
    with gzip.open(website_leads.COPY, "rt", encoding="utf-8") as f:
        entries = json.load(f)
    for e in entries:
        for f in e["facility"]:
            of[f].add(e["q"])
    return {f: min(q) for f, q in of.items() if len(q) == 1}


def matched(stations, bearers, item):
    """station -> item: by the facility id of the transmitters that carry the station's own call sign, not of its relays."""
    def bare(call):
        return re.sub(r"-(FM|AM|LP)$", "", call or "")
    names = {s["id"]: bare(s["name"]) for s in stations if not s["until"]}
    found = collections.defaultdict(set)
    for b in bearers:
        if b["facility"] in item and names.get(b["station"]) and bare(b["callsign"]) == names[b["station"]] and not b["until"]:
            found[b["station"]].add(item[b["facility"]])
    stations_of = collections.Counter(q for qs in found.values() for q in qs)
    return {s: min(q) for s, q in found.items() if len(q) == 1 and stations_of[min(q)] == 1}


def main():
    found = matched(db.read("us", "stations"), db.read("us", "fm") + db.read("us", "am"), items())
    seen, rows, told, others = db.sources()[SRC]["fetched"], [], {}, collections.defaultdict(lambda: collections.defaultdict(list))
    for o in db.read("us", "origins"):
        if o["table"] == "facts" and o["key"] == "3" and not (o["field"] == "wikidata" and o["src"] == SRC):
            others[o["station"]][o["field"]].append((o["src"], o["conf"], o["seen"], o["url"]))
    mine = {(o["station"], o["key"]) for o in db.read("us", "origins") if o["table"] == "facts" and o["field"] == "wikidata" and o["src"] == SRC}
    for r in db.read("us", "facts"):
        if r["src"] == SRC:
            continue  # written below
        if (r["station"], r["conf"]) in mine:
            r["wikidata"] = ""
        if r["wikidata"]:
            told[r["station"]] = r["wikidata"]
        rows.append(r)
    sure = {r["station"]: r for r in rows if r["conf"] == "3"}  # there is one row for each confidence
    for s, q in found.items():
        if s in sure:
            sure[s].update(wikidata=q, origin={**others[s], "wikidata": [(SRC, "3", seen, "")]})
        else:
            rows.append(dict(station=s, wikidata=q, conf="3", src=SRC, seen=seen))
    part = {}  # a station's rows stay in the file it is in
    for kind in ("stations", "facts"):
        for path in db.files("us", kind):
            for r in db.read_csv(path)[1]:
                part[r.get("station") or r["id"]] = os.path.basename(path)[len(kind) + 1:-4]
    db.write("us", "facts", rows, lambda r: part[r["station"]])
    print(f"{len(found)} stations; Wikipedia names the same item for {sum(told.get(s) == q for s, q in found.items())}, another for {sum(s in told and told[s] != q for s, q in found.items())}")


if __name__ == "__main__":
    main()
