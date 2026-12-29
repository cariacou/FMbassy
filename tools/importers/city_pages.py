"""The national networks' transmitters by town, from the frequency pages of the stations themselves: France, Spain, Italy, Netherlands.

    python tools/importers/city_pages.py fr es it nl [--dry]        after the country's other importers; a second run changes nothing

Reads <cache>/gaps/city/. The town is where the page says the frequency is received; Onda Cero, Europa FM and Melodía FM give a position with it.
- A row we have on the frequency in that town or province gets the place and confidence 3. A row without any place takes the first town, the others are added with its code.
- Spain: a frequency that a RadioDNS file gives without a town, and that Wikipedia's list of Madrid gives the same station, is in Madrid when the ministry has a licence there (2).
- Italy: a row that names only a province stands at its capital, marked as a town, when it is the station's only frequency there: several belong to valleys nobody names. Wikipedia's list of Rome is a second source beside the magazines (2) and names the hill."""
import collections
import csv
import html
import io
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fm_places import km  # noqa: E402
from nordeast_lib import source  # noqa: E402
from own_pages import text  # noqa: E402

import stationdb as db  # noqa: E402

ROOT = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache")
D, SEEN = os.path.join(ROOT, "gaps", "city"), "2026-12-29"
MHZ = r"(8[789]|9\d|10[0-7])[.,](\d)\d?"
HILLS = {"Monte Cavo": (41.75, 12.71), "Monte Mario": (41.92, 12.45), "Monte Gennaro": (42.06, 12.81)}

# Masts of the public broadcaster near large cities, by the position of the article about the mountain or the tower.
MASTS = {"Collserola": (41.42, 2.11), "Archanda": (43.27, -2.92), "Sollube": (43.37, -2.76), "Izaña": (28.30, -16.51), "Jaizquíbel": (43.35, -1.85), "Musara, la": (41.25, 1.03), "Monte Toro": (39.98, 4.11), "Sierra Lujar": (36.82, -3.41)}
SITES = ("es-wikipedia-sites", "Articles about mountains and towers with transmitters", "Wikipedia contributors", "https://es.wikipedia.org/wiki/Torre_de_Collserola")


def page(name):
    return open(os.path.join(D, name + ".html"), encoding="utf-8", errors="replace").read()


def khz(a, b="0"):
    return int(a) * 1000 + int(b or 0) * 100


def france():
    """[(station, town, None, kHz, source)]"""
    if "À Paris 89 FM" in text(page("rfi_capter")):
        yield "RFI", "Paris", None, 89000, RFI
    t = text(page("p_tsf2"))
    for town, a, b in re.findall(r"([A-ZÀ-Ý][A-ZÀ-Ý' -]+) : " + MHZ, t[t.index("Fréquences AMIENS") + 11:]):
        yield "TSF Jazz", town, None, khz(a, b), TSF
    t = text(page("fg"))
    for town, a, b in re.findall(r"([A-ZÀ-Ý][\w'’ -]+?) : " + MHZ, t[t.index(" En FM ") + 7:t.index("RADIO FG.", t.index(" En FM "))]):
        departments = r"^(?:Bouches-du-Rhône|Calvados|Corse|Côte-d'Or|Doubs|Haute-Garonne|Ille-et-Vilaine|Isère|Loir-et-Cher|Loiret|Lot-et-Garonne|Marne|Meurthe-et-Moselle|Oise|Pas-de-Calais|Puy-de-Dôme|"
        departments += r"Hautes-Pyrénées|Pyrénées-Orientales|Bas-Rhin|Savoie|Haute-Savoie|Paris(?= Paris)|Seine-Maritime|Seine-et-Marne|Somme|Tarn-et-Garonne|Var|Vienne|Haute-Vienne) "
        yield "Radio FG", re.sub(departments, "", town.strip()), None, khz(a, b), FG
    t = text(page("nova"))
    for town, a, b in re.findall(r"([A-ZÀ-Ý][^\d,|]+?) FM " + MHZ + " MHz", t[t.index("DAB+ Abbeville"):t.index("Sélectionnez une ville")]):
        yield "Radio Nova", re.sub(r"^.*DAB\+ |^MHz ", "", town).strip(), None, khz(a, b), NOVA


