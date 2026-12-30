"""Spain: transmitters of the networks whose owner keeps programs off its own pages (docs/BLOCKED.md: es-los40-emisoras), from sources that allow it.

    python tools/importers/es_alternatives.py [--dry]        after es_fm.py

1. es_alternatives.txt: Wikipedia's articles on the networks and on their local stations. Each frequency and town is looked for in the ministry's list of private FM licences:
   found there or within 30km, the row has the licence's town, place and power and confidence 2; not found, 1. A line marked `old` counts only where another source has the station on that frequency.
   A row that rests on the owner's own page gets the article as its source; the owner's page stays in origins.csv as a further one. Nothing is taken out.
2. What still rests on the owner's page: Andalusia's and Castile and León's registers name the holder; where the holder is the network's owner and a name record (RadioDNS) has the
   network on that frequency, the register is the source. Where only one private licence in Spain has the frequency of a name record, that licence says where.
3. Medium wave: the licences renewed in the Boletín Oficial del Estado of 3 October 2025. With an article that names the frequency 2; the holder alone 1.
Two networks on one licence: the one a name record speaks for, else neither. Two runs give the same result."""
import collections
import csv
import os
import re
import sys

from apac_common import distance_km
from es_fm import key, spelled
from es_licences import CREDIT, angle, licences
from euwest_es import number, rows as sheet
from euwest_lib import cached, source
from world2_lib import towns

import stationdb as db

SEEN = "2026-12-29"
HERE = os.path.dirname(os.path.abspath(__file__))
OWNER = {"es-cadenadial-emisoras", "es-radiole-emisoras"}
NAMES, LIST = "es-radiodns-names", "es-mtdfp-fm-licencias"
BOE, REGISTERS = "es-boe-onda-media", {"es-andalucia-fm": "ES-AN", "es-castillayleon-fm": "ES-CL"}
NETS, LOCAL, CITES = "es-wikipedia-networks", "es-wikipedia-local", "es-wikipedia-cites-owner"
MINE = (NETS, LOCAL, CITES)
AM_HOLDER = ("873 Santiago@GA|1116 Albacete@CM|1008 Alicante@VC|1008 Badajoz@EX|666 Barcelona@CT|1287 Burgos@CL|1260 Algeciras@AN|990 Cádiz@AN|1584 Ceuta@CE|1575 Córdoba@AN|1044 S Sebastián@PV|"
             "1602 Linares@AN|1485 Melilla@ML|1602 Cartagena@MC|1179 Logroño@RI|792 Sevilla@AN|1026 Reus@CT|1179 Valencia@VC|1044 Valladolid@CL|990 Bilbao@PV")
AM_OTHERS = {("1485", "alcoy"), ("1026", "oviedo"), ("1521", "castellon"), ("1179", "stacruztenerife"), ("1080", "coruna"), ("1539", "elche"), ("1584", "gandia"), ("1080", "granada"), ("1026", "jaen"),
             ("1026", "jerezfrontera"), ("1287", "lleida"), ("1260", "murcia"), ("1116", "pontevedra"), ("1026", "vigo"), ("1485", "zamora"), ("1602", "ontinyent")}
AM_TOWN = {"acoruna": "coruna", "cruztenerife": "stacruztenerife", "jerez": "jerezfrontera", "ontinyent": "ontinyent", "onteniente": "ontinyent", "palma": "palmamallorca"}
FORMER = {"gerona": "girona", "lerida": "lleida", "orense": "ourense", "alcoi": "alcoy", "vilanovageltru": "villanuevageltru", "cataluna": "catalunya"}


