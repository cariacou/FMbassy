"""Croatia: the media regulator's concession notices and council minutes (area, code, frequencies) and its sheet of technical data (site, position, power).

    python tools/importers/hr_aem.py [--dry]        after hr_hrt.py; a second run changes nothing

Reads <cache>/gaps/hr/aem_posts.json (the regulator's posts that name "koncesija": date, link, title, text) and aem_tech.txt (pdftotext -layout of Tehnicki-parametri_sva-podrucja.pdf).
The notices name no station. Where Wikipedia has a station of that town on that frequency, two sources agree (2), and the other frequencies of the same concession are the same station's (2):
a concession is given to one holder."""
import collections
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo_places import find, names as places_of  # noqa: E402
from nordeast_lib import source  # noqa: E402

import stationdb as db  # noqa: E402

GAPS = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps", "hr")
SRC, SEEN = "hr-aem-concessions", "2026-12-29"
AREA = re.compile(r"([^;:–]{5,400}?)\(?\s*\(?([A-ZŽŠĐČĆ]{1,2}\d?-[A-ZŽŠĐČĆ]{1,3}\d{0,2})\)?\s*[;,:]?\s*(?:frekvencij\w*:?)?\s*((?:\d{2,3}[,.]\d ?(?:MHz)?(?: ?(?:,|i|te) ?)?)+)")
COMMON = "radio grad grada gradovi općina općine područje šire županija hrvatski dio otok sveti sveta studio novi super hrvatska koncesije obavljanje djelatnosti gradski"
# Concessions whose station has another name than the area.
ALSO = {"L-KT": "Radio Moslavina", "L-VG": "Gold FM"}
SKIP = {"R-DLM", "D-ZG2", "L-VK"}  # regional networks of many frequencies; D-ZG2: two towns' frequencies, not one station's; L-VK: given on 2026-12-23, not on air under it yet
TOWN = {"L-BI": "Biograd na Moru", "G-SE": "Senj", "L-BU": "Buje", "L-DA": "Daruvar", "L-ZU": "Županja", "L-PG": "Pag", "L-KT": "Kutina", "L-DJ": "Đakovo", "L-HV": "Hvar", "L-KR": "Krapina", "L-DT": "Donja Stubica", "L-VG": "Velika Gorica",
        "L-OG": "Ogulin", "L-PZ": "Požega", "G-BN": "Benkovac", "D-BA": "Bakar"}


def root(w):
    w = "".join(c for c in unicodedata.normalize("NFKD", w.replace("đ", "d").replace("Đ", "D")) if not unicodedata.combining(c)).lower()
    return w[:max(4, len(w) - 3)] if len(w) > 4 else w


def roots(s):
    return {root(w) for w in re.findall(r"\w{4,}", s)} - {root(x) for x in COMMON.split()}


def concessions():
    """code -> (area, [kHz], link), by the newest notice."""
    out = {}
    for p in sorted(json.load(open(os.path.join(GAPS, "aem_posts.json"), encoding="utf-8")), key=lambda p: p["date"]):
        for m in AREA.finditer(p["text"]):
            khz = sorted({f for f in (round(float(x.replace(",", ".")) * 1000) for x in re.findall(r"\d{2,3}[,.]\d", m[3])) if 87500 <= f <= 108000})
            if khz:
                out[m[2]] = m[1].strip()[-300:], khz, p["link"]
    return out


def sites():
    """(code, kHz) -> (site, lat, lon, kW)"""
    out = {}
    for part in open(os.path.join(GAPS, "aem_tech.txt"), encoding="utf-8").read().split("PODACI")[1:]:
        code = re.search(r"\n\s+([A-ZŽŠĐČĆ]{1,2}\d?-[A-ZŽŠĐČĆ0-9]+)\s*\n", part)
        site = re.findall(r"Lokacija :\s+(.+?)\n", part)
        khz = re.findall(r"Frekvencija :\s+([\d,]+) MHz", part)
        east, north = re.findall(r"(\d{2,3})E(\d\d)(\d\d)", part), re.findall(r"(\d{2})N(\d\d)(\d\d)", part)
        watt = re.findall(r":\s+(\d[\d.]*) W\b", part)
        if code and len(site) == len(khz) == len(east) == len(north):
            for i, s in enumerate(site):
                lat, lon = (int(x[0]) + int(x[1]) / 60 + int(x[2]) / 3600 for x in (north[i], east[i]))
                lat += code[1] == "L-ZL"  # the sheet says 45N0511 for Vargov breg; Zlatar is at 46.09
                kw = f"{int(watt[i].replace('.', '')) / 1000:g}" if len(watt) == len(site) else ""
                out[code[1], round(float(khz[i].replace(",", ".")) * 1000)] = re.sub(r"\s+", " ", s).strip(), lat, lon, kw
    return out


def main(dry=False):
    stations, fm, count = db.read("hr", "stations"), db.read("hr", "fm"), collections.Counter()
    by = {r["id"]: r for r in stations if not r["until"]}
    own = collections.defaultdict(set)
    for r in fm:
        if not r["until"]:
            own[r["station"]].add(int(r["freq_khz"] or 0))
    at, places = sites(), places_of("hr")
    for code, (area, khz, link) in sorted(concessions().items()):
        if code in SKIP:
            continue
        score = collections.Counter()
        for r in fm:
            if r.get("until") or r["station"] not in by or not r["freq_khz"] or int(r["freq_khz"]) not in khz or r["src"] not in ("hr-wikipedia-list", SRC):
                continue
            s = by[r["station"]]
            n = len(roots(area) & roots(s["name"] + " " + r.get("site", ""))) + len(own[s["id"]] & set(khz)) - 1 + 5 * (s["name"] == ALSO.get(code))
            score[s["id"]] = max(score[s["id"]], n)
        best = [i for i, n in score.most_common(2) if n > 0]
        if not best or len(best) > 1 and score[best[0]] == score[best[1]]:
            count["no station, or several"] += 1
            continue
        s = by[best[0]]
        for f in khz:
            old = [r for r in fm if r["station"] == s["id"] and r["freq_khz"] == str(f) and not r.get("until")]
            row = old[0] if old else dict(station=s["id"], freq_khz=str(f))
            if not old:
                fm.append(row)
            elif row["conf"] == "3":
                continue
            row.update(conf="2", src=SRC, seen=SEEN)
            if (code, f) in at:
                site, lat, lon, kw = at[code, f]
                row.update(site=site, lat=f"{lat:.2f}", lon=f"{lon:.2f}", site_kind="tx", erp_kw=kw)
                row["origin"] = {}
            elif not row.get("lat"):
                town = row.get("site") or TOWN.get(code, "")
                p = town and find(places, "hr", town, [])
                if p:
                    row.update(site=town, lat=f"{p[0]:.2f}", lon=f"{p[1]:.2f}", site_kind="town")
                    row["origin"] = {"lat": [("geonames", "2", SEEN, "")]}
            count["confirmed" if old else "added", "with its site" if (code, f) in at else "town" if row.get("lat") else "no place"] += 1
        if s["conf"] == "1":
            s["conf"] = "2"
    print(dict(count))
    if not dry:
        source(SRC, "Obavijesti o namjeri davanja koncesija and council minutes, with the technical data of the areas", "Agencija za medije (Croatia)", "https://aem.hr/kategorija/koncesije/", "regulator", SEEN,
               terms="Single facts (area, frequency, site, position, power) read from public notices. No terms of use found on the site (read 2026-12-29)")
        db.write("hr", "stations", stations)
        db.write("hr", "fm", fm)


if __name__ == "__main__":
    main("--dry" in sys.argv)
