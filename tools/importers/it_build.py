"""Italy: the frequency pages of the networks and of the local stations (3), inBlu's table of its partners (3), the medium wave
assignments (2), and the RadioDNS files their own domains name (3). Adds to data/it: every id stays, a row that is there stays unless a
row with its place replaces it; such a row takes the PI over, from a RadioDNS name record of the same station and frequency (2).

    python tools/importers/it_build.py [--dry]

Reads <cache>/it2/. it_sites.txt: which host is which station, and what was corrected by hand. Telephones and names on the pages
are skipped. A frequency without a place gives no row, except where the page names the area (it_sites.txt)."""
import collections
import datetime
import json
import os
import re
import subprocess
import sys

import it_parse as p
from common import db
from euwest_lib import plain, si, source

HERE = os.path.dirname(os.path.abspath(__file__))
REGION = p.REG
OF = {pv: rc for rows in p.G.values() for _, pv, rc, *_ in rows if pv}  # province -> region
SMALL = {"di", "del", "della", "dei", "degli", "delle", "in", "e", "la", "a", "al", "da", "de", "nel", "d"}
GEDI = {"Radio Deejay": "https://www.deejay.it/frequenze/", "Radio Capital": "https://www.capital.it/frequenze/", "m2o": "https://www.m2o.it/frequenze/"}
RDS = "https://www.rds.it/frequenze"
ITALIA = "https://www.radioitalia.it/_next/data/52aWpeRjBfQZ9T3X5PnQt/frequenze.json"
INBLU = "https://www.radioinblu.it/le-frequenze-delle-radio-del-territorio/"
SLUG = {"friuli-venezia-giulia": "36", "trentino-alto-adige": "32", "emilia-romagna": "45", "valle-d-aosta": "23", "valle-aosta": "23", "valle-daosta": "23"}
NOT_LOCAL = {"Radio Mater", "Radio E.C.Z. inBlu", "inBlu Radio"}  # the table names the region of the seat; these reach further
SEEN = "2026-12-28"
ALIAS = {"radioamicizia": "radioamiciziainblu", "trasmissioniradiomalvaglio": "radiotrm", "radioluceppio": "radiolucepadrepio", "radiokolbemelfi": "radiokolbe"}  # inBlu's name -> ours


def seen(url):
    f = p.path(p.quote(url, safe="%/:=&?~#+!$,;'@()*[]"))
    return datetime.date.fromtimestamp(os.path.getmtime(f)).isoformat() if os.path.exists(f) else SEEN


def number(x):
    """98.6, 99, 101550 -> kHz on the raster, else 0"""
    f = float(x.replace(",", "."))
    k = round(f if f > 1000 else f * 1000)
    return k if 87500 <= k <= 108000 and k % 50 == 0 else 0


def town(name, region=None, prefer=()):
    """(town, province, lat, lon) or None"""
    r = p.places(name, region, prefer)
    return (r[0][0], r[0][1], r[0][3], r[0][4]) if r else None


def all_of(codes):
    """Province codes and region numbers -> provinces"""
    return [x for c in codes for x in (sorted(k for k, v in OF.items() if v == c) if c.isdigit() else [c])]


class Out:
    def __init__(self):
        self.rows = collections.defaultdict(dict)  # station -> (kHz, province or region tuple) -> (site, lat, lon, src, seen, conf)
        self.links, self.home, self.missing = {}, {}, collections.Counter()

    def add(self, station, khz, place, src, day, conf=3, region=()):
        if place and len(place) == 1:  # a province, no town
            key, value = (khz, place[0]), ("", "", "", src, day, conf)
        elif place:
            key, value = (khz, place[1]), (place[0], place[2], place[3], src, day, conf)
        else:
            key, value = (khz, tuple(region)), ("", "", "", src, day, conf)
        self.rows[station].setdefault(key, value)


