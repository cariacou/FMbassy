"""Serbia, Montenegro, Bosnia and Herzegovina, North Macedonia and Albania: the public broadcasters' frequency pages, the frequency lists of private networks,
the Macedonian regulator's register, and Wikipedia's lists (confidence 1 until the station's own page names the frequency)."""
import os
import re
import sys

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_confirm import confirm  # noqa: E402
from nordeast_lib import Build, cached, day, khz, latin, near, norm, rows, source, title, town, wiki_source, wiki_tables  # noqa: E402
from nordeast_pages import file_of, get, plain  # noqa: E402

BAND = dict(rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9")
TODAY = "2026-12-28"


def page_rows(url):
    get(url)
    return rows(file_of(url)), day("web", os.path.basename(file_of(url)))


def spot(cc, place):
    place = re.sub(r"\s*\([^)]*\)", "", place).strip()
    return town(cc, place) or town(cc, re.split(r"\s*[-–,/]\s*", place)[0]) or town(cc, re.sub(r"\s+\d$", "", place)) or (town(cc, place.split(" ")[0]) if len(place.split(" ")[0]) > 4 else {})


def wiki_name(row):
    return row[0][0], row[0][1]


def serbia():
    b = Build("rs", "sr")
    url = "https://www.rts.rs/radio/frekvencije.html"
    table, seen = page_rows(url)
    src = source("rs-rts-frequencies", "Фреквенције Радио Београда", "Радио-телевизија Србије", url, "broadcaster", seen, terms="Single facts (site, frequency per programme) read from the broadcaster's page")
    programmes = [("Радио Београд 1", "news"), ("Радио Београд 2", "culture"), ("Београд 202", "pop")]
    keys = [b.network(n, src, 3, seen, name_latin=latin(n, "sr"), owner="Radio-televizija Srbije", genre=g, languages="sr", website="https://www.rts.rs/radio.html") for n, g in programmes]
    for r in table:
        if len(r) >= 5 and r[0].isdigit():
            place = re.sub(r"\s+", " ", r[1]).replace("ОВ Ч АР", "ОВЧАР").replace("У ШЋ Е", "УШЋЕ").strip()
            roman = title(latin(place, "sr"))
            for key, cell in zip(keys, r[2:5]):
                if re.search(r"\d", cell):
                    b.fm(key, "", khz(cell), src, 3, seen, site=roman, **spot("rs", roman))

    src = source("rs-private-frequencies", "Frequency lists of Radio S1, Hit FM and TDI Radio", "Radio S; Hit FM; TDI Radio", "https://radios1.rs/", "broadcaster", TODAY,
                 terms="Single facts (place, frequency) read from each broadcaster's page (also https://hitfm.rs/, https://www.tdiradio.com/)")
    s1 = b.network("Radio S1", src, 3, TODAY, lang="sr", genre="pop", languages="sr", website="https://radios1.rs/")
    text = plain("https://radios1.rs/")
    text = text[text.index("Lokacija Frekvencija") + 21: text.index(" × Radio S1")]
    for place, f in re.findall(r"(\D+?) +(\d+\.\d)(?= |$)", text):
        b.fm(s1, "", khz(f), src, 3, TODAY, site=place.strip(), **spot("rs", place.replace("Veliki", "Veliko")))
    hit = b.network("Hit FM", src, 3, TODAY, lang="sr", genre="pop", languages="sr", website="https://hitfm.rs/")
    text = plain("https://hitfm.rs/")
    text = text[text.index("Frekvencije Naš radio"): text.index("Preuzmi aplikaciju")]
    for f, places in re.findall(r"(\d+\.\d) MHz (\D+?)(?= \d|$)", text):
        for place in places.split(","):
            b.fm(hit, "", khz(f), src, 3, TODAY, site=place.strip(), **spot("rs", place.strip()))
    tdi = b.network("TDI Radio", src, 3, TODAY, lang="sr", genre="other-music", languages="sr", website="https://www.tdiradio.com/")
    text = plain("https://www.tdiradio.com/")
    for f, places in re.findall(r"(\d+[.,]\d) ?MHz (\D+?)(?= \d|$)", text[text.index("Frekvencije Srbija"): text.index("Crna Gora 106.7")]):
        for place in places.split("/"):
            b.fm(tdi, "", khz(f), src, 3, TODAY, site=place.strip(), **spot("rs", place.strip()))

    src = wiki_source("rs-wikipedia-list", "List of radio stations in Serbia", "en", "List_of_radio_stations_in_Serbia", day("wp", "en_List_of_radio_stations_in_Serbia.txt"))
    names = {"Radio Novi Sad 1": ("sr", "sr"), "Radio Novi Sad 2": ("sr", "hu"), "Radio Novi Sad 3": ("sr", "sr sk ro")}
    for heads, table in wiki_tables(cached("wp", "en_List_of_radio_stations_in_Serbia.txt")):
        if len(table) < 2 or len(table[0]) < 2 or "Frequency" not in table[0][0][0]:
            continue
        for r in table[1:]:
            f = re.search(r"(\d{2,3}\.\d)", r[0][0])
            name = r[1][0] if len(r) > 1 else ""
            if f and name and not re.search(r"Beograd|Belgrade 1|S1\b|Hit FM|TDI", name):
                lang, languages = names.get(name, ("sr", "sr"))
                place = "Beograd" if "Belgrade" in heads[-1] else "Novi Sad" if "Novi Sad" in name else ""
                b.fm(b.station(name, src, 1, TODAY, lang=lang, languages=languages), "", khz(f[1]), src, 1, "2026-12-28", site=place, **(town("rs", place) if place else {}))
    confirm(b, "rs")
    b.write(dict(code="RS", name="Serbia", **BAND, fm_level="national", fm_as_of=TODAY, fm_basis="All sites of the three public programmes and the networks Radio S1, Hit FM and TDI Radio from their own pages; a few local stations from Wikipedia",
                 am_level="none", dab_level="none", notes="PI codes are not known. The regulator's register with PI and PS did not answer; its map service is marked all rights reserved and was not imported. Radio Beograd 3 shares the frequencies of programme 2."))


def montenegro():
    b = Build("me", "sr")
    url = "https://www.rtcg.me/radio/frekvencije.html"
    table, seen = page_rows(url)
    src = source("me-rtcg-frequencies", "Frekvencije Radija Crne Gore", "Radio i Televizija Crne Gore", url, "broadcaster", seen, terms="Single facts (site, municipality, frequency) read from the broadcaster's page")
    keys = [b.network(n, src, 3, seen, owner="Radio i Televizija Crne Gore", genre=g, languages="cnr", website="https://www.rtcg.me/radio.html") for n, g in (("Radio Crne Gore", "news"), ("Radio 98", "pop"))]
    for r in table:
        if len(r) >= 5 and r[0].strip().isdigit():
            for key, cell in zip(keys, r[3:5]):
                if re.search(r"\d", cell):
                    b.fm(key, "", khz(re.search(r"\d+[.,]\d", cell)[0]), src, 3, seen, site=re.sub(r"\s*\(", " (", r[1]), **town("me", r[2]))
    have = {(k[0], k[2]) for k in b._fm}
    src = source("rs-private-frequencies", "", "", "", "broadcaster", TODAY)
    tdi = b.network("TDI Radio", src, 3, TODAY, genre="other-music", languages="sr", website="https://www.tdiradio.com/")
    text = plain("https://www.tdiradio.com/")
    for f, place in re.findall(r"(\d+[.,]\d) ?MHz (\D+?)(?= \d|$| Svakog)", text[text.index("Crna Gora 106.7"): text.index("Svakog petka") + 7]):
        b.fm(tdi, "", khz(f), src, 3, TODAY, site=place.strip(), **town("me", place.strip()))
        have.add((tdi, khz(f)))
    src = wiki_source("me-wikipedia-list", "List of radio stations in Montenegro", "en", "List_of_radio_stations_in_Montenegro", day("wp", "en_List_of_radio_stations_in_Montenegro.txt"))
    (_, table), = wiki_tables(cached("wp", "en_List_of_radio_stations_in_Montenegro.txt"))
    count = {}
    for r in table[1:]:
        count[r[0][0]] = count.get(r[0][0], 0) + 1
    for r in table[1:]:
        name = r[0][0]
        key = (b.network if count[name] >= 5 else b.station)(name, src, 1, TODAY, languages="sr")
        for f in re.findall(r"\d{2,3}\.\d", r[2][0]):
            if (key, khz(f)) not in have:
                b.fm(key, "", khz(f), src, 1, TODAY, site=r[1][0].replace("Andrievica", "Andrijevica"), **town("me", r[1][0].replace("Andrievica", "Andrijevica")))
    confirm(b, "me")
    b.write(dict(code="ME", name="Montenegro", **BAND, fm_level="national", fm_as_of=TODAY, fm_basis="Both public programmes and TDI Radio from their own pages; all others from Wikipedia's table (confidence 1)", am_level="none", dab_level="none",
                 notes="No PI code. The regulator publishes no station list that could be found."))


def bosnia():
    b = Build("ba", "bs")
    url = "https://www.rtvfbih.ba/frekvencije"
    text = plain(url)
    seen = day("web", os.path.basename(file_of(url)))
    src = source("ba-rtvfbih-frequencies", "Frekvencije Radija Federacije BiH", "Radio-televizija Federacije BiH", url, "broadcaster", seen, terms="Single facts (site, frequency) read from the broadcaster's page")
    key = b.network("Radio Federacije BiH", src, 3, seen, owner="Radio-televizija Federacije BiH", genre="news", languages="bs hr sr", website="https://www.rtvfbih.ba/radio")
    text = text[text.index("FM frekvencije Radija Federacije BiH"):]
    sites = {"Vlašić": "Travnik", "Majevica": "Tuzla", "Velika Gomila": "Cazin", "Fortica": "Mostar", "Hadžića Brdo": "Goražde", "Hum": "Sarajevo", "Lisin": "Konjic", "Tušnica": "Livno", "Drežnica": "Mostar"}
    n = 0
    for f, site in re.findall(r"(\d{2,3},\d) MHz ([A-ZČĆŠŽĐ]\w+(?: (?:Gomila|Brdo))?)", text):
        b.fm(key, "", khz(f), src, 3, seen, site=site, **town("ba", sites.get(site, site)))
        n += 1
    print("FRadio", n)
    confirm(b, "ba")
    b.write(dict(code="BA", name="Bosnia and Herzegovina", **BAND, fm_level="none", am_level="none", dab_level="none",
                 notes="All frequencies of Radio Federacije BiH from its own page; stations of Sarajevo from their own pages; the rest of the country is missing. The regulator's site did not answer."))


# Register name -> station name, for those the register gives only as a company.
MK = {"РАДИОАНТЕНА5": "Антена 5", "Радио КАНАЛ 77 ДООЕЛ Штип": "Канал 77", "РАДИОВАТ": "Радио Ват", "ЗОНАМ1": "Зона М1", "СКАЈРАДИО": "Скај Радио", "РАДИОФОРТУНА": "Радио Фортуна", "ЏЕЗ ФМ ДООЕЛ Скопје": "Џез ФМ", "РАДИО106": "Радио 106",
      "УНИВЕРЗИТЕТСКО РАДИО УКЛО ФМ БИТОЛА": "УКЛО ФМ", "РАДИОЛАКОСТА": "Радио Ла Коста", "РАДИОАЛЕКСАНДАР        МАКЕДОНСКИ": "Радио Александар Македонски", "МАПЕДИТО-РАДИО МЕФФ": "Радио Мефф", "ЕКСПРЕСРАДИО": "Експрес Радио",
      "ПЛУСФОРТЕ": "Плус Форте", "ЕФ-ЕМ  90.3-СПОРТСКО РАДИО ДООЕЛ Скопје": "Спортско радио 90,3", "СИТИ РАДИО ДООЕЛ Скопје CITY RADIO Ltd.": "Сити Радио", "ДООЕЛ ПЛЕЈ РАДИО Струга": "Плеј Радио", "ТРД МОДЕА ДООЕЛ Свети Николе": "Модеа",
      "ТРД ЛАЈФ РАДИО ДООЕЛ Скопје": "Лајф Радио", "РФМ ДООЕЛ Скопје": "РФМ", "Радиодифузно друштво БУБА МАРА Ранко ДООЕЛ Скопје": "Радио Буба Мара", "ГОЛДИ": "Голди", "ХОЛИДЕЈ": "Холидеј", "БЛЕТА": "Блета", "ЕНЏЕЛС ФМ ДООЕЛ Штип": "Енџелс ФМ",
      "РАДИО МАРИЈА - БЛАГОВЕСТ Струмица": "Радио Марија Благовест", "БУБА МАРА СТУДИО ДООЕЛ Штип": "Радио Буба Мара Штип", "РАДИО БУБА МАРА ДООЕЛ Прилеп": "Радио Буба Мара Прилеп"}
MK_ROMAN = {"Djez": "Jazz", "Siti": "City", "Lajf": "Life", "Tajm": "Time", "Skaj": "Sky", "Plej": "Play", "Endjels": "Angels", "Klub FM": "Club FM", "Antena 5": "Antenna 5"}
MK_LANG = {"Македонски": "mk", "Албански": "sq", "албански": "sq", "турски": "tr", "српски": "sr", "македонски": "mk"}


def macedonia():
    b = Build("mk", "mk")
    seen = day("mk", "reg.xlsx")
    src = source("mk-avmu-register", "Регистар на радија (20.11.2026)", "Агенција за аудио и аудиовизуелни медиумски услуги", "https://avmu.mk/wp-content/uploads/2026/11/Registar-na-RA-20.11.2026.xlsx", "regulator", seen,
                 terms="Public register of the regulator, offered as a file; station, site, frequency and language taken as facts; no data about persons")
    n = 0
    for r in openpyxl.load_workbook(cached("mk", "reg.xlsx"))["Sheet1"].iter_rows(min_row=11, values_only=True):
        if not r[2] or not r[7] or not re.search(r"\d", str(r[7])):
            continue
        raw = str(r[2]).strip()
        name = MK.get(raw) or MK.get(re.sub(r"\s+", " ", raw))
        if not name:
            name = re.sub(r"\s*/?\s*\b(ДООЕЛ|ДОО)\b.*$", "", raw).strip(" /-")
            name = title(re.sub(r"\s+(Скопје|Гостивар|Гевгелија|Велес)$", "", name))
        national = r[4] == "државно"
        langs = " ".join(dict.fromkeys(MK_LANG[w] for w in re.findall(r"\w+", str(r[16])) if w in MK_LANG))
        roman = latin(name, "mk")
        for a, z in MK_ROMAN.items():
            roman = roman.replace(a, z)
        key = (b.network if national else b.station)(name, src, 3, seen, name_latin=roman, languages=langs or "mk", genre="college" if "студенти" in str(r[15]) else "religion" if "христијан" in str(r[15]) else "")
        seat = re.findall(r"(Скопје|Битола|Валандово|Велес|Виница|Гостивар|Гевгелија|Кавадарци|Кичево|Кочани|Куманово|Прилеп|Штип|Свети Николе|Струга|Струмица|Тетово|Ново Село)", f"{raw} {r[8] or ''} {r[9] or ''} {r[13] or ''}")
        for part in re.split(r";", re.sub(r"\s+", " ", str(r[7]))):
            for site, f in re.findall(r"(.*?),?\s*(\d{2,3}[.,]\d{1,2})\s*(?:MH[zZ])?\s*(?=,|$|[А-Ш])", part):
                value = float(f.replace(",", "."))
                if not 87.5 <= value <= 108:
                    print("odd:", name, part)
                    continue
                site = latin(re.sub(r"^[\s,]+|ул „.*$|ул\. .*$", "", site).strip(" ,/"), "mk")
                at = town("mk", site) or (town("mk", site.split(",")[-1].strip()) if "," in site else {})
                if not national and seat:
                    at = town("mk", latin(seat[-1], "mk")) or at
                b.fm(key, "", khz(value), src, 3, seen, site=site[:60], **at)
                n += 1
    print("mk frequencies", n)
    for name, langs in (("Македонско радио – Прва програма", "mk"), ("Македонско радио – Втора програма", "mk"), ("Македонско радио – Трета програма", "sq tr sr")):
        key = b.network(name, src, 3, seen, name_latin=latin(name, "mk"), owner="Македонска радио-телевизија", languages=langs, website="https://www.mrt.com.mk/")
    b.write(dict(code="MK", name="North Macedonia", **BAND, fm_level="most", fm_as_of="2026-11-20", fm_basis="The regulator's register: every private and non-profit station with site and frequency; the public broadcaster's frequencies are only linked there and are missing",
                 am_level="none", dab_level="none", notes="PI codes are not known."))


def albania():
    b = Build("al", "sq")
    src = wiki_source("al-wikipedia-list", "List of radio stations in Albania", "en", "List_of_radio_stations_in_Albania", day("wp", "en_List_of_radio_stations_in_Albania.txt"))
    national = {"Radio Tirana 1", "Club FM", "Top Albania Radio", "Radio Klan"}
    for i, (_, table) in enumerate(wiki_tables(cached("wp", "en_List_of_radio_stations_in_Albania.txt"))):
        for r in table[1:]:
            name = r[1][0].replace(" (Kosovo based)", "")
            if not re.match(r"\d", r[0][0]) or name in ("BBC World Service", "Radio France Internationale") and not i == 0:
                continue
            key = (b.network if name in national else b.station)(name, src, 1, TODAY, languages="sq", owner="Radio Televizioni Shqiptar" if "Tirana" in name else "")
            b.fm(key, "", khz(r[0][0]), src, 1, TODAY, site="Tirana" if i == 0 else "", **(town("al", "Tirana") if i == 0 else {}))
    confirm(b, "al")
    b.write(dict(code="AL", name="Albania", **BAND, fm_level="none", am_level="none", dab_level="none",
                 notes="The stations heard in Tirana from Wikipedia; those whose own page names the frequency are confirmed. The media authority's list has no frequencies."))


if __name__ == "__main__":
    for part in sys.argv[1:] or ["serbia", "montenegro", "bosnia", "macedonia", "albania"]:
        globals()[part]()
