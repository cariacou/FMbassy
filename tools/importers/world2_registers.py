"""Countries whose regulator publishes a station list that a program may read: GH UG PK LK PA ... One function a country.

    python tools/importers/world2_registers.py [cc ...]"""
import os
import re
import sys

import pdfplumber

from world2_build import Build, case, page
from world2_lib import blocks, freqs, town, web, web_file


def tables(url):
    """Rows of the ruled tables of a PDF, page by page: [(page number, [cells])]"""
    assert web(url)[:4] == b"%PDF", url
    out = []
    with pdfplumber.open(web_file(url)) as p:
        for n, pg in enumerate(p.pages, 1):
            for t in pg.extract_tables():
                out += [(n, [re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip() for c in r]) for r in t]
            pg.close()
    return out


def mhz(t):
    f = freqs(t, "fm")
    return f[0][1] if f else None


def gh():
    url = "https://nca.org.gh/wp-content/uploads/2026/08/Authorised-FM-Station-Q2-2026.pdf"
    b = Build("gh", "Ghana", "en")
    assert web(url)
    region, seen = "", 0
    with pdfplumber.open(web_file(url)) as p:
        for pg in p.pages[2:]:
            marks = [(m["top"], m["text"]) for m in pg.search(r"([A-Z][A-Z ]+?) REGION\b")]
            for t in pg.find_tables():
                above = [x for x in marks if x[0] < t.bbox[1] + 3]
                if above:
                    region = b.region_named(above[-1][1].replace(" REGION", "").strip().title()) or region
                rows = [[re.sub(r"\s+", " ", c or "").strip() for c in r] for r in t.extract()]
                last = None
                for r in rows:
                    text = " | ".join(c for c in r if c)
                    f = re.search(r"(\d{2,3}(?:\.\d+)?) ?MHZ", text, re.I)
                    if not f:
                        m = re.fullmatch(r"\(([^()]+)\)", text)
                        if m and last and last["named"] is None:
                            last["named"] = m.group(1)
                        continue
                    seen += 1
                    cells = [c for c in r if c]
                    who = next((c for c in cells if len(re.sub(r"[^A-Za-z]", "", c)) > 6), "")
                    where = re.split(r"(?:NOT )?ON AIR", text)[-1].split("|")
                    last = dict(who=who, named=None, khz=round(float(f.group(1)) * 1000), off="NOT ON AIR" in text, place=next((x.strip() for x in where if x.strip() and not re.search("COMMERCIAL|COMMUNITY|CAMPUS|PUBLIC", x)), ""), region=region)
                    b.tx.append(last)
    raw, b.tx = b.tx, []
    for x in raw:
        names = [n for n in re.findall(r"\(([^()]*)\)?", x["who"]) if not re.search(r"^\s*(formerly|formally|ex)\b", n, re.I) and len(n) > 2] or ([x["named"]] if x["named"] else [])
        owner = case(re.sub(r"\s*\(.*", "", x["who"]))
        name = case(names[-1]) if names else ""
        firm_is_name = re.match(r"([^(]*\b(?:FM|RADIO)\b[^(]*?)(?:\s*(?:&|AND)\s*COMMUNICATIONS)?(?:\s+COMPANY)?(?:\s+(?:LTD|LIMITED|LBG)\.?)?\s*(?:\(.*)?$", x["who"].strip(" ."), re.I)
        if not name and firm_is_name:                        # "BEDEREN FM LIMITED"
            name = case(firm_is_name.group(1))
        if not name and not x["off"]:
            print("  no name:", x["who"], x["khz"])
        if x["off"] or not name:
            b.count["not on air" if x["off"] else "no station name"] += 1
            continue
        b.add("gh-nca", 3, name, "fm", x["khz"], place=re.sub(r"-\s", "-", x["place"]), region=x["region"], owner=owner)
    print("rows", seen)
    page("gh-nca", "List of authorised FM broadcasting stations in good standing, Q2 2026", "National Communications Authority, Ghana", url)
    b.confirm()
    b.save("The regulator's list of June 2026: stations marked ON AIR and named there; those it lists by company only are left out. RDS is in use, no list of codes found.", "NCA list of authorised FM stations, Q2 2026", "most")