def networks(o):
    for station, base in GEDI.items():
        src = "it-" + plain(station) + "-frequenze"
        for slug, code in slugs():
            for u in (base + slug + "/",):
                t = p.body(u).decode("utf-8", "replace")
                for name, block in re.findall(r'<h3 class="title small">(.*?)</h3>\s*<div class="frequency-values">(.*?)</div>', t, re.S):
                    name = p.html.unescape(re.sub("<[^>]*>", "", name)).strip()
                    w = town(re.sub(r"\(.*?\)", "", name), code)
                    for x in re.findall(r">\s*([\d.,]+)\s*<", block):
                        k = number(x)
                        if k and w:
                            o.add(station, k, w if "citt" in name.lower() or w[0] != capital(w[1]) else (w[1],), src, seen(u))
                        else:
                            o.missing[(station, name)] += 1
        o.links[station] = (base, src)
    for slug, code in slugs():
        u = RDS + "/" + slug
        t = p.body(u).decode("utf-8", "replace")
        for name, block in re.findall(r'region-name">([^<]+)</h2>(.*?)(?=region-name">|maps-container)', t, re.S):
            name = p.html.unescape(name).strip()
            w = town(name, code)
            for n, part in enumerate(re.findall(r">([\d.\s-]+)</span>", block.split('freq-num">', 1)[-1])):  # the city's, then the province's
                for x in re.findall(r"\d{2,3}(?:\.\d{1,2})?", part):
                    k = number(x)
                    if k and w:
                        o.add("RDS 100% Grandi Successi", k, w if n == 0 else (w[1],), "it-rds-frequenze", seen(u))
                    else:
                        o.missing[("RDS", name, x)] += 1
    o.links["RDS 100% Grandi Successi"] = (RDS, "it-rds-frequenze")
    for part in json.loads(p.body(ITALIA))["pageProps"]["frequencies"].values():
        for region in part:
            code = p.region_of(region["name"])
            for c in region["cities"]:
                w = town(c["label"].title(), code) or town(c["label"].title())
                for x in c["frequencies"]:
                    k = number(x)
                    if k and w:
                        old = o.rows["Radio Italia"].get((k, w[1]))
                        if not old or weight(w[0], w[1]) > weight(old[0], w[1]):
                            o.rows["Radio Italia"][(k, w[1])] = (w[0], w[2], w[3], "it-radioitalia-frequenze", seen(ITALIA), 3)
                    else:
                        o.missing[("Radio Italia", c["label"])] += 1
    o.links["Radio Italia"] = ("https://www.radioitalia.it/frequenze", "it-radioitalia-frequenze")


def capital(province):
    name = p.CAP[province][0]
    return p.IT.get(name, name)


def weight(name, province):
    return max((r[5] for r in p.G.get(plain(name), []) if r[1] == province), default=0)


def slugs():
    out = dict(SLUG)
    for code, name in REGION.items():
        s = re.sub("[^a-z]+", "-", name.lower())
        out.setdefault(s, code)
    return out.items()


def crawled():
    """host -> pages (address asked for, address it ended at)"""
    out = {}
    for f in ("sites_rb.json", "sites_reg.json", "sites_wp.json"):
        for u, r in json.load(open(os.path.join(p.IT2, f), encoding="utf-8")).items():
            if "pages" in r:
                out.setdefault(re.sub(r"^https?://(www\.)?|/.*$", "", u), r["pages"])
    return out


def best_rows(pages, prefer):
    """(kHz, region, province) -> (town, lat, lon, raw, page). Same as in the review: parsed once to see where the station is, then again."""
    texts = [p.text(p.body(u)) for u, _ in pages]
    stat, big = collections.Counter(), collections.Counter()
    p.PP.clear()
    if not prefer:
        for t in texts:
            for _, _, pl, _ in p.parse(t)[0]:
                stat.update(x[2] for x in pl[:1])
                big.update(x[1] for x in pl if x[5] >= 20000)
        prefer = tuple(k for k, v in stat.items() if v >= max(1, sum(stat.values()) * 0.12))
        p.PP.update(big)
    out = {}
    for (u, _), t in zip(pages, texts):
        for k, v in p.rows(p.parse(t, prefer)[0]).items():
            if k not in out or out[k][3] < v[3]:
                out[k] = v + (u,)
    placed = {k[0] for k in out if k[2]}
    return {k: (v[0], v[1], v[2], v[4], v[5]) for k, v in out.items() if k[2] or k[0] not in placed}


