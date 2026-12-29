"""Slovenia: the public broadcaster's pages (its FM sites, the programmes of the DAB+ networks), an open receiver (PI, service and ensemble ids) and
the frequency pages of private stations."""
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from euwest_lib import cached_date  # noqa: E402
from nordeast_lib import Build, cached, day, khz, norm, rows, source, town  # noqa: E402
from nordeast_monitor import dab, fm, monitor_source  # noqa: E402
from nordeast_pages import on_page, plain  # noqa: E402

RTV = "Radiotelevizija Slovenija"
PUBLIC = {"PRVI": ("Prvi", "varied", "sl", "9201", "https://prvi.rtvslo.si/", 1), "VAL202": ("Val 202", "adult-hits", "sl", "9202", "https://val202.rtvslo.si/", 1), "ARS": ("Ars", "classical", "sl", "", "https://ars.rtvslo.si/", 1),
          "RSI": ("Radio Si", "pop", "sl en de", "", "https://www.rtvslo.si/radio-si", 1), "KP": ("Radio Koper", "varied", "sl", "", "https://www.rtvslo.si/radio-koper", 0),
          "KPI": ("Radio Capodistria", "varied", "it", "", "https://www.rtvslo.si/radio-capodistria", 0), "MB": ("Radio Maribor", "varied", "sl", "", "https://www.rtvslo.si/radio-maribor", 0),
          "MMR": ("Pomurski madžarski radio", "varied", "hu", "", "https://www.rtvslo.si/mmr", 0)}
# Ensemble: the operator's network, the block to read at Vrhnika, all blocks. Labels as sent -> station; every programme is on the operator's own list too.
NETWORKS = {"9200": ("SLO DAB+ R1", "10D", ["10D"]), "9300": ("SLO DAB+ R2 Vzhod", "12B", ["12B"]), "9400": ("SLO DAB+ R2 Zahod", "12C", ["12C"]), "9500": ("SLO DAB+ R3", "7D", ["7D"]), "9600": ("SLO DAB+ R4", "5A", ["5A", "6C"])}
LABELS = {"PRVI": "Prvi", "VAL 202": "Val 202", "ARS": "Ars", "Center Slo": "Radio Center", "Rock Radio Slo": "Rock Radio", "Radio 1 DAB": "Radio 1", "Radio Student": "Radio Študent", "Radio Net FM": "Net FM", "FRAJER": "Radio Frajer",
          "MMR": "Pomurski madžarski radio", "Radio Murski Val": "Radio Murski val", "Koroski Radio": "Koroški radio", "Radio 1 Rock FM": "Radio 1 Rock", "Fantasi Celje": "Radio Fantasy", "Radio 1 SLO HITI": "Radio 1 Slo hiti",
          "Capodistria": "Radio Capodistria", "Alpski Val": "Alpski val", "CENTER TOP 100": "Center Top 100", "Best FM Lj": "Best FM", "ENTER": "Enter", "Toti DAB": "Toti radio", "Ves. Zlati zvoki": "Radio Veseljak Zlati zvoki",
          "Ves. Mladi Smo": "Radio Veseljak Mladi smo", "Aktual Romantika": "Radio Aktual Romantika", "Aktual Rock": "Radio Aktual Rock", "EKSPRES": "Radio Ekspres", "Stajerski Val": "Štajerski val", "Klasik radio": "Klasik Radio",
          "JUBOKS": "Juboks Radio", "podcast24": "Podcast24"}
# PS on FM -> station; [False]: a regional edition of its own.
PS = {"PRVI": "Prvi", "VAL 202": "Val 202", "ARS": "Ars", "RADIO SI": "Radio Si", "RADIO KP": "Radio Koper", "CAPODIST": "Radio Capodistria", "RADIO 1": "Radio 1", "HIT": "Radio Hit", "RA 1 80": "Radio 1 80-a", "VESELJAK": "Radio Veseljak",
      "AKTUAL K": "Radio Aktual Kum", "CITY": "Radio City", "AKTUAL": "Radio Aktual", "BEST LJ": "Best FM", "CENTER": "Radio Center", "AKTUAL D": "Radio Aktual D", "PRIM.VAL": "Primorski val", "ROCK": "Rock Radio", "OGNJISCE": "Radio Ognjišče",
      "ANTENA": "Radio Antena", "EKSPRES": "Radio Ekspres", "CAPRIS": "Radio Capris", "AKTUAL O": "Radio Aktual Obala"}
