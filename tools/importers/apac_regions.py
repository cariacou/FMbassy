"""regions.csv from Wikidata (ISO 3166-2 code, names, touching regions; CC0) and GeoNames (towns as anchors; CC BY 4.0).
Input: geo/<CC>.json (SPARQL on P300), geo/admin1.txt, geo/cities5000.txt in the cache."""
import re
import sys

from apac_common import CACHE, clean, coord, db, distance_km, load_json, norm, read_text, towns  # noqa: F401

# Island groups and other codes above or beside the usual level, and codes withdrawn.
SKIP = {"CN-HK", "CN-MO", "CN-TW", "ID-JW", "ID-KA", "ID-ML", "ID-NG", "ID-NU", "ID-PP", "ID-SL", "ID-SM", "IN-DD", "NZ-CIT", "TH-S", "PH-MAG"}
SKIP_CC = {"HK", "SG"}
DROP = re.compile(r"^(emirate of|province of|provincia de|provincia del|región de la|región del|región de|región|departamento del|departamento de|จังหวัด|إمارة|منطقة|محافظة|جهة|"
                  r"מחוז)\s*|\s*(region|district|province|governorate|emirate|prefecture|autonomous region|municipality|county|city|department|"
                  r"special administrative region)$", re.I)
SUFFIX = re.compile(r" (Prefecture|Province|Governorate|County|City|Region|Emirate)$")
SHORT_FORM = {"AR", "CL", "AE", "TH", "CO"}
# GeoNames admin1 name -> ISO code where the names differ.
FIX = {"AR": {"Buenos Aires F.D.": "C", "Tierra del Fuego": "V", "Buenos Aires": "B"},
       "BR": {"Federal District": "DF"},
       "CL": {"Santiago Metropolitan": "RM", "O'Higgins Region": "LI", "Biobío": "BI", "Araucanía": "AR", "Region of Magallanes": "MA", "Aysén": "AI",
              "Nuble": "NB", "Los Ríos Region": "LR", "Atacama": "AT"},
       "CO": {"Bogota D.C.": "DC", "San Andres y Providencia": "SAP"},
       "CN": {"Inner Mongolia": "NM", "Guangxi": "GX", "Ningxia Hui Autonomous Region": "NX", "Tibet": "XZ", "Ningxia": "NX", "Xinjiang": "XJ"},
       "TW": {"Hsinchu City": "HSZ", "Hsinchu": "HSZ", "Chiayi City": "CYI"},
       "ID": {"Daerah Istimewa Yogyakarta": "YO", "Jakarta": "JK", "Bangka–Belitung Islands": "BB", "Riau Islands": "KR", "West Java": "JB",
              "East Java": "JI", "Central Java": "JT"},
       "IL": {"Tel Aviv": "TA", "Jerusalem": "JM", "Haifa": "HA", "Central District": "M", "Southern District": "D", "Northern District": "Z"},
       "IN": {"Delhi": "DL", "Dadra and Nagar Haveli and Daman and Diu": "DH", "Andaman and Nicobar": "AN", "Odisha": "OD", "Laccadives": "LD"},
       "KR": {"Jeonbuk": "45", "Jeonbuk State": "45", "Gangwon-do": "42", "Gangwon State": "42", "Jeju-do": "49", "Gyeongsangbuk-do": "47", "Gyeonggi-do": "41", "Gwangju": "29", "Chungcheongnam-do": "44",
              "Jeollanam-do": "46", "Jeollabuk-do": "45", "Gyeongsangnam-do": "48", "Sejong-si": "50"},
       "NZ": {"Manawatu-Wanganui": "MWT"},
       "SA": {"Ha'il Region": "06", "Al Jawf Region": "12", "Al Bahah Region": "11"},
       "KW": {"Al Asimah": "KU", "Al Farwaniyah": "FA", "Mubārak al Kabīr": "MU"},
       "EG": {"Beni Suweif": "BNS"}, "MA": {"Tanger-Tetouan-Al Hoceima": "01"},
       "AE": {"Umm Al Quwain": "UQ"},
       "MY": {"Penang": "07", "Malacca": "04"},
       "QA": {"Baladīyat ad Dawḩah": "DA", "Baladīyat ar Rayyān": "RA", "Baladīyat Umm Şalāl": "US", "Al Khor": "KH", "Al Wakrah": "WA",
              "Al-Shahaniya": "SH", "Al Daayen": "ZA", "Madinat ash Shamal": "MS", "Baladiyat ar Rayyan": "RA", "Baladiyat ad Dawhah": "DA"},
       "PH": {"National Capital Region": "00", "Davao de Oro": "COM"}}