def sources():
    w = dict(licence="CC-BY-SA-4.0", kind="contribution", fetched=SEEN)
    source(NETS, "Articles on Cadena Dial, LOS40, LOS40 Classic and LOS40 Dance", "Wikipedia contributors", "https://es.wikipedia.org/wiki/Cadena_Dial", **w,
           terms="CC BY-SA 4.0. Town and frequency read from the article's list. The lists name no source of their own; the articles link the networks' sites. None cites FMLIST or FMSCAN")
    source(LOCAL, "Articles on the local stations of Cadena SER and on towns, in Spanish, Galician and Catalan", "Wikipedia contributors", "https://es.wikipedia.org/wiki/Radio_Valladolid", **w,
           terms="CC BY-SA 4.0. Town and frequency read from the article. The lists name no source of their own; some articles link the station's site. None cites FMLIST or FMSCAN")
    source(CITES, "Lists in articles that name the networks' owner as their source", "Wikipedia contributors", "https://ca.wikipedia.org/wiki/Los_40", **w,
           terms="CC BY-SA 4.0. These lists cite the owner's own pages (los40.com, cadenaser.com, cadenadial.com, radiole.com), so they are no independent source: confidence 1 on their own")
    source(BOE, "Resolución BOE-A-2025-19663: licencias de radiodifusión en onda media renovadas", "Agencia Estatal Boletín Oficial del Estado", "https://www.boe.es/boe/dias/2025/10/03/pdfs/BOE-A-2025-19663.pdf", "regulator", SEEN,
           licence="LicenseRef-ES-BOE-reutilizacion", attribution="Agencia Estatal Boletín Oficial del Estado, 2025-10-03",
           terms="Reuse allowed with the source and the date of the last update; no distortion, no suggested endorsement (boe.es, condiciones de reutilización)")