INFO = {"Radio Center": ("top-40", "https://www.radiocenter.si/"), "Rock Radio": ("rock", "https://www.rockradio.si/"), "Radio Ognjišče": ("religion", "https://radio.ognjisce.si/"), "Radio 1": ("top-40", "https://www.radio1.si/"),
        "Radio Antena": ("top-40", "https://radioantena.si/"), "Radio City": ("pop", "https://www.radiocity.si/"), "Radio Študent": ("college", "https://www.radiostudent.si/"), "Radio Veseljak": ("folk", "https://www.veseljak.si/"),
        "Radio Aktual": ("pop", "https://www.radioaktual.si/"), "Radio Ekspres": ("pop", "https://www.radioekspres.si/"), "Radio Sraka": ("", "https://www.radiosraka.com/"), "Radio Murski val": ("", "https://www.murskival.si/"),
        "Koroški radio": ("", "https://www.koroski-radio.si/"), "Radio Krka": ("", "https://www.radiokrka.si/"), "Radio 94": ("", "https://www.radio94.si/"), "Radio Sora": ("folk", "https://www.radio-sora.si/"),
        "Radio Triglav": ("", "https://www.radiotriglav.si/"), "Radio Robin": ("", "https://www.robin.si/"), "Best FM": ("folk", "https://bestfm.si/"), "Radio Capris": ("pop", "https://www.radiocapris.si/"),
        "Radio Gorenc": ("folk", "https://www.radiogorenc.si/"), "Toti radio": ("", "https://totiradio.si/")}
# Frequencies as the stations' own pages give them: (page, "place freq, place freq").
FM = {"Radio Aktual": ("https://www.radioaktual.si/", "Ljubljana 100.2, Ljubljana 101.2, Maribor 104.8, Koper 102.4, Koper 102.8, Koper 98.4, Koper 92.6, Novo mesto 103, Trbovlje 98.1"),
      "Radio Capris": ("https://www.radiocapris.si/si/radio-capris/kako-nas-poslusas/", "Koper 91.7, Portorož 107.9, Koper 95.6, Piran 106.2, Ilirska Bistrica 106.3, Kozina 105.1, Postojna 94.7, Nova Gorica 99.1"),
      "Radio Murski val": ("https://www.murskival.si/", "Murska Sobota 94.6, Murska Sobota 103.3, Murska Sobota 105.7"), "Radio Gorenc": ("https://www.radiogorenc.si/", "Ljubljana 93.8, Jesenice 92.1, Tržič 95.1, Bohinjska Bistrica 107.8"),
      "Radio 94": ("https://www.radio94.si/", " 104.1, 100.2, 97.8, 107.1, 91.1, 102.6, 98.2, 101.0"), "Radio Sora": ("https://www.radio-sora.si/", "Škofja Loka 91.1, Škofja Loka 89.8, Škofja Loka 96.3"),
      "Toti radio": ("https://totiradio.si/", "Maribor 106.8"), "Best FM": ("https://bestfm.si/", "Ljubljana 101.6, Kranj 87.8, Celje 97.7, Maribor 101.3"),
      "Radio Veseljak": ("https://www.veseljak.si/", "Ljubljana 94.9, Novo mesto 95.5, Celje 95.5, Sevnica 96.7, Brežice 95.9, Dobova 88.7")}