def spain():
    for name, file, src in (("Onda Cero", "atres_oc_2", ONDA), ("Europa FM", "atres_eu_3", EUROPA), ("Melodía FM", "atres_melodia", MELODIA)):
        for s in json.load(open(os.path.join(D, file + ".json"), encoding="utf-8")):
            at = s["ubication"].get("location") or {}
            at = (at["lat"], at["lon"]) if at.get("lat") else None
            town = (s["ubication"].get("town") or s["name"]).strip()
            for a, b in re.findall(MHZ, s["frequency"] or ""):
                yield name, town, at, khz(a, b), src
            for f in s["frequencies"]:
                for a, b in re.findall(MHZ, f["frequency"] or "") if f.get("frequencyType") == "FM" else ():
                    yield name, re.sub(r"\s+", " ", f["name"]).strip(), None, khz(a, b), src


def italy():
    for name, file, src in (("R101", "mset_r101", R101), ("Radio Monte Carlo", "mset_rmc", RMC), ("Virgin Radio", "mset_virgin", VIRGIN)):
        for t in json.load(open(os.path.join(D, file + ".json"), encoding="utf-8")).values():
            for f in (t["answer"] or {}).values():
                m = re.fullmatch(r"(8[789]|9\d|10[0-7])(?:[.,](\d)\d?)?", str(f).strip())
                if m:
                    yield name, t["name"], None, khz(m[1], m[2]), src, "IT-" + t["province"]


def netherlands():
    for name, file, src in (("Radio 538", "538", R538), ("Radio 10", "radio10", R10), ("Sky Radio", "sky", SKY)):
        for town, a, b in re.findall(r"<td[^>]*>\s*(?:<p>)?\s*([^<\d][^<]+?)\s*(?:</p>)?\s*</td>\s*<td[^>]*>\s*(?:<p>)?\s*(\d{2,3})(?: ?[.,](\d)\d?)?(?: fm)?\s*(?:</p>)?\s*</td>", page(file), re.I):
            if 88 <= int(a) <= 107:
                yield name, html.unescape(town), None, khz(a, b), src


TSF, FG, NOVA = (("fr-" + i, t, p, u) for i, t, p, u in (("tsfjazz-frequences", "Fréquences", "TSF Jazz", "https://www.tsfjazz.com/frequences"), ("radiofg-frequences", "Fréquences FM et DAB", "Radio FG", "https://www.radiofg.com/pages/frequences"),
                                                         ("nova-frequences", "Les fréquences", "Radio Nova", "https://www.nova.fr/les-frequences?mode=fm")))
RFI = ("fr-rfi-capter", "Comment capter RFI", "Radio France Internationale", "https://www.rfi.fr/fr/capter-rfi")
ONDA, EUROPA, MELODIA = (("es-" + i, "Frecuencias", p, u) for i, p, u in (("ondacero-frecuencias", "Onda Cero", "https://www.ondacero.es/frecuencias/"), ("europafm-frecuencias", "Europa FM", "https://www.europafm.com/frecuencias/"),
                                                                       ("melodiafm-frecuencias", "Melodía FM", "https://www.melodia-fm.com/frecuencias/")))
R101, RMC, VIRGIN = (("it-" + i, "Frequenze per località", p, u) for i, p, u in (("r101-frequenze", "R101", "https://www.r101.it/come-ascoltarci/"),
                     ("radiomontecarlo-frequenze", "Radio Monte Carlo", "https://www.radiomontecarlo.net/scopri-come-ascoltare-radio-monte-carlo-sui-vari-dispositivi/"), ("virginradio-frequenze", "Virgin Radio", "https://www.virginradio.it/come-ascoltarci/")))
R538, R10, SKY = (("nl-" + i, "Radiofrequenties", p, u) for i, p, u in (("538-frequenties", "Radio 538", "https://www.538.nl/radio/frequenties"), ("radio10-frequenties", "Radio 10", "https://www.radio10.nl/radio/frequenties"),
                                                                    ("skyradio-frequenties", "Sky Radio", "https://www.skyradio.nl/radio/frequenties")))
ROME = ("it-wikipedia-en-rome", "List of radio stations in Rome", "Wikipedia contributors", "https://en.wikipedia.org/wiki/List_of_radio_stations_in_Rome")
MADRID = ("es-wikipedia-en-madrid", "List of radio stations in Spain (FM band in Madrid)", "Wikipedia contributors", "https://en.wikipedia.org/wiki/List_of_radio_stations_in_Spain")
PAGES = {"fr": france, "es": spain, "it": italy, "nl": netherlands}
APART = {"fr": 40, "es": 40, "it": 40, "nl": 55}


