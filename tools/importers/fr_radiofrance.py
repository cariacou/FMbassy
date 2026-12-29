"""France: the transmitters of Radio France that the other importers miss.

    python tools/importers/fr_radiofrance.py [--dry]        after fr_codes.py and before fm_places.py; a second run changes nothing

1. The regulator's decisions that move Radio France's programmes to other frequencies (Journal officiel, tables "fréquence autorisée / fréquence réaménagée"): the new ones (3).
2. French Wikipedia's articles about the main transmitting sites (<cache>/gaps/fr/em/*.html): Radio France's licences there are older than the open texts of the Journal officiel, so only
   the articles have them (1). Where one of our better rows has another programme on the frequency near the site, or the same programme on another frequency there, the article is old
   and gives nothing.
3. The towns' leaflets about major risks (DICRIM, <cache>/gaps/fr/dicrim/found.jsonl, georisques.gouv.fr) tell people which station to listen to on which frequency: a row of 2. that one
   within 80km confirms becomes 2. A national programme that only a leaflet has is 1.
Radio France's own site forbids datasets made from it, and the regulator's search needs its consent: neither is used."""
import collections
import glob
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from euwest_lib import cached, source  # noqa: E402
from fm_places import km  # noqa: E402

import stationdb as db  # noqa: E402

GAPS = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps", "fr")
JO, WIKI, RISKS, SEEN = "fr-jorf-radiofrance", "fr-wikipedia-transmitters", "fr-dicrim-leaflets", "2026-12-29"
NAMES = {"franceinter": "France Inter", "franceculture": "France Culture", "francemusique": "France Musique", "franceinfo": "franceinfo", "fip": "FIP", "mouv": "Mouv'"}
OLD = {"paysdesavoie": "ici Pays de Savoie", "paris": "ici Paris Île-de-France", "107.1": "ici Paris Île-de-France"}
HILLS = {"Émetteur du mont Ventoux": (44.174, 5.279), "Émetteur du pic du Midi de Bigorre": (42.937, 0.141), "Émetteur du mont Pinçon": (48.971, -0.617), "Émetteur de la Rhune": (43.309, -1.636),
         "Émetteur du mont du Chat": (45.666, 5.808), "Émetteur du mont Lambert": (50.717, 1.653)}


def cell(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(style|script).*?</\1>", "", s)))).strip()


def tables(x):
    for m in re.finditer(r"<table.*?</table>", x, re.S):
        yield [[cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)] for r in re.findall(r"<tr[^>]*>(.*?)</tr>", m[0], re.S)]


def khz(s):
    m = re.match(r"(\d{2,3})(?:[.,](\d))?", s)
    k = int(m[1]) * 1000 + int(m[2] or 0) * 100 if m else 0
    return k if 87500 <= k <= 108000 else 0


def programme(text, by_name):
    """Our station of Radio France for the name an article or a decision writes, None when it is none of its."""
    t = re.sub(r"[^a-z0-9.é]", "", re.sub(r"\[.*?\]", "", text).lower().replace("é", "e").replace("î", "i").replace("ô", "o"))
    for k, n in NAMES.items():
        if t.startswith(k):
            return by_name.get(n)
    m = re.match(r"(?:francebleu|ici)(.+)", t)
    if not m:
        return None
    if m[1] in OLD:
        return by_name.get(OLD[m[1]])
    for n, s in by_name.items():
        if n.startswith("ici ") and re.sub(r"[^a-z0-9]", "", db.plain_name(n[4:])) == re.sub(r"[^a-z0-9]", "", db.plain_name(m[1])):
            return s
    return None


