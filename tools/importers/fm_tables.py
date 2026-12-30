"""FM transmitters that people read out of pages and lists, for countries whose registers have none or not all, and the places of rows that have none.

    python tools/importers/fm_tables.py ie [cc ...]        run it after the country's other importers

Reads tools/importers/fm_tables/<cc>.txt and GeoNames' file of the country (<cache>/small/geo/<CC>.zip, CC BY 4.0). Two runs give the same result.
Lines of the table, cells separated by a tab; what `src` and `site` say holds for the lines after them:
  src <id> [confirms <id>] <conf>          where the next rows are from; a second list that agrees with every one of them makes conf 2
  site <name> <region or -> <lat,lon or ~place> [tx|town] [source]   where a site is, nothing: not known; ~place: what GeoNames calls it, `~place@REGION` in that region
  <station> <MHz site[@region] [kW]|...> [key=text ...]   its transmitters. A new station has a + in front of its name, and may have lang, website, network, kind
  sites                                    forgets the sites so far: "Vejle" was a mast, from here on it is the town
  code <station> <PI> <ECC> <source>       the code all its transmitters send
  forget <station> <source> [kHz ...]      rows that were never transmitters go, but for those the table has too
  rename <old name> <new name> <source>    the same station under a new name; the old one goes into names.csv
  move <station> <source> <station>        rows of a source that belong to another station of nearly the same name (a new one: +name)
  country <key> <text>                     a line of country.yaml
  am <station> <kHz site[@region]|...>     its AM transmitters, under the last src; a row with the frequency that is less sure becomes that source's
  close <station or *> <source>            what this source still lists and the table does not is off the air: `until`
A row that is there already keeps its source when that is as sure; it gets the site, place and power it lacks. A place from elsewhere has its line in origins.csv.
Then every other row with a town and no place gets the town's centre, when GeoNames has one such town in the row's region."""
import collections
import datetime
import io
import math
import os
import re
import sys
import zipfile

from common import CACHE, db, km, plain

HERE = os.path.dirname(os.path.abspath(__file__))
TODAY = datetime.date.today().isoformat()
# GeoNames' first or second level -> ISO 3166-2, where rows have a region.
REGIONS = {"ie": (2, {"31": "WW", "30": "WX", "29": "WH", "26": "TA", "25": "SO", "24": "RN", "23": "OY", "22": "MN", "21": "MH", "20": "MO", "19": "LH", "18": "LD", "14": "LM", "15": "LS",
                      "13": "KK", "12": "KE", "11": "KY", "10": "G", "36": "G", "06": "DL", "04": "CO", "32": "CO", "03": "CE", "02": "CN", "01": "CW", "35": "D", "34": "D", "39": "D",
                      "33": "D", "42": "LK", "44": "WD"}),
           "dk": (1, {"17": "84", "18": "82", "19": "81", "20": "85", "21": "83"}),
           "nz": (1, {"E7": "AUK", "E8": "BOP", "E9": "CAN", "F1": "GIS", "F2": "HKB", "F3": "MWT", "F4": "MBH", "F5": "NSN", "F6": "NTL", "F7": "OTA", "F8": "STL", "F9": "TKI", "G1": "WKO",
                      "G2": "WGN", "G3": "WTC", "TAS": "TAS"}),
           "be": (2, {k: k for k in ("BRU", "VAN", "VBR", "VLI", "VOV", "VWV", "WBR", "WHT", "WLG", "WLX", "WNA")}),
           "se": (1, {"02": "K", "03": "X", "05": "I", "06": "N", "07": "Z", "08": "F", "09": "H", "10": "W", "12": "G", "14": "BD", "15": "T", "16": "E", "18": "D", "21": "C", "22": "S",
                      "23": "AC", "24": "Y", "25": "U", "26": "AB", "27": "M", "28": "O"}),
           "is": (1, {"38": "7", "39": "1", "40": "6", "41": "5", "42": "8", "43": "2", "44": "4", "45": "3"}),
           "no": (1, {"34": "34", "46": "46", "42": "42", "09": "18", "14": "11", "08": "15", "21": "50", "18": "55", "05": "56", "04": "33", "01": "32", "13": "31", "20": "39", "17": "40",
                      "12": "03"})}


