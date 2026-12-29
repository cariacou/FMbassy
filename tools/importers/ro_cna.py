"""Romania: the audiovisual council's register of terrestrial radio licences (town, county, frequency, programme, owner) and its list of the public
broadcaster's transmitters. Neither has PI codes."""
import os
import re
import sys

import pdfplumber

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import Build, cached, county, day, khz, near, norm, source, town  # noqa: E402

PRIVATE = "Radio_Licente_audiovizuale_47a6d297fb.pdf"
PUBLIC = "Frecventele_serviciilor_de_programe_Radio_ale_SRR_SITE_b0187e0343.pdf"
# The PDFs' own font has the Romanian letters on ASCII signs.
FONT = str.maketrans({"{": "Ș", "}": "Ț", "|": "Ă", "~": "Î", chr(92): "ă", "[": "ș", "]": "ț", "`": "î"})
KEEP = {"FM", "ZU", "RFI", "EBS", "RFM", "MDI", "AS", "NET", "S.O.S.", "BBC", "CNM", "XXI", "TV", "LBM", "GMC", "SRL", "M1", "9FM", "OXO"}
SMALL = {"de", "lui", "la", "din", "cel", "și"}
FIX = {"KISS FM": "Kiss FM", "PRO FM": "Pro FM", "DIGI FM": "Digi FM", "RFI ROMÂNIA": "RFI România", "ITSY BITSY": "Itsy Bitsy", "TRAFICFM.RO": "TraficFM", "RADIO ENERGY 87,9 MHZ": "Radio Energy",
       "RADIO ROMÂNIA MUZICAL GEORGE ENESCU": "Radio România Muzical", "PROGRAMUL MAGHIAR-GERMAN": "Radio România – programul maghiar și german", "MEDIAȘ 725": "Mediaș 725",
       "RADIO TOP '91": "Radio Top '91", "RFM SFÂNTU GHEORGHE": "RFM Sfântu Gheorghe", "MARIA RADIO": "Mária Rádió Erdély", "SZEPVIZ FM": "Szépvíz FM", "SLAGER RADIO": "Sláger Rádió",
       "RADIO ERDELY FM": "Erdély FM", "PLUSZ FM": "Plusz FM", "PAPRIKA RADIO FM": "Paprika Rádió"}
LANGUAGE = {"MARIA RADIO": "hu", "SZEPVIZ FM": "hu", "SLAGER RADIO": "hu", "RADIO ERDELY FM": "hu", "PLUSZ FM": "hu", "PAPRIKA RADIO FM": "hu"}
GENRE = {"Generalist": "", "RELIGIOS": "religion", "INFORMATIV": "news", "MUZICAL - ROCK": "rock", "MUZICAL DANCE": "other-music", "SPORT": "sport"}
SRR = "Societatea Română de Radiodifuziune"
# County names of the list where GeoNames has another form.


def title(name):
    if name.upper() in FIX:
        return FIX[name.upper()]
    words = re.split(r"([ -])", name)
    return "".join(w if w.upper() in KEEP or not w.isupper() else w.lower() if w.lower() in SMALL else w if re.fullmatch(r"(\w\.)+", w) else w[:1] + w[1:].lower() for w in words)


def licences(path):
    """The rows with a frequency: dict(loc, jud, name, gen, own, freq). The cells of a row are on one line, long ones go on below it."""
    cols = {"loc": (0, 90), "jud": (90, 172), "name": (212, 330), "gen": (330, 421), "own": (421, 580)}
    for page in pdfplumber.open(path).pages:
        words = [dict(w, text=w["text"].translate(FONT).strip()) for w in page.extract_words(keep_blank_chars=True, x_tolerance=2)]
        tops = [w for w in words if 170 < w["x0"] < 216 and re.search(r"\d|INTERNET|SATELIT|REȚELE", w["text"])]
        for f in tops:
            if not re.fullmatch(r"\d+\.\d+", f["text"]):
                continue
            row = {"freq": f["text"]}
            below = min([t["top"] for t in tops + [w for w in words if 90 <= w["x0"] < 172] if t["top"] > f["top"] + 5] + [f["top"] + 24])
            for k, (a, z) in cols.items():
                hit = [w for w in words if a <= w["x0"] < z and w not in tops and f["top"] - 4 <= w["top"] < min(below - 4, f["top"] + 24)
                       and not re.search(r"Serviciul|Pag\.", w["text"])]
                row[k] = re.sub(r"\s+", " ", " ".join(w["text"] for w in sorted(hit, key=lambda w: (round(w["top"]), w["x0"])))).strip()
            yield row


