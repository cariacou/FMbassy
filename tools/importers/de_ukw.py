"""Germany: single FM transmitters. The state media authorities' own pages say who is on which frequency where (3); German Wikipedia's list of all transmitters
gives site, position and power. A row of that list alone is not taken: it needs an official source, or one of our rows of confidence 3, with the same programme on the same
frequency in the same state (2 for a further site, and the place of the row we have).

    python tools/importers/de_ukw.py [--dry]        after de_medienanstalten.py and de_dns.py

Reads <cache>/gaps/de/: blm_*.html (Bavaria, a page a station), tlm_*.html (Thuringia, a page a site), hsh.json (Hamburg and Schleswig-Holstein, the data of the map), nlm_*.pdf (Lower Saxony),
br_*.json (the Bavarian broadcaster's answers by postcode), heffh.html, slmhf.html, mv.html, and <cache>/gaps/de_wp.json (the list of Wikipedia as rows)."""
import collections
import glob
import html
import json
import os
import re
import sys

from apac_common import distance_km
from euwest_lib import source

import stationdb as db

SEEN = "2026-12-29"
CACHE = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps")
WIKI = "de-wikipedia-ukw"
LAND = {"Baden-Württemberg": "BW", "Bayern": "BY", "Berlin": "BE", "Brandenburg": "BB", "Bremen": "HB", "Hamburg": "HH", "Hessen": "HE", "Mecklenburg-Vorpommern": "MV", "Niedersachsen": "NI", "Nordrhein-Westfalen": "NW",
        "Rheinland-Pfalz": "RP", "Saarland": "SL", "Sachsen": "SN", "Sachsen-Anhalt": "ST", "Schleswig-Holstein": "SH", "Thüringen": "TH"}
F = r"(?:8[7-9]|9\d|10[0-7])[.,]\d{1,2}"


def bare(n):
    n = n.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]", "", n)


