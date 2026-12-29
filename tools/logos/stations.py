"""The stations that need a logo: data/<cc>/stations.csv, their names, sites and codes."""
import csv
import glob
import os
import re

import text

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def blank(ident, country, name, kind="station"):
    return dict(id=ident, country=country, name=name, names=[], kind=kind, network=None, website=None, wikidata=None, calls=[],
                signs=[], facilities=[], fm=[], am=[], dab=[], city="", region="", owner="", links=[], national=False)


def rows(folder, kind):
    for f in sorted(glob.glob(os.path.join(folder, kind + ".csv")) + glob.glob(os.path.join(folder, kind + "-*.csv"))):
        with open(f, encoding="utf-8-sig", newline="") as a:
            for r in csv.DictReader(a):
                yield {k: (v or "").strip() for k, v in r.items() if k}


def eccs():
    out = {}
    with open(os.path.join(ROOT, "data", "_tables", "rds_countries.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.setdefault((r["nibble"].upper(), r["country"]), []).append(r["ecc"].upper())
    return out


def add(items, x):
    if x and x not in items:
        items.append(x)


def country(cc):
    """The stations of data/<cc>, open ones only."""
    folder = os.path.join(ROOT, "data", cc.lower())
    out = {}
    for r in rows(folder, "stations"):
        if r.get("until") or r.get("replaced_by") or r.get("kind") == "relay":
            continue
        s = blank(r["id"], cc.upper(), r["name"], r["kind"])
        s.update(website=r.get("website") or None, wikidata=r.get("wikidata") or None, network=r.get("network") or None,
                 owner=r.get("owner", ""))
        add(s["names"], r.get("name_latin"))
        out[r["id"]] = s
    for r in rows(folder, "names"):
        if r["station"] in out and r.get("kind") != "former" and not r.get("until"):
            add(out[r["station"]]["names"], r["name"])
    for r in rows(folder, "facts"):  # beside a regulator's row: the website
        s = out.get(r["station"])
        if s:
            for k in ("website", "wikidata", "owner"):
                s[k] = s[k] or r.get(k) or None if k != "owner" else s[k] or r.get(k, "")
    for r in rows(folder, "links"):
        if r["station"] in out:
            out[r["station"]]["links"].append((r["kind"], r["url"]))
    for r in rows(folder, "fm"):
        s = out.get(r["station"])
        if not s or r.get("until"):
            continue
        add(s["fm"], (r.get("pi", ""), r.get("ecc", ""), int(r["freq_khz"]) if r.get("freq_khz") else 0))
        add(s["calls"], re.sub(r"-(FM|AM|LP|LD|CA)\d*$", "", r.get("callsign", "")))
        add(s["facilities"], r.get("facility"))
        s["city"], s["region"] = s["city"] or r.get("site", ""), s["region"] or r.get("region", "")
        s["national"] |= not r.get("freq_khz")
    for r in rows(folder, "am"):
        s = out.get(r["station"])
        if not s or r.get("until"):
            continue
        add(s["am"], int(r["freq_khz"]) if r.get("freq_khz") else 0)
        add(s["calls"], re.sub(r"-(FM|AM|LP|LD|CA)\d*$", "", r.get("callsign", "")))
        add(s["facilities"], r.get("facility"))
        s["city"], s["region"] = s["city"] or r.get("site", ""), s["region"] or r.get("region", "")
    for r in rows(folder, "dab"):
        s = out.get(r["station"])
        if s and not r.get("until"):
            add(s["dab"], (r.get("sid", ""), r.get("ecc", ""), r.get("eid", "")))
            if r.get("label") and text.agree(r["label"], s["name"]):  # codes are reused: a label may be another station's
                add(s["names"], r["label"])
    return list(out.values())


def load(countries=None):
    """country -> its stations, every country with data."""
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "*", "stations*.csv"))):
        cc = os.path.basename(os.path.dirname(f)).upper()
        if cc not in out:
            out[cc] = country(cc)
    ecc = eccs()
    for cc, all_ in out.items():
        for s in all_:
            # `calls`: the names stations go by in North America; elsewhere a call sign is only a licence's label (`signs`).
            s["signs"] = s["calls"]
            s["calls"] = s["calls"] if cc in text.CALL_COUNTRIES else []
            s["fm"] = [(pi or (text.pi_of_call(s["calls"][0]) if cc == "US" and s["calls"] else "") or "",
                        e or (ecc.get((pi[:1], cc)) or [""])[0] if pi else e or ("A0" if cc == "US" else ""), khz) for pi, e, khz in s["fm"]]
            s["dab"] = [(sid, e or (ecc.get((sid[:1], cc)) or [""])[0], eid) for sid, e, eid in s["dab"]]
    return {c: v for c, v in out.items() if not countries or c in countries}


def spoken(s):
    """Every name of the station, its own first."""
    return [s["name"]] + s["names"]