def ug():
    url = "https://www.ucc.co.ug/wp-content/uploads/2025/02/LICENSED-RADIOS-AS-AT-30-DECEMBER-2024.pdf"
    b = Build("ug", "Uganda", "en")
    for _, r in tables(url):
        if len(r) < 6 or not re.match(r"\d+\.?$", r[0]):
            continue
        k = mhz(r[4])
        if not k or not r[3]:
            b.count["incomplete"] += 1
            continue
        b.add("ug-ucc", 3, case(r[3]), "fm", k, place=r[1], owner=r[2])
    page("ug-ucc", "Licensed radios as at 30 December 2024", "Uganda Communications Commission", url)
    b.confirm()
    b.save("The regulator's list of December 2024 (location, name, frequency). Region codes: districts; those created after 2016 count under their old district.", "UCC list of licensed radios, 30 December 2024", "most", as_of="2024-12-30")


# The district of a transmitter hill that GeoNames' list of towns lacks.
LK_HILLS = {"GAMMADUWA": "22", "HUNNASGIRIYA": "21", "NAYABEDDA": "81", "HANTANA": "21", "HANTHANA": "21", "KIKILIYAMANA": "23", "YATIYANTOTA": "92", "YATIYANTHOTA": "92", "MADOLSIMA": "81", "HAPUTALE": "81",
            "NAMUNUKULA": "81", "DENIYAYA": "32", "COLOMBO 02": "11", "COLOMBO 07": "11", "COLOMBO 03": "11", "BAMBALAPITIYA": "11", "PILIYANDALA": "11", "AVISSAWELLA": "11", "RATHNAPURA": "91", "KARAGASTENNA": "22"}


def lk():
    base = "http://www.trc.gov.lk/content/files/spectrum/"
    b = Build("lk", "Sri Lanka", "en", "si ta en")
    for _, r in tables(base + "Re-UseOfFrequenciesinFMBroadcasting.pdf"):
        if len(r) < 6:
            continue
        lk.khz = mhz(r[1]) or getattr(lk, "khz", None)
        if not r[2] or not lk.khz or re.search("COMMERCIAL|reserved|vacant|spare", r[2], re.I):
            continue
        power = re.fullmatch(r"\d+(\.\d+)?", r[5])
        b.add("lk-trcsl", 3, case(r[2]), "fm", lk.khz, place=r[4], region="LK-" + LK_HILLS[r[4].strip().upper()] if r[4].strip().upper() in LK_HILLS else "", owner=case(r[3]) if not re.search(r"\w \w \w \w ", r[3]) else "", key=re.sub(r"\W", "", r[2].lower()), kw=r[5] if power else "")
    page("lk-trcsl", "Re-use of frequencies in FM broadcasting", "Telecommunications Regulatory Commission of Sri Lanka", base + "Re-UseOfFrequenciesinFMBroadcasting.pdf", terms="Undated list, read on the day given. Names, sites and frequencies as facts")
    b.confirm()
    b.save("The regulator's list of FM transmitters by frequency (undated; its power is the transmitter's, not ERP).", "TRCSL, Re-use of frequencies in FM broadcasting", "most")


