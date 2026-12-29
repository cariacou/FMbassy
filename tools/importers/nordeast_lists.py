"""Turkey, Cyprus, Malta and Iceland, where no regulator or broadcaster publishes a frequency table that could be found: Wikipedia's lists (confidence 1), raised
to 3 where the station's own page names the same frequency."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_confirm import confirm  # noqa: E402
from nordeast_lib import Build, cached, day, khz, norm, source, town, wiki_source, wiki_tables  # noqa: E402

BAND = dict(rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9")
TODAY = "2026-12-28"
ACRONYM = {"TRT", "FM", "TGRT", "NTV", "CNN", "RS", "ST", "CRI", "ODTÜ", "KTÜ", "HT", "FG"}
TR_NAMES = {"SUPER FM": "Süper FM", "SLOW TURK": "SlowTürk Radyo", "SLOWTÜRK RADYO": "SlowTürk Radyo", "JOY TÜRK": "JoyTürk", "JOYTÜRK": "JoyTürk", "POWER TÜRK": "PowerTürk", "POWERTÜRK": "PowerTürk", "NUMBER 1 TURK": "Number One Türk",
            "NUMBER ONE TÜRK": "Number One Türk", "KRAL POP": "Kral Pop", "KRAL POP RADYO": "Kral Pop", "RADYO CNN TURK": "CNN Türk Radyo", "CNN TÜRK RADYO": "CNN Türk Radyo", "RADYO 1": "TRT Radyo 1", "Radyo 3": "TRT Radyo 3",
            "TRT RADYO 4": "TRT Radyo 4", "RADYO SEMERKAND": "Semerkand Radyo", "SEMERKAND RADYO": "Semerkand Radyo", "VIRGIN RADIO TURKEY": "Virgin Radio Türkiye", "VIRGIN RADIO TÜRKİYE": "Virgin Radio Türkiye", "PAL STATİON": "Pal Station",
            "SIARAY TÜRK": "", "CRI TÜRK FM": "CRI Türk FM", "RADYO TRAFİK": "Radyo Trafik", "DİYANET KUR'AN RADYO": "Diyanet Kur'an Radyo", "RADYO ODTÜ": "Radyo ODTÜ", "BLOOMBERG HT RADYO": "Bloomberg HT Radyo", "RADY EXTREME": "Radyo Extreme",
            "Wrong Soul Radio Station": "", "TRT Trabzon - TRT Radyo 3": "TRT Radyo 3", "İSTANBULUN SESİ": "İstanbul'un Sesi"}
TR_GENRE = {"TRT Radyo Haber": "news", "TRT Radyo 1": "news", "TRT Radyo 3": "classical", "TRT Nağme": "country", "TRT Türkü": "folk", "TRT FM": "pop", "NTV Radyo": "news", "CNN Türk Radyo": "news", "Radyo Spor": "sport", "A Spor Radyo": "sport",
            "Lig Radyo": "sport", "Diyanet Radyo": "religion", "Diyanet Kur'an Radyo": "religion", "Habertürk Radyo": "news", "A Haber Radyo": "news", "Bloomberg HT Radyo": "finance", "Virgin Radio Türkiye": "rock", "Radyo Eksen": "rock",
            "Lounge FM": "easy", "Radyo Klasik": "classical", "Radyo Voyage": "other-music", "Power FM": "top-40", "Metro FM": "top-40", "Süper FM": "pop", "Kral FM": "folk", "Kral Pop": "pop", "Akra FM": "religion"}


def tr_title(name):
    if any(c.islower() for c in name):
        return name

    def word(w):
        return w if w in ACRONYM or len(w) == 1 else w[0] + w[1:].replace("I", "ı").replace("İ", "i").lower()
    return " ".join(word(w) for w in name.split())


def links_of(raw):
    return [u for u in re.findall(r"(?:url=|\[)(https?://[^ |\]}]+)", raw) if "wikipedia" not in u and "archive.org" not in u]


def turkey():
    b, sites = Build("tr", "tr"), {}
    src = wiki_source("tr-wikipedia-list", "List of radio stations in Turkey", "en", "List_of_radio_stations_in_Turkey", day("wp", "en_List_of_radio_stations_in_Turkey.txt"))
    (_, table), = wiki_tables(cached("wp", "en_List_of_radio_stations_in_Turkey.txt"))
    items, places = [], {}
    for r in table[1:]:
        raw = re.sub(r"\s*\([^)]*\)", "", r[1][0]).strip()
        name = TR_NAMES.get(raw, None)
        name = tr_title(raw) if name is None else name
        city = r[2][0].split("/")[-1].replace("Newmahalle", "Ankara").replace("Afyon", "Afyonkarahisar").replace("Aydin", "Aydın").replace("Balikesir", "Balıkesir").replace("Hotels", "").strip() or "Trabzon"
        if name:
            items.append((name, city, r[0][0]))
            places.setdefault(norm(name), set()).add(city)
            sites.setdefault(norm(name), []).extend(links_of(r[4][1]) if len(r) > 4 else [])
    for name, city, f in items:
        many = len(places[norm(name)]) > 1 or name.startswith("TRT")
        key = (b.network if many else b.station)(name, src, 1, TODAY, languages="tr", genre=TR_GENRE.get(name, ""), owner="TRT" if name.startswith("TRT") else "")
        b.fm(key, "", khz(f), src, 1, TODAY, site=city, **town("tr", city))
    confirm(b, "tr", sites)
    b.write(dict(code="TR", name="Turkey", **BAND, fm_level="none", am_level="none", dab_level="none",
                 notes="Stations of Istanbul, Ankara and a few other cities from Wikipedia; those whose own page names the frequency are confirmed. Neither the regulator nor TRT publishes a frequency table that could be found."))


def cyprus():
    b, sites = Build("cy", "el"), {}
    src = wiki_source("cy-wikipedia-list", "List of radio stations in Cyprus", "en", "List_of_radio_stations_in_Cyprus", day("wp", "en_List_of_radio_stations_in_Cyprus.txt"))
    turkish = {"Akrotiri": "en", "Occupied": "tr"}
    for heads, table in wiki_tables(cached("wp", "en_List_of_radio_stations_in_Cyprus.txt")):
        cols = [c[0] for c in table[0]]
        if cols[0] != "FM Frequencies MHz":
            continue
        where = heads[-1] if heads[-1] in ("Nicosia", "Limassol", "Larnaca", "Paphos", "Famagusta") else ""
        lang = next((v for k, v in turkish.items() if k in heads[0]), "el")
        for r in table[1:]:
            cell = {c: r[i] for i, c in enumerate(cols) if i < len(r)}
            name = re.sub(r"\s+\d{2,3}[.,]\d$", "", cell["Native Name"][0])
            roman = next((cell[c][0] for c in ("Transcription", "English Name") if cell.get(c) and cell[c][0]), "")
            roman = re.sub(r"\s+\d{2,3}[.,]\d$", "", roman)
            greek = bool(re.search("[\u0370-\u03ff]", name))
            cyrillic = bool(re.search("[\u0400-\u04ff]", name))
            public = "Public" in heads[1] if len(heads) > 1 else False
            key = norm(name) + ("" if lang == "el" else "|" + lang)
            text = cell.get("Description", ("", ""))[0].lower()
            genre = "religion" if "relig" in text or "orthodox" in text or "islam" in text else "sport" if "sports and" in text else "classical" if "classical" in text else "college" if "student" in text else "news" if text.startswith("news") else ""
            roman = roman.translate(str.maketrans("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX"))  # Look-alike capitals in the source's Latin column.
            kw = dict(key=key, lang="ru" if cyrillic else "el" if greek else lang if lang != "el" else "en", name_latin=roman if greek or cyrillic else "", genre=genre, languages="ru" if cyrillic else lang,
                      owner=("CyBC" if lang == "el" else "BRT" if "Bayrak" in name else "") if public else "")
            freqs = re.findall(r"\d{2,3}\.\d", cell["FM Frequencies MHz"][0])
            k = (b.network if public or "National" in heads[-1] else b.station)(name, src, 1, TODAY, **kw)
            sites.setdefault(norm(name), []).extend(links_of(cell.get("Website", ("", ""))[1] + cell["Native Name"][1]))
            for f in freqs:
                b.fm(k, "", khz(f), src, 1, TODAY, site=where, **(town("cy", where) if where else {}))
            for f in re.findall(r"\d{3,4}", cell.get("AM Frequencies kHz", ("",))[0]):
                b.am(k, int(f), src, 1, TODAY)
    confirm(b, "cy", sites)
    b.write(dict(code="CY", name="Cyprus", **BAND, fm_level="none", am_level="none", dab_level="none",
                 notes="Both parts of the island and the British bases from Wikipedia; those whose own page names the frequency are confirmed."))


def malta():
    b, sites = Build("mt", "mt"), {}
    src = wiki_source("mt-wikipedia-list", "List of radio stations in Malta", "en", "List_of_radio_stations_in_Malta", day("wp", "en_List_of_radio_stations_in_Malta.txt"))
    (_, table), = wiki_tables(cached("wp", "en_List_of_radio_stations_in_Malta.txt"))
    english = re.compile(r"Vibe|Bay|Magic|ONE|MICS|City|NET|Calypso|Campus|Smash|Radio 105|RTK")
    for r in table[1:]:
        f = re.fullmatch(r"(\d{2,3}\.\d)", r[0][0])
        if not f:
            continue
        name = re.sub(r"\s+(101\.8|98FM)$", "", r[1][0].strip('"')).replace("NET FM / Radio 101", "NET FM")
        text = r[2][0].lower()
        genre = "religion" if "relig" in text or "christian" in text else "oldies" if "oldies" in text else "top-40" if "contemporary hit" in text else "pop" if "pop" in text else "news" if text.startswith("news") else ""
        key = (b.network if name in ("Radju Malta", "Radju Malta 2", "Magic Malta") else b.station)(name, src, 1, TODAY, lang="en" if english.search(name) else "mt", languages="mt en" if english.search(name) else "mt", genre=genre,
                                                                                                  owner="Public Broadcasting Services" if "Malta" in name else "")
        sites.setdefault(norm(name), []).extend(links_of(r[3][1]) if len(r) > 3 else [])
        b.fm(key, "", khz(f[1]), src, 1, TODAY, site="Malta", site_kind="town", lat="35.90", lon="14.45")
    confirm(b, "mt", sites)
    b.write(dict(code="MT", name="Malta", **BAND, fm_level="none", am_level="none", dab_level="none",
                 notes="All stations of Wikipedia's list; those whose own page names the frequency are confirmed. No PI code and no DAB id was found from a source that may be used."))


def iceland():
    b, sites = Build("is", "is"), {}
    seen = day("wp", "is_Listi yfir íslenskar útvarpsstöðvar.txt")
    src = wiki_source("is-wikipedia-list", "Listi yfir íslenskar útvarpsstöðvar", "is", "Listi_yfir_%C3%ADslenskar_%C3%BAtvarpsst%C3%B6%C3%B0var", seen)
    ruv = "Ríkisútvarpið"
    # Frequencies as the station's article gives them (Icelandic: Lindin, K100, Útvarp Saga; English: Rás 1, Rás 2, Bylgjan), or as the name of the station itself.
    for name, freqs, owner, genre in (("Rás 1", "92.4 93.5", ruv, "culture"), ("Rás 2", "99.9", ruv, "pop"), ("Bylgjan", "98.9", "Sýn", "pop"), ("K100", "88.1 100.5", "Árvakur", "pop"), ("Kiss FM", "104.5", "247 Miðlar", "pop"),
                                          ("Flash Back", "91.9", "247 Miðlar", "oldies"), ("FM957", "95.7", "Sýn", "top-40"), ("X-ið 977", "97.7", "Sýn", "rock"), ("Lindin", "102.9", "Lindin fjölmiðlun", "religion"), ("Útvarp Saga", "102.1", "Útvarp Saga", "talk")):
        key = b.network(name, src, 1, seen, owner=owner, genre=genre, languages="is")
        if name == "K100":
            for place, f in (("Vestmannaeyjar", "102.7"), ("Vík", "89.7"), ("Kirkjubæjarklaustur", "89.7"), ("Borgarnes", "104.9"), ("Hvammstangi", "104.9"), ("Blönduós", "104.9"), ("Blönduós", "101.7"), ("Sauðárkrókur", "101.7"), ("Akureyri", "93.9"),
                             ("Egilsstaðir", "100.5"), ("Ísafjörður", "101.5"), ("Bolungarvík", "100.5")):
                b.fm(key, "", khz(f), src, 1, seen, site=place, **town("is", place))
        for f in freqs.split():
            b.fm(key, "", khz(f), src, 1, seen, site="Reykjavík", **town("is", "Reykjavík"))
    for name, f, place, owner in (("FM Xtra", "101.5", "Reykjavík", "247 Miðlar"), ("Rondó", "87.7", "Reykjavík", ruv), ("Gullbylgjan", "90.9", "Reykjavík", "Sýn"), ("Suðurland FM", "96.3", "Selfoss", ""), ("Útvarp Boðun", "105.5", "Reykjavík", "Boðunarkirkjan")):
        b.fm(b.station(name, src, 1, seen, owner=owner, languages="is"), "", khz(f), src, 1, seen, site=place, **town("is", place))
    confirm(b, "is", {norm("Bylgjan"): ["https://www.bylgjan.is/"], norm("X-ið 977"): ["https://x977.is/"], norm("FM957"): ["https://fm957.is/"], norm("Lindin"): ["https://lindin.is/"], norm("Útvarp Saga"): ["https://www.utvarpsaga.is/"], norm("Suðurland FM"): ["http://www.963.is/"]})
    b.write(dict(code="IS", name="Iceland", **BAND, fm_level="none", am_level="none", dab_level="none",
                 notes="Reykjavík's frequencies of the national stations and a few local ones from Wikipedia. The transmitter network outside Reykjavík is missing: neither the regulator nor RÚV offers a list that could be found."))


if __name__ == "__main__":
    for part in sys.argv[1:] or ["turkey", "cyprus", "malta", "iceland"]:
        globals()[part]()
