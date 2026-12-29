#!/usr/bin/env python3
"""Austria, Switzerland, Czechia, Finland, Poland, United Kingdom: the regulators' open transmitter tables.

    python tools/importers/europe.py at ch cz fi pl gb     (any of them; files from the cache folder, names as below)

These tables name the programme, so a station is a programme and its rows are the transmitters. Spellings of one programme
("RÁDIO IMPULS", "Rádio Impuls") become one station under its best spelling; a frequency or a note in the name goes."""
import collections
import csv
import glob
import io
import json
import os
import re
import sys

import areas
import ch_codes
import regions
import stationdb as db
from common import (CACHE, Table, best_spelling, clean, column, coord, dms, khz, km, kw, number, plain, regional, text_of, title,
                    write_country)


def place(site, lat, lon, **more):
    return dict(site=clean(site)[:80].strip(), site_kind="tx", lat=coord(lat), lon=coord(lon), **more)


def collect(t, rows, names):
    """rows: [(key, cells, station cells)], names: key -> spelling Counter. Makes the stations, then their FM bearers."""
    pis = collections.defaultdict(set)
    for key, cells, more in rows:
        if key not in t.stations:
            t.station(key, best_spelling(names[key]), **more)
        for pi in cells.get("pis") or [""]:
            t.bearer("fm", key, pi=pi, **{k: v for k, v in cells.items() if k != "pis"})
            if pi:
                pis[key].add(pi)
    for key, found in pis.items():
        regional(t, key, found)


def share(t):
    """Different programmes with one PI on one frequency within reach (as the table has it): shared=1, so that no lookup
    picks one."""
    by = collections.defaultdict(list)
    for r in t.bearers["fm"]:
        if r.get("pi"):
            by[r["pi"]].append(r)
    n = 0
    for rows in by.values():
        for i, a in enumerate(rows):
            for b in rows[i + 1:]:
                if a["station"] != b["station"] and abs(int(a["freq_khz"]) - int(b["freq_khz"])) <= 50 and km(a, b) < 150:
                    a["shared"] = b["shared"] = "1"
                    n += 1
    if n:
        print(f"  {n} pairs of transmitters of different programmes share a PI and a frequency")


def with_regions(t):
    """Gives every transmitter with a place its region, saves the table and writes regions.csv."""
    seen = {}
    for r in t.bearers["fm"] + t.bearers["am"] + t.dabtx:
        if r.get("lat"):
            at = r["lat"], r["lon"]
            if at not in seen:
                seen[at] = areas.locate(t.cc.upper(), *at)
            if seen[at]:
                r["region"] = seen[at]
    t.save()
    db.write(t.cc, "regions", areas.regions(t.cc.upper()))


def own_regions(cc):
    """regions.csv of a country whose table names the regions: our spelling, the borders and anchors from the shapes."""
    rows = {r["code"]: r for r in areas.regions(cc.upper())}
    db.write(cc, "regions", [dict(rows[c], name=n[0], name_latin=n[1]) for c, n in regions.names(cc.upper()).items()])


# ---- Austria ----

def at_pis(text):
    """"A203" -> itself. "A4v3FF": the area digit varies: A4FF in the region, A3FF nationwide.

    Checked 2026-12-28 in the DNS of RadioDNS, where broadcasters register their own frequency and code: 88.6, Radio Arabella and
    Servus Radio have both codes on 88 of these frequencies, Kronehit the nationwide one on 148; other codes there: none."""
    m = re.fullmatch(r"([0-9A-F]{4})", text)
    if m:
        return [text]
    m = re.fullmatch(r"([0-9A-F])([0-9A-F])v([0-9A-F])([0-9A-F]{2})", text)
    return sorted({m.group(1) + m.group(2) + m.group(4), m.group(1) + m.group(3) + m.group(4)}) if m else []


AT_NAMES = {"radioagora105l5": "Radio Agora", "fro": "Radio FRO", "freirad": "FREIRAD", "energytirol": "ENERGY Tirol",
            "klassikstephansdom": "Radio Klassik Stephansdom", "grunwei": "Radio Grün Weiß"}