def pa():
    url = "https://asep.gob.pa/wp-content/uploads/radio_tv/estadisticas/2026/801_abril_2026.pdf"
    free = "https://asep.gob.pa/wp-content/uploads/radio_tv/estadisticas/2025/901_mayo_2025.pdf"
    b = Build("pa", "Panama", "es", am_step=10)
    for src, r in [("pa-asep", r) for _, r in tables(url)] + [("pa-asep-901", r) for _, r in tables(free)]:
        if len(r) < 6 or r[3] not in ("FM", "AM"):
            continue
        if not re.search(r"\w", r[4].replace("_", "")):
            r[4] = r[1] if src == "pa-asep-901" else ""        # a dash for the name: the holder's
        if not r[4]:
            continue
        f = freqs(r[2], r[3].lower())
        if not f:
            continue
        area = r[5]
        t = re.sub(r"(?i)\s+EN UN RADIO DE.*|DENTRO DE( LAS?)?\s+|^ÁREAS? (SUR )?|\s+Y ÁREA.*|provincias?\s*(de|del)?\s*|centrales", "", area)
        codes = [b.region_named(x) for x in re.split(r"\s*,\s*|\s+Y\s+", t)]
        codes = " ".join(sorted({c for c in codes if c}))
        if "OESTE" in area.upper() and "PA-10" not in codes:
            codes = (codes + " PA-8").strip() if "PA-8" not in codes else codes
        name = case(r[4])
        x = b.add(src, 3, name, r[3].lower(), f[0][1], region=" ".join(sorted(set(codes.split()))), owner=case(r[1]))
        if x and not codes and "NACIONAL" not in area.upper():
            b.count["area? " + area] += 1
    page("pa-asep", "Concesionarios del servicio de radio abierta tipo A en la banda AM y FM (servicio 801), abril 2026", "Autoridad Nacional de los Servicios Públicos, Panamá", url)
    page("pa-asep-901", "Concesionarios del servicio de radio abierta tipo B en la banda AM y FM (servicio 901)", "Autoridad Nacional de los Servicios Públicos, Panamá", free)
    b.confirm()
    b.save("The regulator's list of April 2026, with the provinces each frequency covers. Panamá Oeste (PA-10, since 2014) counts under Panamá, PA-8. The non-commercial stations are from its list of September 2022.", "ASEP lists of the services 801 (April 2026) and 901 (September 2022)", "most", as_of="2026-04-30")

def py():
    base = "https://www.conatel.gov.py/conatel/wp-content/uploads/"
    fm, am, small = base + "2020/08/rnst_fm_-actualizado_agosto.pdf", base + "2025/01/servicio-de-radiodifusion-sonora-por-modulacion-de-amplitud_am-150125.pdf", "https://www.conatel.gov.py/wp-content/uploads/2026/08/RNST-Sonora-de-Pequena-y-Mediana-Cobertura-08.2026.pdf"
    b = Build("py", "Paraguay", "es", "es gn", am_step=10)
    for _, r in tables(am):
        f = freqs(r[5], "am") if len(r) > 7 and re.match(r"ZP", r[1]) else []
        if f:
            b.add("py-conatel-am", 3, case(r[2]), "am", f[0][1], place=r[6], region=b.region_named(r[7]), owner=case(r[3]), callsign=sign(r[1]))
    for _, r in tables(fm):
        if len(r) > 6 and re.match(r"ZP", r[1]) and mhz(r[4]):
            b.add("py-conatel-fm", 3, case(r[2]), "fm", mhz(r[4]), place=r[6], region=b.region_named(r[5]), owner=case(r[3]), callsign=sign(r[1]))
    for _, r in tables(small):
        if len(r) > 9 and re.match(r"ZP", r[1]) and mhz(r[4]):
            b.add("py-conatel-comunitarias", 3, case(r[2]), "fm", mhz(r[4]), place=r[8], region=b.region_named(r[9]), owner=case(r[3]), callsign=sign(r[1]))
    who = "Comisión Nacional de Telecomunicaciones, Paraguay"
    page("py-conatel-am", "Servicio de radiodifusión sonora por modulación de amplitud, 15 January 2025", who, am)
    page("py-conatel-fm", "Servicio de radiodifusión sonora por modulación de frecuencia, comercial, August 2020", who, fm)
    page("py-conatel-comunitarias", "Radiodifusión sonora de pequeña y mediana cobertura, August 2026", who, small)
    b.confirm()
    b.save("The regulator's registers: commercial FM of August 2020, community FM of August 2026, AM of January 2025. FM names may have changed since.", "CONATEL registers of commercial (2020) and community (2026) FM", "most", as_of="2025-01-15",
           am_basis="CONATEL register of AM, 15 January 2025")