def fixes(text):
    only, default, drop, put = "only" in text.split(), None, set(), {}
    text = re.sub(r"^\s*only\b", "", text)
    for m in re.finditer(r"(?:^|\s)(-\d+(?:\.\d+)?)(?=\s|$)|(?:^|\s)(\*|\d+(?:\.\d+)?)=(-|[A-Z]{2}:.*?)(?=\s+(?:-?\d+(?:\.\d+)?(?:=|\s|$)|\*=)|\s*$)", text):
        if m[1]:
            drop.add(number(m[1][1:]))
        else:
            places = []
            for x in re.split(r",(?=[A-Z]{2}:)", m[3]) if m[3] != "-" else []:
                pv, name = x.split(":", 1)
                r = [g for g in p.G.get(plain(name), []) if g[1] == pv]
                if not r:
                    raise ValueError(f"it_sites.txt: {x} is not in the gazetteer")
                places.append((name.strip(), pv, r[0][3], r[0][4]))
            if m[2] == "*":
                default = places
            else:
                put[number(m[2])] = places
    return only, default, drop, put


def stations(o):
    pages = crawled()
    for line in open(os.path.join(HERE, "it_sites.txt"), encoding="utf-8"):
        if line[0] == "#" or not line.strip():
            continue
        host, name, where, fix = [x.strip() for x in line.rstrip("\n").split("|")]
        only, default, drop, put = fixes(fix)
        codes = where.split()
        allowed = set(all_of(codes))
        wiki = host.startswith("wikipedia:")
        if wiki:
            u = "https://it.wikipedia.org/wiki/" + p.quote(host[10:], safe="_()'")
            pages[host] = [(u, u)]
        if host not in pages:
            raise ValueError("not crawled: " + host)
        prefer = tuple(sorted({OF[a] for a in allowed}))
        found = {} if only else best_rows(pages[host], prefer)
        src, conf = ("it-wikipedia-articles", 1) if wiki else ("it-station-pages", 3)
        home = pages[host][0][1]
        if not wiki:
            o.home.setdefault(name, "/".join(home.split("/")[:3]) + "/")
        counted = collections.Counter(v[4] for v in found.values())
        page = counted.most_common(1)[0][0] if counted else pages[host][0][0]
        if not wiki:
            o.links.setdefault(name, (page, src))
        for k, places in put.items():
            for w in places:
                o.add(name, k, w, src, seen(page), conf)
            if not places and allowed:
                o.add(name, k, None, src, seen(page), conf, region=sorted(allowed))
        for (k, reg, pv), (site, lat, lon, raw, u) in sorted(found.items()):
            if k in drop or k in put or reg == "XX":
                continue
            if pv:
                if not allowed or pv in allowed:
                    o.add(name, k, (site, pv, lat, lon), src, seen(u))
                else:
                    o.missing[(name, k / 1000, pv, site)] += 1
            elif default:
                for w in default:
                    o.add(name, k, w, src, seen(u))
            elif reg and (not allowed or allowed & set(all_of([reg]))):
                o.add(name, k, None, src, seen(u), region=sorted(set(all_of([reg])) & allowed or all_of([reg])))
            elif allowed:
                o.add(name, k, None, src, seen(u), region=sorted(allowed))
            else:
                o.missing[(name, k / 1000, raw[:50])] += 1


