"""Moldova: the audiovisual council's register of radio services (programme, every frequency with its town, website), twice: the open file of
July 2024 (dataset.gov.md, CC BY 4.0) and the council's table of today, byhand/md/son.xlsx, which a person saves with the page's own button
(robots.txt keeps programs off). What both have names the open file as its source.

The table also has holders, owners, administrators, telephones and e-mails: only the four things above are read, and of the contact cell the web address."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openpyxl  # noqa: E402
from euwest_lib import cached_date  # noqa: E402
from nordeast_lib import Build, cached, day, khz, norm, source, town  # noqa: E402

NAMES = {"Autoradio / Avtoradio": "Avtoradio Moldova", "Radio 7 / Радио 7": "Radio 7", "Radio Poli Disc – Новое радио": "Novoe Radio", "CITY FM": "City FM", "HIT FM": "Hit FM", "MUZ FM": "Muz FM",
         "PRO 100 RADIO": "Pro 100 Radio", "REALITATEA FM": "Realitatea FM", "ECO FM": "Eco FM", "Rekord": "Radio Record Moldova", "Aquarelle-FM": "Aquarelle FM"}


FREQUENCY = re.compile(r"(\d{2,3},\d+)\s*MHz,?\s*([^\d,(\n]+)")


def open_file():
    """-> names, {(name, kHz)} of the open file."""
    sheet = openpyxl.load_workbook(cached("md", "reg.xlsx"), read_only=True).worksheets[0]
    names, pairs = set(), set()
    for r in sheet.iter_rows(values_only=True, min_row=3):
        if r[0] and "Activ" in str(r[9]):
            name = str(r[0]).strip().strip('„”" ')
            name = norm(NAMES.get(name, name))
            names.add(name)
            pairs |= {(name, khz(f)) for f, _ in FREQUENCY.findall(str(r[10]).split("Pagina web")[0])}
    return names, pairs


def main():
    b, missing = Build("md", "ro"), set()
    b.register_sites = True
    path = os.path.join(os.path.dirname(cached()), "byhand", "md", "son.xlsx")
    src, seen = "md-ca", cached_date(path)
    source(src, "Registrul furnizorilor de servicii media de radiodifuziune sonoră", "Consiliul Audiovizualului",
           "https://consiliuaudiovizual.md/registers/registrul-furnizorilor-de-servicii-media-de-radiodifuziune-sonora/", "regulator", seen,
           terms="Public register of the council, saved by a person; programme, towns, frequencies and website taken as facts", obtained="hand")
    old, dated = "md-dataset", day("md", "reg.xlsx")
    source(old, "Registrul furnizorilor de servicii media de radiodifuziune sonoră (open data, July 2024)", "Consiliul Audiovizualului",
           "https://dataset.gov.md/ru/dataset/registrul-furnizorilor-de-servicii-media-de-radiodifuziune-sonora", "regulator", dated,
           terms="The dataset's page: Creative Commons Attribution 4.0. State of 15 July 2024", licence="CC-BY-4.0")
    names, pairs = open_file()
    for r in openpyxl.load_workbook(path, read_only=True).worksheets[0].iter_rows(values_only=True, min_row=3):
        if not r[0]:
            continue
        name = str(r[0]).strip().strip('„”" ')
        name = NAMES.get(name, name)
        found = FREQUENCY.findall(str(r[10]).split("Pagina web")[0])
        web = re.search(r"Pagina web:\s*([\w.-]+\.\w{2,4})", f"{r[5]} {r[10]}")
        key = (b.network if len(found) >= 4 else b.station)(name, *((old, 3, dated) if norm(name) in names else (src, 3, seen)), key=norm(name),
                                                            website="https://" + web[1] if web else "")
        for freq, place in found:
            place = re.sub(r"\s*(Contract|https?|www).*", "", place).strip()
            at = town("md", place) or town("md", place.replace("î", "â")) or town("md", re.sub(r"(?<=\w)â(?=\w)", "î", place))
            if not at:
                missing.add(place)
            if khz(freq) >= 87500:
                b.fm(key, "", khz(freq), *((old, 3, dated) if (norm(name), khz(freq)) in pairs else (src, 3, seen)), site=place, **at)
    b.write(dict(code="MD", name="Moldova", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="complete", fm_as_of=seen,
                 fm_basis="The audiovisual council's register of all radio services with every frequency; no PI codes", am_level="none", dab_level="none",
                 notes="No PI code is known. Stations of the Transnistrian region are not in the register. Sites are town centres (GeoNames)."))
    print("no coordinates:", sorted(missing))


if __name__ == "__main__":
    main()
