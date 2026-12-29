"""South Africa. Annexure A "VHF/FM frequency assignments" of the Terrestrial Broadcasting Frequency Plan (Government Gazette 41362, notice 982 of
2017; tables taken with pdfplumber into za/rows.json): site, co-ordinates, frequency, ERP, programme, status. Only operational and
licensed rows with a programme."""
import collections
import re

from apac_common import Country, coord, distance_km, load_json, norm, num, source
from apac_regions import town_region

SEEN = "2026-12-28"
B = {  # programme in the plan: name, language, genre
    "RSG": ("RSG", "af", "varied"), "SAFM": ("SAfm", "en", "news"), "RADIO 2000": ("Radio 2000", "en", "varied"), "UMHLOBO WENENE": ("Umhlobo Wenene FM", "xh", "varied"), "UKHOZI": ("Ukhozi FM", "zu", "varied"),
    "UKHOZI FM": ("Ukhozi FM", "zu", "varied"), "MOTSWEDING": ("Motsweding FM", "tn", "varied"), "MOTSWEDING FM": ("Motsweding FM", "tn", "varied"), "LESEDI": ("Lesedi FM", "st", "varied"), "LESEDI FM": ("Lesedi FM", "st", "varied"),
    "5-FM": ("5FM", "en", "pop"), "5 FM": ("5FM", "en", "pop"), "KFM": ("KFM", "en", "pop"), "OFM": ("OFM", "en af", "pop"), "LIGWALAGWALA": ("Ligwalagwala FM", "ss", "varied"), "LIGWA": ("Ligwalagwala FM", "ss", "varied"),
    "JACARANDA": ("Jacaranda FM", "en af", "pop"), "THOBELA": ("Thobela FM", "nso", "varied"), "ECOAST": ("East Coast Radio", "en", "pop"), "ALGOA": ("Algoa FM", "en", "pop"), "METRO": ("Metro FM", "en", "pop"), "METRO FM": ("Metro FM", "en", "pop"),
    "PHALAPHALA": ("Phalaphala FM", "ve", "varied"), "MUNGANA LONENE": ("Munghana Lonene FM", "ts", "varied"), "MUGHANA LONENE": ("Munghana Lonene FM", "ts", "varied"), "GOOD HOPE": ("Good Hope FM", "en", "pop"), "GOOD HOPE FM": ("Good Hope FM", "en", "pop"),
    "IKWEKWEZI": ("Ikwekwezi FM", "nr", "varied"), "IKWEKWEZI FM": ("Ikwekwezi FM", "nr", "varied"), "LOTUS": ("Lotus FM", "en", "varied"), "LOTUS FM": ("Lotus FM", "en", "varied"), "M-POWER": ("MPower FM", "", "pop"),
    "IGAGASI": ("Gagasi FM", "", "pop"), "HEART": ("Heart FM", "", "pop"), "CAPRICORN": ("Capricorn FM", "", "pop"), "HIGHVELD": ("947", "en", "pop"), "KAYA": ("Kaya 959", "", "pop"), "Y-FM": ("YFM", "", "pop"), "CLASSIC": ("Classic FM", "", "classical"),
    "FINE MUSIC RADIO": ("Fine Music Radio", "", "classical"), "TRU FM": ("trufm", "", "pop"), "VOC": ("Voice of the Cape", "", "religion"), "VOICE OF THE CAPE": ("Voice of the Cape", "", "religion"), "VUMA": ("Vuma FM", "", ""), "UJ": ("UJFM", "", ""),
    "TUKS": ("Tuks FM", "", ""), "CCFM": ("CCFM", "", "religion"), "RADIO NFM": ("Radio NFM", "", ""), "OP": None,
    "MUNGHANA LONENE": ("Munghana Lonene FM", "ts", "varied"), "MUNGANA": ("Munghana Lonene FM", "ts", "varied"), "EAST COAST": ("East Coast Radio", "en", "pop"),
    "UCT": ("UCT Radio", "", ""), "SMU": ("SMU", "", ""), "KZN CAPITAL": ("KZN Capital", "", ""), "XKFM": ("XK FM", "", ""), "EKFM": ("EKFM", "", ""), "MFM": ("MFM", "", ""), "GRAIN SA": ("Grain SA", "", ""),
    "ACR FM": ("ACR FM", "", ""), "CUT FM": ("CUT FM", "", ""), "RADIO KC": ("Radio KC", "", ""), "RADIO PUK": ("Radio PUK", "", ""), "TUT TOP STEREO": ("TUT Top Stereo", "", ""), "VOICE OF MATAT": ("Voice of Matat", "", "")}
