"""Chile. The regulator's list of sound broadcasting concessions (cl/nov2026.xlsx). Only call sign, place, frequency, power, name, licensee when it
is an organisation, and the transmitter's co-ordinates (ddmmss, brought from the old datums to WGS 84) are read; no tax numbers, no addresses."""
import collections
import math
import os
import re

from apac_common import CACHE, Country, coord, distance_km, norm, num, source, spanish

SEEN = "2026-12-28"
CODE = {1: "AP", 2: "TA", 3: "AN", 4: "AT", 5: "CO", 6: "VS", 7: "RM", 8: "LI", 9: "ML", 10: "NB", 11: "BI", 12: "AR", 13: "LR", 14: "LL", 15: "AI", 16: "MA"}
NETS = {"ARMONIA": "Radio Armonía", "EL CONQUISTADOR": "El Conquistador", "BIO-BIO": "Radio Bío-Bío", "PUDAHUEL": "Radio Pudahuel", "COOPERATIVA": "Radio Cooperativa", "ADN RADIO": "ADN Radio", "CORPORACION": "Radio Corporación",
        "POSITIVA": "Positiva FM", "CAROLINA": "Radio Carolina", "FM DOS": "FM Dos", "HIT 40": "", "CORAZON": "Corazón", "ROMANTICA": "Romántica", "ACTIVA": "Radio Activa", "IMAGINA": "Radio Imagina", "ROCK & POP": "Rock & Pop",
        "DIGITAL FM": "Digital FM", "INFINITA": "Radio Infinita", "CONCIERTO": "Radio Concierto", "HORIZONTE": "Radio Horizonte", "UNIVERSO": "Radio Universo", "FUTURO": "Radio Futuro", "AGRICULTURA": "Radio Agricultura", "MARIA": "Radio María",
        "DISNEY": "Radio Disney", "PAUTA": "Radio Pauta", "NUEVO MUNDO": "Radio Nuevo Mundo"}
ORG = re.compile(r"\b(S\.? ?A\.?|LTDA|LIMITADA|SPA|S\.P\.A|UNIVERSIDAD|CORPORACION|FUNDACION|IGLESIA|MUNICIPALIDAD|ASOCIACION|ARZOBISPADO|OBISPADO|DIOCESIS|PARROQUIA|JUNTA|CLUB|SOCIEDAD|SOC|CENTRO|COMUNIDAD|AGRUPACION|SINDICATO|RADIO\w*|COMUNICACIONES|EMPRESA)\b")
SHIFT = {"PSAD56": (-288, 175, -376, 6378388.0, 1 / 297), "SAD69": (-57, 1, -41, 6378160.0, 1 / 298.25)}      # mean South American datum shifts, good to some 30m


def wgs84(lat, lon, datum):
    if datum not in SHIFT:
        return lat, lon
    dx, dy, dz, a, f = SHIFT[datum]
    e2, p, q = f * (2 - f), math.radians(lat), math.radians(lon)
    n = a / math.sqrt(1 - e2 * math.sin(p) ** 2)
    x, y, z = n * math.cos(p) * math.cos(q) + dx, n * math.cos(p) * math.sin(q) + dy, n * (1 - e2) * math.sin(p) + dz
    a, f = 6378137.0, 1 / 298.257223563
    e2, r = f * (2 - f), math.hypot(x, y)
    p = math.atan2(z, r * (1 - e2))
    for _ in range(4):
        n = a / math.sqrt(1 - e2 * math.sin(p) ** 2)
        p = math.atan2(z + e2 * n * math.sin(p), r)
    return math.degrees(p), math.degrees(math.atan2(y, x))


def dms(v):
    m = re.fullmatch(r"(\d{2})(\d{2})(\d{2})(?:\.\d+)?", str(v).strip())
    return -(int(m.group(1)) + int(m.group(2)) / 60 + int(m.group(3)) / 3600) if m and int(m.group(2)) < 60 and int(m.group(3)) < 60 else None


def main():
    import openpyxl
    sheet = openpyxl.load_workbook(os.path.join(CACHE, "cl", "nov2026.xlsx"), read_only=True)["Listado"]
    c, count = Country("cl", "cl-subtel", SEEN, "3"), collections.Counter()
    anchors = {k: [tuple(map(float, x.split(","))) for x in r["anchors"].split()] for k, r in c.regions.items()}
    for r in sheet.iter_rows(min_row=6, max_col=21, values_only=True):
        call, kind, reg, place, freq, power, name, holder = r[0], r[1], r[2], r[4], r[5], r[6], str(r[7] or "").strip(), str(r[8] or "").strip()
        if kind not in ("FM", "RC", "MC", "AM") or not isinstance(freq, (int, float)):
            count["left out " + str(kind)] += 1
            continue
        band, call = "am" if kind == "AM" else "fm", str(call).strip()
        khz = round(freq * 1000) if band == "fm" else round(freq)
        if band == "fm" and not 87500 <= khz <= 108000 or band == "am" and not 520 <= khz <= 1710:
            count["bad frequency"] += 1
            continue
        region = "CL-" + CODE[int(reg)]
        datum = re.sub(r"[^A-Z0-9]", "", str(r[20]).upper()).replace("SAM", "SAD")
        at = (dms(r[18]), dms(r[19]))
        if None in at or not datum[:3] in ("WGS", "PSA", "SAD", "0WG"):
            at = None
        else:
            at = wgs84(*at, datum)
            if min(distance_km(*at, *x) for x in anchors[region]) > 330:
                count["co-ordinates not in the region"] += 1
                at = None
        known = name and not re.match("no informado", name, re.I)
        name = re.sub(r"\s+", " ", name)
        if known:
            i = c.station((name, "" if name in NETS else norm(holder)), NETS.get(name) or spanish(name), "es", first="" if name in NETS else band + str(khz), owner=spanish(holder)[:120] if name not in NETS and ORG.search(holder) and "E.I.R.L" not in holder else "")
        else:
            i = c.station(call, call, "zxx", first=band + str(khz), kind="relay", owner=spanish(holder)[:120] if ORG.search(holder) and "E.I.R.L" not in holder else "")
            count["name not stated"] += 1
        kw = num(float(power) / 1000) if isinstance(power, (int, float)) and power else ""
        more = dict(lat=coord(at[0]), lon=coord(at[1]), site_kind="tx") if at else {}
        c.add(band, i, freq_khz=str(khz), callsign=call, region=region, site=spanish(str(place).strip())[:80], **({"erp_kw": kw} if band == "fm" else {"kw_day": kw}), **more)
        count[band] += 1
    print(dict(count))
    source("cl-subtel", title="Listado de concesiones de radiodifusión sonora, noviembre de 2026", publisher="Subsecretaría de Telecomunicaciones (Subtel)", url="https://www.subtel.gob.cl/wp-content/uploads/2026/12/Actualiza_noviembre_2026_web.xlsx",
           kind="regulator", licence="none-stated", attribution="Subtel, Gobierno de Chile", terms="No licence on the page; the file says it is only for reference and administrative ends. Facts only; no tax numbers and no addresses taken.", fetched=SEEN)
    c.save(code="CL", name="Chile", rds="partial", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=10, fm_level="complete", fm_as_of="2026-11-30", fm_basis="Every FM, minimum coverage and community concession of the regulator's list; nearly half of them carry no station name there",
           am_level="complete", am_as_of="2026-11-30", am_basis="The same list", dab_level="n/a", notes="RDS is not settled: no source found says which stations send it or with which PI.")


if __name__ == "__main__":
    main()