def at(folder):
    t = Table("at", "at-rtr", "de")
    code = {plain(v[0]): c for c, v in regions.names("AT").items()}
    rows, names = [], collections.defaultdict(collections.Counter)
    for r in csv.DictReader(io.StringIO(text_of(os.path.join(folder, "at.csv")))):
        if not r["programm_typ"].startswith("Analoger H"):
            continue
        name = clean(r["programm_liste"])
        name = AT_NAMES.get(plain(name), name)
        name = re.sub(r"^Radio Maria \(.*\)$", "Radio Maria Österreich", name)
        name = re.sub(r"^Radio VM ?1( Wien)?$", "Radio VM1", name)
        name = re.sub(r"^Ö2 ", "ORF Radio ", name)
        lat, lon, mhz = dms(r["funkst_nord"]), dms(r["funkst_ost"]), number(r["funkst_frequenz"])
        if not name or lat is None or lon is None or mhz is None:
            t.drop("no name, place or frequency")
            continue
        more = {"owner": clean(re.sub('"', "", r["veranstalter_name"]))[:120].strip()}
        cells = place(title(r["funkst_name"]), lat, lon, region=code[plain(r["funkst_bundesland"])])
        power = kw(number(r["funkst_leistung_kw"]))
        key = plain(name)
        if mhz < 2:  # the museum's medium wave transmitter
            t.station(key, name, **more)
            t.bearer("am", key, freq_khz=round(mhz * 1000), kw_day=power, **cells)
            continue
        if not 87.5 <= mhz <= 108:
            t.drop("off the FM band")
            continue
        names[key][name] += 1
        pis = at_pis(r["funkst_rds"].strip())
        rows.append((key, dict(cells, pis=pis, ecc="E0" if pis else "", freq_khz=khz(mhz), erp_kw=power), more))
    collect(t, rows, names)
    share(t)
    t.save()
    own_regions("at")
    write_country("at", code="AT", name="Austria", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9",
                  fm_level="complete", fm_as_of=t.seen, fm_basis="Every FM transmitter of RTR's Medien-Frequenzbuch, with its PI",
                  am_level="complete" if t.bearers["am"] else "none", am_as_of=t.seen, am_basis="RTR's Medien-Frequenzbuch",
                  dab_level="some", notes="RTR writes a PI whose area digit varies as A4v3FF; both codes (A4FF and A3FF) are listed, as the broadcasters "
                  "register them at RadioDNS. DAB: at_dab.py")


# ---- Switzerland ----

def lv95(east, north):
    """Swiss LV95 (EPSG:2056) -> WGS84, swisstopo's approximate formulas (about 1m)."""
    y, x = (east - 2_600_000) / 1_000_000, (north - 1_200_000) / 1_000_000
    lon = 2.6779094 + 4.728982 * y + 0.791484 * y * x + 0.1306 * y * x * x - 0.0436 * y ** 3
    lat = 16.9023892 + 3.238272 * x - 0.270978 * y * y - 0.002528 * x * x - 0.0447 * y * y * x - 0.0140 * x ** 3
    return lat * 100 / 36, lon * 100 / 36


CH_NAMES = {"lapremiere": "RTS La Première", "espace2": "RTS Espace 2", "couleur3": "RTS Couleur 3", "reteuno": "RSI Rete Uno",
            "retedue": "RSI Rete Due", "retetre": "RSI Rete Tre", "srf1": "Radio SRF 1", "srf2kultur": "Radio SRF 2 Kultur",
            "srf3": "Radio SRF 3", "canal3d": "Canal 3", "lora": "Radio LoRa", "rasa": "Radio RaSa", "rabe": "Radio RaBe"}
CH_FRENCH = {plain(n) for n in ("RTS La Première", "RTS Espace 2", "RTS Couleur 3", "GRRIF", "RTN", "Rouge", "LFM", "Radio Rhône", "RFJ",
                                "One-FM", "RJB", "Radio Fribourg", "Radio Chablais", "RADIO LAC")}
CH_ITALIAN = {plain(n) for n in ("RSI Rete Uno", "RSI Rete Due", "RSI Rete Tre", "Radio Ticino", "Radio 3i")}