# The plan gives the town or district of the licence there, some of them cut off, and not the station's name: confidence 1 until a second source names it.
PLACES = set("""Barberton|Musina|Tygerberg|Mkhondo|Tubatse|Newcastle|Soweto|Pretoria|Letlhabile|Phalaborwa|Mashishing|Engcobo|Tembisa|Soshanguve|Houtstok|Thabazimbi|Vuwani|Ermelo|Lichtenburg|Mokopane|
Nkandla|Mohodi|Mphahlele|Malamulele|Pongola|Mdantsane|Kanyamazane|Botlokwa|Nquthu|Vryheid|Graaffr|Franschoek|Grahams|Gmiddelb|Kransb|Dbnyr|Madibog0|Qwaqwa|Eastrand|Kragbron|East Griqualand|Bushbuck|
Zebediela|Lenz|Drakens|Tafelkop|Med|Tng|Tshepo Ya|Midrand Com|Tshepoyasechab A|Nongoma Commun|Vaal|Vaal Univ""".replace("\n", "").split("|"))
SABC = {"RSG", "SAfm", "Radio 2000", "Umhlobo Wenene FM", "Ukhozi FM", "Motsweding FM", "Lesedi FM", "5FM", "Ligwalagwala FM", "Thobela FM", "Metro FM", "Phalaphala FM", "Munghana Lonene FM", "Good Hope FM", "Ikwekwezi FM", "Lotus FM", "trufm"}


def dms(v, limit):
    m = re.match(r"0*(\d{1,2})\s*([SE])\s*(\d{1,2})\s*(\d{0,2})", v.replace("\n", " "))
    if not m:
        return None
    d = int(m.group(1)) + int(m.group(3)) / 60 + int(m.group(4) or 0) / 3600
    return -d if m.group(2) == "S" else d


def main():
    towns = [(la, lo, r) for _, la, lo, r, _, _ in town_region("ZA")]
    c, count = Country("za", "za-icasa-plan", SEEN, "2"), collections.Counter()
    for r in load_json("za", "rows.json"):
        if len(r) != 12 or not re.fullmatch(r"\d{2,3}([.,]\d+)?", r[4]):
            continue
        prog = re.sub(r"\s+", " ", r[7]).strip()
        if not prog or r[8] not in ("OPE", "OP", "LI", "LIC", "OPR", "Li") or re.search("WITHDRAW|EXPIRED", " ".join(r[7:]).upper()):
            count["spare, withdrawn or without a programme"] += 1
            continue
        la, lo = dms(r[2], 90), dms(r[3], 180)
        khz = round(float(r[4].replace(",", ".")) * 1000)
        if khz % 100 or not 87500 <= khz <= 108000 or la is None or lo is None or not (-35 < la < -22 and 16 < lo < 33.2):
            count["bad row"] += 1
            continue
        near = sorted((distance_km(la, lo, a, b), x) for a, b, x in towns)[:5]
        region = near[0][1]
        erp = r[5].replace(",", ".")
        wide = " ".join(dict.fromkeys([region] + [x for d, x in near if d < 40])) if re.fullmatch(r"[\d.]+", erp) and float(erp) >= 5 else region
        name, lang, genre = B.get(prog.upper()) or (prog.title().replace(" Fm", " FM") if prog.isupper() else prog, "", "")
        kind = (r[9] or "").strip()
        name = name.replace("'T ", "'t ")
        sure = {"conf": "1"} if name in PLACES else {}
        i = c.station(name, name, lang.split()[0] if lang else "en", languages=lang, genre=genre, owner="SABC" if name in SABC else "", **sure)
        c.add("fm", i, freq_khz=str(khz), region=wide, site=re.sub(r"\s+", " ", r[1]).title()[:60], site_kind="tx", lat=coord(la), lon=coord(lo), erp_kw=num(float(erp)) if re.fullmatch(r"\d*\.?\d+", erp) else "", **sure)
        count["fm"] += 1
    print(dict(count))
    source("za-icasa-plan", title="Terrestrial Broadcasting Frequency Plan, Annexure A: VHF/FM frequency assignments (update 25.07.2017)", publisher="Independent Communications Authority of South Africa, Government Gazette 41362, notice 982 of 2017",
           url="https://www.gov.za/sites/default/files/gcis_document/201712/41362gen982.pdf", kind="regulator", licence="LicenseRef-ZA-official-text", attribution="ICASA, Government Gazette 41362",
           terms="An official text of an administrative nature: no copyright subsists in it (Copyright Act 98 of 1978, section 12(8)(a)).", fetched=SEEN)
    c.save(code="ZA", name="South Africa", rds="yes", fm_low_khz=87500, fm_high_khz=108000, fm_step_khz=100, am_step_khz=9, fm_level="most", fm_as_of="2017-07-25", fm_basis="Every operational or licensed row with a programme in the regulator's frequency plan of 2017; newer stations are missing",
           am_level="none", dab_level="none", notes="RDS on air since 1992 (RDS Forum, milestones); PI country nibble A. No open list of PI codes. The few medium wave stations were not found in an open list. DAB+ was a trial in Johannesburg and Pretoria.")


if __name__ == "__main__":
    main()