def sign(t):
    t = re.sub(r"\W", "", t.upper())
    return t if re.fullmatch(r"[A-Z0-9]{3,8}", t) else ""


def bf():
    url = "https://www.csc.bf/docs/repertoire_med_audiovisuels.pdf"
    b = Build("bf", "Burkina Faso", "fr", "fr mos")
    entry = []

    def flush():
        if not entry:
            return
        k = next((mhz(x) for r in entry for x in r if re.search(r"MHz", x, re.I)), None)
        at = next((i for i, x in enumerate(entry[0]) if i > 1 and re.match(r"[^\W\d][\w'’ -]+ ?/ ?[^\W\d][\w'’ -]*$", x) and "RTB" not in x), None)
        words_ = [x for r in entry for x in r[1:at or 3] if x]
        name = " ".join(dict.fromkeys(words_))
        place = re.split(r" ?/ ?", entry[0][at])[0] if at else ""
        entry.clear()
        name = {"Radio Rurle": "Radio Rurale"}.get(name, name)
        if k and name and not re.search(r"\d{4}|OUEDRAOGO", name):
            b.add("bf-csc", 3, name, "fm", k, place={"Gorom-Gorm": "Gorom-Gorom", "Ouagagadougou": "Ouagadougou", "Fada": "Fada N'Gourma"}.get(place.strip(), place.strip()))
    for _, r in tables(url):
        if len(r) < 6:
            continue
        if re.match(r"\d+$", r[0]):
            flush()
            entry.append(r)
        elif entry and not r[0]:
            entry.append(r)
    flush()
    page("bf-csc", "Répertoire des médias audiovisuels", "Conseil supérieur de la communication, Burkina Faso", url, terms="Licence dates up to 2015, read on the day given. Names, places and frequencies as facts")
    b.confirm()
    b.save("The regulator's directory; its newest licences are of 2015, so some stations are missing.", "CSC, Répertoire des médias audiovisuels", "major", as_of="2015-07-08")


def pe():
    """The ministry's register names licensees, often persons (dropped), and never the station: the names come from the stations' own pages and Radio-Browser."""
    url = "https://cdn.www.gob.pe/uploads/document/file/1021243/344298-autorizadas_sonora_23dic2026.pdf?v=1798058055"
    b = Build("pe", "Peru", "es", "es qu", am_step=10)
    region = province = ""
    with pdfplumber.open(web_file(url)) as pdf:
        for p in pdf.pages:
            for line in (p.extract_text() or "").split("\n"):
                m = re.match(r"DEPARTAMENTO\s*:\s*(.+)", line)
                if m:
                    region = b.region_named({"CALLAO": "Callao"}.get(m.group(1).strip(), m.group(1).strip()))
                    continue
                m = re.match(r"Provincia\s*:\s*(.+)", line)
                if m:
                    province = m.group(1).strip()
                    continue
                m = re.match(r"(FM|OM|AM)\s+(.+?)\s+([\d.]+)\s*(MHz|KHz)", line, re.I)
                if m:
                    band = "fm" if m.group(1) == "FM" else "am"
                    f = freqs(m.group(3) + " " + m.group(4), band)
                    if f and f[0][0] == band:
                        b.licensed("pe-mtc", band, f[0][1], place=province, region=region, owner=case(m.group(2)))
            p.close()
    print("  licences:", len(b.plan), "without region:", sum(not t["region"] for t in b.plan))
    page("pe-mtc", "Estaciones autorizadas de radiodifusión sonora, 23 December 2026", "Ministerio de Transportes y Comunicaciones, Perú", url,
         terms="Open publication of the ministry. Frequencies and places as facts; licensees who are persons, addresses and sites are not taken.")
    extra(b)
    b.confirm()
    b.save("The ministry's register (23 December 2026) has frequencies and places but no station names; only stations named by themselves or by Radio-Browser on a licensed frequency are here.",
           "MTC register joined with the stations' own pages and Radio-Browser", "national")


