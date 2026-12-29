#!/usr/bin/env python3
"""Brazil: the names stations use, from the member lists of three state associations of broadcasters -> data/br/names.csv

    python tools/importers/br_associations.py       after br_mcom.py

Read from <cache>/br/assoc: amirt-*.html (Minas Gerais, one page per region), agert.html (Rio Grande do Sul), acaert.html (Santa Catarina).
A member is a station of ours when exactly one in its state has the frequency in the town. Only stations known by their call sign alone get a name here:
kind=brand, confidence 1, one source. The station's own page, found with that name, raises it (tools/find_websites.py). Run twice: the same file."""
import collections
import glob
import html
import os
import re
import sys
import unicodedata

from common import CACHE, clean, db

CALL = re.compile(r"(ZY|ZZ|PR)[A-Z]\d+$|(RTR)?FM \d{4,}$")
SMALL = {"De", "Do", "Da", "Dos", "Das", "E", "O", "A", "Em"}


def fold(text):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode())


def cells(row):
    return [clean(html.unescape(re.sub(r"<[^>]+>", "", c))) for c in re.findall(r"(?s)<td[^>]*>(.*?)</td>", row)]


def read(name):
    with open(os.path.join(CACHE, "br", "assoc", name), encoding="utf-8", errors="replace") as f:
        return f.read()


def khz(number, band=""):
    value = float(number.replace(",", "."))
    return round(value * 1000) if value < 109 and band != "AM" else round(value)


def amirt(page):
    town = ""
    for m in re.finditer(r'(?s)<h2 class="elementor-heading-title[^>]*>(.*?)</h2>|jet-team-member__name-first">(.*?)</span>(.*?)(?=jet-team-member__name-first|<h2 class="elementor-heading|$)', page):
        if m[1] is not None:
            town = clean(html.unescape(re.sub("<[^>]+>", "", m[1])))
            continue
        said = re.search(r'__position"><span>\s*(\d{2,4}(?:[.,]\d)?) *(FM|AM)', m[3])
        if said:
            yield town, clean(html.unescape(m[2])), khz(*said.groups())


def agert(page):
    for table in re.findall(r'(?s)<table width="100%".*?</table>', page):
        c = cells(table)
        m = re.search(r"\b(?:FM|AM|OM) - ([\d.,]+) ?([MK])Hz", " ".join(c))
        if m and len(c) > 2:
            yield c[2], re.sub(r"\s*\([^)]*\)$", "", c[0]), khz(m[1], "AM" if m[2] == "K" else "")


def acaert(page):
    for row in re.findall(r"(?s)<tr>(.*?)</tr>", page):
        c = cells(row)
        m = len(c) > 3 and re.match(r"\d{2,4}(?:[.,]\d)?(?!\d)", c[3])
        if m:
            yield c[1], c[0], khz(m[0])


def spelled(name):
    """"RADIO SENTINELA FM" -> "Rádio Sentinela FM"."""
    name = re.sub(r"^R[AÁ]DIO\b", "Rádio", name)
    if any(w.isupper() and len(w) > 3 for w in name.split()):
        name = " ".join(w if re.search(r"\d", w) or w in ("FM", "AM") or not w.isupper() else w.capitalize() for w in name.split())
        name = " ".join(w.lower() if k and w in SMALL else w for k, w in enumerate(name.split()))
    return name.strip(" -.,")


def main():
    members = [("MG", "br-amirt", m) for f in sorted(glob.glob(os.path.join(CACHE, "br", "assoc", "amirt-*.html"))) for m in amirt(read(os.path.basename(f)))]
    members += [("RS", "br-agert", m) for m in agert(read("agert.html"))] + [("SC", "br-acaert", m) for m in acaert(read("acaert.html"))]
    stations = {s["id"]: s for s in db.read("br", "stations")}
    there = collections.defaultdict(set)
    for kind in ("fm", "am"):
        for r in db.read("br", kind):
            if not stations[r["station"]]["until"]:
                there[r["region"][3:], int(r["freq_khz"]), fold(r["site"])].add(r["station"])
    own = {"br-amirt", "br-agert", "br-acaert"}
    seen = {i: db.sources()[i]["fetched"] for i in own}
    names = [n for n in db.read("br", "names") if n["src"] not in own]
    named, count = {n["station"] for n in names if n["kind"] == "brand"}, collections.Counter()
    for state, src, (town, name, frequency) in members:
        found = there.get((state, frequency, fold(town)), ())
        if len(found) != 1:
            count[state, "no station" if not found else "several"] += 1
            continue
        i = next(iter(found))
        if i in named or not CALL.match(stations[i]["name"]) or len(fold(name)) < 4:
            count[state, "has a name"] += 1
            continue
        named.add(i)
        count[state, "named"] += 1
        names.append(dict(station=i, kind="brand", lang="pt", name=spelled(name), conf="1", src=src, seen=seen[src]))
    db.write("br", "names", names)
    print(dict(count))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