# Wikidata holds these names under the tag "mul" only.
PH = """APA Apayao|DVO Davao Occidental|AGN Agusan del Norte|AGS Agusan del Sur|ALB Albay|AUR Aurora|BAS Basilan|BTN Batanes|BTG Batangas
CAN Camarines Norte|CAM Camiguin|CEB Cebu|DAS Davao del Sur|DAO Davao Oriental|KAL Kalinga|ILI Iloilo|LAG Laguna|MAD Marinduque|LEY Leyte
NEC Negros Occidental|MSR Misamis Oriental|PAM Pampanga|PAN Pangasinan|QUE Quezon|QUI Quirino|SIG Siquijor|SLU Sulu|SUR Surigao del Sur
SUN Surigao del Norte|ZMB Zambales|TAR Tarlac|ZAN Zamboanga del Norte|ZSI Zamboanga Sibugay|ZAS Zamboanga del Sur|COM Davao de Oro"""
MUL = {"PH-" + x.split(" ", 1)[0]: x.split(" ", 1)[1].strip() for x in PH.replace(chr(10), "|").split("|")}


def load(cc):
    """-> {code: [name, latin, {neighbours}, (lat, lon)]}"""
    out = {}
    for r in load_json("geo", cc + ".json"):
        code = r["iso"]
        if code in SKIP or "end" in r and cc not in ("ZA", "KR") or (cc == "MA" and not re.fullmatch(r"MA-\d\d", code)) \
                or (cc == "PH" and re.fullmatch(r"PH-\d\d", code) and code != "PH-00"):
            continue
        en = r.get("en", "") or MUL.get(code, "")
        name = r["l"] if not re.fullmatch(r"Q\d+", r["l"]) else en
        name = re.sub(r"\s*\(.*?\)", "", name)
        if cc in SHORT_FORM:
            name = DROP.sub("", name)
        v = out.setdefault(code, [name, "" if re.fullmatch(r"[\u0000-ɏ’' .,-]*", name) else en if cc == "TW" else SUFFIX.sub("", en), set(), None, en])
        if "n" in r:
            v[2].add(r["n"])
        if "p" in r:
            m = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", r["p"])
            v[3] = (float(m.group(2)), float(m.group(1)))
    return out


BY_ADMIN2 = {"TW", "PH"}             # GeoNames holds the ISO level one step lower there


def admin1(cc, regions=None):
    """GeoNames admin1 code (TW, PH: admin1.admin2) -> ISO code."""
    regions = regions or load(cc)
    byname = {}
    for code, v in regions.items():
        for n in (v[4], v[0]):
            byname.setdefault(norm(DROP.sub("", n)), code)
            byname.setdefault(norm(n), code)
    out, missing = {}, []
    if cc == "PH":
        out["NCR"] = "PH-00"
    for line in read_text("geo", "admin2.txt" if cc in BY_ADMIN2 else "admin1.txt").split("\n"):
        c = line.split("\t")
        if len(c) < 3 or not c[0].startswith(cc + "."):
            continue
        fix = FIX.get(cc, {}).get(c[1], None)
        code = f"{cc}-{fix}" if fix else None if fix == "" else None
        if not code:
            for n in (c[1], c[2]):
                code = code or byname.get(norm(n)) or byname.get(norm(DROP.sub("", n)))
        if code:
            out[c[0].split(".", 1)[1]] = code
        else:
            missing.append(c[1])
    return out, missing


def place(t, cc, m):
    return m.get(t[4] + "." + t[6]) or m.get(t[4]) if cc in BY_ADMIN2 else m.get(t[4])


def town_region(cc):
    """[(town, lat, lon, ISO code, population, other names)] of the country."""
    m, _ = admin1(cc)
    return [(t[0], t[2], t[3], place(t, cc, m), t[5], t[1]) for t in towns(cc.lower()) if place(t, cc, m)]


def main(ccs):
    for cc in ccs:
        if cc in SKIP_CC:
            continue
        regions = load(cc)
        m, missing = admin1(cc, regions)
        near = {}
        for t in towns(cc.lower()):
            if place(t, cc, m):
                near.setdefault(place(t, cc, m), []).append((t[2], t[3]))
        rows = []
        for code, v in sorted(regions.items()):
            pts = near.get(code) or ([v[3]] if v[3] else [])
            pick = pts[:1]                                  # the largest town, then always the farthest from those chosen
            while pts and len(pick) < 8:
                best = max(pts, key=lambda p: min(distance_km(*p, *q) for q in pick))
                if min(distance_km(*best, *q) for q in pick) < 25:
                    break
                pick.append(best)
            both = {n for n in v[2] if n != code and n not in SKIP and (n[:2] != cc or n in regions)
                    and re.fullmatch(r"[A-Z]{2}-[A-Z0-9]{1,3}", n)} | {o for o, w in regions.items() if code in w[2] and o != code}
            rows.append(dict(code=code, name=v[0], name_latin=v[1], neighbours=" ".join(sorted(both)),
                             anchors=" ".join(f"{coord(a)},{coord(b)}" for a, b in pick)))
        db.write(cc.lower(), "regions", rows)
        print(cc, len(rows), "no towns:", [c for c in regions if c not in near], "admin1 not placed:", missing)


if __name__ == "__main__":
    main(sys.argv[1:] or "CN TW JP KR IN AU NZ MY TH ID PH BR AR CL CO ZA IL AE SA KW QA EG MA".split())
