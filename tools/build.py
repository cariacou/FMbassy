#!/usr/bin/env python3
"""Builds the packs apps read, from data/ and logos/.

    python tools/build.py [--out build] [--version 2026.12.1] [--countries us,ca] [--systems fm,dab] [--min-conf 2]
                          [--logos all|none|free-only] [--without-licence non-commercial,terms-forbid] [--country-packs] [--no-json]
                          [--earlier-pictures <folder with the logos-*.sqlite and the packs fmbassy-*-nologo.sqlite of the releases before>]

Every pack comes twice. The full one is a collection: each row names its source, and the table `source` that source's licence (open ones,
CC-BY-SA, none-stated, non-commercial, terms-forbid). The other one, fmbassy-open, holds only open sources and is CC BY 4.0 as a whole.
For commercial use of the full one: --without-licence non-commercial,terms-forbid builds it without those groups (any groups, comma separated).

Files (docs/CONTRACT.md): fmbassy-world.sqlite with the pictures, fmbassy-world-nologo.sqlite (and .gz) with only their hashes, json/<CC>.json,
fmbassy-world-128px.sqlite with small pictures, ATTRIBUTION.txt, each also for the open pack (fmbassy-open..., json/<CC>-open.json, ATTRIBUTION-open.txt); logos-<version>.sqlite with the pictures a device that followed
the releases before does not have; index.json. A pack of
one country, fmbassy-<CC>.sqlite, only with --country-packs. The same input gives the same bytes with the same SQLite version. Nothing here
needs a key: tools/sign.py signs index.json afterwards."""
import argparse
import collections
import concurrent.futures
import datetime
import glob
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import sys

import stationdb as db

SCHEMA = 1
APPLICATION_ID = 0x464D4259  # "FMBY"
AMERICAS = {"US", "CA", "MX"}  # there the PI is no key by itself: docs/CONTRACT.md, Lookup
LOGO_NOTICE = ("The logos are trademarks of their owners and are included only to identify the stations. No licence to them is given, and no "
               "affiliation or endorsement is implied. A station may ask for the removal of its logo.")

DDL = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE TABLE country(code TEXT PRIMARY KEY, name TEXT, fm_level TEXT, am_level TEXT, dab_level TEXT, as_of TEXT, fm_as_of TEXT, am_as_of TEXT,
  dab_as_of TEXT, rds TEXT, fm_low_khz INTEGER, fm_high_khz INTEGER, fm_step_khz INTEGER, am_step_khz INTEGER, notes TEXT) WITHOUT ROWID;
CREATE TABLE station(id TEXT PRIMARY KEY, kind TEXT, country TEXT, name TEXT, lang TEXT, name_latin TEXT, short TEXT, aka TEXT,
  callsign TEXT, network TEXT, regional INTEGER, website TEXT, wikidata TEXT, genre TEXT, languages TEXT, owner TEXT, logo TEXT, logo_dark TEXT,
  logo_inherited INTEGER, status TEXT, since TEXT, until TEXT, replaced_by TEXT, conf INTEGER, source TEXT) WITHOUT ROWID;
CREATE TABLE name(station TEXT, kind TEXT, lang TEXT, name TEXT, until TEXT, conf INTEGER, source TEXT);
CREATE TABLE link(station TEXT, kind TEXT, url TEXT, format TEXT, PRIMARY KEY(station, kind, url)) WITHOUT ROWID;
CREATE TABLE bearer(id INTEGER PRIMARY KEY, station TEXT, system TEXT, country TEXT, ecc TEXT, code TEXT, scope TEXT, freq_khz INTEGER,
  callsign TEXT, facility TEXT, text TEXT, text_short TEXT, site TEXT, lat REAL, lon REAL, site_kind TEXT, kw REAL, kw_night REAL, reach_km INTEGER,
  key_class TEXT, conf INTEGER, since TEXT, until TEXT, source TEXT);
CREATE TABLE bearer_region(bearer INTEGER, region TEXT, PRIMARY KEY(region, bearer)) WITHOUT ROWID;
CREATE TABLE region(code TEXT PRIMARY KEY, country TEXT, name TEXT, name_latin TEXT) WITHOUT ROWID;
CREATE TABLE region_neighbour(region TEXT, other TEXT, PRIMARY KEY(region, other)) WITHOUT ROWID;
CREATE TABLE region_anchor(region TEXT, lat REAL, lon REAL, PRIMARY KEY(region, lat, lon)) WITHOUT ROWID;
CREATE TABLE ensemble(ecc TEXT, eid TEXT, label TEXT, block TEXT, area TEXT, country TEXT, mux TEXT);
CREATE TABLE ensemble_site(ecc TEXT, eid TEXT, block TEXT, site TEXT, lat REAL, lon REAL, kw REAL, tii TEXT, country TEXT, mux TEXT);
CREATE TABLE logo(hash TEXT PRIMARY KEY, width INTEGER, height INTEGER, bg TEXT, plate TEXT, basis TEXT, holder TEXT, licence TEXT, credit TEXT, webp BLOB);
CREATE TABLE rds_country(nibble TEXT, ecc TEXT, country TEXT, PRIMARY KEY(nibble, ecc)) WITHOUT ROWID;
CREATE TABLE neighbour(country TEXT, other TEXT, PRIMARY KEY(country, other)) WITHOUT ROWID;
CREATE TABLE rbds_special(pi TEXT PRIMARY KEY, callsign TEXT) WITHOUT ROWID;
CREATE TABLE origin(kind TEXT, station TEXT, key TEXT, field TEXT, source TEXT, url TEXT, conf INTEGER, bearer INTEGER);
CREATE TABLE source(id TEXT PRIMARY KEY, title TEXT, url TEXT, licence TEXT, attribution TEXT, use TEXT) WITHOUT ROWID;
"""
TABLES = {  # for the list in docs/CONTRACT.md (tools/contract.py)
    "meta": "schema, version, date, licence, attribution, logo_notice, logos (how many), csv_format",
    "country": "the levels of completeness and the date of each, whether receivers get RDS codes, the FM band; as_of: the newest of the three dates",
    "station": "status: active, closed or replaced; aka: the other names in one text, for a search; genre and languages: words separated by a space; logo, logo_dark: logo.hash",
    "name": "every other name; kind: official, brand, former, callsign, short, other",
    "link": "addresses the broadcaster publishes",
    "bearer": "a transmitter, or a service in a DAB ensemble, or a whole network's code. code: PI or service id; scope: ensemble id, or HD subchannel; text: PS or label",
    "bearer_region": "its own region first of all, and each region with an anchor point within reach_km",
    "region": "ISO 3166-2",
    "region_neighbour": "regions that touch",
    "region_anchor": "a few points per region, to find the region of a position",
    "ensemble": "eid or mux (the regulator's own key) is there",
    "ensemble_site": "the transmitters of a DAB ensemble",
    "logo": "hash: the first 16 hex digits of the WebP's SHA-256; webp is NULL in a pack without pictures; licence, credit: of a picture from Wikimedia Commons",
    "rds_country": "which country a PI's first digit and ECC mean",
    "neighbour": "countries whose stations are heard",
    "rbds_special": "US and Canadian PIs the formula does not give",
    "origin": "single fields that come from another source than their row. kind: the CSV file; bearer: the transmitter's row, empty for a field of the station; key: how the CSV names the row, for people",
    "source": "use: open, share-alike, none-stated, non-commercial or terms-forbid",
    "fm": "view with the names of the CSV columns, the station's name and the row's licence",
    "am": "the same for AM",
    "dab": "the same for DAB",
    "hd": "the same for HD Radio; subchannel 1 is the station itself"}
INDEXES = """
CREATE INDEX bearer_code ON bearer(system, code);
CREATE INDEX bearer_freq ON bearer(system, freq_khz);
CREATE INDEX bearer_callsign ON bearer(callsign) WHERE callsign IS NOT NULL;
CREATE INDEX bearer_facility ON bearer(facility) WHERE facility IS NOT NULL;
CREATE VIEW fm AS SELECT s.name, b.station, b.country, b.code AS pi, b.ecc, b.text AS ps, b.freq_khz, b.callsign, b.facility, b.site, b.site_kind, b.lat, b.lon,
  b.kw AS erp_kw, b.since, b.until, b.conf, b.source AS src, o.licence, o.use FROM bearer b JOIN station s ON s.id=b.station LEFT JOIN source o ON o.id=b.source WHERE b.system='fm';