class Places:
    def __init__(self, cc):
        self.cc, self.by = cc, collections.defaultdict(list)
        level, codes = REGIONS.get(cc, (1, {}))
        with zipfile.ZipFile(os.path.join(os.path.dirname(CACHE), "small", "geo", cc.upper() + ".zip")) as z, io.TextIOWrapper(z.open(cc.upper() + ".txt"), encoding="utf-8") as f:
            for c in (line.rstrip("\n").split("\t") for line in f):
                if c[6] not in "PTSL" or c[7] in ("PPLQ", "PPLH", "PPLW", "PPLCH"):
                    continue
                code = codes.get(c[10 if level == 1 else 11], "")
                p = dict(lat=c[4], lon=c[5], cls=c[6], people=int(c[14] or 0), region=f"{cc.upper()}-{code}" if code else "", name=c[1])
                for own, n in [(1, c[1]), (1, c[2])] + [(0, n) for n in c[3].split(",")]:
                    if plain(n) and (own, p) not in self.by[plain(n)]:
                        self.by[plain(n)].append((own, p))

    def find(self, name, region="", near=(), only="P"):
        """The one place of that name: in [region] when it is given, within 120km of the station's others when there are some. None when two are as good."""
        found = [(own, p) for own, p in self.by.get(plain(name), ()) if p["cls"] in only and (not region or not p["region"] or p["region"] in region.split())]
        found = [x for x in found if any(o for o, _ in found) <= x[0]]
        found = [p for _, p in found]
        if near and not region:
            found = [p for p in found if min(km(p, n) for n in near) < 120]
        found.sort(key=lambda p: -p["people"])
        if not found:
            return None
        best = found[0]
        far = [p for p in found[1:] if km(p, best) > 12]
        if any(best["people"] < 10 * max(p["people"], 100) for p in far):
            return None
        return best


