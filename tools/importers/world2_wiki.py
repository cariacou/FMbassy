"""Countries without an open register: the lists of Wikipedia (CC BY-SA, conf 1), raised where Radio-Browser, an operator's list or the
station's own page has the same name on the same frequency. One line a country in PAGES.

    python tools/importers/world2_wiki.py [cc ...]"""
import os
import re
import sys
import urllib.parse

from world2_build import Build, case, wikipedia
from world2_lib import BARRED, blocks, db, district, freqs, norm, town, wiki

FREQ = re.compile(r"freq|frec|fréq|mhz|khz|част|^fm$|^am$|^fm |^am ", re.I)
NAME = re.compile(r"^(name|nombre|nom|emisora|radio|station|radio station|call ?sign|stations?|english name|radio channel|назва.*|программа|радиостанция)$", re.I)
PLACE = re.compile(r"city|town|locati|localidad|district|area served|cover|broadcast region|^place|region|headquarter|ville|город|province", re.I)
OLD = re.compile(r"defunct|difunt|cambios|referenc|dejaron|former|desaparecid|internet|online|stream|web|closed|reference|external|see also|history|foreign|censor|shortwave|digital|dab|bibliograph|disparu|note|enlaces|desativ|televi|outside|abroad", re.I)
DEAD = re.compile(r"\b(defunct|closed|off.?air|inactive|desaparecid|formerly on|ceased|planned|webradio|not on air|suspended|silent)\b", re.I)


def records(page, place_of=None):
    """[(name, band, kHz, place, other cells)]"""
    for heads, kind, body in blocks(page):
        if OLD.search(heads) or kind == "p":
            continue
        last = "|".join(heads.split(" / ")[::-1])                # "Moscow / FM": the town may stand above the band
        if kind == "table":
            yield from _table(body, last)
        else:
            for line in body:
                yield from _line(line, last)


def _table(rows, heading):
    band = None
    head = None
    for r in rows:
        low = [c.lower().replace("\n", " ").strip() for c in r]
        if len(set(low)) == 1 and len(low) > 1:                       # a title across the table
            band = "am" if re.search(r"amplitud|\bam\b", low[0]) else "fm" if re.search(r"frecuencia mod|frequency mod|\bfm\b", low[0]) else band
            continue
        ni = [i for i, h in enumerate(low) if NAME.search(h)]
        fi = [i for i, h in enumerate(low) if FREQ.search(h)]
        if ni and fi and not freqs(" ".join(low)):
            named = [i for i in ni if not re.search(r"call ?sign", low[i])] or ni
            head = (named[0], [i for i in fi if i != named[0]], next((i for i, h in enumerate(low) if PLACE.search(h) and i not in fi and i != named[0]), None), low)
            continue
        if not head or len(r) <= max([head[0]] + head[1]):
            continue
        n, fi, pi, titles = head
        text = " ".join(r)
        if DEAD.search(text):
            continue
        for i in fi:
            b = "am" if re.search(r"khz|^am\b|\bam$", titles[i]) and "fm" not in titles[i] else "fm" if re.search(r"mhz|\bfm\b", titles[i]) and "am" not in titles[i].split() else band
            found = freqs(r[i].replace("\n", " "), b)
            for bb, k in found:
                yield r[n].split("\n")[0], bb, k, (r[pi].split("\n")[0] if pi is not None and pi < len(r) else "#" + heading), dict(zip(titles, r))


def _line(line, heading):
    if "\n" in line or DEAD.search(line) or len(line) > 260:
        return
    f = freqs(line)
    one = [m for m in re.finditer(r"\b(\d{2,4}(?:[.,]\d+)?)\s*(?:MHz|kHz|FM|AM)\b", line, re.I) if freqs(m.group(0))]
    one = one[0] if len(one) == 1 else None                  # "Studio 21 87.8 FM - hits of 1970-2000": one figure has a unit, that is it
    if one:
        f = freqs(one.group(0))
    if not f or len(f) > 6:
        return
    m = re.match(r"(?:FM|AM)?\s*(\d{2,4}(?:[.,]\d+)?)\s*(?:MHz|kHz|FM|AM)?\s*(?:FM|AM)?\s*[-–:.]?\s*(?=\S*[^\W\d])(.+)", line, re.I)
    if m and freqs(m.group(1)) and len(f) == 1:
        name = re.split(r"\s[-–(]|\s*\(|,|: ", m.group(2))[0]
        yield name, f[0][0], f[0][1], "#" + heading, {}
        return
    first = one or re.search(r"\d{2,4}(?:[.,]\d+)?\s*(?:MHz|kHz|FM|AM|,|\)|$|-| )", line)
    if not first:
        return
    name = line[:first.start()]
    pairs = [(p.strip(" -–("), k) for p, k in re.findall(r"([^\W\d][\w .'-]{2,30}?)\s*[-–:]\s*(\d{2,3}[.,]\d+)", line[line.find("("):])] if "(" in name else []
    parts = [x.strip(" -–:,)") for x in re.split(r"\(|,| [-–] |fr[ée]quence", name, flags=re.I)]
    name, middle = parts[0], next((x for x in parts[1:] if x), "")
    if len(pairs) > 1 or pairs and "(" in line[:first.start()]:
        for p, k in pairs:
            for b, khz in freqs(k):
                yield name, b, khz, p, {}
        return
    tail = re.sub(r"^\s*(MHz|kHz|FM|AM)?[\s)–-]*", "", line[first.end():], flags=re.I)
    for b, k in f if len(f) == 1 else []:
        yield name, b, k, "#" + "|".join(x for x in (middle, re.split(r"[-–,(]", tail)[0].strip(), heading) if x), {}


