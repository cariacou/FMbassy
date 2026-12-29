"""Greece: the media regulator's register of operating radio stations (ESR, one sheet a prefecture): title, frequency and transmitter site of every private station.

    python tools/importers/gr_esr.py [--dry]        after gr_ert.py; a second run changes nothing

Reads <cache>/../gaps/gr/bnl.xlsx (https://www.esr.gr/wp-content/uploads/bnl.xlsx). Only the register number, title, frequency with site and state are read: the sheets hold owners,
addresses and phone numbers too, which stay out. A station "ΜΛ" (not operating) is left out. "ΑΝΕΚΤΗ ΜΕΤΑΤΟΠΙΣΗ ΣΤΗ ΣΥΧΝΟΤΗΤΑ" names the frequency the spectrum authority lets it use instead.

A station we have on that frequency in that prefecture is the register's when the titles are alike (the row is 3, the station 2: its name comes from Wikipedia); under another title it keeps
its id, takes the register's title, and the row is 2. The others are new. The site is placed by GeoNames near the prefecture's seat; a site it does not know leaves the seat as a town,
on the islands nothing."""
import collections
import difflib
import os
import re
import sys
import unicodedata

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo_places import names as places_of, one  # noqa: E402
from fm_places import km  # noqa: E402
from gr_ert import SEAT  # noqa: E402
from nordeast_lib import source, town  # noqa: E402

import stationdb as db  # noqa: E402

FILE = os.path.join(os.path.dirname(db.REPO), "fmbassy-cache", "gaps", "gr", "bnl.xlsx")
SRC, SEEN, WIKI = "gr-esr-register", "2026-12-29", "gr-wikipedia-list"
SEATS = {**SEAT, "ΑΧΑΪΑΣ": "Πάτρα", "ΗΜΑΘΙΑΣ": "Βέροια", "ΚΑΡΔΙΤΣΑΣ": "Καρδίτσα", "ΚΙΛΚΙΣ": "Κιλκίς", "ΚΟΡΙΝΘΙΑΣ": "Κόρινθος", "ΛΑΡΙΣΗΣ": "Λάρισα", "ΛΕΥΚΑΔΑΣ": "Λευκάδα", "ΠΕΛΛΑΣ": "Έδεσσα",
         "ΠΙΕΡΙΑΣ": "Κατερίνη", "ΡΕΘΥΜΝΟΥ": "Ρέθυμνο", "ΡΟΔΟΠΗΣ": "Κομοτηνή", "ΣΕΡΡΕΣ": "Σέρρες", "ΦΘΙΩΤΙΔΑΣ": "Λαμία", "ΧΑΛΚΙΔΙΚΗΣ": "Πολύγυρος", "ΚΥΚΛΑΔΩΝ": "Ερμούπολη", "ΛΑΣΙΘΙΟΥ": "Άγιος Νικόλαος"}
ISLANDS = {"ΚΥΚΛΑΔΩΝ", "ΔΩΔΕΚΑΝΗΣΟΥ", "ΣΑΜΟΥ", "ΛΕΣΒΟΥ", "ΚΕΦΑΛΛΗΝΙΑΣ"}
SAINT = re.compile(r"(ΑΓΙΟΣ|ΑΓΙΑ|ΑΓΙΟΙ|ΑΓ\.|ΠΡΟΦΗΤΗΣ|ΠΡΟΦ\.|ΟΣΙΟΣ|ΠΑΝΑΓΙΑ|ΛΟΦΟΣ|ΚΑΣΤΡΟ|ΡΑΧΗ|ΚΟΡΥΦΗ|ΥΨΩΜΑ|ΣΤΑΥΡΟΣ)\b")  # many hills have these names and GeoNames has few of them

SOUNDS = (("ου", "u"), ("αυ", "av"), ("ευ", "ev"), ("μπ", "v"), ("ντ", "d"), ("γκ", "g"), ("γγ", "ng"), ("τζ", "tz"), ("χ", "h"), ("ψ", "ps"), ("θ", "th"), ("ξ", "x"), ("φ", "f"), ("αι", "e"), ("ει", "i"), ("οι", "i"))
LETTERS = dict(zip("αβγδεζηικλμνοπρστυω", "avgdeziiklmnoprstio"))
SPELLED = (("ph", "f"), ("ks", "x"), ("ch", "h"), ("kh", "h"), ("ou", "u"), ("oo", "u"), ("y", "i"), ("c", "k"), ("ei", "i"), ("ee", "i"), ("ai", "e"), ("b", "v"), ("w", "v"), ("mp", "v"), ("nt", "d"), ("j", "i"), ("q", "k"))
COMMON = {"radio", "fm", "stereo", "mhz", "to", "tis", "tu", "ton", "ke", "the", "of", "and", "radiofono", "radiofonia", "stathmos", "radiofonikos", "studio", "mousiki", "am", "se", "ta"}


