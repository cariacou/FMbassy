"""Hungary: the media authority's registers of FM and medium wave stations (HTML tables with site, frequency, programme, PI code)."""
import re

from nordeast_lib import Build, cached, day, khz, rows, source, town

PAGES = {"hu-nmhh-fm-public": 185578, "hu-nmhh-fm-national": 196119, "hu-nmhh-fm-regional": 185577, "hu-nmhh-fm-local": 183544,
         "hu-nmhh-fm-community": 185576, "hu-nmhh-am": 186438}
TITLES = {"hu-nmhh-fm-public": "URH-FM rádióállomások – országos közszolgálati hálózatok", "hu-nmhh-fm-national": "URH-FM rádióállomások – országos kereskedelmi hálózat",
          "hu-nmhh-fm-regional": "URH-FM rádióállomások – körzeti", "hu-nmhh-fm-local": "URH-FM rádióállomások – helyi",
          "hu-nmhh-fm-community": "URH-FM rádióállomások – kisközösségi", "hu-nmhh-am": "Középhullámú rádióállomások"}
# Networks: name -> (pattern of the register's programme name, the last two digits of its regional codes, website, genre, owner)
NETWORKS = {
    "Rádió 1": (r"r[áa]di[óo] ?1\b", "17", "https://radio1.hu", "pop"),
    "Hír FM": (r"h[íi]r fm", "1B", "https://hirfm.hu", "news"),
    "Best FM": (r"best ?fm", "3C", "https://bestfm.hu", "pop"),
    "Mária Rádió": (r"m[áa]ria r[áa]di[óo]", "CC", "https://www.mariaradio.hu", "religion"),
    "Magyar Katolikus Rádió": (r"magyar katolikus( r[áa]di[óo])?", "AA", "https://www.katolikusradio.hu", "religion"),
    "Szent István Rádió": (r"szent istv[áa]n( r[áa]di[óo])?", "A3", "https://szentistvanradio.hu", "religion"),
    "Európa Rádió": (r"eur[óo]pa r[áa]di[óo]", "77", "https://euradio.hu", "religion"),
}
PUBLIC = {"Kossuth Rádió": ("https://mediaklikk.hu/kossuth-radio/", "affairs"), "Petőfi Rádió": ("https://petofi.hu", "pop"),
          "Bartók Rádió": ("https://mediaklikk.hu/bartok-radio/", "classical"), "Dankó Rádió": ("https://mediaklikk.hu/danko-radio/", "folk"),
          "Nemzetiségi Rádió": ("https://nemzetisegek.hu", "varied")}
NAMES = {"RETRO Rádió": "Retro Rádió", "INFORÁDIÓ": "InfoRádió", "JAZZY": "Jazzy Rádió", "radio cafe": "Rádió Café", "ROCK FM": "Rock FM", "BASE FM": "Base FM",
         "RÁDIÓ 88": "Rádió 88", "CSABA RÁDIÓ": "Csaba Rádió", "SOLA RÁDIÓ": "Sola Rádió", "HALAS RÁDIÓ": "Halas Rádió", "PAKS FM": "Paks FM",
         "KORONAfm100": "Korona FM 100", "TRIÓ Rádió": "Trió Rádió", "AKTÍV Rádió": "Aktív Rádió", "ZEMPLÉN FM 104,9": "Zemplén FM", "KARCAG FM": "Karcag FM",
         "BALATON RÁDIÓ": "Balaton Rádió", "RÁDIÓ SZARVAS": "Rádió Szarvas", "ALPHA RÁDIÓ": "Alpha Rádió", "Rábaköz Rádió FM 94,5": "Rábaköz Rádió",
         "Aktív Rádió 93.8": "Aktív Rádió Karcag", "Aktív Rádió 102.2": "Aktív Rádió Tiszakécske", "99,4 Sunshine FM": "Sunshine FM", "93,5 Debrecen Sunshine FM": "Sunshine FM Debrecen", "90.5 Gyula Rádió": "Gyula Rádió",
         "95,1 - Egerszeg Rádió": "Egerszeg Rádió"}
# The public networks' tables have no programme column; their headings give the name.
PUBLIC_PI = {"B203": "Kossuth Rádió", "B201": "Petőfi Rádió", "B202": "Bartók Rádió", "B206": "Dankó Rádió"}
OWNERS = {"Kossuth Rádió": "Duna Médiaszolgáltató", "Petőfi Rádió": "Duna Médiaszolgáltató", "Bartók Rádió": "Duna Médiaszolgáltató",
          "Dankó Rádió": "Duna Médiaszolgáltató", "Nemzetiségi Rádió": "Duna Médiaszolgáltató"}


def programme(b, text, src, seen):
    """The station of one programme name of the register."""
    text = NAMES.get(text, text)
    for name, (pattern, _, web, genre) in NETWORKS.items():
        if re.search(pattern, text, re.I):
            # A local licence that carries the network's programme is the network; a regional edition with a name of its own is a station.
            rest = re.sub(pattern, "", text, flags=re.I)
            rest = re.sub(r"\d+[.,]\d+( MHz)?|\bés\b|A\s+református értékadó|MHz|FM\d+|[-–,.]", " ", rest)
            rest = re.sub(r"\s+", " ", rest).strip()
            net = b.network(name, src, 3, seen, regional=True, website=web, genre=genre)
            if not rest:
                return net
            rest = {"Gong FM": "Gong", "GONG": "Gong"}.get(rest, rest)
            return b.station(f"{name} – {rest}" if name == "Rádió 1" else f"{rest} {name}" if rest == "Hajdúsági" else f"{name} {rest}", src, 3, seen, network=net, genre=genre)
    web, genre = PUBLIC.get(text, ("", ""))
    return b.station(text, src, 3, seen, website=web, genre=genre, owner=OWNERS.get(text, ""))


def main():
    b = Build("hu", "hu")
    missing = set()
    for src, n in PAGES.items():
        path = cached("hu", f"c{n}.html")
        seen = day("hu", f"c{n}.html")
        source(src, TITLES[src], "Nemzeti Média- és Hírközlési Hatóság", f"https://nmhh.hu/cikk/{n}", "regulator", seen,
               terms="Public register of the authority; site, frequency, programme name and PI code taken as facts")
        count = 0
        for r in rows(path):
            if len(r) < 5 or not r[0].isdigit():
                continue
            count += 1
            if src == "hu-nmhh-fm-public":
                r = r[:4] + [PUBLIC_PI[r[4].upper()], r[4]]
            place = {"site": r[1], **town("hu", {"Kab-hegy": "Úrkút", "Kékes": "Mátraháza", "Gerecse": "Tardos"}.get(r[1], r[1]))}
            if "lat" not in place:
                missing.add(r[1])
            if src == "hu-nmhh-am":
                b.am(programme(b, r[4], src, seen), int(r[2]), src, 3, seen, **place)
            else:
                b.fm(programme(b, r[4], src, seen), r[5].upper(), khz(r[2]), src, 3, seen, **place)
        assert count > 5, src
    b.write(dict(code="HU", name="Hungary", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="50", am_step_khz="9",
                 fm_level="complete", fm_as_of="2026-12-03", fm_basis="All five FM registers of the media authority (public, national commercial, regional, local, small community), each with site, frequency and PI",
                 am_level="complete", am_as_of="2026-12-03", am_basis="The media authority's medium wave register",
                 dab_level="n/a", notes="DAB+ was switched off in 2020. Sites are town centres (GeoNames), not transmitters. The networks' local editions differ in the second PI digit."))
    print("no coordinates:", sorted(missing))


if __name__ == "__main__":
    main()
