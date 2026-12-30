#!/usr/bin/env python3
"""What a person decided about names, closed stations and doubles after looking -> data/<cc>/

    python tools/importers/station_names.py [--dry] [cc ...]        after every import; without a country: all that the table names

data/_tables/name_decisions.csv has one decision a line, with the page that proves it (`url`):
  name    the station is called `name`. It goes into names.csv as the brand with src station-names (or the source the line names, one under an open licence
          where it has the very same name); the build puts it in the place of the regulator's name, which stays in stations.csv. Other brands give way: `old` says
          what they are: former (it was once called so, until `until`), other (another spelling, kept for searches) or false (never a name: a slogan, another
          station's). Empty: other.
  site    its website in stations.csv is the one in `name`, or none when that is empty: the list names another station's or the holder's. (Others: website_decisions.txt)
  noname  what names.csv calls its brand is none, and no other is known.
  close   off the air since `until`.
  merge   the same programme as the station whose id stands in `name`: transmitters, names, facts and links go there.
  move    only the rows with the code `code` (PI, service id, or kHz with or without a place) are the programme of the station in `name`.
  place   its transmitter on `code` ("95500 Mirano") stands at `name`: "45.49,12.11 IT-VE", the region and a better name of the site ("49.60,14.67 - Votice-Mezivrata")
          being optional; "none" where nobody can tell which town of that name is meant.
  network the station belongs to the network whose id stands in `name` (a row with kind=network, or a brand's main station): same owner, the network's own
          list, or a name only that network has. It shows the network's logo where it has none of its own.
  off     the transmitters on `code` kHz, or only the one at a place ("1062 下呂"), are off the air since `until`.
Done twice it changes nothing more."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import stationdb as db  # noqa: E402

SRC = "station-names"
ACTIONS, OLD = ("merge", "move", "name", "noname", "site", "place", "network", "off", "close"), ("", "former", "other", "false")
KINDS = ("fm", "am", "dab", "hd", "drm")


def decisions(root=None):
    out = {}
    for r in db.table("name_decisions", root or db.REPO):
        out.setdefault(r["station"][:2], []).append(r)
    return out


def problems(rows):
    """What is wrong with the table itself."""
    seen, merged = set(), {r["station"] for r in rows if r["action"] == "merge"}
    for r in rows:
        at = f"{r['station']} {r['action']} {r['code']}".strip()
        if r["action"] not in ACTIONS or r["old"] not in OLD:
            yield f"{at}: no such action or old"
        if at in seen:
            yield f"{at}: twice"
        seen.add(at)
        if not (r["url"] or r["note"]) or r["conf"] not in ("2", "3") or not r["seen"] or r["conf"] == "2" and r["action"] == "name" and not r["src2"]:
            yield f"{at}: needs url or note, seen, and conf 3 or 2, which needs src2"
        if r["action"] != "site" and (r["action"] in ("name", "merge", "move", "place", "network")) != bool(r["name"]) or r["action"] in ("close", "off") and not r["until"] or (r["action"] in ("move", "off", "place")) != bool(r["code"]):
            yield f"{at}: name, until or code is missing, or one too many"
        if r["action"] in ("merge", "move") and r["name"] in merged:
            yield f"{at}: into {r['name']}, which is merged itself"


def there(b, code):
    """Is the transmitter on the frequency, and at the place, of `code`?"""
    khz, _, site = code.partition(" ")
    return b.get("freq_khz") == khz and site in b["site"]


def lay(data, rows):
    """Changes [data] (kind -> rows) as the lines say. -> the kinds that changed"""
    before = {k: [dict(r) for r in v] for k, v in data.items()}
    stations, names = {s["id"]: s for s in data["stations"]}, data["names"]
    closing = {r["station"] for r in rows if r["action"] == "close"}

    def alias(i, kind, name, lang, d, src, until="", conf=""):
        shown = {stations[i]["name"]} | {n["name"] for n in names if n["station"] == i and n["kind"] != "short"}
        if name not in shown and (kind == "former" or db.plain_name(name) not in {db.plain_name(x) for x in shown}):
            names.append(dict(station=i, kind=kind, lang=lang, name=name, until=until, conf=conf or d["conf"], src=src, src2="", seen=d["seen"]))

    def give(i, to, d, some=lambda b: True):
        """The transmitters of [i] go to [to]: one it has already, a closed one and a code without a frequency beside rows with one are dropped."""
        target = stations.get(to)
        if target and target["until"] and not target["replaced_by"] and to not in closing:
            target["until"] = ""  # an import closed it, which had not given it these transmitters
        if not target or target["until"] or target["replaced_by"]:
            raise SystemExit(f"{i} goes into {to}, which is none or closed")
        for k in KINDS:
            def key(b):
                return (b["freq_khz"], b["pi"], b["site"] or b["lat"]) if k == "fm" else (b["sid"], b["eid"]) if k == "dab" else (b["freq_khz"], b.get("site"))
            there = [b for b in data[k] if b["station"] == to and not b["until"]]
            have, bare = {key(b) for b in there}, {b["pi"] for b in there if k == "fm" and b["freq_khz"]}
            on = {(b["freq_khz"], b["pi"]) for b in there} if k == "fm" else set()
            for b in [b for b in data[k] if b["station"] == i and some(b)]:
                if not b["until"]:  # closed by an import that did not know of the move
                    data[k][:] = [x for x in data[k] if not (x["station"] == to and x["until"] and key(x) == key(b))]
                if key(b) in have or b["until"] or k == "fm" and (not b["freq_khz"] and b["pi"] in bare or not b["site"] and not b["lat"] and (b["freq_khz"], b["pi"]) in on):
                    data[k].remove(b)
                else:
                    b["station"] = to
                    have.add(key(b))
            data[k][:] = {tuple(r.items()): r for r in data[k]}.values()  # a merge of two branches may have left a row twice

    for d in sorted(rows, key=lambda r: ACTIONS.index(r["action"])):
        i, s = d["station"], stations.get(d["station"])
        if not s:
            raise SystemExit(f"{i} of name_decisions.csv is no station")
        old = [n for n in names if n["station"] == i and n["kind"] == "brand"]
        if d["action"] in ("name", "noname"):
            words = db.plain_name(d["name"])
            names[:] = [n for n in names if not (n["station"] == i and (n in old or n["name"] == d["name"] or n["kind"] == "short" and db.plain_name(n["name"]) not in words))]
            if d["action"] == "name" and d["name"] != s["name"]:
                names.append(dict(station=i, kind="brand", lang=next((x for x in (s["lang"], *(n["lang"] for n in old)) if x != "zxx"), ""), name=d["name"], until="", conf=d["conf"], src=d["src"] or SRC, src2=d["src2"], seen=d["seen"]))
            for n in old if d["old"] != "false" else ():
                alias(i, d["old"] or "other", n["name"], n["lang"], d, n["src"], d["until"] if d["old"] == "former" else "", "1" if n["conf"] == "2" else n["conf"])
        elif d["action"] == "place":
            at, region, site = (*d["name"].split(" ", 2), "", "")[:3]
            lat, lon = ("", "") if at == "none" else at.split(",")
            for b in [b for b in data["fm"] if b["station"] == i and there(b, d["code"])]:
                b.update(lat=lat, lon=lon, site_kind=lat and (b["site_kind"] or "town"), region="" if at == "none" else b["region"] if region in ("", "-") else region, site=site or b["site"])
        elif d["action"] == "network":
            s["network"] = d["name"]
        elif d["action"] == "site":
            s["website"] = d["name"]
        elif d["action"] == "close":
            for r in [s] + [b for k in KINDS for b in data[k] if b["station"] == i]:
                r["until"] = r["until"] or d["until"]
        elif d["action"] == "move":
            give(i, d["name"], d, lambda b: d["code"] in (b.get("pi"), b.get("sid")) or there(b, d["code"]))
        elif d["action"] == "off":
            for b in [b for k in ("fm", "am") for b in data[k] if b["station"] == i and there(b, d["code"])]:
                b["until"] = b["until"] or d["until"]
        else:
            to = d["name"]
            give(i, to, d)
            s.update(until=s["until"] or d["seen"], replaced_by=to)
            for x in stations.values():
                if x["replaced_by"] == i:
                    x["replaced_by"] = to
                if x["network"] == i:
                    x["network"] = to if x["id"] != to else ""
            for n in [n for n in names if n["station"] == i]:
                names.remove(n)
                if n["kind"] != "short":
                    alias(to, "other" if n["kind"] == "brand" else n["kind"], n["name"], n["lang"], d, n["src"], n["until"], "1" if n["conf"] == "2" else n["conf"])
            if s["kind"] != "relay":  # its name is only a call sign
                alias(to, "other", s["name"], s["lang"], d, s["src"], conf=s["conf"])
            told = {f["conf"] for f in data["facts"] if f["station"] == to}
            linked = {(r["kind"], r["url"]) for r in data["links"] if r["station"] == to}
            data["links"][:] = [r for r in data["links"] if not (r["station"] == i and (r["kind"], r["url"]) in linked)]
            for f in data["facts"] + data["links"]:
                if f["station"] == i and f.get("conf") not in told:
                    f["station"] = to
    order = lambda rows: sorted(tuple(r.items()) for r in rows)
    return {k for k in data if order(data[k]) != order(before[k])}


def main(args):
    every, dry = decisions(), "--dry" in args
    for p in problems([r for rows in every.values() for r in rows]):
        raise SystemExit("name_decisions.csv: " + p)
    for cc in [a for a in args if not a.startswith("-")] or sorted(every):
        data = {k: [dict(r) for r in db.read(cc, k)] for k in ("stations", "names", "facts", "links", *KINDS)}
        told = {k: db.told(cc, k) for k in ("fm", "am", "dab") if data[k]}
        sources = [(b, k, b["station"], db.origin_key(k, b), told[k](b)) for k in told for b in data[k]]
        changed = lay(data, every.get(cc, []))
        for b, k, station, key, lines in sources:  # what origins.csv says of a transmitter goes with it to another station
            if lines and (b["station"], db.origin_key(k, b)) != (station, key):
                b["origin"] = lines
        for kind in sorted(changed) if not dry else ():
            if data[kind] or db.files(cc, kind):
                db.write(cc, kind, data[kind])
        print(cc, len(every.get(cc, [])), "lines,", "changed: " + " ".join(sorted(changed)) if changed else "nothing to change")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