def ch(folder):
    t = Table("ch", "ch-bakom", "de")
    licences, found = ch_codes.Concessions(folder), 0
    rows, names = [], collections.defaultdict(collections.Counter)
    for f in json.loads(text_of(os.path.join(folder, "ch.json")))["features"]:
        p = f["properties"]
        lists = [p[k].split(",") for k in ("service", "program", "freqchan")]
        if len({len(x) for x in lists}) != 1:
            t.drop("programmes and frequencies do not match")
            continue
        lat, lon = lv95(*f["geometry"]["coordinates"][:2])
        for service, name, freq in zip(*lists):
            name = clean(name)
            if service.strip() != "RADIO":
                continue
            if not name.strip("?") or "MHz" not in freq:
                t.drop("programme not named")
                continue
            if re.match(r"SWR\d|Radio Seefunk", name):
                t.drop("German station's transmitter")
                continue
            name = re.sub(r" - BNJ$", "", name)
            name = CH_NAMES.get(plain(name), name)
            key = plain(name)
            names[key][name] += 1
            # The power here is the site's strongest transmitter's, DAB included: the licence file has each one's.
            f = khz(freq.replace("MHz", ""))
            licence = licences.find(f, name, lat, lon)
            found += licence is not None
            rows.append((key, place(title(p["name"]), lat, lon, freq_khz=f, **(licences.cells(licence) if licence else {})),
                         {"lang": "fr" if key in CH_FRENCH else "it" if key in CH_ITALIAN else "de"}))
    collect(t, rows, names)
    ch_codes.dab(t, folder)
    with_regions(t)
    print(f"  {found} of {len(rows)} transmitters found in the licence file with their PI")
    write_country("ch", code="CH", name="Switzerland", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9",
                  fm_level="most", fm_as_of=t.seen, fm_basis="BAKOM's map of radio and television transmitters: name, frequency, site; small ones may be missing. "
                  "SRG's own table of the transmitters on air again since 12 November 2026",
                  am_level="none", dab_level="national", dab_as_of=t.seen, dab_basis="SRG's programmes with the service ids of its DAB licence; all "
                  "multiplexes and transmitters of BAKOM's list, whose ensemble ids are not published",
                  notes="PI and power are from BAKOM's FM coordination file of December 2022, taken only where programme, frequency and place agree. "
                  "Private DAB programmes are missing: no open list of their service ids.")


# ---- Czechia ----

CZ_NAMES = {"cro1": "Český rozhlas Radiožurnál", "croradiozurnal": "Český rozhlas Radiožurnál", "cro2": "Český rozhlas Dvojka",
            "crodvojka": "Český rozhlas Dvojka", "cro3": "Český rozhlas Vltava", "crovltava": "Český rozhlas Vltava",
            "croplus": "Český rozhlas Plus", "croradiopraha": "Český rozhlas Radio Praha", "croregionsc": "Český rozhlas Střední Čechy",
            "radiobeat": "Radio Beat", "fajnradio": "Fajn Radio", "heyradio": "Hey Radio", "radio1": "Radio 1",
            "classicpraha": "Classic Praha", "countryradio": "Country Radio", "danceradio": "Dance Radio", "expresfm": "Expres FM",
            "signalradiobrno": "Signál Rádio", "signalradiopraha": "Signál Rádio", "signalradio": "Signál Rádio", "radiohana": "Radio Haná",
            "radiohanaskyrock": "Radio Haná SkyRock", "radiohanaokruhskyrock": "Radio Haná SkyRock",
            "radiohanaokruholomoucko": "Radio Haná SkyRock", "radioproglas": "Radio Proglas", "radiootava": "Rádio Otava",
            "radiojihlava": "Rádio Jihlava", "radioblanik": "Rádio Blaník", "radioimpuls": "Rádio Impuls", "radiokrokodyl": "Rádio Krokodýl",
            "radiocolor": "Radio Color"}
# "ČRo 5" is the old collective name of the regional studios; the PI says which one.
CZ_BY_PI = {"2608": "Český rozhlas Plzeň", "243F": "Český rozhlas Střední Čechy"}


def cz_name(name, pi):
    p = plain(name)
    if p == "cro5":
        return CZ_BY_PI.get(pi)
    if p in CZ_NAMES:
        return CZ_NAMES[p]
    if p == "radiohana" and pi == "24B3":
        return "Radio Haná SkyRock"
    if p.startswith("cro"):
        rest = re.sub(r"^ČRo (region )?", "", name, flags=re.I)
        return "Český rozhlas " + title(rest).replace("Kralove", "Králové")
    if p.startswith("radiocas") and "rock" not in p:
        return "Rádio Čas"
    if "evropa2" in p:
        return "Evropa 2"
    if p == "frekvence1":
        return "Frekvence 1"
    if re.match(r"country(morava|sever|vychod)", p):
        return "Country Radio"
    return re.sub(r"\s+\d{2,3},\d$", "", name)


