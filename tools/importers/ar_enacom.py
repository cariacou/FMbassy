"""Argentina. The final list of audiovisual services of the 2025 elections (24 provincial PDFs; ar/list.json holds only licence code, kind, name,
province and department: telephone, address and e-mail were never copied). The frequency stands inside the name. The licence code ends in the
province's letter and the postcode, which checks the province."""
import collections
import re
import unicodedata

from apac_common import Country, coord, load_json, norm, source, spanish
from apac_regions import load, town_region

SEEN = "2026-12-28"
NAT = re.compile(r"\bNACIONAL\b(?!.*UNIV)|^LRA ?\d+", re.I)


def plain(t):
    return re.sub("[^A-Z]", "", unicodedata.normalize("NFKD", t.upper()).replace("GRAL", "GENERAL"))


def frequency(name, kind):
    """kHz and the name without it; None when the name holds no plausible frequency."""
    found = []
    for m in re.finditer(r"(?<![\d.,])(\d{2,3}[.,]\d|\d{2,4})(?![\d]|[.,]\d)", name):
        v = float(m.group(1).replace(",", "."))
        if kind == "FM" and 87.5 <= v <= 108 and re.search("[.,]", m.group(1)):
            found.append((round(v * 1000), m))
        elif kind == "AM" and 530 <= v <= 1710 and v % 10 == 0 and "." not in m.group(1):
            found.append((int(v), m))
    if len({f for f, _ in found}) != 1:
        return None, name
    m = found[0][1]
    return found[0][0], name[:m.start()] + " " + name[m.end():]


def main():
    regions = load("AR")
    towns = collections.defaultdict(dict)
    for t, la, lo, r, _, _ in town_region("AR"):
        towns[r].setdefault(plain(t), (la, lo))
    c, count, missing = Country("ar", "ar-enacom-dine", SEEN, "3"), collections.Counter(), []
    for lic, kind, name, province, dept in load_json("ar", "list.json"):
        m = re.fullmatch(r"[A-Z]{2}\w+?([A-HJ-NP-Z])(\d{4})", lic)
        by_name = next((k for k, v in regions.items() if plain(v[0]) == plain(province) and k != "AR-C"), None)
        if plain(province).startswith(("CIUDADAUTONOMA", "CABA", "CAPITALFEDERAL")):
            by_name = "AR-C"
        by_name = by_name or ("AR-V" if "FUEGO" in province else None)
        if not by_name:
            print("province?", province, dept)
            count["province not read"] += 1
            continue
        if m and "AR-" + m.group(1) != by_name:
            count["code of another province"] += 1
        khz, rest = frequency(name, kind)
        if not khz:
            count["no frequency in the name"] += 1
            missing.append(name)
            continue
        rest = re.sub(r"\b(FM|AM|MHZ|KHZ|F\.M\.|A\.M\.)(?=\W|$)", " ", rest, flags=re.I)
        rest = re.sub(r"\s+", " ", re.sub(r'["“”()]|\s[-–.]+(?=\s|$)|^[-–. ]+', " ", rest)).strip(" -–.,")
        rest = re.sub(r"\s*\bR\d{4}\b", "", rest)              # the licence's old register number
        band = kind.lower()
        if NAT.search(rest):
            i = c.station("nacional" if band == "am" or norm(rest) == norm("Radio Nacional") else rest, "Radio Nacional" if band == "am" else spanish(rest), "es")
        elif len(re.sub(r"[^A-Za-zÁ-úñÑ]", "", rest)) < 2 or rest.upper() in ("RADIO", "SIN NOMBRE", "S/N"):
            label = f"{'FM' if band == 'fm' else 'AM'} {khz / 1000:.1f}" if band == "fm" else f"AM {khz}"
            i = c.station((band, khz, province, dept), label, "es", first=band + str(khz), kind="relay")
            count["name is only the frequency"] += 1
        else:
            if re.match(r"FM\b", name.strip(), re.I) and not re.match(r"RADIO\b", rest, re.I):
                rest = "FM " + rest                                  # the name as written, without its number
            i = c.station((norm(rest), province, dept, band), spanish(rest)[:80], "es", first=band + str(khz))
        place = spanish(dept)
        at = towns[by_name].get(plain(dept)) or ((-34.61, -58.38) if by_name == "AR-C" else None)
        c.add(band, i, freq_khz=str(khz), region=by_name, site=place if by_name != "AR-C" else "Buenos Aires", **(dict(site_kind="town", lat=coord(at[0]), lon=coord(at[1])) if at else {}))
        count[band] += 1
    print(dict(count), missing)
    source("ar-enacom-dine", title="Listado definitivo de servicios de comunicación audiovisual, elecciones legislativas 2025", publisher="Dirección Nacional Electoral with ENACOM", url="https://www.argentina.gob.ar/dine/listado-de-servicios-de-comunicacion-audiovisual",
           kind="regulator", licence="CC-BY-4.0", attribution="Dirección Nacional Electoral / ENACOM, argentina.gob.ar, CC BY 4.0, processed.", terms="Page footer: Los contenidos de Argentina.gob.ar están licenciados bajo Creative Commons Atribución 4.0 Internacional. Contact data not taken.", fetched=SEEN)
    c.save(code="AR", name="Argentina", rds="partial", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=10, fm_level="most", fm_as_of="2025-08-31", fm_basis="Every FM service with a frequency in its name in the 24 provincial lists of August 2025; stations without a licence, which are many, are not in them",
           am_level="most", am_as_of="2025-08-31", am_basis="The same lists", dab_level="n/a", notes="RDS is not settled: no source found says which stations send it or with which PI. Places are departments, not transmitters.")


if __name__ == "__main__":
    main()
