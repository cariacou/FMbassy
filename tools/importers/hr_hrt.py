"""Croatia: the public broadcaster's frequency pages (one per programme), the frequency lists of Otvoreni radio and Hrvatski katolički radio, the ids that an
open receiver decodes, and Wikipedia's table of the local stations (confidence 1)."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import Build, cached, day, khz, norm, source, town, wiki_source, wiki_tables  # noqa: E402
from nordeast_monitor import dab, fm, monitor_source  # noqa: E402
from nordeast_pages import file_of, plain  # noqa: E402

HRT = "Hrvatska radiotelevizija"
PROGRAMMES = {"prvi-program": ("HRT – HR 1", "HR 1", "news"), "drugi-program": ("HRT – HR 2", "HR 2", "pop"), "treci-program": ("HRT – HR 3", "HR 3", "culture"), "radio-dubrovnik": ("Radio Dubrovnik", "", ""), "radio-knin": ("Radio Knin", "", ""),
              "radio-osijek": ("Radio Osijek", "", ""), "radio-pula": ("Radio Pula", "", ""), "radio-rijeka": ("Radio Rijeka", "", ""), "radio-sljeme": ("Radio Sljeme", "", ""), "radio-split": ("Radio Split", "", ""), "radio-zadar": ("Radio Zadar", "", "")}
PAGE = "https://radio.hrt.hr/stranica/%s/frekvencije"
# Label as sent -> name, confidence: 3 on the broadcaster's own page as a DAB+ programme, 2 also named by the DAB+ association or WorldDAB, 1 only received.
LABELS = {"HRT DAB-HR1": ("HRT – HR 1", 3), "HRT DAB-HR2": ("HRT – HR 2", 3), "HRT DAB-HRKlasik": ("HRT – HR Klasik", 3), "bravo": ("bravo!", 2), "CMC Radio": ("CMC Radio", 2), "bravo kids": ("bravo! kids", 2),
          "HRT DAB-JUHUHU": ("HRT Juhuhu", 1), "RADIO TVORNICA": ("Radio Tvornica", 1), "EXTRA": ("Extra FM", 1), "Antena": ("Antena Zagreb", 1)}


def spot(place):
    base = re.sub(r"\s*\(.*?\)", "", place)
    for t in (base, base.split(" - ")[0], base.split(" – ")[0]):
        at = town("hr", t)
        if at:
            return at
    return {}


def main():
    b = Build("hr", "hr")
    first = PAGE % "prvi-program"
    seen = day("web", os.path.basename(file_of(first)))
    src = source("hr-hrt-frequencies", "Frekvencije emitiranja programa Hrvatskoga radija", HRT, "https://radio.hrt.hr/stranica/frekvencije-emitiranja-programa-hrvatskoga-radija", "broadcaster", seen,
                 terms="Single facts (site, frequency) read from the broadcaster's pages")
    keys = {}
    for slug, (name, _, genre) in PROGRAMMES.items():
        text = plain(PAGE % slug)
        text = text[text.index("Objekt Frekvencija") + 19: text.index("Autorska prava")]
        found = re.findall(r"(\D.*?) (\d{2,3},\d)(?= |$)", text)
        keys[name] = (b.network if slug.endswith("program") else b.station)(name, src, 3, seen, owner=HRT, genre=genre, languages="hr", website="https://radio.hrt.hr/" + slug)
        for place, freq in found:
            b.fm(keys[name], "", khz(freq), src, 3, seen, site=place.strip(), **spot(place.strip()))
        print(name, len(found))

    src = source("hr-otvoreni-hkr-frequencies", "Frekvencije (Otvoreni radio, Hrvatski katolički radio)", "Otvoreni radio; Hrvatski katolički radio", "https://www.otvoreni.hr/", "broadcaster", seen,
                 terms="Single facts (place, frequency) read from each broadcaster's page (also https://hkr.hr/)")
    keys["Otvoreni radio"] = b.network("Otvoreni radio", src, 3, seen, genre="pop", languages="hr", website="https://www.otvoreni.hr/")
    text = plain("https://www.otvoreni.hr/")
    text = text[text.index("Bjelovar"): text.index("TV uređaj")]
    for place, freqs in re.findall(r"(?:, |^|, te u )([A-ZČĆŠŽĐ][^\d,]*?)(?: na)? ((?:\d{2,3},\d(?:, (?=\d)| i )?)+)", text):
        place = "Zagreb" if place == "Zagrebu" else place
        for f in re.findall(r"\d{2,3},\d", freqs):
            b.fm(keys["Otvoreni radio"], "", khz(f), src, 3, seen, site=place, **spot(place))
    keys["HKR"] = b.network("Hrvatski katolički radio", src, 3, seen, genre="religion", languages="hr", website="https://hkr.hr/")
    text = plain("https://hkr.hr/")
    text = text[text.index("Frekvencije ") + 12: text.index(" O nama Sustav")]
    for f, place in re.findall(r"(\d{2,3},\d) (\D+?)(?= \d|$)", text):
        b.fm(keys["HKR"], "", khz(f), src, 3, seen, site=place, **spot(place))

    src = wiki_source("hr-wikipedia-list", "List of radio stations in Croatia", "en", "List_of_radio_stations_in_Croatia", day("wp", "en_List_of_radio_stations_in_Croatia.txt"))
    for _, table in wiki_tables(cached("wp", "en_List_of_radio_stations_in_Croatia.txt")):
        for county_, name, freqs, area in [[c[0] for c in r] for r in table[1:] if len(r) == 4]:
            if norm(name) in {norm(k) for k in keys}:
                continue
            place = re.sub(r"^(?:Town|Municipality|Wider area|Area|City|Towns|Island)s? of (?:the )?", "", area)
            at = town("hr", place) or town("hr", re.split(r",| and ", place)[0])
            for f in re.findall(r"\d{2,3}\.\d", freqs):
                b.fm(b.station(name, src, 1, seen, languages="hr"), "", khz(f), src, 1, seen, site=re.split(r",| and ", place)[0][:60] if at else "", **at)

    mon = monitor_source("2026-12-28")
    for place, block, area in (("vrhnika", "11C", "North-west Croatia"), ("vrhnika", "11D", "Istria and Kvarner")):
        eid, date, services = dab(place, block)
        b.ensemble("E3", eid, mon, date, label="", blocks=[block], area=area)
        for label, sid in services:
            name, conf = LABELS[label]
            key = keys.get(name) or b.station(name, mon, conf, date, owner=HRT if "HRT" in label else "", languages="hr", genre={"HRT – HR Klasik": "classical", "HRT Juhuhu": "children", "bravo! kids": "children"}.get(name, ""))
            b.dab(key, sid, "E3", eid, mon, conf, date, label=label)
    names = {"HRT-HR 1": "HRT – HR 1", "HRT-HR 2": "HRT – HR 2", "+ HKR +": "HKR"}
    for freq, ps, pi, date in fm("vrhnika"):
        if ps in names:
            b.fm(keys[names[ps]], pi, freq, mon, 2, date, ps=ps, site="received at Vrhnika")
            b.fm(keys[names[ps]], pi, 0, mon, 2, date, keep="1")
    b.write(dict(code="HR", name="Croatia", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="national", fm_as_of=seen,
                 fm_basis="All frequencies of the public national and regional programmes, Otvoreni radio and Hrvatski katolički radio from their own pages; local stations only from Wikipedia (confidence 1)",
                 am_level="none", dab_level="major", dab_as_of="2026-12-28", dab_basis="Two of the regional ensembles as decoded by an open receiver in Slovenia",
                 notes="The PI codes of the regional programmes and most private stations are not published. The ensembles of Dalmatia and Slavonia are missing. The regulator's site did not answer."))


if __name__ == "__main__":
    main()