def do():
    url = "https://indotel.gob.do/wp-content/uploads/2024/09/Listado-FM-web-vf1-1_10-9-20224.xlsx"
    import openpyxl
    b = Build("do", "Dominican Republic", "es", am_step=10)
    web(url)
    with open(web_file(url), "rb") as f:
        for r in openpyxl.load_workbook(f, read_only=True).worksheets[0].iter_rows(values_only=True):
            r = [str(x or "").strip() for x in r]
            i = next((n for n, x in enumerate(r) if re.fullmatch(r"(8[7-9]|9\d|10[0-7])([.,]\d+)?", x)), None)
            if i is not None and i + 1 < len(r):
                b.licensed("do-indotel", "fm", mhz(r[i]), place=re.split(r"[,(;]", r[i + 1])[0], owner=case(r[i - 1]) if i else "")
    print("  licences:", len(b.plan), "without region:", sum(not t["region"] for t in b.plan))
    page("do-indotel", "Listado FM, September 2024", "Instituto Dominicano de las Telecomunicaciones", url)
    extra(b)
    b.confirm()
    b.save("The regulator's list has frequency, place and company but no station names; stations named by themselves or by Radio-Browser on a listed frequency are here.",
           "INDOTEL's FM list joined with the stations' own pages and Radio-Browser", "national")


def tt():
    from world2_wiki import PAGES, fill
    url = "https://tatt.org.tt/wp-content/uploads/2025/04/Concessions-Granted-at-31st-March-2025-FOR-PUBLICATION-"
    with open(os.path.join(os.path.dirname(web_file("x")), "..", "log.txt"), encoding="utf-8") as h:
        url = next(x.split("\t")[3] for x in h if url in x)
    b = Build("tt", "Trinidad and Tobago", "en", am_step=10)
    with pdfplumber.open(web_file(url)) as pdf:
        for p in pdf.pages:
            for line in (p.extract_text() or "").split("\n"):
                m = re.match(r"(.+?) Broadcasting Services \(Free to Air FM\).*?([\d.]+)\s*FM", line)
                if m and mhz(m.group(2)):
                    b.licensed("tt-tatt", "fm", mhz(m.group(2)), owner=m.group(1))
    print("  licences:", len(b.plan))
    page("tt-tatt", "Concessions granted, 31 March 2025", "Telecommunications Authority of Trinidad and Tobago", url)
    extra(b)
    fill(b, PAGES["tt"][5])
    b.confirm()
    b.save("The regulator's concessions give company and frequency; the names come from Wikipedia and Radio-Browser.", "TATT concessions of 31 March 2025 joined with Wikipedia", "most", as_of="2025-03-31")


def extra(b):
    from world2_pages import own, tables as lists
    own(b)
    lists(b)


def bj():
    url = "https://haac.bj/storage/uploads/repertoire_radio.pdf"
    b = Build("bj", "Benin", "fr", "fr fon yo")
    for _, r in tables(url):
        if len(r) < 4 or not re.match(r"\d+\.?$", r[0]):
            continue
        for band, k in freqs(r[2]):
            b.add("bj-haac", 3, r[1], band, k, place=r[3])
    page("bj-haac", "Répertoire des radios", "Haute Autorité de l'Audiovisuel et de la Communication, Bénin", url, terms="Undated list, read on the day given. Names, places and frequencies as facts")
    b.confirm()
    b.save("The regulator's directory of radio stations by department (undated).", "HAAC, Répertoire des radios", "most")