def cz(folder):
    t = Table("cz", "cz-ctu", "cs")
    reader = csv.DictReader(io.StringIO(text_of(os.path.join(folder, "cz.csv"))))
    h = reader.fieldnames
    c_pi, c_erp, c_mhz, c_block = column(h, "PI"), column(h, "ERP"), column(h, "Kmit"), column(h, "Blok")
    c_lon, c_lat = [x for x in h if x.startswith("Zem") and not re.search("stup|minut|sekund", x)][:2]
    rows, names, nets = [], collections.defaultdict(collections.Counter), {}
    for r in reader:
        lat, lon, mhz = number(r[c_lat]), number(r[c_lon]), number(r[c_mhz])
        if lat is None or lon is None or mhz is None:
            t.drop("no place or frequency")
            continue
        if r["Typ"].startswith("DAB"):
            m = re.fullmatch(r"0x([0-9A-F]{4})", r[c_pi].strip())
            if m:
                nets.setdefault((m.group(1), clean(r["Program"])), set()).add(r[c_block].strip())
                t.dabtx.append(dict(place(title(r[h[0]]), lat, lon), ecc="E2", eid=m.group(1), block=r[c_block].strip(),
                                    erp_kw=kw((number(r[c_erp]) or 0) / 1000)))
            continue
        pis = list(dict.fromkeys(re.findall(r"\b[0-9A-F]{4}\b", r[c_pi].upper())))
        name = cz_name(clean(r["Program"]), pis[0] if pis else "")
        if not name:
            t.drop("regional studio not named (ČRo 5)")
            continue
        key = plain(name)
        cells = place(title(r[h[0]]), lat, lon)
        power = kw((number(r[c_erp]) or 0) / 1000)
        if r["Typ"].startswith("AM"):
            t.station(key, name)
            t.bearer("am", key, freq_khz=round(mhz * 1000), kw_day=power, **cells)
            continue
        names[key][name] += 1
        rows.append((key, dict(cells, pis=pis, ecc="E2" if pis else "", freq_khz=khz(mhz), erp_kw=power), {}))
    collect(t, rows, names)
    share(t)
    for (eid, name), blocks in nets.items():
        t.ensembles.append({"ecc": "E2", "eid": eid, "label": name[:40], "block": " ".join(sorted(blocks))})
    with_regions(t)
    write_country("cz", code="CZ", name="Czechia", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9",
                  fm_level="complete", fm_as_of=t.seen, fm_basis="Every FM transmitter of CTU's overview, with its PI",
                  am_level="complete", am_as_of=t.seen, am_basis="CTU's overview", dab_level="none",
                  notes="CTU states two PIs where the regional and the national variant are both in use; both are listed. "
                        "It has the DAB ensembles (ensembles.csv, network names as CTU writes them) but no services.")


# ---- Finland ----

FI_SWEDISH = {plain(n) for n in ("Yle Radio Vega", "Yle X3M", "Ålands Radio", "Mix Megapol", "Rockklassiker", "Steel FM", "Sveriges Radio P1",
                                 "Sveriges Radio P2", "Sveriges Radio P3", "Sveriges Radio P4")}
FI_NAMES = {"Iskelmä (SFN)": "Iskelmä", "Järviradio Joensuu": "Järviradio", "Radio City Forssa": "Radio City",
            "Radio City Hämeenlinna": "Radio City", "Radio City Salo": "Radio City"}


def fi(folder):
    t = Table("fi", "fi-traficom", "fi")
    rows, names = [], collections.defaultdict(collections.Counter)
    values = json.loads(text_of(os.path.join(folder, "fi.json")))["value"]
    # Each licence comes twice, the second time with the Swedish name of the town: the first one is kept.
    for r in sorted(values, key=lambda r: r["ID"]):
        mhz = (r.get("Frequency") or 0) / 1_000_000
        lat, lon = dms(r.get("Latitude")), dms(r.get("Longitude"))
        name, power = clean(r.get("StationName")), r.get("TransmissionPower") or 0
        if r.get("StartingDate"):
            t.drop("short-term licence")
            continue
        if power < 3 or name.startswith("Teräsradio"):
            t.drop("relay inside a building or a plant")
            continue
        if not name or lat is None or lon is None or not 87.5 <= mhz <= 108:
            t.drop("no name, place or FM frequency")
            continue
        if re.fullmatch(r"P[1-4]", name):  # Åland's relays of the Swedish broadcaster
            name = "Sveriges Radio " + name
        name = FI_NAMES.get(name, name)
        key = plain(name)
        names[key][name] += 1
        rows.append((key, place(r.get("Municipality"), lat, lon, freq_khz=khz(mhz), erp_kw=kw(power / 1000)),
                     {"lang": "sv" if key in FI_SWEDISH else "fi", "owner": clean(r.get("LicenseOwner"))[:120].strip()}))
    collect(t, rows, names)
    with_regions(t)
    write_country("fi", code="FI", name="Finland", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9",
                  fm_level="complete", fm_as_of=t.seen, fm_basis="Every permanent FM licence of Traficom's open data, relays inside buildings left out",
                  am_level="none", dab_level="n/a", notes="The table has no PI. Åland is included.")


# ---- Poland ----

