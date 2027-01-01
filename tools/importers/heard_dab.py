"""Digital services as car radios received them, written down in heard_dab.txt: new rows, stations of their own, and rows of confidence 1 that the air confirms.

    python tools/importers/heard_dab.py [cc ...]        after the country's other importers; any number of times

The air proves that a service id is sent in an ensemble. Whose it is comes from a second source, named in the line and in origins.csv (confidence 2); where only the
label says it the row stays at 1. Nothing about the receivers is kept here: not where, when or how often."""
import collections
import datetime
import os
import sys

from euwest_lib import db, source

HERE = os.path.dirname(os.path.abspath(__file__))
TODAY = datetime.date.today().isoformat()
AIR = "dab-car-radios"
WORLDDAB = "dk-worlddab"
ECC = {"at": "E0", "cz": "E2", "de": "E0", "dk": "E1", "gb": "E1", "nl": "E3", "pl": "E2"}
FIELDS = {"station": "name parent website owner conf page kind", "service": "conf sid eids station label src2 url", "ensemble": "src eid label block area",
          "confirm": "sid eid station", "name": "station name src2 kind"}
YAML = {"dk": dict(
    dab_level="national", dab_as_of="2026-12-31",
    dab_basis="The ensembles of DR and the national commercial one (DK DAB1), and four regional ones, service by service as car radios received them; names compared with WorldDAB's list and the stations' own pages")}


def rows(path=os.path.join(HERE, "heard_dab.txt")):
    """-> country -> kind of line -> [dict]"""
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line[0] != "#" and line.strip():
                kind, cc, *cells = line.rstrip("\n").split("|")
                names = FIELDS[kind].split()
                assert len(cells) <= len(names), line
                out[cc][kind].append(dict(zip(names, cells + [""] * (len(names) - len(cells)))))
    return out


def sources(cc):
    source(AIR, "Digital stations received by car radios", "FMbassy", "https://github.com/cariacou/FMbassy", "observation", "2026-12-31", licence="CC0-1.0",
           terms="Our own observation, given to the public domain: service id, ensemble id, block and label as sent")
    if cc == "dk":
        source(WORLDDAB, "Denmark: multiplexes", "WorldDAB", "https://www.worlddab.org/why-dab-plus/countries/denmark/multiplexes", "observation", "2026-12-31",
               terms="No licence stated. Names, blocks and areas of the ensembles as facts; the page has no ids. No terms against reuse found (3 pages read, 2026-12-31). The list is some years old, so a row counts only where the air agrees")


def main(cc, lines):
    sources(cc)
    ecc, old = ECC[cc], db.read(cc, "stations")
    by_id, by_name = {s["id"]: s for s in old}, collections.defaultdict(list)
    for s in old:
        if not s["until"]:
            by_name[s["name"]].append(s["id"])
    taken, mine = set(by_id) | set(db.read_ids(cc)), {}

    def find(who):
        found = [who] if who in by_id else by_name[who]
        assert len(found) == 1, (cc, who, found)
        return found[0]
    for s in lines["station"]:
        if not by_name[s["name"]]:
            i = db.new_id(cc, taken)
            taken.add(i)
            by_name[s["name"]].append(i)
        i = find(s["name"])
        by_id.setdefault(i, {"src": AIR})
        if by_id[i]["src"] != AIR:
            continue
        origin = {}
        if s["page"] == "worlddab":
            origin["name"] = [(AIR, "2", TODAY, ""), (WORLDDAB, "2", TODAY, "")]
        elif s["page"]:
            origin["name"] = [(AIR, "2", TODAY, ""), ("own-websites", "3", TODAY, s["page"])]
        for k in ("website", "owner"):
            if s[k]:
                origin[k] = [("own-websites", "3", TODAY, s["website"] if k == "website" else "https://jfm.dk/om-jfm/" if s[k] == "JFM" else s["page"])]
        mine[i] = dict(id=i, kind=s["kind"] or "station", name=s["name"], lang="en" if s["name"].startswith("BBC ") else "da", network=find(s["parent"]) if s["parent"] else "",
                       website=s["website"], owner=s["owner"], conf=s["conf"], src=AIR, seen=TODAY, origin=origin)
    dab = []
    for r in lines["service"]:
        told = {"sid": [(AIR, r["conf"], TODAY, ""), (r["src2"], r["conf"], TODAY, r["url"])]} if r["src2"] else {}
        dab += [dict(station=find(r["station"]), sid=r["sid"], ecc=ecc, eid=e, label=r["label"], conf=r["conf"], src=AIR, seen=TODAY, origin=told) for e in r["eids"].split() or [""]]
    new = dict(stations=list(mine.values()), dab=dab, ensembles=[dict(e, ecc=ecc, seen=TODAY) for e in lines["ensemble"]])
    others = [r for r in db.read(cc, "names") if r["src"] != AIR]
    print(cc, db.save(cc, new, {AIR, WORLDDAB}, TODAY))
    if lines["name"]:
        db.write(cc, "names", others + [dict(station=find(n["station"]), kind=n["kind"] or "short", name=n["name"], conf="2" if n["src2"] else "1", src=AIR, src2=n["src2"], seen=TODAY) for n in lines["name"]])
    confirm(cc, lines["confirm"], find)
    if cc in YAML:
        db.write_country(cc, {**db.read_flat(os.path.join(db.ROOT, "data", cc, "country.yaml")), **YAML[cc]})


def confirm(cc, lines, find):
    """A row of one other source, and the air has the same: 2."""
    if not lines:
        return
    dab, stations = db.read(cc, "dab"), db.read(cc, "stations")
    told = db.told(cc, "dab")
    for c in lines:
        i = find(c["station"])
        for r in [r for r in dab if (r["station"], r["sid"], r["eid"]) == (i, c["sid"], c["eid"]) and r["conf"] == "1" and not r["until"]]:
            r["origin"] = {**told(r), "sid": [(r["src"], "1", r["seen"], ""), (AIR, "2", TODAY, "")]}
            r["conf"] = "2"
        for s in stations:  # a station that only this list knew
            if s["id"] == i and s["conf"] == "1" and s["src"] == next(r["src"] for r in dab if r["station"] == i and r["sid"] == c["sid"]):
                s["conf"] = "2"
    db.write(cc, "dab", dab)
    db.write(cc, "stations", stations)


if __name__ == "__main__":
    for country, its in rows().items():
        if country in sys.argv[1:] or not sys.argv[1:]:
            main(country, its)