FLEET, MISSION = "https://www.fleetmagazine.com/", "https://www.missionline.it/"
MAGAZINES = {  # networks whose own list by place is not readable. Compared with the lists of Capital, Deejay and m2o: 98 of 100 pairs the same
    "Radio 105": ["frequenze-radio-105-come-sintonizzarsi-via-radio-tv-streaming/"],
    "Virgin Radio": ["virgin-radio-sintonizzarsi-frequenze/"],
    "Radio Monte Carlo": ["frequenze-radio-monte-carlo/"],
    "R101": [MISSION + "sintonizzare-frequenze-r101-regioni-e-citta-ok/"],  # Fleet Magazine's list is an older one
    "Radio 24": ["frequenze-radio-24/", MISSION + "sintonizzati-su-radio-24/"],
    "Radio Maria": ["come-sintonizzarsi-frequenze-radio-maria/", MISSION + "mission-fleet-post/sintonizzare-tutte-le-frequenze-di-radio-maria-regione-provincia-e-citta/"],
    "RTL 102.5": [MISSION + "mission-fleet-post/info-traffico-su-rtl/"],
    "Radio Zeta": [MISSION + "sintonizzare-frequenze-radio-zeta-regioni-e-citta/"],
    "Radio Subasio": ["frequenze-radio-subasio-come-sintonizzarsi/"],
    "Rai Radio 1": [MISSION + "sintonizzare-frequenze-rai-radio-1/"],
    "Rai Radio 2": ["frequenze-radio-2-come-sintonizzarsi/"],
    "Rai Isoradio": ["frequenze-isoradio/"],
    "Discoradio": ["frequenze-discoradio-come-sintonizzarsi/"],
}


def magazines(o):
    """Two fleet magazines' articles copy the networks' lists by province: one source, 2 where RadioDNS has the network on that frequency."""
    for name, pages in MAGAZINES.items():
        for u in pages:
            u = u if u.startswith("http") else FLEET + u
            for (k, _, pv), (site, lat, lon, _, raw) in sorted(p.rows(p.parse(re.sub(r"\s*\n\s*(?=Frequenza )", " ", p.text(p.body(u))), tuple(p.REG), 400)[0]).items()):
                if pv:
                    town = site != capital(pv) or "citt" in raw.lower()
                    o.add(name, k, (site, pv, lat, lon) if town else (pv,), "it-missionline" if u.startswith(MISSION) else "it-fleetmagazine", seen(u), 1)


def vallebelbo(o):
    """Radio Vallebelbo's table: town, postcode, province, frequency."""
    pages = crawled()["radiovallebelbo.it"]
    name = "Radio Vallebelbo"
    o.rows.pop(name, None)
    for u, _final in pages:
        x = [l.strip() for l in p.text(p.body(u)).split("\n") if l.strip()]
        for a, _, b, c in zip(x, x[1:], x[2:], x[3:]):
            if b in OF and re.fullmatch(r"\d{2,3}[.,]\d{1,2}", c):
                r = [g for g in p.G.get(plain(a), []) if g[1] == b]
                k = number(c)
                if r and k:
                    old = o.rows[name].get((k, b))
                    if not old or weight(old[0], b) < r[0][5]:
                        o.rows[name][(k, b)] = (a, r[0][3], r[0][4], "it-station-pages", seen(u), 3)


def inblu(o, known):
    """inBlu's table: station, seat, region, frequency."""
    x = [l.strip() for l in p.text(p.body(INBLU)).split("\n")]
    x = x[x.index("Emittente"):]
    i = 0
    while i < len(x) - 3:
        r = p.region_of(x[i + 2])
        f = p.freqs(x[i + 3])
        if not (r and f):
            i += 1
            continue
        name, seat = tidy(x[i]), re.sub(r"\s*\(.*\)", "", x[i + 1])
        name = known(name, seat, r)
        for k in f:
            if not any(a == k[0] for a, _ in o.rows.get(name, {})):
                region = () if x[i] in NOT_LOCAL else sorted(all_of([r]))
                o.rows[name].setdefault((k[0], tuple(region)), ("", "", "", "it-inblu-partners", seen(INBLU), 3))
        o.links.setdefault(name, (INBLU, "it-inblu-partners"))
        i += 4


def tidy(name):
    name = name.replace("’", "'").replace("–", "-")
    name = re.sub(r"\s*-?\s*\b(in ?blu)\b\s*$", "", name, flags=re.I).strip(" .-")
    name = re.sub(r"\s+-\s+.*|-\s+La citt.*", "", name)
    if name.isupper() and len(name) > 4 and " " in name or name in ("RADIOROPA", "RADIONOVA"):
        name = " ".join(w.lower() if i and w.lower() in SMALL else w.capitalize() for i, w in enumerate(name.split()))
    return name


