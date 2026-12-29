"""Greece: ERT's own frequency page and RadioDNS file (names, PI codes and DAB ids of the national programmes)."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nordeast_lib import SI_TERMS, Build, cached, day, khz, near, norm, rows, si, source, town, wiki_source, wiki_tables  # noqa: E402
from nordeast_confirm import confirm  # noqa: E402

ERT = "Ελληνική Ραδιοφωνία Τηλεόραση (ERT)"
# As the page writes them -> name, Latin name, genre. The regional stations are ΕΡΤ + town in the genitive.
NATIONAL = {"ΕΡΤnews radio": ("ERTnews Radio", "", "news", "1201"), "ΔΕΥΤΕΡΟ ΠΡΟΓΡΑΜΜΑ": ("Δεύτερο Πρόγραμμα", "Deftero Programma", "folk", "1202"),
            "ΤΡΙΤΟ ΠΡΟΓΡΑΜΜΑ": ("Τρίτο Πρόγραμμα", "Trito Programma", "classical", "1203"), "ΕΡΑ ΣΠΟΡ": ("ΕΡΑ Σπορ", "ERA Sport", "sport", ""),
            "KOSMOS": ("Kosmos", "", "other-music", "1205"), "ZEPPELIN": ("Zeppelin", "", "rock", "1206")}
REGIONAL = {"ΑΙΓΑΙΟΥ": ("Αιγαίου", "Aigaio"), "ΙΩΑΝΝΙΝΩΝ": ("Ιωαννίνων", "Ioannina"), "ΡΟΔΟΥ": ("Ρόδου", "Rodos"), "ΗΡΑΚΛΕΙΟΥ": ("Ηρακλείου", "Irakleio"), "ΤΡΙΠΟΛΗΣ": ("Τρίπολης", "Tripoli"),
            "ΠΑΤΡΑΣ": ("Πάτρας", "Patra"), "ΟΡΕΣΤΙΑΔΑΣ": ("Ορεστιάδας", "Orestiada"), "ΖΑΚΥΝΘΟΥ": ("Ζακύνθου", "Zakynthos"), "ΒΟΛΟΥ": ("Βόλου", "Volos"), "ΚΑΛΑΜΑΤΑΣ": ("Καλαμάτας", "Kalamata"),
            "ΧΑΝΙΩΝ": ("Χανίων", "Chania"), "ΚΟΜΟΤΗΝΗΣ": ("Κομοτηνής", "Komotini"), "ΠΥΡΓΟΥ": ("Πύργου", "Pyrgos"), "ΚΑΒΑΛΑΣ": ("Καβάλας", "Kavala"), "ΦΛΩΡΙΝΑΣ": ("Φλώρινας", "Florina"),
            "ΚΕΡΚΥΡΑΣ": ("Κέρκυρας", "Kerkyra"), "ΚΟΖΑΝΗΣ": ("Κοζάνης", "Kozani"), "ΣΕΡΡΩΝ": ("Σερρών", "Serres"), "ΛΑΡΙΣΑΣ": ("Λάρισας", "Larisa")}
# The prefecture of the page (genitive) -> its seat, to find the transmitter's mountain or village.
SEAT = {"ΑΙΤΩΛΟΑΚΑΡΝΑΝΙΑΣ": "Αγρίνιο", "ΑΡΓΟΛΙΔΑΣ": "Ναύπλιο", "ΑΡΚΑΔΙΑΣ": "Τρίπολη", "ΑΡΤΑΣ": "Άρτα", "ΑΤΤΙΚΗΣ": "Αθήνα", "ΑΧΑΙΑΣ": "Πάτρα", "ΒΟΙΩΤΙΑΣ": "Λιβαδειά", "ΓΡΕΒΕΝΩΝ": "Γρεβενά",
        "ΔΡΑΜΑΣ": "Δράμα", "ΔΩΔΕΚΑΝΗΣΟΥ": "Ρόδος", "ΕΒΡΟΥ": "Αλεξανδρούπολη", "ΕΥΒΟΙΑΣ": "Χαλκίδα", "ΕΥΡΥΤΑΝΙΑΣ": "Καρπενήσι", "ΖΑΚΥΝΘΟΥ": "Ζάκυνθος", "ΗΛΕΙΑΣ": "Πύργος", "ΗΡΑΚΛΕΙΟΥ": "Ηράκλειο",
        "ΘΕΣΠΡΩΤΙΑΣ": "Ηγουμενίτσα", "ΘΕΣΣΑΛΟΝΙΚΗΣ": "Θεσσαλονίκη", "ΙΩΑΝΝΙΝΩΝ": "Ιωάννινα", "ΚΑΒΑΛΑΣ": "Καβάλα", "ΚΑΣΤΟΡΙΑΣ": "Καστοριά", "ΚΕΡΚΥΡΑΣ": "Κέρκυρα", "ΚΕΦΑΛΛΗΝΙΑΣ": "Αργοστόλι",
        "ΚΟΖΑΝΗΣ": "Κοζάνη", "ΚΥΚΛΑΔΩΝ": "Πάρος", "ΛΑΚΩΝΙΑΣ": "Σπάρτη", "ΛΑΣΙΘΙΟΥ": "Σητεία", "ΛΕΣΒΟΥ": "Μυτιλήνη", "ΜΑΓΝΗΣΙΑΣ": "Βόλος", "ΜΕΣΣΗΝΙΑΣ": "Καλαμάτα", "ΞΑΝΘΗΣ": "Ξάνθη",
        "ΠΡΕΒΕΖΗΣ": "Πρέβεζα", "ΣΑΜΟΥ": "Σάμος", "ΣΕΡΡΩΝ": "Σέρρες", "ΤΡΙΚΑΛΩΝ": "Τρίκαλα", "ΦΛΩΡΙΝΑΣ": "Φλώρινα", "ΦΩΚΙΔΑΣ": "Άμφισσα", "ΧΑΝΙΩΝ": "Χανιά", "ΧΙΟΥ": "Χίος"}
ISLAND = {"ΚΑΣΤΕΛΛΟΡΙΖΟ": (36.15, 29.59), "ΚΩΣ": (36.89, 27.29), "ΛΗΜΝΟΣ ΡΟΥΣΟΠΟΥΛΙ": (39.90, 25.30), "ΛΗΜΝΟΣ-ΜΥΡΙΝΑ": (39.88, 25.06), "ΙΚΑΡΙΑ": (37.61, 26.29)}
LATIN = {"ΠΑΡΝΗΘΑ": "Parnitha", "ΓΕΡΑΝΙΑ": "Geraneia", "ΠΑΝΤΟΚΡΑΤΟΡΑΣ": "Pantokrator", "ΠΥΘΕΙΟ": "Pythio", "ΡΟΓΔΙΑ": "Rogdia", "ΚΑΣΤΑΝΙ": "Kastani"}
DAB = {"1000": ("ΕΡΤnews radio", ""), "1001": ("ΔΕΥΤΕΡΟ ΠΡΟΓΡΑΜΜΑ", ""), "1002": ("ΤΡΙΤΟ ΠΡΟΓΡΑΜΜΑ", ""), "1003": ("ΕΡΑ ΣΠΟΡ", ""), "1004": ("KOSMOS", ""), "1006": ("ZEPPELIN", ""),
       "1005": ("Η Φωνή της Ελλάδας", "I Foni tis Elladas"), "1007": ("Kosmos Jazz", ""), "1008": ("Δεύτερο Λαϊκά", "Deftero Laika"), "1009": ("Τρίτο Maestro", "Trito Maestro"),
       "1010": ("Δεύτερο Παραδοσιακά", "Deftero Paradosiaka")}


WIKI_SEAT = {"Attica": "Athens", "Cyclades": "Ermoupoli", "Dodecanese": "Rhodes", "Lesbos": "Mytilene", "Samos": "Samos", "Corfu": "Kerkyra", "Kefallonia": "Argostoli", "Achaia": "Patra", "Arcadia": "Tripoli", "Argolis": "Nafplio",
             "Ilia": "Pyrgos", "Korinthia": "Korinthos", "Lakonia": "Sparti", "Messinia": "Kalamata", "Aitoloakarnania": "Agrinio", "Evia": "Chalkida", "Evrytania": "Karpenisi", "Fokida": "Amfissa", "Fthiotida": "Lamia", "Viotia": "Livadeia",
             "Lasithi": "Agios Nikolaos", "Thesprotia": "Igoumenitsa", "Chalkidiki": "Polygyros", "Imathia": "Veroia", "Pella": "Edessa", "Pieria": "Katerini", "Magnesia": "Volos", "Evros": "Alexandroupoli", "Rodopi": "Komotini"}
WIKI_GENRE = (("religious", "religion"), ("news", "news"), ("sport", "sport"), ("rock", "rock"), ("jazz", "jazz"), ("traditional", "folk"), ("laïko", "folk"), ("dance", "top-40"), ("pop", "pop"))
STATE = re.compile(r"(?i)^(ert\b|era\b|(first|second|third) programme|kosmos|macedonia (95\.8|102)|zeppelin)")


def private(b):
    """The private stations by prefecture, from Wikipedia (confidence 1). A station that several prefectures name is one network when its name holds its Athens frequency."""
    src = wiki_source("gr-wikipedia-list", "List of radio stations in Greece", "en", "List of radio stations in Greece", "2026-12-28")
    ours = {(k[0], k[2]) for k in b._fm}
    taken = {f for _, f in ours}
    for heads, table in wiki_tables(cached("wp", "en_List_of_radio_stations_in_Greece.txt")):
        area = heads[-1].split(" of ")[-1].split(" in ")[-1]
        if not re.match(r"Prefecture of|Radio stations in (Attica|Thess)", heads[-1]):
            continue
        seat = town("gr", WIKI_SEAT.get(area, area))
        for r in table:
            cells = [c[0].strip() for c in r]
            m = re.match(r"(\d{2,3}\.\d{1,2}) ?MHz", cells[0])
            if not m or float(m[1]) < 87.5 or len(cells) < 2 or not cells[1] or STATE.search(cells[1]):
                continue
            text = " ".join(cells[3:]).lower()
            name = re.sub(r"(\d),(\d)", r"\1.\2", cells[1])
            genre = next((g for t, g in WIKI_GENRE if t in text), "")
            key = b.station(name, src, 1, "2026-12-28", key=norm(name) if re.search(r"\d\.\d", name) else norm(name) + area.lower(), lang="el" if re.search("[Ͱ-Ͽ]", name) else "el-Latn", genre=genre, languages="el")
            b.fm(key, "", khz(m[1]), src, 1, "2026-12-28", site=WIKI_SEAT.get(area, area), **seat)
    confirm(b, "gr")


def main():
    b, missing = Build("gr", "el"), set()
    src, seen = "gr-ert-frequencies", day("gr", "ert.html")
    source(src, "Συχνότητες Ραδιοφώνων", "ERT", "https://www.ert.gr/syxnotites-radiofonon/", "broadcaster", seen, terms="Single facts (programme, frequency, site) read from the broadcaster's page")
    keys = {}
    for text, (name, latin, genre, _) in NATIONAL.items():
        keys[text] = b.network(name, src, 3, seen, name_latin=latin, genre=genre, owner=ERT, lang="el" if latin else "en", languages="el", website="https://www.ertecho.gr/")
        b.link(keys[text], "frequencies", "https://www.ert.gr/syxnotites-radiofonon/", src, seen)
    for r in rows(cached("gr", "ert.html")):
        if len(r) < 5 or not r[0].isdigit():
            continue
        _, nomos, freq, text, site = r[:5]
        key = keys.get(text)
        if not key:
            if text in ("95.8 FM", "102 FM"):
                name, latin = "ΕΡΤ3 " + text, "ERT3 " + text
            else:
                name, latin = ("ΕΡΤ " + REGIONAL[text[4:]][0], "ERT " + REGIONAL[text[4:]][1])
            key = b.station(name, src, 3, seen, name_latin=latin, owner=ERT, languages="el", website="https://www.ertecho.gr/")
        seat = town("gr", SEAT[nomos])
        at = ISLAND.get(site)
        at = {"site_kind": "town", "lat": f"{at[0]:.2f}", "lon": f"{at[1]:.2f}"} if at else {}
        for part in [site, LATIN.get(site, site), *re.split(r"[ -]", site)]:
            at = at or near("gr", part, float(seat["lat"]), float(seat["lon"]), 90)
        if not at:
            missing.add((nomos, site))
        b.fm(key, "", khz(freq), src, 3, seen, site=site.title().replace("Σ ", "ς ") if site.isupper() else site, **at)
    src, seen = "gr-ert-radiodns", day("gr", "ert_si.xml")
    source(src, "RadioDNS service information of ERT", "ERT", "https://www.ert.gr/radiodns/spi/3.1/SI.xml", "broadcaster", seen, terms=SI_TERMS)
    for text, (_, _, _, pi) in NATIONAL.items():
        if pi:
            b.fm(keys[text], pi, 0, src, 3, seen)
            b.link(keys[text], "radiodns_si", "https://www.ert.gr/radiodns/spi/3.1/SI.xml", src, seen)
    b.ensemble("E1", "E000", src, seen, label="ERT DAB")
    for sid, (text, latin) in DAB.items():
        key = keys.get(text) or b.station(text, src, 3, seen, name_latin=latin, owner=ERT, lang="el" if latin else "en", languages="el", website="https://www.ertecho.gr/")
        b.dab(key, sid, "E1", "E000", src, 3, seen)
    found = {x[2] for s in si(cached("gr", "ert_si.xml")) for x in s["dab"]}
    assert found == set(DAB), found ^ set(DAB)
    private(b)
    return b, missing


if __name__ == "__main__":
    b, missing = main()
    b.write(dict(code="GR", name="Greece", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9", fm_level="national", fm_as_of="2026-12-28",
                 fm_basis="ERT's own frequency page and RadioDNS file; about 900 private stations from Wikipedia at confidence 1", am_level="none", dab_level="national", dab_as_of="2026-12-28", dab_basis="ERT's RadioDNS file"))
    print("no coordinates:", sorted(missing))