# Another writing -> our station's name, both bare()
NAMES = {
    "harmony.fm": "80er-Radio harmony", "harmony": "80er-Radio harmony", "RTL Radio 104.6": "104.6 RTL", "104.6 RTL Berlins Hitradio": "104.6 RTL", "Welle Nord": "NDR 1 Welle Nord", "Radio TEDDY Hessen": "Radio TEDDY",
    "Ostseewelle": "Ostseewelle HIT-RADIO Mecklenburg-Vorpommern", "Ostseewelle Ost": "Ostseewelle HIT-RADIO Mecklenburg-Vorpommern", "Ostseewelle West": "Ostseewelle HIT-RADIO Mecklenburg-Vorpommern",
    "Radio Nordseewelle Ostfriesland": "Radio Nordseewelle", "R.SH Radio Schleswig-Holstein": "R.SH", "Radio Schleswig-Holstein": "R.SH", "Radio Bob! rockt Schleswig-Holstein": "RADIO BOB! Schleswig-Holstein",
    "HIT RADIO FFH": "HIT RADIO FFH", "Hit-Radio Antenne 1": "HITRADIO ANTENNE 1", "MDR Kultur": "MDR KULTUR", "MDR Aktuell": "MDR AKTUELL", "rbb Inforadio": "rbb24 Inforadio", "Inforadio": "rbb24 Inforadio", "rbb radio3": "radio3",
    "rbb Fritz": "Fritz", "rbb radioeins": "radioeins", "Dlf Kultur": "Deutschlandfunk Kultur", "WDR 1 live": "1LIVE", "1 Live": "1LIVE", "BR 24": "BR24", "Radio Frankfurt 95.1": "Radio Frankfurt",
    "RPR 1.": "RPR1.", "Rock Antenne Hessen": "ROCK ANTENNE", "Radio F.R.E.I.": "Radio F.R.E.I.", "ENERGY Nürnberg": "ENERGY Nürnberg", "Vogtland Radio": "VOGTLAND RADIO", "Radio Bob!": "RADIO BOB!",
    "Radio Bob": "RADIO BOB!", "Freie Radio Wartburg": "Wartburg-Radio 96,5", "Gong FM": "gong FM", "Charivari Regensburg": "Radio Charivari Regensburg", "Charivari Rosenheim": "Radio Charivari Rosenheim", "Charivari Würzburg": "Radio Charivari Würzburg",
    "Galaxy Aschaffenburg": "Radio Galaxy Aschaffenburg", "Galaxy Landshut": "Radio Galaxy Landshut", "Galaxy Mittelfranken": "Radio Galaxy Mittelfranken", "Galaxy Rosenheim": "Radio Galaxy Rosenheim",
    "Radio Galaxy Oberfranken": "Galaxy Oberfranken", "Radio Galaxy Amberg/Weiden": "Galaxy Amberg/Weiden", "Radio Galaxy Ingolstadt": "Galaxy Ingolstadt", "Gong 96.3": "Radio Gong 96.3", "Radio Arabella": "Radio Arabella München",
    "Radio Lora": "Radio LORA München", "Meer": "Meer Radio", "Sputnik": "MDR SPUTNIK", "rbb Kultur": "radio3", "rbbKultur": "radio3", "SR 2 Kulturradio": "SR kultur", "SR 2": "SR kultur", "Radio Seefunk Bodensee": "das neue radio seefunk",
    "Radio Seefunk Hochrhein": "das neue radio seefunk", "Radyo Metropol FM Südwest": "METROPOL FM", "Radyo Metropol FM": "METROPOL FM", "Radio Metropol FM": "METROPOL FM", "TOP FM Ost": "Radio TOP FM", "Radio X-Mix e.V.": "radio x",
    "Radio RFM": "RundFunk Meissner", "Radio Horeb (München)": "Radio Horeb", "Radio Gong": "Radio Gong Schweinfurt", "hsf Studentenradio e. V.": "hsf Studentenradio", "Radio RheinWelle 92,5": "Radio Rheinwelle",
    "unserRadio Deggendorf": "unserRadio Deggendorf", "Kiel.FM - OK Kiel": "Kiel FM", "Lübeck.FM - OK Lübeck": "Lübeck FM", "WDR 1Live": "1LIVE", "Radio Primaton": "Radio PrimaTon", "Radio Gong 106,9": "RADIO GONG Würzburg",
    "Radio Gong Würzburg": "RADIO GONG Würzburg", "gong fm": "gong FM", "Klassik": "Klassik Radio", "7 max neo": "max neo", "Hitradio RT1": "HITRADIO RT1 Augsburg", "Radio Charivari 98,6": "98.6 charivari", "Radio ISW": "Inn-Salzach-Welle", "Unser Radio": "unserRadio Passau",
    "Radio Horeb München": "Radio Horeb", "Tide 96,0": "TIDE", "Ostseewelle Hit-Radio MV": "Ostseewelle HIT-RADIO Mecklenburg-Vorpommern", "Energy München 93.3": "ENERGY München",
    "Radio Gong 97,1": "Gong 97,1", "Kiss FM": "98.8 KISS FM", "Star FM STAR–FM–": "STAR FM", "maximal Radio Niederbayern (Radio Trausnitz)": "Maximal RADIO Niederbayern", "Hitradio RT1 Neuburg": "HITRADIO RT1 Neuburg-Schrobenhausen"}
SAME = {bare(a): bare(b) for a, b in NAMES.items()}


def text(t):
    t = re.sub(r"<(script|style|svg).*?</\1>", "", t, flags=re.S)
    return re.sub(r"(\| )+", "| ", re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " | ", t))))


def khz(t):
    return round(float(t.replace(",", ".")) * 1000)


def files(pattern):
    for p in sorted(glob.glob(os.path.join(CACHE, "de", pattern))):
        with open(p, encoding="utf-8", errors="replace") as f:
            yield os.path.basename(p), f.read()


def pdf(name):
    import pypdfium2
    d = pypdfium2.PdfDocument(os.path.join(CACHE, "de", name))
    return "\n".join(d[i].get_textpage().get_text_range() for i in range(len(d))).replace("\r", "")


