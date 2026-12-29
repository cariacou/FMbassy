"""Flanders: the media regulator's lists (VRT transmitters, national, network and local private radio; pages and PDF). Only
station, town, frequency and web address are read, never the postal or telephone data."""
import collections
import html
import re

import pdfplumber

from euwest_lib import cached, cached_date, source

BASE = "https://www.vlaamseregulatormedia.be/nl/radio-tv-en-netwerken/radio/"
NETS = {"Nostalgie+": "Nostalgie+", "Topradio": "TOPradio", "Stadsradio Vlaanderen": "Stadsradio Vlaanderen"}


def pdf(name):
    return pdfplumber.open(cached("dl", "vrm", name)), cached_date(cached("dl", "vrm", name))


def khz(s):
    m = re.search(r"\b(\d{2,3}(?:[.,]\d{1,2})?)\s*m?hz", s, re.I)
    return round(float(m[1].replace(",", ".")) * 1000) if m else 0


def vrm(b, codes):
    def src(id, title, page, seen):
        return source("be-vrm-" + id, title, "Vlaamse Regulator voor de Media", BASE + page, "regulator", seen)

    def row(key, pis, f, s, seen, site, **kw):
        """The PI joins the regulator's row when a name record has that PI on that frequency."""
        have = next(((k, r) for k, r in b._fm.items() if k[0] == key and k[2] == f and k[1] in pis), None)
        if have:
            b._fm.pop(have[0])
            b.fm(key, have[0][1], f, s, max(int(have[1]["conf"]), 2), seen, site=site, **kw)
        else:
            b.fm(key, "", f, s, 3, seen, site=site, **kw)
        return bool(have)

    # VRT
    doc, seen = pdf("vrt_freq_radio_1.pdf")
    s, name, count = src("vrt", "Lijst van de VRT-radiouitzendingen", "openbare-omroeporganisatie-overzicht-radio-uitzendingen", seen), "", collections.Counter()
    own = {"Radio 1": "6301", "Klara": "6303", "Studio Brussel": "6304", "MNM": "6305", "Antwerpen": "6502", "Limburg": "6602", "Oost-Vlaanderen": "6C02", "Vlaams-Brabant": "6402", "West-Vlaanderen": "6B02"}
    radio2 = False
    for line in doc.pages[0].extract_text().split("\n"):
        if line.startswith("DAB"):
            break
        if line.strip() == "Radio 2":
            radio2 = True
        for n in own:
            if line.startswith(n + " ") and (radio2 or n in ("Radio 1", "Klara", "Studio Brussel", "MNM")):
                # "Antwerpen 1000 W" is a site of Klara; "Antwerpen Schoten ..." starts a region.
                if not re.match(re.escape(n) + r" \d", line):
                    name, line = n, line[len(n) + 1:]
                    radio2 = n not in ("Klara", "Studio Brussel", "MNM")
                break
        m = re.match(r"(.+?) (\d+) W (\d+,\d) MHz", line)
        if m and name:
            label = name if name in ("Radio 1", "Klara", "Studio Brussel", "MNM") else "Radio 2 " + name
            key = b.station(label, s, 3, seen)
            count[label] += row(key, {own[name]}, khz(m[3] + " MHz"), s, seen, m[1], erp_kw=f"{int(m[2]) / 1000:g}")
            count["rows"] += 1
    for e in b._ens.values():
        e["blocks"].add("12A")  # the same list: all VRT services on block 12A
    # national networks
    page = "particuliere-radio-omroeporganisaties-landelijke-radio"
    path = cached("dl", "vrm", page + ".html")
    seen = cached_date(path)
    s = src("landelijk", "Landelijke radio-omroeporganisaties", page, seen)
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", open(path, encoding="utf-8").read())
    lines = [x.strip() for x in html.unescape(re.sub(r"<[^>]*>", "\n", t)).split("\n") if x.strip()]
    key = None
    for i, x in enumerate(lines):
        for host, n, p in (("www.joe.be", "Joe", {"63FF", "6309"}), ("www.q-music.be", "Qmusic", {"6306"}), ("www.nostalgie.eu", "Nostalgie Vlaanderen", {"6508"})):
            if host in x:
                key, pis, label = b.station(n, s, 3, seen), p, n
        if key and re.fullmatch(r"\d+[.,]\d+ ?Mhz", x, re.I) and khz(x) >= 87500:
            count[label] += row(key, pis, khz(x), s, seen, lines[i - 1])
            count["rows"] += 1
    # networks
    doc, seen = pdf("lijst_20particuliere_20netwerkradio_27s_20250206_1.pdf")
    s = src("netwerk", "Lijst van de particuliere netwerkradio's", "particuliere-radio-omroeporganisaties-netwerkradio-omroeporganisaties", seen)
    text = "\n".join(p.extract_text() for p in doc.pages)
    for part in re.split(r"(?m)^\d+\) (?=NE/)", text)[1:]:
        first, *rest = part.split("\n")
        n = next((v for k, v in NETS.items() if k.lower() in first.lower()), None)
        f = khz(part)
        if not n or not f or "INGETROKKEN" in part[:200]:
            print("be network row not read:", first[:60], f)
            continue
        key = b.station(n, s, 3, seen, key="nostalgie+" if n == "Nostalgie+" else None)  # not the Walloon Nostalgie
        row(key, {"630B"} if n == "TOPradio" else set(), f, s, seen, re.sub(r"\s*\b\d{4}\b.*", "", rest[0]).strip())
        count["rows"] += 1
    # local stations
    doc, seen = pdf("260818_20VRM_Lijst_Particuliere_Lokale_Radios.pdf")
    s = src("lokaal", "Lijst van de particuliere lokale radio's", "particuliere-radio-omroeporganisaties-lokale-radio-omroeporganisaties", seen)
    for p in doc.pages:
        for table in p.extract_tables():
            for r in table:
                r = [x or "" for x in r]
                if not re.match(r"LR/\d+/\d+", r[0]) or any("INGETROKKEN" in x for x in r):
                    continue
                cell = [x.strip() for x in r[1].split("\n") if x.strip()]
                f = khz(r[1])
                if len(cell) < 3 or not f:
                    print("be local row not read:", r[:2])
                    continue
                num = r[0].split("/")[1]
                site = re.search(r"\bwww\.[\w.-]+|https?://\S+", r[2])
                key = b.station(cell[0], s, 3, seen, key=f"lr{num}-{cell[0].lower()}", website=site[0] if site and site[0].startswith("http") else "https://" + site[0] if site else "")
                b.fm(key, "", f, s, 3, seen, site=" ".join(cell[1:-1])[:80])
                count["local"] += 1
    print("be regulator rows:", dict(count))