PL_FIXED = {"program1": "Polskie Radio Program 1", "pri": "Polskie Radio Program 1", "program2": "Polskie Radio Program 2",
            "prii": "Polskie Radio Program 2", "program3": "Polskie Radio Program 3", "priii": "Polskie Radio Program 3", "programi": "Polskie Radio Program 1",
            "program4polskieradio24": "Polskie Radio 24", "tokfmpierwszeradioinformacyjne": "TOK FM", "krdpkatolickieradiodiecezjiplockiej": "KRDP",
            "katolickarozglosniadiecezjipelplinskiejradioglos": "Radio Głos", "radiovictoriamiedzylodziaawarszawa": "Radio Victoria",
            "emauskatolickieradiopoznan": "Radio Emaus", "viakatolickieradiorzeszow": "Katolickie Radio Via",
            "radiofararozglosniaarchidiecezjiprzemyskiej": "Radio Fara", "radiorplfmradioplockfm": "Radio RPL",
            "chillizetkatowicechillizet": "Chilli Zet", "naszeradio921fmnostalgicznie": "Nasze Radio", "radioem": "Radio eM",
            "studenckieradiozakpolitechnikilodzkiej": "Studenckie Radio Żak", "radiocalisia899fm": "Radio Calisia",
            "aniolbeskidowbeskidzkieradiokatolickie": "Anioł Beskidów", "rmfclassicwarszawa": "RMF Classic",
            "radiodoxa": "Radio Doxa", "radiopark": "Radio Park", "radioniepokalanow": "Radio Niepokalanów",
            "radiowarszawa": "Radio Warszawa", "radioakadera": "Radio Akadera", "rmfmaxxx": "RMF MAXX", "radiozet": "Radio ZET"}
PL_REGIONAL = (("wroclaw", "Radio Wrocław"), ("dlaciebie", "Radio dla Ciebie"), ("opol", "Radio Opole"), ("rzesz", "Radio Rzeszów"),
               ("katowic", "Radio Katowice"), ("poznan", "Radio Poznań"), ("lodz", "Radio Łódź"), ("lublin", "Radio Lublin"),
               ("koszalin", "Radio Koszalin"), ("bialystok", "Radio Białystok"), ("gdansk", "Radio Gdańsk"), ("olsztyn", "Radio Olsztyn"),
               ("kielc", "Radio Kielce"), ("krakow", "Radio Kraków"), ("bydgoszcz", "Radio PiK"), ("szczecin", "Radio Szczecin"),
               ("zielon", "Radio Zachód"))
# Local stations of one brand: the brand becomes their network.
PL_BRANDS = ((r"(?:Radio )?ESKA (?!\d)(.+)", "ESKA {}", "Radio ESKA"), (r"RMF MAXXX?\s*-?\s*(.+)", "RMF MAXX {}", "RMF MAXX"),
             (r"Radio Plus (.+)", "Radio Plus {}", "Radio Plus"), (r"(?:Radio )?WAWA (.+)", "Radio WAWA {}", "Radio WAWA"),
             (r"SuperNova (?!\d)(.+)", "SuperNova {}", "SuperNova"), (r"Eska2 (.+)", "Eska2 {}", "Eska2"))
# Brands whose local names are only frequencies or former names: one station.
PL_ONE = (("zloteprzeboje", "Radio Złote Przeboje"), ("meloradio", "Meloradio"), ("radiopogoda", "Radio Pogoda"), ("eskarock", "ESKA Rock"),
          ("rockradio", "Rock Radio"), ("antyradio", "Antyradio"), ("radiozetgold", "Radio ZET Gold"), ("voxfm", "VOX FM"),
          ("radiofama", "Radio Fama"), ("nordafm", "Norda FM"), ("radiorekord", "Radio Rekord"), ("radioelka", "Radio Elka"), ("radiogra", "Radio GRA"))


def pl_name(name, broadcaster):
    """-> (name, network or None), or None when the permit does not name the programme"""
    p = plain(name)
    if p in ("radioregionalne", "programregionalny"):
        found = {n for k, n in PL_REGIONAL if k in plain(broadcaster)}
        return (found.pop(), None) if len(found) == 1 else None
    if p == "radiolokalne" or not p:
        return None
    if p in PL_FIXED:
        return PL_FIXED[p], None
    for k, n in PL_ONE:
        if k in p:
            return n, None
    for pattern, form, brand in PL_BRANDS:
        m = re.fullmatch(pattern, name, re.I)
        if m:
            return form.format(title(m.group(1))), brand
    # "Radio FAMA 90,6 FM", "Radio 92,9": the frequency goes; "Radio 90 FM" and "Radio 5" are names.
    short = re.sub(r"\s+\d{2,3},\d(\s+(i\s+)?\d{2,3},\d)*(\s*FM)?$", "", name)
    return (short if plain(short) != "radio" else name), None


