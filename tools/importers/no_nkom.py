"""Norway: NRK's and Norkring's sheet at WorldDAB (ensembles, their ids and programmes), the regulator's list of FM licences of 2 December 2026 (local stations, owners),
the stations' own pages (FM frequencies) and Wikipedia's table of Riksblokk I (service ids)."""
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from euwest_lib import block, db  # noqa: E402
from nordeast_lib import Build, cached, khz, norm, source, town, wiki_source  # noqa: E402
from nordeast_pages import on_page  # noqa: E402

NRK, P4, BAUER, TODAY = "NRK", "P4-gruppen", "Bauer Media", "2026-12-28"
ENS = {"F701": ("NRK Reg1 OsloVik", ["12C"], "Oslo, Østfold, Buskerud"), "F901": ("NRK Reg2 VeTeVik", ["13A"], "Vestfold, Telemark, Buskerud"), "F801": ("NRK Reg3 SørRog", ["13F"], "Agder, Rogaland, Hordaland"),
       "F401": ("NRK Reg4 Vest", ["12B"], "Hordaland, Sogn og Fjordane, Møre og Romsdal"), "F501": ("NRK Reg5 Innland", ["13E"], "Oslo, Innlandet, Trøndelag"), "F301": ("NRK Reg6 TrøMøRo", ["12C"], "Innlandet, Møre og Romsdal, Trøndelag"),
       "F601": ("NRK Reg7 NoTroFi", ["12B", "13E"], "Nordland, Troms, Finnmark"), "F201": ("Riks", ["12D"], "Norway")}
# Name, genre, languages.
NATIONAL = (("NRK P1", "varied", "no"), ("NRK P2", "culture", "no"), ("NRK P3", "pop", "no"), ("NRK Klassisk", "classical", "no"), ("NRK Sápmi", "varied", "se no"),
            ("NRK Nyheter", "news", "no"), ("NRK Sport", "sport", "no"), ("NRK mP3", "top-40", "no"), ("NRK P1+", "adult-hits", "no"), ("NRK Folkemusikk", "folk", "no"),
            ("NRK Jazz", "jazz", "no"))
# Regional P1
P1 = ("Østfold", "Buskerud", "Vestfold", "Telemark", "Sørlandet", "Rogaland", "Hordaland", "Sogn og Fjordane",
      "Møre og Romsdal", "Stor-Oslo", "Innlandet", "Trøndelag", "Nordland", "Troms", "Finnmark")
# Riksblokk I in Wikipedia's table: service id, name, genre, owner.
RIKS = (("F214", "P4 Lyden av Norge", "pop", P4), ("F215", "P5 Hits", "top-40", P4), ("F216", "P6 Rock", "rock", P4), ("F217", "P7 Klem", "soft-rock", P4), ("F218", "P8 Pop", "pop", P4), ("F219", "P9 Retro", "oldies", P4),
        ("F213", "P10 Country", "country", P4), ("F220", "P11 Dance", "top-40", P4), ("F21A", "Radio Norge", "adult-hits", BAUER), ("F03F", "Radio Rock", "rock", BAUER), ("F01A", "Radio Vinyl", "oldies", BAUER),
        ("F11A", "Topp40", "top-40", BAUER), ("F161", "P24-7 Mix", "pop", BAUER))
# FM as the station's own page gives it: station, page, "frequency place" pairs (no place: the first town of the licence area).
OWN = (("Bergen Kringkaster", "https://www.bergenkringkaster.no/", "88.6 Bergen|93.8 Bergen|100.3 Bergen|102.5 Bergen"), ("Radio Harstad", "https://www.radioharstad.no/", "101.9 Harstad"),
       ("Radio Inter FM", "https://www.interfm.no/", "105.8 Oslo"), ("Radio Latin-Amerika", "https://www.radiolatinamerika.no/", "105.8 Oslo"), ("Radio Riks Oslo", "https://www.radioriksoslo.no/", "101.1 Oslo"),
       ("Radio Korgen", "https://www.radiokorgen.no/", "102.8 Korgen|102.0 Vettahaugen|100.7 Bleikvassli|104.8 Røssvatnet"), ("Radio Larvik", "https://www.radiolarvik.no/", "107.1 Larvik"),
       ("Radio Modum", "https://www.radiomodum.no/", "106.3 Vikersund|101.8 Geithus|104.2 Sigdal|107.5 Krødsherad"), ("Radio PS", "https://www.radiops.no/", "99.4 Molde|104.2 Tusten|107.5 Molde|99.6 -|105.3 -|105.9 -"), ("RadiOrakel", "https://radiorakel.no/", "99.3 Oslo"),
       ("Radio Rjukan", "https://www.radiorjukan.no/", "93.8 Rjukan|104.1 Rjukan|105.0 Rjukan|106.5 Rjukan|107.0 Rjukan"), ("Radio Sotra", "https://www.radiosotra.no/", "104.5 Sotra|105.5 Sotra|100.9 Sotra"),
       ("Sørlandsradioen", "https://www.sorlandsradioen.no/", "88.5 Arendal|107.7 Arendal"), ("RadiOs", "https://www.radios.no/", "103.2 Os|105.1 Os"))


