"""Shared by the importers of DAB services: finds the station a programme already has, writes dab.csv, ensembles.csv and dabtx.csv of one country.

A programme is a dict: name, its service rows (sid, eid, label, short_label, conf, src, url) and, when our station has another name, `like`.
Labels as they are sent come from people's scans (data/_sources/onair-channels.yaml, CC0): they are a second source of the label only, never of an id."""
import collections
import csv
import datetime
import os

from common import CACHE, db
from euwest_lib import source

ONAIR = os.path.join(os.path.dirname(CACHE), "dab", "onair")
TODAY = datetime.date.today().isoformat()
START = {5: 174928, 6: 181936, 7: 188928, 8: 195936, 9: 202928, 10: 209936, 11: 216928, 12: 223936}
BLOCKS = {v + 1712 * k: f"{n}{x}" for n, v in START.items() for k, x in enumerate("ABCD")} | {
    230784 + 1712 * k: f"13{x}" for k, x in enumerate("ABCDEF")}
SCANS = "onair-channels"


def scans(cc):
    """[(ensemble's label, block, city, {labels})] of the scans. Some scans carry services over from the block before: take the shortest one."""
    path = os.path.join(ONAIR, cc.upper() + ".csv")
    if not os.path.exists(path):
        return []
    source(SCANS, "OnAir channels: what users of a scanner app received, by city", "adswill/OnAir-channels and its contributors", "https://github.com/adswill/OnAir-channels",
           "observation", datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat(), licence="CC0-1.0",
           terms="Creative Commons Zero v1.0 Universal for the channel data, stated in the repository. Only the labels of ensembles and services as received")
    with open(path, encoding="utf-8", newline="") as f:
        return [(r["network"], BLOCKS.get(round(float(r["freq_mhz"]) * 1000), ""), r["city"], set(filter(None, r["services"].split("|")))) for r in csv.DictReader(f)]


def write(cc, ecc, own, programmes, ensembles, dabtx=(), lang="", yaml=None):
    """[own]: the sources this importer writes. [ensembles], [dabtx]: rows as in the files. New stations are printed: look at them."""
    old = {s["id"]: s for s in db.read(cc, "stations")}
    also = db.other_names(cc)
    by_name = collections.defaultdict(set)
    for i, s in old.items():
        if not s["replaced_by"]:
            for n in [s["name"], *also.get(i, [])]:
                by_name[db.plain_name(n)].add(i)
    taken = set(old) | set(db.read_ids(cc))
    stations, rows, fresh = {}, {}, []
    for p in programmes:
        found = by_name.get(db.plain_name(p.get("like") or p["name"]), set())
        if p.get("like") and p["like"] in old:
            found = {p["like"]}
        if len(found) > 1:
            found = {i for i in found if not old[i]["until"]} or found
        if len(found) > 1:
            found = {i for i in found if old[i]["kind"] == "network"} or found
        assert len(found) <= 1, (p["name"], [(i, old[i]["name"]) for i in found])
        assert not p.get("like") or found, ("not here:", p["like"])
        first = p["rows"][0]
        if found:
            i = found.pop()
            if old[i]["src"] in own:
                stations[i] = dict(old[i], until="")
            elif old[i]["until"]:
                print("closed in our data, but on the air here:", i, old[i]["name"])
        else:
            i = db.new_id(cc, taken)
            fresh.append(p["name"])
            stations[i] = dict(id=i, kind="station", name=p["name"], lang=p.get("lang") or lang, website=p.get("website", ""), owner=p.get("owner", ""),
                               conf=str(max(int(r["conf"]) for r in p["rows"])), src=first["src"], seen=TODAY)
            by_name[db.plain_name(p["name"])].add(i)
        for r in p["rows"]:
            row = dict(station=i, sid=r["sid"], ecc=r.get("ecc") or ecc, eid=r.get("eid", ""), label=r.get("label", ""), short_label=r.get("short_label", ""), conf=str(r["conf"]), src=r["src"], seen=TODAY)
            told = {k: list(v) for k, v in (r.get("origin") or {}).items()}
            if r.get("label") and r.get("label_src"):
                told["label"] = [(r["label_src"], "1", TODAY, "")]
            row["origin"] = told
            rows.setdefault((i, row["sid"], row["ecc"], row["eid"]), row)
    new = dict(stations=list(stations.values()), dab=list(rows.values()), ensembles=[dict(e, ecc=e.get("ecc") or ecc, seen=TODAY) for e in ensembles])
    if dabtx:
        new["dabtx"] = [dict(t, ecc=ecc, seen=TODAY) for t in dabtx]
    # A surer source of the same service takes the row over; at its next run the other importer gives way.
    weaker = [r for r in db.read(cc, "dab") if r["src"] not in own and (r["station"], r["sid"], r["ecc"], r["eid"]) in rows
              and rows[r["station"], r["sid"], r["ecc"], r["eid"]]["conf"] > r["conf"]]
    for r in weaker:
        mine = rows[r["station"], r["sid"], r["ecc"], r["eid"]]
        if r["label"] and not mine["label"]:
            mine["label"], mine["origin"]["label"] = r["label"], [(r["src"], r["conf"], r["seen"], "")]
    if weaker:
        db.write(cc, "dab", [r for r in db.read(cc, "dab") if r not in weaker])
    print(cc, db.save(cc, new, own, TODAY), len(fresh), "new stations:", "; ".join(fresh))
    values = {**db.read_flat(os.path.join(db.ROOT, "data", cc, "country.yaml")), **(yaml or {})}
    db.write_country(cc, dict(values, dab_level="some") if values["dab_level"] == "none" else values)