def main():
    b = Build("si", "sl")
    page = os.path.join(os.path.dirname(cached()), "byhand", "si", "rtvslo-fm.html")  # saved by a person
    src, seen = "si-rtvslo-fm", cached_date(page)
    source(src, "Oddajniki FM / Programi DAB+", "Radiotelevizija Slovenija, Oddajniki in zveze", "https://www.rtvslo.si/oz/oddajniki/fm", "broadcaster", seen, terms="Single facts (site, frequency, programmes per network) read from the operator's pages", obtained="hand")
    table = rows(page)
    keys = {}
    for col, (name, genre, lang, pi, web, national) in PUBLIC.items():
        keys[col] = (b.network if national else b.station)(name, src, 3, seen, owner=RTV, genre=genre, languages=lang, website=web)
    for r in table[1:]:
        place = re.sub(r"\s+\d$", "", r[0])
        at = town("si", place) or town("si", place.split("-")[-1]) or town("si", place.split(" ")[0])
        for col, freq in zip(table[0][1:], r[1:]):
            if re.match(r"\d", freq):
                b.fm(keys[col], "", khz(freq), src, 3, seen, site=r[0], **at)

    src, seen = "si-frequency-pages", day("web", os.path.basename(__import__("nordeast_pages").file_of("https://www.radio1.si/frekvence")))
    source(src, "Frequency lists on the stations' own pages", "Radio 1, Radio Ognjišče, Radio Aktual, Radio Capris and others", "https://www.radio1.si/frekvence", "broadcaster", seen, terms="Single facts (place, frequency) read from each broadcaster's page")

    def private(name, conf_src=src, **kw):
        genre, web = INFO.get(name, ("", ""))
        return (b.network if name in ("Radio 1", "Radio Center", "Radio Ognjišče", "Radio Aktual", "Radio Veseljak", "Rock Radio") else b.station)(name, conf_src, 3, seen, genre=genre, website=web, languages="sl", **kw)

    lists = {"Radio 1": "https://www.radio1.si/frekvence", "Radio Ognjišče": "https://radio.ognjisce.si/sl/radio/oddajniki/"}
    for name, page in lists.items():
        text = plain(page)
        n = 0
        for place, freqs in re.findall(r"([A-ZČŠŽ][^\d:]{2,45}?)(?: \([^)]*\))?:? ?((?:\d{2,3}(?:[.,]\d)? ?M[Hh]z(?:, | in | )?)+)", text):
            place = unicodedata.normalize("NFC", place)
            place = re.sub(r"^.*\bFM \(.PDF\)|^[Mm]?[Hh]?z", "", place).strip(" ﻿​")
            at = town("si", place) or town("si", place.split(" - ")[-1]) or town("si", place.split(" - ")[0])
            for f in re.findall(r"\d{2,3}(?:[.,]\d)?", freqs):
                b.fm(private(name), "", khz(f), src, 3, seen, site=place, **at)
                n += 1
        print(name, n)
    for name, (page, spec) in FM.items():
        there = on_page(page) | ({103000} if "103 MHz" in plain(page) else set())
        for item in spec.split(","):
            place, _, freq = item.rpartition(" ")
            assert khz(freq) in there, (name, freq)
            b.fm(private(name), "", khz(freq), src, 3, seen, site=place.strip(), **(town("si", place) if place.strip() else {}))

    seen = "2026-12-28"
    src = monitor_source(seen)
    public = {v[0]: k for k, v in PUBLIC.items()}

    def known(name):
        return keys[public[name]] if name in public else private(name, src)

    for eid, (label, block, blocks) in NETWORKS.items():
        got, date, services = dab("vrhnika", block)
        assert got == eid
        b.ensemble("E4", eid, src, date, label="", blocks=blocks, area=label)
        for text, sid in services:
            if text != "Radio Maxi":  # Renamed: the operator's list no longer has it.
                b.dab(known(LABELS.get(text, text)), sid, "E4", eid, src, 3, date, label=text)
    listed = {}
    for place, at in (("vrhnika", town("si", "Vrhnika")), ("koper", town("si", "Koper"))):
        for freq, ps, pi, date in fm(place):
            name = "Radio Študent" if pi == "9440" else PS.get(ps)
            if pi[0] == "9" and name:
                b.fm(known(name), pi, freq, src, 2, date, ps=ps, site="received at " + place.title(), **at)
                listed.setdefault(known(name), pi)
    for key, pi in listed.items():
        b.fm(key, pi, 0, src, 2, seen, keep="1")
    b.write(dict(code="SI", name="Slovenia", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="national", fm_as_of="2026-12-28",
                 fm_basis="All transmitters of the public programmes from their operator; Radio 1, Ognjišče and seven more private stations from their own pages; PI codes as received in Vrhnika and Koper",
                 am_level="none", dab_level="complete", dab_as_of="2026-12-28", dab_basis="All five ensembles as decoded by an open receiver; the programmes are on the operator's own list",
                 notes="The regulator's frequency register is closed to programs by its robots.txt and was not read. The programme table of digitalniradio.si may not be copied by its terms and was not used."))


if __name__ == "__main__":
    main()