CREATE VIEW am AS SELECT s.name, b.station, b.country, b.freq_khz, b.callsign, b.facility, b.site, b.site_kind, b.lat, b.lon,
  b.kw AS kw_day, b.kw_night, b.since, b.until, b.conf, b.source AS src, o.licence, o.use FROM bearer b JOIN station s ON s.id=b.station LEFT JOIN source o ON o.id=b.source WHERE b.system='am';
CREATE VIEW dab AS SELECT s.name, b.station, b.country, b.code AS sid, b.ecc, b.scope AS eid, b.text AS label, b.text_short AS short_label,
  b.since, b.until, b.conf, b.source AS src, o.licence, o.use FROM bearer b JOIN station s ON s.id=b.station LEFT JOIN source o ON o.id=b.source WHERE b.system='dab';
CREATE VIEW hd AS SELECT s.name, b.station, b.country, b.facility, b.scope AS subchannel, b.freq_khz, b.callsign,
  b.since, b.until, b.conf, b.source AS src, o.licence, o.use FROM bearer b JOIN station s ON s.id=b.station LEFT JOIN source o ON o.id=b.source WHERE b.system='hd';
CREATE INDEX name_station ON name(station);
CREATE INDEX bearer_station ON bearer(station);
CREATE INDEX ensemble_eid ON ensemble(ecc, eid);
CREATE INDEX ensemble_site_eid ON ensemble_site(ecc, eid);
"""


def reach_km(system, kw, site_kind):
    """How far a transmitter is usually heard, from its power: FM about 60dBu over average ground, AM by day. An unknown power
    counts as a local station's. A town centre is not the site: a wider margin."""
    if system == "am":
        km = 60 if kw is None else 25 + 45 * math.log10(1 + 10 * kw)
    else:
        km = 28 if kw is None else 27 * max(kw, 0.001) ** 0.27
    return max(3, min(300, round(km + (10 if site_kind == "town" else 0))))