COMPANY = re.compile(r"(?i)\b(as|asa|sa|ba|da|ans|al|nuf|stiftelsen?|forening\w*|kommune|fylkeskommune|menighet\w*|\w*radio\w*|mediene?|studentmediene|misjon\w*)\b")
PERSON = re.compile("CHAUDHRY|LUNDE")  # a holder's entry that ends in a private person's name


def tidy(holder):
    t = re.sub(r"\b(As|Sa|Asa|Ba|Da|Ans|Al|Nuf|24/7|Ksu)\b", lambda m: m[0].upper(), holder.title().replace("'A", "'a"))
    return re.sub(r" (I|Og|For|Av|Ved) ", lambda m: m[0].lower(), t)


def byhand(name):
    return csv.DictReader(open(os.path.join(os.path.dirname(cached().rstrip("/\\")), "byhand", "no", name), encoding="utf-8-sig"))


def register(b, keys, seen):
    """Medietilsynet's register: every station with an FM or DAB licence, where it is valid, no frequencies."""
    src = source("no-medietilsynet-register", "Oversikt over konsesjonærer og ledige sendernett for radio", "Medietilsynet",
                 "https://www.medietilsynet.no/tv-film-radio/radio/oversikt-over-konsesjonarer-og-ledige-sendernett-for-radio/", "regulator", seen, licence="none-stated", obtained="hand",
                 terms="No terms of reuse found (looked 2026-12-28)")
    areas = {}
    for r in byhand("no_fm.csv"):
        if r["station_name"].strip():
            areas.setdefault(ALIAS.get(r["station_name"].strip(), r["station_name"].strip()), {"holder": r["licence_holder"], "FM": [], "DAB": []})["FM"].append(r["area"])
    for r in byhand("no_dab_stations.csv"):
        areas.setdefault(ALIAS.get(r["station_name"].strip(), r["station_name"].strip()), {"holder": r["licence_holder"], "FM": [], "DAB": []})["DAB"].append(r["region"] or {"Riksblokk II": "Norway (Riksblokk II)"}.get(r["dab_block"], "Norway (Riksblokka)"))
    known = {norm(s["name"]): k for k, s in b.st.items()}
    known.update({norm(a): known[norm(n)] for a, n in SAME.items() if norm(n) in known})
    for name, a in areas.items():
        parts = [f"{k}: " + "; ".join(dict.fromkeys(a[k])) for k in ("FM", "DAB") if a[k]]
        area = " / ".join(parts)
        if len(area) > 120:
            area = " / ".join(f"{k}: {len(set(a[k]))} areas" if len(p) > 55 else p for k, p in zip([k for k in ("FM", "DAB") if a[k]], parts))
        holder = re.sub(r"(?i)\s+konkurs$", "", a["holder"].strip()).strip() if COMPANY.search(a["holder"]) and not PERSON.search(a["holder"]) else ""
        key = known.get(norm(name)) or b.station(name, src, 3, seen, languages="no", owner=tidy(holder) if norm(holder) != norm(name) else "")
        known[norm(name)] = key
        b.st[key].setdefault("area", area)


def local_blocks(seen):
    """Nkom's licences for the 34 local DAB regions and Riksblokk II: no ensemble ids."""
    src = source("no-nkom-frekvens", "Frekvensportalen, T-DAB licences", "Nkom", "https://frekvens.nkom.no/#/spektrum", "regulator", seen, licence="none-stated", obtained="hand",
                 terms="No terms of reuse found (looked 2026-12-28)")
    out = {}
    for r in byhand("no_dab.csv"):
        if "RIKSKRINGKASTING" in r["holder"] or "Riksblokk 1" in r["geographic_area"]:
            continue  # with their ids in ENS
        low, high = (float(x) for x in re.findall(r"\d+\.?\d*", r["frequency_range"]))
        m = re.search(r"(?i)lokalregion (\d+)", r["geographic_area"])
        area = r["conditions"].split(",", 2)[-1].strip().rstrip(".") if m and r["conditions"].count(",") > 1 else "Fjordane" if m else r["geographic_area"]
        e = out.setdefault((r["licence_number"]), {"ecc": "E2", "mux": r["licence_number"], "label": f"Lokalregion {m[1]}" if m else "Riksblokk II", "block": [], "area": re.sub(r"GOL.*", "", area).strip() if m else "Norway", "src": src, "seen": seen})
        e["block"].append(block((low + high) / 2))
    return [{**e, "block": " ".join(e["block"])} for e in out.values()]