#      cc: (country, language of the names, languages on air, FM raster, AM raster, [(wiki, article)], default place)
PAGES = {
    "bo": ("Bolivia", "es", "es qu ay", 100, 10, [("es", "Anexo:Emisoras de radio en Bolivia")], ""),
    "uy": ("Uruguay", "es", "es", 100, 10, [("es", "Radio en Uruguay")], ""),
    "np": ("Nepal", "en", "ne", 100, 9, [("en", "List of FM radio stations in Nepal")], ""),
    "mg": ("Madagascar", "fr", "mg fr", 100, 9, [("fr", "Liste des stations de radio à Madagascar")], ""),
    "ge": ("Georgia", "en", "ka", 100, 9, [("en", "List of radio stations in Georgia (country)")], ""),
    "xk": ("Kosovo", "sq", "sq sr", 100, 9, [("en", "List of radio stations in Kosovo")], ""),
    "by": ("Belarus", "en", "ru be", 100, 9, [("en", "List of radio stations in Belarus")], ""),
    "ru": ("Russia", "en", "ru", 100, 9, [("en", "List of radio stations in Russia")], ""),
    "jm": ("Jamaica", "en", "en", 100, 10, [("en", "List of radio stations in Jamaica")], ""),
    "bd": ("Bangladesh", "en", "bn", 100, 9, [("en", "List of radio stations in Bangladesh")], ""),
    "ve": ("Venezuela", "es", "es", 100, 10, [("en", "List of radio stations in Venezuela")], ""),
    "cr": ("Costa Rica", "es", "es", 100, 10, [("en", "List of radio stations in Costa Rica")], ""),
    "ni": ("Nicaragua", "es", "es", 100, 10, [("en", "List of radio stations in Nicaragua")], ""),
    "cu": ("Cuba", "es", "es", 100, 10, [("en", "List of radio stations in Cuba")], ""),
    "gy": ("Guyana", "en", "en", 100, 10, [("en", "List of radio stations in Guyana")], ""),
    "bb": ("Barbados", "en", "en", 100, 10, [("en", "List of radio stations in Barbados")], ""),
    "bz": ("Belize", "en", "en es", 100, 10, [("en", "List of radio stations in Belize")], ""),
    "tt": ("Trinidad and Tobago", "en", "en", 100, 10, [("en", "List of radio stations in Trinidad and Tobago")], ""),
    "zw": ("Zimbabwe", "en", "en sn nd", 100, 9, [("en", "List of radio stations in Zimbabwe")], ""),
    "sl": ("Sierra Leone", "en", "en kri", 100, 9, [("en", "List of radio stations in Sierra Leone")], ""),
    "af": ("Afghanistan", "en", "fa ps", 100, 9, [("en", "List of radio stations in Afghanistan")], ""),
    "pw": ("Palau", "en", "en pau", 100, 9, [("en", "List of radio stations in Palau")], ""),
    "ye": ("Yemen", "en", "ar", 100, 9, [("en", "List of radio stations in Yemen")], ""),
    "lr": ("Liberia", "en", "en", 100, 9, [("en", "List of radio stations in Liberia")], "Monrovia"),
    "fm": ("Micronesia", "en", "en", 100, 9, [("en", "List of radio stations in the Federated States of Micronesia")], ""),
    "pk": ("Pakistan", "en", "ur en", 100, 9, [("en", "List of radio stations in Pakistan")], ""),
    "mu": ("Mauritius", "en", "en fr mfe", 100, 9, [("en", "List of radio stations in Mauritius")], ""),
}


