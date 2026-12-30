#!/usr/bin/env python3
"""Checks the source files. python tools/check.py [cc ...]  (no country = all of them); exit code 1 on an error.

Errors: schema, header order, sort order, ids (unique, the country's own, none lost since --base), references, chains of replaced_by, dates, band and raster, two stations with one key, files over 1MB, control characters in any text file. A PI or service id whose first digit and ECC are neither
the country's nor a neighbour's is an error, at confidence 1 a warning."""
import argparse
import csv
import io
import math
import os
import re
import sqlite3
import subprocess
import sys
import tarfile
import unicodedata
from urllib.parse import urlsplit

import refresh
import stationdb as db

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.\w+")
LATIN_LIMIT = 0x250
TEXT_FOLDERS = ("data", "docs", "licences", "tools")
TEXT_FILES = (".csv", ".json", ".md", ".py", ".sh", ".yaml", ".yml")
CONTROL = set(range(32)) - {9, 10} | {127}  # all but tab and line feed


class Report:
    def __init__(self):
        self.unread = set()  # countries with a file that could not be read
        self.errors, self.warnings = [], []

    def error(self, where, text):
        self.errors.append(f"{where}: {text}")

    def warn(self, where, text):
        self.warnings.append(f"{where}: {text}")


def problems(value, s):
    """The part of JSON Schema these schemas use; -> what is wrong, each with what the schema says the cell should be. [value]: dict of non-empty strings."""
    out = [f"{k} is empty: {s['properties'][k].get('description') or 'it must be filled'}" for k in s["required"] if not value.get(k)]
    if "anyOf" in s and not any(all(value.get(k) for k in o["required"]) for o in s["anyOf"]):
        out.append("needs one of " + ", ".join(k for o in s["anyOf"] for k in o["required"]))
    for k, v in value.items():
        rule = s["properties"].get(k)
        if rule is None:
            out.append(f"unknown key {k}")
            continue
        told = f" ({rule['description']})" if rule.get("description") else ""
        if "enum" in rule and v not in rule["enum"]:
            out.append(f"{k}={v!r}: one of {', '.join(rule['enum'][:12])}{told}")
        elif "pattern" in rule and not re.search(rule["pattern"], v):
            out.append(f"{k}={v!r}: {rule.get('description') or 'must match ' + rule['pattern']}")
        elif "maxLength" in rule and len(v) > rule["maxLength"]:
            out.append(f"{k}={v!r}: at most {rule['maxLength']} characters{told}")
        elif "x-min" in rule and not rule["x-min"] <= float(v) <= rule["x-max"]:
            out.append(f"{k}={v}: between {rule['x-min']} and {rule['x-max']}{told}")
    return out


def is_latin(text):
    """Letters of the Latin script only (accents included)."""
    return all(ord(c) < LATIN_LIMIT or "LATIN" in unicodedata.name(c, "") for c in text if c.isalpha())