def sound(s):
    """A rough spelling that Greek letters and their Latin renderings share."""
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower().replace("ς", "σ")
    for a, b in SOUNDS:
        s = s.replace(a, b)
    s = "".join(LETTERS.get(c, c) for c in s)
    for a, b in SPELLED:
        s = s.replace(a, b)
    return re.sub(r"(.)\1", r"\1", s)


def alike(a, b):
    p, q = ({w for w in re.findall(r"[a-z]{2,}", re.sub(r"\d[\d.,:]*", " ", sound(x)).replace(".", " ")) if w not in COMMON} for x in (a, b))
    if p & q or any(min(len(x), len(y)) >= 4 and difflib.SequenceMatcher(None, x, y).ratio() >= 0.78 for x in p for y in q):
        return True
    r, s = (re.sub(r"radio|fm|stereo|mhz|[^a-z]", "", sound(t)) for t in (a, b))
    if not r and not s:  # "102.5": the frequency is the name
        return re.findall(r"\d+", a)[:2] == re.findall(r"\d+", b)[:2]
    return bool(r and s) and (min(len(r), len(s)) >= 3 and (r in s or s in r) or difflib.SequenceMatcher(None, r, s).ratio() >= 0.7)


def register():
    """[(prefecture, number, title, kHz, site)] of the stations that operate."""
    out = []
    for sheet in openpyxl.load_workbook(FILE, read_only=True, data_only=True):
        at = None
        for line in sheet.iter_rows(values_only=True):
            c = [re.sub(r"\s+", " ", str(x)).strip() if x is not None else "" for x in line]
            if any("ΣΥΧΝΟΤΗΤΑ" in x for x in c[:20]) and any("ΜΗΤΡΩΟΥ" in x for x in c):
                at = [next(i for i, x in enumerate(c) if any(p in x for p in want) and not re.search("ΑΠΟΘΕΤ|ΕΛΕΓΧ|ΠΡΟΓΕΝ", x))
                      for want in (("ΜΗΤΡΩΟΥ",), ("ΤΡΕΧΟΥΣΑ ΕΠΩ", "ΤΡΕΧΩΝ ΔΙΑΚ"), ("ΣΥΧΝΟΤΗΤΑ",), ("ΚΑΤΑΣΤΑΣΗ", "ΛΕΙΤΟΥΡΓΩΝ ("))]
            elif at and c[0].isdigit():
                number, title, where, state = (c[i] for i in at)
                if state != "Λ":
                    continue
                moved = re.search(r"ΣΥΧΝΟΤΗΤΑ (\d+)(?:[,.](\d+))?", where)
                m = moved or re.search(r"(?<!\d)(8[7-9]|9\d|10[0-8])(?:[,.](\d+))?(?![\d/])", re.sub(r"[(\[].*", "", where))
                khz = int(m[1]) * 1000 + int((m[2] or "0").ljust(3, "0")[:3]) if m else 0
                new_site = re.search(r"ΜΕΤΑΤΟΠΙΣΗ ΣΤΗ ΘΕΣΗ (.+?) ΜΕ ΤΗΝ", where)
                site = new_site[1] if new_site else re.sub(r"[(\[].*|ΑΝΕΚΤΗ ΜΕΤΑΤ.*|(?<!\d)\d+(?:[,.]\d+)?(?!\d)|\bMHZ\b|\bΜΗΖ\b", "", where).strip(" -,.")
                out.append((sheet.title.strip(), number, re.sub(r"(\d),(\d)", r"\1.\2", title), khz, site))
    return out


def place(places, site, seat, island):
    """The hill or village [site] near the prefecture's [seat] -> (lat, lon, kind) or None."""
    words = site.split()
    for n in range(len(words)):
        name = " ".join(words[n:])
        if len(name) < 4 or SAINT.match(name) or n and db.plain_name(name) in {db.plain_name(s) for s in SEATS.values()}:  # "on the road to Kozani"
            continue
        inside = [t for t in places.get(db.plain_name(name), ()) if km(t, seat) <= (220 if island else 60)]
        t = one(inside)
        if t and (t[4] == "T" or not island or n == 0):
            return t[0], t[1], "tx" if t[4] == "T" else "town"
    return None