def distance_km(a, b):
    la1, lo1, la2, lo2 = (math.radians(x) for x in (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(min(1, math.sqrt(h)))


def beside_unproven(bearers, unproven, kin):
    """Shortens `reach_km` of FM transmitters where a row that is not in the pack ([unproven]: one weak source has it, or this edition may not carry it) names another
    station on the frequency: an answer by place is then given only where the listed transmitter is clearly the nearer one. A row in the very same town counts less than
    one of a higher confidence. [kin]: station -> what makes two of them the same (its network, else its name)."""
    by_khz = collections.defaultdict(list)
    for o in unproven:
        by_khz[o["freq_khz"]].append(o)
    cut = 0
    for b in bearers:
        if b["system"] != "fm" or b["until"] or b["lat"] is None or not b["freq_khz"]:
            continue
        for khz in (b["freq_khz"] - 50, b["freq_khz"], b["freq_khz"] + 50):
            for o in by_khz.get(khz, ()):
                if abs(o["lat"] - b["lat"]) > 5 or o["station"] == b["station"] or kin(o["station"]) & kin(b["station"]):
                    continue
                km = distance_km(b, o)
                if km <= 3 and o["conf"] < b["conf"]:
                    continue
                reach = max(1, int(km / (4 if b["site_kind"] == "town" else 3)))
                if reach < b["reach_km"]:
                    b["reach_km"] = reach
                    cut += 1
    return cut


def key_of(b):
    """The lookup key a bearer is found by (docs/CONTRACT.md, Keys)."""
    if b["system"] == "dab":
        return ("dab", b["ecc"], b["code"])
    if b["system"] == "drm":
        return ("drm", b["code"])
    if b["system"] == "hd":
        return ("hd", b["country"], b["facility"], b["scope"])
    if b["system"] == "fm" and b["code"] and b["country"] not in AMERICAS:
        return ("fm", b["country"], b["code"])
    if b["callsign"] and b["country"] in AMERICAS:
        return ("call", b["system"], b["country"], b["callsign"])
    return ("freq", b["system"], b["country"], b["freq_khz"])


def classify(bearers):
    """key_class of every bearer from all active ones: unique, by-frequency, by-site or ambiguous."""
    groups = collections.defaultdict(list)
    for b in bearers:
        if b["until"] is None:
            groups[key_of(b)].append(b)
        else:
            b["key_class"] = "closed"
    for key, rows in groups.items():
        if len({b["station"] for b in rows}) == 1:
            cls = {id(b): "unique" for b in rows}
        elif key[0] == "dab":
            by_eid = collections.defaultdict(set)
            for b in rows:
                by_eid[b["scope"]].add(b["station"])
            cls = {id(b): "ambiguous" if len(by_eid[b["scope"]]) > 1 or None in by_eid and b["scope"] is None else "by-ensemble" for b in rows}
        else:
            cls = {}
            for b in rows:
                # A row without a frequency gives way to one with (docs/CONTRACT.md, Lookup): only its like can be taken for it.
                near = [o for o in rows if o["station"] != b["station"] and (key[0] == "freq" or (b["freq_khz"] is None) == (o["freq_khz"] is None)
                                                                             and (b["freq_khz"] is None or abs(o["freq_khz"] - b["freq_khz"]) <= 50))]
                if b["shared"] and near:
                    cls[id(b)] = "ambiguous"
                elif not near:
                    cls[id(b)] = "by-frequency"
                elif b["lat"] is not None and all(o["lat"] is not None and distance_km(b, o) > 1 for o in near):
                    cls[id(b)] = "by-site"
                else:
                    cls[id(b)] = "ambiguous"
        for b in rows:
            b["key_class"] = cls[id(b)]


def aged(conf, seen, today):
    """A row nobody has seen for three years counts one level less. [seen]: when the row last changed or its source was last read, the later one."""
    old = seen and seen < f"{int(today[:4]) - 3}{today[4:]}"
    return int(conf) - (1 if old else 0)


def number(text):
    return float(text) if text else None


CALL = re.compile(r"[KWCXV][A-Z0-9]{2,6}(-(FM|AM|LP|HD\d|FM\d+))*")


# What a register writes for a name: Brazil the kind of licence and its number, Spain "the town council's station of ...".
LICENCE_NAME = re.compile(r"(RTRFM|ECRD|FM|OM) \d{4,6}|Emiss?ora municipal d(e |els? |')\S.*")


CHECKED_NAMES = "station-names"  # a person or program looked this brand up because the listed name is wrong or old: it takes the place of any name


def add_facts(stations, facts, names, country, calls={}):
    """Lays names.csv and facts.csv over the stations, the surest row first: a brand takes the place of a call sign, and a brand of
    confidence 3 that of a name which is only the licence holder's; of another name only one of CHECKED_NAMES;
    other fields fill what is empty. The call sign stays in `callsign`; `aka` is every other name but the short ones, call signs first.
    A name equal to `callsign` is a call sign or what a licence says, no brand; [calls]: station -> the call signs of its transmitters."""
    if country in AMERICAS:
        for s in stations.values():
            if CALL.fullmatch(s["name"]):
                s["callsign"] = s["name"]
    for s in stations.values():
        if s["name"] in calls.get(s["id"], ()) or country in AMERICAS and s["name"] in {re.sub("-(FM|AM)$", "", c or "") for c in calls.get(s["id"], ())} or LICENCE_NAME.fullmatch(s["name"]):
            s["callsign"] = s["name"]
    for r in sorted(facts, key=lambda r: (r["station"], -int(r["conf"]))):
        s = stations.get(r["station"])
        if not s:
            continue
        s.setdefault("facts", set()).update(x for x in (r["src"], r["src2"]) if x)
        for k in ("website", "wikidata", "genre", "languages", "owner"):
            s[k] = s[k] or r[k]
    also = collections.defaultdict(list)
    for r in sorted(names, key=lambda r: (r["station"], -int(r["conf"]), r["kind"], r["name"])):
        also[r["station"]].append(r)
    for i, s in stations.items():
        s.update(short="", aka="")
        rows = also.get(i, ())
        brand = next((r for r in rows if r["kind"] == "brand" and r["src"] == CHECKED_NAMES), None) or next((r for r in rows if r["kind"] == "brand"), None)
        if brand and (s["name"] == s.get("callsign", "") or brand["conf"] == "3" and s["name"] == s["owner"] or brand["src"] == CHECKED_NAMES):
            s.update(name=brand["name"], lang=brand["lang"] or "en")
            s.setdefault("facts", set()).update(x for x in (brand["src"], brand["src2"]) if x)
        s["short"] = next((r["name"] for r in rows if r["kind"] == "short"), "")
        others = [s.get("callsign", "")] + [r["name"] for r in rows if r["kind"] == "callsign"] + [r["name"] for r in rows if r["kind"] not in ("callsign", "short")]
        s["aka"] = " | ".join(dict.fromkeys(a for a in others if a and a != s["name"]))


def heard_in(bearers, regions):
    """A transmitter also counts for each region with an anchor point within its reach: regions can be small (a British city), and
    a lookup by region must know every station that can be heard there. The row's own region stays the first."""
    cells = collections.defaultdict(list)
    for r in regions:
        for p in r["anchors"].split():
            lat, lon = map(float, p.split(","))
            cells[int(lat // 1), int(lon // 1)].append((r["code"], {"lat": lat, "lon": lon}))
    for b in bearers:
        if b["lat"] is None or b["until"] or b["system"] == "dab":
            continue
        dy = b["reach_km"] / 111
        dx = dy / max(0.1, math.cos(math.radians(min(85, abs(b["lat"]) + dy))))
        for y in range(int((b["lat"] - dy) // 1), int((b["lat"] + dy) // 1) + 1):
            for x in range(int((b["lon"] - dx) // 1), int((b["lon"] + dx) // 1) + 1):
                for code, at in cells.get((y, x), ()):
                    if code not in b["region"] and distance_km(b, at) <= b["reach_km"]:
                        b["region"].append(code)


def load(ccs, systems, min_conf, today, without=()):
    """-> everything of the source files the pack holds, as lists of dicts in a fixed order. [without]: licence groups; a row whose
    source has one is left out, and a row it only confirms (src2) loses that confirmation, so conf 2 becomes 1. The same goes in every pack for a source with `redistribute: no`."""
    out = {i for i, s in db.sources().items() if db.licence_group(s) in without or s.get("redistribute") != "yes"}

    fetched = {i: s["fetched"] for i, s in db.sources().items()}

    def sure(r):
        """The confidence of a row today."""
        return aged(r["conf"], max(r["seen"], fetched.get(r["src"]) or ""), today)

    def read(cc, kind):
        rows = own_fields(cc, kind, db.read(cc, kind))
        if out:
            rows = [r if r.get("src2") not in out else dict(r, src2="", conf="1" if r["conf"] == "2" else r["conf"]) for r in rows if r.get("src") not in out]
        return rows

    def own_fields(cc, kind, rows):
        """origins.csv: a field whose own sources are all left out, or not sure enough, becomes empty; its row stays. Where the row's source is left out and facts.csv
        has fields of others in it, those stay."""
        lines = origins.get(cc)
        if lines is None:
            lines = origins[cc] = collections.defaultdict(list)
            for o in db.read(cc, "origins"):
                lines[o["table"], o["station"], o["key"], o["field"]].append(o)
        if kind not in db.ORIGIN_TABLES or not lines:
            return rows
        by_row = collections.defaultdict(dict)
        for (table, station, key, field), told in lines.items():
            if table == kind:
                by_row[station, key][field] = told
        result = []
        for r in rows:
            fields = by_row.get((r["id"] if kind == "stations" else r["station"], db.origin_key(kind, r)), {})
            if not fields:
                result.append(r)
                continue
            r = dict(r)
            good = {}
            for field, told in fields.items():
                left = [o for o in told if o["src"] not in out]
                best = max((sure(dict(o, conf="1") if o["conf"] == "2" and len(left) < len(told) else o) for o in left), default=0)
                if not left or best < min_conf and field in ("name", "pi", "ps", "website"):  # a place or a genre is no key: the row's confidence is enough
                    r.update({field: ""}, **{k: "" for k, with_ in db.GOES_WITH.items() if with_ == field and k in r})
                else:
                    good[field] = left
            if kind == "facts" and r["src"] in out and good:
                r = {k: v if k in good or k in ("station", "lang", "conf", "src", "src2", "seen") else "" for k, v in r.items()}
                r.update(src=next(iter(good.values()))[0]["src"], src2="")
            elif kind == "stations" and not r["name"] or kind in ("fm", "am") and not (r["freq_khz"] or r.get("pi")) or kind == "dab" and not r["sid"]:
                continue
            if r["src"] not in out:
                d["origin"] += [o for told in good.values() for o in told]
            result.append(r)
        return result
    d = {k: [] for k in ("country", "station", "name", "link", "bearer", "region", "ensemble", "ensemble_site", "origin")}
    origins, unproven, kin = {}, [], {}
    for cc in ccs:
        code = cc.upper()
        path = os.path.join(db.ROOT, "data", cc, "country.yaml")
        if not os.path.exists(path):
            print(f"{cc}: no country.yaml, left out", file=sys.stderr)
            continue
        c = db.read_flat(path)
        d["country"].append(c)
        bearers = []
        for system in ("fm", "am", "dab", "hd", "drm"):
            if system not in systems:
                continue
            for r in read(cc, system):
                conf = sure(r)
                if conf < min_conf:
                    continue
                g = r.get
                kw = number(g("erp_kw") or g("kw_day"))
                bearers.append({
                    "station": r["station"], "system": system, "country": code, "ecc": g("ecc") or None, "code": g("pi") or g("sid") or None,
                    "scope": g("eid") or g("subchannel") or None, "freq_khz": int(r["freq_khz"]) if g("freq_khz") else None,
                    "callsign": g("callsign") or None, "facility": g("facility") or None, "text": g("ps") or g("label") or None, "text_short": g("short_label") or None,
                    "site": g("site") or None, "lat": number(g("lat")), "lon": number(g("lon")), "site_kind": g("site_kind") or None,
                    "kw": kw, "kw_night": number(g("kw_night")),
                    "reach_km": reach_km(system, kw, g("site_kind")) if g("lat") else None, "conf": conf, "since": g("since") or None,
                    "until": g("until") or None, "source": r["src"], "shared": g("shared"), "row": (system, r["station"], db.origin_key(system, r)), "region": (g("region") or "").split()})
        used = {b["station"] for b in bearers}
        calls = collections.defaultdict(set)
        for b in bearers:
            calls[b["station"]].add(b["callsign"])
        stations = {s["id"]: s for s in read(cc, "stations") if sure(s) >= min_conf}
        # A station none of whose transmitters is in the pack is only there as a network or as a tombstone.
        parents = {s["network"] for i, s in stations.items() if i in used}
        keep = {i for i, s in stations.items() if i in used or i in parents or s["replaced_by"]}
        add_facts(stations, [r for r in read(cc, "facts") if sure(r) >= min_conf],
                  [r for r in read(cc, "names") if sure(r) >= min_conf], code, calls)
        d["station"] += [dict(s, country=code) for i, s in sorted(stations.items()) if i in keep]
        d["bearer"] += [b for b in bearers if b["station"] in keep]
        for system in ("fm", "am", "dab"):
            # What the pack leaves out (a low confidence, a source) makes the country less complete here than its file says, and an answer by
            # region would rest on that.
            rows = sum(not r["until"] for r in db.read(cc, system))
            here = sum(b["system"] == system and not b["until"] and b["station"] in keep for b in bearers)
            level = c.get(system + "_level")
            if system == "fm" and c.get("fm_total") and here:       # a published total: the level follows from what is in this pack
                mine = [b for b in bearers if b["system"] == "fm" and not b["until"] and b["station"] in keep]
                have = sum(1 for b in mine if b["freq_khz"]) if c["fm_total_unit"] == "transmitters" else len({b["station"] for b in mine})
                c["fm_level"] = db.level_of(have * 100 / int(c["fm_total"]), level, db.whole_total(c))
            elif level not in (None, "none", "n/a") and here < rows:
                c[system + "_level"] = "none" if not here else level if level not in ("complete", "most") else "most" if here >= 0.8 * rows else "major"
        if "fm" in systems:
            told, listed = {b["row"] for b in bearers if b["station"] in keep}, db.read_flat(path)["fm_level"]
            unproven += [dict(station=r["station"], freq_khz=int(r["freq_khz"]), lat=float(r["lat"]), lon=float(r["lon"]), conf=int(r["conf"])) for r in db.read(cc, "fm")
                         if r["freq_khz"] and r["lat"] and not r["until"] and ("fm", r["station"], db.origin_key("fm", r)) not in told
                         and (r["conf"] != "1" or listed != "complete")]  # against a whole official list a weak source says nothing
            for s in db.read(cc, "stations"):
                kin[s["id"]] = {s["network"] or s["id"], db.plain_name(s["name"])}
        d["name"] += [r for r in read(cc, "names") if r["station"] in keep and sure(r) >= min_conf]
        d["link"] += [r for r in read(cc, "links") if r["station"] in keep and not r["dead"]]
        d["region"] += [dict(r, country=code) for r in read(cc, "regions")]
        d["ensemble"] += [dict(r, country=code) for r in read(cc, "ensembles")]
        d["ensemble_site"] += [dict(r, country=code) for r in read(cc, "dabtx") if not r["until"]]
    # A network that only a source left out of this pack names: its stations stand on their own here.
    here = {s["id"] for s in d["station"]}
    for s in d["station"]:
        s["network"] = s["network"] if s["network"] in here else ""
    d["bearer"].sort(key=lambda b: (b["system"], b["country"], b["freq_khz"] or 0, b["code"] or "", b["scope"] or "", b["station"], b["facility"] or "",
                                    b["lat"] or 0, b["lon"] or 0, b["site"] or ""))
    beside_unproven(d["bearer"], unproven, lambda i: kin.get(i, {i}))
    heard_in(d["bearer"], d["region"])
    classify(d["bearer"])
    for n, b in enumerate(d["bearer"], 1):
        b["id"] = n
    return d


def webp_size(data):
    """Width and height of a WebP file, None when it is none."""
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    kind = data[12:16]
    if kind == b"VP8X":
        return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
    if kind == b"VP8L":
        v = int.from_bytes(data[21:25], "little")
        return 1 + (v & 0x3FFF), 1 + (v >> 14 & 0x3FFF)
    if kind == b"VP8 ":
        return int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF
    return None


def logos(which, folder=None):
    """logos/logos.csv and the pictures (db.logo_file) -> {(station, variant): row with the picture's bytes and hash}"""
    folder = folder or os.path.join(db.ROOT, "logos")
    index = os.path.join(folder, "logos.csv")
    if which == "none" or not os.path.exists(index):
        return {}
    blocked = set()
    if os.path.exists(os.path.join(folder, "blocked.csv")):
        blocked = {r["hash"][:16] for r in db.read_csv(os.path.join(folder, "blocked.csv"))[1]}
    held = set()  # the site's terms forbid the use of the logo: it stays in the repository, but goes into no pack
    if os.path.exists(os.path.join(folder, "held.csv")):
        held = {(r["hash"][:16], r["station"]) for r in db.read_csv(os.path.join(folder, "held.csv"))[1] if r["why"] == "terms"}
    out = {}
    for r in db.read_csv(index)[1]:
        variant = r.get("variant") or ""
        if r["hash"][:16] in blocked or (r["hash"][:16], r["station"]) in held or which == "free-only" and r["basis"] not in ("pd-text", "free", "permission"):
            continue
        path = os.path.join(folder, *db.logo_file(r["station"], variant).split("/"))
        if not os.path.exists(path):
            continue
        data = open(path, "rb").read()
        size = webp_size(data)
        if size:
            out[(r["station"], variant)] = {"hash": hashlib.sha256(data).hexdigest()[:16], "width": int(r.get("width") or size[0]), "height": int(r.get("height") or size[1]),
                                            "bg": r.get("bg") or None, "plate": r.get("plate") or None, "basis": r["basis"],
                                            "webp": data, **rights(r)}
    return out


COMMONS = ("free", "pd-text")  # basis of a picture that Wikimedia Commons offers under a licence, or as too simple for a copyright


def rights(r):
    """holder, licence and credit of a row of logos.csv. The credit is the line a CC BY or CC BY-SA picture must be shown with."""
    free = r["basis"] in COMMONS
    holder = r.get("holder") or ""
    must = free and (r.get("licence") or "").startswith("CC BY")
    if must and not r.get("author"):
        raise SystemExit(f"logo of {r.get('station')}: {r['licence']} asks for its author, and logos.csv has none")
    return {"holder": (holder if free else db.without_person(holder)) or None, "licence": free and r.get("licence") or None,
            "credit": f"{r['author']}, {r['licence']}, {r['page_url']}, scaled" if must else None}


def logos_of(d, pictures, only=None):
    """hash -> the logo's row, of the logos the pack's stations show. Whose it is comes from logos.csv, which took it from any source; in the open pack only what
    that pack's own rows say, or Wikimedia Commons, counts."""
    out, networks = {}, {s["network"] for s in d["station"] if s["country"] == only}
    for s in sorted((s for s in d["station"] if only in (None, s["country"]) or s["id"] in networks), key=lambda s: s["id"]):
        for variant in ("", "dark"):
            p = pictures.get((s["id"], variant))
            if p:
                holder = p["holder"] if p["basis"] in COMMONS else s["owner"] or None if d["licence"] == OPEN else p["holder"] or s["owner"] or None
                was = out.setdefault(p["hash"], dict(p, holder=holder))
                was["holder"] = was["holder"] or holder
    return out


def sources_of(d, only=None):
    """The ids of the sources whose material a pack holds; [only]: a country code."""
    def here(r):
        return only in (None, r["country"] if "country" in r else r["station"][:2].upper())
    stations = [s for s in d["station"] if here(s)]
    parents = {s["network"] for s in stations}
    stations += [s for s in d["station"] if s["id"] in parents]
    ids = {s["id"] for s in stations}
    named = {s["src"] for s in stations} | {x for s in stations for x in s.get("facts", ())}
    named |= {b["source"] for b in d["bearer"] if here(b)} | {r["src"] for r in d["ensemble"] + d["ensemble_site"] if here(r)}
    named |= {r["src"] for r in d["name"] + d["link"] + d["origin"] if r["station"] in ids}
    if any(b["site_kind"] == "town" for b in d["bearer"] if here(b)) and "geonames" in db.sources():
        named.add("geonames")
    return named


FULL, OPEN = "mixed", "CC-BY-4.0"
LICENCE_TEXT = {
    FULL: "This is a collection from many sources, each under its own terms, given in brackets. There is no one licence for all of it.",
    OPEN: "This data as a whole is licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). It holds only what comes from open sources."}
GROUP_TEXT = (
    (db.SHARE_ALIKE, "From Wikipedia, under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/): credit it and pass it on under the same licence."),
    (db.NONE_STATED, "These sources state no licence that we could find: no terms of reuse, or only a general copyright notice. We use the "
                     "facts they publish and can give you no licence to them."),
    (db.NON_COMMERCIAL, "These sources allow reuse for non-commercial purposes only, on the conditions quoted here."),
    (db.TERMS_FORBID, "The general terms of these websites forbid copying their contents. Only single facts (a name, a frequency, a town) were taken from them, no text and no list as "
                      "a whole. We can give you no licence to them."))


HINTS = ("\nFor commercial use take the open pack, or build one without the last two groups: python tools/build.py --without-licence non-commercial,terms-forbid\n"
         "A publisher who objects can have its data removed: see docs/REMOVAL.md.\n")  # for ATTRIBUTION.txt; apps show the text below to their users


def attribution(ids, sources, licence, credits=()):
    groups = [g for g, _ in GROUP_TEXT]
    lines = ["FMbassy", "", LICENCE_TEXT[licence], "What comes from a source keeps that source's own licence. The data was selected, "
             "converted and joined by FMbassy. Logos are not covered by these licences.", "", "Open sources:", ""]
    lines += [f"- {sources[i].get('attribution') or sources[i]['title']} ({sources[i]['licence']}) {sources[i]['url']}"
              for i in sorted(ids) if db.licence_group(sources[i]) not in groups]
    for group, text in GROUP_TEXT:
        some = [sources[i] for i in sorted(ids) if db.licence_group(sources[i]) == group]
        if some:
            lines += ["", text, ""]
            for s in some:
                credit = s.get("attribution") or s["title"]
                lines.append(f"- {credit} ({s['licence']}) {s['title']} {s['url']}" + (f" Terms: {s['terms']}" if group == db.NON_COMMERCIAL else ""))
    if credits:
        lines += ["", "Logos from Wikimedia Commons under a Creative Commons licence, which is that of the picture alone:", "", *(f"- {c}" for c in sorted(set(credits)))]
    return "\n".join(lines) + "\n"


def write_pack(path, d, pictures, version, date, only=None):
    """One SQLite file; [only]: a country code. Rows go in sorted, so the same input gives the same file."""
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.executescript(f"PRAGMA page_size=4096; PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA application_id={APPLICATION_ID}; PRAGMA user_version={SCHEMA};")
    con.executescript(DDL)

    def put(table, rows):
        columns = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
        con.executemany(f"INSERT INTO {table} VALUES({','.join('?' * len(columns))})",
                        ([r.get(c) if r.get(c) != "" else None for c in columns] for r in rows))

    stations = [s for s in d["station"] if only in (None, s["country"])]
    ids = {s["id"] for s in stations}
    # A network filed in another country comes along.
    foreign = {s["network"] for s in stations if s["network"]} - ids
    stations += [s for s in d["station"] if s["id"] in foreign]
    ids |= foreign
    bearers = [b for b in d["bearer"] if only in (None, b["country"])]
    used_logos, rows, every_logo = {}, [], logos_of(d, pictures, only)
    for s in sorted(stations, key=lambda s: s["id"]):
        own = pictures.get((s["id"], ""))
        pic = own or pictures.get((s["network"], "")) if s["network"] else own
        dark = pictures.get((s["id"], "dark")) if own else pictures.get((s["network"], "dark"))
        for p in (pic, dark):
            if p:
                used_logos[p["hash"]] = every_logo[p["hash"]]
        rows.append(dict(s, regional=1 if s["regional"] else None, logo=pic and pic["hash"], logo_dark=dark and dark["hash"],
                         logo_inherited=1 if pic and not own else None, conf=int(s["conf"]), source=s["src"],
                         status="replaced" if s["replaced_by"] else "closed" if s["until"] else "active"))
    put("station", rows)
    put("country", [dict(c, as_of=max(c.get(k + "_as_of", "") for k in ("fm", "am", "dab"))) for c in d["country"] if only in (None, c["code"])])
    put("name", [dict(r, source=r["src"]) for r in sorted((r for r in d["name"] if r["station"] in ids), key=lambda r: tuple(r[k] for k in ("station", "kind", "lang", "name")))])
    put("link", sorted((r for r in d["link"] if r["station"] in ids), key=lambda r: (r["station"], r["kind"], r["url"])))
    put("bearer", bearers)
    put("bearer_region", sorted(({"bearer": b["id"], "region": c} for b in bearers for c in b["region"]), key=lambda r: (r["region"], r["bearer"])))
    regions = [r for r in d["region"] if only in (None, r["country"])]
    put("region", regions)
    put("region_neighbour", [{"region": r["code"], "other": o} for r in regions for o in sorted(set(r["neighbours"].split()))])
    put("region_anchor", [dict(zip(("region", "lat", "lon"), (r["code"], *map(float, p.split(","))))) for r in regions for p in sorted(set(r["anchors"].split()))])
    put("ensemble", [r for r in d["ensemble"] if only in (None, r["country"])])
    put("ensemble_site", [dict(r, lat=number(r["lat"]), lon=number(r["lon"]), kw=number(r["erp_kw"])) for r in d["ensemble_site"] if only in (None, r["country"])])
    row_of = {}
    for b in bearers:
        row_of.setdefault(b["row"], b["id"])
    put("origin", [dict(o, kind=o["table"], source=o["src"], bearer=row_of.get((o["table"], o["station"], o["key"]))) for o in sorted((o for o in d["origin"] if o["station"] in ids), key=lambda o: db.sort_key(o, ("table", "station", "key", "field", "src")))])
    put("logo", [used_logos[h] for h in sorted(used_logos)])
    put("rds_country", db.table("rds_countries"))
    put("neighbour", db.table("neighbours"))
    put("rbds_special", db.table("rbds_special"))
    sources = db.sources()
    named = sources_of(d, only)
    put("source", [dict(sources[i], use=db.use_of(sources[i])) for i in sorted(named)])
    credit = attribution(named, sources, d["licence"], [p["credit"] for p in used_logos.values() if p["credit"]])
    put("meta", [{"key": k, "value": v} for k, v in sorted({
        "schema": str(SCHEMA), "version": version, "date": date, "licence": d["licence"], "attribution": credit, "logo_notice": LOGO_NOTICE,
        "logos": str(len(used_logos)), "csv_format": str(db.csv_format())}.items())])
    con.executescript(INDEXES)
    con.commit()
    con.executescript("ANALYZE;")
    # ANALYZE writes its rows in an order that differs between SQLite versions.
    stat = sorted(con.execute("SELECT tbl, idx, stat FROM sqlite_stat1").fetchall(), key=lambda r: [v or "" for v in r])
    con.execute("DELETE FROM sqlite_stat1")
    con.executemany("INSERT INTO sqlite_stat1 VALUES(?,?,?)", stat)
    con.commit()
    con.isolation_level = None
    con.execute("VACUUM")
    assert con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    con.close()
    fix_header(path)
    return len(used_logos)


def column(path, sql):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return {v for v, in con.execute(sql)}
    finally:
        con.close()


def picture_hashes(path):
    return column(path, "SELECT hash FROM picture")


def below(folder, pattern):
    return sorted(glob.glob(os.path.join(glob.escape(folder), "**", pattern), recursive=True))


def parts(version):
    """A version as numbers: 2026.12.10 comes after 2026.12.9."""
    return [int(n) for n in version.split(".")]


def earlier_packs(folder, edition):
    """version -> the pack without pictures of that release"""
    return {column(p, "SELECT value FROM meta WHERE key='version'").pop(): p for p in below(folder, f"fmbassy-{edition}-nologo*.sqlite")}


def on_devices(files, named):
    """The pictures that a device which took every release has in its store, and so does one that starts today: [files] and [named] are version -> hashes, of the
    pictures files and of the packs of one edition. A device deletes what a release's data does not name and never reads a pictures file twice, so a picture counts only when every
    pack since its last file names it: a logo that was dropped and comes back must be sent again."""
    out = set()
    for v in sorted(files.keys() | named.keys(), key=parts):
        out |= files.get(v, set())
        if v in named:
            out &= named[v]
    return out


def write_pictures(path, pictures, wanted):
    """The pictures whose hash is [wanted]: picture(hash, webp). Such a file never changes again. -> how many; none: no file"""
    new = {p["hash"]: p["webp"] for p in pictures.values() if p["hash"] in wanted}
    if os.path.exists(path):
        os.remove(path)
    if new:
        con = sqlite3.connect(path)
        con.executescript(f"PRAGMA page_size=4096; PRAGMA application_id={APPLICATION_ID}; PRAGMA user_version={SCHEMA};"
                          "CREATE TABLE picture(hash TEXT PRIMARY KEY, webp BLOB) WITHOUT ROWID;")
        con.executemany("INSERT INTO picture VALUES(?,?)", sorted(new.items()))
        con.commit()
        con.close()
        fix_header(path)
    return len(new)


def fix_header(path):
    """The header names the SQLite version that wrote the file (bytes 96-99): fixed. Two versions may still lay out the pages
    differently (3.45 and 3.50 do; the rows are the same), so the same bytes need the same SQLite: release from one machine."""
    with open(path, "r+b") as f:
        f.seek(96)
        f.write((3040000).to_bytes(4, "big"))


def bearer_uri(b):
    """The RadioDNS form where the row has all of it: fm:ce1.c202.08910, dab:ce1.c181.c221.0"""
    if b["ecc"] and b["code"]:
        gcc = (b["code"][0] + b["ecc"]).lower()
        if b["system"] == "fm" and b["freq_khz"]:
            return f"fm:{gcc}.{b['code'].lower()}.{b['freq_khz'] // 10:05d}"
        if b["system"] == "dab" and b["scope"] and len(b["code"]) == 4:
            return f"dab:{gcc}.{b['scope'].lower()}.{b['code'].lower()}.0"
    return None


def write_json(path, d, code, version, date):
    """A country as JSON: each station with its transmitters as an array."""
    names, links, bearers = (collections.defaultdict(list) for _ in range(3))
    for r in d["name"]:
        names[r["station"]].append({k: r[k] for k in ("kind", "lang", "name", "until") if r[k]})
    for r in d["link"]:
        links[r["station"]].append({k: r[k] for k in ("kind", "url", "format") if r[k]})
    for b in d["bearer"]:
        if b["country"] == code:
            row = {"system": b["system"], "country": code, "region": b["region"] or None, "freq_khz": b["freq_khz"], "lat": b["lat"], "lon": b["lon"],
                   "kw": b["kw"], "kw_night": b["kw_night"], "site": b["site"], "site_kind": b["site_kind"],
                   {"fm": "pi", "dab": "sid", "drm": "sid"}.get(b["system"], "code"): b["code"], "ecc": b["ecc"],
                   {"dab": "eid", "hd": "subchannel"}.get(b["system"], "scope"): b["scope"], {"fm": "ps"}.get(b["system"], "label"): b["text"], "short_label": b["text_short"],
                   "callsign": b["callsign"], "facility": b["facility"], "uri": bearer_uri(b), "key_class": b["key_class"], "conf": b["conf"],
                   "since": b["since"], "until": b["until"], "source": b["source"]}
            bearers[b["station"]].append({k: v for k, v in row.items() if v is not None})
    out = []
    for s in sorted((s for s in d["station"] if s["country"] == code), key=lambda s: s["id"]):
        row = {k: s[k] for k in ("id", "kind", "name", "lang", "name_latin", "short", "network", "website", "wikidata", "genre", "owner", "since", "until",
                                 "replaced_by") if s[k]}
        row.update({k: v for k, v in (("aka", [a for a in s["aka"].split(" | ") if a]), ("languages", s["languages"].split()), ("regional", bool(s["regional"])),
                                      ("names", names[s["id"]]), ("links", links[s["id"]]), ("transmitters", bearers[s["id"]])) if v})
        row["conf"], row["source"] = int(s["conf"]), s["src"]
        out.append(row)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        used, sources = sources_of(d, code), db.sources()
        f.write(json.dumps({"schema": SCHEMA, "version": version, "date": date, "country": code, "licence": d["licence"], "attribution": attribution(used, sources, d["licence"])}, ensure_ascii=False)[:-1] + ',"stations":[\n')
        f.write(",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in out))
        f.write("\n]}\n")


def report_lost(full, d, without):
    """What a pack without some licences lacks, per country."""
    kinds = ("station", "bearer", "name", "link", "ensemble", "ensemble_site")

    def count(x):
        c = collections.Counter((r["country"], "station") for r in x["station"])
        for kind in kinds[1:]:
            c.update((r["country"] if "country" in r else r["station"][:2].upper(), kind) for r in x[kind])
        c.update((s["country"], "brand") for s in x["station"] if s.get("callsign") and s["name"] != s["callsign"])
        return c
    a, b = count(full), count(d)
    lost = a - b
    print(f"Without {', '.join(sorted(without))}: {sum(n for (_, k), n in lost.items() if k == 'station')} of {len(full['station'])} stations and "
          f"{sum(n for (_, k), n in lost.items() if k == 'bearer')} of {len(full['bearer'])} transmitters left out")
    for code in sorted({c for c, _ in lost}):
        print(f"  {code}: " + ", ".join(f"{lost[code, k]} of {a[code, k]} {k.replace('_', ' ').replace('bearer', 'transmitter')}s"
                                      for k in kinds + ("brand",) if lost[code, k]))


RELEASES = "https://github.com/cariacou/FMbassy/releases"  # the newest index: RELEASES/latest/download/index.json; a release's tag is v<version>


def next_version(date, previous=None):
    """YYYY.MM.N: the month of [date], and one more than [previous], the version of the last release, when that is of the same month."""
    month = f"{date[:4]}.{int(date[5:7])}"
    before = previous.split(".") if previous else []
    return f"{month}.{int(before[2]) + 1 if '.'.join(before[:2]) == month else 1}"


def version_of(index):
    with open(index, encoding="utf-8") as f:
        return json.load(f)["version"]


def picture_file(path, n):
    with open(path, "rb") as f:
        data = f.read()
    return {"name": os.path.basename(path), "kind": "pictures", "licence": None, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "logos": n}


SMALL = 128  # px: the pictures of the small pack


def small_pictures(pictures):
    """The same rows with pictures of at most SMALL px. The hash stays the large one's: it is the picture's name in every pack."""
    sys.path.insert(0, os.path.join(db.REPO, "tools", "logos"))
    import pictures as drawing  # Pillow is needed for this alone
    one = {p["hash"]: p for p in pictures.values()}
    with concurrent.futures.ThreadPoolExecutor() as pool:
        made = dict(zip(one, pool.map(lambda p: drawing.smaller(p["webp"], SMALL), one.values())))
    return {k: dict(p, webp=made[p["hash"]][0], width=made[p["hash"]][1], height=made[p["hash"]][2]) for k, p in pictures.items()}


def pack_name(what, end):
    """world, world-nologo or a country's code -> the file's name; the open pack is fmbassy-open, fmbassy-open-128px, fmbassy-AT-open."""
    if end == "-open" and what.startswith("world"):
        return f"fmbassy-open{what[5:]}.sqlite"
    return f"fmbassy-{what}{end}.sqlite"


def build(out, version, date, ccs=None, systems=("fm", "am", "dab", "hd", "drm"), min_conf=2, which="all", per_country=False, with_json=True, logo_folder=None, without=(),
          earlier=None):
    """[without]: licence groups to leave out of everything; without any, both the full pack and the CC BY one are built.
    [earlier]: a folder with the pictures files of the releases before and the packs fmbassy-world-nologo.sqlite and fmbassy-open-nologo.sqlite
    (in folders below it, their names being the same); the new pictures file holds what a device that has those does not."""
    from check import check_pack
    ccs = ccs or db.countries()
    full = load(ccs, systems, min_conf, date)
    if without:
        editions = [load(ccs, systems, min_conf, date, without)]
        report_lost(full, editions[0], without)
        editions[0].update(licence=OPEN, end="-open") if without >= set(db.LIMITED) else editions[0].update(licence=FULL, end="-without-" + "-".join(sorted(without)).lower())
    else:
        editions = [dict(full, licence=FULL, end=""), dict(load(ccs, systems, min_conf, date, set(db.LIMITED)), licence=OPEN, end="-open")]
        report_lost(full, editions[1], set(db.LIMITED))
    pictures = logos(which, logo_folder)
    hashes_only = {k: dict(p, webp=None) for k, p in pictures.items()}
    small = small_pictures(pictures)
    os.makedirs(out, exist_ok=True)
    for old in glob.glob(os.path.join(out, "logos-*.sqlite")) + [os.path.join(out, "index.json.sig")]:
        if os.path.exists(old) and not (earlier and os.path.samefile(os.path.dirname(old), earlier)):
            os.remove(old)  # a signature of another index.json, pictures of another build
    codes = [c["code"] for c in full["country"]]
    files, held = {}, collections.defaultdict(dict)  # held: country -> edition -> stations on the air
    if with_json:
        shutil.rmtree(os.path.join(out, "json"), ignore_errors=True)
        os.makedirs(os.path.join(out, "json"))

    for d in editions:
        sources = db.sources()
        stations = collections.Counter(s["country"] for s in d["station"] if not s["until"] and not s["replaced_by"])

        edition = "open" if d["licence"] == OPEN else "world"
        for c in codes:
            held[c][edition] = stations[c]

        def add(name, kind, logo_count=0, **more):
            path = os.path.join(out, name)
            with open(path, "rb") as f:
                data = f.read()
            files[name] = {"name": name, "kind": kind, "licence": d["licence"], "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                           "logos": logo_count, **more}

        def add_pack(name, kind, only, some):
            name = pack_name(name, d["end"])
            path = os.path.join(out, name)
            n = write_pack(path, d, some, version, date, only)
            problems = check_pack(path)
            if problems:
                raise SystemExit(f"{name}: " + "; ".join(problems))
            add(name, kind, n, **({"country": only} if only else {}))

        add_pack("world", edition, None, pictures)
        add_pack(f"world-{SMALL}px", f"{edition}-{SMALL}px", None, small)
        add_pack("world-nologo", edition + "-nologo", None, hashes_only)
        name = pack_name("world-nologo", d["end"])
        with open(os.path.join(out, name), "rb") as f, open(os.path.join(out, name + ".gz"), "wb") as g:
            g.write(gzip.compress(f.read(), 9, mtime=0))
        add(name + ".gz", edition + "-data", files[name]["logos"])
        for code in codes:
            if per_country:
                add_pack(code, edition + "-country", code, pictures)
            if with_json:
                name = f"json/{code}{d['end']}.json"
                write_json(os.path.join(out, *name.split("/")), d, code, version, date)
        with open(os.path.join(out, f"ATTRIBUTION{d['end']}.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(attribution(sources_of(d), sources, d["licence"], [p["credit"] for p in logos_of(d, pictures).values() if p["credit"]]) + (HINTS if d["licence"] == FULL else ""))
    # The pictures: the files of the releases before, oldest first, then what devices lack.
    sent = {}
    for path in below(earlier, "logos-*.sqlite") if earlier else []:
        v = os.path.basename(path)[6:-7]
        if v != version:
            sent[v] = path
    held_there = {}
    for v in sorted(sent, key=parts):
        held_there[v] = picture_hashes(sent[v])
        old = os.path.basename(sent[v])  # it lies in its own release only
        files[old] = dict(picture_file(sent[v], len(held_there[v])), url=f"{RELEASES}/download/v{v}/{old}")
    now, lacking = set(), set()
    for d in editions:  # a device with the open pack deletes more than one with the full pack
        names = column(os.path.join(out, pack_name("world-nologo", d["end"])), "SELECT hash FROM logo")
        named = {v: column(path, "SELECT hash FROM logo") for v, path in earlier_packs(earlier, "open" if d["licence"] == OPEN else "world").items() if v != version} if sent else {}
        if sent and not named:
            raise SystemExit(f"{earlier}: no nologo packs of the last release: without them a logo that comes back is lost on every device")
        now |= names
        lacking |= names - on_devices(held_there, named)
    name = f"logos-{version}.sqlite"
    n = write_pictures(os.path.join(out, name), pictures, lacking)
    if n:
        files[name] = picture_file(os.path.join(out, name), n)
    if unused := set().union(*held_there.values()) - now:
        print(f"{len(unused)} pictures of the earlier files are used no more. One was removed on request or is blocked: build without --earlier-pictures and delete the old files")
    counts = collections.defaultdict(lambda: collections.defaultdict(set))
    for b in editions[0]["bearer"]:
        if b["until"] is None:
            counts[b["country"]][b["system"]].add(b["station"])
    info = {}
    for c in editions[0]["country"]:
        row = {"name": c["name"], "rds": c["rds"], "stations": held[c["code"]]}
        for s in ("fm", "am", "dab"):
            row[s] = {"level": c[s + "_level"], "as_of": c.get(s + "_as_of") or None, "stations": len(counts[c["code"]][s])}
        info[c["code"]] = row
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"schema": SCHEMA, "version": version, "date": date, "files": list(files.values()), "countries": info}, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    return list(files.values())


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--out", default=os.path.join(db.ROOT, "build"))
    a.add_argument("--date", help="the release's date (default today): rows not seen for three years before it lose a level")
    a.add_argument("--version", help="YYYY.MM.N (default: one more than the last release's, see --previous)")
    a.add_argument("--previous", metavar="INDEX", help="index.json of the last release")
    a.add_argument("--countries", help="two-letter codes, comma separated (default all)")
    a.add_argument("--systems", default="fm,am,dab,hd,drm")
    a.add_argument("--min-conf", type=int, default=2)
    a.add_argument("--logos", choices=("all", "none", "free-only"), default="all")
    a.add_argument("--logo-folder", help="default: logos/ of this repository")
    a.add_argument("--without-licence", default="", help="one edition without these licence groups, comma separated: CC-BY-SA, none-stated, non-commercial, terms-forbid")
    a.add_argument("--country-packs", action="store_true", help="also a pack per country (not in a release)")
    a.add_argument("--earlier-pictures", metavar="FOLDER", help="the logos-*.sqlite and fmbassy-*-nologo.sqlite of the releases before, also in folders of their own below it")
    a.add_argument("--no-json", action="store_true")
    a.add_argument("--force", action="store_true", help="build although tools/check.py finds errors (never for a release)")
    args = a.parse_args()
    if db.private():
        print("Logos that are not for the public are in this tree: a trial, never a release. For a release build in the exported copy (docs/MAINTAINING.md)")
    for edition in ("world", "open") if args.earlier_pictures and args.previous else ():
        if version_of(args.previous) not in earlier_packs(args.earlier_pictures, edition):
            raise SystemExit(f"{args.earlier_pictures} has no fmbassy-{edition}-nologo.sqlite of {version_of(args.previous)}, the last release")
    import check
    if check.main(["--quiet"] + ([c.strip() for c in args.countries.split(",")] if args.countries else [])) and not args.force:
        raise SystemExit("not built: correct the errors above, or --force for a trial")
    date = args.date or datetime.date.today().isoformat()
    version = args.version or next_version(date, version_of(args.previous) if args.previous else None)
    files = build(args.out, version, date, args.countries and [c.strip().lower() for c in args.countries.split(",")], args.systems.split(","), args.min_conf,
                  args.logos, args.country_packs, not args.no_json, args.logo_folder, {x.strip().upper() for x in args.without_licence.split(",") if x.strip()}, args.earlier_pictures)
    for f in files:
        if f["name"].endswith(".sqlite"):
            print(f"{f['name']}: {f['licence']}, {f['bytes'] / 1e6:.1f}MB, {f['logos']} logos, sha256 {f['sha256'][:16]}")


if __name__ == "__main__":
    main()