def distance_km(a, b):
    la1, lo1, la2, lo2 = (math.radians(float(x)) for x in (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(min(1, math.sqrt(h)))


def overlap(a, b):
    """Do two validity periods meet?"""
    return (not a["until"] or not b["since"] or a["until"] > b["since"]) and \
           (not b["until"] or not a["since"] or b["until"] > a["since"])


def same_place(a, b, km=150):
    """Could one receiver hear both rows? Unknown places count as yes, unless the regions are known and differ."""
    if a["lat"] and b["lat"]:
        return distance_km(a, b) < km
    if a["region"] and b["region"]:
        return bool(set(a["region"].split()) & set(b["region"].split()))
    return True


def family(sid, stations):
    s = stations.get(sid)
    return (s["network"] or sid) if s else sid


def key_conflicts(cc, bearers, stations):
    """Pairs of rows with one key for different stations of different networks: [(kind, row, row)]."""
    out = []
    groups = {}
    for r in bearers["fm"]:
        if r["pi"] and not r["shared"] and cc not in ("us", "ca", "mx"):
            groups.setdefault(("fm", r["pi"]), []).append(r)
    for r in bearers["dab"]:
        groups.setdefault(("dab", r["ecc"], r["sid"]), []).append(r)
    for key, rows in groups.items():
        for i, a in enumerate(rows):
            for b in rows[i + 1:]:
                if family(a["station"], stations) == family(b["station"], stations) or not overlap(a, b):
                    continue
                if key[0] == "fm":
                    if a["freq_khz"] and b["freq_khz"] and abs(int(a["freq_khz"]) - int(b["freq_khz"])) > 50:
                        continue
                    # A row without a frequency gives way to one with (lookup step 3).
                    if bool(a["freq_khz"]) != bool(b["freq_khz"]) or not same_place(a, b):
                        continue
                elif a["eid"] != b["eid"]:
                    continue
                out.append((key[0], a, b))
    return out


def twins(bearers, stations):
    """Pairs of rows of different stations on one frequency at one site, neither with a code, a call sign or a licence number: perhaps one station twice."""
    groups = {}
    for kind in ("fm", "am"):
        for r in bearers[kind]:
            place = (r["lat"], r["lon"]) if r["lat"] else (r["region"], r["site"]) if r["site"] else None
            if place and r["freq_khz"] and not (r.get("pi") or r["callsign"] or r["facility"] or r["until"]):
                groups.setdefault((kind, r["freq_khz"], place), []).append(r)
    return [(a, b) for rows in groups.values() for i, a in enumerate(rows) for b in rows[i + 1:]
            if a["station"] != b["station"] and family(a["station"], stations) != family(b["station"], stations)]


def check_parent(rep, r, parent):
    """`network` names a network or a normal station: one level only."""
    if not parent or parent is r or parent["id"] == r["id"]:
        return
    if parent["kind"] == "relay":
        rep.error(r["_at"], f"network {parent['id']} is a relay: it cannot be a parent")
    if parent["network"]:
        rep.error(r["_at"], f"network {parent['id']} has a network of its own ({parent['network']}): name that one, there is one level only")
    if parent["until"] and not r["until"]:
        rep.error(r["_at"], f"network {parent['id']} is closed or replaced")


def check_country(cc, rep, sources, rds, unsorted_ok=False):
    folder = os.path.join(db.ROOT, "data", cc)
    where = f"data/{cc}"
    country = {}
    path = os.path.join(folder, "country.yaml")
    if not os.path.exists(path):
        rep.error(where, "no country.yaml")
    else:
        try:
            country = {k: v for k, v in db.read_flat(path).items() if v}
            wrong = problems(country, db.schema("country"))
            for problem in wrong:
                rep.error(f"{where}/country.yaml", problem)
            if wrong:
                country = {}
            elif country["code"] != cc.upper():
                rep.error(f"{where}/country.yaml", "code is not the folder's")
        except ValueError as e:
            rep.error(where, str(e))
    known = {"country.yaml", "ids.txt"}
    data, unread = {}, []  # unread: files the checks across files cannot use
    for kind in db.KINDS:
        s = db.schema(kind)
        data[kind] = []
        for path in db.files(cc, kind):
            name = os.path.basename(path)
            known.add(name)
            at = f"{where}/{name}"
            if os.path.getsize(path) > db.MAX_BYTES:
                rep.error(at, f"over 1MB: add {kind} to `split` in country.yaml, then python tools/check.py --sort {cc}")
            if (name != kind + ".csv") != (kind in country.get("split", "").split()):
                rep.error(at, f"`split` in country.yaml {'names' if name == kind + '.csv' else 'does not name'} {kind}: python tools/check.py --sort {cc}")
            raw = open(path, "rb").read()
            if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
                rep.error(at, f"save as UTF-8 without BOM, line ends LF (python tools/check.py --sort {cc} does it)")
            if raw.startswith(b"\xef\xbb\xbf"):
                unread.append(at)
                continue
            try:
                header, rows = db.read_csv(path)
            except UnicodeDecodeError:
                rep.error(at, "not UTF-8: save it again with that encoding")
                unread.append(at)
                continue
            if header != s["x-columns"]:
                rep.error(at, f"the columns must be all of these, in this order: {','.join(s['x-columns'])} (python tools/check.py --sort {cc} adds missing ones)")
                unread.append(at)
                continue
            last = None
            unsorted = False
            for n, r in enumerate(rows, 2):
                if None in r or None in r.values():
                    rep.error(f"{at}:{n}", "too many or too few cells: a comma inside a cell needs quotes around the cell")
                    unread.append(at)
                    continue
                wrong = problems({k: v for k, v in r.items() if v}, s)
                for problem in wrong:
                    rep.error(f"{at}:{n}", problem)
                if wrong:
                    if kind == "stations":
                        unread.append(at)
                    continue
                for k, v in r.items():
                    if v != v.strip() and k not in ("ps", "label", "short_label") or v != unicodedata.normalize("NFC", v):
                        rep.error(f"{at}:{n}", f"{k}: spaces around it or not NFC")
                    if EMAIL.search(v):
                        rep.error(f"{at}:{n}", f"{k}: an e-mail address")
                key = db.sort_key(r, [c for c in s["x-sort"]])
                unsorted = unsorted or (last is not None and key < last)
                last = key
                row = {c: r.get(c, "") for c in s["x-columns"]}
                row["_at"] = f"{at}:{n}"
                data[kind].append(row)
            if unsorted:
                (rep.warn if unsorted_ok else rep.error)(at, "not sorted by " + ",".join(s["x-sort"]) + " (python tools/check.py --sort " + cc + ")")
    for f in sorted(set(os.listdir(folder)) - known):
        if f != "README.md":
            rep.error(f"{where}/{f}", "unknown file")
    if unread:
        rep.error(where, f"fix this first: {', '.join(dict.fromkeys(unread))}. What the files say about each other is looked at after that")
        rep.unread.add(cc)
        return data

    stations = {}
    for r in data["stations"]:
        if r["id"] in stations:
            rep.error(r["_at"], f"id {r['id']} twice")
        if not r["id"].startswith(cc + "-"):
            rep.error(r["_at"], "id of another country")
        stations[r["id"]] = r
    for r in data["stations"]:
        for k in ("network", "replaced_by"):
            # A network may be filed in another country; that one is checked when all countries are.
            if r[k].startswith(cc + "-") and r[k] not in stations:
                rep.error(r["_at"], f"{k} {r[k]} does not exist")
            if r[k] == r["id"]:
                rep.error(r["_at"], f"{k} names itself")
        check_parent(rep, r, stations.get(r["network"]))
        if r["regional"] and r["kind"] != "network":
            rep.error(r["_at"], "regional=1 belongs on a network")
        if r["name_latin"] and not is_latin(r["name_latin"]):
            rep.error(r["_at"], "name_latin is not Latin")
        if not r["name_latin"] and not is_latin(r["name"]):
            rep.warn(r["_at"], "no name_latin")
    for i, retired in sorted(db.read_ids(cc).items()):
        if not retired:
            rep.error(f"{where}/ids.txt", f"{i}: this file holds retired ids only, each line `<id> retired`")
        elif i in stations:
            rep.error(f"{where}/ids.txt", f"{i} is retired and has a station again")
    regions = {r["code"] for r in data["regions"]}
    ensembles = {(r["ecc"], r["eid"]) for r in data["ensembles"] if r["eid"]}
    muxes = {(r["ecc"], r["mux"]) for r in data["ensembles"] if r["mux"]}
    nibbles = {(r["nibble"], r["ecc"]) for r in rds if r["country"] == cc.upper()}
    for kind, rows in data.items():
        for r in rows:
            for src in filter(None, (r.get("src"), r.get("src2"))):
                if src not in sources:
                    rep.error(r["_at"], f"source {src} has no data/_sources/{src}.yaml")
            if kind != "stations" and "station" in r and r["station"] not in stations:
                rep.error(r["_at"], f"station {r['station']} is not in stations.csv")
            if kind in ("stations", "facts") and db.is_person(r["owner"]):
                rep.error(r["_at"], "the owner looks like a private person: leave it empty")
            elif kind in ("stations", "facts") and r["owner"] and db.without_person(r["owner"]) != r["owner"]:
                rep.error(r["_at"], f"the owner names a private person: {db.without_person(r['owner'])!r}")
            for k in ("website", "url"):
                if db.untracked(r.get(k)) != r.get(k):
                    rep.error(r["_at"], f"{k}: without the tracking part: {db.untracked(r[k])}")
            if kind in ("stations", "names") and (r["name"] != " ".join(r["name"].split()) or re.search(r"& &|\ufffd", r["name"])):
                rep.error(r["_at"], f"spaces or signs in the name {r['name']!r}")
            if kind in ("fm", "am", "dab", "hd") and not r["until"] and stations.get(r["station"], {}).get("until"):
                rep.error(r["_at"], f"on the air, though its station is closed or replaced: {r['station']}")
            if r.get("since") and r.get("until") and r["since"] > r["until"]:
                rep.error(r["_at"], "since is after until")
            if bool(r.get("lat")) != bool(r.get("lon")):
                rep.error(r["_at"], "lat without lon or lon without lat")
            if r.get("lat") and r.get("region") and all(db.outside(x, r["lat"], r["lon"]) > 1 for x in r["region"].split()):
                rep.error(r["_at"], f"{r['lat']},{r['lon']} is far outside its region {r['region']}")
            if "site_kind" in r and bool(r["site_kind"]) != bool(r["lat"]):
                rep.error(r["_at"], "site_kind goes with lat and lon")
            if regions and kind != "regions":
                for code in (r.get("region") or "").split():
                    if code[:2] == cc.upper() and code not in regions:
                        rep.error(r["_at"], f"region {code} is not in regions.csv")
    if cc in ("us", "ca", "mx"):
        for r in data["fm"]:
            if r["freq_khz"] and (not 87_900 <= int(r["freq_khz"]) <= 107_900 or int(r["freq_khz"]) % 200 != 100):
                rep.error(r["_at"], f"{r['freq_khz']}kHz is no FM channel of North America (87900 to 107900, every 200)")
    if country:
        low, high, step = (int(country[k]) for k in ("fm_low_khz", "fm_high_khz", "fm_step_khz"))
        for r in data["fm"]:
            if r["freq_khz"] and (not low <= int(r["freq_khz"]) <= high or (int(r["freq_khz"]) - low) % step):
                rep.error(r["_at"], f"{r['freq_khz']}kHz is not on the band or raster of country.yaml")
        for r in data["am"]:
            if not 148 <= int(r["freq_khz"]) <= 30_000:
                rep.error(r["_at"], f"{r['freq_khz']}kHz is not AM")
        for s, kind in (("fm", "fm"), ("am", "am"), ("dab", "dab")):
            level = country[s + "_level"]
            if level not in ("none", "some", "n/a"):
                if not country.get(s + "_as_of") or not country.get(s + "_basis"):
                    rep.error(f"{where}/country.yaml", f"{s}_level={level} needs {s}_as_of and {s}_basis")
            on_air = sum(not r["until"] for r in data[kind])
            if bool(on_air) != (level not in ("none", "n/a")):
                rep.error(f"{where}/country.yaml", f"{s}_level={level} with {on_air} rows on the air: `none` means no row, `some` that nobody knows how many are missing")
    if country and any(country.get(k) for k in db.TOTAL):
        lack = [k for k in db.TOTAL[:5] if not country.get(k)]
        if lack:
            rep.error(f"{where}/country.yaml", f"an FM total needs {', '.join(lack)}")
        else:
            share = db.fm_share(cc)
            if share and share["have"] > share["total"]:
                rep.error(f"{where}/country.yaml", f"{share['have']} FM {share['unit']} here, more than fm_total={share['total']}: an old total, or one that counts something else")
            elif share and country["fm_level"] != db.level_of(share["percent"], country["fm_level"], share["whole"]):
                rep.error(f"{where}/country.yaml", f"fm_level={country['fm_level']} contradicts fm_total: {share['percent']}% is `{db.level_of(share['percent'], country['fm_level'], share['whole'])}`" + (" or `national`" if share["percent"] < 50 else ""))
    for r in data["fm"]:
        if not (r["pi"] or r["freq_khz"]):
            rep.error(r["_at"], "neither pi nor freq_khz")
        if r["pi"] and cc not in ("us", "ca", "mx"):
            if r["pi"][0] == "0":
                rep.error(r["_at"], f"PI {r['pi']} cannot be: its first digit is 0")
            elif nibbles and not r["ecc"] and r["pi"][0] not in {n for n, _ in nibbles}:
                rep.warn(r["_at"], f"PI {r['pi']}: the first digit is not one of the country's")
    # First digit and ECC name one country. A neighbour's pair may be right (Vatican Radio in Rome); any other is a slip.
    near = {cc.upper()} | {r["other"] for r in db.table("neighbours") if r["country"] == cc.upper()}
    fit = {(r["nibble"], r["ecc"]) for r in rds if r["country"] in near}
    of = {(r["nibble"], r["ecc"]): r["country"] for r in rds}
    for kind, column in (("fm", "pi"), ("dab", "sid")):
        for r in data[kind]:
            code, ecc = r[column], r["ecc"]
            # A 32-bit service id has its ECC in front and the country's digit after it.
            pair = (code[2], code[:2]) if len(code) == 8 else (code[:1], ecc)
            if code and pair[1] and nibbles and pair not in fit:
                (rep.warn if r["conf"] == "1" else rep.error)(r["_at"], f"{code} with ECC {pair[1]} is {of.get(pair, 'no country')}'s, not {cc.upper()}'s or a neighbour's")
    for r in data["ensembles"] + data["dabtx"]:
        if nibbles and r["ecc"] not in {e for _, e in nibbles}:
            rep.error(r["_at"], f"ensemble with ECC {r['ecc']}: not the country's")
        elif r["eid"] and nibbles and (r["eid"][0], r["ecc"]) not in nibbles:
            rep.warn(r["_at"], f"ensemble {r['eid']}: its first digit is not the country's")
    for r in data["dab"]:
        if r["eid"] and ensembles and r["eid"] not in {e for _, e in ensembles}:  # the ECC is the service's, which may be a neighbour's
            rep.warn(r["_at"], f"ensemble {r['ecc']} {r['eid']} is not in ensembles.csv")
    check_lost_hosts(data, rep)
    check_labels(data, rep)
    for r in data["dabtx"]:
        if (r["ecc"], r["eid"]) not in ensembles if r["eid"] else (r["ecc"], r["mux"]) not in muxes:
            rep.error(r["_at"], f"ensemble {r['ecc']} {r['eid'] or r['mux']} is not in ensembles.csv")
    for r in data["links"]:
        want = {"wikidata": r"Q\d+", "radio_browser": r"[0-9a-f-]{36}"}.get(r["kind"], r"https?://\S+")
        if not re.fullmatch(want, r["url"]):
            rep.error(r["_at"], f"kind {r['kind']} does not fit {r['url']}")
    for r in data["names"]:
        s = stations.get(r["station"])
        if r["kind"] == "short" and len(r["name"]) > 16:
            rep.error(r["_at"], "a short name has at most 16 characters")
        if r["until"] and r["kind"] != "former":
            rep.error(r["_at"], "until belongs to a former name")
        if s and r["kind"] == "former" and r["name"] == s["name"]:
            rep.error(r["_at"], "a former name that is the station's name")
    for r in data["facts"] + [r for r in data["names"] if r["kind"] == "brand"]:
        if r["conf"] == "2" and (not r["src2"] or r["src2"] == r["src"]):
            rep.error(r["_at"], "conf 2 needs two sources (src2)")
    for kind, columns in (("facts", ("station", "conf")), ("names", ("station", "kind", "lang", "name")), ("links", ("station", "kind", "url")), ("regions", ("code",)),
                          ("fm", tuple(db.schema("fm")["x-columns"][:12])), ("am", tuple(db.schema("am")["x-columns"][:9])),
                          ("dab", ("station", "sid", "ecc", "eid"))):
        seen = {}
        for r in data[kind]:
            key = tuple(r[c] for c in columns) + (r.get("since", ""),)
            if key in seen:
                rep.error(r["_at"], f"the same row as {seen[key]}")
            seen[key] = r["_at"]
    for kind, a, b in key_conflicts(cc, data, stations):
        code = "PI " + a["pi"] + " " + a["freq_khz"] if kind == "fm" else "SId " + a["sid"]
        rep.error(b["_at"], f"{code} is also {a['station']} ({a['_at']}): close one, add what separates them, or shared=1 on both (FM)")
    for a, b in twins(data, stations):
        rep.warn(b["_at"], f"{b['freq_khz']}kHz at {b['site'] or b['lat'] + ',' + b['lon']} is also {a['station']} ({a['_at']}), and neither has a code: one station twice?")
    check_origins(cc, data, rep)
    return data


def check_replaced(rep, replaced):
    """[replaced]: id -> (where, the id that took its place). A reader follows one step: the other end has to be a station that is not replaced itself."""
    for i, (at, other) in sorted(replaced.items()):
        if other in replaced:
            rep.error(at, f"replaced_by {other}, which is replaced itself (by {replaced[other][1]}): name the last one")


def ids_at(commit):
    """-> (ids with a station, retired ids) of an earlier commit, or None when git does not have it."""
    def git(*args):
        return subprocess.run(["git", "-C", db.ROOT, *args], capture_output=True)
    fork = git("merge-base", commit, "HEAD")
    if fork.returncode:
        return None
    inner = git("rev-parse", "--show-prefix").stdout.decode().strip()  # the data may lie deeper in the repository
    done = git("archive", "--format=tar", fork.stdout.decode().strip() + ":" + inner, "data")
    if done.returncode:
        return None
    stations, retired = set(), set()
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as tar:
        for m in tar:
            name = os.path.basename(m.name)
            if name == "ids.txt":
                retired |= {line.split()[0] for line in tar.extractfile(m).read().decode("utf-8").splitlines() if line.endswith(" retired")}
            elif re.fullmatch(r"stations(-[^.]+)?\.csv", name):
                stations |= {r["id"] for r in csv.DictReader(io.TextIOWrapper(tar.extractfile(m), "utf-8", newline=""))}
    return stations, retired


def check_base(rep, commit):
    """No id of the earlier commit may be gone: it still has its station, or it is retired."""
    before = ids_at(commit)
    if before is None:
        rep.error("ids", f"nothing to compare with: git has no {commit} here (git fetch origin main)")
        return
    now, retired = set(), set()
    for cc in db.countries():
        now |= {r["id"] for r in db.read(cc, "stations")}
        retired |= {i for i, gone in db.read_ids(cc).items() if gone}
    for i in sorted((before[0] | before[1]) - now - retired):
        rep.error(f"data/{i[:2]}", f"{i} is gone: a station is closed (until) or replaced (replaced_by), never dropped; taken out on purpose: `{i} retired` in ids.txt")


def check_origins(cc, data, rep):
    """origins.csv: every line has its row and field, a source we may use and no address of a closed or blocked host."""
    rows = {}
    for kind in db.ORIGIN_TABLES if data["origins"] else ():
        for r in data[kind]:
            rows.setdefault((kind, r["id"] if kind == "stations" else r["station"], db.origin_key(kind, r)), []).append(r)
    closed, seen = refused_hosts() if data["origins"] else (), {}
    for r in data["origins"]:
        found = rows.get((r["table"], r["station"], r["key"]))
        key = tuple(r[k] for k in ("table", "station", "key", "field", "src"))
        if key in seen:
            rep.error(r["_at"], f"the same line as {seen[key]}")
        seen[key] = r["_at"]
        if not found:
            rep.error(r["_at"], f"no row {r['table']} {r['station']} {r['key']!r}: it is gone or its key changed")
        elif r["field"] not in found[0] or r["field"] in db.GOES_WITH or r["field"] in ("conf", "src", "src2", "seen", "station", "id"):
            rep.error(r["_at"], f"{r['field']} is no field of {r['table']} that has a source of its own")
        elif not all(x[r["field"]] for x in found):
            rep.error(r["_at"], f"{r['field']} is empty in {found[0]['_at']}")
        if r["url"] and ((urlsplit(r["url"]).hostname or "").lower() in closed or r["url"] in closed):
            rep.error(r["_at"], f"{r['url']}: a host that refuses programs or forbids the use (docs/BLOCKED.md)")


def refused_hosts():
    """Hosts no address in origins.csv may point to. Of Wikipedia only the article itself: another one is another source."""
    return closed_hosts() | {r["address"] if db.from_wikipedia({"url": r["address"]}) else (urlsplit(r["address"]).hostname or "").lower() for r in db.blocked().values() if r["status"] in ("forbidden", "refuses-programs", "asked", "removed")}


def check_lost_hosts(data, rep):
    """A website whose domain belongs to somebody else today (data/_tables/lost_hosts.csv)."""
    lost = {r["host"] for r in db.table("lost_hosts")}
    for kind in ("stations", "facts"):
        for r in data[kind]:
            host = (urlsplit(r["website"]).hostname or "").lower().removeprefix("www.") if r["website"] else ""
            if host in lost:
                rep.error(r["_at"], f"website {host} is not the station's any more, see data/_tables/lost_hosts.csv")


def check_lost_logos(rep):
    """A logo from such a domain is the new owner's."""
    lost = {r["host"] for r in db.table("lost_hosts")}
    path = os.path.join(db.ROOT, "logos", "logos.csv")
    for r in db.read_csv(path)[1] if os.path.exists(path) else ():
        for u in (r.get("origin_url") or "", r.get("page_url") or ""):
            if (urlsplit(u).hostname or "").lower().removeprefix("www.") in lost:
                rep.error("logos/logos.csv", f"{r['station']}: {u} is not the station's any more, see data/_tables/lost_hosts.csv")


def check_labels(data, rep):
    """A service id whose label is nothing like its station's name: two stations use one code and were joined."""
    names, labels = {}, {}
    for s in data["stations"]:
        names[s["id"]] = [n for n in [s["name"], s["name_latin"]] if n]
    for r in data["names"]:
        if r["kind"] != "short" and r["station"] in names:
            names[r["station"]].append(r["name"])
    for r in data["fm"]:
        if r["ps"] and r["station"] in names:
            names[r["station"]].append(r["ps"])
    for r in data["dab"]:
        if r["label"]:
            labels.setdefault((r["station"], r["sid"]), {}).setdefault(r["label"], r["_at"])
    for (station, sid), at in labels.items():
        for g in db.groups(at):
            if not any(db.alike(x, n) for x in g for n in names.get(station, g)):
                rep.warn(at[g[0]], f"SId {sid} is labelled {' / '.join(sorted(g))}, its station {station} is called {names[station][0]}: another station's?")


# Call signs that say their country by themselves, as a word of a name or in the call sign's own cell.
CALL_SIGN = re.compile(r"(?:(?P<US>[KW][A-Z]{3})|(?P<CA>C[FHIJK][A-Z]{2}))(?:-(?:FM|AM|LP))?")
US_CALLS = {"US", "PR", "GU", "VI", "AS", "MP", "PW", "FM", "MH"}


def check_abroad(rep, everyone, sources):
    """Rows that rest on Wikipedia alone and look like another country's station: such lists often have a part on what is received from abroad.
    [everyone]: country -> its rows. A border station may be right: read the page, then take the row out or leave it."""
    air, near = {}, {(r["country"], r["other"]) for r in db.table("neighbours")}
    alone = {i for i, s in sources.items() if db.from_wikipedia(s)}
    names = {cc: {s["id"]: s for s in data["stations"]} for cc, data in everyone.items()}

    def spots(cc):
        for kind in ("fm", "am"):
            for r in everyone[cc][kind]:
                s = names[cc].get(r["station"])
                if s and r["freq_khz"]:
                    for n in {db.plain_name(x) for x in (s["name"], s["name_latin"]) if x} - {""}:
                        yield (n, kind, r["freq_khz"]), r
    for cc in everyone:
        for key, r in spots(cc):
            air.setdefault(key, {}).setdefault(cc, []).append(r)
    for cc, data in everyone.items():
        up, told = cc.upper(), set()
        if up not in db.region_boxes() and any(r["lat"] for r in data["fm"] + data["am"]):
            rep.warn(f"data/{cc}", "no box in data/_tables/region_boxes.csv: where its transmitters lie is not checked. Run tools/importers/region_boxes.py")
        for key, r in spots(cc):
            if r["src"] not in alone or r["station"] in told:
                continue
            for other, theirs in air[key].items():
                if (up, other.upper()) in near and any(_close(cc, r, other, x) for x in theirs):
                    told.add(r["station"])
                    rep.warn(r["_at"], f"{names[cc][r['station']]['name']} on {r['freq_khz']}kHz is also in {other}: {theirs[0]['station']}. Which country's is it?")
                    break
        for kind in ("fm", "am"):
            for r in data[kind]:
                if r["src"] in alone and r["lat"] and not r["region"] and db.outside(up, r["lat"], r["lon"]) > 0.5:
                    rep.warn(r["_at"], f"{r['lat']},{r['lon']} is outside the country")
        for r in data["stations"] + data["fm"] + data["am"]:
            if r["src"] not in alone:
                continue
            for word in re.findall(r"[A-Z-]{4,}", r.get("callsign") or r.get("name") or ""):
                m = CALL_SIGN.fullmatch(word)
                # A bare word in capitals may be a name; with -FM it is a call sign.
                if m and (r.get("callsign") or "-" in word) and up not in (US_CALLS if m["US"] else {"CA"}):
                    rep.warn(r["_at"], f"{word} is a call sign of {'the United States' if m['US'] else 'Canada'}")


def _close(cc, r, other, x):
    """Whether two transmitters may be one: within about 200km where both have a place, else the placed one near the other's region or country."""
    a, b = r["lat"] and (float(r["lat"]), float(r["lon"])), x["lat"] and (float(x["lat"]), float(x["lon"]))
    if a and b:
        return abs(a[0] - b[0]) < 2 and abs(a[1] - b[1]) < 2.5
    if a or b:
        q, (la, lo) = (other, a) if a else (r["region"].split()[0] if r["region"] else cc, b)
        return db.outside(q.upper(), la, lo) < 1
    ours, theirs = (db.region_boxes().get(q) for q in (r["region"].split()[0] if r["region"] else cc.upper(), x["region"].split()[0] if x["region"] else other.upper()))
    return bool(ours and theirs) and ours[0] - 1 < theirs[2] and theirs[0] - 1 < ours[2] and ours[1] - 1 < theirs[3] and theirs[1] - 1 < ours[3]


def check_tables(rep):
    codes = set()
    for r in db.table("rds_countries"):
        if not re.fullmatch(r"[1-9A-F]", r["nibble"]) or not re.fullmatch(r"[0-9A-F]{2}", r["ecc"]) or not re.fullmatch(r"[A-Z]{2}", r["country"]):
            rep.error("data/_tables/rds_countries.csv", f"bad row {r}")
        if (r["nibble"], r["ecc"]) in codes:
            rep.error("data/_tables/rds_countries.csv", f"{r['nibble']} {r['ecc']} twice")
        codes.add((r["nibble"], r["ecc"]))
    if os.path.exists(os.path.join(db.REPO, "data", "_tables", "neighbours.csv")):
        pairs = {(r["country"], r["other"]) for r in db.table("neighbours")}
        for a, b in sorted(pairs):
            if (b, a) not in pairs or a == b:
                rep.error("data/_tables/neighbours.csv", f"{a},{b} without {b},{a}")


def check_logos(rep, everyone):
    """logos/logos.csv, blocked.csv and the pictures, logos/<cc>/<first character>/<station id>[-dark].webp"""
    from build import webp_size
    folder = os.path.join(db.ROOT, "logos")
    if not os.path.isdir(folder):
        return 0
    blocked = {}
    path = os.path.join(folder, "blocked.csv")
    if os.path.exists(path):
        header, rows = db.read_csv(path)
        if header != ["hash", "station", "date"]:
            rep.error("logos/blocked.csv", "columns must be hash,station,date")
        else:
            blocked = {r["hash"][:16]: r["station"] for r in rows}
    path = os.path.join(folder, "logos.csv")
    if not os.path.exists(path):
        rep.error("logos", "no logos.csv")
        return 0
    s = db.schema("logos")
    header, rows = db.read_csv(path)
    if header != [c for c in s["x-columns"] if c in header] or not set(s["required"]) <= set(header):
        rep.error("logos/logos.csv", f"columns must be, in this order: {','.join(s['x-columns'])} (required: {','.join(s['required'])})")
        return 0
    pictures = any(re.fullmatch("[a-z]{2}", cc) and os.path.isdir(os.path.join(folder, cc)) for cc in os.listdir(folder))
    if rows and not pictures:
        rep.warn("logos", "a checkout without the pictures: only logos.csv is checked")
    listed = {}
    for n, r in enumerate(rows, 2):
        at = f"logos/logos.csv:{n}"
        if None in r or None in r.values():
            rep.error(at, "wrong number of cells")
            continue
        problem = "; ".join(problems({k: v for k, v in r.items() if v}, s))
        if problem:
            rep.error(at, problem)
            continue
        i = r["station"]
        name = db.logo_file(i, r.get("variant"))
        if name in listed:
            rep.error(at, f"the same station and variant as line {listed[name]}")
        listed[name] = n
        if i not in everyone:
            rep.error(at, f"station {i} does not exist")
        if r["hash"][:16] in blocked:
            rep.error(at, "this picture is blocked (blocked.csv)")
        path = os.path.join(folder, *name.split("/"))
        if not pictures:
            continue
        if not os.path.exists(path):
            rep.error(at, f"no file logos/{name}")
            continue
        with open(path, "rb") as f:
            data = f.read()
        size = webp_size(data)
        if not size or size[0] != size[1]:
            rep.error(f"logos/{name}", f"not a square WebP: {size}")
        if len(data) > 60_000:
            rep.warn(f"logos/{name}", f"{len(data)} bytes, over 60000")
        import hashlib
        if hashlib.sha256(data).hexdigest()[:16] in blocked:
            rep.error(f"logos/{name}", "this file is blocked (blocked.csv)")
    for cc in sorted(os.listdir(folder)):
        if not re.fullmatch("[a-z]{2}", cc) or not os.path.isdir(os.path.join(folder, cc)):
            continue  # originals/ is the logo tools' own
        for c in sorted(os.listdir(os.path.join(folder, cc))):
            if not os.path.isdir(os.path.join(folder, cc, c)):
                rep.error(f"logos/{cc}/{c}", "a picture's place is logos/<cc>/<first character of the id>/")
                continue
            for f in sorted(os.listdir(os.path.join(folder, cc, c))):
                if not re.fullmatch(rf"{cc}-{c}[0-9a-z]{{4}}(-dark)?\.(webp|svg)", f):
                    rep.error(f"logos/{cc}/{c}/{f}", "the name must be <station id>.webp or .svg, in the folder of its first character")
                elif f.endswith(".webp") and f"{cc}/{c}/{f}" not in listed:
                    rep.error(f"logos/{cc}/{c}/{f}", "not in logos.csv")
    return len(listed)


def closed_hosts():
    """Hosts whose files we do not read (data/_tables/closed_hosts.csv)."""
    return {r["host"] for r in db.table("closed_hosts")}


MOVED = {"sources": "data/_sources", "tables": "data/_tables", "importers": "tools/importers", "schema": "tools/schema", "tests": "tools/tests"}


def check_layout(rep, root):
    """A branch from before the folders moved puts new files into the old ones, where no tool looks."""
    for old, new in MOVED.items():
        if any(names for _, _, names in os.walk(os.path.join(root, old))):
            rep.error(old, f"this folder is now {new}/")


def check_sources(rep):
    out = {}
    import glob
    closed = closed_hosts()
    for path in sorted(glob.glob(os.path.join(db.ROOT, "data", "_sources", "*"))):
        name = os.path.basename(path)
        try:
            v = db.read_flat(path)
        except ValueError as e:
            rep.error("data/_sources", str(e))
            continue
        problem = "; ".join(problems({k: x for k, x in v.items() if x}, db.schema("source")))
        if problem:
            rep.error(f"data/_sources/{name}", problem)
        if name != v.get("id", "") + ".yaml":
            rep.error(f"data/_sources/{name}", "the file name is not its id")
        if db.from_wikipedia(v) and db.licence_group({"licence": "", **v}) != db.SHARE_ALIKE:
            rep.warn(f"data/_sources/{name}", "read from Wikipedia: licence must be CC-BY-SA-4.0 (the packs treat it so)")
        if db.licence_group({"licence": "", **v}) not in db.OPEN_LICENCES | set(db.LIMITED):
            rep.error(f"data/_sources/{name}", f"licence {v.get('licence')}: an open licence, CC-BY-SA-4.0, none-stated, non-commercial or terms-forbid (docs/CONTRIBUTING.md)")
        host = (urlsplit(v.get("url", "")).hostname or "").lower()
        if host in closed:
            rep.error(f"data/_sources/{name}", f"{host} is in data/_tables/closed_hosts.csv: an address for links.csv, never a source")
        out[v.get("id")] = v
    check_lost_logos(rep)
    if db.ROOT == db.REPO:
        for problem in refresh.problems(refresh.jobs(), out):
            rep.error("data/_tables/refresh.csv", problem)
        missing = refresh.without_job(refresh.jobs(), out)
        if missing:
            rep.warn("data/_tables/refresh.csv", f"no job for {len(missing)} sources: {' '.join(missing[:8])}...")
    for i, r in db.blocked().items():
        if i in out:
            rep.error(f"data/_sources/{i}.yaml", f"blocked ({r['status']}, {r['checked']}), see docs/BLOCKED.md: it must not come back")
    return out


def check_pack(path):
    """-> what is wrong with a built pack's licence: a source with a licence we do not know, one that is not open in a pack that says CC BY,
    or a row whose source the pack does not list."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        licence = con.execute("SELECT value FROM meta WHERE key='licence'").fetchone()[0]
        listed = {i: {"licence": l, "url": u} for i, l, u in con.execute("SELECT id, licence, url FROM source")}
        nobody = [h for h, in con.execute("SELECT hash FROM logo WHERE holder IS NOT NULL AND basis NOT IN ('free', 'pd-text') AND holder NOT IN (SELECT owner FROM station WHERE owner IS NOT NULL)")]
        uncredited = [h for h, in con.execute("SELECT hash FROM logo WHERE licence LIKE 'CC BY%' AND credit IS NULL")]
        lost = [i for i, in con.execute("SELECT id FROM station WHERE network IS NOT NULL AND network NOT IN (SELECT id FROM station)")]
        used = {r[0] for t in ("station", "bearer", "origin") for r in con.execute(f"SELECT DISTINCT source FROM {t}")}
    finally:
        con.close()
    out = [f"licence {licence!r} is neither CC-BY-4.0 nor mixed"] if licence not in ("CC-BY-4.0", "mixed") else []
    if lost:
        out.append(f"{len(lost)} stations name a network that is not in the pack, the first is {lost[0]}")
    out += [f"source {i} is used but not listed" for i in sorted(used - set(listed))]
    if licence == "CC-BY-4.0" and nobody:
        out.append(f"{len(nobody)} logos have a holder that no open source names, the first is {nobody[0]}")
    out += [f"logo {h} is under CC BY and has no credit" for h in uncredited]
    with open(path, "rb") as f:
        if re.search(db.__name__.encode(), f.read(), re.I):
            out.append("the project's old name is in it")
    known, kept_out = db.sources(), db.blocked()
    out += [f"source {i} may not be passed on" for i in sorted(listed) if i in kept_out or known.get(i, {}).get("redistribute") == "no"]
    for i, s in sorted(listed.items()):
        group = db.SHARE_ALIKE if db.from_wikipedia(s) else db.licence_group(s)
        if group not in db.OPEN_LICENCES | set(db.LIMITED):
            out.append(f"source {i}: licence {s['licence']} is not among the known ones (OPEN_LICENCES and LIMITED in tools/stationdb.py)")
        elif licence == "CC-BY-4.0" and group in db.LIMITED:
            out.append(f"source {i} is {s['licence']}, the pack says CC BY")
    if (licence == "CC-BY-4.0") != bool(re.search(r"^fmbassy-(open|\w\w-open)|-open\.sqlite$", os.path.basename(path))):
        out.append(f"the file name and its licence {licence} do not go together")
    return out


def check_control_characters(rep, root):
    """A word boundary or a group number written through a string that is not raw ends up as one byte: a pattern that never matches, a name with rubbish."""
    for top in TEXT_FOLDERS:
        for folder, _, names in os.walk(os.path.join(root, top)):
            for name in sorted(n for n in names if n.endswith(TEXT_FILES)):
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    lines = f.read().split(bytes([10]))
                for n, line in enumerate(lines, 1):
                    bad = CONTROL.intersection(line.removesuffix(bytes([13])))  # Windows ends its lines with one
                    if bad:
                        rep.error(f"{os.path.relpath(path, root).replace(os.sep, '/')}:{n}", "control character " + ", ".join(f"0x{b:02x}" for b in sorted(bad)))


OWN_ADDRESS = re.compile(rb"https://(?:github\.com/[\w-]+|[\w-]+\.github\.io)/FMbassy\b")  # the account is in the addresses of this repository and its page, and nowhere else
PRIVATE_PATH = re.compile(rb"(?<![A-Za-z/\\])[A-Za-z]:[/\\]{1,2}(?=[A-Za-z])(?!Windows)|(?<![\w./-])/(?:Users|home)/(?=\w)")


def private_words():
    """Names that must not get into the repository. The list itself is one of them, so it lies beside it; without it only paths are looked for."""
    path = os.environ.get("FMBASSY_PRIVATE_WORDS") or os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "private_words.txt")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [w.strip() for w in f if w.strip()]


def check_private(rep, root, words):
    """A path of somebody's computer, or a private word, in any text file."""
    listed = [re.escape(w.encode()) for w in words]
    word = re.compile(rb"(?<![A-Za-z])(?:" + b"|".join(listed) + rb")(?![a-z])", re.I) if listed else None
    for top in sorted(os.listdir(root)):
        for folder, _, names in os.walk(os.path.join(root, top)) if os.path.isdir(os.path.join(root, top)) and top not in (".git", "build") else [(root, (), [top])]:
            for name in sorted(n for n in names if n.endswith(TEXT_FILES + (".txt", ".yml", ".sh", ".html"))):
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    data = OWN_ADDRESS.sub(b"", f.read())
                for what, pattern in (("a path of a computer", PRIVATE_PATH), ("a private word", word)):
                    for m in pattern.finditer(data) if pattern else ():
                        at = f"{os.path.relpath(path, root).replace(os.sep, '/')}:{data.count(bytes([10]), 0, m.start()) + 1}"
                        rep.error(at, what)


def sort_file(path, s):
    """Rows in order, columns in the schema's; a column that is new to the file, or to some of its rows, gets empty cells. A file that cannot be
    understood (an unknown column, a row with too many cells) stays as it is, the check names it. Saved with LF and without BOM."""
    with open(path, encoding="utf-8-sig", newline="") as f:  # Excel's mark at the start goes, and its line ends
        reader = csv.DictReader(f)
        header, rows = reader.fieldnames or [], list(reader)
    if set(header) - set(s["x-columns"]) or any(None in r for r in rows):
        return
    columns = s["x-columns"]
    rows = [{c: r.get(c) or "" for c in columns} for r in rows]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, columns, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: db.sort_key(r, s["x-sort"] + s["x-columns"])))


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("country", nargs="*")
    a.add_argument("--sort", action="store_true", help="rewrite the countries' files in the right order first")
    a.add_argument("--unsorted-ok", action="store_true", help="a wrong order of rows is only a warning (pull requests)")
    a.add_argument("--base", metavar="COMMIT", help="also: every id that commit had (where the branches parted) is still there or retired")
    a.add_argument("--quiet", action="store_true", help="no warnings, only their count")
    a.add_argument("--pack", nargs="+", metavar="FILE", help="check built packs instead: no CC BY-SA source in a CC BY pack, every source listed")
    args = a.parse_args(argv)
    if args.pack:
        bad = [f"ERROR {p}: {x}" for p in args.pack for x in check_pack(p)]
        print("\n".join(bad + [f"{len(args.pack)} packs, {len(bad)} errors"]))
        return 1 if bad else 0
    ccs = [c.lower() for c in args.country] or db.countries()
    if args.sort:
        for cc in ccs:
            for kind in db.KINDS:
                for path in db.files(cc, kind):
                    sort_file(path, db.schema(kind))
                if db.files(cc, kind) and (kind in db.split_kinds(cc)) == any(os.path.basename(p) == kind + ".csv" for p in db.files(cc, kind)):
                    db.write(cc, kind, db.read(cc, kind))  # `split` was changed: in parts now, or in one
    rep = Report()
    check_layout(rep, db.ROOT)
    check_tables(rep)
    check_control_characters(rep, db.ROOT)
    check_private(rep, db.ROOT, private_words())
    sources, rds = check_sources(rep), db.table("rds_countries")
    everyone, wanted, replaced, whole = set(), [], {}, {}
    abroad, parents = [], {}  # stations whose parent is filed in another country
    for cc in ccs:
        data = check_country(cc, rep, sources, rds, args.unsorted_ok)
        parents |= {r["id"]: r for r in data["stations"]}
        abroad += [r for r in data["stations"] if r["network"] and r["network"][:2] != cc]
        whole[cc] = {k: data[k] for k in ("stations", "fm", "am")}
        everyone |= {r["id"] for r in data["stations"]}
        replaced |= {r["id"]: (r["_at"], r["replaced_by"]) for r in data["stations"] if r["replaced_by"]}
        wanted += [(r["_at"], r[k]) for r in data["stations"] for k in ("network", "replaced_by") if r[k]]
    for r in abroad:
        check_parent(rep, r, parents.get(r["network"]))
    check_replaced(rep, replaced)
    if args.base:
        check_base(rep, args.base)
    if not args.country:
        for at, i in wanted:
            if i not in everyone and i[:2] not in rep.unread:
                rep.error(at, f"{i} does not exist")
        check_logos(rep, everyone)
    check_abroad(rep, whole, sources)
    for line in ([] if args.quiet else rep.warnings):
        print("warning", line)
    for line in rep.errors:
        print("ERROR", line)
    print(f"{len(ccs)} countries, {len(rep.errors)} errors, {len(rep.warnings)} warnings")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