class Towns:
    def __init__(self, cc):
        self.by = collections.defaultdict(list)
        with zipfile.ZipFile(os.path.join(ROOT, "core", "gn", "raw", cc.upper() + ".zip")) as z:
            for line in io.TextIOWrapper(z.open(cc.upper() + ".txt"), encoding="utf-8"):
                c = line.rstrip("\n").split("\t")
                if c[6] == "P" and c[7] not in ("PPLH", "PPLQ", "PPLW", "PPLX"):
                    for n in {c[1], *c[3].split(",")}:
                        if n:
                            self.by[db.plain_name(n)].append((int(c[14] or 0), float(c[4]), float(c[5]), c[1]))

    def find(self, name, near=()):
        """(name, lat, lon) of the town: the only one, or the largest when it is far larger."""
        name = {"Den Bosch": "'s-Hertogenbosch", "The Hague": "Den Haag"}.get(name, name)
        for n in [name, *re.split(r" ?/ ?|, | \(| y | - ", name)]:
            some = sorted(set(self.by.get(db.plain_name(n), ())), reverse=True)
            some = [s for i, s in enumerate(some) if not i or km(s[1:3], some[0][1:3]) > 12]
            if some and (len(some) == 1 or some[0][0] >= 5000 and some[0][0] >= 5 * some[1][0]):
                return name, some[0][1], some[0][2]
        return None


def located(r):
    return (float(r["lat"]), float(r["lon"])) if r.get("lat") else None


def shown(name):
    return name if not name.isupper() else re.sub(r"[^\W\d_]+", lambda m: m[0].capitalize() if len(m[0]) > 2 or not m.start() else m[0].lower(), name)


def main(cc, dry):
    stations, fm, count = db.read(cc, "stations"), db.read(cc, "fm"), collections.Counter()
    by_name = {s["name"]: s for s in stations if not s["until"]}
    towns = Towns(cc)
    told = collections.defaultdict(lambda: collections.defaultdict(list))
    for o in db.read(cc, "origins"):
        if o["table"] == "fm":
            told[o["station"], o["key"]][o["field"]].append((o["src"], o["conf"], o["seen"], o["url"]))
    rows = collections.defaultdict(list)
    for r in fm:
        if not r["until"]:
            rows[r["station"], r["freq_khz"]].append(r)
    used = {}

    def better(r, src, conf, site=None, at=None, kind="town", at_src=None):
        origin = {k: list(v) for k, v in told[r["station"], db.origin_key("fm", r)].items()}
        for f in ("pi", "ps", "erp_kw", "region", "lat"):  # what the page does not say is still the other source's
            if r.get(f) and f not in origin and r["src"] and r["src"] != src[0]:
                origin[f] = [(r["src"], r["conf"], r["seen"], "")]
        if r["conf"] < conf or r["src"] == src[0]:
            r.update(conf=conf, src=src[0], seen=SEEN)
            if len(src) > 1:
                used[src[0]] = src
        if at and not r.get("lat"):
            r.update(lat=f"{at[0]:.2f}", lon=f"{at[1]:.2f}", site_kind=kind, site=r.get("site") or site)
            origin["lat"] = [(at_src or "geonames", "2" if not at_src else conf, SEEN, "")]
        r["origin"] = origin

    for name, town, at, k, src, *region in PAGES[cc]():
        s = by_name.get(name)
        if not s:
            count["no station " + name] += 1
            continue
        if s["conf"] != "3":
            s.update(conf="3", src=src[0], seen=SEEN)
            used[src[0]] = src
        found = towns.find(shown(town))
        place = at or found and found[1:]
        here = rows[s["id"], str(k)]
        near = [r for r in here if place and located(r) and km(located(r), place) < APART[cc]]
        same = near or [r for r in here if not located(r) and (r["site"] and db.plain_name(r["site"]) == db.plain_name(town) or region and region[0] in r["region"].split())]
        bare = [r for r in here if not located(r) and not r["site"] and not r["region"]]
        site = shown(town) if at or not found else found[0]
        if same:
            for r in same:
                better(r, src, "3", site, place, at_src=src[0] if at else None)
            count["confirmed"] += 1
        elif bare:
            better(bare[0], src, "3", site, place, at_src=src[0] if at else None)
            bare[0]["site"] = site
            count["a frequency without a town gets it"] += 1
        else:
            if not place:
                count["town not found"] += 1
                continue
            r = dict(station=s["id"], freq_khz=str(k), region=region[0] if region else "", site=site, site_kind="town", lat=f"{place[0]:.2f}", lon=f"{place[1]:.2f}", conf="3", src=src[0], seen=SEEN,
                     origin={"lat": [(src[0], "3", SEEN, "") if at else ("geonames", "2", SEEN, "")]})
            fm.append(r)
            here.append(r)
            used[src[0]] = src
            count["added"] += 1
    if cc == "es":
        madrid(by_name, rows, fm, stations, better, count)
        for r in fm:
            if r["src"] == "es-rne-frecuencias" and r["site"] in MASTS and not r["lat"] and not r["until"]:
                better(r, (r["src"],), r["conf"], None, MASTS[r["site"]], "tx", SITES[0])
                used[SITES[0]] = SITES
                if r["site"] == "Monte Toro":  # Menorca, whatever region the broadcaster's list puts it in
                    r["region"] = "ES-IB"
                count["RNE: at its mast"] += 1
    if cc == "it":
        rome(by_name, rows, better, count)
        rtl(by_name["RTL 102.5"], towns, rows, fm, count)
        capitals(towns, fm, told, count)
    print(cc, dict(count))
    if dry:
        return
    for i, title, who, url in used.values():
        wiki = "wikipedia" in i
        source(i, title, who, url, "contribution" if wiki else "broadcaster", SEEN, **(dict(licence="CC-BY-SA-4.0", terms="CC BY-SA 4.0. Frequencies, stations and sites read from the list") if wiki else {}))
    db.write(cc, "stations", stations)
    db.write(cc, "fm", fm)


