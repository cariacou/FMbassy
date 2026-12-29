"""Morocco. The regulator's tables of FM frequencies per site, October 2023 (ma/snap.pdf public service, ma/rop.pdf private operators), read cell
by cell with pdfplumber: a site with two frequencies of one station spans several lines, whose first cell is None. Places: GeoNames and
Wikidata (ma/places.json)."""
import collections
import os
import re
import unicodedata

from apac_common import CACHE, Country, coord, distance_km, load_json, source
from apac_regions import town_region

SEEN = "2026-12-28"
PRIVATE = "Medi 1|Hit Radio|Atlantic Radio|Radio Aswat|MFM Radio|Med Radio|Medina FM|Radio Azawan|Cap Radio|Chada FM|Radio Mars|Radio Plus|Luxe Radio|U Radio".split("|")
NATIONAL = ["Radio Nationale", "Radio Internationale", "Radio Amazigh", "Radio Mohammed VI du Saint Coran", "Radio 2M"]
REGIONAL = ["d'Agadir", "de Casablanca", "de Laâyoune", "de Dakhla", "d'Oujda", "de Marrakech", "d'Al Hoceima", "de Meknès", "de Fès", "de Tanger", "de Tétouane"]
GENRE = {"Medi 1": "news", "Hit Radio": "pop", "Atlantic Radio": "finance", "Radio Mars": "sport", "Radio Mohammed VI du Saint Coran": "religion", "U Radio": "pop", "Radio Azawan": "pop", "Radio Amazigh": "varied", "Radio Nationale": "varied"}
OWNER = {"Radio Aswat": "La Marocaine de Radio et de Broadcast", "Hit Radio": "Hit Radio Maroc S.A", "Radio Azawan": "Hit Radio Maroc S.A", "Atlantic Radio": "Eco Media", "Chada FM": "Chada Radio", "Cap Radio": "Cap Radio", "MFM Radio": "MFM Radio-TV",
         "Medina FM": "Société Privée de Communication et de Loisirs", "Med Radio": "Société Audiovisuelle Internationale", "Radio Mars": "Radio 20", "Luxe Radio": "Radio Veille", "U Radio": "Solradio"}


# the table's spelling: (Wikidata's label, latitude, longitude, region) for sites the town list does not hold or puts elsewhere
PLACE = {
    "Dakhla": (23.72, -15.95, "MA-12"), "Bir Guendouz": (21.62, -16.47, "MA-12"), "Guergarate": (21.43, -16.96, "MA-12"), "Boujdour": (26.13, -14.47, "MA-11"), "Boukraa": (26.36, -12.84, "MA-11"), "El Marsa": (27.10, -13.41, "MA-11"),
    "Laayoune": (27.15, -13.20, "MA-11"), "Laâyoune": (27.15, -13.20, "MA-11"), "Tétouan": (35.57, -5.37, "MA-01"), "Tetouane": (35.57, -5.37, "MA-01"), "Tetouane Ville": (35.57, -5.37, "MA-01"), "El Hoceima": (35.24, -3.93, "MA-01"),
    "Fnidaq": (35.84, -5.36, "MA-01"), "Mdiq": (35.68, -5.32, "MA-01"), "Mdeiq": (35.68, -5.32, "MA-01"), "Mdieq": (35.68, -5.32, "MA-01"), "Ouad Laou": (35.45, -5.09, "MA-01"), "Tanger Med": (35.89, -5.50, "MA-01"), "Bni Tajit": (32.30, -3.45, "MA-02"),
    "Saaidia": (35.09, -2.24, "MA-02"), "Tizi Ousli": (34.76, -3.80, "MA-03"), "Boudnib": (31.95, -3.60, "MA-08"), "Boumalen Dades": (31.37, -6.00, "MA-08"), "Kelaat Megouna": (31.24, -6.13, "MA-08"),
    "Ouaouizart": (32.16, -6.35, "MA-05"), "Zaouiate Cheikh": (32.65, -5.92, "MA-05"), "Skhour Rhamna": (32.48, -7.92, "MA-07"), "Talatn Yacoub": (30.99, -8.18, "MA-07"), "Taroudante": (30.47, -8.88, "MA-09"),
    "Akka Ighan": (29.99, -7.53, "MA-09"), "Mireleft": (29.58, -10.03, "MA-10"), "Moulay Bouaza": (33.22, -6.20, "MA-05"), "Khenifra": (32.94, -5.67, "MA-05"), "Midelt": (32.69, -4.75, "MA-08"),
    "Zaouiat-Sidi-Hamza": (32.44, -4.73, "MA-08"), "Akhfenir": (28.09, -12.05, "MA-11"), "Sidi Ifni": (29.38, -10.17, "MA-10"), "Souk Larbaa": (34.69, -6.00, "MA-04"),
}
UNSURE = {"Boumia", "Ifrane", "Tazemmourt", "Ajdir", "Aday"}     # two places of the name


