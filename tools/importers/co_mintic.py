"""Colombia. The ministry's list of sound broadcasting stations (co/rds.xlsx, read with openpyxl): name, call sign, municipality, frequency."""
import collections
import os
import re
import unicodedata

from apac_common import CACHE, Country, coord, norm, source, spanish
from apac_regions import town_region

SEEN = "2026-12-28"
DEP = dict(zip("05 08 11 13 15 17 18 19 20 23 25 27 41 44 47 50 52 54 63 66 68 70 73 76 81 85 86 88 91 94 95 97 99".split(),
               "ANT ATL DC BOL BOY CAL CAQ CAU CES COR CUN CHO HUI LAG MAG MET NAR NSA QUI RIS SAN SUC TOL VAC ARA CAS PUT SAP AMA GUA GUV VAU VID".split()))
NETS = [(r"^RADIO NACIONAL DE COLOMBIA", "Radio Nacional de Colombia", "varied"), (r"^RADI[OÓ]NICA", "Radiónica", "rock"), (r"^COLOMBIA EST[EÉ]REO$", "Colombia Estéreo", ""), (r"^RADIO POLIC[IÍ]A NACIONAL", "Radio Policía Nacional", ""),
        (r"^CARACOL( RADIO)?$", "Caracol Radio", "news"), (r"^RADIO UNO$", "Radio Uno", ""), (r"^TROPICANA", "Tropicana", ""), (r"^EMISORAS DE LA RECONCILIACI", "Emisoras de la Reconciliación", ""), (r"^(W RADIO|LA W)$", "W Radio", "news"),
        (r"^RCN RADIO$", "RCN Radio", "news"), (r"^LA MEGA", "La Mega", "pop"), (r"^RADIO OL[IÍ]MPICA|^OL[IÍ]MPICA (F|EST|STE)", "Olímpica Stereo", ""), (r"^B[EÉ]SAME$", "Bésame", ""), (r"^RUMBA EST[EÉ]REO$", "Rumba Stereo", ""),
        (r"^BLU RADIO$", "Blu Radio", "news"), (r"^RADIO MAR[IÍ]A", "Radio María", "religion"), (r"^LA F\.?M\.?$", "La FM", "news"), (r"^OX[IÍ]GENO", "Oxígeno", ""), (r"^(RADIO )?TIEMPO F\.?M|^RADIO TIEMPO", "Radio Tiempo", ""),
        (r"^BBN RADIO", "BBN Radio", "religion"), (r"^(ANTENA DOS )?LA CARIÑOSA|LA CARIÑOSA ANTENA DOS", "La Cariñosa", ""), (r"^MARINA STEREO", "Marina Stereo", "")]

# "Emisora Comunitaria en el Municipio de X": what the licence is for, not what the station calls itself.
NO_NAME = re.compile(r"^(emisoras?|estaci[oó]n)( (comunitaria|comercial|cultural|de inter[eé]s p[uú]blico|ind[ií]gena|educativa|universitaria|municipal))+ (de|en|del|para)\b(?! la paz)", re.I)


def plain(t):
    return re.sub("[^A-Z]", "", unicodedata.normalize("NFKD", t.upper()))


def main():
    import openpyxl
    sheet = openpyxl.load_workbook(os.path.join(CACHE, "co", "rds.xlsx"), read_only=True)["EMISORAS COLOMBIA NOV 2026"]
    towns = collections.defaultdict(list)
    for t, la, lo, r, _, _ in town_region("CO"):
        towns[r].append((plain(t), la, lo))
    c, count = Country("co", "co-mintic", SEEN, "3"), collections.Counter()
    long = 0
    for r in sheet.iter_rows(min_row=8, max_col=11, values_only=True):
        if not r[8] or str(r[1]) not in DEP:
            count["no frequency or department"] += bool(r[0])
            continue
        m = re.match(r"\s*([\d.,]+)\s*([kM])Hz", str(r[8]))
        band = str(r[9]).strip().lower()
        khz = round(float(m.group(1).replace(",", ".")) * (1000 if m.group(2) == "M" else 1)) if m else 0
        if band == "fm" and (not 87500 <= khz <= 108000 or khz % 100) or band == "am" and not 520 <= khz <= 1710:
            print("bad frequency", r[8], r[7])
            count["bad frequency"] += 1
            continue
        region, town = "CO-" + DEP[str(r[1])], re.sub(r"\s+", " ", str(r[4])).strip()
        name, call = re.sub(r"\s+", " ", str(r[6] or "")).strip(), str(r[7] or "").strip()
        call = call if re.fullmatch(r"[A-Z0-9]{4,6}", call) else ""
        net = next((n for n in NETS if re.search(n[0], name.upper())), None)
        if "@" in name or not re.search(r"[A-Za-zÁ-ú]{2}", name) or name.upper() in ("SIN NOMBRE", "NO REGISTRA", "POR DEFINIR"):
            if not call:
                count["neither name nor call sign"] += 1
                continue
            i = c.station(call, call, "zxx", first=band + str(khz), kind="relay")
            count["name not usable"] += 1
        elif net:
            i = c.station(net[1], net[1], "es", genre=net[2])
        else:
            short = re.sub(r"\s*-\s*[ÁA]REA DE SERVICIO.*$", "", name, flags=re.I)
            short = re.sub(r"\s+SISTEMA DE RADIO EDUCATIVA\b", "", short, flags=re.I)
            quoted = re.fullmatch(r'(?:emisoras?|estaci[oó]n|comunitaria|cultural|radio|\s)+["“](.{3,}?)["”]', short, flags=re.I)  # Emisora Comunitaria "Fundain"
            short = quoted[1] if quoted else short
            long += len(short) > 80
            i = c.station((norm(short), r[3]), spanish(short)[:80].strip(), "es", first=band + str(khz), conf="1" if NO_NAME.search(short) else "3")
            count["only a description, no name"] += bool(NO_NAME.search(short))
        at = next((x for x in towns[region] if x[0] == plain(town)), None) or next((x for x in towns[region] if plain(town).endswith(x[0]) and len(x[0]) > 3), None)
        c.add(band, i, freq_khz=str(khz), callsign=call, region=region, site=spanish(town), **(dict(site_kind="town", lat=coord(at[1]), lon=coord(at[2])) if at else {}))
        count[band] += 1
    print(dict(count), "names over 80 characters:", long)
    source("co-mintic", title="Listado de emisoras de radiodifusión sonora, noviembre de 2026", publisher="Ministerio de Tecnologías de la Información y las Comunicaciones (MinTIC)", url="https://mintic.gov.co/portal/maparadio/842/w3-channel.html",
           kind="regulator", licence="none-stated", attribution="MinTIC, Colombia", terms="The sheet calls itself a list for the public's information; no licence seen. Facts only.", fetched=SEEN)
    c.save(code="CO", name="Colombia", rds="partial", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=10, fm_level="complete", fm_as_of="2026-11-30", fm_basis="Every FM station of the ministry's list; places are the municipalities, not the transmitters",
           am_level="complete", am_as_of="2026-11-30", am_basis="The same list", dab_level="n/a", notes="RDS is not settled: no source found says which stations send it or with which PI (RDS in the ministry's papers means radiodifusión sonora).")


if __name__ == "__main__":
    main()