def public(path):
    """The public broadcaster's rows: name, site, county, frequency text."""
    for page in pdfplumber.open(path).pages:
        lines = {}
        for w in page.extract_words(keep_blank_chars=True, x_tolerance=2):
            lines.setdefault(round(w["top"]), []).append((w["x0"], w["text"].translate(FONT).strip()))
        for cells in lines.values():
            cell = lambda a, z: " ".join(t for x, t in sorted(cells) if a <= x < z)
            if re.match(r"\d", cell(425, 486)):
                yield cell(0, 200), cell(200, 345), cell(345, 425), cell(425, 486)


def place(site, judet):
    """Town coordinates inside the county; a mountain of that name when there is no town."""
    code = county("ro", judet)
    for part in [site] + re.split(r" ?- ?", site)[::-1]:
        part = re.sub(r"^DR\. TR\. ", "Drobeta-Turnu ", part)
        t = town("ro", part, code) if code else town("ro", part)
        if t:
            return t
    seat = town("ro", judet, code) if code else {}
    return near("ro", site, float(seat["lat"]), float(seat["lon"])) if seat else {}


def main():
    b, missing = Build("ro", "ro"), set()
    src, seen = "ro-cna-radio", day("ro", PRIVATE)
    source(src, "Licențe audiovizuale pentru difuzarea terestră a serviciilor de programe de radiodifuziune (17.08.2026)", "Consiliul Național al Audiovizualului",
           "https://media.cna.ro/" + PRIVATE, "regulator", seen, terms="Public register of the licences; programme, town, frequency and owner taken as facts")
    rows = list(licences(cached("ro", PRIVATE)))
    count = {}
    for r in rows:
        count.setdefault(r["name"], set()).add(r["loc"])
    for r in rows:
        name = r["name"]
        if not name:
            print("no name:", r)
            continue
        own = title(re.sub(r"\bSC\b|\(G\.M\.C\.\)|\bSRL\b|\bSA\b|\bS\.R\.L\.", "", r["own"]).strip())
        genre = next((v for k, v in GENRE.items() if k in r["gen"]), "")
        kw = dict(genre=genre, owner=own, lang=LANGUAGE.get(name, "ro"), key=norm(name))
        key = b.network(title(name), src, 3, seen, **kw) if len(count[name]) >= 4 else b.station(title(name), src, 3, seen, **kw)
        at = place(r["loc"], r["jud"])
        if not at:
            missing.add((r["loc"], r["jud"]))
        if float(r["freq"]) < 2:  # Medium wave, written in MHz.
            b.am(key, round(float(r["freq"]) * 1000), src, 3, seen, site=title(r["loc"]), **at)
        else:
            b.fm(key, "", khz(r["freq"]), src, 3, seen, site=title(r["loc"]), **at)
    src, seen = "ro-cna-srr", day("ro", PUBLIC)
    source(src, "Licențe audiovizuale ale Societății Române de Radiodifuziune (26.02.2025)", "Consiliul Național al Audiovizualului", "https://media.cna.ro/" + PUBLIC, "regulator", seen,
           terms="Public register of the licences; programme, site and frequency taken as facts")
    for name, site, judet, freq in public(cached("ro", PUBLIC)):
        if "5.000" in freq:
            continue  # Short wave.
        national = name.startswith(("RADIO ROMÂNIA ACT", "RADIO ROMÂNIA CULT", "RADIO ROMÂNIA MUZ", "ANTENA SATELOR"))
        kw = dict(owner=SRR, key=norm(name), genre={"RADIO ROMÂNIA CULTURAL": "culture", "RADIO ROMÂNIA ACTUALITĂȚI": "news"}.get(name, "classical" if "MUZICAL" in name else ""))
        key = (b.network if national else b.station)(title(name), src, 3, seen, **kw)
        at = place(site, judet)
        if not at:
            missing.add((site, judet))
        f = float(re.match(r"[\d.]+", freq)[0])
        if "KHz" in freq or f >= 148 and f == int(f):
            b.am(key, int(f), src, 3, seen, site=title(site), **at)
        else:
            b.fm(key, "", khz(f), src, 3, seen, site=title(site), **at)
    b.write(dict(code="RO", name="Romania", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="complete", fm_as_of="2026-08-17",
                 fm_basis="The audiovisual council's registers of all terrestrial radio licences (private 2026-08-17, public 2025-02-26); frequencies and names, no PI codes",
                 am_level="complete", am_as_of="2025-02-26", am_basis="The council's lists of the public broadcaster's transmitters and of the private licences", dab_level="none",
                 notes="PI codes are not known. Sites are town centres (GeoNames), not transmitters. A licence can be off the air."))
    print("no coordinates:", len(missing), sorted(missing))


if __name__ == "__main__":
    main()