def plain(t):
    return re.sub("[^a-z]", "", "".join(x for x in unicodedata.normalize("NFKD", t.lower()) if not unicodedata.combining(x)))


def cells():
    """(station, site, kHz)"""
    import pdfplumber
    for name in ("rop.pdf", "snap.pdf"):
        for page in pdfplumber.open(os.path.join(CACHE, "ma", name)).pages:
            for table in page.extract_tables():
                wide, site = len(table[0]), None
                if wide < 11:
                    continue
                for r in table:
                    if r[0] is not None:
                        site = re.sub(r"\s+", " ", re.sub(r"-\n", "-", r[0])).strip()
                    for i, x in enumerate(r[1:], 1):
                        for m in re.findall(r"(?<!\d)(\d{2,3}(?:[.,]\d)?)(?!\d)", x or ""):
                            if not site or not 87.5 <= float(m.replace(",", ".")) <= 108:
                                continue
                            k = i // 3 - 1 if wide in (36, 45) else (i - (3 if wide == 12 else 2)) // 2
                            names = PRIVATE if wide == 45 else ["Radio Régionale " + x for x in REGIONAL] if wide == 36 else NATIONAL
                            yield names[k], site, round(float(m.replace(",", ".")) * 1000)


def main():
    where, anchors = {}, [(la, lo, r) for _, la, lo, r, _, _ in town_region("MA")]
    for name, point in load_json("ma", "places.json"):
        lo, la = map(float, re.findall(r"-?[\d.]+", point))
        where.setdefault(plain(name), (la, lo))
    for name, la, lo, r, _, other in reversed(town_region("MA")):
        for n in [name] + other:
            if plain(n):
                where[plain(n)] = (la, lo)
    c, count, lost, seen = Country("ma", "ma-haca", SEEN, "3"), collections.Counter(), set(), set()
    for station, site, khz in cells():
        if (station, site, khz) in seen:
            continue
        seen.add((station, site, khz))
        i = c.station(station, station, "fr", genre=GENRE.get(station, "varied" if "Rég" in station else ""), owner=OWNER.get(station, "SNRT" if station in NATIONAL[:4] or "Rég" in station else ""))
        at = where.get(plain(site)) or where.get(plain(re.sub(r"\b(Ville|Site)\b.*", "", site)))
        if site in UNSURE:
            at = None
        near = min(((distance_km(*at, la, lo), r) for la, lo, r in anchors), default=(999, "")) if at else (999, "")
        if site in PLACE:
            at, near = PLACE[site][:2], (0, PLACE[site][2])
        if near[0] > 90:
            at = None
            lost.add(site)
        c.add("fm", i, freq_khz=str(khz), region=near[1] if at else "", site=site, **(dict(site_kind="town", lat=coord(at[0]), lon=coord(at[1])) if at else {}))
        count[station] += 1
    print(dict(count), sum(count.values()), "sites without a place:", len(lost), sorted(lost))
    source("ma-haca", title="Fréquences des services radiophoniques édités par les SNAP / par les opérateurs privés, octobre 2023", publisher="Haute Autorité de la Communication Audiovisuelle (HACA)", url="https://www.haca.ma/fr/frequences-radios", kind="regulator",
           licence="non-commercial", attribution="www.haca.ma, droits réservés",
           terms="La reproduction sur support électronique de tout ou partie du site est autorisée sous réserve de l'ajout clair et lisible de la source (www.haca.ma) et de la mention \"droits réservés\". Toute utilisation à des fins publicitaires ou commerciale est exclue. (https://www.haca.ma/fr/mentions-légales)", fetched=SEEN)
    c.save(code="MA", name="Morocco", rds="partial", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="complete", fm_as_of="2023-10-20", fm_basis="Every frequency of the regulator's tables of October 2023, public service and private",
           am_level="none", dab_level="n/a", notes="RDS is not settled: no source found says which stations send it or with which PI. No open list of the long and medium wave transmitters was found.")


if __name__ == "__main__":
    main()
