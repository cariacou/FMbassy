"""Netherlands: the transmitters of the national networks and the licensed regional ones. Which programme an antenna of the national register carries:

1. the licence says it: town, frequency and power of each lot (FM-kavel A03 to B27; the regulator's PDFs and the Staatscourant), and who has the lot (3);
2. the public broadcaster's own frequency pages by town (3);
3. the frequency is in one network's RadioDNS file only, and no other station we know has it within 60km (2: the broadcaster's list and the register).

    python tools/importers/nl_fm.py [--dry]        after euwest_codes.py nl

Reads <cache>/gaps/nl/kavels.json {lot: [[town, kHz, kW]]} and npo*.html, <cache>/byhand/nl/nl_fm.csv (the antenna register)."""
import collections
import html
import json
import os
import re
import sys

from apac_common import distance_km
from euwest_lib import plain, source
from nl_local import antennas
from world2_lib import towns

import stationdb as db
from areas import locate

SEEN = "2026-12-29"
CACHE = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps", "nl")
# Lot -> the programme on it: the holder's, told by the frequencies of the programme's own RadioDNS file, its article in Dutch Wikipedia or its own site
LOTS = {"A03": "Qmusic", "A04": "BNR Nieuwsradio", "A07": "JOE", "A08": "Yoursafe Radio", "A09": "100% NL", "B05": "SLAM!", "B21": "Radio 8FM", "B22": "Radio Noordzee", "B26": "HITZZZ!!"}
# Lots whose holder has several programmes: Dutch Wikipedia's article names this one on most of the lot's frequencies, or (a set) on these of them only: 2
TOLD = {"B03": ("RADIONL", None), "B08": ("Amor FM", None), "B12": ("RADIONL", None), "B13": ("RADIONL", None), "B14": ("Simone FM", None), "B18": ("Simone FM", None),
        "B09": ("Simone FM", {90000, 94300}), "B16": ("RADIONL", {89900, 95700}), "B17": ("RADIONL", {89200}), "B19": ("RADIONL", {93300, 93500, 98000})}
# (programme, kHz, town): Wikipedia's lists of Dutch stations, each with an antenna in the register there
WIKI = [("Radio Drenthe", 90800, "Assen"), ("NPO 3FM", 99800, "Goes"), ("NPO 3FM", 103900, "Heerlen"), ("NPO 3FM", 96800, "IJsselstein"), ("NPO 3FM", 96200, "Goor"), ("NPO 3FM", 90900, "Roermond"), ("NPO 3FM", 88600, "Assen"),
        ("NPO 3FM", 97100, "Wieringerwerf"), ("NPO 3FM", 96500, "Alphen aan den Rijn"), ("NPO 3FM", 96500, "Amsterdam"), ("NPO 3FM", 96500, "Arnhem"), ("NPO 3FM", 96500, "Den Haag"), ("NPO 3FM", 96500, "Hoorn"),
        ("NPO 3FM", 96500, "Geldrop"), ("NPO 3FM", 97100, "Rotterdam")]
NPO = {"npo1.html": "NPO Radio 1", "npo2.html": "NPO Radio 2", "npok.html": "NPO Klassiek"}
NATIONAL = {"NPO Radio 1", "NPO Radio 2", "NPO 3FM", "NPO Klassiek", "Radio 538", "Radio 10", "Sky Radio", "Radio Veronica", *(v for k, v in LOTS.items() if k[0] == "A")}
OWN = ("nl-rdi-kavels", "nl-npo-frequenties", "nl-rdi-antennes")            # its own rows are made anew at every run
PLACE = {"MIERLO": "Geldrop", "WIERINGERMEER": "Wieringerwerf", "LOPIK": "IJsselstein", "SMILDE": "Assen", "Smilde": "Assen", "OOSTBURG": "Vlissingen", "EYS": "Heerlen", "ZWOLLERKERSPEL": "Zwolle", "EEXT": "Assen", "ZUIDWOLDE": "Hoogeveen", "DEN BOSCH": "'s-Hertogenbosch", "WESTDORPE": "Terneuzen", "IRNSUM": "Grou", "MARKELO": "Goor", "KLAZINAVEEN": "Klazienaveen",
         "HULSBERG": "Heerlen", "TJERKGAAST": "Joure", "Lopik": "IJsselstein", "Markelo": "Goor", "Hulsberg": "Heerlen", "Loon op Zand": "Kaatsheuvel", "Wieringermeer": "Wieringerwerf", "ZOUTELANDE": "Koudekerke", "Ede/Wageningen": "Ede"}