def ci():
    base = "https://www.haca.ci/annuaires/repertoire-des-operateurs-radio"
    b = Build("ci", "Ivory Coast", "fr", "fr dyu")
    import lxml.html
    from world2_lib import text
    for n in range(60):
        data = web(base if n == 0 else f"{base}?field_localit_target_id=All&field_type_de_la_radio_target_id=All&page={n}")
        rows = [[text(td) for td in tr.iter("td")] for tr in lxml.html.fromstring(data.decode("utf-8", "replace")).iter("tr")] if data else []
        rows = [r for r in rows if len(r) >= 5]
        if not rows:
            break
        for r in rows:
            k = mhz(r[1])
            if k:
                b.add("ci-haca", 3, case(r[0]), "fm", k, place=r[4], owner=r[3] if "disponible" not in r[3] else "", genre="religion" if r[2] == "Confessionnelle" else "")
    page("ci-haca", "Répertoire des opérateurs radio", "Haute Autorité de la Communication Audiovisuelle, Côte d'Ivoire", base)
    b.confirm()
    b.save("The regulator's online directory of radio operators.", "HACA, Répertoire des opérateurs radio", "most")



def pk():
    """PEMRA names the town, the frequency and the company, not the station: Wikipedia and Radio-Browser bring the names."""
    from world2_wiki import PAGES, fill
    base = "https://pemra.gov.pk/assets/uploads/licensing/fm/"
    url = base + "List_Of_Commercial_FM_Radio.pdf"
    b = Build("pk", "Pakistan", "en", "ur en")
    city = firm_ = ""
    for _, r in tables(url):
        r = r + [""] * 5
        cell = " ".join(x for x in r[1:4] if x)
        company = r[4]
        if re.match(r"\d+$", r[0]) and re.search("[a-z]", cell):
            city = ""
        if company:
            firm_ = re.sub(r"^M/s\.?\s*", "", re.split(r",|\bTel\b|\bPh\b|\d{3}", company)[0]).strip()
        name = re.sub(r"\([^)]*\)?|[\d.]+\s*MHz\)?", "", cell).strip()
        city = name or city
        k = mhz(cell)
        if k and city:
            b.licensed("pk-pemra", "fm", k, place=city, owner=firm_)
    page("pk-pemra", "List of commercial FM radio licences issued by PEMRA", "Pakistan Electronic Media Regulatory Authority", url)
    print("  licences:", len(b.plan), [(t.get("site"), t["khz"], t["owner"]) for t in b.plan[:6]])
    fill(b, PAGES["pk"][5])
    b.confirm()
    b.save("PEMRA's licences give town, frequency and company; the names come from Wikipedia and Radio-Browser and are in the pack where they fit a licence.", "PEMRA commercial FM licences (no station names); Wikipedia", "major")


def tn():
    """The transmitter company's list of every station: governorate, site, frequency."""
    import html
    base = "https://www.telediffusion.net.tn/"
    b = Build("tn", "Tunisia", "fr", "ar fr")
    names = {"Radio Internationale « RTCI »": "RTCI", "radio culturelle": "Radio Culturelle", "Radio « M.L »": "Radio ML", "Radio Kasserine FM (K FM)": "Radio Kasserine FM", "Radio « KIROUAN SANTE »": "Radio Kairouan Santé",
             "Radio « VOIX BOUKORNINE »": "Radio Voix Boukornine", "radio panorama": "Radio Panorama"}
    where = {"صفاقس": "Sfax", "نابل": "Nabeul", "تونس": "Tunis", "المنستير": "Monastir", "سوسة": "Sousse", "بنزرت": "Bizerte", "الكاف": "El Kef", "المهدية": "Mahdia", "القيروان": "Kairouan", "قابس": "Gabès",
             "TOUZEUR": "Tozeur", "KEF": "El Kef", "MEDENINE": "Medenine", "SELIANA": "Siliana", "SIDI BOUZID": "Sidi Bouzid"}
    data = web(base + "radios_fm.html").decode("utf-8", "replace")
    for m in re.finditer(r"<tr>\s*<td>.*?</tr>", data, re.S):
        link = re.search(r"chaine_freq\w*\.php\?id1=\d+", m.group(0))
        if not link:
            continue
        name = re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " ", m.group(0).split("</td>")[1]))).strip()
        name = names.get(name) or re.sub(r"(?i)^radio r[ée]gionale (de|du) ", "Radio ", name).replace("«", "").replace("»", "")
        for _, kind, rows in blocks((web(base + link.group(0)) or b"").decode("utf-8", "replace")):
            for r in rows if kind == "table" else ():
                if len(r) == 3 and re.search(r"\d", r[0]):
                    r = r[::-1]
                k = mhz(r[2]) if len(r) == 3 else None
                if k:
                    gov = where.get(r[0], r[0])
                    b.add("tn-ont", 3, case(re.sub(r"\s+", " ", name).strip().replace("radio ", "Radio ", 1)), "fm", k, place=gov, region=(town("tn", gov) or ("", 0, 0, ""))[3])
                    b.tx[-1]["site"] = case(re.sub("(?i)^s?d?tudio ", "", r[1]))[:80] if not re.search("[ء-ي]", r[1]) and not re.fullmatch("(?i)studio", r[1]) else gov
    for name, khz, site, kw in (("Radio Nationale", 630, "Jedeida", 300), ("Radio Nationale", 585, "Gafsa", 200), ("Radio Nationale", 684, "Medenine", 50), ("RTCI", 963, "Jedeida", 100)):
        b.add("tn-ont-am", 3, name, "am", khz, place=site, kw=kw)
    who = "Office National de la Télédiffusion, Tunisie"
    page("tn-ont", "Radios FM: fréquences par chaîne", who, base + "radios_fm.html", kind="broadcaster")
    page("tn-ont-am", "Programmes radio en ondes moyennes", who, base + "radioam.html", kind="broadcaster")
    b.confirm()
    b.save("The transmitter company's list of every station and site. Coordinates are those of the governorate's seat, not of the mast.", "Office National de la Télédiffusion, list per station", "complete", am_basis="Office National de la Télédiffusion", am_level="complete")