def moved():
    """[(zone, programme, new kHz)] of the decisions in force."""
    out = {}
    for line in open(cached("dl", "jorf_fm.jsonl"), encoding="utf-8"):
        if "réaménagée" not in line or "Radio France" not in line:
            continue
        x = json.loads(line)[-1]
        if not re.search(r"modifiant des décisions portant autorisation", x):
            continue
        for rows in tables(x):
            head = [c.lower() for c in rows[0]] if rows else []
            new = next((i for i, c in enumerate(head) if "réaménagée" in c), None)
            zone, what = (next((i for i, c in enumerate(head) if c.startswith(w)), None) for w in ("zone", "programme"))
            if None in (new, zone, what):
                continue
            for r in rows[1:]:
                if len(r) == len(head) and khz(r[new]):
                    out[r[zone].casefold(), r[what]] = (r[zone], r[what], khz(r[new]))
    return list(out.values())


def articles():
    """[(site, lat, lon, programme as written, kHz, kW)]"""
    for path in sorted(glob.glob(os.path.join(GAPS, "em", "*.html"))):
        h = open(path, encoding="utf-8").read()
        name = cell(re.search("<title>(.*?)</title>", h)[1]).split(" — ")[0]
        m = re.search(r'data-lat="([\d.-]+)" data-lon="([\d.-]+)"', h)
        at = (float(m[1]), float(m[2])) if m else HILLS.get(name)
        if not at or re.search("(?i)fmscan|fmlist", h):
            continue
        site = re.sub(r"^(Émetteurs?|Sites? d'émission|Site de diffusion|Sites émetteurs|Tour hertzienne|Tour métallique) (du |de la |de l'|des |de |d')?", "", name)
        for rows in tables(h):
            for r in rows:
                i = next((i for i, c in enumerate(r) if re.match(r"(8[789]|9\d|10[0-7])([.,]\d+)?( ?MHz)?( \[.*)?$", c)), None)
                if i is None or len(r) < 2 or not khz(r[i]):
                    continue
                kw = next((float(p[1].replace(",", ".").replace(" ", "")) * (1 if p[2] == "kW" else 0.001) for c in r if (p := re.match(r"([\d ]+(?:[.,]\d+)?) ?(kW|W)\b", c))), 0)
                yield site[:1].upper() + site[1:], *at, r[i + 1] if i == 0 else r[0], khz(r[i]), kw


def leaflets(by_name):
    """[(station id, kHz, lat, lon)]"""
    out = []
    for line in open(os.path.join(GAPS, "dicrim", "found.jsonl"), encoding="utf-8"):
        d = json.loads(line)
        t = re.sub(r"\s+", " ", d["t"])
        for m in re.finditer(r"(?i)(France ?Inter|France ?Info|France ?Culture|France ?Musique|France ?Bleu|\bici\b)([^\d]{0,45}?)(8[789]|9\d|10[0-7])(?:[.,](\d))?(?!\d)", t):
            if re.search(r"(?i)france ?(inter|info|bleu|culture|musique)", m[2]):
                continue
            out.append((m[1].lower().replace(" ", ""), int(m[3]) * 1000 + int(m[4] or 0) * 100, float(d["lat"]), float(d["lon"]), d["n"]))
    return out