def middle(name):
    n = plain(PLACE.get(name, PLACE.get(name.upper(), name)))
    return next(((t[2], t[3]) for t in towns("nl") if n in {plain(t[0]), *map(plain, t[1])}), None)


def main(dry=False):
    count, ant, lost = collections.Counter(), antennas(), []
    stations, fm = db.read("nl", "stations"), [r for r in db.read("nl", "fm") if r["src"] not in OWN]
    placed = {(o["station"], o["key"]) for o in db.read("nl", "origins") if o["table"] == "fm" and o["field"] == "lat" and o["src"] in OWN}
    for r in fm:
        if (r["station"], db.origin_key("fm", r)) in placed:
            r.update(site="", site_kind="", lat="", lon="", erp_kw="")
    active = {r["id"]: r for r in stations if not r["until"]}
    ids = {}
    for i, r in active.items():
        ids.setdefault(r["name"], i)
    taken = {r["id"] for r in stations} | set(db.read_ids("nl"))
    for name in sorted(({*LOTS.values()} | {v[0] for v in TOLD.values()} | {w[0] for w in WIKI}) - set(ids)):
        ids[name] = db.new_id("nl", taken)
        taken.add(ids[name])
        active[ids[name]] = {**{c: "" for c in db.schema("stations")["x-columns"]}, **dict(id=ids[name], kind="station", name=name, lang="nl", languages="nl", conf="3", src="nl-rdi-kavels", seen=SEEN)}
        stations.append(active[ids[name]])
        count["new stations"] += 1
    rows = collections.defaultdict(list)
    for r in fm:
        if not r["until"] and r["freq_khz"] and r["station"] in active:
            rows[int(r["freq_khz"])].append(r)
    masts = {}      # an antenna: (kHz, lat, lon), the strongest of several at one place
    for k, v in ant.items():
        for town, kw, x in v:
            p = k, float(x["lat"]), float(x["lon"])
            if p not in masts or masts[p][1] < kw:
                masts[p] = town, kw
    owner, used = {}, set()

    def claim(name, k, at, kw, src, conf, town):
        """The antenna on [k] nearest to the town, within 25km; of several the one whose power is the licence's."""
        near = [p for p in masts if p[0] == k and p not in owner and distance_km(*at, p[1], p[2]) < 25] if at else []
        if not near:
            count["no antenna for " + src] += 1
            lost.append((name, town, k / 1000))
            return
        p = min(near, key=lambda p: (abs(masts[p][1] - kw) / max(kw, 0.01) > 0.5 if kw else False, distance_km(*at, p[1], p[2])))
        owner[p] = name, src, conf

    with open(os.path.join(CACHE, "kavels.json"), encoding="utf-8") as f:
        for lot, entries in sorted(json.load(f).items()):
            for town, k, kw in entries if lot in LOTS else ():
                claim(LOTS[lot], k, middle(town), float(kw), "nl-rdi-kavels", "3", town)
            for town, k, kw in entries if lot in TOLD else ():
                if not TOLD[lot][1] or k in TOLD[lot][1]:
                    claim(TOLD[lot][0], k, middle(town.strip("*")), float(kw), "nl-rdi-kavels", "2", town)
    for name, k, town in WIKI:
        claim(name, k, middle(town), 0, "nl-wikipedia-nl", "2", town)
    for page, name in NPO.items():
        with open(os.path.join(CACHE, page), encoding="utf-8") as f:
            x = re.sub(r"(\| )+", "| ", re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " | ", re.sub(r"<(script|style|svg).*?</\1>", "", f.read(), flags=re.S)))))
        best = {}
        for town, mhz in re.findall(r"\| ([^|\d]{3,30}?) \| ((?:8[7-9]|9\d|10[0-7])\.\d)(?= )", x):
            k, at = round(float(mhz) * 1000), middle(town)
            # A town where it is received, not where it stands: the strongest antenna in reach
            near = [p for p in masts if p[0] == k and at and distance_km(*at, p[1], p[2]) < 15 + 6 * masts[p][1] ** 0.5]
            if near:
                best[max(near, key=lambda p: masts[p][1])] = name
        for p in best:
            owner.setdefault(p, (name, "nl-npo-frequenties", "3"))
    # A regional or local station whose row has no position: the strongest free antenna on its frequency, when it is ten times as strong as the next or stands alone
    for k, v in rows.items():
        for r in v:
            if r["lat"] or active[r["station"]]["name"] in NATIONAL or r["conf"] == "1":
                continue
            free = sorted((p for p in masts if p[0] == k and p not in owner and (not r["region"] or locate("NL", p[1], p[2]) in r["region"].split())), key=lambda p: -masts[p][1])
            if free and (len(free) == 1 or masts[free[0]][1] > 10 * masts[free[1]][1]):
                p = free[0]
                owner[p] = active[r["station"]]["name"], "nl-rdi-antennes", r["conf"]
    nets = collections.defaultdict(set)
    for k, v in rows.items():
        for r in v:
            if active[r["station"]]["name"] in NATIONAL and r["conf"] != "1" and r["pi"]:
                nets[k].add(active[r["station"]]["name"])
    for p, (town, kw) in sorted(masts.items()):
        if p in owner or kw < 0.05 or len(nets[p[0]]) != 1:
            continue
        name = next(iter(nets[p[0]]))
        if any(active[r["station"]]["name"] != name and (not r["lat"] or distance_km(p[1], p[2], float(r["lat"]), float(r["lon"])) < 60) for r in rows[p[0]]) or \
           any(q[0] == p[0] and o[0] != name and distance_km(p[1], p[2], q[1], q[2]) < 60 for q, o in owner.items()):
            count["frequency also of another station near"] += 1
            continue
        owner[p] = name, "nl-rdi-antennes", "2"
    codes = {}
    for r in fm:
        if r["pi"] and active.get(r["station"]):
            codes.setdefault(r["station"], set()).add((r["pi"], r["ecc"], r["src"], r["conf"], r["seen"]))
    for p, (name, src, conf) in sorted(owner.items()):
        k, lat, lon = p
        i = ids[name]
        town, kw = masts[p]
        mine = [r for r in rows[k] if r["station"] == i]
        there = next((r for r in mine if r["lat"] and distance_km(lat, lon, float(r["lat"]), float(r["lon"])) < 12), None)
        if there:
            count["there with its place"] += 1
            continue
        cells = dict(site=town.replace("'s-Gravenhage", "Den Haag"), site_kind="tx", lat=f"{lat:.2f}", lon=f"{lon:.2f}", region=locate("NL", lat, lon) or "", erp_kw=f"{kw:.4f}".rstrip("0").rstrip("."))
        free = next((r for r in mine if not r["lat"] and id(r) not in used), None)
        if free:
            free.update(cells)
            free["origin"] = {c: [(src if src != "nl-npo-frequenties" else "nl-rdi-antennes", "3", SEEN, "")] for c in ("site", "lat", "region", "erp_kw") if cells[c]}
            used.add(id(free))
            count["given its place"] += 1
            continue
        r = {**{c: "" for c in db.schema("fm")["x-columns"]}, **cells, "station": i, "freq_khz": str(k), "conf": conf, "src": src, "seen": SEEN}
        if len({c[0] for c in codes.get(i, ())}) == 1:
            pi, ecc, s, c, seen = sorted(codes[i])[0]
            r.update(pi=pi, ecc=ecc, origin={"pi": [(s, c, seen, "")]})
        fm.append(r)
        rows[k].append(r)
        count["added " + src] += 1
    print(dict(count), "\n  no antenna:", lost[:40])
    print("rows that count:", sum(1 for r in fm if not r["until"] and r["conf"] != "1" and r["freq_khz"]), "without a position:", sum(1 for r in fm if not r["until"] and not r["lat"]))
    if not dry:
        source("nl-rdi-kavels", "Vergunningen commerciële radio-omroep: samenstelling van de FM-kavels", "Rijksinspectie Digitale Infrastructuur", "https://www.rdi.nl/documenten/2023/08/28/vergunningen-lco", "regulator", SEEN, licence="CC0-1.0",
               terms="rdi.nl is under CC0 except texts marked otherwise; the lots of the regional licences: Staatscourant 2024, 36945. Town, frequency and power of each lot")
        source("nl-npo-frequenties", "Frequenties van NPO Radio 1, NPO Radio 2 en NPO Klassiek", "NPO", "https://www.nporadio1.nl/frequenties", "broadcaster", SEEN, terms="Town and frequency read as facts from the programmes' own pages")
        db.write("nl", "stations", stations)
        db.write("nl", "fm", fm)


if __name__ == "__main__":
    main("--dry" in sys.argv)