NONE = {cc: (n, l.split()[0], l, 100, am, [], "") for cc, n, l, am in (
    ("ad", "Andorra", "ca", 9), ("li", "Liechtenstein", "de", 9), ("mc", "Monaco", "fr", 9), ("sm", "San Marino", "it", 9), ("va", "Vatican City", "it", 9),
    ("am", "Armenia", "hy", 9), ("az", "Azerbaijan", "az", 9), ("kz", "Kazakhstan", "ru kk", 9), ("ec", "Ecuador", "es", 10), ("gt", "Guatemala", "es", 10), ("sv", "El Salvador", "es", 10),
    ("ke", "Kenya", "en sw", 9), ("tz", "Tanzania", "sw en", 9), ("ng", "Nigeria", "en", 9), ("sn", "Senegal", "fr wo", 9), ("cm", "Cameroon", "fr en", 9), ("dz", "Algeria", "fr ar", 9),
    ("tn", "Tunisia", "fr ar", 9), ("jo", "Jordan", "en ar", 9), ("lb", "Lebanon", "en ar", 9), ("om", "Oman", "en ar", 9), ("bh", "Bahrain", "en ar", 9), ("iq", "Iraq", "en ar ku", 9),
    ("vn", "Vietnam", "vi", 9), ("kh", "Cambodia", "en km", 9), ("la", "Laos", "en lo", 9), ("mm", "Myanmar", "en my", 9),
    ("ag", "Antigua and Barbuda", "en", 10), ("ao", "Angola", "pt", 9), ("bi", "Burundi", "fr rn", 9), ("bn", "Brunei", "ms en", 9), ("bs", "Bahamas", "en", 10), ("bt", "Bhutan", "en dz", 9),
    ("bw", "Botswana", "en tn", 9), ("cd", "Congo (Kinshasa)", "fr ln sw", 9), ("cf", "Central African Republic", "fr sg", 9), ("cg", "Congo (Brazzaville)", "fr ln", 9), ("cv", "Cape Verde", "pt", 9),
    ("dj", "Djibouti", "fr ar so", 9), ("dm", "Dominica", "en", 10), ("er", "Eritrea", "en ti", 9), ("et", "Ethiopia", "en am", 9), ("fj", "Fiji", "en fj", 9), ("ga", "Gabon", "fr", 9),
    ("gd", "Grenada", "en", 10), ("gm", "Gambia", "en", 9), ("gn", "Guinea", "fr", 9), ("gq", "Equatorial Guinea", "es fr", 9), ("gw", "Guinea-Bissau", "pt", 9), ("ht", "Haiti", "fr ht", 10),
    ("ir", "Iran", "fa", 9), ("kg", "Kyrgyzstan", "ru ky", 9), ("ki", "Kiribati", "en", 9), ("km", "Comoros", "fr", 9), ("kn", "Saint Kitts and Nevis", "en", 10), ("kp", "North Korea", "ko", 9),
    ("lc", "Saint Lucia", "en", 10), ("ls", "Lesotho", "en st", 9), ("ly", "Libya", "ar", 9), ("mh", "Marshall Islands", "en mh", 9), ("ml", "Mali", "fr bm", 9), ("mn", "Mongolia", "mn", 9),
    ("mr", "Mauritania", "fr ar", 9), ("mv", "Maldives", "dv en", 9), ("mw", "Malawi", "en ny", 9), ("mz", "Mozambique", "pt", 9), ("na", "Namibia", "en af", 9), ("ne", "Niger", "fr ha", 9),
    ("nr", "Nauru", "en", 9), ("pg", "Papua New Guinea", "en tpi", 9), ("rw", "Rwanda", "rw en fr", 9), ("sb", "Solomon Islands", "en", 9), ("sc", "Seychelles", "en fr", 9), ("sd", "Sudan", "ar", 9),
    ("so", "Somalia", "so", 9), ("sr", "Suriname", "nl", 10), ("ss", "South Sudan", "en", 9), ("st", "São Tomé and Príncipe", "pt", 9), ("sy", "Syria", "ar", 9), ("sz", "Eswatini", "en ss", 9),
    ("td", "Chad", "fr ar", 9), ("tg", "Togo", "fr", 9), ("tj", "Tajikistan", "tg", 9), ("tl", "Timor-Leste", "pt tet", 9), ("tm", "Turkmenistan", "tk", 9), ("to", "Tonga", "en to", 9),
    ("tv", "Tuvalu", "en", 9), ("uz", "Uzbekistan", "uz ru", 9), ("vc", "Saint Vincent and the Grenadines", "en", 10), ("vu", "Vanuatu", "en bi", 9), ("ws", "Samoa", "en sm", 9), ("zm", "Zambia", "en", 9),
    # territories
    ("gl", "Greenland", "kl da", 9), ("fo", "Faroe Islands", "fo", 9), ("gi", "Gibraltar", "en es", 9), ("im", "Isle of Man", "en", 9), ("je", "Jersey", "en", 9), ("gg", "Guernsey", "en", 9),
    ("re", "Réunion", "fr", 9), ("gp", "Guadeloupe", "fr", 10), ("mq", "Martinique", "fr", 10), ("gf", "French Guiana", "fr", 10), ("nc", "New Caledonia", "fr", 9), ("pf", "French Polynesia", "fr", 9),
    ("yt", "Mayotte", "fr", 9), ("aw", "Aruba", "pap nl", 10), ("cw", "Curaçao", "pap nl", 10), ("bq", "Caribbean Netherlands", "pap nl en", 10), ("sx", "Sint Maarten", "en nl", 10), ("bm", "Bermuda", "en", 10),
    ("ky", "Cayman Islands", "en", 10), ("vg", "British Virgin Islands", "en", 10), ("ai", "Anguilla", "en", 10), ("ms", "Montserrat", "en", 10), ("tc", "Turks and Caicos Islands", "en", 10),
    ("fk", "Falkland Islands", "en", 9), ("sh", "Saint Helena", "en", 9), ("ck", "Cook Islands", "en", 9), ("ps", "Palestine", "ar", 9))}