def official():
    """[(states, programme, kHz, place, source, (lat, lon) or None)]"""
    out = []
    for name, t in files("blm_*.html"):
        title = re.sub(r"<[^>]+>", "", (re.search(r"<h1[^>]*>(.*?)</h1>", t, re.S) or [0, ""])[1])
        part = re.search(r"\| UKW: \|(.*?)(?:Zusätzlich|Karte Vergr|DAB|Zahlen und Fakten|Kabel)", text(t))
        for place, f in re.findall(r"([^|]*?)[ |:]*(" + F + r")\s*MHz", part[1] if part else ""):
            out.append((("BY",), html.unescape(title).strip(), khz(f), re.sub(r"^\W+", "", place).strip(" -:,"), "de-blm-sendersuche", None))
    towns = {"".join(c for c in bare(name[4:-5]) if not c.isdigit()) for name, _ in files("tlm_*.html")}
    for name, t in files("tlm_*.html"):
        x = text(t)
        title = html.unescape(re.sub(r"<[^>]+>", "", (re.search(r"<title>(.*?)(?: [-|–]| &)", t) or [0, ""])[1])).strip()
        x, table, rest = x.partition("| Region | Senderstandort | Frequenz |")            # a station's page; else a site's
        for site, f in re.findall(r"\| (?:Region|Raum) [^|]* \| ([^|]{2,45}?) \| (" + F + r") MHz", "|" + rest):
            out.append((("TH",), title, khz(f), site.strip(), "de-tlm-frequenzkarte", None))
        for who, f, where in re.findall(r"\| ([^|]{2,45}?) \| (" + F + r") MHz(?: \| [\d.,]+ k?W)?(?: - ([^|]*?))? \|", "" if table else x):
            if bare(who) not in towns and not who.startswith("UKW"):
                out.append((("TH",), who.strip(), khz(f), (where or "").strip() or name[4:-5], "de-tlm-frequenzkarte", None))
    lines = [x.strip() for x in pdf("blm.pdf").split("\n") if x.strip()]
    who = None
    for a, b in zip(lines, lines[1:] + [""]):
        if b.startswith("Einwohner"):
            who = a
        m = re.fullmatch(r"(.+?)(?: [AB])? (" + F + r") MHz", a)
        if m and who:
            out.append((("BY",), who, khz(m[2]), m[1], "de-blm-frequenzen", None))
        elif not m and not a.startswith("Einwohner") and not b.startswith("Einwohner"):
            who = None
    with open(os.path.join(CACHE, "de", "hsh.json"), encoding="utf-8") as f:
        for site in json.load(f)["transmitters"]["radio"]:
            for p in site["frequencies"]:
                f_ = (p["frequencies"].get("ukw") or "") if isinstance(p["frequencies"], dict) else ""
                if re.fullmatch(F, f_) and not p["title"].startswith("DR P"):
                    out.append((("HH", "SH", "NI", "MV"), p["title"], khz(f_), p["customLocation"] or site["title"], "de-mahsh-frequenzkarte", None if p["customLocation"] else (site["position"]["lat"], site["position"]["lng"])))
    for name, who in (("nlm_ffn.pdf", "radio ffn"), ("nlm_r21.pdf", "RADIO 21")):
        for place, f in re.findall(r"^(\D[^\n]*?)\s+(" + F + r") MHz\s+[\d.,]+ kW", pdf(name), re.M):
            out.append((("NI", "HB"), who, khz(f), place.strip(), "de-nlm-frequenzen", None))
    for who, place, f in re.findall(r"^(Radio \S+|\S+(?: \S+)??) ([A-ZÄÖÜ][^\n]*?)\s+(" + F + r") MHz\s+[\d.,]+ kW", pdf("nlm_lok.pdf"), re.M):
        out.append((("NI", "HB"), who, khz(f), place.strip(), "de-nlm-frequenzen", None))
    seen = set()
    for name, t in files("br_*.json"):
        for p in json.loads(t)["programs"]:
            for r in p["regionsWithServices"]:
                for s in r["services"]:
                    for n in s["networkParameters"] if s["serviceType"] == "UKW" else ():
                        f_ = re.search(F, n["description"] or "")
                        place = re.sub(r"^Senderstandort:\s*", "", n["networkName"] or "")
                        if f_ and len(place) < 40 and (p["program"], f_[0], place) not in seen:
                            seen.add((p["program"], f_[0], place))
                            out.append((("BY",), p["program"], khz(f_[0]), place, "de-br-frequenzsuche", None))
    for name, t in files("heffh.html"):
        for who, place, f in re.findall(r"\| (Radio [^|]{3,30}|Freies Radio Kassel|RundFunk Meissner|freies [^|]{3,30}) \| (?:(?!UKW).)*?UKW \(([^-–]+?)\s*[-–]\s*(" + F + r") MHz", text(t)):
            out.append((("HE",), who.strip(), khz(f), place, "de-hessen-nkl", None))
    return out