def main(dry=False):
    stations, fm, names = (db.read("gr", k) for k in ("stations", "fm", "names"))
    by_id, taken, count = {r["id"]: r for r in stations}, {r["id"] for r in stations}, collections.Counter()
    places = places_of("gr")
    told = {(r["station"], r["name"]) for r in names}
    mine = {r["facility"]: r for r in fm if r["src"] == SRC}
    fm = [r for r in fm if not (r["src"] == WIKI and any(m["station"] == r["station"] and m["freq_khz"] == r["freq_khz"] for m in mine.values()))]
    near = collections.defaultdict(list)  # prefecture -> our rows whose town is its seat
    rows = register()
    seats = {}
    for nomos in {r[0] for r in rows}:
        s = town("gr", SEATS[nomos])
        seats[nomos] = float(s["lat"]), float(s["lon"])
    for r in fm:
        if r["src"] in (WIKI, "gr-station-pages") and not r["until"] and r["lat"]:
            nomos = min(seats, key=lambda n: km(seats[n], (float(r["lat"]), float(r["lon"]))))
            near[nomos].append(r)
    used, todo = set(), []
    for x in rows:  # first those under the same title, so that no other takes their row
        nomos, number, title, khz, site = x
        if not 87500 <= khz <= 108000:
            count["no frequency"] += 1
            continue
        if number in mine:
            count["there already"] += 1
            continue
        on = [r for r in near[nomos] if r["freq_khz"] == str(khz) and id(r) not in used and alike(by_id[r["station"]]["name"], title)]
        if on:
            used.add(id(on[0]))
        todo.append((x, on[0] if on else None))
    for (nomos, number, title, khz, site), row in todo:
        same = bool(row)
        if not row:
            rest = [r for r in near[nomos] if r["freq_khz"] == str(khz) and id(r) not in used]
            row = rest[0] if len(rest) == 1 else None
            if row:
                used.add(id(row))
        latin = not re.search("[Ͱ-Ͽ]", title)
        if row:
            i, s = row["station"], by_id[row["station"]]
            alone = sum(r["station"] == i and not r["until"] for r in fm) == 1
            if same or not alone:
                if s["conf"] == "1":
                    s["conf"] = "2"
                other = ("official", title, "3", SRC)
            else:
                other = ("other", s["name"], s["conf"], s["src"])
                s.update(name=title[:80], lang="el-Latn" if latin else "el", name_latin="", conf="3", src=SRC, seen=SEEN)
            if other[1] != s["name"] and (i, other[1]) not in told and len(other[1]) <= 80:
                told.add((i, other[1]))
                names.append(dict(station=i, kind=other[0], lang="el-Latn" if not re.search("[Ͱ-Ͽ]", other[1]) else "el", name=other[1], conf=other[2], src=other[3], seen=SEEN))
            count["same title" if same else "other title"] += 1
            if row["src"] == WIKI:
                fm = [r for r in fm if r is not row]
        else:
            # The station on a frequency nearby, which a list has not followed.
            close = [r for r in near[nomos] if id(r) not in used and abs(int(r["freq_khz"]) - khz) <= 1000 and alike(by_id[r["station"]]["name"], title)]
            if len({r["station"] for r in close}) == 1:
                i = close[0]["station"]
                used.update(id(r) for r in close)
                fm = [r for r in fm if not (any(r is c for c in close) and r["src"] == WIKI)]
                if by_id[i]["conf"] == "1":
                    by_id[i]["conf"] = "2"
                count["other frequency"] += 1
            else:
                i = db.new_id("gr", taken)
                by_id[i] = dict(id=i, kind="station", name=title[:80], lang="el-Latn" if latin else "el", languages="el", conf="3", src=SRC, seen=SEEN)
                stations.append(by_id[i])
                count["new"] += 1
            same = True
        if row and row["src"] == "gr-station-pages":
            row.update(facility=number)
            count["  the station's own page has it"] += 1
            continue
        at = place(places, site, seats[nomos], nomos in ISLANDS)
        new = dict(station=i, freq_khz=str(khz), facility=number, conf="3" if same else "2", src=SRC, seen=SEEN, site=site.title().replace("Σ ", "ς ") if site.isupper() else site)
        if new["site"].endswith("σ"):
            new["site"] = new["site"][:-1] + "ς"
        if at:
            new.update(lat=f"{at[0]:.2f}", lon=f"{at[1]:.2f}", site_kind=at[2], origin={"lat": [("geonames", "2", SEEN, "")]})
            count["  site found"] += 1
        elif nomos not in ISLANDS:
            new.update(site=SEATS[nomos], lat=f"{seats[nomos][0]:.2f}", lon=f"{seats[nomos][1]:.2f}", site_kind="town", origin={"lat": [("geonames", "2", SEEN, "")]})
            count["  the prefecture's seat"] += 1
        fm.append(new)
    print(dict(count))
    if dry:
        return
    source(SRC, "Λειτουργούντες Ραδιοφωνικοί Σταθμοί ανά Νομό (operating radio stations by prefecture)", "National Council for Radio and Television (ESR)", "https://www.esr.gr/wp-content/uploads/bnl.xlsx",
           "regulator", SEEN, terms="Single facts (title, frequency, site, number) of a public register; owners, addresses and phone numbers are not taken. No terms of use on the site, only a copyright line (read 2026-12-29)")
    db.write("gr", "stations", stations)
    db.write("gr", "fm", fm)
    db.write("gr", "names", names)


if __name__ == "__main__":
    main("--dry" in sys.argv)