def table():
    fm, am, over, src = [], [], [], None
    for line in open(os.path.join(HERE, "es_alternatives.txt"), encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        if not line.strip() or line[0] == "#":
            continue
        if c[0] == "src":
            src = (c[1], c[2], "old" in c[3:])
            continue
        if c[0] == "over":
            over += [(c[1], *cell.split(" ", 1)) for cell in c[2].split("|")]
            continue
        to, name, cells = (am, c[1], c[2]) if c[0] == "am" else (fm, c[0], c[1])
        for cell in cells.split("|"):
            m = re.fullmatch(r"([\d.]+) (~?)(.+)@(\w\w)", cell)
            to.append(dict(name=name, khz=round(float(m[1]) * (1 if to is am else 1000)), area=bool(m[2]), town=m[3], region="" if m[4] == "AD" else "ES-" + m[4], src=src[0], url=src[1], old=src[2]))
    return fm, am, over


def word(t):
    k = key(t)
    return FORMER.get(k, k)


def main(dry=False):
    count, notes, far = collections.Counter(), [], []
    if not dry:
        sources()
    stations, fm, am = db.read("es", "stations"), db.read("es", "fm"), db.read("es", "am")
    told = db.told("es", "fm")
    for r in fm:
        r["origin"] = told(r)
    ids = {}
    for s in stations:
        if not s["until"]:
            ids.setdefault(s["name"], s["id"])
    nets = {ids[n] for n in ("Cadena Dial", "Radiolé") if n in ids}
    before = sum(r["src"] in OWNER and not r["until"] for r in fm)
    lic = {k: [x for x in v if x["service"] == "local"] for k, v in licences().items()}
    where = collections.defaultdict(list)
    for t in towns("es"):
        for n in {t[0], *t[1]}:
            where[word(n)].append(t)

    def middle(e):
        for t in where.get(word(e["town"]), ()):
            if e["region"] and db.outside(e["region"], t[2], t[3]) < 0.05:
                return t[2], t[3]
        return None

    def spot(x):
        return (float(x["lat"]), float(x["lon"])) if x.get("lat") else None

    def licence(e):
        here = [x for x in lic.get(e["khz"], ()) if x["region"] == e["region"]]
        if e["area"]:
            at, own = middle(e), spot(here[0]["place"]) if len(here) == 1 else None
            return here[0] if len(here) == 1 and not (at and own and distance_km(*at, *own) > 60) else None
        fit = [x for x in here if word(x["town"]) == word(e["town"])]
        at = middle(e)
        if len(fit) != 1 and at:
            near = sorted((distance_km(*at, *spot(x["place"])), i) for i, x in enumerate(here) if spot(x["place"]))
            fit = [here[near[0][1]]] if near and near[0][0] <= 30 else []
        return fit[0] if len(fit) == 1 else None

    entries, am_entries, areas = table()
    over = {(ids.get(n), k, t) for n, k, t in areas}
    # Rows taken over in an earlier run that es_pages.py has brought back under the owner's name for the area.
    back = [r for r in fm if r["src"] in OWNER and not r["until"] and (r["station"], r["freq_khz"], r["site"]) in over
            and any(o["src"] in MINE and o["station"] == r["station"] and o["freq_khz"] == r["freq_khz"] and r["src"] in [x[0] for x in o["origin"].get("freq_khz", ())] for o in fm)]
    fm = [r for r in fm if not any(r is b for b in back)]
    records = {(r["station"], int(r["freq_khz"])) for r in fm if r["freq_khz"] and r["pi"] and not r["until"]}
    jobs = {}
    for e in entries:
        x = licence(e)
        e["at"] = middle(e)
        jobs.setdefault((e["name"], e["khz"], id(x) if x else (e["region"], word(e["town"]))), dict(lic=x, told=[]))["told"].append(e)
    claims = collections.defaultdict(set)
    for (name, khz, _), j in jobs.items():
        if j["lic"]:
            claims[id(j["lic"])].add(name)
    taken = {s["id"] for s in stations} | set(db.read_ids("es"))
    used, taken_over = set(), []

    def recorded(name, khz):
        return (ids.get(name), khz) in records

    def tell(r, field, *lines):
        have = r["origin"].setdefault(field, [])
        have[:0] = [x for x in lines if x[0] not in [h[0] for h in have]]

    def put_place(r, x, at, name="", force=False):
        """The licence's place, or the middle of the town, into a row that has none of its own."""
        own = r["src"] in MINE or force
        if x:
            p = {**{c: "" for c in ("lat", "lon", "site_kind", "erp_kw")}, **x["place"]}
            if r["site"] == "" or own:
                r["site"] = name if word(x["town"]) == word(name) else spelled(x["town"], x["region"], spot(p))
                r["origin"].pop("site", None)
                tell(r, "site", (LIST, "3", SEEN, ""))
            if r["region"] != x["region"]:
                r["region"] = x["region"]
                r["origin"].pop("region", None)
                tell(r, "region", (LIST, "3", SEEN, ""))
            if p["lat"] and r["site_kind"] != "tx":
                r.update(lat=p["lat"], lon=p["lon"], site_kind="tx")
                r["origin"].pop("lat", None)
            if p["lat"] and (r["lat"], r["lon"]) == (p["lat"], p["lon"]):
                r["origin"].pop("lat", None)
                tell(r, "lat", (LIST, "3", SEEN, ""))
            if p["erp_kw"] and r["erp_kw"] in ("", p["erp_kw"]):
                r["erp_kw"] = p["erp_kw"]
                r["origin"].pop("erp_kw", None)
                tell(r, "erp_kw", (LIST, "3", SEEN, ""))
        elif at and not r["lat"]:
            r.update(lat=f"{at[0]:.2f}", lon=f"{at[1]:.2f}", site_kind="town")
            tell(r, "lat", ("geonames", "2", SEEN, ""))

    def hand_over(r, src, url, conf="2"):
        """A row that rested on the owner's page rests on [src]; the owner's page stays as a further origin."""
        was = r["src"], r["conf"], r["seen"], ""
        r.update(src=src, conf=conf)
        r["origin"].pop("pi", None)
        if r["pi"]:
            tell(r, "pi", (NAMES, "2", SEEN, ""))
        tell(r, "freq_khz", (src, conf, SEEN, url), was)

    def found(name, khz, x, e):
        """The station's row of this transmitter."""
        at, best = (spot(x["place"]) if x else None) or e["at"], (9999, None)
        for r in fm:
            if r["until"] or r["station"] != ids.get(name) or r["freq_khz"] != str(khz) or id(r) in used:
                continue
            near = r["lat"] and at and distance_km(*at, float(r["lat"]), float(r["lon"])) < 60
            if r["region"] and e["region"] not in r["region"].split() and not near and word(e["town"]) not in word(r["site"]):
                continue
            if r["lat"] and at:
                rank = distance_km(*at, float(r["lat"]), float(r["lon"]))
                if rank > 60:
                    if r["src"] not in OWNER or r["site_kind"] != "town" or r["region"] != e["region"] or rank > 130:
                        continue
                    rank = 500 + rank  # the owner's name is an area, which GeoNames took for a town
            else:
                rank = 100 if r["region"] else 200 if r["site"] else 300 + (not r["pi"].startswith("E2"))
            if rank < best[0]:
                best = rank, r
        return best[1]

    order = sorted(jobs.items(), key=lambda kv: (all(e["old"] for e in kv[1]["told"]), all(e["src"] == CITES for e in kv[1]["told"]), not kv[1]["lic"], kv[0][1], kv[0][0]))
    for (name, khz, _), j in order:
        x, tells = j["lic"], sorted(j["told"], key=lambda e: (e["old"], MINE.index(e["src"])))
        e, says = tells[0], f"{name} {khz / 1000:.1f} {tells[0]['town']}"
        r = found(name, khz, x, e)
        if not r and not e["region"]:  # Andorra: only the rows that are here already
            continue
        if not r and e["old"] and not recorded(name, khz):
            count["old article, nobody else says it"] += 1
            continue
        if x and middle(e) and spot(x["place"]) and distance_km(*middle(e), *spot(x["place"])) > 20 and word(x["town"]) != word(e["town"]):
            far.append(f"{says} -> {x['town']} {distance_km(*middle(e), *spot(x['place'])):.0f}km")
        rival = {n for n in claims[id(x)] if n != name} if x else set()
        if rival and not recorded(name, khz):
            notes.append(f"two on one licence, left out: {says} / {', '.join(rival)}")
            count["another network on the licence"] += 1
            continue
        if x and not r:
            p = spot(x["place"])
            other = next((o for o in fm if not o["until"] and o["freq_khz"] == str(khz) and o["station"] != ids.get(name) and (
                p and o["lat"] and distance_km(*p, float(o["lat"]), float(o["lon"])) < 8 or o["region"] == x["region"] and o["site"] and word(o["site"]) == word(x["town"]))), None)
            if other:
                notes.append(f"licence has another station, left out: {says} / {next(s['name'] for s in stations if s['id'] == other['station'])} ({other['src']})")
                count["another station on the licence"] += 1
                continue
        lines = [(t["src"], "1" if t["src"] == CITES else "2" if x else "1", SEEN, t["url"]) for t in {t["src"]: t for t in reversed(tells)}.values()]
        lines.sort(key=lambda o: MINE.index(o[0]))
        if x:
            lines.append((LIST, "3", SEEN, ""))
        if r:
            used.add(id(r))
            before_ = r["src"], bool(r["lat"])
            if r["src"] in OWNER and e["src"] != CITES:
                taken_over.append((name, str(khz), r["site"]))
                hand_over(r, e["src"], e["url"])
                count["owner's rows with an article as source"] += 1
                if not x:
                    r["site"] = e["town"]
            elif r["src"] in OWNER:
                count["owner's rows, article cites the owner"] += 1
            elif r["src"] not in MINE:
                count[f"confirmed ({'name record' if r['src'] == NAMES else 'other source'})"] += 1
            tell(r, "freq_khz", *lines)
            if not x and not r["site"]:
                r["site"] = e["town"]
                tell(r, "site", (e["src"], "1", SEEN, e["url"]))
                if not r["region"]:
                    r["region"] = e["region"]
                    tell(r, "region", (e["src"], "1", SEEN, e["url"]))
            if x and not r["site"] or not r["region"] or r["src"] in MINE or not r["lat"]:
                put_place(r, x, e["at"] if word(r["site"]) == word(e["town"]) else None, e["town"])
            if r["lat"] and not before_[1]:
                count["given a place"] += 1
            continue
        at = spot(x["place"]) if x else e["at"]
        other = None if x or not at else next((o for o in fm if not o["until"] and o["station"] != ids.get(name) and o["freq_khz"] == str(khz) and o["lat"] and distance_km(*at, float(o["lat"]), float(o["lon"])) < 45), None)
        if other:
            notes.append(f"no licence here, and another station is heard there, left out: {says} / {next(s['name'] for s in stations if s['id'] == other['station'])} ({other['src']})")
            count["another station there"] += 1
            continue
        same = next((o for o in fm if not o["until"] and o["station"] == ids.get(name) and o["freq_khz"] == str(khz) and o["lat"] and at and distance_km(*at, float(o["lat"]), float(o["lon"])) < 40), None)
        if same:
            count["same transmitter, named by another town"] += 1
            continue
        if name not in ids:
            i = ids[name] = db.new_id("es", taken)
            taken.add(i)
            stations.append({**dict.fromkeys(db.schema("stations")["x-columns"], ""), "id": i, "kind": "station", "name": name, "lang": "es", "languages": "es", "conf": "2", "src": e["src"], "seen": SEEN})
            count["new stations"] += 1
        conf = "2" if x and e["src"] != CITES else "1"
        r = {**dict.fromkeys(db.schema("fm")["x-columns"], ""), "station": ids[name], "freq_khz": str(khz), "region": e["region"], "site": e["town"], "conf": conf, "src": e["src"], "seen": SEEN, "origin": {}}
        tell(r, "freq_khz", *lines)
        put_place(r, x, e["at"], e["town"])
        fm.append(r)
        used.add(id(r))
        count[f"new, confidence {conf}"] += 1

    # 2. what still rests on the owner's page alone
    left = [r for r in fm if r["src"] in OWNER and not r["until"] and r["station"] in nets]
    holders = collections.defaultdict(list)
    a, c = cached("dl", "lead", "and_com.xls"), cached("dl", "lead", "cyl.csv")
    for src, table_ in (("es-andalucia-fm", sheet(a)), ("es-castillayleon-fm", list(csv.reader(open(c, encoding="iso-8859-15"), delimiter=";")))):
        for t in table_:
            if len(t) > 3 and "ESPAÑOLA DE RADIODIFUSI" in str(t[3]).upper():
                holders[round(number(t[2]) * 1000)].append((src, REGISTERS[src], str(t[1]).strip()))
    for r in left:
        k = int(r["freq_khz"])
        if not r["pi"]:
            continue
        here = [h for h in holders.get(k, ()) if h[1] in r["region"].split()]
        xs = [x for x in lic.get(k, ()) if here and x["region"] == here[0][1] and word(x["town"]) == word(here[0][2])] if len(here) == 1 else []
        src = here[0][0] if xs else ""
        if not xs and len(lic.get(k, ())) == 1 and (not r["region"] or lic[k][0]["region"] in r["region"].split()):
            xs, src = lic[k], NAMES
        p = spot(xs[0]["place"]) if len(xs) == 1 else None
        if len(xs) != 1 or r["lat"] and p and distance_km(*p, float(r["lat"]), float(r["lon"])) > 60:
            continue
        hand_over(r, src, "")
        put_place(r, xs[0], None, force=True)
        count["owner's rows, " + ("register of holders" if src in REGISTERS else "name record and the only licence")] += 1

    # 3. medium wave
    told_am = db.told("es", "am")
    for r in am:
        r["origin"] = told_am(r)
    posts = {}
    with open(os.path.join(os.path.dirname(cached()), "byhand", "es", "es_am.csv"), encoding="utf-8-sig") as f:
        for t in csv.DictReader(f):
            if t["service"].startswith("gestion"):
                lat, lon = angle(t["latitude"] or ""), angle(t["longitude"] or "")
                k = AM_TOWN.get(key(t["station_name_as_listed"]), key(t["station_name_as_listed"]))
                posts[t["frequency_khz"], k] = (f"{lat:.2f}", f"{lon:.2f}") if lat and lon is not None else ("", "")
    holder = {}
    for cell in AM_HOLDER.split("|"):
        m = re.fullmatch(r"(\d+) (.+)@(\w\w)", cell)
        holder[m[1], AM_TOWN.get(key(m[2]), key(m[2]))] = (m[2], "ES-" + m[3])
    say = {}
    for e in am_entries:
        k = str(e["khz"]), AM_TOWN.get(key(e["town"]), key(e["town"]))
        if k not in say or MINE.index(e["src"]) < MINE.index(say[k]["src"]):
            say[k] = e
    for k in sorted({*say, *holder}):
        e = say.get(k)
        if k not in posts:
            notes.append(f"medium wave, no such licence, left out: {k}")
            continue
        boe = k in holder or k in AM_OTHERS
        if any(r["station"] == ids["Cadena SER"] and r["freq_khz"] == k[0] and (r["lat"], r["lon"]) == posts[k] for r in am):
            continue
        town, region = (e["town"], e["region"]) if e else holder[k]
        conf = "2" if e and e["src"] != CITES else "1"
        r = {**dict.fromkeys(db.schema("am")["x-columns"], ""), "station": ids["Cadena SER"], "freq_khz": k[0], "region": region, "site": {"S Sebastián": "San Sebastián", "Santiago": "Santiago de Compostela"}.get(town, town),
             "lat": posts[k][0], "lon": posts[k][1], "site_kind": "tx" if posts[k][0] else "", "conf": conf, "src": e["src"] if e else BOE, "seen": SEEN, "origin": {}}
        tell(r, "freq_khz", *([(e["src"], conf, SEEN, e["url"])] if e else []), *([(BOE, "3", SEEN, "")] if boe else []))
        if r["lat"]:
            tell(r, "lat", ("es-mtdfp-om", "3", SEEN, ""))
        am.append(r)
        count[f"medium wave, confidence {conf}"] += 1

    for n in ("Cadena Dial", "Radiolé"):  # for es_alternatives.txt
        new = [f"{k} {t}" for m, k, t in taken_over if m == n and (ids[n], k, t) not in over]
        if new:
            print(f"over\t{n}\t" + "|".join(new))
    for n in notes:
        print("  ", n)
    print(dict(count))
    print("licence of another town than the article's:", "; ".join(far))
    on = [r for r in fm if not r["until"]]
    rest = [r for r in on if r["src"] in OWNER]
    print("rows on the owner's page alone:", before, "->", len(rest), "| rows of the seven networks:", sum(r["station"] in {ids.get(n) for n in ("Cadena Dial", "Radiolé", "Cadena SER", "LOS40", "LOS40 Classic", "LOS40 Dance", "LOS40 Urban", "SER+")} for r in on))
    for r in rest:
        print("   still:", r["freq_khz"], r["region"], r["site"], r["pi"])
    if not dry:
        source("es-mtdfp-om", "Estaciones de onda media en gestión indirecta", "Ministerio para la Transformación Digital y de la Función Pública", "https://digital.gob.es/telecomunicaciones-infraestructuras-digitales/areas-interes/espectro-radioelectrico/servicio-radiodifusion-sonora-tv",
               "regulator", "2026-12-28", licence="LicenseRef-ES-MTDFP-reuse", obtained="hand", attribution=CREDIT, terms="Reuse allowed, also commercial, with the credit line and the date of the last update; no distortion, no suggested endorsement (nota legal of digital.gob.es)")
        db.write("es", "stations", stations)
        db.write("es", "fm", fm)
        db.write("es", "am", am)


if __name__ == "__main__":
    main("--dry" in sys.argv)