# The register's own second spellings.
ALIAS = {"Inter FM": "Radio Inter FM", "Guovdageinnu Lagasradio": "Guovdageainnu Lagasradio", "Radio Tamil Bergen (Then Tamil": "Radio Tamil Bergen"}
SAME = {"Vinyl": "Radio Vinyl", "TOPP40": "Topp40", "P24-7 MIX": "P24-7 Mix", "RadiOrakel": "RadiOrakel"}


def main():
    b, seen = Build("no", "no"), "2026-12-28"
    fact = "no-worlddab-factsheet"
    source(fact, "Factsheet for Norwegian National Broadcast Networks (March 2023)", "NRK and Norkring, at WorldDAB", "https://www.worlddab.org/countries/norway", "broadcaster", seen,
           terms="Sheet the broadcasters publish for receiver makers; ensemble names, ids, channels and programme lists taken as facts")
    lic = "no-fm-licences"
    source(lic, "Gyldige FM-konsesjoner fordelt pr. sendernett (2 December 2026)", "Medietilsynet, published by Nkom", "https://nkom.no/aktuelt/na-kan-du-soke-om-a-drive-lokale-fm-sendernett", "regulator", seen,
           terms="Public annex of a tender; station, holder and area taken as facts. It has no frequencies")
    wiki = wiki_source("no-wikipedia-dab", "DAB i Norge", "no", "DAB i Norge", seen)
    for eid, (label, blocks, area) in ENS.items():
        b.ensemble("E2", eid, fact, seen, label=label, blocks=blocks, area=area)
    for name, genre, languages in NATIONAL:
        b.network(name, fact, 3, seen, owner=NRK, genre=genre, languages=languages, website="https://www.nrk.no/")
    for name in P1:
        for full, genre in ((f"NRK P1 {name}", "varied"), (f"NRK P1+ {name}", "adult-hits")):
            b.network(full, fact, 3, seen, regional=True, owner=NRK, genre=genre, languages="no")
    for sid, name, genre, owner in RIKS:
        key = b.network(name, fact if name != "P11 Dance" else wiki, 3 if name != "P11 Dance" else 1, seen, owner=owner, genre=genre, languages="no")
        b.dab(key, sid, "E2", "F201", wiki, 1, seen)
    holders = {}
    for row in json.load(open(cached("no", "v3.json"), encoding="utf-8")):
        cells = [c for c in row if c]
        name = cells[-1].strip()
        if "konsesjon" in cells[-2]:  # The name is missing in this row.
            continue
        holders.setdefault(name, cells[-2].strip())
    own = "no-station-pages"
    source(own, "Frequencies on the stations' own sites", "The stations themselves (address in stations.csv)", "https://nkom.no/aktuelt/na-kan-du-soke-om-a-drive-lokale-fm-sendernett", "broadcaster", seen,
           terms="Single facts: the frequencies that the station's own page names")
    keys = {}
    for name, holder in holders.items():
        religious = re.search(r"(?i)misjon|kristen|evangel|jesus|ptro|new life|advent|gudstenest|norea|ahmad", name + holder)
        keys[name] = b.station(name, lic, 3, seen, owner="" if norm(holder) == norm(name) else holder.title().replace(" As", " AS").replace(" Sa", " SA"), genre="religion" if religious else "",
                               languages={"Radio Latin-Amerika": "es no", "Radio Inter FM": "tr no"}.get(name, "no"))
    for name, url, pairs in OWN:
        there = on_page(url)
        for pair in pairs.split("|"):  # Os in Vestland is not the Os the place table knows.
            f, site = pair.split(" ", 1)
            if name not in keys:
                keys[name] = b.station(name, own, 3, seen, languages="no")
            if site == "-":
                b.fm(keys[name], "", khz(f), own, 3, seen)
                continue
            assert khz(f) in there, (name, f)
            b.fm(keys[name], "", khz(f), own, 3, seen, site=site, **({} if site == "Os" else town("no", site)))
        b.st[keys[name]]["website"] = url
        b.link(keys[name], "frequencies", url, own, seen)
    register(b, keys, seen)
    b.am(keys["Bergen Kringkaster"], 1314, own, 3, seen, site="Bergen")
    b.write(dict(code="NO", name="Norway", rds="yes", fm_low_khz="87500", fm_high_khz="108000", fm_step_khz="100", am_step_khz="9", fm_level="none", am_level="none", dab_level="none",
                 notes="DAB: the ensembles and programmes are NRK's and Norkring's own list, but no office or broadcaster publishes service ids: all here are confidence 1, from a hint list and for Riksblokk I from Wikipedia. National FM ended in 2017; about 130 local stations keep FM licences; the regulator lists them with their area and no frequency (stations.csv, area), 14 name one on their own page. The local DAB multiplexes have a licence number and block, their ensemble and service ids are not published. "
                       "Service ids of P12 Hitmix, NRJ, P24-7 Fun and P24-7 Hot Country are left out: sources disagree"))
    new = local_blocks(seen)
    db.write("no", "ensembles", [e for e in db.read("no", "ensembles") if e["src"] != "no-nkom-frekvens"] + new)


if __name__ == "__main__":
    main()