def read(cc):
    t = dict(sites={}, rows=[], codes={}, forget=[], close=[], country=[], rename=[], move=[], am=[])
    src = second = conf = None
    with open(os.path.join(HERE, "fm_tables", cc + ".txt"), encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            c = line.split("\t")
            if c[0] == "src":
                src, second, conf = c[1], c[3] if c[2:3] == ["confirms"] else None, c[-1]
                assert conf in "123", f"{cc}.txt:{n}"
            elif c[0] == "site":
                t["sites"][plain(c[1])] = dict(zip(("name", "region", "at", "kind", "src"), c[1:] + [""] * 5))
            elif c[0] == "sites":
                t["sites"] = {}
            elif c[0] == "code":
                t["codes"].setdefault(c[1], []).append(c[2:5])
            elif c[0] == "am":
                for part in c[2].split("|"):
                    m = re.fullmatch(r"(\d{3,4}) ([^@]+)@([\w-]+)", part.strip())
                    assert m, f"{cc}.txt:{n}: {part}"
                    t["am"].append(dict(station=c[1], khz=m[1], site=m[2], region=cc.upper() + "-" + m[3], src=src, conf=conf, sites=t["sites"]))
            elif c[0] in ("forget", "close", "country", "rename", "move"):
                t[c[0]].append(c[1:])
            else:
                for part in c[1].split("|"):
                    m = re.fullmatch(r"(\d+(?:\.\d+)?)(?: ([^@]*?))?(?:@([\w-]+))?(?: ([\d.]+))?", part.strip())
                    assert m, f"{cc}.txt:{n}: {part}"
                    site, power = m[2] or "", m[4] or ""
                    if not power and not m[3]:
                        w = re.fullmatch(r"(.*) (\d*\.?\d+)", site)
                        site, power = (w[1], w[2]) if w else (site, "")
                    t["rows"].append(dict(station=c[0], khz=str(round(float(m[1]) * 1000)), site=site, region=m[3] and (cc.upper() + "-" + m[3]) or "", kw=power, src=src, second=second,
                                          conf=conf, more=c[2:], sites=t["sites"]))
    return t


def place(places, sites, r, near):
    """-> (lat, lon, kind, region, source) of a row of the table."""
    s = sites.get(plain(r["site"]))
    if s:
        region = "" if s["region"] in ("-", "") else s["region"]
        if not s["at"]:
            return "", "", "", region, ""
        if not s["at"].startswith("~"):
            lat, lon = s["at"].split(",")
            return lat, lon, s["kind"] or "tx", region, s["src"]
        name, _, where = s["at"][1:].partition("@")
        p = places.find(name, f"{r['region'] or region}" if not where else f"{places.cc.upper()}-{where}", near, "PTSL" if s["kind"] == "tx" else "P")
        kind = s["kind"] or "town"
    else:
        region, kind = "", "town"
        p = places.find(r["site"], r["region"], near)
    return (p["lat"], p["lon"], kind, region or p["region"], "geonames") if p else ("", "", "", r["region"] or region, "")


def two(v):
    return f"{float(v):.2f}" if v else ""


def main(cc):
    t, places, sources = read(cc), Places(cc), db.sources()
    db.refuse_blocked({r["src"] for r in t["rows"]} | {r["second"] for r in t["rows"] if r["second"]})
    stations, fm, lost = db.read(cc, "stations"), db.read(cc, "fm"), collections.Counter()
    taken, names = {s["id"] for s in stations}, collections.defaultdict(set)
    other = db.other_names(cc)
    for s in stations:
        for n in [s["name"]] + other.get(s["id"], []):
            if not s["until"]:
                names[plain(n)].add(s["id"])
    old = collections.defaultdict(dict)
    for o in db.read(cc, "origins"):
        if o["table"] == "fm":
            old[o["station"], o["key"]].setdefault(o["field"], []).append((o["src"], o["conf"], o["seen"], o["url"]))
    for r in fm:
        r["origin"] = {k: list(v) for k, v in old.get((r["station"], db.origin_key("fm", r)), {}).items()}

    def tell(r, field, src, conf):
        if src != r["src"] and src not in [x[0] for x in r["origin"].get(field, ())]:
            r["origin"].setdefault(field, []).append((src, conf, TODAY, ""))

    def station(name, r=None):
        new, name = name.startswith("+"), name.lstrip("+")
        ids = {name} if name in taken else names.get(plain(name), set())
        exact = {s["id"] for s in stations if s["id"] in ids and s["name"] == name}
        ids = exact if len(ids) > 1 and exact or new and "other" in (r or {}).get("more", ()) else ids
        if len(ids) == 1:
            return next(iter(ids))
        if not new or exact:
            raise SystemExit(f"{cc}: {name}: {len(ids)} stations have this name; a new one needs a + in front")
        i = db.new_id(cc, taken)
        more = dict(x.split("=", 1) for x in r["more"] if "=" in x)
        stations.append({"id": i, "kind": more.get("kind", "station"), "regional": more.get("regional", ""), "name": name, "lang": more.get("lang", ""), "website": more.get("website", ""), "conf": r["conf"], "src": r["src"], "seen": TODAY,
                         "network": more["network"] and station(more["network"]) if "network" in more else ""})
        names[plain(name)].add(i)
        print(f"{cc}: new {i} {name}")
        return i

    former = db.read(cc, "names")
    for was, name, src in t["rename"]:
        for s in stations:
            if s["name"] == was and not s["until"]:
                s.update(name=name, src=src, conf="3", seen=TODAY)
                names[plain(name)].add(s["id"])
                former.append(dict(station=s["id"], kind="former", lang=s["lang"], name=was, until="", conf="3", src=src, src2="", seen=TODAY))
    for was, src, name, *more in t["move"]:
        old, new = station(was), station(name, dict(more=["other"] + more, conf="3", src=src))
        for r in fm:
            if r["station"] == old and r["src"] == src:
                r["station"] = new
    mine, used, row_of = collections.defaultdict(list), set(), {}
    for r in t["rows"]:
        r["id"] = station(r["station"], r)
        row_of = row_of if len(row_of) == len(stations) else {s["id"]: s for s in stations}
        if int(r["conf"]) > int(row_of[r["id"]]["conf"]):  # a surer source names the station
            row_of[r["id"]].update(conf=r["conf"], src=r["src"], seen=TODAY)
    known = collections.defaultdict(list)
    for r in t["rows"]:  # first the places that are sure
        r["at"] = place(places, r["sites"], r, ())
        if r["at"][0]:
            known[r["id"]].append(dict(lat=r["at"][0], lon=r["at"][1]))
    for r in t["rows"]:
        if not r["at"][0] and r["site"]:
            r["at"] = place(places, r["sites"], r, known[r["id"]])
            if not r["at"][0]:
                lost[r["site"]] += 1
    for r in fm:
        if not r["until"]:
            mine[r["station"], r["freq_khz"]].append(r)
    count = collections.Counter()
    for r in t["rows"]:
        lat, lon, kind, region, where = r["at"]
        lat, lon = two(lat), two(lon)
        best, rank, surer = None, 9, False
        codes = {o["pi"] for o in mine[r["id"], r["khz"]] if o["pi"]}  # several: which of them this transmitter sends nobody says
        for o in mine[r["id"], r["khz"]]:
            here = o["lat"] and lat and km(o, dict(lat=lat, lon=lon)) < 3
            if id(o) in used or o["pi"] and len(codes) > 1 and not here:
                continue
            if o["lat"] and lat:
                d = km(o, dict(lat=lat, lon=lon))
                k = 0 if d < 3 else 1 if d < 25 or plain(o["site"]) == plain(r["site"]) else 9
            else:
                k = 2 if plain(o["site"]) == plain(r["site"]) else 3
                if region and o["region"] and region not in o["region"].split():
                    k += 2
            if k < rank:
                best, rank = o, k
        if best is None:
            best = dict.fromkeys(db.schema("fm")["x-columns"], "") | dict(station=r["id"], freq_khz=r["khz"], conf=r["conf"], src=r["src"], seen=TODAY, origin={})
            fm.append(best)
            count["new"] += 1
        elif int(r["conf"]) > int(best["conf"]):
            best.update(conf=r["conf"], src=r["src"])
            best["origin"] = {k: [x for x in v if x[0] != r["src"]] for k, v in best["origin"].items()}
            count["surer"] += 1
            surer = True
        used.add(id(best))
        old_at = best["lat"], best["site_kind"]
        # A place written into the table corrects a namesake elsewhere.
        moved = lat and best["lat"] and plain(r["site"]) in r["sites"] and plain(best["site"]) == plain(r["site"]) and km(best, dict(lat=lat, lon=lon)) > 25
        # The surer source names another town nearby: its own place counts, not that of the row it takes over.
        moved = moved or surer and lat and best["lat"] and best["site_kind"] == kind == "town" and km(best, dict(lat=lat, lon=lon)) > 3
        if lat and (moved or not best["lat"] or best["site_kind"] == "town" and kind == "tx" or where != "geonames" and best["src"] == r["src"]):
            best.update(lat=lat, lon=lon, site_kind=kind)
            best["origin"].pop("lat", None)
            tell(best, "lat", where or r["src"], sources[where or r["src"]] and ("3" if where != "geonames" and sources.get(where, {}).get("kind") == "regulator" else r["conf"]))
            count["placed"] += not old_at[0]
        elif best["lat"] and best["src"] == r["src"] and plain(r["site"]) in r["sites"] and not r["sites"][plain(r["site"])]["at"]:  # the table says: no place
            best.update(lat="", lon="", site_kind="")
            best["origin"].pop("lat", None)
        if r["site"] and best["site"] != r["site"] and (not best["site"] or best["src"] == r["src"] or best["lat"] == lat and lat):
            best["site"] = r["site"]
            best["origin"].pop("site", None)
            tell(best, "site", r["src"], r["conf"])
        if region and best["region"] != region and (not best["region"] or best["src"] == r["src"] or best["lat"] == lat and lat):
            best["region"] = region
            best["origin"].pop("region", None)
        if r["kw"] and (not best["erp_kw"] or best["src"] == r["src"]):
            best["erp_kw"] = r["kw"]
            tell(best, "erp_kw", r["src"], r["conf"])
        for s in (r["src"], r["second"]):
            if s:
                tell(best, "freq_khz", s, "1" if s == r["second"] or r["second"] else r["conf"])
        for pi, ecc, src in t["codes"].get(r["station"].lstrip("+"), [])[:1]:
            if not best["pi"]:
                best.update(pi=pi, ecc=ecc)
            tell(best, "pi", src, "3" if sources[src]["kind"] in ("regulator", "broadcaster") else "2")
    gone = set()
    for name, src, *khz in t["forget"]:
        i = station(name)
        gone |= {id(r) for r in fm if r["station"] == i and r["src"] == src and id(r) not in used and (not khz or r["freq_khz"] in khz)}
    # What a station's other importer has brought back in fewer words: the same transmitter, less sure and without a place.
    told = {(r["station"], r["freq_khz"]): r["conf"] for r in fm if id(r) in used and r["lat"]}
    gone |= {id(r) for r in fm if id(r) not in used and not (r["until"] or r["lat"] or r["pi"] or r["region"] and not r["conf"] == "1") and r["conf"] < told.get((r["station"], r["freq_khz"]), "0")}
    fm = [r for r in fm if id(r) not in gone]
    for name, src in t["close"]:
        i = None if name == "*" else station(name)
        listed = {r["id"] for r in t["rows"]}
        for r in fm:
            if not r["until"] and r["src"] == src and id(r) not in used and (r["station"] == i if i else r["station"] in listed):
                r["until"] = TODAY
                count["closed"] += 1
    # The towns of the other rows.
    known = collections.defaultdict(list)
    for r in fm:
        if r["lat"] and not r["until"]:
            known[r["station"]].append(r)
    for r in fm:
        if r["until"] or r["lat"] or not r["site"]:
            continue
        s = t["sites"].get(plain(r["site"]))
        lat, lon, kind, region, where = place(places, t["sites"], dict(site=r["site"], region=r["region"]), known[r["station"]])
        if not lat:
            lost[r["site"]] += 1
            continue
        r.update(lat=two(lat), lon=two(lon), site_kind=kind, region=r["region"] or region)
        r["origin"].pop("lat", None)
        tell(r, "lat", where or r["src"], "2")
        count["town"] += 1
    # That importer closed its row with the place we gave it, and wrote one without: it is one row again.
    on = {(r["station"], r["freq_khz"], r["lat"], r["lon"], r["src"]) for r in fm if r["lat"] and not r["until"]}
    fm = [r for r in fm if not (r["until"] and r["lat"] and (r["station"], r["freq_khz"], r["lat"], r["lon"], r["src"]) in on)]
    for r in fm:
        r["seen"] = r["seen"] or TODAY
    _seen(cc, fm)
    db.write(cc, "stations", stations)
    if t["rename"]:
        db.write(cc, "names", former)
    db.write(cc, "fm", fm)
    if t["am"]:
        am_rows(cc, t["am"], places, station)
    if t["country"]:
        db.write_country(cc, db.read_flat(os.path.join(db.ROOT, "data", cc, "country.yaml")) | dict(t["country"]))
    on = [r for r in fm if not r["until"]]
    print(f"{cc}: {dict(count)}, forgotten {len(gone)}; {len(on)} rows on the air, {sum(r['conf'] != '1' for r in on)} sure, {sum(bool(r['lat']) for r in on)} with a place")
    if lost:
        print("  no place:", ", ".join(f"{k} {n}" for k, n in sorted(lost.items())))


def am_rows(cc, rows, places, station):
    """The table's AM transmitters into am.csv. A row of the same station and frequency is the same one when it has no place yet or stands within 25km."""
    am, count = db.read(cc, "am"), collections.Counter()
    for r in rows:
        i = station(r["station"], r)
        lat, lon, kind, region, _ = place(places, r["sites"], r, ())
        same = [o for o in am if o["station"] == i and o["freq_khz"] == r["khz"] and not o["until"] and (not o["lat"] or not lat or km(o, dict(lat=lat, lon=lon)) < 25)]
        if same and same[0]["conf"] >= r["conf"] and same[0]["src"] != r["src"]:
            continue
        new = dict(site=r["site"], region=region, lat=two(lat), lon=two(lon), site_kind=kind if lat else "", conf=r["conf"], src=r["src"])
        if same and same[0]["lat"]:  # has a place already
            new = {k: new[k] for k in ("conf", "src")}
        o = same[0] if same else dict.fromkeys(db.schema("am")["x-columns"], "") | dict(station=i, freq_khz=r["khz"])
        if any(o[k] != v for k, v in new.items()):
            o.update(new, seen=TODAY)
        if lat and "lat" in new:
            o["origin"] = {"lat": [("geonames", r["conf"], o["seen"], "")]}
        if not same:
            am.append(o)
        count["surer or the same" if same else "new"] += 1
    db.write(cc, "am", am)
    print(f"{cc}: AM {dict(count)}")


def _seen(cc, rows):
    """A row that changed gets today's date; stationdb.write gives the unchanged ones their earlier date back."""
    columns = [c for c in db.schema("fm")["x-columns"] if c != "seen"]
    was = {tuple(r[c] for c in columns) for r in db.read(cc, "fm")}
    for r in rows:
        if tuple(r.get(c) or "" for c in columns) not in was:
            r["seen"] = TODAY


if __name__ == "__main__":
    for cc in sys.argv[1:]:
        main(cc)