WIKI_AM = "https://it.wikipedia.org/wiki/Emittenti_radiofoniche_italiane_in_onde_medie"
MIMIT_AM = "https://www.mimit.gov.it/images/stories/documenti/OM_7.04.2025.pdf"
NOT_AM = {"noname", "radiocapodistria", "inattiva"}
SI_HOSTS = {"aciradio.it": "ACI Radio", "radiokemonia.it": "Radio Kemonia", "www.70-80.it": "Radio 70-80", "www.giornaleradio.fm": "Giornale Radio",
            "www.radioclassica.fm": "Radio Classica", "www.radioduchessa.it": "Radio Duchessa", "rdns.rlv.it": "RLV Radio Levanto Val di Vara", "www.rtr99.it": "RTR 99"}
SI_NAMES = {"aciradio": "ACI Radio", "giornaleradio": "Giornale Radio", "rlvradiolevantovaldivara": "RLV Radio Levanto Val di Vara", "rtr99tiricordi": "RTR 99", "7080it": "70-80.it",
            "5060story": "50-60 Story", "radioclassica": "Radio Classica", "radioduchessa": "Radio Duchessa"}
GROUP = {"giornaleradionetwork", "giornaleradiofm", "grnews"}  # Giornale Radio's own lines, one code


def medium_wave():
    """Wikipedia's table (name, kHz, town, province, kW); 2 where the ministry's list of assignments has that frequency in the province."""
    pdf = subprocess.run(["pdftotext", "-layout", p.path(MIMIT_AM), "-"], capture_output=True).stdout.decode("utf-8", "replace")
    given = set()
    for l in pdf.splitlines():
        m = re.match(r"\s*OM\d+\s+.*?\s(\d{3,4})\s+(.*?)\s+\(?\s*([A-Z]{2})\)?\s+ID", l)
        if m:
            given.add((int(m[1]), m[3]))
    x = [l.strip() for l in p.text(p.body(WIKI_AM)).split("\n") if l.strip()]
    x = x[x.index("Potenza (kW)") + 8:]
    khz, i, out = 0, 0, []
    while i < len(x) - 3:
        if re.fullmatch(r"\d{3,4}", x[i]) and 531 <= int(x[i]) <= 1602:
            khz = int(x[i])
            i += 1
            continue
        if not re.match(r"\d{1,2}[:.]\d\d", x[i + 1]) and x[i + 1] != "X":
            i += 1
            continue
        name = x[i]
        i += 2
        while i < len(x) and x[i] in ("X", "-", "–"):
            i += 1
        site, prov, kw = x[i], x[i + 1], x[i + 2]
        i += 3
        code = next((c for c, r in p.CAP.items() if plain(p.IT.get(r[0], r[0])) == plain(prov)), "")
        if not code or plain(name) in NOT_AM or khz % 9:
            continue
        r = [g for g in p.G.get(plain(site.split("/")[0]), []) if g[1] == code]
        m = re.fullmatch(r"\d+(?:[.,]\d+)?", kw)
        out.append({"name": name.strip("! "), "freq_khz": str(khz), "region": "IT-" + code, "site": site, "site_kind": "town" if r else "",
                    "lat": f"{r[0][3]:.2f}" if r else "", "lon": f"{r[0][4]:.2f}" if r else "", "kw_day": kw.replace(",", ".") if m else "",
                    "conf": "2" if (khz, code) in given else "1", "src": "it-wikipedia-onde-medie", "seen": seen(WIKI_AM)})
    return out