def vn():
    """The ministry's plan of July 2026: the frequencies of VOV by province (without the programme) and of every provincial broadcaster."""
    url = "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/43-bkhcn.signed.pdf"
    b = Build("vn", "Vietnam", "vi")
    web(url)
    part = province = ""
    seat = {"Lâm Đồng": "Da Lat", "Đắk Lắk": "Buôn Ma Thuột", "Nghệ An": "Vinh", "Điện Biên": "Điện Biên Phủ", "Đồng Nai": "Biên Hòa", "Đồng Tháp": "Mỹ Tho", "An Giang": "Rạch Giá", "Khánh Hòa": "Nha Trang",
            "Gia Lai": "Pleiku", "Phú Thọ": "Việt Trì", "Quảng Ninh": "Hạ Long", "Quảng Trị": "Đồng Hới"}
    with pdfplumber.open(web_file(url)) as pdf:
        for p in pdf.pages[4:8]:
            for line in p.extract_text().split("\n"):
                if re.match(r"Phụ lục I+", line):
                    part, province = line.split()[-1], ""
                if line.startswith("Chú thích"):
                    province = ""
                m = re.match(r"\d+\.\s+([^\d(]+?)\s+(\d.*)", line)
                rest = m.group(2) if m else line
                if m:
                    province = m.group(1).replace("Thành phố ", "").replace("Thừa Thiên ", "")
                if not province or not re.match(r"\d", rest):
                    continue
                rest = re.sub(r"\(\d\)", "", rest)
                found = re.split(r"\s*;\s*", rest.strip(" ;")) if part == "II" else [rest.split()[0]]
                for x in found:
                    k = mhz(x)
                    if k:
                        name = "VOV" if part == "II" else {"Hồ Chí Minh": "VOH", "Hà Nội": "Đài Hà Nội"}.get(province, "Đài " + province)
                        b.add("vn-mst", 3, name, "fm", k, place=seat.get(province, province), aka="Đài Tiếng nói Việt Nam" if name == "VOV" else "Đài Tiếng nói Nhân dân Thành phố Hồ Chí Minh" if name == "VOH" else "",
                              kw=rest.split()[1] if part != "II" and len(rest.split()) > 1 else "")
    page("vn-mst", "Thông tư quy hoạch kênh tần số phát thanh FM 87-108 MHz, July 2026 (43/2026/TT-BKHCN)", "Bộ Khoa học và Công nghệ, Việt Nam", url, terms="Official legal text (no copyright, Vietnam's IP law art. 15). The plan of use, not a list of what is on the air.")
    b.national = True
    extra(b)
    b.confirm()
    b.save("The ministry's plan of July 2026 for VOV (which programme is not said) and the provincial broadcasters; the district stations are not in it.", "Circular 43/2026/TT-BKHCN, annexes II and III", "major", as_of="2026-07-31")