# Station -> its own pages about reception, <cache>/gaps/de/own_*.html
PAGES = {"bigFM": "own_bigFM_*.html", "RPR1.": "own_RPR1_*.html", "Ostseewelle HIT-RADIO Mecklenburg-Vorpommern": "own_Ostseewelle_*.html", "ANTENNE THÜRINGEN": "own_ANTENNE_THUERINGEN_*.html", "R.SA": "own_R_SA_*.html", "Schlager Radio": "own_Schlager_Radio_*.html",
         "radio TOP 40": "own_radio_TOP_40_*.html", "Rockland Radio": "own_Rockland_Radio_*.html", "94,3 rs2": "own_rs2*.html", "DASDING": "own_DASDING*.html", "80er-Radio harmony": "own_harmony_*.html", "planet radio": "own_planet_*.html",
         "Berliner Rundfunk 91.4": "own_Berliner*.html", "RADIO 21": "own_Radio_21_*.html", "105'5 Spreeradio": "own_Spree_*.html"}


def own_pages():
    """{(station's name, kHz)}: the frequencies a station names on its own page, without reading what town belongs to which."""
    return {(name, khz(f)) for name, pattern in PAGES.items() for _, t in files(pattern) for f in re.findall(r"(?<![\d.,])" + F + r"(?!\d)", re.sub("<[^>]+>", " ", re.sub(r"<(script|style|svg).*?</\1>", "", t, flags=re.S)))}


def deutschlandradio():
    """[(state or "", kHz)] of the two programmes' brochure of May 2020: by town, so without the site."""
    import pypdfium2
    out, d = set(), pypdfium2.PdfDocument(os.path.join(CACHE, "de", "dlf.pdf"))
    for i in range(len(d)):
        t = d[i].get_textpage().get_text_range()
        head, found, body = t.partition("MHz MHz")
        lands = [LAND[x] for x in LAND if re.search(r"^\s*" + x + r"\s*$", head, re.M)]
        if found:
            out |= {(x, khz(f)) for f in re.findall(F, body) for x in lands or [""]}
    return out


def berlin():
    """{(programme, kHz)} that can be received somewhere in Berlin and Brandenburg: the authority's lists by postcode. Without the site, and with the neighbours' stations."""
    out = set()
    for p in glob.glob(os.path.join(CACHE, "de", "mabb_*.pdf")):
        out |= {(name.strip(), khz(f)) for f, name in re.findall(r"(" + F + r")MHz - ([^\n]+)", pdf(os.path.basename(p)))}
    return out


def degrees(t):
    m = re.match(r"(\d+)°(\d+)'(\d+)\s*N\s+(\d+)°(\d+)'(\d+)\s*O", t)
    return tuple(round(int(m[i]) + int(m[i + 1]) / 60 + int(m[i + 2]) / 3600, 4) for i in (1, 4)) if m else None


def wiki():
    """[(state, programme, kHz, site, (lat, lon), kW)]"""
    with open(os.path.join(CACHE, "de_wp.json"), encoding="utf-8") as f:
        return [(LAND[r[2]], re.sub(r"\s*[\[(].*", "", r[1]).strip(" ?"), khz(r[0]), re.sub(r"\s*\(.*?\)", "", r[3]), degrees(r[4]), r[5].replace(",", ".")) for r in json.load(f) if r[2] in LAND and r[1]]