def csa(b):
    """French Community: the regulator's list of services authorised in the 2019 frequency plan (independent stations with FM)."""
    path = cached("dl", "csa", "pf.pdf")
    seen, n = cached_date(path), 0
    s = source("be-csa-plan2019", "Liste des services autorisés dans le cadre du plan de fréquences 2019 en FM et DAB+", "Conseil supérieur de l'Audiovisuel", "https://www.csa.be/", "regulator", seen,
               terms="Facts read from the regulator's public list (service, town, frequency); licences of 2019 for nine years")
    for page in pdfplumber.open(path).pages[1:5]:
        for r in page.extract_tables()[0]:
            r = [re.sub(r"\s+", " ", x).strip() for x in r if x is not None]
            r = [x for i, x in enumerate(r) if x or i > 1]
            if len(r) < 3 or r[0] in ("", "Service"):
                continue
            for site, mhz in re.findall(r"([A-ZÀ-Ý][^,\d]*?) ?- ?((?:8[789]|9\d|10[0-7])(?:,\d)?)(?!\d)", r[2]):
                f = round(float(mhz.replace(",", ".")) * 1000)
                if f >= 87500:
                    key = b.station(r[0], s, 3, seen, key="csa-" + r[0].lower(), lang="fr")
                    b.fm(key, "", f, s, 3, seen, site=site.strip(" -").title())
                    n += 1
    print("be CSA rows", n)