def services():
    """RadioDNS files that the stations' own domains name: (station, [(pi, kHz)], [(sid, eid)], address, source)"""
    out = collections.defaultdict(lambda: [set(), set(), "", ""])
    for host in SI_HOSTS:
        url = next((u for u in (f"https://{host}/radiodns/spi/3.1/SI.xml", f"http://{host}/radiodns/spi/3.1/SI.xml") if b"erviceInformation" in p.body(u)[:3000]), "")
        if not url:
            raise ValueError("no RadioDNS file: " + host)
        for d in si(p.path(url)):
            name = d["long"] or d["medium"]
            name = "Giornale Radio" if plain(name) in GROUP else SI_NAMES.get(plain(name), name)
            o = out[name]
            o[0] |= {(pi, k, gcc) for gcc, pi, k in d["fm"] if k}
            o[1] |= {(sid, eid, gcc) for gcc, eid, sid in d["dab"]}
            o[2], o[3] = url, "it-" + re.sub("^(www|rdns)|[^a-z0-9]", "", host) + "-radiodns"
    return {n: v for n, v in out.items() if v[0] or v[1]}


def main(dry):
    stations_ = {r["id"]: r for r in db.read("it", "stations")}
    by_name = collections.defaultdict(list)
    also = db.other_names("it")
    for r in stations_.values():
        for n in [r["name"]] + also.get(r["id"], []):
            if n and not r["until"]:
                by_name[plain(n)].append(r["id"])
    o = Out()
    networks(o)
    stations(o)
    vallebelbo(o)
    magazines(o)
    own = {plain(n): n for n in o.rows}

    def known(name, seat, region):
        """A name of the inBlu table -> the name the other sources gave the same station; a second one of a common name gets its town."""
        k = plain(name)
        k = ALIAS.get(k, k)
        if k == "radioluce":  # the name of a medium wave network too
            name = name + " " + seat
            k = plain(name)
        if k in own:
            there = {OF.get(x) for _, b in o.rows[own[k]] for x in ([b] if isinstance(b, str) else b)}
            if (not there or region in there) and (k, region) != ("radioincontro", "75"):
                return own[k]
            name += " " + seat
            k = plain(name)
        elif any(stations_[i]["src"] != "it-inblu-partners" for i in by_name.get(k, [])) and (k not in ("radiospazio", "radiotoscana", "radiomater", "radioincontro") or region == "75"):
            name += " " + seat
        own[plain(name)] = name
        return name

    inblu(o, known)
    taken = set(stations_)
    fm, new = db.read("it", "fm"), 0
    links, dab, ensembles, am = db.read("it", "links"), db.read("it", "dab"), db.read("it", "ensembles"), []
    pairs = collections.defaultdict(set)
    rank = {}
    for r in fm:
        if r["pi"] and r["freq_khz"] and int(r["conf"]) >= 2:
            pairs[(r["station"], int(r["freq_khz"]))].add((r["pi"], r["ecc"]))
            rank[(r["station"], int(r["freq_khz"]), r["pi"])] = max(int(r["conf"]), rank.get((r["station"], int(r["freq_khz"]), r["pi"]), 0))
    for line in open(os.path.join(HERE, "it_dns.txt"), encoding="utf-8"):
        if line[0] != "#":
            name, pi, khz = [x.strip() for x in line.split("|")]
            for k in khz.split():
                key = (by_name[plain(name)][0], number(k))
                pairs[key].add((pi, "E0"))
                rank[key + (pi,)] = max(2, rank.get(key + (pi,), 0))
    files = services()
    for name, (codes, _, _, src) in files.items():
        for pi, k, gcc in codes:
            if not any(a == k for a, _ in o.rows.get(name, {})):
                o.rows[name][(k, ())] = ("", "", "", src, SEEN, 3)
        o.rows[name]
    own_src = {"it-station-pages", "it-fleetmagazine", "it-missionline", "it-wikipedia-articles", "it-inblu-partners", "it-rds-frequenze", "it-radioitalia-frequenze"} | {"it-" + plain(s) + "-frequenze" for s in GEDI} | {v[3] for v in files.values()}
    waves = medium_wave()
    for w in waves:
        o.rows[w["name"]]
    placed, add = set(), []
    for name, rows in sorted(o.rows.items()):
        ids = by_name.get(plain(name), [])
        if ids:
            i = ids[0]
        else:
            i = db.new_id("it", taken)
            of_file = files.get(name)
            of_wave = max((w for w in waves if w["name"] == name), key=lambda w: w["conf"], default=None)
            first = (sorted(rows.values(), key=lambda v: (-v[5], v[3])) or [(0, 0, 0, of_file[3], SEEN, 3) if of_file else
                     (0, 0, 0, of_wave["src"], of_wave["seen"], int(of_wave["conf"]))])[0]
            stations_[i] = dict.fromkeys(db.schema("stations")["x-columns"], "") | {
                "id": i, "kind": "station", "name": name, "lang": "it", "conf": str(first[5]), "src": first[3], "seen": first[4]}
            by_name[plain(name)].append(i)
            new += 1
        s = stations_[i]
        if name in o.home and not s["website"]:
            s["website"] = o.home[name]
        if name in o.links:
            url, src = o.links[name]
            if not any(l["station"] == i and l["kind"] == "frequencies" for l in links):
                links.append({"station": i, "kind": "frequencies", "url": url, "src": src, "checked": SEEN})
        if name in files:
            codes, services_, url, src = files[name]
            for pi, k, gcc in codes:
                pairs[(i, k)] = {(pi, gcc[1:])}
                rank[(i, k, pi)] = 3
            for sid, eid, gcc in services_:
                if not any((d["station"], d["sid"], d["eid"]) == (i, sid, eid) for d in dab):
                    dab.append({"station": i, "sid": sid, "ecc": gcc[1:], "eid": eid, "conf": "3", "src": src, "seen": SEEN})
                if not any((e["ecc"], e["eid"]) == (gcc[1:], eid) for e in ensembles):
                    ensembles.append({"ecc": gcc[1:], "eid": eid, "src": src, "seen": SEEN})
            if not any(l["station"] == i and l["kind"] == "radiodns_si" for l in links):
                links.append({"station": i, "kind": "radiodns_si", "url": url, "src": src, "checked": SEEN})
        for w in waves:
            if w["name"] == name:
                am.append({k: v for k, v in w.items() if k != "name"} | {"station": i})
        for (k, where), (site, lat, lon, src, day, conf) in rows.items():
            codes = pairs.get((i, k), set())
            row = {"station": i, "freq_khz": str(k), "region": "IT-" + where if isinstance(where, str) else " ".join("IT-" + x for x in where),
                   "site": site, "site_kind": "town" if site else "", "lat": f"{lat:.2f}" if site else "", "lon": f"{lon:.2f}" if site else "",
                   "conf": str(conf), "src": src, "seen": day}
            if len(codes) == 1:
                (pi, ecc), = codes
                row.update(pi=pi, ecc=ecc, conf=str(max(2, min(conf, rank[(i, k, pi)]))))
                placed.add((i, k))
            add.append(row)
    kept = [r for r in fm if r["src"] not in own_src and not ((r["station"], int(r["freq_khz"] or 0)) in placed and not r["region"])]
    have = {(r["station"], int(r["freq_khz"] or 0), r.get("pi", "")) for r in kept + add}
    for (i, k), codes in sorted(pairs.items()):  # confirmed, and no page has the place any more
        if not any((i, k, pi) in have for pi, _ in codes):
            for pi, ecc in sorted(codes):
                add.append({"station": i, "pi": pi, "ecc": ecc, "freq_khz": str(k), "conf": str(rank[(i, k, pi)]), "src": "it-radiodns-names", "seen": SEEN})
    fm = kept + add
    regions = [dict(r, name=NAMES.get(r["code"], r["name"])) for r in json.load(open(os.path.join(p.IT2, "regions.json"), encoding="utf-8"))]
    print("stations", len(stations_), "new", new, "| fm", len(fm), "with place", sum(bool(r.get("region")) for r in fm), "| added", len(add), "replaced", len(db.read("it", "fm")) - len(kept))
    for k, n in list(o.missing.items())[:0 if not dry else 400]:
        print("  not used:", *k)
    print("am", len(am), "dab", len(dab), "ensembles", len(ensembles))
    if dry:
        return o, stations_, fm
    db.write("it", "stations", list(stations_.values()))
    db.write("it", "fm", fm, part=lambda r: "none" if not r.get("region") else REGION[OF[r["region"][3:5]]].split("-")[0].split(" ")[0].lower().replace("'", ""))
    db.write("it", "links", links)
    db.write("it", "dab", dab)
    db.write("it", "ensembles", ensembles)
    db.write("it", "am", am)
    db.write("it", "regions", regions)
    own_sources()
    country(len(stations_), fm)