NEW = {"esRadio": "talk", "Radio Marca": "sport", "Radio Intereconomía": "finance", "Los 40 Dance": "top-40", "Los 40 Urban": "hip-hop", "Radio Inter": "talk", "Loca FM": "other-music", "SER+": "talk", "Radio Intercontinental": "talk",
       "Decisión Radio": "talk", "Vaughan Radio": "education", "Sol Radio": ""}  # Wikipedia names them and the ministry has their licence


def madrid(by_name, rows, fm, new, better, count):
    """Wikipedia's band of Madrid, where the station says itself that it uses the frequency and the ministry has a licence for it in Madrid."""
    licensed = {}
    with open(os.path.join(ROOT, "byhand", "es", "es_fm.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if "Madrid" in r["region"] and (r["service"] == "local" and r["municipality_or_town"] in ("MADRID", "POZUELO ALARCON", "MEJORADA CAMPO") or "TORRESPAÑA" in r["station_name_as_listed"]):
                m = re.match(r"(\d+)\.?(\d)?", r["frequency_mhz"])
                p = [re.match(r"(\d+)[NW](\d\d)(\d\d)", r[c]) for c in ("latitude", "longitude")]
                at = (int(p[0][1]) + int(p[0][2]) / 60 + int(p[0][3]) / 3600, -(int(p[1][1]) + int(p[1][2]) / 60 + int(p[1][3]) / 3600)) if all(p) else (40.42, -3.66)
                licensed[khz(m[1], m[2])] = at, r["erp_horizontal"]
    t = text(page("w_en_spain"))
    t = t[t.index("47 radio stations in Madrid"):t.index("English-language radio stations [ edit ] Name")]
    ours = {"RNE Radio Nacional": "Radio Nacional", "RNE Radio 5": "Radio 5", "RNE Radio 3": "Radio 3", "RNE Radio Clásica": "Radio Clásica", "Los 40 Classic": "LOS40 Classic", "Los 40": "LOS40", "Los 40 Dance": "LOS40 Dance",
            "MegaStar FM": "MegaStarFM", "Cadena COPE": "COPE"}
    for a, b, name in re.findall(MHZ + r" : (.+?)(?= \d{2,3}\.\d :|$)", t):
        s, k = by_name.get(ours.get(name.strip(), name.strip())), khz(a, b)
        if not s and k in licensed and name.strip() in NEW:
            s = by_name[name.strip()] = dict(id=db.new_id("es", {x["id"] for x in by_name.values()} | {x["station"] for x in fm}), kind="station", name=name.strip().replace("Los 40", "LOS40"), lang="es", languages="es", conf="2", src=MADRID[0],
                                             seen=SEEN, genre=NEW[name.strip()])
            new.append(s)
        if not s or k not in licensed:
            count["Madrid: " + ("not ours: " + name if not s else "no licence: " + name)] += 1
            continue
        at, _ = licensed[k]
        here = rows[s["id"], str(k)]
        near = [r for r in here if located(r) and km(located(r), at) < 40 or not located(r) and (re.search("Madrid|Torrespaña|Pozuelo|Mejorada", r["site"]) or r["region"] == "ES-MD")]
        bare = [r for r in here if not located(r) and not r["site"] and not r["region"]]
        if not near and not bare:
            near = [dict(station=s["id"], freq_khz=str(k), region="ES-MD", site="", lat="", conf="1", src="", seen=SEEN, until="", pi="")]
            fm.append(near[0])
            here.append(near[0])
        if near or bare:
            r = (near or bare)[0]
            better(r, MADRID, "2", "Madrid", at, "tx", "es-mtdfp-fm-licencias")
            count["Madrid: had" if near else "Madrid: a frequency without a town gets it"] += 1
        else:
            count["Madrid: nothing beside it: " + name] += 1


def rome(by_name, rows, better, count):
    t = text(page("w_en_rome"))
    t = t[t.index("Description 87.600") + 12:]
    at = None
    for m in re.finditer(r"(\d{2,3})\.(\d)00 (.+?)(?= \d{2,3}\.\d00 |$)", t):
        hill = next((h for h in HILLS if h in m[3]), None)
        for name, s in by_name.items():
            if m[3].startswith(name + " ") or m[3].startswith(name + " Italia ") or name == "Radiofreccia" and m[3].startswith("Radio Freccia "):
                for r in rows[s["id"], str(khz(m[1], m[2]))]:
                    if "IT-RM" in r["region"].split() and r["region"].count("IT-") <= 3:
                        at = HILLS.get(hill)
                        if at and r["conf"] == "1":  # the magazines' place is the town they name
                            r.update(lat="", lon="", site="", site_kind="")
                        better(r, ROME, "2", hill, at, "tx", ROME[0])
                        count["Rome"] += 1


def rtl(s, towns, rows, fm, count):
    """Its 102.5MHz is on so many hills that the magazine's provinces run into one another: a row a province. RTL's own RadioDNS file has the frequency (2)."""
    with open(os.path.join(ROOT, "gaps", "it", "qm_frequenze-rtl-102-5-elenco-completo.md"), encoding="utf-8") as f:
        t = f.read()
    region = {x["name"]: "IT-" + x["province"] for x in json.load(open(os.path.join(D, "mset_r101_towns.json"), encoding="utf-8"))}
    here = rows[s["id"], "102500"]
    for town in sorted(set(re.findall(r"- \*\*([^*]+)\*\*: FM [^\n;]*?102\.5 (?:e|MHz)", t))):
        at = towns.find(town)
        if at and town in region and not any(region[town] in r["region"].split() or located(r) and km(located(r), at[1:]) < 25 for r in here):
            r = dict(station=s["id"], pi="5218", ecc="E0", freq_khz="102500", region=region[town], site=town, site_kind="town", lat=f"{at[1]:.2f}", lon=f"{at[2]:.2f}", conf="2", src="it-quotidianomotori", seen=SEEN,
                     origin={"pi": [("it-radiodns-names", "2", SEEN, "")], "lat": [("geonames", "2", SEEN, "")]})
            fm.append(r)
            here.append(r)
            count["RTL 102.5 at 102.5MHz"] += 1


def capitals(towns, fm, told, count):
    names = {}
    for t in json.load(open(os.path.join(D, "mset_r101_towns.json"), encoding="utf-8")):
        found = [x for x in towns.by.get(db.plain_name(t["name"]), ())]
        if found and db.outside("IT-" + t["province"], *max(found)[1:3]) == 0:
            names["IT-" + t["province"]] = max(names.get("IT-" + t["province"], (0,)), max(found)[:3] + (t["name"],))
    here = collections.defaultdict(set)
    for r in fm:
        if not r.get("until"):
            for x in (r.get("region") or "").split():
                here[r["station"], x].add(r["freq_khz"])
    for r in fm:
        c = names.get(r.get("region") or "")
        if c and len(here[r["station"], r["region"]]) == 1 and not r.get("lat") and not r.get("site") and not r.get("until"):
            origin = r.get("origin") or {k: list(v) for k, v in told[r["station"], db.origin_key("fm", r)].items()}
            r.update(site=c[3], site_kind="town", lat=f"{c[1]:.2f}", lon=f"{c[2]:.2f}", origin={**origin, "lat": [("geonames", "2", SEEN, "")]})
            count["at the capital of its province"] += 1


if __name__ == "__main__":
    for c in [a for a in sys.argv[1:] if not a.startswith("--")]:
        main(c, "--dry" in sys.argv)