def fill(b, pages, default=""):
    """Adds the rows of the articles to the Build [b]."""
    src = b.cc + "-wikipedia"
    used = []
    for lang, title in pages:
        html = wiki(lang, title, False)
        if not html or BARRED.search(html):
            print("  not used:", lang, title, "(cites a barred source)" if html else "(missing)")
            continue
        used.append((lang, title))
        for name, band, khz, place, cells in records(html):
            name = re.sub(r"(?i)\s*[-–(]*\s*\b(8[7-9]|9\d|10[0-8])[.,]\d+\s*(mhz|fm)?\)?\s*$|\s+\d{3,4}\s*(khz|am)$|^HR[A-Z-]{2,4}\s+", "", re.sub(r"\[\w*\]", "", name)).strip()
            if len(norm(name)) < 2 or re.fullmatch(r"(?i)(radio|fm|am|stereo|emisora|la|the)?", name.strip()) or len(name.split()) > 9:
                b.count["no usable name"] += 1
                continue
            if place.startswith("#"):                    # a list's words around the name: only what is a place counts
                place = next((x for x in place[1:].split("|") if town(b.cc, x) or b.region_named(x) or district(b.cc, x) or re.match("(?i)(ville|province)", x)), "")
            place = re.sub(r"(?i)^(ville|commune|city|ciudad) (d['’e]|of)\s*(?=\S)", "", place)
            region = ""
            m = re.search(r"(?i)(departamento|province|provincia|region|parish|district|zoba)\s*(del|de|d'|of)?\s*(.+)", place)
            if not town(b.cc, place):
                region = b.region_named(m.group(3) if m else place)
            b.add(src, 1, case(name), band, khz, place="" if region or re.search(r"(?i)nation|country|stations|^fm|^am|" + b.name, place) else place or default, region=region,
                  callsign=next((re.sub(r"\W", "", v) for k, v in cells.items() if re.search("call ?sign|caracter[ií]stica", k) and re.fullmatch(r"[A-Z0-9]{3,8}", re.sub(r"\W", "", v)) and re.search("[A-Z]{2}", v)), ""))
    if used:
        wikipedia(src, "; ".join(t for _, t in used), f"https://{used[0][0]}.wikipedia.org/wiki/" + urllib.parse.quote(used[0][1].replace(" ", "_")))


def main(ccs):
    from world2_pages import own, tables
    for cc in ccs or [c for c in list(PAGES) + list(NONE) if c not in ("pk", "tt", "vn", "kz")]:
        name, lang, languages, step, am, pages, default = (PAGES.get(cc) or NONE[cc])
        b = Build(cc, name, lang, languages, step, am)
        own(b)
        tables(b)
        fill(b, pages, default)
        b.confirm()
        if not b.tx:
            print(cc, "nothing")
            left = os.path.join(db.ROOT, "data", cc)
            if os.path.isdir(left) and os.listdir(left) == ["regions.csv"]:      # a folder without stations is an error
                os.remove(os.path.join(left, "regions.csv"))
                os.rmdir(left)
            continue
        if not pages:
            b.save("No open register or list found: the stations whose own pages give a frequency, and relays from the operator's own list.", "The stations' own pages only", "partial")
            continue
        b.save("No open register found: Wikipedia's list; rows that Radio-Browser, the operator or the station's own page confirms are in the pack.",
               "Wikipedia's list, confirmed by Radio-Browser or by the stations' own pages", "major")


if __name__ == "__main__":
    main(sys.argv[1:])