NAMES = {"IT-AO": "Aosta", "IT-BZ": "Bolzano", "IT-TO": "Torino", "IT-KR": "Crotone", "IT-BT": "Barletta-Andria-Trani", "IT-MB": "Monza e Brianza", "IT-RE": "Reggio nell'Emilia"}


def country(n, fm):
    path = os.path.join(db.ROOT, "data", "it", "country.yaml")
    text = open(path, encoding="utf-8").read()
    for key, value in {
            "fm_as_of": SEEN, "am_level": "national", "am_as_of": SEEN, "dab_as_of": SEEN,
            "fm_basis": "the networks' and stations' own frequency pages (town and frequency), the RadioDNS files of the stations' own domains, RadioDNS name records with our own list of names, two magazines' lists for the networks without a readable page of their own, and transmitter tables of Tuscany and South Tyrol for the Rai networks",
            "am_basis": "Wikipedia's table of medium wave stations, compared with the ministry's list of assignments",
            "notes": "Missing: the Rai networks' frequencies outside Tuscany and South Tyrol, the places of Radio Radicale and Radiofreccia, Rai Radio 3, "
                     "most of the 1040 authorised local stations (those without a frequency page), their PI codes, and most local DAB ensembles. The frequency register of AGCOM does not answer."}.items():
        line = f"{key}: {value}"
        text = re.sub("(?m)^" + key + ":.*$", lambda m: line, text) if re.search("(?m)^" + key + ":", text) else re.sub("(?m)^(" + key.split("_")[0] + "_level:.*)$", lambda m: m[1] + chr(10) + line, text)
    open(path, "w", encoding="utf-8", newline=chr(10)).write(text)