def pl(folder):
    t = Table("pl", "pl-uke", "pl")
    code = {plain(v[0]): c for c, v in regions.names("PL").items()}
    latest = {}
    for path in ("pozwolenie_ukf_r", "pozwolenia_falesrednie_r", "pozwolenia_faledlugie"):
        for r in csv.DictReader(io.StringIO(text_of(os.path.join(folder, "pl", path + ".csv"))), delimiter=";"):
            r = {re.sub(r"\s+", " ", k): v for k, v in r.items() if k}
            if not r.get("Status"):
                continue
            if r["Status"] == "Uchylenie":
                t.drop("permit withdrawn")
                continue
            if r["Status"] in ("Czasowe", "Okazjonalne"):
                t.drop("temporary permit")
                continue
            if r["Ważny do"] and r["Ważny do"] < t.seen:
                t.drop("expired")
                continue
            mark = r.get("Identyfikator") or path + r["Lp."]
            if mark not in latest or r["Ważny od"] >= latest[mark][1]["Ważny od"]:
                latest[mark] = (path, r)
    rows, names = [], collections.defaultdict(collections.Counter)
    for path, r in latest.values():
        found = pl_name(clean(r["Program"]), r["Nadawca"])
        if not found:
            t.drop("programme not named")
            continue
        name, network = found
        h = list(r)
        lon = dms(r[column(h, "Dł", "M1 Dł")])
        lat = dms(re.sub(r"[EW]", "N", r[column(h, "Sz.", "M1 Sz")].upper(), count=1))  # written "49E59'22\"" too
        f = number(r[column(h, "F [")])
        if lat is None or lon is None or f is None:
            t.drop("no place or frequency")
            continue
        key = plain(name)
        cells = place(r["Nazwa stacji"], lat, lon, region=code.get(plain(r["Województwo"]), ""), facility=clean(r.get("Identyfikator")))
        power = kw(number(r["ERP[kW]"]))
        more = {}
        if network:
            more["network"] = plain(network)
            t.station(plain(network), network, kind="network")
        if path != "pozwolenie_ukf_r":
            t.station(key, name, **more)
            t.bearer("am", key, freq_khz=round(f), kw_day=power, **cells)
            continue
        names[key][name] += 1
        rows.append((key, dict(cells, freq_khz=khz(f), erp_kw=power), more))
    collect(t, rows, names)
    t.save()
    own_regions("pl")
    write_country("pl", code="PL", name="Poland", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9",
                  fm_level="complete", fm_as_of=t.seen, fm_basis="Every FM permit in force in UKE's list of 2026-12-13, temporary ones left out",
                  am_level="complete", am_as_of=t.seen, am_basis="UKE's medium and long wave permits of 2026-12-13", dab_level="none",
                  notes="The table has no PI. Its DAB permits name only the multiplex, no services. Names are the permits' own, "
                        "cleaned; a station may use a newer brand on the air.")


# ---- United Kingdom ----

GB_TEMPORARY = re.compile(r"drive-?in|wimbledon|reindeer|rehang|knockhill|donington|cadwell|oulton|brands fm|^love$", re.I)


# 16-character DAB labels of BBC services whose DAB code is not their FM PI, or that are on DAB only.
GB_BBC = {"bbc3cr": "BBC Three Counties Radio", "bbccambspbro": "BBC Radio Cambridgeshire", "bbcradiocambs": "BBC Radio Cambridgeshire",
          "bbccovwarks": "BBC Coventry and Warwickshire", "bbcgloucester": "BBC Radio Gloucestershire", "bbcradioberks": "BBC Radio Berkshire",
          "bbcradiosoms": "BBC Somerset", "bbcwiltsswin": "BBC Wiltshire", "bbcherefordworc": "BBC Hereford and Worcester",
          "bbcradiolondon": "BBC London 94.9", "bbcradiooxford": "BBC Oxford", "bbcradiowm": "BBC WM", "bbcrnangaidheal": "BBC Radio nan Gaidheal",
          "bbcscotland": "BBC Radio Scotland", "bbcrcymru2": "BBC Radio Cymru 2", "bbcradio1xtra": "BBC Radio 1Xtra",
          "bbcradio4extra": "BBC Radio 4 Extra", "bbcradio6music": "BBC Radio 6 Music", "bbcradio1anthms": "BBC Radio 1 Anthems",
          "bbcradio1dance": "BBC Radio 1 Dance", "bbcradio3unwind": "BBC Radio 3 Unwind", "bbcworldservice": "BBC World Service",
          "bbcsurrey": "BBC Radio Surrey", "bbcsussex": "BBC Radio Sussex", "bbculster": "BBC Radio Ulster"}


# Labels of DAB services that are no programme: pages of information, spare slots, tests.
GB_NO_PROGRAMME = re.compile(r"TEST ?\d*$|^TBA ?\d*$|SSDAB|DAB Info$|^(Information|Ghost Service|Catalti\w* Conv\w*|Catalti\w* Covert|Shared Access|CHDABUK|Rugby\+Daventry|East Lincs DAB|Loughborugh DAB|Weather 24/7)$", re.I)