def kz():
    """RadioHub's own catalogue (frequency, station, towns), raised by the networks' own pages."""
    from world2_pages import _text
    from world2_wiki import NONE
    url = "https://radiohub.kz/chastota/"
    b = Build("kz", "Kazakhstan", "ru", NONE["kz"][2])
    extra(b)
    text = _text(url)
    text = text[text.index("Частота Станция и город"):]
    for m in re.finditer(r"(?<![\d.])((?:8[7-9]|9\d|10[0-7])\.\d) (?=\S)(.*?)(?=(?<![\d.])(?:8[7-9]|9\d|10[0-7])\.\d [^—]{2,40}—|$)", text):
        for part in m.group(2)[:400].split(" ; "):
            name, _, places = part.partition(" — ")
            for place in places.split(", ") if places and len(name) < 45 else ():
                place = re.sub(r"\s+$", "", place)
                if town("kz", place):
                    b.add("kz-radiohub", 1, name, "fm", mhz(m.group(1)), place=place, key="host " + HUB[name] if name in HUB else "")
    page("kz-radiohub", "Частоты радио Казахстана", "RadioHub", url, kind="observation", terms="A private catalogue without a stated licence; single facts, conf 1 until the network's own page says the same.")
    b.confirm()
    b.save("Networks from their own frequency pages; the rest is RadioHub's catalogue (conf 1).", "The networks' own frequency pages", "major")


HUB = {"Жұлдыз FM": "zhuldyzfm.kz", "Love Radio": "loveradio.kz", "Жаңа FM": "zhanafm.kz", "NS Radio": "ns.kz", "Радио NS": "ns.kz", "Love Radio Казахстан": "loveradio.kz"}


def hn():
    base = "http://sitae.conatel.gob.hn/SIGERPAC/Radiodifusion/MapaRDS/"
    b = Build("hn", "Honduras", "es", am_step=10)
    import lxml.html
    from world2_lib import text
    for f, band in (("ListadoLicenciasRDS.aspx", "am"), ("ListadoLicenciasRDSFM.aspx", "fm")):
        data = web(base + f)
        for tr in lxml.html.fromstring(data.decode("utf-8", "replace")).iter("tr") if data else ():
            r = [text(td) for td in tr if td.tag == "td"]
            if len(r) < 7 or not re.search("hz", r[1], re.I):
                continue
            v = freqs(r[0], band)
            if v:
                area = re.sub(r"\s+", " ", r[5])
                m = re.match(r"(.+?) - (.+)", area)
                region, place = (b.region_named(m.group(1)), m.group(2)) if m else (b.region_named(area.split(",")[-1].strip()), area.split(",")[0])
                b.add("hn-conatel", 3, case(r[4]), band, v[0][1], place={"Distrito Central": "Tegucigalpa"}.get(place, place), region=region, owner=case(r[3]))
    page("hn-conatel", "Licencias vigentes de radiodifusión sonora", "Comisión Nacional de Telecomunicaciones, Honduras", base + "ListadoLicenciasRDS.aspx")
    from world2_wiki import fill
    extra(b)
    fill(b, [("en", "List of radio stations in Honduras")])
    b.confirm()
    b.save("AM from the regulator's register; its FM page did not answer, so FM is Wikipedia's list and the stations' own pages.", "Wikipedia's list, confirmed by Radio-Browser or by the stations' own pages", "major",
           am_basis="CONATEL, licencias vigentes", am_level="most")


if __name__ == "__main__":
    for cc in sys.argv[1:]:
        globals()[cc]()