def main(dry=False):
    count = collections.Counter()
    stations, fm = db.read("de", "stations"), db.read("de", "fm")
    fm = [r for r in fm if r["src"] not in {s[0] for s in SOURCES}]       # its own rows are made anew, the stations stay
    placed = {(o["station"], o["key"]) for o in db.read("de", "origins") if o["table"] == "fm" and o["field"] in ("site", "lat") and o["src"] in {s[0] for s in SOURCES}}
    for r in fm:
        if (r["station"], db.origin_key("fm", r)) in placed:
            r.update(site="", site_kind="", lat="", lon="", erp_kw="")
    active = {r["id"]: r for r in stations if not r["until"]}
    fm_on = [r for r in fm if not r["until"] and r["station"] in active]
    known = collections.defaultdict(list)
    for i, r in active.items():
        known[bare(r["name"])].append(i)
    for r in db.read("de", "names"):
        if r["station"] in active:
            known[bare(r["name"])].append(r["station"])
    family = {i: r["network"] if r["network"] in active else i for i, r in active.items()}

    def find(name, loose=True):
        """Our station for a programme's name; a regional edition we do not have falls to its network."""
        n = bare(name)
        n = SAME.get(n, n)
        if n in known:
            return known[n][0]
        words = name.split(" ") if loose else []
        for cut in range(len(words) - 1, 0, -1):
            n = bare(" ".join(words[:cut]))
            n = SAME.get(n, n)
            if len(n) > 2 and n in known:
                return known[n][0]
        return None

    taken = {r["id"] for r in stations} | set(db.read_ids("de"))
    proof = collections.defaultdict(list)       # (state, kHz, family) -> our rows or official entries
    for r in fm_on:
        if r["freq_khz"] and r["conf"] == "3":
            for code in r["region"].split() or ["DE-" + v for v in LAND.values()]:
                proof[code[3:], int(r["freq_khz"]), family[r["station"]]].append(r)
    old_list, by_town = set(), set()
    new_names, entries = {}, official()
    count["official entries"] = len(entries)
    told = []
    for lands, name, k, place, src, at in entries:
        name = next((b for a, b in NAMES.items() if bare(a) == bare(name)), name)
        i = find(name, False)
        if not i:
            i = db.new_id("de", taken)
            taken.add(i)
            active[i] = {**{c: "" for c in db.schema("stations")["x-columns"]}, **dict(id=i, kind="station", name=name[:80], lang="de", languages="de", conf="3", src=src, seen=SEEN)}
            stations.append(active[i])
            known[bare(name)].append(i)
            family[i] = i
            new_names[i] = name
        told.append((lands, i, k, place, src, at))
    sites = collections.defaultdict(list)       # (kHz, family) -> Wikipedia's rows
    unknown = collections.Counter()
    in_berlin = {(bare(re.sub(r"^[\d.,]+ ", "", n)), k) for n, k in berlin()}
    for land, name, k, site, at, kw in wiki():
        i = find(name) or find(re.sub(r"^[\d.,]+ ", "", name), False)
        if not i and land in ("BE", "BB") and (bare(re.sub(r"^[\d.,]+ ", "", name)), k) in in_berlin:
            title = re.sub(r"^[\d.,]+ ", "", name)
            i = find(title, False)
        if not i and land in ("BE", "BB") and (bare(re.sub(r"^[\d.,]+ ", "", name)), k) in in_berlin:
            i = db.new_id("de", taken)
            taken.add(i)
            active[i] = {**{c: "" for c in db.schema("stations")["x-columns"]}, **dict(id=i, kind="station", name=title, lang="de", languages="de", conf="3", src="de-mabb-frequenzliste", seen=SEEN)}
            stations.append(active[i])
            known[bare(title)].append(i)
            known[bare(name)].append(i)
            family[i] = i
            new_names[i] = title
        if not i:
            unknown[name] += 1
            continue
        sites[k, family[i]].append(dict(land=land, station=i, site=site, at=at, kw=kw, used=False))

    def near(place, w):
        a, b = bare(place), bare(w["site"])
        return bool(a) and (a[:6] == b[:6] or a[:6] in b)

    def put(r, w, src):
        """Site, position and power of Wikipedia's row [w] into our row [r]."""
        w["used"] = True
        r.update(site=w["site"][:80], site_kind="tx", lat=f"{w['at'][0]:.2f}", lon=f"{w['at'][1]:.2f}", region=" ".join(["DE-" + w["land"]] + [x for x in r["region"].split() if x != "DE-" + w["land"]]))    # its own first
        if re.fullmatch(r"\d+(\.\d+)?", w["kw"]) and not r["erp_kw"]:
            r["erp_kw"] = w["kw"]
        r.setdefault("origin", {}).update({c: [(WIKI, "1", SEEN, "")] for c in ("site", "lat", "erp_kw") if r[c]})

    def row(i, k, land, conf, src):
        r = {**{c: "" for c in db.schema("fm")["x-columns"]}, **dict(station=i, freq_khz=str(k), region="DE-" + land if land else "", conf=conf, src=src, seen=SEEN)}
        twin = next((x for x in fm_on if x["station"] == i and x["pi"]), None)     # the programme's one code
        if twin and len({x["pi"] for x in fm_on if x["station"] == i and x["pi"]}) == 1:
            r.update(pi=twin["pi"], ecc=twin["ecc"], ps="")
            r["origin"] = {"pi": [(twin["src"], twin["conf"], twin["seen"], "")]}
        fm.append(r)
        fm_on.append(r)
        return r

    for land, k in deutschlandradio():
        for name in ("Deutschlandfunk", "Deutschlandfunk Kultur"):
            for x in [land] if land else LAND.values():
                old_list.add((x, k, family[known[bare(name)][0]]))
    for name, k in berlin():
        i = find(name) or find(re.sub(r"^[\d.,]+ ", "", name), False)
        if i:
            old_list |= {(x, k, family[i]) for x in ("BE", "BB")}
            by_town.add((k, family[i]))
    sited = {(k, family[known[bare(name)][0]]) for name, k in own_pages() if bare(name) in known}
    # 1. What the authorities say
    for lands, i, k, place, src, at in told:
        fam = family[i]
        w = [w for w in sites[k, fam] if w["land"] in lands and w["at"]]
        w = next((x for x in w if near(place, x) and not x["used"]), None) or next((x for x in w if at and distance_km(*at, *x["at"]) < 25 and not x["used"]), None) or (w[0] if len(w) == 1 and not w[0]["used"] else None)
        have = [r for r in fm_on if family[r["station"]] == fam and r["freq_khz"] == str(k) and (not r["region"] or set(r["region"].split()) & {"DE-" + x for x in lands})]
        free = next((r for r in have if not r["site"]), None)
        if any(near(place, dict(site=r["site"])) for r in have if r["site"]) or have and not free and not w:
            count["official, there already"] += 1
            continue
        r = free or row(i, k, w["land"] if w else lands[0] if len(lands) == 1 else "", "3", src)
        count["official, had the frequency without a place" if free else "official, added"] += 1
        if w:
            put(r, w, src)
        elif place:
            r["site"] = place[:80]
            r.setdefault("origin", {})["site"] = [(src, "3", SEEN, "")]
        for x in lands:
            proof[x, k, fam].append(r)
    # 2. Wikipedia's sites for programmes and frequencies that are proven in the state
    for (k, fam), rows in sorted(sites.items()):
        for w in rows:
            if w["used"] or not w["at"]:
                continue
            ours = proof.get((w["land"], k, fam))
            if not ours and (k, fam) in sited:
                put(row(w["station"], k, w["land"], "2", "de-station-pages"), w, WIKI)
                count["the station's page and Wikipedia"] += 1
                continue
            if not ours and (w["land"], k, fam) in old_list:        # the broadcaster's list of 2020 and Wikipedia's of 2026 agree
                mabb = w["land"] in ("BE", "BB") and (k, fam) in by_town
                put(row(w["station"], k, w["land"], "3" if mabb else "2", "de-mabb-frequenzliste" if mabb else "de-deutschlandradio-ukw"), w, WIKI)
                count["mabb and Wikipedia" if mabb else "Deutschlandradio's list and Wikipedia"] += 1
                continue
            if not ours:
                count["Wikipedia alone"] += 1
                unknown["not proven " + active[fam]["name"]] += 1
                continue
            free = next((r for r in ours if not r["site"] and r in fm_on), None)
            if free:
                if len(free["region"].split()) > 1 and len([x for x in rows if not x["used"]]) > 1:
                    free = None
            if free:
                put(free, w, WIKI)
                count["given its place"] += 1
            else:
                if any(r["lat"] and distance_km(*w["at"], float(r["lat"]), float(r["lon"])) < 3 for r in ours):
                    count["there with its place"] += 1
                    continue
                put(row(ours[0]["station"] if len({r["station"] for r in ours}) == 1 else w["station"], k, w["land"], "2", WIKI), w, WIKI)
                count["a further site"] += 1
    print(dict(count))
    print("new stations:", sorted(new_names.values()))
    print("unknown or not proven:", unknown.most_common(60))
    have = [r for r in fm if not r["until"] and r["conf"] != "1" and r["freq_khz"]]
    print("rows that count:", len(have))
    if not dry:
        for i, *a in SOURCES:
            source(i, *a[:4], SEEN, licence=a[4], terms=a[5], attribution=a[6])
        db.write("de", "stations", stations)
        db.write("de", "fm", fm)