# Names Ofcom's list cuts at 50 characters or shortens.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gb_names.txt"), encoding="utf-8") as _f:
    GB_FULL = dict(line.strip().split(" = ") for line in _f if line.strip() and not line.startswith("#"))


def gb(folder):
    """Ofcom's TxParams CSVs (VHF, MF, DAB) in <folder>/ofcom, saved from a browser: the site refuses automated clients.
    Without them the FM part comes from fm_gb.csv, an earlier reading of the same VHF file (name, kHz, place, PI; no power).

    A DAB service whose SId is the PI of exactly one FM programme with a like name is that programme (UK practice: one code
    for both)."""
    t = Table("gb", "gb-ofcom-tx", "en")
    found = {}
    for path in sorted(glob.glob(os.path.join(folder, "ofcom", "*.csv"))):
        head = text_of(path).split("\n", 1)[0].lower()
        found["dab" if "ensemble" in head else "vhf" if "rds pi" in head else "mf"] = path
    rows, names = [], collections.defaultdict(collections.Counter)

    def tidy(name):
        """The note in brackets goes ("(FM)", a region, an antenna)."""
        return GB_FULL.get(clean(name)) or re.sub(r"\s*\([^()]*\)$", "", clean(name))

    def power_of(r, columns):
        """The largest, in kW, written "8.697,411"."""
        return kw(max((number(str(r[c]).replace(",", "")) or 0 for c in columns), default=0))

    def fm(name, mhz, lat, lon, codes, site, erp, ps=""):
        if None in (mhz, lat, lon) or not 87.5 <= mhz <= 108 or not name:
            return t.drop("no name, place or FM frequency")
        if GB_TEMPORARY.search(name):
            return t.drop("temporary or event service")
        if lat < 49:
            return t.drop("outside the UK, Channel Islands and Isle of Man")
        key = plain(name)
        names[key][name] += 1
        pis = [pi for pi in dict.fromkeys(codes) if re.fullmatch(r"[1-9A-F][0-9A-F]{3}", pi)]
        rows.append((key, place(site, lat, lon, pis=pis, ecc="E1" if pis else "", freq_khz=khz(mhz), erp_kw=erp, ps=ps), {}))

    if "vhf" in found:
        reader = csv.DictReader(io.StringIO(text_of(found["vhf"])))
        h = [x for x in reader.fieldnames if x]
        erp = [x for x in h if re.match(r"In-?\s?Use ?ERP", x, re.I)]
        c_site, c_licence = column(h, "Site", "Area"), column(h, "Licence")
        table = list(reader)
        spelled = collections.defaultdict(collections.Counter)  # one licence with one code is one station, however the rows spell it
        for r in table:
            spelled[r[c_licence].strip(), r["RDS PI"].strip()][tidy(r["Station"])] += 1
        for r in table:
            same = spelled[r[c_licence].strip(), r["RDS PI"].strip()]
            name = tidy(r["Station"]) if not r[c_licence].strip() or not r["RDS PI"].strip() else same.most_common(1)[0][0]
            # The PS is written with "_" for a space. "Switched PI": sent while the transmitter carries its other programme.
            ps = r["RDS PS"].strip().replace("_", " ")
            fm(name, number(r["Frequency"]), number(r["Lat"]), number(r["Long"]),
               [clean(r[c]).upper() for c in ("RDS PI", "Switched PI")], r[c_site], power_of(r, erp), ps if len(ps) <= 8 else "")
    else:
        for r in csv.DictReader(open(os.path.join(folder, "fm_gb.csv"), encoding="utf-8")):
            fm(r["name"], int(r["khz"]) / 1000, float(r["lat"]), float(r["lon"]), [r["pi"]], r["city"], "")
    collect(t, rows, names)
    if "mf" in found:
        reader = csv.DictReader(io.StringIO(text_of(found["mf"])))
        h = [x for x in reader.fieldnames if x]
        c_site, c_power = column(h, "Site", "Area"), [x for x in h if re.search(r"EMRP|ERP|Power", x, re.I)]
        c_name, c_freq = column(h, "Station"), column(h, "Freq")
        for r in reader:
            name, f, lat, lon = tidy(r[c_name]), number(r[c_freq]), number(r["Lat"]), number(r["Long"])
            if not name or None in (f, lat, lon):
                t.drop("AM: no name, place or frequency")
                continue
            t.station(plain(name), name)
            t.bearer("am", plain(name), freq_khz=round(f * 1000) if f < 30 else round(f), kw_day=power_of(r, c_power), **place(r[c_site], lat, lon))
    if "dab" in found:
        services, muxes = {}, {}
        reader = csv.DictReader(io.StringIO(text_of(found["dab"])))
        h = [x for x in reader.fieldnames if x]
        c_eid, c_block, c_mux, c_area = column(h, "EID"), column(h, "Block"), column(h, "Ensemble"), column(h, "Ensemble Area")
        c_erp, c_main, c_sub = column(h, "In-Use ERP"), column(h, "TII Main"), column(h, "TII Sub")
        labels = {re.search(r"\d+", x).group(0): x for x in h if re.match(r"Serv(ice)? ?Label ?\d", x, re.I)}
        sids = {re.search(r"\d+", x).group(0): x for x in h if re.match(r"SId ?\d", x, re.I)}
        assert labels.keys() & sids.keys(), f"no service columns in {h}"
        for r in reader:
            eid = clean(r[c_eid]).upper()
            if not re.fullmatch(r"[0-9A-F]{4}", eid):
                t.drop("DAB: no ensemble id")
                continue
            block = clean(r[c_block]).upper()
            muxes.setdefault((eid, clean(r[c_mux]), clean(r[c_area])), set()).add(block)
            lat, lon, tii = number(r["Lat"]), number(r["Long"]), f"{clean(r[c_main]).upper()} {clean(r[c_sub]).upper()}"
            if lat is not None and lon is not None:
                t.dabtx.append(dict(place(r["Site"], lat, lon), ecc="E1", eid=eid, block=block, erp_kw=power_of(r, [c_erp]),
                                    tii=tii if re.fullmatch(r"[0-9A-F]{2} [0-9A-F]{2}", tii) else ""))
            for n in sorted(labels.keys() & sids.keys(), key=int):
                label, sid = clean(r[labels[n]]), clean(r[sids[n]]).upper()
                label = GB_FULL.get(label, label)
                if re.fullmatch(r"[0-9ABD-F][0-9A-F]{3}", sid):
                    t.drop("DAB: a service id that is not a British one (a slip in the list)")
                elif GB_NO_PROGRAMME.search(label):
                    t.drop("DAB: a test, a spare slot or a page of information, no programme")
                elif label and re.fullmatch(r"[0-9A-F]{4}", sid):
                    services.setdefault((sid, eid), collections.Counter())[label] += 1
        for (eid, name, area), blocks in muxes.items():
            t.ensembles.append({"ecc": "E1", "eid": eid, "label": name[:40].strip(), "block": " ".join(sorted(b for b in blocks if b)),
                                "area": area[:120].strip()})
        by_sid = collections.defaultdict(collections.Counter)
        for (sid, _), c in services.items():
            by_sid[sid].update(c)
        groups = {sid: db.groups(sorted(c)) for sid, c in by_sid.items()}
        fm_of = collections.defaultdict(set)
        for r in t.bearers["fm"]:
            fm_of[r.get("pi")].add(r["station"])
        for (sid, eid), c in services.items():
            # Small multiplexes of different towns use one code for different stations: only labels that may be one name count together.
            near = next(g for g in groups[sid] if best_spelling(c) in g)
            name = best_spelling({x: n for x, n in by_sid[sid].items() if x in near})
            name = GB_BBC.get(plain(name), name)
            if plain(re.sub("^BBC ", "BBC Radio ", name)) in t.stations:  # "BBC Bristol"
                name = re.sub("^BBC ", "BBC Radio ", name)
            key, on_fm = plain(name), fm_of.get(sid, ())
            if key not in t.stations and len(on_fm) == 1 and plain(name)[:3] == min(on_fm)[:3]:
                key = min(on_fm)
            t.station(key, name)
            t.bearer("dab", key, sid=sid, ecc="E1", eid=eid, label=best_spelling(c)[:16].strip())
    share(t)
    with_regions(t)
    full = "vhf" in found
    more = {}
    for system, table in (("am", "MF"), ("dab", "DAB")):
        more[system + "_level"] = "complete" if t.bearers[system] else "none"
        if t.bearers[system]:
            more.update({system + "_as_of": t.seen, system + "_basis": f"Ofcom's TxParams {table} table"})
    write_country("gb", code="GB", name="United Kingdom", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9",
                  fm_level="complete" if full else "most", fm_as_of=t.seen, fm_basis="Ofcom's TxParams VHF table, with PI"
                  + ("" if full else " (an earlier reading of 2026-12-23: frequencies to 100kHz, no power)"), **more,
                  notes="A brand with local stations (Heart, Greatest Hits Radio) is one station with all its PIs, as Ofcom names them. "
                        "Channel Islands and Isle of Man included.")


if __name__ == "__main__":
    for cc in sys.argv[1:]:
        {"at": at, "ch": ch, "cz": cz, "fi": fi, "pl": pl, "gb": gb}[cc](CACHE)