def own_sources():
    ask = "Single facts read from the publisher's own page; no text, picture or whole list taken"
    for station, base in GEDI.items():
        source("it-" + plain(station) + "-frequenze", "Frequenze, " + station, station, base, "broadcaster", SEEN)
    source("it-rds-frequenze", "Frequenze, RDS", "RDS Radio Dimensione Suono S.p.A.", RDS, "broadcaster", SEEN)
    source("it-radioitalia-frequenze", "Frequenze, Radio Italia", "Radio Italia S.p.A.", "https://www.radioitalia.it/frequenze", "broadcaster", SEEN)
    source("it-inblu-partners", "Le frequenze delle radio del territorio", "InBlu2000", INBLU, "broadcaster", SEEN, terms=ask)
    for name, (_, _, url, src) in services().items():
        source(src, "RadioDNS service information, " + url.split("/")[2], name, url, "broadcaster", SEEN)
    for i, title, url in (("it-wikipedia-articles", "Articles on Italian radio stations", "https://it.wikipedia.org/wiki/Categoria:Emittenti_radiofoniche_italiane"),
                          ("it-wikipedia-onde-medie", "Emittenti radiofoniche italiane in onde medie", WIKI_AM)):
        source(i, title, "Wikipedia contributors", url, "open-data", SEEN, licence="CC-BY-SA-4.0", terms="Text CC BY-SA 4.0" + ("; confidence 2: the ministry's list of assignments has the frequency in that province" if "medie" in i else ""))
    for i, title, who, url in (("it-fleetmagazine", "Articles with the radio networks' frequencies by province", "Fleet Magazine", FLEET), ("it-missionline", "Articles with the radio networks' frequencies by province", "Mission", MISSION)):
        source(i, title, who, url, "open-data", SEEN, terms="Single facts (network, frequency, province or town); no text taken. Confidence 2 only where a RadioDNS record has the network's code on the frequency")
    source("it-station-pages", "Frequencies on the stations' own sites", "The stations themselves (address in links.csv)", "https://www.radio-browser.info/", "broadcaster", SEEN,
           terms="Single facts: the frequencies and places a station names on its own site; the address is the frequencies link of the station")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main("--dry" in sys.argv)