FACTS = "Programme, place and frequency read as facts from the authority's own page; no text or map taken. No terms against reuse found (read 2026-12-29)"
SOURCES = [
    ("de-blm-sendersuche", "Sendersuche: Hörfunk", "Bayerische Landeszentrale für neue Medien", "https://www.blm.de/de/wir-fuer-sie/sendersuche.cfm", "regulator", "none-stated", FACTS, "BLM"),
    ("de-blm-frequenzen", "Privater Hörfunk in Bayern: Frequenzen und Empfang", "Bayerische Landeszentrale für neue Medien", "https://www.blm.de/files/pdf2/privater-hoerfunk-in-bayern_frequenzen-und-empfang_web.pdf", "regulator", "none-stated", FACTS, "BLM"),
    ("de-deutschlandradio-ukw", "Frequenzen und Empfang (Mai 2020)", "Deutschlandradio", "https://www.deutschlandradio.de/frequenzsuche-102.html", "broadcaster", "none-stated", FACTS + ". Of May 2020: only what Wikipedia's list of 2026 still has", "Deutschlandradio"),
    ("de-station-pages", "The stations' own pages about reception, DE", "the stations", "https://www.die-medienanstalten.de/", "broadcaster", "none-stated", "Frequencies read as facts from the station's own page; no text or map taken. Site from Wikipedia's list where it has the same station on the frequency", "the stations"),
    ("de-mabb-frequenzliste", "UKW-Frequenzliste nach Postleitzahl", "Medienanstalt Berlin-Brandenburg", "https://www.mabb.de/frequenzliste.html", "regulator", "none-stated", FACTS, "mabb"),
    ("de-tlm-frequenzkarte", "Frequenzkarte", "Thüringer Landesmedienanstalt", "https://www.tlm.de/radio-tv-internet/frequenzkarte", "regulator", "none-stated", FACTS, "TLM"),
    ("de-mahsh-frequenzkarte", "Frequenzkarte: Radio und Fernsehen in Hamburg und Schleswig-Holstein", "Medienanstalt Hamburg / Schleswig-Holstein", "https://www.ma-hsh.de/radio-tv/frequenzkarte.html", "regulator", "none-stated", FACTS, "MA HSH"),
    ("de-nlm-frequenzen", "UKW-Frequenzen: Radio ffn, Radio 21, Lokaler Hörfunk", "Niedersächsische Landesmedienanstalt", "https://nlm.de/die-nlm/aufgaben/zulassung/zuweisung", "regulator", "none-stated", FACTS, "NLM"),
    ("de-br-frequenzsuche", "Frequenzsuche", "Bayerischer Rundfunk", "https://frequenzsuche.br.de/", "broadcaster", "none-stated", FACTS, "Bayerischer Rundfunk"),
    ("de-hessen-nkl", "Nichtkommerzieller lokaler Hörfunk", "Medienanstalt Hessen", "https://www.medienanstalt-hessen.de/medienstandort-hessen/nichtkommerzieller-lokaler-hoerfunk-nkl/", "regulator", "none-stated", FACTS, "Medienanstalt Hessen"),
    (WIKI, "Liste der UKW-Hörfunksender in Deutschland", "Wikipedia contributors", "https://de.wikipedia.org/wiki/Liste_der_UKW-H%C3%B6rfunksender_in_Deutschland", "open-data", "CC-BY-SA-4.0",
     "CC BY-SA 4.0. Site, position and power; a row counts only where a regulator or broadcaster has the programme on the frequency in that state", "Wikipedia contributors, CC BY-SA 4.0"),
]

if __name__ == "__main__":
    main("--dry" in sys.argv)