def main(dry=False):
    stations, fm, count = db.read("fr", "stations"), db.read("fr", "fm"), collections.Counter()
    by_name = {s["name"]: s["id"] for s in stations if not s["until"]}
    name_of = {i: n for n, i in by_name.items()}
    fm = [r for r in fm if r["src"] not in (JO, WIKI, RISKS)]  # made anew
    good = [r for r in fm if not r["until"] and r["freq_khz"] and r["conf"] != "1"]
    for zone, what, k in moved():
        i = programme(what, by_name)
        if not i:
            count["no such programme"] += 1
            continue
        plain = re.sub(r"\W", "", db.plain_name(zone))
        if any(r["station"] == i and r["freq_khz"] == str(k) and re.sub(r"\W", "", db.plain_name(r["site"])) == plain for r in good):
            count["decision: had"] += 1
            continue
        small = {"de", "du", "des", "la", "le", "les", "en", "et", "sur", "sous", "aux", "au", "d", "l"}
        site = re.sub(r"[^\W\d_]+", lambda m: m[0].lower() if m[0].lower() in small and m.start() else m[0].capitalize(), zone) if zone.isupper() else zone
        r = dict(station=i, freq_khz=str(k), site=site, conf="3", src=JO, seen=SEEN, until="", lat="", lon="", region="")
        fm.append(r)
        good.append(r)
        count["decision: added"] += 1
    said = leaflets(by_name)
    seen = set()
    for site, lat, lon, what, k, kw in articles():
        i = programme(what, by_name)
        if not i or (i, k, site) in seen:
            continue
        seen.add((i, k, site))
        near = [r for r in good if r["lat"] and km((lat, lon), (float(r["lat"]), float(r["lon"]))) < 35]
        if any(r["station"] == i and r["freq_khz"] == str(k) for r in near):
            count["article: had"] += 1
        elif any(r["freq_khz"] == str(k) for r in near):
            count["article: old, another programme is on the frequency"] += 1
        elif any(r["station"] == i and km((lat, lon), (float(r["lat"]), float(r["lon"]))) < 8 for r in near):
            count["article: old, the programme has another frequency there"] += 1
        else:
            short = re.sub(r"[^a-z]", "", name_of[i].lower())
            by = [x for x in said if x[1] == k and km((lat, lon), x[2:4]) < 80 and (short.startswith(x[0]) or x[0] == "francebleu" and short.startswith("ici"))]
            count["article and leaflet" if by else "article alone"] += 1
            fm.append(dict(station=i, freq_khz=str(k), site=site, site_kind="tx", lat=f"{lat:.2f}", lon=f"{lon:.2f}", erp_kw=f"{kw:g}" if kw else "", conf="2" if by else "1", src=WIKI, seen=SEEN,
                           origin={"freq_khz": [(RISKS, "2", SEEN, "https://www.georisques.gouv.fr/")]} if by else {}))
    for who, k, lat, lon, town in sorted(set(said)):
        i = by_name.get(NAMES.get(who))
        if not i or any(r["freq_khz"] == str(k) and r.get("lat") and km((lat, lon), (float(r["lat"]), float(r["lon"]))) < 60 for r in fm if not r.get("until")):
            continue
        count["leaflet alone"] += 1
        fm.append(dict(station=i, freq_khz=str(k), site=town, site_kind="town", lat=f"{lat:.2f}", lon=f"{lon:.2f}", conf="1", src=RISKS, seen=SEEN))
    print(dict(count), "| leaflets with a frequency:", len(said))
    if not dry:
        source(JO, "Journal officiel: decisions that move programmes of Radio France to other frequencies", "DILA", "https://echanges.dila.gouv.fr/OPENDATA/JORF/", "regulator", SEEN, licence="etalab-2.0",
               terms="Licence Ouverte 2.0 (Etalab): reuse free, source and date of the last update named", attribution="Direction de l'information légale et administrative (DILA), Journal officiel de la République française, articles published up to 2026-11")
        source(WIKI, "Articles about French transmitting sites (category Émetteur de radiofréquences en France)", "Wikipedia contributors", "https://fr.wikipedia.org/wiki/Cat%C3%A9gorie:%C3%89metteur_de_radiofr%C3%A9quences_en_France",
               "contribution", SEEN, licence="CC-BY-SA-4.0", terms="CC BY-SA 4.0. Programmes, frequencies and powers read from the tables; pages that cite FMLIST or FMSCAN are left out")
        source(RISKS, "Information leaflets of the towns about major risks (DICRIM)", "French towns, through Géorisques (BRGM and the ministry of ecology)", "https://www.georisques.gouv.fr/", "open-data", SEEN, licence="etalab-2.0",
               terms="Licence Ouverte for public data (mentions légales, read 2026-12-29); only the frequency of a station is read")
        db.write("fr", "fm", fm)


if __name__ == "__main__":
    main("--dry" in sys.argv)
